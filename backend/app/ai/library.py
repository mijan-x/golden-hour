"""The bank documents, prepared once as text. They are the same in every run."""

from __future__ import annotations

import json
from datetime import date
from functools import cached_property
from pathlib import Path

LIBRARY_FILE = Path(__file__).with_name("library.json")
CITY_ISSUER = "CITY"


class Library:
    def __init__(self, path: Path = LIBRARY_FILE):
        self._path = path

    @cached_property
    def documents(self) -> dict[str, dict]:
        return {d["id"]: d for d in json.loads(self._path.read_text(encoding="utf-8"))}

    @cached_property
    def replaced(self) -> set[str]:
        return {d["replaces"] for d in self.documents.values() if d["replaces"]}

    def in_force(self, bank: str, on: date | None = None) -> list[dict]:
        today = (on or date(2027, 1, 1)).isoformat()
        return [
            d for d in self.documents.values()
            if d["issuer"] in {bank, CITY_ISSUER} and d["id"] not in self.replaced and d["effective"] <= today
        ]

    def titles_for(self, bank: str) -> str:
        return "\n".join(f"{d['id']}: {d['title']}" for d in self.in_force(bank))

    def texts(self, bank: str, ids: list[str], limit: int = 3) -> list[dict]:
        allowed = {d["id"]: d for d in self.in_force(bank)}
        return [allowed[i] for i in ids if i in allowed][:limit]
