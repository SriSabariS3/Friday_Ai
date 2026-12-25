"""Friday's data library: split files into chunks, embed them, and search by meaning.

Everything is stored in two small files (chunks.json + vectors.npy), so there is no database to install.
"""
import json
import re
import time
from pathlib import Path

import numpy as np

from . import config, files, llm

INDEX_FILE = config.INDEX_DIR / "chunks.json"
VEC_FILE = config.INDEX_DIR / "vectors.npy"


def chunk_text(text, size=900, overlap=150):
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    chunks, i = [], 0
    while i < len(text):
        chunks.append(text[i : i + size])
        i += size - overlap
    return chunks


def _embed_all(texts, prefix):
    out = []
    for i in range(0, len(texts), 16):
        out += llm.embed([prefix + t for t in texts[i : i + 16]])
    vecs = np.array(out, dtype="float32")
    if len(vecs):
        vecs /= np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-9
    return vecs


def _load():
    if INDEX_FILE.exists() and VEC_FILE.exists():
        return json.loads(INDEX_FILE.read_text("utf-8")), np.load(VEC_FILE)
    return [], np.zeros((0, 0), dtype="float32")


def _save(chunks, vecs):
    INDEX_FILE.write_text(json.dumps(chunks), "utf-8")
    np.save(VEC_FILE, vecs)


def add_file(path):
    """Index one file, replacing any older copy of it. Returns the number of chunks added."""
    path = Path(path)
    new = [{"source": path.name, "text": c} for c in chunk_text(files.extract_text(path))]
    if not new:
        return 0
    vecs = _embed_all([c["text"] for c in new], "search_document: ")
    chunks, old = _load()
    keep = [i for i, c in enumerate(chunks) if c["source"] != path.name]
    kept_vecs = old[keep] if len(old) else old
    merged = np.vstack([kept_vecs, vecs]) if len(kept_vecs) else vecs
    _save([chunks[i] for i in keep] + new, merged)
    return len(new)


def add_note(text):
    """Save a typed or spoken note into the library and index it."""
    folder = config.KNOWLEDGE_DIR / "notes"
    folder.mkdir(exist_ok=True)
    path = folder / f"note_{time.strftime('%Y%m%d_%H%M%S')}.txt"
    path.write_text(text, "utf-8")
    return add_file(path)


def build_index(progress=None):
    """Re-index everything in data/knowledge from scratch. Returns the chunk count."""
    INDEX_FILE.unlink(missing_ok=True)
    VEC_FILE.unlink(missing_ok=True)
    paths = [p for p in sorted(config.KNOWLEDGE_DIR.rglob("*")) if p.is_file() and p.suffix.lower() in files.TEXT_TYPES]
    total = 0
    for n, p in enumerate(paths, 1):
        try:
            total += add_file(p)
        except Exception as e:
            print(f"Skipped {p.name}: {e}")
        if progress:
            progress(n / len(paths))
    return total


def search(query, k=4, min_score=0.25):
    chunks, vecs = _load()
    if not chunks:
        return []
    q = _embed_all([query], "search_query: ")[0]
    scores = vecs @ q
    best = [i for i in np.argsort(-scores)[:k] if scores[i] >= min_score]
    return [{**chunks[i], "score": float(scores[i])} for i in best]


def stats():
    chunks, _ = _load()
    if not chunks:
        return "Nothing indexed yet."
    return f"{len(chunks)} chunks from {len({c['source'] for c in chunks})} files."