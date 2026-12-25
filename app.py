"""Friday — a free AI assistant. Start it with:  streamlit run app.py"""
import io
import re
import tempfile
from pathlib import Path

import streamlit as st
from PIL import Image

from friday import actions, brain, callui, config, files, knowledge, llm, privacy, privacyui, voice

st.set_page_config(page_title="Friday", page_icon="✨", initial_sidebar_state="expanded")

st.markdown(
    """
<style>
#MainMenu, footer {visibility: hidden;}
.block-container {max-width: 800px; padding-top: 1.2rem; padding-bottom: 5rem;}
html, body, .stApp {font-family: "Segoe UI", system-ui, -apple-system, sans-serif;}
.hdr {display: flex; gap: .8rem; align-items: center; margin-bottom: .6rem;}
.logo {width: 42px; height: 42px; border-radius: 12px; background: #0F6E73; color: #fff;
       display: grid; place-items: center; font-size: 1.4rem;}
.hdr .name {font-size: 1.35rem; font-weight: 650; line-height: 1.1;}
.hdr .sub {font-size: .85rem; opacity: .65;}
.hero {text-align: center; padding: 3rem 0 1.5rem;}
.hero h1 {font-size: 2.1rem; font-weight: 650; margin: 0 0 .4rem; padding: 0;}
.hero p {opacity: .7; margin: 0;}
div.stButton > button {width: 100%; border-radius: 12px; text-align: left; padding: .7rem 1rem;}
[data-testid="stChatMessage"] {background: transparent; padding: .3rem 0;}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {flex-direction: row-reverse;}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) [data-testid="stMarkdownContainer"] {
    background: #0F6E73; border-radius: 18px 18px 4px 18px; padding: .6rem 1rem;
    width: fit-content; max-width: 100%; margin-left: auto;}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) [data-testid="stMarkdownContainer"] * {color: #fff;}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) [data-testid="stImage"] {margin-left: auto;}
</style>
<div class="hdr"><div class="logo">✦</div>
<div><div class="name">Friday</div><div class="sub">Private AI assistant. Runs on your computer.</div></div></div>
""",
    unsafe_allow_html=True,
)

try:  # browsers only allow the microphone on localhost or https
    host = st.context.headers.get("Host") or ""
    if host and not re.match(r"^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$", host):
        st.warning(f"You opened Friday at {host}. Browsers block the microphone on that address. Open http://localhost:8501 instead.")
except Exception:
    pass

AVATAR = "✨"
FILE_TYPES = sorted(e.lstrip(".") for e in files.IMAGE_TYPES | files.VIDEO_TYPES | files.TEXT_TYPES)
EDIT = re.compile(
    r"\b(rotate|flip|mirror|gr[ae]yscale|black and white|blur|sharpen|bright\w*|dark\w*|contrast|resize|shrink|enlarge|smaller|bigger)\b",
    re.I,
)
NOTE = re.compile(r"^\s*(remember\b[:,]?|note:)\s*", re.I)
SUGGESTIONS = [
    "What can you do?",
    "What's in my data library?",
    "Explain machine learning in simple words",
    "Help me write a polite email to my manager",
]
ACTIONS_ON = (
    " You can act on the user's computer with the tools: open websites and apps, search the web, and list, read or"
    " create files in the folder they allowed. When they ask about their files or want something done on their"
    " computer, call the right tool instead of guessing. They approve every action."
)
ACTIONS_OFF = (
    " You cannot access the user's files or computer right now. If they ask for that, tell them to switch on"
    " 'Let Friday use my computer' in the sidebar."
)
ss = st.session_state
ss.setdefault("messages", [])
ss.setdefault("private_mode", privacy.get("private_mode", False))
ss.setdefault("blocked_words", ", ".join(privacy.blocked_words()))
if ss.pop("turn_off_access", False):  # "don't access my files" was said in chat
    ss.allow_computer = False
if "set_private" in ss:  # "don't store my information" was said in chat
    ss.private_mode = ss.pop("set_private")
    privacy.save("private_mode", ss.private_mode)


# ------------------------------------------------------------------ helpers
def save_temp(data, suffix):
    f = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    f.write(data)
    f.close()
    return f.name


def kind_of(path):
    ext = Path(path).suffix.lower()
    return "image" if ext in files.IMAGE_TYPES else "video" if ext in files.VIDEO_TYPES else "doc"


def unpack(value):
    """chat_input gives text, files and audio together (or a plain string on older Streamlit)."""
    if not value:
        return "", [], None
    if isinstance(value, str):
        return value.strip(), [], None
    return (value.get("text") or "").strip(), list(value.get("files") or []), value.get("audio")


def llm_history():
    return [{"role": m["role"], "content": m["content"]} for m in ss.messages if m.get("content")]


def ask_plain(prompt):
    return llm.ask([{"role": "system", "content": config.SYSTEM_PROMPT}, {"role": "user", "content": prompt}])


def describe_video(path, question):
    frames = files.video_frames(path)
    seen = [f"Frame {i}: {llm.look(f, 'Describe this video frame in one or two sentences.')}" for i, f in enumerate(frames, 1)]
    try:
        speech = voice.transcribe(path)
    except Exception:
        speech = ""
    prompt = "Frames taken evenly across a video:\n" + "\n".join(seen)
    if speech:
        prompt += f"\n\nWords spoken in the video:\n{speech}"
    return ask_plain(prompt + f"\n\nQuestion: {question}")


def answer(text, atts, spoken, use_kb):
    if not atts:
        command = privacy_command(text)
        if command:
            return command
    if NOTE.match(text) and not atts:
        if ss.get("private_mode"):
            return {"content": "Private mode is on, so I can't save notes. Switch it off in the sidebar if you want me to remember things."}
        knowledge.add_note(NOTE.sub("", text, count=1) or text)
        return {"content": "Saved. I'll be able to find that note from now on."}
    if not atts:
        msgs, hits = brain.build_messages(text, llm_history(), use_kb, spoken)
        sources = sorted({h["source"] for h in hits})
        if ss.get("allow_computer"):
            msgs[0]["content"] += ACTIONS_ON
            return ask_with_tools(msgs, sources)
        msgs[0]["content"] += ACTIONS_OFF
        if spoken:
            return {"content": llm.ask(msgs), "sources": sources}
        return {"content": st.write_stream(llm.stream(msgs)), "sources": sources, "streamed": True}
    parts, image = [], None
    for a in atts:
        p = Path(a["path"])
        if a["kind"] == "image" and EDIT.search(text):
            ops = files.plan_edit(text)
            buf = io.BytesIO()
            files.apply_ops(Image.open(p), ops).save(buf, "PNG")
            image = buf.getvalue()
            parts.append(f"Done. Here's what I applied: `{ops}`")
        elif a["kind"] == "image":
            parts.append(llm.look(p, text or "Describe this image in detail."))
        elif a["kind"] == "video":
            parts.append(describe_video(p, text or "Summarize what happens in this video."))
        else:
            body = files.extract_text(p)[:12000]
            parts.append(ask_plain(f"File: {p.name}\n\n{body}\n\nQuestion: {text or 'Summarize this file.'}"))
    if len(parts) == 1:
        return {"content": parts[0], "image": image}
    named = [f"**{Path(a['path']).name}**\n\n{t}" for a, t in zip(atts, parts)]
    return {"content": "\n\n".join(named), "image": image}


def privacy_command(text):
    """Handle things like "don't access my files" said in plain words. Returns a reply, or None."""
    if privacy.WIPE.search(text):
        return {
            "content": "I can delete everything I have stored: the search index, uploaded files, call transcripts and"
                       " saved notes. Your own files on this computer won't be touched. Do you want me to?",
            "pending": {"kind": "wipe"},
        }
    if privacy.STOP_ACCESS.search(text):
        ss.turn_off_access = True
        return {"content": "Okay. I've switched off access to your computer. I won't touch your files unless you switch it on again.", "rerun": True}
    if privacy.NO_STORE.search(text):
        ss.set_private = True
        return {"content": "Okay. Private mode is on: I won't save notes or new library files, or write down calls.", "rerun": True}
    return None


def computer_folder():
    return Path(ss.get("computer_folder") or config.WORKSPACE_DIR).expanduser()


def finish(msgs, reply, name, result):
    """Give the AI the result of an action so it can tell the user what happened."""
    return {"content": llm.ask(msgs + [reply, {"role": "tool", "content": result, "tool_name": name}])}


def ask_with_tools(msgs, sources):
    reply = llm.chat_tools(msgs, actions.TOOLS)
    calls = reply.tool_calls or []
    if not calls:
        return {"content": reply.content or "", "sources": sources}
    name, args = calls[0].function.name, dict(calls[0].function.arguments or {})
    if name == "get_datetime":
        return finish(msgs, reply, name, actions.execute(name, args, computer_folder()))
    try:
        summary, _ = actions._prepare(name, args, computer_folder())
    except ValueError as e:
        return finish(msgs, reply, name, f"Can't do that: {e}.")
    return {
        "content": f"I'd like to {summary}. Do you allow it?",
        "pending": {"name": name, "args": args, "msgs": msgs, "reply": reply},
    }


def resolve_pending(idx, allowed):
    """Run (or cancel) the action Friday asked about, then let Friday answer."""
    if idx >= len(ss.messages) or not ss.messages[idx].get("pending"):
        return
    p = ss.messages[idx].pop("pending")
    if p.get("kind") == "wipe":
        if allowed:
            report = privacy.wipe()
            ss.messages = [{"role": "assistant", "content": "Done. I deleted what I had stored (" + "; ".join(report)
                            + "). Your own files were not touched. To also remove the datasets in my library folder,"
                            " use 'Delete what Friday stored' in the sidebar."}]
        else:
            ss.messages.append({"role": "assistant", "content": "Okay, I kept everything."})
        return
    result = "The user said no, so nothing was done."
    if allowed:
        try:
            _, run = actions._prepare(p["name"], p["args"], computer_folder())
            result = run()
        except Exception as e:
            result = f"That failed: {e}"
    with st.spinner("Friday is working..."):
        ss.messages.append({"role": "assistant", **finish(p["msgs"], p["reply"], p["name"], result)})


def show_user(m):
    for a in m.get("files", []):
        if a["kind"] == "image":
            st.image(a["data"], width=220)
        else:
            st.caption(f"Attached: {Path(a['path']).name}")
    if m["content"]:
        st.markdown(m["content"])


def show_assistant(m, idx, autoplay=False, streamed=False):
    if not streamed:
        st.markdown(m["content"])
    if m.get("image"):
        st.image(m["image"], width=360)
        st.download_button("Download image", m["image"], "friday_edit.png", "image/png", key=f"dl{idx}")
    if m.get("sources"):
        st.caption("From your data: " + ", ".join(m["sources"]))
    if m.get("audio"):
        st.audio(m["audio"], format="audio/mp3", autoplay=autoplay)
    if m.get("pending"):
        wipe = m["pending"].get("kind") == "wipe"
        yes, no, _ = st.columns([1, 1, 4])
        if yes.button("Yes, delete" if wipe else "Allow", key=f"allow{idx}"):
            ss.resolve = (idx, True)
        if no.button("Cancel" if wipe else "Deny", key=f"deny{idx}"):
            ss.resolve = (idx, False)


def run_turn(text, uploads, audio, spoken_mode, use_kb):
    hero.empty()
    spoken = bool(audio) or spoken_mode
    if audio:
        try:
            with st.spinner("Listening..."):
                wav = save_temp(audio.getvalue(), ".wav")
                try:
                    heard = voice.transcribe(wav)
                finally:
                    Path(wav).unlink(missing_ok=True)
                text = f"{text} {heard}".strip()
        except Exception as e:
            st.error(f"I couldn't process the recording: {e}")
            return
    if not text and not uploads:
        st.info("I didn't catch that. Try again a little closer to the mic.")
        return
    atts = []
    for f in uploads:
        path = config.UPLOAD_DIR / f.name
        path.write_bytes(f.getvalue())
        kind = kind_of(path)
        atts.append({"path": str(path), "kind": kind, "data": f.getvalue() if kind == "image" else None})
    user = {"role": "user", "content": text, "files": atts}
    with st.chat_message("user"):
        show_user(user)
    reply = {"role": "assistant"}
    with st.chat_message("assistant", avatar=AVATAR):
        try:
            if atts or spoken:
                with st.spinner("Friday is thinking..."):
                    reply.update(answer(text, atts, spoken, use_kb))
            else:
                reply.update(answer(text, atts, spoken, use_kb))
            if spoken and reply.get("content"):
                reply["audio"] = voice.speak(reply["content"])
        except Exception as e:
            reply["content"] = f"I hit a problem: {e}\n\nCheck the sidebar: Ollama must be running with the models installed."
        rerun = reply.pop("rerun", False)
        show_assistant(reply, len(ss.messages) + 1, autoplay=True, streamed=reply.pop("streamed", False))
    for a in atts:  # uploads are only needed while Friday answers
        Path(a["path"]).unlink(missing_ok=True)
    for frame in config.UPLOAD_DIR.glob("*_frame*.jpg"):
        frame.unlink(missing_ok=True)
    ss.messages += [user, reply]
    if rerun:
        st.rerun()


def reindex():
    bar = st.progress(0.0, "Indexing your data...")
    try:
        knowledge.build_index(lambda f: bar.progress(f, "Indexing your data..."))
        st.success("Index rebuilt.")
    except Exception as e:
        st.error(f"Indexing failed: {e}")
    bar.empty()


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    callui.sidebar_controls()
    privacyui.sidebar_controls()
    if st.button("New chat"):
        ss.messages = []
        st.rerun()
    speak_replies = st.toggle("Speak replies out loud", value=False)
    use_kb = st.toggle("Answer from my data", value=True)

    have = llm.installed_models()
    if have is None:
        st.error("Ollama isn't running. Install it from ollama.com, then start it.")
    else:
        missing = [n for n in (config.CHAT_MODEL, config.VISION_MODEL, config.EMBED_MODEL) if not llm.has_model(n, have)]
        for name in missing:
            st.warning(f"Run `ollama pull {name}`")
        if not missing:
            st.caption("● Ready. All models are installed.")

    st.subheader("Data library")
    st.caption(knowledge.stats())
    locked = bool(ss.get("private_mode"))
    if locked:
        st.caption("Private mode is on, so the library can't be changed.")
    added = st.file_uploader("Add datasets or documents", accept_multiple_files=True, disabled=locked, type=sorted(e.lstrip(".") for e in files.TEXT_TYPES))
    if added and st.button("Save and index", disabled=locked):
        for f in added:
            (config.KNOWLEDGE_DIR / f.name).write_bytes(f.getvalue())
            try:
                with st.spinner(f"Indexing {f.name}..."):
                    knowledge.add_file(config.KNOWLEDGE_DIR / f.name)
            except Exception as e:
                st.error(f"{f.name}: {e}")
        st.rerun()
    if st.button("Re-index folder", disabled=locked):
        reindex()
        st.rerun()
    st.caption("Files you drop into data/knowledge are picked up when you re-index.")

# ------------------------------------------------------------------ chat
hero = st.empty()
if not ss.messages:
    with hero.container():
        st.markdown(
            "<div class='hero'><h1>Hi, I'm Friday.</h1>"
            "<p>Ask me anything, talk to me, or attach a photo, video or document.</p></div>",
            unsafe_allow_html=True,
        )
        cols = st.columns(2)
        for i, s in enumerate(SUGGESTIONS):
            if cols[i % 2].button(s, key=f"sug{i}"):
                ss.pending = s

for i, m in enumerate(ss.messages):
    with st.chat_message(m["role"], avatar=AVATAR if m["role"] == "assistant" else None):
        if m["role"] == "user":
            show_user(m)
        else:
            show_assistant(m, i)

if "resolve" in ss:
    resolve_pending(*ss.pop("resolve"))
    st.rerun()

try:
    box = st.chat_input("Message Friday. Type, attach a file, or use the mic.", accept_file="multiple", accept_audio=True, file_type=FILE_TYPES)
except TypeError:  # older Streamlit: text only (run: pip install -U streamlit)
    box = st.chat_input("Message Friday")

typed, uploads, audio = unpack(box)
pending = ss.pop("pending", None)
if pending:
    typed = pending
if typed or uploads or audio:
    run_turn(typed, uploads, audio, speak_replies, use_kb)