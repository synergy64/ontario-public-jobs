"""Workday career sites via their public JSON API.

Config:
  url: https://acme.wd3.myworkdayjobs.com/en-US/External   (the public careers URL)
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from urllib.parse import urlparse

from ..http import post_json
from .common import clean, make_job

PAGE = 20
MAX = 1000


def relative_posted(text: str, today: date | None = None) -> str:
    today = today or date.today()
    t = (text or "").lower()
    if "today" in t:
        return today.isoformat()
    if "yesterday" in t:
        return (today - timedelta(days=1)).isoformat()
    m = re.search(r"(\d+)\+?\s+days?", t)
    if m:
        return (today - timedelta(days=int(m.group(1)))).isoformat()
    return ""


def api_url(public_url: str) -> tuple[str, str]:
    u = urlparse(public_url)
    tenant = u.netloc.split(".")[0]
    parts = [p for p in u.path.split("/") if p]
    site = parts[-1] if parts else "External"
    root = f"{u.scheme}://{u.netloc}"
    return f"{root}/wday/cxs/{tenant}/{site}/jobs", f"{root}/{'/'.join(parts)}"


def scrape(session, src: dict):
    endpoint, public_root = api_url(src["url"])
    jobs, offset = [], 0
    while offset < MAX:
        data = post_json(session, endpoint, {"appliedFacets": {}, "limit": PAGE,
                                             "offset": offset, "searchText": ""})
        postings = data.get("jobPostings", [])
        for p in postings:
            jobs.append(make_job(
                src, title=clean(p.get("title")),
                url=public_root + p.get("externalPath", ""),
                location=clean(p.get("locationsText")),
                posted=relative_posted(p.get("postedOn", "")),
            ))
        offset += PAGE
        if len(postings) < PAGE or offset >= data.get("total", 0):
            break
    return jobs
