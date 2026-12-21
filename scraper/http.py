"""HTTP helpers: one polite session with retries and a real browser-ish UA."""
from __future__ import annotations

import time

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0 Safari/537.36 ontario-public-jobs/1.0"
)
TIMEOUT = (10, 30)  # connect, read
DELAY = 1.0  # seconds between requests to the same source


def make_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.5",
        "Accept-Language": "en-CA,en;q=0.9",
    })
    retry = Retry(total=3, backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504),
                  allowed_methods=frozenset(["GET", "POST"]))
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.mount("http://", HTTPAdapter(max_retries=retry))
    return s


def get(session: requests.Session, url: str, **kw) -> requests.Response:
    time.sleep(DELAY)
    r = session.get(url, timeout=TIMEOUT, **kw)
    r.raise_for_status()
    return r


def post_json(session: requests.Session, url: str, payload: dict) -> dict:
    time.sleep(DELAY)
    r = session.post(url, json=payload, timeout=TIMEOUT,
                     headers={"Content-Type": "application/json", "Accept": "application/json"})
    r.raise_for_status()
    return r.json()
