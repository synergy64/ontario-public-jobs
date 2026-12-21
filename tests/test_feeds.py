"""JSON feed adapters, using trimmed copies of live responses from 2026-12-21."""
import pytest

from scraper.adapters import ADAPTERS, feeds, links
from scraper.classify import categorize
from scraper.run import load_sources


def src(**kw):
    return {"id": "x", "employer": "X", **kw}


def test_every_source_has_an_adapter_and_unique_id():
    sources = load_sources()
    assert all(s["type"] in ADAPTERS for s in sources)
    assert len({s["id"] for s in sources}) == len(sources)


@pytest.mark.parametrize("stamp,day", [
    ("2027-02-13T04:59:00+00:00", "2027-02-12"), ("2026-12-21T14:33:52.323Z", "2026-12-21"),
    ("2026-12-16T21:20:00", "2026-12-16"), ("", ""), (None, "")])
def test_local_date(stamp, day):
    assert feeds.local_date(stamp) == day


def test_ukg():
    j, = feeds.parse_ukg(src(url="https://recruiting.ultipro.ca/C/JobBoard/G/"), {"opportunities": [{
        "Id": "5e30", "Title": "Operator", "JobCategoryName": "UNIFOR 2003",
        "Locations": [{"Address": {"City": "Enniskillen"}}], "PostedDate": "2026-12-21T14:33:52.323Z"}]})
    assert j.url == "https://recruiting.ultipro.ca/C/JobBoard/G/OpportunityDetail?opportunityId=5e30"
    assert (j.location, j.posted) == ("Enniskillen", "2026-12-21")


def test_dayforce():
    j, = feeds.parse_dayforce(src(namespace="stthomas"), {"jobPostings": [{
        "jobPostingId": 8142, "jobTitle": "Lifeguard", "postingLocations": [{"cityName": "St. Thomas"}],
        "postingStartTimestampUTC": "2026-12-21T05:00:00+00:00",
        "postingExpiryTimestampUTC": "2027-02-13T04:59:00+00:00"}]})
    assert j.url.endswith("/en-CA/stthomas/CANDIDATEPORTAL/jobs/8142")
    assert (j.posted, j.closes) == ("2026-12-21", "2027-02-12")


def test_adp():
    row = {"itemID": "9206_69", "requisitionTitle": "Seasonal", "postDate": "2026-12-16T21:20:00",
           "requisitionLocations": [{"address": {"cityName": "Sarnia"}}],
           "customFieldGroup": {"stringFields": [
               {"nameCode": {"codeValue": "ExternalJobID"}, "stringValue": "959161"}]}}
    other = {**row, "itemID": "9206_70", "customFieldGroup": {}}
    a, b = feeds.parse_adp(src(cid="abc"), {"jobRequisitions": [row, other]})
    assert "cid=abc" in a.url and "jobId=959161" in a.url and a.location == "Sarnia"
    assert "itemId=9206_70" in b.url


def test_avanti():
    j, = feeds.parse_avanti(src(base="https://t.myavanti.ca/careers"), {"items": [{
        "Job": "2024-042 ", "Title": "Supply Staff", "Location": "A,  B", "ClosingDate": "", "Category": "GENERAL  "}]})
    assert j.url == "https://t.myavanti.ca/careers/Job/Details/2024-042" and j.department == "GENERAL"


def test_talentpool():
    s = src(base="https://w.talentpoolbuilder.com")
    html = '<script>var a={};</script><script type="application/json">{"cpId":328,"brands":"1, 2"}</script>'
    assert feeds.talentpool_config(html)["cpId"] == 328
    j, = feeds.parse_talentpool(s, {"jobs": [{
        "id": 114489, "campaign_id": 302341, "job_title": "Coordinator, Inclusion – Camp", "city": "Waterloo",
        "campaign_start": "Dec 14, 2026", "campaign_end": "Jan 4, 2027"}]})
    assert j.url == "https://w.talentpoolbuilder.com/Coordinator-Inclusion-Camp/302341/?l=en-ca"
    assert (j.posted, j.closes) == ("2026-12-14", "2027-01-04")


def test_successfactors_api():
    j, = feeds.parse_successfactors_api(src(base="https://jobs.kitchener.ca"), {"jobSearchResult": [{"response": {
        "id": "1156", "unifiedStandardTitle": "Database Administrator", "unifiedUrlTitle": "Database-Administrator",
        "jobLocationShort": ["Kitchener, ON, CAN, N2G 4G7<br/>"], "unifiedStandardStart": "12/3/26",
        "unifiedStandardEnd": "12/25/26", "division_obj": ["COR-Technology"]}}]})
    assert j.url == "https://jobs.kitchener.ca/job/Database-Administrator/1156-en_US"
    assert (j.location, j.posted, j.closes) == ("Kitchener", "2026-12-03", "2026-12-25")


def test_successfactors_api_repeats_until_complete(monkeypatch):
    class Reply:
        text = 'var CSRFToken = "t";'

        def __init__(self, ids=()):
            self.ids = ids

        def raise_for_status(self):
            pass

        def json(self):
            return {"totalJobs": 3, "jobSearchResult": [
                {"response": {"id": i, "unifiedStandardTitle": f"Job {i}"}} for i in self.ids]}

    pages = iter([("1", "2"), ("2",), (), ("3", "1")])  # first pass repeats 2 and misses 3

    class Session:
        def post(self, *a, **k):
            return Reply(next(pages))

    monkeypatch.setattr(feeds, "get", lambda *a, **k: Reply())
    monkeypatch.setattr(feeds, "DELAY", 0)
    jobs = feeds.scrape_successfactors_api(Session(), src(base="https://jobs.kitchener.ca"))
    assert sorted(j.title for j in jobs) == ["Job 1", "Job 2", "Job 3"]


def test_brantford():
    j, = feeds.parse_brantford(src(), {"Values": {"fire": [{
        "positionTitle": "Probationary Firefighter", "jobID": "2787", "closingDate": "20261231", "department": "Fire"}],
        "student": []}})
    assert j.url.endswith("?jobID=2787&jobType=fire") and j.closes == "2026-12-31"


def test_municipalworld_keeps_one_province():
    row = {"title": "Clerk &#8211; Deputy", "company_name": "Town of A", "location": "A", "province": "Ontario",
           "permalink": "https://m/1", "post_date": "2026-12-21 15:35:56", "career_application_deadline": "2026-12-31"}
    jobs = feeds.parse_municipalworld(src(), {"featured": [row], "jobs": [
        row, {**row, "permalink": "https://m/2", "province": "Alberta"}]})
    assert [(j.title, j.employer, j.closes) for j in jobs] == [("Clerk – Deputy", "Town of A", "2026-12-31")]


def test_links_context_keeps_listings_apart():
    html = "".join(f'<div class="item"><h3><a href="/p/{i}">Job number {i}</a></h3><i class="d">December {i}, 2026</i></div>'
                   for i in (7, 8))
    jobs = links.parse_page(src(link_pattern=r"/p/\d+", context=".item", selectors={"posted": ".d"}),
                            f"<div>{html}</div>", "https://e.ca/")
    assert [j.posted for j in jobs] == ["2026-12-07", "2026-12-08"]


def test_tagging_false_positives():
    assert categorize("Volunteer Probationary Firefighter - 2027 Recruitment") == []
    assert categorize("Water Systems Engineer (Engineer)") == []
    assert categorize("Activity Programmer - Neighbourhood Hubs") == []
    assert categorize("Registered Practical Nurse (ongoing recruitment)") == []
    assert categorize("Database Administrator") == ["IT"]
