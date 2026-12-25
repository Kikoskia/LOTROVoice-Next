"""Conservative OCR cleanup: preserve words, accents and punctuation."""
from pathlib import Path
import re
import unicodedata
import globalVariables


def create_replace_string_file():
    path = Path(globalVariables.config_path) / "replace_string.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(exist_ok=True)


def replace_strings(text):
    create_replace_string_file()
    path = Path(globalVariables.config_path) / "replace_string.txt"
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if "," not in line:
            continue
        before, after = line.split(",", 1)
        if before.strip():
            text = text.replace(before.strip(), "" if after.strip() == '""' else after.strip())
    return text


def clear(text):
    text = unicodedata.normalize("NFC", replace_strings(text))
    # Letters, combining marks, numbers and punctuation include accented
    # fantasy names and curly quotes. Only remove OCR controls/symbol noise.
    text = "".join(ch for ch in text if ch.isspace() or unicodedata.category(ch)[0] in "LMNP")
    return "\n".join(re.sub(r"\s+", " ", line).strip() for line in text.splitlines()).strip()
