"""Lenient date parsing for the many formats job boards use."""
from __future__ import annotations

import re
from datetime import datetime
from email.utils import parsedate_to_datetime

_FORMATS = [
    "%Y-%m-%d", "%Y/%m/%d", "%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%d %B %Y",
    "%m/%d/%Y", "%d/%m/%Y", "%b %d %Y", "%B %d %Y", "%A, %B %d, %Y", "%a, %b %d, %Y",
]
_DATE_RE = re.compile(
    r"(\d{4}-\d{2}-\d{2})"
    r"|((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4})"
    r"|(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?,?\s+\d{4})"
    r"|(\d{1,2}/\d{1,2}/\d{4})",
    re.I,
)


def parse_date(text: str | None) -> str:
    """Return YYYY-MM-DD or '' if no date can be found."""
    if not text:
        return ""
    text = " ".join(text.split())
    try:  # RFC 822 (RSS pubDate)
        return parsedate_to_datetime(text).date().isoformat()
    except (TypeError, ValueError, IndexError):
        pass
    m = _DATE_RE.search(text)
    candidate = m.group(0) if m else text
    candidate = candidate.replace("Sept", "Sep").replace(".", "")
    candidate = re.sub(r"\s+,", ",", candidate)
    for fmt in _FORMATS:
        try:
            return datetime.strptime(candidate, fmt).date().isoformat()
        except ValueError:
            continue
    if m and m.group(1):
        return m.group(1)
    return ""
