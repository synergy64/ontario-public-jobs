import pytest

from scraper import details, pay
from scraper.classify import is_student
from scraper.run import merge, new_jobs_markdown
from test_merge import J


@pytest.mark.parametrize("text,want", [
    ("Salary Range: $17.85 to $21.77 per hour Posted: Friday", "$17.85 to $21.77/hr"),
    ("is $128,866 - $153,411 annually.", "$128,866 to $153,411/yr"),
    ("Salary Grade $103,116.00 - $125,463.00 Union Non Union", "$103,116 to $125,463/yr"),
    ("Hourly Rate/Salary: $ 47,172.00 - $ 57,152.00 Hours of Work: 40", "$47,172 to $57,152/yr"),
    ("Wage range: $40.01/hr-$50.01/hr ($83,220.80 -$104,020.80 /annually)", "$40.01 to $50.01/hr"),
    ("Pay: $33.13 To $41.15 Hourly Grade/Band: 06", "$33.13 to $41.15/hr"),
    ("Salary Information: $25.600 - $29.953 per hour (2024 rates)", "$25.60 to $29.95/hr"),
    ("Hourly Wage: $18.87 Close Date", "$18.87/hr"),
    ("Salary: $21.41 - $21.41 Job", "$21.41/hr"),
    ("Salary: $78,474.12 to 98,098.12 plus benefits", "$78,474 to $98,098/yr"),
    ("Salary range 65,000 to 75,000 based on experience", "$65,000 to $75,000/yr"),
    ("Salary: $90K - $110K", "$90,000 to $110,000/yr"),
    ("Compensation: $28.00 to 35.00 per hour", "$28.00 to $35.00/hr"),
    ("manages a budget of $150,000 and a $2 million fund", ""),
    ("proof of $25 fee. Insurance of $100,000", ""),
    ("shift premium of $18.00; Hourly rate: $31.11", "$31.11/hr"),
    ("Salary Range: $89,337.00 - $132,880.00 Shift Information: Monday", "$89,337 to $132,880/yr"),
    ("would be an asset; What We Offer You $17.95 per hour", "$17.95/hr"),
    ("WAGE RATE $18.36 per shift", ""), ("Remuneration: $200.00 per completed ceremony", ""),
    ("Honorarium: $75 per meeting. $500 per month", ""),
    ("Wage: posted 2026-12-10, 35 hours per week, closing January 11, 2027", ""),
    (".replace(x, '$1CandidateSearch=REDACTED') a=$8, $30 t", ""),
])
def test_find_pay(text, want):
    assert pay.find_pay(text) == want


def test_section_uses_only_this_jobs_pay():
    page = "Jobs: Clerk Lifeguard Planner. Clerk Great job. Lifeguard Wage: $20.00 per hour Planner Salary: $80,000 - $90,000"
    names = ["Clerk", "Lifeguard", "Planner"]
    got = [details.read_section(page, n, [o for o in names if o != n]) for n in names]
    assert [p for _, p in got] == ["", "$20.00/hr", "$80,000 to $90,000/yr"]


def test_embedded_data():
    raw = r'x({"Description":"\u003cp\u003eWage Rate: \u003c/strong\u003e$25.59 - $30.72 per hour\u003cbr /\u003e"})'
    assert pay.find_pay(details._embedded(raw)) == "$25.59 to $30.72/hr"


class Page:
    url = "https://x.ca/job"
    def __init__(self, text): self.text, self.content = text, text.encode()


def test_description_from_page_and_from_embedded_data(monkeypatch):
    body = "Experience with Intune required. Salary: $80,000 - $90,000. " + "Duties. " * 100
    for page in (f"<nav>Careers</nav><main>{body}</main>",
                 '<script>x({"Description":"\\u003cp\\u003e' + body + '","Pay":null})</script>'):
        monkeypatch.setattr(details, "get", lambda s, u: Page(page))
        text, found = details.read_page(None, "https://x.ca/job")
        assert "Experience with Intune" in text and "Careers" not in text and "<" not in text
        assert found == "$80,000 to $90,000/yr"


def test_read_once_remembered_and_retried(monkeypatch):
    calls, texts = [], {}
    def look(session, url, title):
        calls.append(title)
        if title == "Broken":
            raise OSError("down")
        return "Uses  Intune", "$20.00/hr"
    monkeypatch.setattr(details, "read_page", look)
    src = [{"id": "a", "type": "links"}]
    jobs, _ = merge({}, {"a": [J("Clerk"), J("Broken")]}, "2026-12-01")
    for _ in range(5):
        details.read_postings(list(jobs.values()), texts, src, {"a"}, "2026-12-01")
        jobs, _ = merge(jobs, {"a": [J("Clerk"), J("Broken")]}, "2026-12-02")
    assert calls.count("Clerk") == 1 and calls.count("Broken") == details.MAX_TRIES
    assert {j["title"]: j.get("pay") for j in jobs.values()} == {"Clerk": "$20.00/hr", "Broken": None}
    assert list(texts.values()) == ["Uses Intune"]
    assert details.read_postings(list(jobs.values()), {}, src, set(), "x") == 0  # source not reached


@pytest.mark.parametrize("title,want", [
    ("GIS Summer Student", True), ("Planning Co-op", True), ("Camp Counsellor", True), ("Engineering Intern", True),
    ("Library Assistant - Internal", False), ("Manager, Student Transportation", False), ("IT Analyst", False),
])
def test_student_jobs_known_by_title(title, want):
    assert is_student(title) == want


def test_student_jobs_are_not_read_or_reported():
    jobs = [{**J("IT Student").to_dict(), "active": True, "student": True}]
    assert details.read_postings(jobs, {}, [{"id": "a", "type": "links"}], {"a"}, "x") == 0
    assert new_jobs_markdown(jobs, "x") == ""
    assert "IT Student" in new_jobs_markdown([{**jobs[0], "student": False}], "x")


def test_files_that_are_not_web_pages():
    import io, zipfile
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("word/document.xml", "<w:p>Salary: $80,000</w:p><w:p>Intune</w:p>")
    assert details.file_text(b.getvalue()).split() == ["Salary:", "$80,000", "Intune"]
    assert details.file_text(b"\xff\xd8\xff\xe0\0\x10JFIF") == ""
    assert details.file_text(b"<html>") is None


@pytest.mark.parametrize("text,student", [
    ("Must be a full-time student enrolled in a secondary school", True),
    ("Currently enrolled or recently graduated from a post-secondary institution", True),
    ("Job Type: Student, Temporary Full-Time", True), ("This is a summer student position.", True),
    ("Student Employment Opportunity 2027 Lifeguard", True),
    ("Administers the annual Summer Student Grant Program", False), ("Oversees summer students and contractors", False),
    ("Teacher must be a Registered Early Childhood Educator", False), ("will be enrolled in the OMERS pension plan", False),
    ("Must be registered and in good standing with the College of Nurses", False),
    ("Currently enrolled in or completion of secondary school", False),
])
def test_student_jobs_known_by_description(text, student):
    assert is_student("Labourer", "", text) == student
