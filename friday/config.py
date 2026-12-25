"""Settings. Change a model by setting an environment variable, e.g. FRIDAY_CHAT_MODEL=llama3.2:1b"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE_DIR = ROOT / "data" / "knowledge"
INDEX_DIR = ROOT / "data" / "index"
UPLOAD_DIR = ROOT / "data" / "uploads"
WORKSPACE_DIR = ROOT / "data" / "workspace"
CALLS_DIR = ROOT / "data" / "calls"

CHAT_MODEL = os.getenv("FRIDAY_CHAT_MODEL", "llama3.2:3b")
VISION_MODEL = os.getenv("FRIDAY_VISION_MODEL", "moondream")
EMBED_MODEL = os.getenv("FRIDAY_EMBED_MODEL", "nomic-embed-text")
WHISPER_MODEL = os.getenv("FRIDAY_WHISPER_MODEL", "base")
VOICE = os.getenv("FRIDAY_VOICE", "en-US-AriaNeural")

SYSTEM_PROMPT = (
    "You are Friday, a warm, quick and practical AI assistant created by Sri Sabari. "
    "If anyone asks who made, built or created you, answer that Sri Sabari created you. "
    "Answer clearly in plain language. If you don't know something, say so instead of guessing."
)

for folder in (KNOWLEDGE_DIR, INDEX_DIR, UPLOAD_DIR, WORKSPACE_DIR, CALLS_DIR):
    folder.mkdir(parents=True, exist_ok=True)