"""Tag jobs with fields of interest using keyword rules on title + department.

Edit CATEGORIES to add fields (e.g. "Finance", "Planning"). Matching is
case-insensitive on word boundaries. `exclude` patterns veto a match, to stop
e.g. "Road Infrastructure Technologist" from landing in IT.
"""
from __future__ import annotations

import re

CATEGORIES: dict[str, dict[str, list[str]]] = {
    "IT": {
        "include": [
            r"information technology", r"(?-i:\bIT\b)", r"(?-i:\bI\.T\.)", r"information (?:systems?|management)", r"(?-i:\bICT\b)", r"(?-i:\bIS&T\b)",
            r"technology services", r"technology officer", r"chief information", r"digital (?:services|transformation|government)",
            r"software", r"developer", r"(?:computer|software|web|application|systems?|analyst|plc|sql)[\w /-]*programmer", r"programmer[ /-]*analyst", r"systems? dev", r"integrator", r"appsec", r"application security", r"radio system", r"\bdevops\b", r"\bcloud\b",
            r"systems? (?:analyst|administrator|admin|engineer|architect|integrator|specialist|support)",
            r"network (?:analyst|administrator|engineer|technician|specialist)",
            r"cyber", r"information security", r"security (?:analyst|architect|engineer)",
            r"\bdatabase\b(?!\))", r"(?-i:\bDBA\b)", r"data (?:analyst|engineer|architect|scientist|governance)",
            r"business (?:systems|intelligence)", r"(?-i:\bBI\b) (?:analyst|developer)",
            r"help ?desk", r"service desk", r"desktop support", r"technical support",
            r"(?-i:\bERP\b)", r"(?-i:\bSAP\b)", r"(?-i:\bHRIS\b)", r"(?-i:\bGIS\b)", r"geomatics",
            r"solutions? architect", r"enterprise architect", r"application(?:s)? (?:analyst|support|developer|specialist)",
            r"\bweb (?:developer|designer|content|&|and)", r"digital experience", r"technical analyst", r"(?-i:\bUX\b)", r"user experience", r"(?-i:\bUI\b)",
            r"infrastructure (?:analyst|specialist|administrator)", r"telecom", r"(?-i:\bSCADA\b)",
        ],
        "exclude": [r"road|transportation infrastructure", r"water systems?", r"(?:recreation|aquatics?|camp|fitness|arts|community|seniors?|youth|activity) programmer"],
    },
    "HR": {
        "include": [
            r"human resources?", r"(?-i:\bHR\b)", r"(?-i:\bHRIS\b)", r"people (?:and|&) culture",
            r"people services", r"talent(?! pool)", r"recruiter", r"recruitment (?:and|&|specialist|advis|coord|officer|manager|analyst|assistant|associate|consultant|lead|partner)", r"organi[sz]ational change", r"staffing", r"employee relations",
            r"labou?r relations", r"compensation", r"benefits (?:analyst|specialist|administrator|coordinator)",
            r"payroll", r"pension", r"organizational (?:development|effectiveness)",
            r"learning (?:and|&) development", r"training (?:and|&) development",
            r"workforce (?:planning|development)", r"disability management", r"return to work",
            r"attendance management", r"health (?:and|&) safety (?:advisor|specialist|coordinator|consultant|officer|lead|manager|intern|student|associate|assistant)",
            r"equity,? diversity", r"human rights", r"(?:coordinator|advisor|specialist|consultant|officer|manager),? (?:occupational )?health (?:and|&) safety", r"(?-i:\bDEI\b)", r"(?-i:\bEDI\b)", r"wellness (?:coordinator|specialist)",
        ],
        "exclude": [r"recreation (?:staffing|programmer)", r"fire ?fighter", r"ongoing recruitment"],
    },
}

_COMPILED = {
    name: (re.compile("|".join(rules["include"]), re.I),
           re.compile("|".join(rules["exclude"]), re.I) if rules.get("exclude") else None)
    for name, rules in CATEGORIES.items()
}


# Student jobs are never shown or reported. They are known by their title...
STUDENT_TITLE = re.compile(
    r"\bstudents?\b|\bco-?op\b|\binterns?(?:hips?)?\b|\bsummer\b"
    r"|\bcamp (?:counsell?or|leader|assistant|staff|instructor)s?\b", re.I)
NOT_STUDENT_TITLE = re.compile(r"student (?:transportation|services|success)|\bco-?op housing", re.I)
# ...or by a description that says the job is for students, as opposed to just mentioning them.
FOR_STUDENTS = re.compile(
    r"\b(?:currently|must be|you are|applicants? (?:is|are)|be) (?:an? )?(?:currently )?(?:enrolled|registered full[- ]time)\b"
    r"(?! in or completion)[^.]{0,60}(?:school|secondary|college|universit|education)"
    r"|\b(?:must be|be|are) an? (?:current |registered )?(?:full[- ]time )?student\b"
    r"|\b(?:job|position|employment|employee) (?:type|group|status|category|class\w*)\W{1,3}(?:summer )?student\b"
    r"|\b(?:an?|this|summer|seasonal|full[- ]time|all) student positions?\b"
    r"|\bstudent (?:employment opportunit|wage rate|rate of pay)", re.I)


def is_student(title: str, department: str = "", description: str = "") -> bool:
    text = f"{title} | {department}"
    return bool((STUDENT_TITLE.search(text) and not NOT_STUDENT_TITLE.search(text)) or FOR_STUDENTS.search(description))


def categorize(title: str, department: str = "") -> list[str]:
    text = f"{title} | {department}"
    out = []
    for name, (inc, exc) in _COMPILED.items():
        if inc.search(text) and not (exc and exc.search(text)):
            out.append(name)
    return out
