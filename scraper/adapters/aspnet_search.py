"""ASP.NET WebForms search pages that only list jobs after the Search button is
pressed (e.g. the Ontario Public Service's gojobs.gov.on.ca/Search.aspx).

Loads the form, posts it back unchanged with the search button, then parses the
result with the generic links adapter.

Config (plus any `links` options such as link_pattern, columns, selectors):
  url: https://www.gojobs.gov.on.ca/Search.aspx
  button: ctl00$MainContent$btnSearch      (name of the submit button)
"""
from __future__ import annotations

import time

from bs4 import BeautifulSoup

from ..http import DELAY, TIMEOUT, get
from . import links


def form_fields(html: str, button: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    data = {}
    for inp in soup.find_all("input"):
        name, typ = inp.get("name"), (inp.get("type") or "text").lower()
        if not name or typ in ("submit", "button", "image", "reset", "file"):
            continue
        if typ in ("checkbox", "radio") and not inp.has_attr("checked"):
            continue
        data[name] = inp.get("value", "")
    for sel in soup.find_all("select"):
        if not sel.get("name"):
            continue
        opt = sel.find("option", selected=True) or sel.find("option")
        if opt is not None:
            data[sel["name"]] = opt.get("value", opt.get_text())
    data[button] = "Search"
    return data


def scrape(session, src: dict):
    page = get(session, src["url"])
    time.sleep(DELAY)
    r = session.post(page.url, data=form_fields(page.text, src["button"]), timeout=TIMEOUT,
                     headers={"Referer": page.url})
    r.raise_for_status()
    return links.parse_page(src, r.text, r.url)
