"""SAP SuccessFactors Career Site Builder (used by Toronto, Ottawa, Mississauga, ...).

Tries the site's RSS feed first, then falls back to paging through the HTML search.
Config:
  base: https://jobs.mississauga.ca          (scheme + host)
  path: /city-jobs                           (site prefix before /search, may be "")
  closes_field: customfield2                 (optional: tile field holding the closing date)
"""
from __future__ import annotations

from bs4 import BeautifulSoup

from ..dates import parse_date
from ..http import get
from . import rss
from .common import absolute, clean, dedupe, make_job

PAGE_SIZE = 25
MAX_PAGES = 40


def parse_search_page(src: dict, html: str, page_url: str):
    soup = BeautifulSoup(html, "html.parser")
    jobs = []
    rows = soup.select("tr.data-row") or soup.select("li.job-tile, div.job-tile")
    for row in rows:
        a = row.select_one("a.jobTitle-link") or row.select_one("a[href*='/job/']")
        if not a:
            continue
        # table layout uses .jobX spans; tile layout uses ids like job-123-desktop-section-date-value
        loc = row.select_one(".jobLocation, [data-col='location'], [id$='-desktop-section-location-value'], "
                             "[id$='-desktop-section-city-value']")
        date = row.select_one(".jobDate, [data-col='referencedate'], [id$='-desktop-section-date-value']")
        dept = row.select_one(".jobDepartment, .jobFacility, [data-col='department'], "
                              "[id$='-desktop-section-department-value'], [id$='-desktop-section-dept-value']")
        closes = row.select_one(f"[id$='-desktop-section-{src['closes_field']}-value']") if src.get("closes_field") else None
        jobs.append(make_job(
            src, title=clean(a.get_text()), url=absolute(page_url, a["href"]),
            location=clean(loc.get_text()) if loc else "",
            department=clean(dept.get_text()) if dept else "",
            posted=parse_date(date.get_text()) if date else "",
            closes=parse_date(closes.get_text()) if closes else "",
        ))
    return dedupe(jobs)


def scrape(session, src: dict):
    base = src["base"].rstrip("/")
    path = src.get("path", "").rstrip("/")
    feeds = [src["rss"]] if src.get("rss") else [
        f"{base}/services/rss/job/?locale=en_US&keywords=()",
        f"{base}{path}/services/rss/job/?locale=en_US&keywords=()",
    ]
    for feed_url in dict.fromkeys(feeds):
        try:
            r = get(session, feed_url)
            if b"<rss" in r.content[:500] or b"<feed" in r.content[:500]:
                jobs = rss.items_to_jobs(src, rss.parse_feed(r.content))
                if jobs:
                    return jobs
        except Exception:  # try next feed, then fall back to HTML
            pass

    jobs, seen = [], set()
    for page in range(MAX_PAGES):
        url = (f"{base}{path}/search/?q=&sortColumn=referencedate&sortDirection=desc"
               f"&startrow={page * PAGE_SIZE}")
        batch = parse_search_page(src, get(session, url).text, url)
        new = [j for j in batch if j.id not in seen]
        if not new:
            break
        seen.update(j.id for j in new)
        jobs.extend(new)
        if len(batch) < PAGE_SIZE:
            break
    return jobs
