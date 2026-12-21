"""BambooHR career sites (e.g. cityofhamilton.bamboohr.com) via their public JSON list.

Config:
  base: https://cityofhamilton.bamboohr.com
"""
from __future__ import annotations

from ..http import get
from .common import clean, dedupe, make_job


def parse(src: dict, data: dict):
    base = src["base"].rstrip("/")
    jobs = []
    for r in data.get("result", []):
        loc = r.get("location") or {}
        location = ", ".join(x for x in (loc.get("city"), loc.get("state")) if x)
        if r.get("isRemote"):
            location = (location + " (remote)").strip()
        jobs.append(make_job(
            src, title=clean(r.get("jobOpeningName")), url=f"{base}/careers/{r.get('id')}",
            location=location, department=clean(r.get("departmentLabel")),
        ))
    return dedupe(jobs)


def scrape(session, src: dict):
    r = get(session, src["base"].rstrip("/") + "/careers/list",
            headers={"Accept": "application/json"})
    return parse(src, r.json())
