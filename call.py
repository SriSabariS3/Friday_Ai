"""A hands-free voice call with Friday.

Start it from the app's sidebar, or run:  python call.py [--allow-actions] [--folder PATH]
Say "goodbye" to hang up.
"""
import argparse
import collections
import io
import os
import re
import sys
import tempfile
import time
import traceback
import wave
from pathlib import Path

import numpy as np

from friday import actions, brain, config, llm, privacy, voice

RATE, BLOCK = 16000, 480  # 16 kHz microphone audio, read in 30 ms blocks
HANGUP = re.compile(r"\b(goodbye|bye|hang up|end (the )?call|stop listening)\b", re.I)
CALL_STYLE = " This is a live voice call. Sound like a friendly person and keep it short."
ACTIONS_ON = (
    " You can act on the user's computer with the tools, but only when they clearly ask you to do"
    " something there. The user approves every action on screen."
)
ACTIONS_OFF = " You cannot control the user's computer in this call. If asked, say they can switch on 'Let Friday use my computer' in the app."


def rms(block):
    return float(np.sqrt(np.mean(block.astype(np.float32) ** 2)))


def record_utterance(read_block):
    """Wait for someone to speak, then return the audio once they pause."""
    noise = float(np.mean([rms(read_block()) for _ in range(15)]))  # about half a second of room noise
    threshold = float(os.getenv("FRIDAY_MIC_THRESHOLD", min(max(noise * 3, 350), 1500)))
    before = collections.deque(maxlen=10)  # keep the last 0.3 s so the first word isn't cut off
    frames, loud, quiet, talking = [], 0, 0, False
    while True:
        block = read_block()
        level = rms(block)
        if not talking:
            before.append(block)
            loud = loud + 1 if level > threshold else 0
            if loud >= 3:
                talking, frames, quiet = True, list(before), 0
        else:
            frames.append(block)
            quiet = quiet + 1 if level < threshold else 0
            if quiet >= 30 or len(frames) > RATE // BLOCK * 30:  # 0.9 s of silence, or 30 s maximum
                return np.concatenate(frames)


def listen():
    import sounddevice as sd

    with sd.InputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=BLOCK) as stream:
        while True:
            audio = record_utterance(lambda: stream.read(BLOCK)[0].reshape(-1))
            if len(audio) > RATE // 2:  # ignore coughs and clicks shorter than half a second
                return audio


def to_wav(audio):
    path = tempfile.NamedTemporaryFile(suffix=".wav", delete=False).name
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(audio.tobytes())
    return path


def play_mp3(data):
    import av
    import sounddevice as sd

    out_rate, chunks = 24000, []
    with av.open(io.BytesIO(data)) as container:
        resampler = av.AudioResampler(format="s16", layout="mono", rate=out_rate)
        for frame in container.decode(audio=0):
            chunks += [f.to_ndarray().reshape(-1) for f in resampler.resample(frame)]
        chunks += [f.to_ndarray().reshape(-1) for f in resampler.resample(None)]
    if chunks:
        sd.play(np.concatenate(chunks), out_rate)
        sd.wait()


def respond(text, history, tools, folder, say):
    messages, _ = brain.build_messages(text, history, True, spoken=True)
    messages[0]["content"] += CALL_STYLE + (ACTIONS_ON if tools else ACTIONS_OFF)
    if not tools:
        return llm.ask(messages)
    reply = llm.chat_tools(messages, tools)
    calls = reply.tool_calls or []
    if not calls:
        return reply.content
    messages.append(reply)
    for call in calls:
        name = call.function.name
        result = actions.execute(name, dict(call.function.arguments or {}), folder, announce=say)
        messages.append({"role": "tool", "content": result, "tool_name": name})
    return llm.ask(messages)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-actions", action="store_true", help="let Friday use the computer (asks every time)")
    parser.add_argument("--private", action="store_true", help="save nothing from this call")
    parser.add_argument("--folder", default=str(config.WORKSPACE_DIR), help="the only folder Friday may read and write")
    args = parser.parse_args()
    folder = Path(args.folder).expanduser()
    folder.mkdir(parents=True, exist_ok=True)

    if llm.installed_models() is None:
        input("Ollama isn't running. Start it, then try again. Press Enter to close.")
        return
    tools = actions.TOOLS if args.allow_actions else None
    log_file = config.CALLS_DIR / f"call_{time.strftime('%Y%m%d_%H%M%S')}.txt"

    state = {"private": args.private}  # in private mode nothing from the call is written to disk

    def log(who, text):
        print(f"{who}: {text}", flush=True)
        if not state["private"]:
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(f"{who}: {text}\n")

    def hear(audio):
        """Turn a recording into text, then delete the temporary sound file straight away."""
        wav = to_wav(audio)
        try:
            return voice.transcribe(wav)
        finally:
            Path(wav).unlink(missing_ok=True)

    def say(text):
        log("Friday", text)
        mp3 = voice.speak(text)
        if mp3:
            play_mp3(mp3)
        else:
            print("(I can't speak right now. Speech needs an internet connection.)")

    print("Loading the speech model...", flush=True)
    hear(np.zeros(RATE, dtype="int16"))  # warm-up so the first turn isn't slow
    say("Hi, I'm Friday. I'm listening." + (" I can use your computer if you ask, with your permission." if tools else ""))
    history = []
    try:
        while True:
            print("Listening...", flush=True)
            text = hear(listen())
            if len(text) < 2:
                continue
            log("You", text)
            if HANGUP.search(text) and len(text.split()) <= 6:
                say("Goodbye! Talk to you soon.")
                break
            if privacy.WIPE.search(text):
                if actions.ask_permission(
                    "Delete everything Friday has stored (search index, uploads, call transcripts, saved notes)?"
                    " Your own files are not touched."
                ):
                    privacy.wipe()
                    state["private"] = True  # nothing more is saved from this call
                    say("Done. I deleted what I had stored, and I won't save the rest of this call.")
                else:
                    say("Okay, I kept everything.")
                continue
            if privacy.STOP_ACCESS.search(text):
                tools = None
                say("Okay. I won't touch your computer for the rest of this call.")
                continue
            if privacy.NO_STORE.search(text):
                state["private"] = True
                log_file.unlink(missing_ok=True)
                say("Okay. I'm not saving anything from this call, and I deleted what I had written down so far.")
                continue
            try:
                reply = respond(text, history, tools, folder, say)
            except Exception as e:
                print("Error:", e)
                reply = "Sorry, something went wrong on my side. Could you say that again?"
            history += [{"role": "user", "content": text}, {"role": "assistant", "content": reply}]
            say(reply)
    except KeyboardInterrupt:
        print("Call ended.")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        input("\nSomething went wrong. Press Enter to close.")