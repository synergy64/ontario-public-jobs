"""Hiring platforms that publish their job list as JSON.

One small `parse_*` (pure, tested) and `scrape_*` (network) pair per platform:
  ukg           url: https://recruiting.ultipro.ca/<CODE>/JobBoard/<guid>
  dayforce      namespace: stthomas   [board: CANDIDATEPORTAL]
  adp           cid: <guid>           [cc_id: 19000101_000001]
  avanti        base: https://townofstmarys.myavanti.ca/careers
  talentpool    base: https://cityofwaterloo.talentpoolbuilder.com
  successfactors_api  base: https://jobs.kitchener.ca   (newer SuccessFactors sites)
  brantford     (City of Brantford's own feed; no options)
  municipalworld  [province: Ontario]  (aggregator)
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from ..dates import parse_date
from ..http import DELAY, TIMEOUT, get, post_json
from .common import clean, dedupe, make_job

TORONTO = ZoneInfo("America/Toronto")
MAX_PAGES = 20


def local_date(stamp: str | None) -> str:
    """UTC timestamp -> Toronto calendar date ('2027-02-13T04:59Z' closes on the 12th)."""
    try:
        dt = datetime.fromisoformat((stamp or "").replace("Z", "+00:00"))
    except ValueError:
        return parse_date(stamp)
    return (dt.astimezone(TORONTO) if dt.tzinfo else dt).date().isoformat()


# ---- UKG / UltiPro ---------------------------------------------------------

def parse_ukg(src: dict, data: dict):
    base, jobs = src["url"].rstrip("/"), []
    for r in data.get("opportunities", []):
        addr = ((r.get("Locations") or [{}])[0] or {}).get("Address") or {}
        jobs.append(make_job(
            src, title=clean(r.get("Title")), url=f"{base}/OpportunityDetail?opportunityId={r['Id']}",
            location=clean(addr.get("City")), department=clean(r.get("JobCategoryName")),
            posted=local_date(r.get("PostedDate"))))
    return dedupe(jobs)


def scrape_ukg(session, src: dict):
    jobs, size = [], 50
    for page in range(MAX_PAGES):
        data = post_json(session, src["url"].rstrip("/") + "/JobBoardView/LoadSearchResults", {
            "opportunitySearch": {
                "Top": size, "Skip": page * size, "QueryString": "", "Filters": [],
                "OrderBy": [{"Value": "postedDateDesc", "PropertyName": "PostedDate", "Ascending": False}]},
            "matchCriteria": {"PreferredJobs": [], "Educations": [], "LicenseAndCertifications": [],
                              "Skills": [], "hasNoLicenses": False, "SkippedSkills": []}})
        jobs += parse_ukg(src, data)
        if (page + 1) * size >= data["totalCount"]:
            break
    return dedupe(jobs)


# ---- Dayforce --------------------------------------------------------------

def parse_dayforce(src: dict, data: dict):
    board, jobs = src.get("board", "CANDIDATEPORTAL"), []
    for r in data.get("jobPostings", []):
        loc = (r.get("postingLocations") or [{}])[0]
        jobs.append(make_job(
            src, title=clean(r.get("jobTitle")),
            url=f"https://jobs.dayforcehcm.com/en-CA/{src['namespace']}/{board}/jobs/{r['jobPostingId']}",
            location=clean(loc.get("cityName")), posted=local_date(r.get("postingStartTimestampUTC")),
            closes=local_date(r.get("postingExpiryTimestampUTC"))))
    return dedupe(jobs)


def scrape_dayforce(session, src: dict):
    ns, board = src["namespace"], src.get("board", "CANDIDATEPORTAL")
    host = "https://jobs.dayforcehcm.com"
    get(session, f"{host}/en-CA/{ns}/{board}")
    token = get(session, f"{host}/api/auth/csrf").json()["csrfToken"]
    jobs, start = [], 0
    for _ in range(MAX_PAGES):
        time.sleep(DELAY)
        r = session.post(f"{host}/api/geo/{ns}/jobposting/search", timeout=TIMEOUT,
                         headers={"X-CSRF-TOKEN": token},
                         json={"clientNamespace": ns, "jobBoardCode": board, "cultureCode": "en-CA",
                               "distanceUnit": 0, "paginationStart": start})
        r.raise_for_status()
        data = r.json()
        jobs += parse_dayforce(src, data)
        start += data["count"]
        if not data["count"] or start >= data["maxCount"]:
            break
    return dedupe(jobs)


# ---- ADP Workforce Now -----------------------------------------------------

def _adp_query(src: dict) -> dict:
    return {"cid": src["cid"], "ccId": src.get("cc_id", "19000101_000001"), "lang": "en_CA"}


def parse_adp(src: dict, data: dict):
    jobs = []
    for r in data.get("jobRequisitions", []):
        strings = (r.get("customFieldGroup") or {}).get("stringFields", [])
        ext = next((f.get("stringValue") for f in strings
                    if f["nameCode"]["codeValue"] == "ExternalJobID"), None)
        query = {**_adp_query(src), "type": "JS", "selectedMenuKey": "CareerCenter"}
        if ext:
            query["jobId"] = ext
        else:  # keep urls (and so job ids) distinct
            query["itemId"] = r["itemID"]
        loc = (r.get("requisitionLocations") or [{}])[0].get("address") or {}
        jobs.append(make_job(
            src, title=clean(r.get("requisitionTitle")), location=clean(loc.get("cityName")),
            url="https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html?" + urlencode(query),
            posted=local_date(r.get("postDate"))))
    return dedupe(jobs)


def scrape_adp(session, src: dict):
    jobs, size = [], 20
    for page in range(MAX_PAGES):
        q = {**_adp_query(src), "locale": "en_CA", "$top": size, "$skip": page * size}
        data = get(session, "https://workforcenow.adp.com/mascsr/default/careercenter/public/events/"
                            "staffing/v1/job-requisitions?" + urlencode(q)).json()
        jobs += parse_adp(src, data)
        if (page + 1) * size >= data["meta"]["totalNumber"]:
            break
    return dedupe(jobs)


# ---- Avanti ----------------------------------------------------------------

def parse_avanti(src: dict, data: dict):
    return dedupe([make_job(
        src, title=clean(r.get("Title")), location=clean(r.get("Location")),
        url=f"{src['base'].rstrip('/')}/Job/Details/{quote(r['Job'].strip())}",
        department=clean(r.get("Category")), closes=parse_date(r.get("ClosingDate")),
    ) for r in data.get("items", [])])


def scrape_avanti(session, src: dict):
    return parse_avanti(src, post_json(session, src["base"].rstrip("/") + "/Job/Jobs", {}))


# ---- TalentPoolBuilder -----------------------------------------------------

def talentpool_config(html: str) -> dict:
    for s in BeautifulSoup(html, "html.parser").find_all("script"):
        text = (s.string or "").strip()
        if text.startswith("{") and '"cpId"' in text:
            return json.loads(text)
    raise ValueError("career page settings not found")


def parse_talentpool(src: dict, data: dict):
    base, jobs = src["base"].rstrip("/"), []
    for r in data.get("jobs", []):
        title = clean(r.get("job_title"))
        slug = re.sub(r"[^A-Za-z0-9]+", "-", title).strip("-")
        jobs.append(make_job(
            src, title=title, url=f"{base}/{slug}/{r['campaign_id']}/?l=en-ca",
            location=clean(r.get("city")), department=clean(r.get("department_name")),
            posted=parse_date(r.get("campaign_start")), closes=parse_date(r.get("campaign_end"))))
    return dedupe(jobs)


def scrape_talentpool(session, src: dict):
    base = src["base"].rstrip("/")
    cfg = talentpool_config(get(session, base + "/").text)
    time.sleep(DELAY)
    # form-encoded on purpose: a JSON body is accepted but always returns zero jobs
    r = session.post(base + "/jbApi/v1/jobs/list", timeout=TIMEOUT, data={
        "brands": cfg["brands"], "type": cfg["type"], "timezone": cfg["timezone"],
        "cp_id": cfg["cpId"], "remote": 0, "language": "en-ca"})
    r.raise_for_status()
    return parse_talentpool(src, r.json())


# ---- SuccessFactors, newer sites whose search page is filled in by an API ---

def _us_date(text: str | None) -> str:
    try:
        return datetime.strptime(text or "", "%m/%d/%y").date().isoformat()
    except ValueError:
        return ""


def parse_successfactors_api(src: dict, data: dict):
    base, jobs = src["base"].rstrip("/"), []
    for item in data.get("jobSearchResult", []):
        r = item["response"]
        places = r.get("jobLocationShort") or []
        jobs.append(make_job(
            src, title=clean(r.get("unifiedStandardTitle")),
            url=f"{base}/job/{r.get('unifiedUrlTitle') or 'job'}/{r['id']}-en_US",
            location="Multiple locations" if len(places) > 1 else clean((places or [""])[0].split(",")[0]),
            department=clean((r.get("division_obj") or [""])[0]),
            posted=_us_date(r.get("unifiedStandardStart")), closes=_us_date(r.get("unifiedStandardEnd"))))
    return dedupe(jobs)


def scrape_successfactors_api(session, src: dict):
    base = src["base"].rstrip("/")
    token = re.search(r'CSRFToken\s*=\s*"([^"]+)"', get(session, base + "/search/?q=").text)
    if not token:
        raise ValueError("CSRF token not found on search page")

    def fetch(page: int, sort: str) -> dict:
        time.sleep(DELAY)
        r = session.post(base + "/services/recruiting/v1/jobs", timeout=TIMEOUT,
                         headers={"X-CSRF-Token": token[1]},
                         json={"locale": "en_US", "pageNumber": page, "sortBy": sort, "keywords": "",
                               "location": "", "facetFilters": {}, "brand": "", "skills": [],
                               "categoryId": 0, "alertId": "", "rcmCandidateId": ""})
        r.raise_for_status()
        return r.json()

    # The site's order shifts between requests, so one pass can repeat some jobs
    # and skip others. Go round again until we hold as many as it says it has.
    jobs, total = [], 0
    for sort in ("date", "", "date", "", "date"):
        for page in range(MAX_PAGES):
            data = fetch(page, sort)
            total = data.get("totalJobs", 0)
            batch = parse_successfactors_api(src, data)
            jobs = dedupe(jobs + batch)
            if not batch or len(jobs) >= total:
                break
        if len(jobs) >= total:
            return jobs
    print(f"  {src['id']}: site reports {total} jobs, found {len(jobs)}")
    return jobs


# ---- City of Brantford -----------------------------------------------------

def parse_brantford(src: dict, data: dict):
    jobs = []
    for kind, rows in data["Values"].items():
        for r in rows or []:
            d = r.get("closingDate") or ""
            jobs.append(make_job(
                src, title=clean(r.get("positionTitle")), location="Brantford",
                url="https://www.brantford.ca/your-government/careers/current-opportunities/job-profile"
                    f"?jobID={r['jobID']}&jobType={kind}",
                department=clean(r.get("department")),
                closes=f"{d[:4]}-{d[4:6]}-{d[6:]}" if re.fullmatch(r"\d{8}", d) else parse_date(d)))
    return dedupe(jobs)


def scrape_brantford(session, src: dict):
    r = get(session, "https://int.brantford.ca/API/HR/JobPostings/listings_summary_govstack.json")
    return parse_brantford(src, json.loads(r.content.decode("utf-8-sig")))


# ---- Municipal World (aggregator) ------------------------------------------

def parse_municipalworld(src: dict, data: dict):
    jobs = []
    for r in data.get("featured", []) + data.get("jobs", []):
        if clean(r.get("province")) != src.get("province", "Ontario"):
            continue
        jobs.append(make_job(
            src, title=clean(BeautifulSoup(r.get("title") or "", "html.parser").get_text()),
            url=r["permalink"], location=clean(r.get("location")),
            employer=clean(BeautifulSoup(r.get("company_name") or "", "html.parser").get_text()),
            posted=parse_date(r.get("post_date")), closes=parse_date(r.get("career_application_deadline"))))
    return dedupe(jobs)


def scrape_municipalworld(session, src: dict):
    return parse_municipalworld(src, get(
        session, "https://www.municipalworld.com/wp-content/cache/job-index-data.json").json())


ADAPTERS = {name[7:]: fn for name, fn in list(globals().items()) if name.startswith("scrape_")}
