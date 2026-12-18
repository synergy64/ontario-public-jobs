"""iCIMS hosted career portals (e.g. careers-peelregion.icims.com).

Config:
  base: https://careers-peelregion.icims.com
"""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from ..dates import parse_date
from ..http import get
from .common import absolute, clean, dedupe, make_job

JOB_HREF = re.compile(r"/jobs/(\d+)/[^/?#]+/job")
MAX_PAGES = 30


def _row_of(a):
    node = a
    for _ in range(6):
        node = node.parent
        if node is None:
            return a
        classes = " ".join(node.get("class", []))
        if "row" in classes.split() or "iCIMS_JobListingRow" in classes or node.name == "li":
            return node
    return a.parent


def _field(row, label: str) -> str:
    """iCIMS renders fields as <span class="sr-only field-label">Label</span><span>Value</span>."""
    for lab in row.find_all(string=re.compile(rf"^\s*{label}", re.I)):
        el = lab.parent
        sib = el.find_next_sibling()
        if sib is not None:
            return clean(sib.get_text())
    return ""


def parse_page(src: dict, html: str, page_url: str):
    soup = BeautifulSoup(html, "html.parser")
    jobs = []
    for a in soup.find_all("a", href=JOB_HREF):
        title_el = a.find(["h2", "h3"]) or a
        title = clean(title_el.get_text())
        title = re.sub(r"^Title\s*", "", title)
        if len(title) < 3:
            continue
        row = _row_of(a)
        posted = ""
        for span in row.find_all(attrs={"title": True}):
            posted = parse_date(span["title"])
            if posted:
                break
        url = absolute(page_url, a["href"]).replace("?in_iframe=1", "").replace("&in_iframe=1", "")
        jobs.append(make_job(
            src, title=title, url=url,
            location=_field(row, "Job Locations?") or _field(row, "Location"),
            department=_field(row, "Department") or _field(row, "Category"),
            posted=posted or parse_date(_field(row, "Posted Date")),
        ))
    return dedupe(jobs)


def scrape(session, src: dict):
    base = src["base"].rstrip("/")
    jobs, seen = [], set()
    for page in range(MAX_PAGES):
        url = f"{base}/jobs/search?pr={page}&in_iframe=1&o=a"
        batch = [j for j in parse_page(src, get(session, url).text, url) if j.id not in seen]
        if not batch:
            break
        seen.update(j.id for j in batch)
        jobs.extend(batch)
    return jobs
