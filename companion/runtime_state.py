"""Validation and recovery of the local preferences file."""

import json
import math
import tempfile
import time
from ensemble import valid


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
                "colour",
            )
        )
        and type(row.get("variation", 0)) is int
        and number(row.get("pitch", 0))
        and abs(row.get("pitch", 0)) <= 4
    )


def read_settings(path):
    if not path.exists():
        return {}, False
    for wait in (.1, .2, .4, .8, None):      # Another program may be looking at it, such as a virus scanner.
        try:
            raw = path.read_bytes()
            break
        except OSError:
            if wait is None:
                return {}, True
            time.sleep(wait)
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError()
    except (ValueError, RecursionError):
        return {}, True
    repaired = False
    for key, check in [
        ("assignments", valid),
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
        "group",
        "style",
        "routing",
        "engine",
        "narrator_register",
        "narrator_mode",
        "studio_device",
        "policy",
        "narrator_pitch",
        "listen",
        "learning",
        "tray",
        "use_region",
        "lore",
        "keep_old",
        "cast",
        "wait",
        "ask",
        "button",
        "button_why",
        "button_shy",
        "admin",
    ):
        if key not in data:
            continue
        value = data[key]
        if key in ("speed", "volume", "intensity"):
            good = number(value) and (
                0.75 <= value <= 1.3 if key == "speed" else 0 <= value <= 100
            )
        elif key in ("listen", "learning", "tray", "use_region", "lore", "keep_old", "ask", "button", "admin"):
            good = isinstance(value, bool)
        elif key == "wait":
            good = number(value) and 0 <= value <= 10
        elif key == "cast":
            good = type(value) is int
        elif key == "policy":
            good = value in ("switch", "queue")
        elif key == "narrator_pitch":
            good = number(value) and abs(value) <= 4
        elif key == "narrator":
            good = valid(value)
        elif key == "button_shy":
            good = isinstance(value, list) and all(isinstance(v, str) for v in value)
        elif key == "recent":
            good = isinstance(value, list) and all(valid(v) for v in value)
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
