from pathlib import Path

from scraper.adapters import successfactors, icims, links, rss, workday
from scraper.classify import categorize
from scraper.dates import parse_date

FX = Path(__file__).parent / "fixtures"


def read(name):
    return (FX / name).read_text()


def test_successfactors_html():
    src = {"id": "toronto", "employer": "City of Toronto"}
    jobs = successfactors.parse_search_page(src, read("successfactors_search.html"),
                                            "https://jobs.toronto.ca/jobsatcity/search/")
    assert len(jobs) == 2
    j = jobs[0]
    assert j.title == "Senior Systems Integrator, Technology Services"
    assert j.url.startswith("https://jobs.toronto.ca/jobsatcity/job/")
    assert j.posted == "2026-12-15"
    assert j.department == "Technology Services"
    assert j.location.startswith("Toronto")


def test_successfactors_feed():
    src = {"id": "mississauga", "employer": "City of Mississauga"}
    jobs = rss.items_to_jobs(src, rss.parse_feed(read("successfactors_feed.xml")))
    assert [j.title for j in jobs] == ["Human Resources Business Partner", "Arborist"]
    assert jobs[0].location == "Mississauga, ON, CA, L5B 3C1"
    assert jobs[0].posted == "2026-12-16"


def test_icims():
    src = {"id": "peel", "employer": "Region of Peel"}
    jobs = icims.parse_page(src, read("icims_search.html"),
                            "https://careers-peelregion.icims.com/jobs/search?pr=0&in_iframe=1")
    assert len(jobs) == 2
    j = jobs[0]
    assert j.title == "Network Analyst"
    assert "in_iframe" not in j.url
    assert j.location == "CA-ON-Brampton"
    assert j.department == "Digital and Information Services"
    assert j.posted == "2026-12-17"


def test_links_table():
    src = {"id": "ops", "employer": "Ontario Public Service",
           "link_pattern": r"(?i)Preview\.aspx\?.*JobID=\d+",
           "columns": {"department": 1, "location": 2, "closes": 3}}
    jobs = links.parse_page(src, read("gojobs_search.html"), "https://www.gojobs.gov.on.ca/Search.aspx")
    assert [j.title for j in jobs] == ["Senior Cloud Architect", "Labour Relations Advisor"]
    assert jobs[0].closes == "2027-01-05"
    assert jobs[0].department.startswith("Ministry")
    assert jobs[1].closes == "2026-12-31"


def test_links_aggregator():
    src = {"id": "amo", "employer": "Various (AMO)", "employer_from_text": True,
           "link_pattern": r"(?i)amo\.on\.ca/system/files/assets/job/file/.+\.pdf$"}
    jobs = links.parse_page(src, read("amo_jobs.html"), "https://www.amo.on.ca/jobs")
    assert len(jobs) == 2
    assert jobs[0].employer == "County of Lambton"
    assert jobs[0].closes == "2027-01-08"
    assert jobs[1].employer == "Town of Cobourg"
    assert jobs[1].closes == "2026-12-30"


def test_workday(monkeypatch):
    calls = []

    def fake_post(session, url, payload):
        calls.append((url, payload["offset"]))
        return {"total": 1, "jobPostings": [
            {"title": "HRIS Analyst", "externalPath": "/job/Vaughan/HRIS-Analyst_R123",
             "locationsText": "Vaughan", "postedOn": "Posted 3 Days Ago"}]}

    monkeypatch.setattr(workday, "post_json", fake_post)
    src = {"id": "wd", "employer": "Test", "url": "https://acme.wd3.myworkdayjobs.com/en-US/Careers"}
    jobs = workday.scrape(None, src)
    assert calls[0][0] == "https://acme.wd3.myworkdayjobs.com/wday/cxs/acme/Careers/jobs"
    assert jobs[0].url == "https://acme.wd3.myworkdayjobs.com/en-US/Careers/job/Vaughan/HRIS-Analyst_R123"
    assert jobs[0].posted


def test_dates():
    assert parse_date("Dec 15, 2026") == "2026-12-15"
    assert parse_date("Closing date: January 8, 2027") == "2027-01-08"
    assert parse_date("Wed, 16 Dec 2026 05:00:00 GMT") == "2026-12-16"
    assert parse_date("2026-12-01") == "2026-12-01"
    assert parse_date("Friday, December 31, 2026") == "2026-12-31"
    assert parse_date("nothing") == ""


def test_classify():
    assert categorize("Senior Systems Integrator", "Technology Services") == ["IT"]
    assert categorize("Talent Acquisition Specialist") == ["HR"]
    assert categorize("HRIS Analyst") == ["IT", "HR"]
    assert categorize("Recreation Programmer") == []
    assert categorize("Arborist") == []


def test_links_generic_view_job_titles():
    src = {"id": "amcto", "employer": "Various", "employer_from_text": True,
           "link_pattern": r"(?i)amcto\.com/node/\d+$"}
    jobs = links.parse_page(src, read("amcto_board.html"), "https://www.amcto.com/job-board")
    assert [j.title for j in jobs] == ["Manager of Information Technology", "Human Resources Generalist"]
    assert jobs[0].employer == "City of Windsor"
    assert jobs[0].closes == "2027-01-04"
    assert jobs[1].employer == "Township of Mulmur"


def test_classify_real_titles():
    assert categorize("Intermediate Systems Dev/Integrator - AppSec") == ["IT"]
    assert categorize("Administrator, Corporate Radio System") == ["IT"]
    assert categorize("Coordinator, Health & Safety") == ["HR"]
    assert categorize("SR CONSULTANT HUMAN RIGHTS EDHR") == ["HR"]
    assert categorize("PEOPLE SERVICES CONSULTANT") == ["HR"]
    assert categorize("Senior Engineer, Infrastructure Projects") == []
    assert categorize("Public Health Inspector") == []


# ---- Fixtures saved from the live sites on 2026-12-21 ----------------------

def test_amcto_live_page():
    import yaml
    src = next(s for s in yaml.safe_load(open("sources.yaml"))["sources"] if s["id"] == "amcto-job-board")
    jobs = links.parse_page(src, read("amcto_live.html"),
                            "https://www.amcto.com/membership-municipal-careers/municipal-careers/job-board")
    assert len(jobs) >= 10
    j = jobs[0]
    assert j.title == "Chief Building Official/By-Law Enforcement Officer"
    assert j.employer == "Municipality of Red Lake"
    assert j.closes == "2026-12-24"
    assert all(x.title != "View Job" for x in jobs)


def test_toronto_tiles_live_page():
    src = {"id": "toronto", "employer": "City of Toronto"}
    jobs = successfactors.parse_search_page(src, read("toronto_tiles_live.html"),
                                            "https://jobs.toronto.ca/jobsatcity/search/")
    assert len(jobs) == 25          # first page of 32; the scraper pages through the rest
    assert jobs[0].title == "INFECTION PREVENTION & CONTROL MANAGER"
    assert jobs[0].department == "Audit, Compliance & Inspections"
    assert sum(1 for j in jobs if j.posted) == 25


def test_mississauga_live_page():
    src = {"id": "mississauga", "employer": "City of Mississauga"}
    jobs = successfactors.parse_search_page(src, read("mississauga_live.html"), "https://jobs.mississauga.ca/search/")
    assert len(jobs) == 12
    assert jobs[0].title == "Mechanic, Transit" and jobs[0].posted == "2026-12-18"


def test_bamboohr():
    from scraper.adapters import bamboohr
    src = {"id": "ham", "employer": "City of Hamilton", "base": "https://cityofhamilton.bamboohr.com"}
    jobs = bamboohr.parse(src, {"result": [
        {"id": "812", "jobOpeningName": "Senior Business Analyst", "departmentLabel": "IT",
         "location": {"city": "Hamilton", "state": "Ontario"}, "isRemote": None}]})
    assert jobs[0].url == "https://cityofhamilton.bamboohr.com/careers/812"
    assert jobs[0].location == "Hamilton, Ontario"


def test_aspnet_form_fields():
    from scraper.adapters import aspnet_search
    html = """<form><input type=hidden name=__VIEWSTATE value=abc>
      <input type=text name=q><input type=checkbox name=c1 value=on checked>
      <input type=checkbox name=c2 value=on><select name=s><option value=1>a</option>
      <option value=2 selected>b</option></select>
      <input type=submit name="ctl00$MainContent$btnSearch" value=Search></form>"""
    d = aspnet_search.form_fields(html, "ctl00$MainContent$btnSearch")
    assert d == {"__VIEWSTATE": "abc", "q": "", "c1": "on", "s": "2", "ctl00$MainContent$btnSearch": "Search"}
