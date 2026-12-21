"""Scrape every enabled source, merge with history, write the site data.

Usage:
  python -m scraper.run                 # all enabled sources
  python -m scraper.run --only toronto  # one or more source ids (comma-separated)
  python -m scraper.run --blocked       # only sources GitHub's servers can't reach (run from a Mac)
  python -m scraper.run --dry-run       # print results, write nothing

Outputs (all under docs/data/, served by GitHub Pages):
  jobs.json    every job ever seen in the last RETAIN_DAYS, with first_seen/last_seen/active
  text.json    descriptions of active postings, for the page's search
  status.json  per-source health from the latest run, plus known coverage gaps
And new_jobs.md in the repo root: today's new postings in the watched fields
(used by the workflow to open a GitHub issue, which emails you).
"""
from __future__ import annotations

import argparse
import json
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import yaml

from .adapters import ADAPTERS
from .classify import categorize, is_student
from .dedupe import mark_duplicates
from .details import read_postings
from .http import make_session

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "docs" / "data"
RETAIN_DAYS = 60
EMPTY_DAYS = 1    # a source must be empty this long before its old postings are retired
STALE_DAYS = 14   # unconfirmed this long (site failing or blocked) = assume it is gone
HOME_HOURS = 36   # how long a result from the home computer outranks a blocked one here
WORKERS = 24      # sites scraped at the same time
WATCHED = ["IT", "HR"]  # fields reported in new_jobs.md


def load_sources(path: Path = ROOT / "sources.yaml") -> list[dict]:
    cfg = yaml.safe_load(path.read_text())
    return cfg["sources"]


def load_gaps(path: Path = ROOT / "sources.yaml") -> list[dict]:
    return yaml.safe_load(path.read_text()).get("gaps", [])


def _site(src: dict) -> str:
    """Sources on the same site are scraped one after another, never together."""
    url = src.get("url") or src.get("base") or (src.get("urls") or [""])[0]
    return urlparse(url).netloc or src["type"]


def scrape_one(session, src: dict):
    started = datetime.now(timezone.utc)
    jobs = None
    try:
        jobs = ADAPTERS[src["type"]](session, src)
        for j in jobs:
            j.categories = categorize(j.title, j.department)
        state = {"state": "ok" if jobs else "empty", "count": len(jobs), "error": ""}
        print(f"[{state['state']:5}] {src['id']:28} {len(jobs):4} jobs", flush=True)
    except Exception as e:  # one broken source must never sink the run
        jobs = None
        state = {"state": "error", "count": 0, "error": f"{type(e).__name__}: {e}"[:300]}
        print(f"[error] {src['id']:28} {type(e).__name__}: {e}\n{traceback.format_exc(limit=-2)}", flush=True)
    return jobs, {
        **state, "employer": src["employer"], "type": src["type"],
        "home": src.get("home") or src.get("url") or (src.get("urls") or [""])[0] or src.get("base", ""),
        "seconds": round((datetime.now(timezone.utc) - started).total_seconds(), 1),
    }


def scrape_all(sources: list[dict], only: set[str] | None = None):
    chosen = [s for s in sources if (s["id"] in only if only else s.get("enabled", True))]
    sites: dict[str, list[dict]] = {}
    for src in chosen:
        sites.setdefault(_site(src), []).append(src)

    def scrape_site(group):
        session = make_session()
        return [(src["id"], *scrape_one(session, src)) for src in group]

    done = {}
    with ThreadPoolExecutor(WORKERS) as pool:
        # biggest groups first, so a long one isn't left running alone at the end
        for rows in pool.map(scrape_site, sorted(sites.values(), key=len, reverse=True)):
            done.update({sid: (jobs, status) for sid, jobs, status in rows})
    results = {s["id"]: done[s["id"]][0] for s in chosen if done[s["id"]][0] is not None}
    return results, {s["id"]: done[s["id"]][1] for s in chosen}


def blocked_sources(status: dict) -> set[str]:
    """Sources that failed in the last run, plus those a home computer has been covering."""
    return {k for k, v in status.items() if v["state"] == "error" or v.get("via") == "home"}


def merge_status(old: dict, new: dict, enabled: set[str], now: datetime, via_home: bool = False) -> dict:
    out = {k: v for k, v in old.items() if k in enabled}
    for k, v in new.items():
        prev = out.get(k, {})
        if via_home:
            if v["state"] == "error" and prev.get("via") != "home":
                continue  # fails from here too: leave it to the main run's report
            v = {**v, "via": "home", "checked": now.isoformat(timespec="seconds")}
        elif v["state"] == "error" and prev.get("via") == "home" and prev["state"] != "error" \
                and now - datetime.fromisoformat(prev["checked"]) < timedelta(hours=HOME_HOURS):
            continue  # blocked here as usual, but recently read from home
        out[k] = v
    return out


def merge(existing: dict[str, dict], results: dict[str, list], today: str) -> tuple[dict, list[dict]]:
    """Update history. Sources that errored keep their old jobs untouched."""
    jobs = dict(existing)
    new = []
    for source_id, scraped in results.items():
        seen_ids = set()
        for j in scraped:
            d = j.to_dict()
            seen_ids.add(d["id"])
            if d["id"] in jobs:
                old = jobs[d["id"]]
                d["first_seen"] = old.get("first_seen", today)
                # keep richer data if a later scrape lost a field
                for k in ("posted", "closes", "location", "department"):
                    if not d.get(k) and old.get(k):
                        d[k] = old[k]
                for k in ("pay", "read", "read_tries"):  # see details.py
                    if k in old:
                        d[k] = old[k]
            else:
                d["first_seen"] = today
                new.append(d)
            d["last_seen"] = today
            d["active"] = True
            jobs[d["id"]] = d
        # An empty result can be a hiccup, but small towns really do go down to zero
        # postings, so retire those once the source has stayed empty for a while.
        limit = (date.fromisoformat(today) - timedelta(days=EMPTY_DAYS)).isoformat()
        for jid, d in jobs.items():
            if d["source_id"] == source_id and jid not in seen_ids and d.get("active"):
                if scraped or d.setdefault("missing_since", today) <= limit:
                    d["active"] = False
                    d["removed"] = today
    stale = (date.fromisoformat(today) - timedelta(days=STALE_DAYS)).isoformat()
    for d in jobs.values():  # sources that are failing or gone can't tell us a posting closed
        if d.get("active") and (d.get("last_seen", today) < stale or (
                d.get("last_seen", today) < today and d.get("closes") and d["closes"] < today)):
            d["active"] = False
            d["removed"] = today
    cutoff = (date.fromisoformat(today) - timedelta(days=RETAIN_DAYS)).isoformat()
    jobs = {k: v for k, v in jobs.items() if v.get("active") or v.get("last_seen", today) >= cutoff}
    return jobs, new


def new_jobs_markdown(new: list[dict], today: str) -> str:
    watched = [j for j in new if set(j["categories"]) & set(WATCHED) and not j.get("duplicate_of") and not j.get("student")]
    if not watched:
        return ""
    lines = [f"New {' / '.join(WATCHED)} postings found {today}:", ""]
    for j in sorted(watched, key=lambda j: (j["categories"], j["employer"], j["title"])):
        extra = f" — {j['pay']}" if j.get("pay") else ""
        extra += f" — closes {j['closes']}" if j.get("closes") else ""
        lines.append(f"- **[{', '.join(j['categories'])}]** [{j['title']}]({j['url']}) "
                     f"— {j['employer']}{extra}")
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--blocked", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    only = {s.strip() for s in args.only.split(",") if s.strip()} or None

    sources = load_sources()
    enabled = {s["id"] for s in sources if s.get("enabled", True)}
    jobs_path, status_path = DATA / "jobs.json", DATA / "status.json"
    # keep the status of sources that aren't run this time (e.g. --only)
    old_status = json.loads(status_path.read_text())["sources"] if status_path.exists() else {}
    if args.blocked:
        only = blocked_sources(old_status) & enabled
        if not only:
            print("No blocked sources")
            return 0
    results, status = scrape_all(sources, only)
    if args.dry_run:
        for sid, jobs in results.items():
            for j in jobs[:15]:
                print(f"  {sid}: {j.title} | {j.location} | {j.posted} | {j.categories} | {j.url}")
        return 0

    DATA.mkdir(parents=True, exist_ok=True)
    existing = {}
    if jobs_path.exists():
        existing = {j["id"]: j for j in json.loads(jobs_path.read_text())["jobs"]}
    today = datetime.now(ZoneInfo("America/Toronto")).date().isoformat()
    merged, new = merge(existing, results, today)
    mark_duplicates(merged.values(), {s["id"] for s in sources if s.get("level") == "aggregator"})

    # `student` jobs stay in the data, so they aren't "new" every time, but are never shown or reported
    for d in merged.values():
        d["categories"] = categorize(d["title"], d.get("department", ""))
        if d["active"]:
            d["student"] = is_student(d["title"], d.get("department", ""))
    text_path = DATA / "text.json"
    texts = json.loads(text_path.read_text()) if text_path.exists() else {}
    read = read_postings(list(merged.values()), texts, sources, set(results), today)
    texts = {k: v for k, v in texts.items() if k in merged and merged[k]["active"] and not merged[k]["student"]}
    for d in merged.values():
        if d["active"]:
            d["student"] = is_student(d["title"], d.get("department", ""), texts.get(d["id"], ""))
    text_path.write_text(json.dumps(dict(sorted(texts.items())), indent=0, ensure_ascii=False))

    old_status = merge_status(old_status, status, enabled, datetime.now(timezone.utc), args.blocked)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    jobs_path.write_text(json.dumps({
        "updated": now,
        "jobs": sorted(merged.values(), key=lambda j: (j["first_seen"], j["posted"]), reverse=True),
    }, indent=1, ensure_ascii=False))
    status_path.write_text(json.dumps({"updated": now, "sources": old_status, "gaps": load_gaps()},
                                      indent=1, ensure_ascii=False))
    # On the very first run everything is "new"; don't send a giant notification.
    first_run = not existing
    (ROOT / "new_jobs.md").write_text("" if first_run else new_jobs_markdown(new, today))

    count = lambda state: sum(1 for s in status.values() if s["state"] == state)
    print(f"\n{len(status)} sources: {count('ok')} with postings, {count('empty')} empty, "
          f"{count('error')} failed; {len(new)} new jobs, "
          f"{sum(1 for j in merged.values() if j['active'])} active total; "
          f"{read} postings read, pay known for {sum(1 for j in merged.values() if j['active'] and j.get('pay'))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
