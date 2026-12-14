from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class JsonCache:
    """Stores raw API responses on disk, one file per (event_type, start, end) request."""

    def __init__(self, directory: str | Path):
        self.directory = Path(directory)

    def _path(self, event_type: str, start: str, end: str) -> Path:
        return self.directory / event_type / f"{start}_{end}.json"

    def get(self, event_type: str, start: str, end: str) -> list[dict[str, Any]] | None:
        p = self._path(event_type, start, end)
        if not p.exists():
            return None
        with open(p) as fh:
            return json.load(fh)

    def put(self, event_type: str, start: str, end: str, records: list[dict[str, Any]]) -> None:
        p = self._path(event_type, start, end)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        with open(tmp, "w") as fh:
            json.dump(records, fh)
        tmp.replace(p)
