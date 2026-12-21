"""Read the advertised pay out of a posting's text."""
from __future__ import annotations

import re

NUM = r"\d{1,3}(?:,\s?\d{3})+(?:\.\d{1,4})?|\d+(?:\.\d{1,4})?"
UNIT = (r"(?P<{0}>\s*(?:\(?CAD\)?\s*)?(?:/|\bper\b|\ban?\b|\beach\b)?\s*\(?(?:hour(?:ly)?|hrs?|h|annum|annual(?:ly)?|year(?:ly)?|yr|"
        r"weekly|bi-?weekly|monthly|daily)\b\.?|\s*(?:/|\bper\b|\ban?\b)\s*(?:week|month|day|call|shift|meeting)\b)?")
PAY = re.compile(
    rf"(?P<d>\$)?\s?(?P<a>{NUM})(?P<ka>\s?[kK]\b)?" + UNIT.format("ua")
    + rf"(?:\s*(?:-|–|—|−|\bto\b|\band\b|\bup to\b)+\s*(?P<d2>\$)?\s?(?P<b>{NUM})(?P<kb>\s?[kK]\b)?" + UNIT.format("ub") + ")?", re.I)
WORD = re.compile(r"(?i)salar(?:y|ies)|wages?\b|\bpay\b|pay ?(?:rate|range|band)|\brates?\b|compensation|remuneration|hourly|per hour|earn")
# money that isn't the pay for the job
OTHER = re.compile(r"(?i)insurance|\bfees?\b|budget|million|billion|bonus|reimburs|allowance|liability|premium|deductible|"
                   r"scholarship|\bgrants?\b|deposit|fines?\b|boots?\b|clothing|subsid|benefit (?:of|up)|in lieu|mileage|\bcost|spending account|"
                   r"assets\b|revenue|donat|discount|tuition")


def _num(s: str, k: str | None) -> float:
    return float(re.sub(r"[,\s]", "", s)) * (1000 if k else 1)


def _money(v: float, unit: str) -> str:
    return f"${v:,.0f}" if unit == "yr" else f"${v:,.2f}"


def find_pay(text: str) -> str:
    """Best guess at the advertised pay, e.g. "$32.10 to $38.50/hr", or ""."""
    text = re.sub(r"\s+", " ", text.replace("\u200b", ""))
    best, best_score = "", 0
    for m in PAY.finditer(text):
        before = text[max(0, m.start() - 70):m.start()]
        words = list(WORD.finditer(before))
        near = bool(words) and len(before) - words[-1].end() <= 60
        if not m["d"] and not (words and len(before) - words[-1].end() <= 22
                               and re.fullmatch(r"\d\d\.\d\d+|\d{2,3},\d{3}(?:\.\d+)?", m["a"])):
            continue
        a = _num(m["a"], m["ka"] or (m["kb"] if m["b"] and _num(m["a"], None) < 1000 else None))
        b = _num(m["b"], m["kb"]) if m["b"] else None
        said = f"{m['ua'] or ''} {m['ub'] or ''}".lower()
        if re.search(r"week|month|day|daily|call|shift|meeting", said):
            continue
        if 15 <= a <= 250 and "ann" not in said and "year" not in said and "yr" not in said:
            unit, top = "hr", 250
        elif 25_000 <= a <= 700_000 and not re.search(r"\bh(?:ou)?rs?\b|hourly", said):
            unit, top = "yr", 700_000
        else:
            continue
        if b is not None and not (a <= b <= min(top, a * 3)):
            b = None  # not really a range
        other = list(OTHER.finditer(before[-45:]))
        if re.match(r"(?i)\s*(?:per\b|/\s*[a-z]|million|billion|premium|m\b)", text[m.end():]) or (
                other and not (words and words[-1].start() > len(before[:-45]) + other[-1].start())):
            continue
        score = 3 * near + 2 * bool(said.strip()) + 2 * (b is not None) + bool(m["d"])
        if score > best_score and score >= 3:  # a bare dollar figure isn't enough
            best_score = score
            best = _money(a, unit) + (f" to {_money(b, unit)}" if b and b != a else "") + f"/{unit}"
    return best
