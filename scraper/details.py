"""Open each posting once to get its description and pay.

Job lists rarely show either. Descriptions go to docs/data/text.json, which the
page searches; pay goes on the job itself. Both are remembered (`read`), so
later runs only open postings they haven't seen before.
"""
from __future__ import annotations

import html
import io
import json
import re
import time
import unicodedata
import zipfile
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urldefrag, urlencode, urljoin, urlparse

from bs4 import BeautifulSoup

from .adapters.common import clean
from .http import get, make_session
from .pay import find_pay

BUDGET = 480     # seconds per run; anything left over is picked up by the next run
MAX_TRIES = 3    # give up on a posting that can't be opened this many times
WORKERS = 24
MAX_PDF = 15_000_000
MAX_TEXT = 12_000  # characters kept per description
DESCRIPTION = re.compile(r'(?i)"[a-z]*description[a-z]*"\s*:\s*"((?:[^"\\]|\\.)*)"')

# ---- Getting a posting's text ------------------------------------------------

def _soup_text(soup) -> str:
    for t in soup(["script", "style", "noscript", "nav", "header", "footer"]):
        t.decompose()
    return soup.get_text(" ")


def _strip(markup: str) -> str:
    return re.sub(r"<[^>]+>", " ", html.unescape(html.unescape(markup)))


def _embedded(raw: str) -> str:
    """Text of a posting that a page carries as data inside a script."""
    raw = re.sub(r"\\+u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), raw)
    return _strip(re.sub(r'\\+[nrt]|\\+(?=["/])', " ", raw).replace("< /", "</"))


def pdf_text(content: bytes) -> str:
    from pypdf import PdfReader
    if len(content) > MAX_PDF:
        return ""
    return " ".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(content)).pages[:8])


def file_text(content: bytes) -> str | None:
    """Text of a PDF or Word file, "" for a picture or other file, None for a web page."""
    if b"%PDF-" in content[:1024]:
        return pdf_text(content)
    if content[:2] == b"PK":
        try:
            return _strip(zipfile.ZipFile(io.BytesIO(content)).read("word/document.xml").decode().replace("</w:p>", " "))
        except (KeyError, zipfile.BadZipFile):
            return ""
    return "" if b"\0" in content[:1024] else None


def _words(s: str) -> set[str]:
    return set(re.findall(r"[a-z]{4,}", s.lower()))


def _data_descriptions(raw: str) -> str:
    """Description fields of the data inside a page that builds itself with scripts."""
    found = []
    for m in DESCRIPTION.finditer(raw):
        try:
            text = clean(_strip(json.loads(f'"{m[1]}"', strict=False)))
        except ValueError:
            continue
        if len(text) > 100 and text not in found:
            found.append(text)
    return " ".join(found)


def read_page(session, url: str, title: str = "", follow: bool = True) -> tuple[str, str]:
    """(description, pay) of the posting at this address."""
    if m := re.match(r"https://drive\.google\.com/file/d/([^/]+)", url):
        url = f"https://drive.google.com/uc?export=download&id={m[1]}"
    r = get(session, url)
    text = file_text(r.content)
    if text is not None:
        return text, find_pay(text)
    soup = BeautifulSoup(r.content, "html.parser")
    pdfs = [(a.get_text(" "), urljoin(r.url, a["href"])) for a in soup.find_all("a", href=re.compile(r"(?i)\.pdf"))]
    everything = _soup_text(soup)
    data = _data_descriptions(r.text)
    pay = find_pay(everything) or find_pay(data) or find_pay(_embedded(r.text))
    main = soup.find("main") or soup.find(attrs={"role": "main"})
    text = clean(main.get_text(" ")) if main else ""
    text = text if len(text) > 400 else clean(everything)
    if len(data) > 400 and data[:80] not in text:
        text = data if len(text) < 400 else f"{text} {data}"
    if follow and (not pay or len(text) < 600):  # the page may only introduce an attached posting
        for text, link in pdfs:
            if len(_words(title) & _words(f"{text} {link}")) >= min(2, len(_words(title)) or 9):
                more, more_pay = read_page(session, link, follow=False)
                return f"{text} {more}", pay or more_pay
    return text, pay


def read_section(text: str, title: str, others: list[str]) -> tuple[str, str]:
    """(description, pay) between this job's title and the next job's, on a page listing several."""
    flat = re.sub(r"\s+", " ", text)
    low = flat.lower()
    start, longest = low.find(title.lower()), ""
    while title and start >= 0:
        body = start + len(title)
        ends = [p for o in others if (p := low.find(o.lower(), body)) >= 0]
        section = flat[body:min([*ends, body + 4000])].strip()
        pay = find_pay(section)
        if pay:
            return section, pay
        longest = max(longest, section, key=len)
        start = low.find(title.lower(), body)
    return longest, ""


def _adp(session, src, job):
    # its "requisitionDescription" holds the posting; the rest is codes, plus a salary range
    q = {k: v[0] for k, v in parse_qs(urlparse(job["url"]).query).items()}
    query = urlencode({"cid": q["cid"], "ccId": q["ccId"], "lang": "en_CA", "locale": "en_CA"})
    d = get(session, "https://workforcenow.adp.com/mascsr/default/careercenter/public/events/staffing/v1/"
                        f"job-requisitions/{q.get('jobId') or q['itemId']}?{query}").json()
    fields = (d.get("customFieldGroup") or {}).get("stringFields") or []
    salary = next((f.get("stringValue") for f in fields if f["nameCode"]["codeValue"] == "SalaryRange"), "") or ""
    return f"{d.get('requisitionDescription') or ''} | Salary: {salary}"


def _bamboohr(session, src, job):
    o = get(session, job["url"].rstrip("/") + "/detail").json()["result"]["jobOpening"]
    return f"Salary: {o.get('compensation') or ''} | {o.get('description') or ''}"


def _workday(session, src, job):
    m = re.match(r"https://([^./]+)(\.[^/]+)/(?:[a-z]{2}-[A-Z]{2}/)?([^/]+)/job/(.+)", job["url"])
    return get(session, f"https://{m[1]}{m[2]}/wday/cxs/{m[1]}/{m[3]}/job/{m[4]}").json()["jobPostingInfo"]["jobDescription"]


DETAIL = {"adp": _adp, "bamboohr": _bamboohr, "workday": _workday}


def _workable_all(session, src, jobs):
    data = get(session, f"https://apply.workable.com/api/v1/widget/accounts/{src['account']}?details=true").json()
    text = {r["url"]: r.get("description") or "" for r in data["jobs"]}
    return {j["id"]: _strip(text.get(j["url"], "")) for j in jobs}


def _brantford_all(session, src, jobs):
    r = get(session, "https://int.brantford.ca/API/HR/JobPostings/postings_govstack.json")
    rows = {}

    def walk(x):
        if isinstance(x, dict):
            if "JobPostingID" in x:
                rows[str(x["JobPostingID"])] = x
            x = list(x.values())
        if isinstance(x, list):
            for v in x:
                walk(v)
    walk(json.loads(r.content.decode("utf-8-sig")))
    out = {}
    for j in jobs:
        row = rows.get(parse_qs(urlparse(j["url"]).query)["jobID"][0], {})
        text = " ".join(_strip(v) for v in row.values() if isinstance(v, str) and len(v) > 30)
        lo, hi = (str(row.get(k) or "").strip(" $") for k in ("MinimumRateSalary", "MaximumRateSalary"))
        out[j["id"]] = (f"Salary: ${lo} to ${hi or lo} | " if lo else "") + text
    return out


WHOLE_SOURCE = {"workable": _workable_all, "brantford": _brantford_all}

# ---- Filling in the job list -------------------------------------------------


def _wanted(j: dict, texts: dict) -> bool:
    return bool(j.get("active") and not j.get("duplicate_of") and not j.get("student") and not (j.get("read") and j["id"] in texts)
                and j.get("read_tries", 0) < MAX_TRIES)


def _read_site(jobs: list[dict], texts: dict, sources: dict, shared: dict, today: str, deadline: float) -> None:
    session = make_session()
    pages: dict[str, str] = {}
    failures = 0

    finished = set()

    def done(j, text, pay):
        finished.add(j["id"])
        j["read"] = today
        texts[j["id"]] = clean(unicodedata.normalize("NFKC", text))[:MAX_TEXT]
        if pay:
            j["pay"] = pay

    for j in jobs:
        if time.monotonic() > deadline or failures >= 4:  # the site is down or refusing: try next run
            return
        if j["id"] in finished:
            continue
        src = sources[j["source_id"]]
        try:
            page = urldefrag(j["url"])[0]
            if src["type"] in WHOLE_SOURCE:
                group = [x for x in jobs if x["source_id"] == src["id"]]
                for jid, text in WHOLE_SOURCE[src["type"]](session, src, group).items():
                    done(next(x for x in group if x["id"] == jid), text, find_pay(text))
            elif src["type"] in DETAIL:
                text = _strip(DETAIL[src["type"]](session, src, j))
                done(j, text, find_pay(text))
            elif len(shared[page]) > 1 or "#" in j["url"]:
                if page not in pages:
                    r = get(session, page)
                    text = file_text(r.content)
                    pages[page] = _soup_text(BeautifulSoup(r.content, "html.parser")) if text is None else text
                done(j, *read_section(pages[page], j["title"], [t for t in shared[page] if t != j["title"]]))
            else:
                done(j, *read_page(session, j["url"], j["title"]))
            failures = 0
        except Exception as e:  # a bonus: never let it sink the run
            failures += 1
            j["read_tries"] = j.get("read_tries", 0) + 1
            print(f"[read ] {j['source_id']:28} {type(e).__name__}: {str(e)[:120]}", flush=True)


def read_postings(jobs: list[dict], texts: dict[str, str], sources: list[dict], reached: set[str], today: str,
                  budget: float = BUDGET) -> int:
    """Open the postings not read yet, on the sources reached in this run. Adds `pay` to
    the jobs and descriptions to `texts`; returns how many were read."""
    by_id = {s["id"]: s for s in sources}
    shared: dict[str, list[str]] = {}
    for j in jobs:
        if j.get("active"):
            shared.setdefault(urldefrag(j["url"])[0], []).append(j["title"])
    sites: dict[str, list[dict]] = {}
    for j in jobs:
        if j["source_id"] in reached and j["source_id"] in by_id and _wanted(j, texts):
            sites.setdefault(urlparse(j["url"]).netloc, []).append(j)
    deadline = time.monotonic() + budget
    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(lambda g: _read_site(g, texts, by_id, shared, today, deadline),
                      sorted(sites.values(), key=len, reverse=True)))
    return sum(1 for g in sites.values() for j in g if j["id"] in texts)
