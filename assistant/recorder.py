"""The Flight Recorder: a tamper-evident audit log of everything the assistant did.

Every entry carries the hash of the entry before it, like links in a chain.
Change, remove or reorder any entry afterwards and verify() points at the
first entry that no longer fits.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

GENESIS = "0" * 64  # the "previous hash" of the very first entry


def _digest(entry: dict) -> str:
    body = {key: value for key, value in entry.items() if key != "hash"}
    text = json.dumps(body, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class FlightRecorder:
    """Collects audit entries. Each one is a plain dict that can be saved as JSON."""

    def __init__(self, entries: list[dict] | None = None):
        self.entries: list[dict] = entries or []

    def record(self, kind: str, **data) -> dict:
        """Add one entry to the end of the chain and return it."""
        entry = {
            "n": len(self.entries),
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "kind": kind,
            "data": data,
            "prev": self.entries[-1]["hash"] if self.entries else GENESIS,
        }
        entry["hash"] = _digest(entry)
        self.entries.append(entry)
        return entry

    def verify(self) -> int | None:
        """None if the whole chain is intact, otherwise the number of the first broken entry."""
        previous = GENESIS
        for position, entry in enumerate(self.entries):
            if entry.get("n") != position or entry.get("prev") != previous or entry.get("hash") != _digest(entry):
                return position
            previous = entry["hash"]
        return None

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.entries, handle, indent=2)

    @classmethod
    def load(cls, path: str) -> "FlightRecorder":
        with open(path, encoding="utf-8") as handle:
            return cls(json.load(handle))
