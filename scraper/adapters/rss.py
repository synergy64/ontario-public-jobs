"""Generic RSS 2.0 / Atom feed adapter."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from ..dates import parse_date
from ..http import get
from .common import clean, dedupe, make_job

ATOM = "{http://www.w3.org/2005/Atom}"
LOC_SUFFIX = re.compile(r"^(?P<title>.+?)\s*\((?P<loc>[^()]*\b(?:ON|Ontario)\b[^()]*)\)\s*$")


def parse_feed(xml_text: str) -> list[dict]:
    root = ET.fromstring(xml_text.encode() if isinstance(xml_text, str) else xml_text)
    items = []
    for it in root.iter("item"):
        items.append({
            "title": clean(it.findtext("title")),
            "link": clean(it.findtext("link")),
            "date": clean(it.findtext("pubDate") or it.findtext("{http://purl.org/dc/elements/1.1/}date")),
            "description": it.findtext("description") or "",
        })
    for it in root.iter(f"{ATOM}entry"):
        link_el = it.find(f"{ATOM}link")
        items.append({
            "title": clean(it.findtext(f"{ATOM}title")),
            "link": link_el.get("href", "") if link_el is not None else "",
            "date": clean(it.findtext(f"{ATOM}published") or it.findtext(f"{ATOM}updated")),
            "description": it.findtext(f"{ATOM}summary") or "",
        })
    return items


def items_to_jobs(src: dict, items: list[dict]):
    jobs = []
    for it in items:
        title, location = it["title"], ""
        m = LOC_SUFFIX.match(title)
        if m:  # SuccessFactors style: "Analyst, IT (Mississauga, ON, CA, L5B 3C1)"
            title, location = m.group("title"), m.group("loc")
        jobs.append(make_job(src, title=title, url=it["link"], location=location,
                             posted=parse_date(it["date"])))
    return dedupe(jobs)


def scrape(session, src: dict):
    r = get(session, src["url"])
    return items_to_jobs(src, parse_feed(r.content))
