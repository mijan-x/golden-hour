"""The bank documents, prepared once as text. They are the same in every run."""

from __future__ import annotations

import json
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

    def for_answers(self, banks: set[str]) -> list[dict]:
        """What may answer a customer's question: also notices about a date that is still to come."""
        issuers = banks | {CITY_ISSUER}
        return [d for d in self.documents.values() if d["issuer"] in issuers and d["id"] not in self.replaced]

    def titles_for(self, banks: set[str]) -> str:
        return "\n".join(f"{d['id']}: {d['title']} (from {d['effective']})" for d in self.for_answers(banks))

    def texts(self, banks: set[str], ids: list[str], limit: int = 3) -> list[dict]:
        allowed = {d["id"]: d for d in self.for_answers(banks)}
        return [allowed[i] for i in ids if i in allowed][:limit]
