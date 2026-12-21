"""Generic "list of links" adapter for plain HTML job pages.

Finds every <a> whose absolute URL matches `link_pattern`. If the link sits in a
table row, other cells can be mapped to fields with `columns`. Any date found
near "clos"/"deadline" in the surrounding text becomes the closing date.

Config:
  url: https://example.ca/jobs                      (or `urls:` list for pagination)
  link_pattern: 'JobID=\\d+'                        (regex on the absolute URL)
  exclude_pattern: '...'                            (optional)
  columns: {department: 1, location: 2, closes: 4}  (optional, 0-based <td> indices)
  employer_from_text: true                          (aggregators: guess employer from text)
  selectors: {employer: ".org", closes: ".date"}    (optional CSS selectors inside each listing)
  context: ".job-item"                              (optional CSS selector for one listing block)
"""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from ..dates import parse_date
from ..http import get
from .common import absolute, clean, dedupe, make_job

NAV_WORDS = re.compile(r"^(home|next|previous|prev|more|apply|apply now|read more|view|details|"
                       r"back|login|sign in|search|jobs|careers|\d+|»|«|>|<)$", re.I)
GENERIC_LINK = re.compile(r"^(view|see|read|more|details|view job|view posting|job details|"
                          r"read more|learn more|more info|view details|apply|apply now)\W*$", re.I)
CLOSE_RE = re.compile(r"(?:clos\w*|deadline|apply by|until)[^0-9A-Za-z]{0,20}(.{0,40})", re.I)
EMPLOYER_RE = re.compile(
    r"((?:City|Town|Township|Municipality|County|Region|Village|United Counties|District|"
    r"Regional Municipality|Corporation of the [A-Za-z ]+?) of [A-Z][A-Za-z.'\- ]+?"
    r"|[A-Z][A-Za-z.'\- ]+? (?:Region|County|Township))"
    r"(?=\s*[-–|,:(]|\s*$|\s{2}|\s+(?:Closing|Deadline|Posted|Apply|Job|Position)\b)"
)


def _title_from_context(ctx, a) -> str:
    """Best guess at a job title for a listing whose link just says "View Job"."""
    for el in ctx.find_all(["h1", "h2", "h3", "h4", "h5", "strong", "b"]):
        t = clean(el.get_text(" "))
        if 4 <= len(t) <= 150 and not GENERIC_LINK.match(t):
            return t
    for el in ctx.find_all(class_=re.compile(r"title|name|position|heading", re.I)):
        t = clean(el.get_text(" "))
        if 4 <= len(t) <= 150 and not GENERIC_LINK.match(t):
            return t
    # Fall back to the first chunk of text before the link
    text = clean(ctx.get_text(" | ")).replace(clean(a.get_text()), "")
    for part in (p.strip() for p in text.split("|")):
        if 4 <= len(part) <= 150 and not CLOSE_RE.search(part):
            return part
    return ""


def _context(a):
    row = a.find_parent("tr")
    if row is not None:
        return row, row.find_all(["td", "th"])
    node = a
    for _ in range(4):  # climb to a reasonably sized block
        if node.parent is None:
            break
        node = node.parent
        if len(clean(node.get_text())) > 60 or node.name in ("li", "article"):
            break
    return node, []


class _Blocks:
    """Membership by identity (bs4 tags compare by content, which is slow and ambiguous)."""

    def __init__(self, tags):
        self.ids = {id(t) for t in tags}

    def __contains__(self, tag):
        return id(tag) in self.ids


def parse_page(src: dict, html: str, page_url: str):
    soup = BeautifulSoup(html, "html.parser")
    pat = re.compile(src["link_pattern"])
    excl = re.compile(src["exclude_pattern"]) if src.get("exclude_pattern") else None
    cols = src.get("columns", {})
    blocks = _Blocks(soup.select(src["context"])) if src.get("context") else ()
    jobs = []
    for a in soup.find_all("a", href=True):
        url = absolute(page_url, a["href"])
        if not pat.search(url) or (excl and excl.search(url)):
            continue
        title = clean(a.get_text()) or clean(a.get("title"))
        ctx, cells = _context(a)
        if src.get("context"):  # e.g. ".job-item": the block holding one whole listing
            ctx = a.find_parent(lambda el: el in blocks) or ctx
        ctx_text = clean(ctx.get_text(" "))
        if GENERIC_LINK.match(title):  # "View Job" etc: take the title from the listing itself
            title = _title_from_context(ctx, a)
        if len(title) < 4 or NAV_WORDS.match(title):
            continue
        fields = {}
        for name, idx in cols.items():
            if idx < len(cells):
                fields[name] = clean(cells[idx].get_text(" "))
        closes = parse_date(fields.pop("closes", ""))
        if not closes:
            m = CLOSE_RE.search(ctx_text)
            closes = parse_date(m.group(1)) if m else ""
        for name, css in src.get("selectors", {}).items():  # e.g. {employer: ".org"}
            el = ctx.select_one(css)
            if el is not None:
                fields[name] = clean(el.get_text(" "))
        if "closes" in src.get("selectors", {}) and fields.get("closes"):
            closes = parse_date(fields["closes"]) or closes
        fields.pop("closes", None)
        posted = parse_date(fields.pop("posted", ""))
        employer = None
        if src.get("employer_from_text"):
            m = EMPLOYER_RE.search(ctx_text.replace(title, " ", 1)) or EMPLOYER_RE.search(title)
            employer = clean(m.group(1)) if m else None
        employer = fields.pop("employer", None) or employer
        jobs.append(make_job(src, title=title, url=url, closes=closes, posted=posted,
                             employer=employer, **fields))
    return dedupe(jobs)


def scrape(session, src: dict):
    urls = src.get("urls") or [src["url"]]
    jobs = []
    for u in urls:
        jobs.extend(parse_page(src, get(session, u).text, u))
    return dedupe(jobs)
