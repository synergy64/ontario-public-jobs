"""Ordinary careers pages of small municipalities that don't use a hiring platform.

These pages have no common structure, so instead of site-specific selectors this
looks for links and headings that read like a job title AND have signs of a real
posting around them (a PDF, "closing date", "per hour", ...). It prefers missing
an oddly worded posting to listing navigation links as jobs. Postings whose
closing date has passed, or that are dated to an earlier year, are dropped.

Config:
  url: https://www.example.ca/careers     (or `urls:` for several pages)
  skip: 'regex'                           (optional: titles to ignore on this site)
  verify_links: true                      (optional: open each posting and drop dead or closed ones)
"""
from __future__ import annotations

import re
from datetime import date, datetime
from urllib.parse import quote, unquote, urljoin, urlparse
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from requests import HTTPError

from ..dates import parse_date
from ..http import get
from .common import clean, dedupe, make_job

ROLE = re.compile(r"""(?ix)\b(?:
    managers?|coordinators?|co-ordinators?|clerks?|operators?|labou?rers?|directors?|officers?|assistants?|
    technicians?|supervisors?|analysts?|administrators?|treasurer|planners?|inspectors?|(?:fire)?fighters?|
    (?:fire|police|deputy|building)\s(?:chief|captain)|chief\s\w+\sofficer|chief\sbuilding\sofficial|
    lifeguards?|attendants?|instructors?|engineers?|mechanics?|crossing\sguards?|foreperson|foreman|lead\shand|
    librarians?|nurses?|psws?|(?:personal\s)?support\sworkers?|(?:dietary|health\scare|program)\saides?|cooks?|
    custodians?|caretakers?|janitors?|cleaners?|drivers?|specialists?|advisors?|cao|cfo|superintendents?|
    receptionists?|paramedics?|educators?|counsell?ors?|technologists?|electricians?|plumbers?|millwrights?|
    welders?|arborists?|gardeners?|horticulturi?sts?|lawyers?|solicitors?|accountants?|bookkeepers?|cashiers?|
    dispatchers?|programmers?|developers?|architects?|consultants?|representatives?|leaders?|curators?|
    (?:summer|co-?op|engineering|planning|it|gis)\sstudents?|\w+\sstudents?$|student\s(?:labou?rers?|positions?|workers?)|
    (?:parks?|seasonal|public\sworks|roads?|outdoor|temporary|operations)\s(?:workers?|staff|employees?)|generalists?|commissioners?|associates?|interns?|surveyors?|stewards?|
    enforcement|handyperson|handyman|groundskeepers?|maintenance\sperson|patrollers?|secretary|registrar|archivist)\b""")
NOT_A_JOB = re.compile(r"""(?ix)
    ^(?:how|what|why|when|who|where|learn|become|becoming|explore|apply|email|e-mail|click|our|about|meet|call|message|
        welcome|submit|sign\sup|read|download|see|find|visit|join|are\syou|do\syou|please|thank|note|other|all|types?\sof|
        looking|required|typical|courses|save\sthe|work\sas|application\sfor|details|office\sof|duties|responsibilities|
        ability|experience|valid|must|reporting|reports?\sto|contact\s(?:the|us|our)|one\s\(1\)\scommunity|(?:information|training|resources|notice|process)\s(?:for|about|on|to))\b|
    \b(?:application\sform|forms?$|out\sof\soffice|spots?$|certifi\w+|certificate|abstract|by-?laws?$|bylaw\s(?:no|number)|
        council\smembers?|volunteering|tender|rfp|rfq|recruit(?:ment|ing)\s(?:page|process|information)|positions?\savailable|
        (?:support|commitment|student|employment)\sprogram|service\ss\w*|needed|page$|press\srelease|appointed|announces?|
        welcomes|congratulat\w*|subscribe|newsroom|licen[cs]es?$|code\sof|(?:board|committee)\smembers?|
        community\s(?:\w+\s)?representatives?|commissioner\sfor\staking|employees?\salso|licen[cs]es?\s\(|representative\sposition|nurses['’]\sassociat\w*|street|road,|avenue)\b|\?$|@""")
# Topics that rule a title out ("Hiring Policy", "Benefits") unless a job word
# follows them ("Policy Analyst", "Benefits Coordinator", "Human Resources Assistant").
TOPIC = re.compile(r"""(?ix)\b(?:polic(?:y|ies)|guide(?:lines)?|bursary|scholarship|handbook|faqs?|process(?:es)?|opportunities|
    openings|vacancies|categories|departments?|services|division|newsletter|minutes|agenda|awards?|bios?|biography|directory|
    committee|training|orientation|testing|sessions?|package|requirements|appointments?|retires?|report|plan|strategy|permits?|
    applications?|survey|resources|information|benefits|contact|notice|current|working|organi[sz]ational|collective\sagreement|
    associations?)\b""")
EVIDENCE = re.compile(r"""(?ix)\bclos(?:es|ing)\b|deadline|appl(?:y|ications?)\b|salary|wage|\bper\shour|hourly|/\s?h(?:ou)?r\b|\$\s?\d{2}|
    full[-\s]?time|part[-\s]?time|r[eé]sum[eé]|cover\sletter|qualifications|contract|permanent|seasonal|temporary|
    competition|vacanc|job\sposting|open\suntil|until\sfilled|we\sare\s(?:hiring|seeking|looking)|is\s(?:hiring|seeking|accepting)""")
FIRM = re.compile(r"(?i)\bclos(?:es|ing)\b|deadline|until filled|\$\s?\d{2}")
JOBBY_URL = re.compile(r"(?i)job|career|employ|posting|hiring|vacanc|opportunit|/posts/")
FILE_URL = re.compile(r"(?i)\.(?:pdf|docx?)(?:$|\?)|/(?:media|download\w*|documents?|files?|viewdocument|resource\w*)/")
GENERIC = re.compile(r"""(?ix)^(?:(?:please\s)?(?:click\shere|view|read|learn|see|download|open|full|more|here|details?|apply|pdf|link|
    job|posting|description|ad|advertisement|info|information|the|for|to|and|now|online|this|position|complete|print|\W)\s*)+$""")
PREFIX = re.compile(r"""(?ix)^(?:(?:re(?=:)|now\shiring|we(?:'|’)?re\shiring|we\sare\shiring|hiring|employment\sopportunit(?:y|ies)|job\sopportunit(?:y|ies)|
    career\sopportunit(?:y|ies)|opportunity\s(?:post|notice)|job\s(?:posting|ad|description|title)|posting|position|vacancy|external|new|view|download|
    the\sfull(?=\s)|job\sapplication(?=\s?[-–])|career\sopportunity|reminder|opp?o?rtunity|internal\s?(?:/|and|&)\s?external|full\sjob\sdescription|details\sabout|open(?=:)|open\sposition|employment|notice|title)\b(?:\s(?:for|of))?\s*[-–—:|.]*\s*)+(?=\w)""")
SUFFIX = re.compile(r"""(?ix)(?:[\s\-–—:|,.(\[]*(?:\.?(?:pdf|docx?)\b|competition\s(?:number|no\.?)\s*:?|detailed\sjob\sdescription|\d+(?:\.\d+)?\s?[km]b\b|opens?\sin\s(?:a\s)?new\s(?:window|tab)|
    (?:full\s)?job\s(?:posting|description|ad(?:vertisement)?|opportunity)|posting|ad(?:vertisement)?|poster|employment\sopportunity|learn\smore|read\smore|link)[\s)\]]*)+$""")
DUE = re.compile(r"(?i)(?:clos(?:es?|ing|ed)|deadline|apply by|until|no later than|received by|submitted by|applications? (?:due|accepted)|on or before|by)\b(.{0,110})", re.S)
YEAR = re.compile(r"(?<!\d)(20[12]\d)(?!\d)")
JUNK = re.compile(r"(?i)\b(?:nav|menu|breadcrumb|footer|header|sidebar|side-nav|cookie|contact-?(?:info|card|block|us)|vcard|staff-directory|share|pagination|alert-banner)")
HEADINGS = ["h1", "h2", "h3", "h4", "h5", "h6"]


def today() -> date:
    return datetime.now(ZoneInfo("America/Toronto")).date()


def tidy(text: str) -> str:
    text = clean(text).strip(" -–—:|*•·>»,")
    text = re.sub(r"\s*[:–-]?\s*\$\s?\d.*$", "", text)  # pay written after the title
    for _ in range(2):
        text = SUFFIX.sub("", PREFIX.sub("", text)).strip(" -–—:|*•·>»,")
    return text


_CAPS = r"(?:[A-Z][\w’'/.-]*[\w)]|[A-Z&])"
# "is seeking applicants for the Seasonal Parks Attendant role", "The GIS Student will be ..."
PROSE = re.compile(rf"""(?x)(?:
    (?i:seeking|hiring|looking\sfor|recruiting|applica\w+\s(?:for|from)|(?:position|role)\sof|\bas\sa)\s
    (?:(?i:qualified|motivated|experienced|applicants?|candidates?|individuals?|for|the|position|role|of|a|an|our|to|fill|full-time|part-time|permanent|temporary)\s){{0,9}}
    | (?:^|[.:!]\s+|\n\s*)The\s(?=[^.]{{4,90}}\swill\sbe\sresponsible))
    ({_CAPS}(?:\s(?:(?:of|and|the|for)\s)?(?:[–-]\s)?{_CAPS}){{0,9}})""")


def _person(text: str) -> bool:
    """"Pat Smith, Human Resources Manager" is a contact, not a posting."""
    first = text.split(",")[0]
    return "," in text and bool(re.fullmatch(r"[A-Z][a-z]+ [A-Z][A-Za-z-]+", first)) \
        and not (ROLE.search(first) or TOPIC.search(first) or re.search(r"Works|Parks|Water|Time|Term|Service", first))


def _is_contact(el) -> bool:
    """"please contact the Human Resources Coordinator", or a title above a phone number."""
    own, before, after = set(map(id, getattr(el, "descendants", ()))), "", ""
    for x in el.previous_elements:
        if getattr(x, "name", None) is None:
            before = str(x) + before
            if len(clean(before)) > 30:
                break
    for x in el.next_elements:
        if getattr(x, "name", None) is None and id(x) not in own:
            after += " " + str(x)
            if len(clean(after)) > 110:
                break
    return bool(re.search(r"(?i)\b(?:contact|contacting|call|e-?mail|to|with|from|by)\s+(?:the|our|your)?\s*$", clean(before) + " ")
                or re.search(r"(?i)\b(?:tel|phone|telephone|ext)\b[.:]|\(?\d{3}\)?[-. ]\d{3}[-. ]\d{4}", clean(after)[:110]))


def is_title(text: str) -> bool:
    if not 4 <= len(text) <= 110 or len(text.split()) > 15 or not ROLE.search(text) or NOT_A_JOB.search(text):
        return False
    if re.search(r"[.!]\s+[A-Z].*\s", text):  # more than one sentence
        return False
    core = re.split(r"\s[-–—(|]|\(", text)[0]
    core = core if ROLE.search(core) else text  # "Clerk (Finance Department)", "Finance Department - Clerk"
    topics = list(TOPIC.finditer(core))
    if not topics or ROLE.search(core, topics[-1].end()):
        return True
    # "Manager of Human Resources", "Director, Community Services", "Clerk Financial Services"
    return bool(ROLE.fullmatch(core.split(",")[0].split(" of ")[0].strip()) or re.search(
        r"(?i)\b(?:manager|director|coordinator|supervisor|clerk|officer|assistant|specialist|administrator|advisor|superintendent|"
        r"commissioner|analyst|representative|generalist|associate)s?\b(?:,|\s(?:of|for|to|[-–—]))?\s", core[:topics[-1].start()]))


LABEL = re.compile(r"(?i)^(?:job title|position(?: title)?|title|job)\s*[:–-]\s*(.{4,100}?)(?:\s{2,}|\s+(?:status|location|department|reports? to|competition|job type|closing|posted)\b.*)?$")


def _line_title(text: str) -> str:
    """Job title in a line of plain text ("Position: Arena Operator"), or ""."""
    text = clean(text)
    m = LABEL.match(text)
    title = tidy(m[1] if m else text)
    # sentences mention job titles all the time ("reports to the Manager of ...")
    if len(title) > 95 or title[:1].islower() or _person(title) or re.search(r"(?i)\b(?:the|will|is|are|to the|please|your|you|we|our|with the|must|call|by)\b|[.;:]$|\d{3}-\d{4}", title):
        return ""
    return title if is_title(title) else ""


def _title_before(a) -> str:
    """For a bare "Job Description" link: the closest job title written above it."""
    size = 0
    for el in a.previous_elements:
        if getattr(el, "name", None) is None:
            if el.parent.name in ("script", "style"):
                continue
            size += len(clean(el))
            if size > 700:
                break
            title = _line_title(str(el))
            if title:
                return "" if _is_contact(el) else title
    return ""


def closing_date(text: str) -> str:
    text = re.sub(r"(?i)(\d)\s?(?:st|nd|rd|th)\b", r"\1", clean(text))
    text = re.sub(r"(?i)\b(\d{1,2}) ?(?:,|of) (?=[a-z]{3,9}\.? 20)", r"\1 ", text)
    for m in DUE.finditer(text):
        d = parse_date(m.group(1))
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
            return d
    return ""


def _main(html):
    """The page's main content, without menus, sidebars and footers."""
    def load(strict):
        soup = BeautifulSoup(html, "html.parser")
        for t in soup(["script", "style", "noscript", "nav", "header", "footer", "aside", "template", "svg", "select"]):
            t.decompose()
        if strict:
            whole = len(soup.get_text())
            for t in soup.find_all(attrs={"class": JUNK}) + soup.find_all(id=JUNK):
                # layouts sometimes put "has-sidebar" etc. on the wrapper of everything
                if t.parent is not None and t.name not in ("body", "main", "html") and not t.find("main") \
                        and len(t.get_text()) < 0.5 * whole:
                    t.decompose()
        body = soup.body or soup
        main = soup.find("main") or soup.find(attrs={"role": "main"})
        return main if main and len(clean(main.get_text())) > 150 else body

    root = load(True)
    return root if len(clean(root.get_text())) > 200 else load(False)


def _block(a, limit=700):
    """Largest ancestor that still describes only this one posting."""
    best, node = a, a
    while node.parent is not None and node.parent.name not in ("body", "main", "[document]"):
        node = node.parent
        others = [x for x in node.find_all("a", href=True)
                  if x is not a and x["href"] != a["href"] and is_title(tidy(x.get_text(" ")))]
        if others or len(node.find_all(HEADINGS)) > 1 or len(clean(node.get_text(" "))) > limit:
            break
        best = node
    return best


def _section(h) -> str:
    """Text after a heading, up to the next heading of the same kind."""
    out, size = [], 0
    for el in h.next_elements:
        name = getattr(el, "name", None)
        if name and name in HEADINGS + ["summary"] and el is not h and h not in el.parents \
                and (name <= h.name or is_title(tidy(el.get_text(" ")))):
            break
        if name is None and h not in el.parents:
            out.append(str(el))
            size += len(el)
            if size > 5000:
                break
    return clean(" ".join(out))


def _expired(title: str, url: str, closes: str, now: date) -> bool:
    if closes:
        return closes < now.isoformat()
    years = [int(y) for y in YEAR.findall(title + " " + unquote(urlparse(url).path.rsplit("/", 1)[-1]))]
    return bool(years) and max(years) < now.year


def parse_page(src: dict, html, page_url: str, now: date | None = None):
    now = now or today()
    skip = re.compile(src["skip"]) if src.get("skip") else None
    root = _main(html)
    page = page_url.split("#")[0]
    found: dict[str, dict] = {}

    def add(title, url, closes, rank):
        if (skip and skip.search(title)) or _expired(title, url, closes, now):
            return
        key = re.sub(r"[^a-z0-9]+", " ", re.sub(r"\(.*?\)", " ", title.lower())).strip()
        old = found.get(key)
        if old is None or rank > old["rank"]:
            found[key] = {"title": title, "url": url, "closes": closes or (old or {}).get("closes", ""), "rank": rank}
        elif closes and not old["closes"]:
            old["closes"] = closes

    for a in root.find_all("a", href=True):
        href = a["href"].strip()
        if re.match(r"(?i)mailto:|tel:|javascript:", href):
            continue
        inner = a.find(HEADINGS)  # a whole card can be one link: its heading is the title
        raw = (clean(inner.get_text(" ")) if inner else "") or clean(a.get_text(" ")) or clean(a.get("title"))
        if not inner and len(raw) > 50:  # likewise when its first line is the title
            raw = next((t for t in map(clean, a.stripped_strings) if len(t) < len(raw) - 15 and is_title(tidy(t))), raw)
        block = _block(a)
        text = clean(block.get_text(" "))
        title = tidy(raw)
        if not raw or GENERIC.match(raw) or not title:
            h = block.find(HEADINGS + ["strong"]) or a.find_previous(HEADINGS)
            title = tidy(h.get_text(" ")) if h and not _is_contact(h) else ""
            if not is_title(title):
                title = _title_before(a)
        if not is_title(title):
            continue
        url = urljoin(page_url, href)
        same_page = href.startswith("#") or url.split("#")[0] == page
        is_file, jobby = bool(FILE_URL.search(url)), bool(JOBBY_URL.search(urlparse(url).path + urlparse(url).netloc))
        if same_page:
            continue  # accordion toggles are picked up as headings below
        if not is_file and _is_contact(a):
            continue
        if not (is_file or EVIDENCE.search(text) or (jobby and len(urlparse(url).path) > len(urlparse(page).path))):
            continue
        add(title, url.split("#")[0], closing_date(text), 2 if is_file or jobby else 1)

    for h in root.find_all(HEADINGS + ["summary", "strong", "b", "button"]):
        if h.find("a", href=re.compile(r"^(?!#)")) or h.find_parent("a"):
            continue
        whole = clean(h.get_text(" "))
        if h.name in ("strong", "b") and (h.find_parent(HEADINGS) or clean(h.parent.get_text(" ")) != whole):
            continue
        title = tidy(whole)
        if not is_title(title) or _person(title) or _is_contact(h):
            continue
        section = _section(h)
        row = h.find_parent("tr")
        if row:  # a table of postings keeps the closing date in the title's own row
            section = clean(row.get_text(" ")) + " " + section
        if len(EVIDENCE.findall(section)) < 2 and not closing_date(section):
            continue
        add(title, f"{page}#:~:text={quote(whole, safe='')}", closing_date(section), 0)

    if not found:
        # Nothing linked or marked up as a heading: read the page as plain text.
        for el in root.find_all(["p", "li", "td", "div", "span", "strong", "b", "u"]):
            if el.find(["p", "li", "td", "div", "table", "ul"]):
                continue
            title = _line_title(el.get_text(" "))
            if not title:
                continue
            row = el.find_parent("tr")
            section = (clean(row.get_text(" ")) + " " if row else "") + _section(el)
            if len({m.lower() for m in EVIDENCE.findall(section)}) >= 3 and FIRM.search(whole_text := el.get_text(" ") + section):
                whole = clean(el.get_text(" "))
                add(title, f"{page}#:~:text={quote(whole, safe='')}", closing_date(whole_text[:3000]), 0)

    if not found and FIRM.search(text := root.get_text(" ")):
        # Still nothing: postings written as prose, with no title line at all.
        for m in PROSE.finditer(re.sub(r"[ \t\xa0]+", " ", text)):
            title = tidy(m[1])
            if is_title(title) and not _person(title) and not re.search(r"(?i)department|council|\bCAO\b.*\bClerk\b", title):
                after = text[text.find(m[1]):][:2500]
                if len(EVIDENCE.findall(after)) >= 2:
                    add(title, f"{page}#:~:text={quote(clean(m[1]), safe='')}", closing_date(after), 0)

    return dedupe([make_job(src, title=f["title"], url=f["url"], closes=f["closes"]) for f in found.values()])


GONE = re.compile(r"(?i)page not found|no longer (?:available|accepting|active|open)|(?:position|posting|job|competition|search) "
                  r"(?:has been |is |has )?(?:now )?(?:filled|closed|expired|been filled)|applications? (?:are|is) (?:now )?closed")


def _still_open(session, job) -> bool:
    try:
        return not GONE.search(BeautifulSoup(get(session, job.url).content, "html.parser").get_text(" "))
    except HTTPError:
        return False


def scrape(session, src: dict):
    jobs, titles = [], set()
    for u in src.get("urls") or [src["url"]]:
        r = get(session, u)
        for j in parse_page(src, r.content, r.url):  # bytes: lets the page's own charset win
            if j.title.lower() not in titles:
                titles.add(j.title.lower())
                jobs.append(j)
    if src.get("verify_links"):
        jobs = [j for j in jobs if _still_open(session, j)]
    return dedupe(jobs)
