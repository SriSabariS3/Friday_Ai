"""Speech in (faster-whisper, offline) and speech out (edge-tts, free, needs internet)."""
import asyncio
import re
import tempfile
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import config


@lru_cache(maxsize=1)
def _whisper():
    from faster_whisper import WhisperModel  # downloads the model once on first use

    return WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8")


def _read_wav(path):
    """Read a PCM WAV recording as 16 kHz mono floats, or None if it isn't a plain WAV."""
    with wave.open(str(path), "rb") as w:
        rate, channels, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if width != 2:
        return None
    audio = np.frombuffer(raw, dtype="<i2").astype("float32") / 32768
    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)
    if rate != 16000 and len(audio):
        positions = np.linspace(0, len(audio) - 1, int(len(audio) * 16000 / rate))
        audio = np.interp(positions, np.arange(len(audio)), audio).astype("float32")
    return audio


def transcribe(path):
    """Turn an audio file (or the sound track of a video) into text."""
    source = str(path)
    if source.lower().endswith(".wav"):
        try:
            audio = _read_wav(path)
            if audio is not None:
                source = audio
        except Exception:
            pass  # not a plain WAV: let faster-whisper open the file itself
    segments, _ = _whisper().transcribe(source, vad_filter=True)
    return " ".join(s.text.strip() for s in segments).strip()


def speak(text):
    """Return MP3 bytes of Friday saying `text`, or None if speech isn't available."""
    spoken = re.sub(r"[*_`#>|]", "", text)[:1200]
    try:
        import edge_tts

        out = tempfile.NamedTemporaryFile(suffix=".mp3", delete=False).name
        try:
            asyncio.run(edge_tts.Communicate(spoken, config.VOICE).save(out))
            return Path(out).read_bytes()
        finally:
            Path(out).unlink(missing_ok=True)
    except Exception:
        return None