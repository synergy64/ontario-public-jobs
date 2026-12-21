"""Spot the same posting arriving from two places.

Job boards such as Municipal World repeat postings we also get from the employer
itself. The copy is kept in the data but marked with `duplicate_of`, which hides
it on the page and leaves it out of notifications.
"""
from __future__ import annotations

import re

_KIND = re.compile(r"\b(city|town|township|village|municipality|corporation|united|district|regional|region|county|counties|of|the|and)\b")
_FILLER = re.compile(r"\b(of|the|and|for|a|an|to|full|part|time|permanent|temporary|contract|months?|position|vacancy|job|posting|new|regular|casual|seasonal|competition|no)\b")


def employer_key(name: str) -> tuple[str, str]:
    n = name.lower().replace("’", "'")
    kind = "county" if re.search(r"\bcount(?:y|ies)\b", n) else "region" if "region" in n else "local"
    return re.sub(r"[^a-zà-ÿ]+", "", _KIND.sub(" ", n)), kind


def title_words(title: str) -> set[str]:
    t = re.sub(r"\(.*?\)", " ", title.lower())
    return {w.rstrip("s") for w in re.findall(r"[a-zà-ÿ]{2,}|\b[ivx\d]\b", _FILLER.sub(" ", t))}


def same_title(a: set[str], b: set[str]) -> bool:
    return bool(a and b) and len(a & b) / len(a | b) >= 0.7


def mark_duplicates(jobs, aggregators: set[str]) -> None:
    """Prefer the employer's own posting, then whichever was seen first."""
    kept: dict[tuple, list[tuple[set, dict]]] = {}
    order = sorted((j for j in jobs if j.get("active")),
                   key=lambda j: (j["source_id"] in aggregators, j["first_seen"], j["source_id"], j["id"]))
    for j in jobs:
        j.pop("duplicate_of", None)
    for j in order:
        words, group = title_words(j["title"]), kept.setdefault(employer_key(j["employer"]), [])
        # one employer's own list can hold several openings with one title: only
        # compare postings that come from different sources
        twin = next((o for w, o in group if o["source_id"] != j["source_id"] and same_title(words, w)
                     and not (o["closes"] and j["closes"] and abs(int(o["closes"].replace("-", "")) - int(j["closes"].replace("-", ""))) > 1
                              and j["source_id"] not in aggregators)), None)
        if twin:
            j["duplicate_of"] = twin["id"]
        else:
            group.append((words, j))
