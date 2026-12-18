"""Figure out which hiring platform a careers page uses.

  python scripts/probe.py https://www.brampton.ca/.../Careers.aspx [more urls]
  python scripts/probe.py --candidates        # every `candidates:` entry in sources.yaml

Fetches the page plus up to 5 job-looking links on it, then reports platform
signatures (Workday, iCIMS, SuccessFactors, Taleo, ADP, Dayforce, ...) and the
most promising job-listing links, so a source entry can be written.
Writes a Markdown table to $GITHUB_STEP_SUMMARY when run in Actions.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yaml  # noqa: E402
from bs4 import BeautifulSoup  # noqa: E402

from scraper.adapters.common import absolute, clean  # noqa: E402
from scraper.http import get, make_session  # noqa: E402

SIGNATURES = {
    "workday": r"myworkdayjobs\.com|myworkdaysite\.com",
    "icims": r"\.icims\.com",
    "successfactors": r"successfactors|jobs2web|jobTitle-link|class=\"data-row|rmkcdn",
    "taleo": r"taleo\.net",
    "adp": r"workforcenow\.adp\.com|recruiting\.adp\.com",
    "dayforce": r"dayforcehcm\.com",
    "ukg": r"ultipro\.(?:com|ca)|ukg\.net|recruiting\.ultipro",
    "njoyn": r"njoyn\.com",
    "neogov": r"governmentjobs\.com|schooljobs\.com",
    "jazzhr": r"applytojob\.com",
    "bamboohr": r"bamboohr\.com",
    "greenhouse": r"greenhouse\.io",
    "lever": r"lever\.co",
    "smartrecruiters": r"smartrecruiters\.com",
    "jobvite": r"jobvite\.com",
    "peoplesoft": r"psc/|/psp/|HRS_CE|PeopleSoft",
    "oracle-hcm": r"oraclecloud\.com/hcmUI|fa\.\w+\.oraclecloud",
    "silkroad": r"silkroad\.com",
    "civicjobs": r"civicjobs\.ca",
    "pdf-postings": r"href=\"[^\"]+\.pdf\"",
    "rss-feed": r"application/rss\+xml|/rss",
}
JOBLINK = re.compile(r"(?i)job|career|posting|opportunit|employment|vacanc|recruit")


def probe(session, url: str) -> dict:
    out = {"url": url, "platforms": set(), "links": [], "error": ""}
    try:
        r = get(session, url)
    except Exception as e:
        out["error"] = f"{type(e).__name__}: {e}"[:200]
        return out
    pages = [(r.url, r.text)]
    soup = BeautifulSoup(r.text, "html.parser")
    host = urlparse(r.url).netloc
    cands = []
    for a in soup.find_all("a", href=True):
        href = absolute(r.url, a["href"])
        text = clean(a.get_text())
        if JOBLINK.search(href + " " + text) and href.startswith("http"):
            cands.append((href, text))
    cands = list(dict.fromkeys(cands))
    out["links"] = cands[:25]
    # follow external links (likely the ATS) first, then same-site ones
    follow = sorted(cands, key=lambda c: urlparse(c[0]).netloc == host)[:5]
    for href, _ in follow:
        try:
            rr = get(session, href)
            pages.append((rr.url, rr.text))
        except Exception:
            pass
    for page_url, html in pages:
        blob = page_url + "\n" + html
        for name, pat in SIGNATURES.items():
            if re.search(pat, blob, re.I):
                out["platforms"].add(name)
    return out


def main(argv: list[str]) -> int:
    if argv and argv[0] == "--candidates":
        cfg = yaml.safe_load((Path(__file__).resolve().parent.parent / "sources.yaml").read_text())
        targets = [(c["name"], c["url"]) for c in cfg.get("candidates", [])]
    else:
        targets = [(u, u) for u in argv]
    if not targets:
        print(__doc__)
        return 1
    session = make_session()
    rows = []
    for name, url in targets:
        res = probe(session, url)
        plats = ", ".join(sorted(res["platforms"])) or "-"
        print(f"\n=== {name}\n    {url}\n    platforms: {plats}")
        if res["error"]:
            print(f"    ERROR: {res['error']}")
        for href, text in res["links"][:12]:
            print(f"    link: {text[:60]!r} -> {href}")
        rows.append((name, url, plats, res["error"], res["links"][:3]))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write("| Employer | Platforms | Top job links / error |\n|---|---|---|\n")
            for name, url, plats, err, links in rows:
                detail = err or "<br>".join(f"[{t[:40] or h}]({h})" for h, t in links)
                f.write(f"| [{name}]({url}) | {plats} | {detail} |\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
