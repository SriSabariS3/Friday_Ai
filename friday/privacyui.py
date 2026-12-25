"""Sidebar privacy controls."""
import streamlit as st

from . import privacy


def _save_private():
    privacy.save("private_mode", bool(st.session_state.private_mode))


def _save_blocked():
    words = [w.strip() for w in st.session_state.blocked_words.split(",") if w.strip()]
    privacy.save("blocked_words", words)


def sidebar_controls():
    ss = st.session_state
    st.subheader("Privacy")
    st.toggle(
        "Private mode: store nothing",
        key="private_mode",
        on_change=_save_private,
        help="Friday won't save notes, call transcripts or new library files.",
    )
    st.text_input(
        "Never touch files whose names contain",
        key="blocked_words",
        on_change=_save_blocked,
        help="Separate words with commas. This applies even when computer access is on.",
    )
    with st.expander("Delete what Friday stored"):
        st.caption(
            "Deletes Friday's own copies: the search index, uploaded files, call transcripts and saved notes. "
            "It never touches your own files on this computer."
        )
        both = st.checkbox("Also delete the datasets in Friday's library folder", key="wipe_library")
        sure = st.checkbox("Yes, I want to delete it", key="wipe_sure")
        if st.button("Delete Friday's stored data", disabled=not sure):
            report = privacy.wipe(include_library=both)
            ss.messages = []
            st.success("Deleted. " + "; ".join(report))
    st.caption(
        "Spoken replies use an online voice service, so the words Friday says are sent over the internet. "
        "Switch off 'Speak replies out loud' to keep everything on your computer."
    )
    st.divider()