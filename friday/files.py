"""Reading documents and tables, sampling video frames, and simple image editing."""
from pathlib import Path

from PIL import ImageEnhance, ImageFilter, ImageOps

from . import config, llm

TEXT_TYPES = {".txt", ".md", ".json", ".csv", ".xlsx", ".pdf", ".docx"}
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
VIDEO_TYPES = {".mp4", ".mov", ".mkv", ".avi", ".webm"}


def extract_text(path, max_rows=5000):
    """Plain text from a document. Tables become a summary plus one line per row."""
    p = Path(path)
    ext = p.suffix.lower()
    if ext in {".txt", ".md", ".json"}:
        return p.read_text("utf-8", errors="ignore")
    if ext == ".pdf":
        from pypdf import PdfReader

        return "\n\n".join(page.extract_text() or "" for page in PdfReader(str(p)).pages)
    if ext == ".docx":
        import docx

        return "\n".join(par.text for par in docx.Document(str(p)).paragraphs)
    if ext in {".csv", ".xlsx"}:
        import pandas as pd

        if ext == ".csv":
            df = pd.read_csv(p, nrows=max_rows, encoding_errors="ignore")
        else:
            df = pd.read_excel(p, nrows=max_rows)
        summary = (
            f"Table {p.name}: {len(df)} rows. Columns: {', '.join(map(str, df.columns))}\n"
            + df.describe(include="all").to_string()[:3000]
        )
        rows = "\n".join(
            "; ".join(f"{c}={v}" for c, v in row.items() if pd.notna(v))
            for row in df.to_dict("records")
        )
        return summary + "\n\n" + rows
    raise ValueError(f"Friday can't read {ext} files yet.")


def video_frames(path, n=6):
    """Save n evenly spaced frames from a video and return their paths."""
    import cv2

    p = Path(path)
    cap = cv2.VideoCapture(str(p))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    saved = []
    for i in range(n):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(total * (i + 0.5) / n))
        ok, frame = cap.read()
        if ok:
            target = config.UPLOAD_DIR / f"{p.stem}_frame{i + 1}.jpg"
            cv2.imwrite(str(target), frame)
            saved.append(target)
    cap.release()
    return saved


EDIT_PROMPT = """Turn the image-editing request into JSON: {"ops": [ ... ]}.
Allowed ops (use only these):
{"op": "grayscale"}
{"op": "rotate", "degrees": 90}        (clockwise)
{"op": "flip"}                         (mirror left-right)
{"op": "flip_vertical"}
{"op": "resize", "scale": 0.5}
{"op": "thumbnail", "max_size": 512}
{"op": "blur", "radius": 3}
{"op": "sharpen"}
{"op": "brightness", "factor": 1.3}    (above 1 is brighter)
{"op": "contrast", "factor": 1.3}
Return only the JSON."""


def plan_edit(instruction):
    """Ask the language model which edits the request means."""
    data = llm.ask_json(f"{EDIT_PROMPT}\n\nRequest: {instruction}")
    ops = data.get("ops", []) if isinstance(data, dict) else data
    return ops if isinstance(ops, list) else []


def apply_ops(img, ops):
    img = img.convert("RGB")
    for op in ops:
        name = op.get("op")
        if name == "grayscale":
            img = ImageOps.grayscale(img).convert("RGB")
        elif name == "rotate":
            img = img.rotate(-float(op.get("degrees", 90)), expand=True)
        elif name == "flip":
            img = ImageOps.mirror(img)
        elif name == "flip_vertical":
            img = ImageOps.flip(img)
        elif name == "resize":
            s = float(op.get("scale", 0.5))
            img = img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))))
        elif name == "thumbnail":
            img = img.copy()
            img.thumbnail((int(op.get("max_size", 512)),) * 2)
        elif name == "blur":
            img = img.filter(ImageFilter.GaussianBlur(float(op.get("radius", 3))))
        elif name == "sharpen":
            img = img.filter(ImageFilter.SHARPEN)
        elif name == "brightness":
            img = ImageEnhance.Brightness(img).enhance(float(op.get("factor", 1.3)))
        elif name == "contrast":
            img = ImageEnhance.Contrast(img).enhance(float(op.get("factor", 1.3)))
    return img