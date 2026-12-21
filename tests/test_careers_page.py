"""Plain careers pages: wording and markup patterns copied from live sites, 2026-12-21."""
from datetime import date

import pytest

from scraper.adapters import careers_page as cp

URL = "https://www.town.ca/town-hall/careers/"
NOW = date(2026, 12, 21)


def run(html, **src):
    jobs = cp.parse_page({"id": "t", "employer": "Town of T", **src},
                         f"<html><body><main>{html}<p>{'Working for the Town. ' * 12}</p></main></body></html>", URL, NOW)
    return [(j.title, j.url.replace("https://www.town.ca", ""), j.closes) for j in jobs]


@pytest.mark.parametrize("title", """Human Resources Assistant|Manager of Human Resources
Information Technology Support Technician|Policy Analyst|Benefits Coordinator|Training Specialist
Business Process Analyst|Director, Community Services|Clerk (Finance Department)|GIS Technician
Committee of Adjustment Secretary Treasurer|Contact Centre Representative|Treasurer|GIS Student
Director of Information Technology|PW-26-39 Public Services Dept. - Manager Designate""".replace("\n", "|").split("|"))
def test_titles_kept(title):
    assert cp.is_title(cp.tidy(title))


@pytest.mark.parametrize("title", """Hiring Policy|Volunteer Firefighter Application Form|Clerk's Department
Chief Building Official Office Out of Office|Firefighter Training|Become a Firefighter|Organizational Chart
Contact the Clerk|Human Resources|Employee Benefits|Valid Driver's License|Instructor certifications
Emo Board Member Application Advertisement|Commissioner for Taking Oaths""".replace("\n", "|").split("|"))
def test_titles_rejected(title):
    assert not cp.is_title(cp.tidy(title))


def test_pdf_links_dates_and_noise():
    assert run("""
      <p><a href="/media/a/clerk.pdf">Job Posting - Deputy Clerk (PDF, 120 KB)</a> Closing date: Friday, January 8th, 2027 at 4 pm</p>
      <p><a href="/media/b/old.pdf">Equipment Operator</a> Deadline: December 4, 2026</p>
      <p><a href="/media/c/mechanic-2024.pdf">Mechanic</a></p>
      <p><a href="mailto:hr@town.ca">Human Resources Manager</a></p>
      <p><a href="/media/d/form.pdf">Volunteer Firefighter Application Form</a></p>""") == [
        ("Deputy Clerk", "/media/a/clerk.pdf", "2027-01-08")]


def test_title_beside_a_generic_link():
    assert run("""<p>Information Technology Support Technician</p>
      <p>Join our team!</p><a href="/media/x/jd.pdf">View the Job Description</a>
      <p>Accounting Clerk</p><a href="/media/y/jd.pdf">View the Job Description</a>""") == [
        ("Information Technology Support Technician", "/media/x/jd.pdf", ""), ("Accounting Clerk", "/media/y/jd.pdf", "")]


def test_heading_with_details_below():
    (title, url, closes), = run("""<h3>Recreation Coordinator</h3><p>Full-time, $32 per hour. Send your resume.
      Closes January 15, 2027.</p><h3>Pat Smith, Human Resources Manager</h3><p>Apply by email. Full-time staff.</p>""")
    assert (title, closes) == ("Recreation Coordinator", "2027-01-15")
    assert url.endswith("#:~:text=Recreation%20Coordinator")


def test_prose_only_page():
    assert [j[0] for j in run("""<p>The City is seeking applicants for the Seasonal Parks Attendant role. Wage is $22 per
      hour, full-time. Apply with a resume. Closing date is January 9, 2027.</p>""")] == ["Seasonal Parks Attendant"]


def test_no_postings_and_menus():
    assert run("<p>There are no job opportunities at this time. Volunteer Firefighters are always welcome.</p>"
               "<nav><a href='/careers/clerk.pdf'>Deputy Clerk</a></nav>") == []


def test_skip():
    assert run('<p><a href="/media/a/x.pdf">Crossing Guard</a></p>', skip="^Crossing") == []


def test_staff_contacts_are_not_postings():
    assert run("""<p>If you need accommodation, contact the <a href="https://forms.town.ca/Employment/Job-Application">Human
      Resources Coordinator</a>. Full-time staff apply with a resume.</p><h4>Human Resources Manager</h4>
      <p>171 Fourth Avenue Tel: 705-555-0100. Open until filled, full-time, apply with resume.</p>""") == []


def test_card_link_uses_first_line():
    assert run("""<a href="/job/gis/"><span>Student Assistant, GIS</span><span>Cobourg, Ontario</span><span>Full-time,
      temporary</span><span>Expires in 32 days</span></a>""")[0][0] == "Student Assistant, GIS"


def test_verify_links_drops_dead_and_closed(monkeypatch):
    class R:
        url = URL
        def __init__(self, html): self.content = html.encode()
    pages = {URL: "<main><p><a href='/job/a'>City Solicitor</a> Full-time</p><p><a href='/job/b'>Treasurer</a> Full-time</p><p><a href='/job/c'>Planner</a> Full-time</p></main>",
             "https://www.town.ca/job/b": "This position has been filled.", "https://www.town.ca/job/c": "Apply today"}
    def fake_get(session, url):
        if url not in pages:
            raise cp.HTTPError("404")
        return R(pages[url])
    monkeypatch.setattr(cp, "get", fake_get)
    src = {"id": "t", "employer": "T", "url": URL}
    assert len(cp.scrape(None, src)) == 3
    assert [j.title for j in cp.scrape(None, {**src, "verify_links": True})] == ["Planner"]
