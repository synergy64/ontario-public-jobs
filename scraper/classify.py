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
            r"information technology", r"(?-i:\bIT\b)", r"(?-i:\bICT\b)", r"(?-i:\bIS&T\b)",
            r"technology services", r"digital (?:services|transformation|government)",
            r"software", r"developer", r"programmer", r"systems? dev", r"integrator", r"appsec", r"application security", r"radio system", r"\bdevops\b", r"\bcloud\b",
            r"systems? (?:analyst|administrator|admin|engineer|architect|integrator|specialist|support)",
            r"network (?:analyst|administrator|engineer|technician|specialist)",
            r"cyber", r"information security", r"security (?:analyst|architect|engineer)",
            r"database", r"(?-i:\bDBA\b)", r"data (?:analyst|engineer|architect|scientist|governance)",
            r"business (?:systems|intelligence)", r"(?-i:\bBI\b) (?:analyst|developer)",
            r"help ?desk", r"service desk", r"desktop support", r"technical support",
            r"(?-i:\bERP\b)", r"(?-i:\bSAP\b)", r"(?-i:\bHRIS\b)", r"(?-i:\bGIS\b)", r"geomatics",
            r"solutions? architect", r"enterprise architect", r"application(?:s)? (?:analyst|support|developer|specialist)",
            r"web (?:developer|designer|content)", r"(?-i:\bUX\b)", r"(?-i:\bUI\b)",
            r"infrastructure (?:analyst|specialist|administrator)", r"telecom", r"(?-i:\bSCADA\b)",
        ],
        "exclude": [r"road|transportation infrastructure", r"water systems?", r"(?:recreation|aquatics?|camp|fitness|arts|community|seniors?|youth|activity) programmer"],
    },
    "HR": {
        "include": [
            r"human resources?", r"(?-i:\bHR\b)", r"(?-i:\bHRIS\b)", r"people (?:and|&) culture",
            r"people services", r"talent", r"recruit", r"staffing", r"employee relations",
            r"labou?r relations", r"compensation", r"benefits (?:analyst|specialist|administrator|coordinator)",
            r"payroll", r"pension", r"organizational (?:development|effectiveness)",
            r"learning (?:and|&) development", r"training (?:and|&) development",
            r"workforce (?:planning|development)", r"disability management", r"return to work",
            r"attendance management", r"health (?:and|&) safety (?:advisor|specialist|coordinator|consultant|officer|lead|manager)",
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


def categorize(title: str, department: str = "") -> list[str]:
    text = f"{title} | {department}"
    out = []
    for name, (inc, exc) in _COMPILED.items():
        if inc.search(text) and not (exc and exc.search(text)):
            out.append(name)
    return out
