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


def test_njoyn_uses_permanent_links():
    j, = feeds.parse_njoyn(src(base="https://bwg.njoyn.com/CL", clid=124493), """<table>
      <tr><th><a href="javascript:sortby('jobid ')">Job Number</a></th><th>Job Title</th><th>Category</th><th>Closing Date</th></tr>
      <tr><td><a href="xweb.asp?tbtoken=SECRET&clid=124493&Page=JobDetails&Jobid=J1226-0026&lang=1">J1226-0026</a></td>
          <td>Facility Labourer</td><td>Leisure</td><td>January 30, 2027</td></tr></table>""")
    assert j.url == "https://bwg.njoyn.com/CL/xweb/xweb.asp?clid=124493&page=jobdetails&jobid=J1226-0026"
    assert (j.title, j.department, j.closes) == ("Facility Labourer", "Leisure", "2027-01-30")


def test_taleo():
    j, = feeds.parse_taleo(src(org="T", cws=45), """<div class="oracletaleocwsv2-accordion-head-info"><h4>
      <a class="viewJobLink" href="https://tre.tbe.taleo.net/x?rid=4832">Aquatics - Summer 2027</a></h4>
      <div>Recreation and Culture</div><div>Part Time</div><div>1/31/27</div></div>
      <a class="viewJobLink" href="https://tre.tbe.taleo.net/x?rid=4832">View</a>""")
    assert (j.title, j.department, j.closes) == ("Aquatics - Summer 2027", "Recreation and Culture", "2027-01-31")


def test_workable():
    j, = feeds.parse_workable(src(account="n"), {"jobs": [{"title": "Clerk", "url": "https://apply.workable.com/j/1",
                                                          "city": "Simcoe", "department": "Parks", "published_on": "2026-12-01"}]})
    assert (j.location, j.posted) == ("Simcoe", "2026-12-01")


def test_astro():
    props = '{"jobs":[1,[[0,{"path":[0,"/clerk-CA-1-en"],"context":[0,{"title":[0,"Clerk"],"jobPath":[0,"/clerk-CA-1-en"]}]}]]]}'
    j, = feeds.parse_astro(src(url="https://careers.barrie.ca/search/?q="),
                           f"<astro-island props='{props}'></astro-island>")
    assert (j.title, j.url) == ("Clerk", "https://careers.barrie.ca/careers/clerk-CA-1-en/")


@pytest.mark.parametrize("title,tags", [
    ("Lifeguard (Talent Pool)", []), ("Talent Acquisition Advisor", ["HR"]), ("Assistant Programmer - Youth", []),
    ("Programmer Analyst", ["IT"]), ("School Crossing Guard (database)", []), ("Database Administrator", ["IT"]),
    ("Summer Student Recruitment", ["Student"]), ("Recruitment Specialist", ["HR"]), ("I.T. Security Coordinator", ["IT"]),
    ("Student Assistant, Information Systems", ["IT", "Student"]), ("Web & Digital Experience Specialist", ["IT"]),
    ("Deputy Chief Technology Officer, Project Delivery", ["IT"]), ("Health & Safety Intern", ["Student", "HR"]), ("Water Systems Engineer", [])])
def test_watched_field_tags(title, tags):
    assert categorize(title) == tags


def test_job_id_clutter_removed():
    from scraper.adapters.common import make_job
    assert make_job(src(), title="Job ID #32399: Business Application Specialist", url="u").title == "Business Application Specialist"
    assert make_job(src(), title="Director of Development - Job ID #2743", url="u").title == "Director of Development"
