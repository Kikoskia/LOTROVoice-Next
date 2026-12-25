"""Main-thread scan ownership and validation of the local preferences file."""

import json
import math
import tempfile
import time
from ensemble import valid
from direction import ACTORS


class Scans:
    """Only the latest owner can release a scan. Bound orphaned native calls."""

    def __init__(self):
        self.owner = None
        self.pending = set()
        self.deadline = 0

    def start(self):
        if self.owner is not None or len(self.pending) >= 2:
            return None
        self.owner = object()
        self.pending.add(self.owner)
        self.deadline = (
            time.monotonic() + 14
        )  # a manual name and body can require two OCR calls
        return self.owner

    def expire(self):
        if self.owner is not None and time.monotonic() >= self.deadline:
            self.owner = None
            return True
        return False

    def release(self, ticket):
        self.pending.discard(ticket)
        if ticket is None or ticket is not self.owner:
            return False
        self.owner = None
        return True


def number(n):
    return type(n) in (int, float) and abs(n) < 1e10 and math.isfinite(n)


def valid_record(row):
    return (
        isinstance(row, dict)
        and all(
            isinstance(row.get(k, ""), str)
            for k in (
                "name",
                "role",
                "mode",
                "group",
                "style",
                "note",
                "register",
                "actor",
                "colour",
            )
        )
        and type(row.get("variation", 0)) is int
        and ("actor" not in row or row["actor"] in ACTORS)
    )


def read_settings(path):
    if not path.exists():
        return {}, False
    try:
        raw = path.read_bytes()
    except OSError:
        return {}, True
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError()
    except (ValueError, RecursionError):
        return {}, True
    repaired = False
    for key, check in [
        ("assignments", valid),
        ("studio_cast", valid_record),
        ("cast_notes", valid_record),
        ("words", lambda v: isinstance(v, str)),
    ]:
        if key not in data:
            continue
        original = data[key]
        source = original if isinstance(original, dict) else {}
        data[key] = {k: v for k, v in source.items() if check(v)}
        repaired |= original != data[key]
    for key in ("region", "name_region"):
        rect = data.get(key)
        if key in data and not (
            isinstance(rect, list)
            and len(rect) == 4
            and all(number(n) and 0 <= n <= 1 for n in rect)
            and rect[0] < rect[2]
            and rect[1] < rect[3]
        ):
            data.pop(key)
            repaired = True
    for key in (
        "speed",
        "volume",
        "intensity",
        "narrator",
        "recent",
        "recent_actors",
        "group",
        "style",
        "routing",
        "engine",
        "narrator_register",
        "narrator_mode",
        "studio_device",
    ):
        if key not in data:
            continue
        value = data[key]
        if key in ("speed", "volume", "intensity"):
            good = number(value) and (
                0.75 <= value <= 1.3 if key == "speed" else 0 <= value <= 100
            )
        elif key == "narrator":
            good = valid(value)
        elif key in ("recent", "recent_actors"):
            good = isinstance(value, list) and all(
                valid(v) if key == "recent" else isinstance(v, str) for v in value
            )
        else:
            good = isinstance(value, str)
        if not good:
            del data[key]
            repaired = True
    return data, repaired


def backup_settings(path):
    original = path.read_bytes()
    with tempfile.NamedTemporaryFile(
        dir=path.parent, prefix="settings-recovery-", suffix=".json", delete=False
    ) as out:
        out.write(original)
