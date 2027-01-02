"""Validation and recovery of the local preferences file."""

import json
import math
import tempfile
from ensemble import valid
from direction import ACTORS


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
        and number(row.get("pitch", 0))
        and abs(row.get("pitch", 0)) <= 4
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
    for key in ("region", "name_region", "spot"):
        rect = data.get(key)
        if key in data and not (
            isinstance(rect, list)
            and len(rect) == (8 if key == "spot" else 4)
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
        "quality",
        "policy",
        "narrator_pitch",
        "listen",
        "learning",
        "tray",
        "use_region",
        "lore",
        "prepare",
        "trail",
        "wait",
        "ask",
        "button",
        "admin",
    ):
        if key not in data:
            continue
        value = data[key]
        if key in ("speed", "volume", "intensity"):
            good = number(value) and (
                0.75 <= value <= 1.3 if key == "speed" else 0 <= value <= 100
            )
        elif key in ("listen", "learning", "tray", "use_region", "lore", "prepare", "ask", "button", "admin"):
            good = isinstance(value, bool)
        elif key == "wait":
            good = number(value) and 0 <= value <= 10
        elif key == "trail":
            good = isinstance(value, list) and all(type(v) is int for v in value)
        elif key == "quality":
            good = value in ("Automatic", "Standard")
        elif key == "policy":
            good = value in ("switch", "queue")
        elif key == "narrator_pitch":
            good = number(value) and abs(value) <= 4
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
