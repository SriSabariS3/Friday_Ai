"""Privacy controls: what Friday may store, what it may never touch, and how to erase its own data."""
import json
import re
import shutil
from pathlib import Path

from . import config

SETTINGS_FILE = config.ROOT / "data" / "settings.json"
DEFAULT_BLOCKED = ["password", "secret", ".env", "bank", "private"]

# Sentences Friday understands, in chat or on a call
NEG = r"(don'?t|do not|never|stop|not to)"
STOP_ACCESS = re.compile(NEG + r"\b[^.?!]*\b(access\w*|touch\w*|open\w*|read\w*)\b[^.?!]*\b(files?|computer|folders?|system|pc|laptop)\b", re.I)
NO_STORE = re.compile(NEG + r"\b[^.?!]*\b(stor\w*|sav\w*|record\w*|keep\w*)\b[^.?!]*\b(my|our|friday\w*|anything|everything|any)\b", re.I)
WIPE = re.compile(
    r"\b(delete|erase|wipe|clear|remove|forget)\b[^.?!]*\b(data|information|info|history|memory|everything|anything|records?)\b"
    r"[^.?!]*\b(friday|database|storage|you|your|stored|saved)\b",
    re.I,
)


def _load():
    try:
        return json.loads(SETTINGS_FILE.read_text("utf-8"))
    except Exception:
        return {}


def get(key, default=None):
    return _load().get(key, default)


def save(key, value):
    settings = _load()
    settings[key] = value
    SETTINGS_FILE.write_text(json.dumps(settings), "utf-8")


def blocked_words():
    words = get("blocked_words")
    words = words if isinstance(words, list) else DEFAULT_BLOCKED
    return [w.strip().lower() for w in words if str(w).strip()]


def is_blocked(relative_path):
    """True if a file or folder name contains a word on the 'never touch' list."""
    name = str(relative_path).lower()
    return any(word in name for word in blocked_words())


def wipe(include_library=False):
    """Delete Friday's own stored data. Never touches anything outside Friday's data folder.

    Returns a list like ["search index: 3 file(s)", ...].
    """
    data_root = (config.ROOT / "data").resolve()
    folders = {
        "saved notes": config.KNOWLEDGE_DIR / "notes",
        "search index": config.INDEX_DIR,
        "uploaded files": config.UPLOAD_DIR,
        "call transcripts": config.CALLS_DIR,
    }
    if include_library:
        folders["datasets in Friday's library"] = config.KNOWLEDGE_DIR
    report = []
    for label, folder in folders.items():
        folder = Path(folder).resolve()
        if data_root not in folder.parents:
            continue  # safety: only ever delete inside Friday's own data folder
        count = sum(1 for p in folder.rglob("*") if p.is_file()) if folder.exists() else 0
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True, exist_ok=True)
        report.append(f"{label}: {count} file(s)")
    return report