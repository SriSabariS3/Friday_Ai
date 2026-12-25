"""Sidebar controls for starting and ending a voice call with Friday."""
import subprocess
import sys

import streamlit as st

from . import config


def sidebar_controls():
    ss = st.session_state
    st.subheader("Voice call")
    proc = ss.get("call_proc")
    live = proc is not None and proc.poll() is None
    allow = st.toggle(
        "Let Friday use my computer",
        value=False,
        key="allow_computer",
        disabled=live,
        help="Works in chat and on calls. Friday can open websites and apps, and read or write files in the folder below. It asks you before every action.",
    )
    folder = st.text_input("Folder Friday may use", value=str(config.WORKSPACE_DIR), key="computer_folder", disabled=live)
    if live:
        st.success("Call in progress. Talk to Friday in the call window.")
        if st.button("End call"):
            proc.terminate()
            st.rerun()
    elif st.button("Start call"):
        cmd = [sys.executable, str(config.ROOT / "call.py"), "--folder", folder]
        if allow:
            cmd.append("--allow-actions")
        if ss.get("private_mode"):
            cmd.append("--private")
        flags = subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0
        ss.call_proc = subprocess.Popen(cmd, cwd=str(config.ROOT), creationflags=flags)
        st.rerun()
    calls = sorted(config.CALLS_DIR.glob("*.txt"))
    if calls:
        with st.expander("Last call transcript"):
            st.text(calls[-1].read_text("utf-8")[-3000:])
    st.divider()