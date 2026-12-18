from scraper.models import Job
from scraper.run import merge, new_jobs_markdown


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
