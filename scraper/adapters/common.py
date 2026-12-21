"""Helpers shared by adapters."""
from __future__ import annotations

import re
from urllib.parse import urljoin, urldefrag

from ..models import Job

WS = re.compile(r"\s+")


def clean(text: str | None) -> str:
    return WS.sub(" ", text or "").strip()


def absolute(base: str, href: str) -> str:
    return urldefrag(urljoin(base, href.strip()))[0]


JOB_ID = re.compile(r"(?i)^job id #?\d+\s*[:–-]\s*|\s*[–-]\s*job id #?\d+$")


def make_job(src: dict, **kw) -> Job:
    kw["title"] = JOB_ID.sub("", kw["title"])
    return Job(
        source_id=src["id"],
        employer=kw.pop("employer", None) or src["employer"],
        level=src.get("level", ""),
        **kw,
    )


def dedupe(jobs: list[Job]) -> list[Job]:
    seen, out = set(), []
    for j in jobs:
        if j.id not in seen and j.title:
            seen.add(j.id)
            out.append(j)
    return out
