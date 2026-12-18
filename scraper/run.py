"""Scrape every enabled source, merge with history, write the site data.

Usage:
  python -m scraper.run                 # all enabled sources
  python -m scraper.run --only toronto  # one or more source ids (comma-separated)
  python -m scraper.run --dry-run       # print results, write nothing

Outputs (all under docs/data/, served by GitHub Pages):
  jobs.json    every job ever seen in the last RETAIN_DAYS, with first_seen/last_seen/active
  status.json  per-source health from the latest run
And new_jobs.md in the repo root: today's new postings in the watched fields
(used by the workflow to open a GitHub issue, which emails you).
"""
from __future__ import annotations

import argparse
import json
import sys
import traceback
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import yaml

from .adapters import ADAPTERS
from .classify import categorize
from .http import make_session

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "docs" / "data"
RETAIN_DAYS = 60
WATCHED = ["IT", "HR"]  # fields reported in new_jobs.md


def load_sources(path: Path = ROOT / "sources.yaml") -> list[dict]:
    cfg = yaml.safe_load(path.read_text())
    return cfg["sources"]


def scrape_all(sources: list[dict], only: set[str] | None = None):
    session = make_session()
    results, status = {}, {}
    for src in sources:
        if only and src["id"] not in only:
            continue
        if not only and not src.get("enabled", True):
            continue
        started = datetime.now(timezone.utc)
        try:
            jobs = ADAPTERS[src["type"]](session, src)
            for j in jobs:
                j.categories = categorize(j.title, j.department)
            results[src["id"]] = jobs
            state = "ok" if jobs else "empty"
            status[src["id"]] = {"state": state, "count": len(jobs), "error": ""}
            print(f"[{state:5}] {src['id']:28} {len(jobs):4} jobs", flush=True)
        except Exception as e:  # one broken source must never sink the run
            status[src["id"]] = {"state": "error", "count": 0,
                                 "error": f"{type(e).__name__}: {e}"[:300]}
            print(f"[error] {src['id']:28} {type(e).__name__}: {e}", flush=True)
            traceback.print_exc(limit=2, file=sys.stdout)
        status[src["id"]].update({
            "employer": src["employer"], "type": src["type"],
            "home": src.get("home") or src.get("url") or src.get("base", ""),
            "seconds": round((datetime.now(timezone.utc) - started).total_seconds(), 1),
        })
    return results, status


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
            else:
                d["first_seen"] = today
                new.append(d)
            d["last_seen"] = today
            d["active"] = True
            jobs[d["id"]] = d
        if scraped:  # only retire jobs when the source actually returned something
            for jid, d in jobs.items():
                if d["source_id"] == source_id and jid not in seen_ids and d.get("active"):
                    d["active"] = False
                    d["removed"] = today
    cutoff = (date.fromisoformat(today) - timedelta(days=RETAIN_DAYS)).isoformat()
    jobs = {k: v for k, v in jobs.items() if v.get("active") or v.get("last_seen", today) >= cutoff}
    return jobs, new


def new_jobs_markdown(new: list[dict], today: str) -> str:
    watched = [j for j in new if set(j["categories"]) & set(WATCHED)]
    if not watched:
        return ""
    lines = [f"New {' / '.join(WATCHED)} postings found {today}:", ""]
    for j in sorted(watched, key=lambda j: (j["categories"], j["employer"], j["title"])):
        extra = f" — closes {j['closes']}" if j.get("closes") else ""
        lines.append(f"- **[{', '.join(j['categories'])}]** [{j['title']}]({j['url']}) "
                     f"— {j['employer']}{extra}")
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    only = {s.strip() for s in args.only.split(",") if s.strip()} or None

    sources = load_sources()
    results, status = scrape_all(sources, only)
    if args.dry_run:
        for sid, jobs in results.items():
            for j in jobs[:15]:
                print(f"  {sid}: {j.title} | {j.location} | {j.posted} | {j.categories} | {j.url}")
        return 0

    DATA.mkdir(parents=True, exist_ok=True)
    jobs_path, status_path = DATA / "jobs.json", DATA / "status.json"
    existing = {}
    if jobs_path.exists():
        existing = {j["id"]: j for j in json.loads(jobs_path.read_text())["jobs"]}
    today = date.today().isoformat()
    merged, new = merge(existing, results, today)

    # keep the status of sources that weren't run this time (e.g. --only)
    old_status = json.loads(status_path.read_text())["sources"] if status_path.exists() else {}
    old_status.update(status)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    jobs_path.write_text(json.dumps({
        "updated": now,
        "jobs": sorted(merged.values(), key=lambda j: (j["first_seen"], j["posted"]), reverse=True),
    }, indent=1, ensure_ascii=False))
    status_path.write_text(json.dumps({"updated": now, "sources": old_status}, indent=1,
                                      ensure_ascii=False))
    # On the very first run everything is "new"; don't send a giant notification.
    first_run = not existing
    (ROOT / "new_jobs.md").write_text("" if first_run else new_jobs_markdown(new, today))

    ok = sum(1 for s in status.values() if s["state"] == "ok")
    print(f"\n{ok}/{len(status)} sources OK, {len(new)} new jobs, "
          f"{sum(1 for j in merged.values() if j['active'])} active total")
    return 0


if __name__ == "__main__":
    sys.exit(main())
