"""Shared data types."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field, asdict


@dataclass
class Job:
    source_id: str
    employer: str
    title: str
    url: str
    location: str = ""
    department: str = ""
    posted: str = ""      # ISO date (YYYY-MM-DD) when known
    closes: str = ""      # ISO date when known
    level: str = ""       # municipal level: city, region, county, town, township, province, board
    categories: list[str] = field(default_factory=list)

    @property
    def id(self) -> str:
        key = f"{self.source_id}|{self.url.strip().lower()}"
        return hashlib.sha1(key.encode()).hexdigest()[:16]

    def to_dict(self) -> dict:
        d = asdict(self)
        d["id"] = self.id
        return d
