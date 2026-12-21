from scraper.dedupe import mark_duplicates
from scraper.models import Job
from datetime import datetime, timedelta, timezone

from scraper.run import blocked_sources, merge, merge_status, new_jobs_markdown


def J(title, src="a"):
    return Job(source_id=src, employer="Town", title=title, url=f"https://x/{title}",
               categories=["IT"] if "IT" in title else [])


def test_merge_lifecycle():
    jobs, new = merge({}, {"a": [J("IT One"), J("Two")]}, "2026-12-01")
    assert len(new) == 2 and all(j["active"] for j in jobs.values())

    jobs, new = merge(jobs, {"a": [J("IT One"), J("IT Three")]}, "2026-12-02")
    assert [n["title"] for n in new] == ["IT Three"]
    by = {j["title"]: j for j in jobs.values()}
    assert by["IT One"]["first_seen"] == "2026-12-01"
    assert by["Two"]["active"] is False and by["Two"]["removed"] == "2026-12-02"
    assert "IT Three" in new_jobs_markdown(new, "2026-12-02")


def test_failed_source_keeps_jobs():
    jobs, _ = merge({}, {"a": [J("IT One")]}, "2026-12-01")
    jobs, new = merge(jobs, {}, "2026-12-02")          # source errored: not in results
    assert all(j["active"] for j in jobs.values())
    jobs, new = merge(jobs, {"a": []}, "2026-12-03")   # source returned nothing
    assert all(j["active"] for j in jobs.values())


def test_old_removed_jobs_pruned():
    jobs, _ = merge({}, {"a": [J("Old")]}, "2026-01-01")
    jobs, _ = merge(jobs, {"a": [J("New")]}, "2026-01-02")
    jobs, _ = merge(jobs, {"a": [J("New")]}, "2026-04-01")
    assert [j["title"] for j in jobs.values()] == ["New"]


def test_emptied_source_retires_jobs_after_a_while():
    jobs, _ = merge({}, {"a": [J("Clerk")]}, "2026-12-01")
    jobs, _ = merge(jobs, {"a": []}, "2026-12-02")
    assert all(j["active"] for j in jobs.values())
    jobs, _ = merge(jobs, {"a": []}, "2026-12-03")
    assert not any(j["active"] for j in jobs.values())


def test_failing_source_drops_postings_past_their_closing_date():
    a, b = J("Closed"), J("Open")
    a.closes, b.closes = "2026-12-02", "2026-12-30"
    jobs, _ = merge({}, {"a": [a, b]}, "2026-12-01")
    jobs, _ = merge(jobs, {}, "2026-12-03")
    assert [j["title"] for j in jobs.values() if j["active"]] == ["Open"]


def test_duplicates_prefer_the_employer():
    def row(i, source, employer, title, closes=""):
        return {"id": i, "source_id": source, "employer": employer, "title": title, "closes": closes,
                "active": True, "first_seen": "2026-12-01", "categories": ["IT"], "url": "https://x/" + i}
    rows = [row("1", "board", "The Corporation of the Town of Milton", "IT Analyst (12 Month Contract)"),
            row("2", "milton", "Town of Milton", "IT Analyst"), row("3", "milton", "Town of Milton", "IT Analyst"),
            row("4", "board", "Region of Durham", "Planner"), row("5", "x", "Durham County", "Planner"),
            row("6", "board", "Town of Milton", "Mechanic")]
    mark_duplicates(rows, {"board"})
    assert {r["id"]: r.get("duplicate_of") for r in rows if r.get("duplicate_of")} == {"1": "2"}
    assert new_jobs_markdown(rows, "2026-12-01").count("IT Analyst") == 2


def test_unconfirmed_postings_expire():
    jobs, _ = merge({}, {"a": [J("Clerk")]}, "2026-12-01")
    jobs, _ = merge(jobs, {}, "2026-12-15")
    assert all(j["active"] for j in jobs.values())
    jobs, _ = merge(jobs, {}, "2026-12-16")
    assert not any(j["active"] for j in jobs.values())


def test_home_runs_cover_blocked_sources():
    now, on = datetime(2026, 12, 21, 8, tzinfo=timezone.utc), {"a", "b"}
    err, ok = {"state": "error", "count": 0}, {"state": "ok", "count": 3}
    s = merge_status({"gone": ok}, {"a": err, "b": ok}, on, now)
    assert set(s) == on and blocked_sources(s) == {"a"}
    s = merge_status(s, {"a": ok}, on, now, via_home=True)
    assert s["a"]["state"] == "ok" and blocked_sources(s) == {"a"}       # stays on the home list
    assert merge_status(s, {"a": err}, on, now + timedelta(hours=12))["a"]["state"] == "ok"
    assert merge_status(s, {"a": err}, on, now + timedelta(hours=40))["a"]["state"] == "error"
    assert blocked_sources(merge_status(s, {"a": ok}, on, now)) == set()  # GitHub can read it again
