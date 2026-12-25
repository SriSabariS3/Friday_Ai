"""Things Friday can do on your computer during a call. Every action asks your permission first."""
import subprocess
import sys
import webbrowser
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus, urlparse

from . import files, privacy

WINDOWS_APPS = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "paint": "mspaint.exe",
    "file explorer": "explorer.exe",
    "snipping tool": "snippingtool.exe",
}


def _tool(tool_name, description, /, **params):
    props = {key: {"type": "string", "description": text} for key, text in params.items()}
    return {
        "type": "function",
        "function": {
            "name": tool_name,
            "description": description,
            "parameters": {"type": "object", "properties": props, "required": list(props)},
        },
    }


TOOLS = [
    _tool("open_website", "Open a web page in the user's browser.", url="Web address, such as https://www.youtube.com"),
    _tool("search_web", "Search the web in the user's browser.", query="What to search for"),
    _tool("open_app", "Open an app: notepad, calculator, paint, file explorer or snipping tool.", name="App name"),
    _tool("list_files", "List the files in the user's workspace folder.", folder="Sub-folder name, or an empty string for the main workspace"),
    _tool("read_file", "Read a text, PDF, Word, Excel or CSV file from the workspace folder.", filename="File name"),
    _tool("write_note", "Create a new text file in the workspace folder.", filename="File name, such as shopping.txt", content="Text to put in the file"),
    _tool("get_datetime", "Get today's date and the current time."),
]


def _inside(folder, name):
    """Resolve `name` inside `folder`, refusing anything that escapes it."""
    base = Path(folder).resolve()
    target = (base / (name or "")).resolve()
    if target != base and base not in target.parents:
        raise ValueError("that is outside the folder you allowed")
    if target != base and privacy.is_blocked(target.relative_to(base)):
        raise ValueError("that is on your 'never touch' list")
    return target


def _prepare(name, a, folder):
    """Check a request. Returns (what Friday wants to do, a function that does it)."""
    if name == "open_website":
        url = str(a.get("url", "")).strip()
        if "://" not in url:
            url = "https://" + url
        parts = urlparse(url)
        if parts.scheme not in ("http", "https") or "." not in (parts.hostname or ""):
            raise ValueError("that isn't a valid web address")

        def run():
            webbrowser.open(url)
            return f"Opened {url}."

        return f"open {url} in your browser", run

    if name == "search_web":
        query = str(a.get("query", "")).strip()
        if not query:
            raise ValueError("there is nothing to search for")

        def run():
            webbrowser.open("https://www.google.com/search?q=" + quote_plus(query))
            return f"Searched the web for {query}."

        return f'search the web for "{query}"', run

    if name == "open_app":
        app = str(a.get("name", "")).strip().lower()
        if sys.platform != "win32":
            raise ValueError("opening apps is only set up for Windows")
        if app not in WINDOWS_APPS:
            raise ValueError("I can only open " + ", ".join(WINDOWS_APPS))

        def run():
            subprocess.Popen([WINDOWS_APPS[app]])
            return f"Opened {app}."

        return f"open {app}", run

    if name == "list_files":
        target = _inside(folder, str(a.get("folder", "")))
        if not target.is_dir():
            raise ValueError("that folder doesn't exist")

        def run():
            names = sorted(p.name + ("/" if p.is_dir() else "") for p in target.iterdir() if not privacy.is_blocked(p.name))[:50]
            return "Files: " + ", ".join(names) if names else "The folder is empty."

        return f"look at the file names in {target}", run

    if name == "read_file":
        target = _inside(folder, str(a.get("filename", "")))
        if not target.is_file():
            raise ValueError("that file doesn't exist")
        return f"read the file {target.name}", lambda: files.extract_text(target)[:3000]

    if name == "write_note":
        wanted = Path(str(a.get("filename", "note"))).name or "note"
        stem, suffix = Path(wanted).stem, Path(wanted).suffix.lower()
        if suffix not in {".txt", ".md", ".csv"}:
            suffix = ".txt"
        target, n = _inside(folder, stem + suffix), 1
        while target.exists():
            target, n = _inside(folder, f"{stem}_{n}{suffix}"), n + 1
        text = str(a.get("content", ""))

        def run():
            target.write_text(text, "utf-8")
            return f"Saved {target.name} in the workspace."

        return f"create a new file called {target.name} in your workspace", run

    raise ValueError(f"I don't know how to do '{name}'")


def ask_permission(text):
    """Pop up a Yes/No box on screen. If anything goes wrong the answer is No."""
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        allowed = messagebox.askyesno("Friday is asking permission", text + "\n\nAllow this?", parent=root)
        root.destroy()
        return bool(allowed)
    except Exception:
        return False


def execute(name, args, folder, announce=print):
    """Run one action, but only after the user clicks Yes. Returns text for the AI to read."""
    if name == "get_datetime":
        return datetime.now().strftime("%A, %d %B %Y, %I:%M %p")
    try:
        summary, run = _prepare(name, args or {}, folder)
    except ValueError as e:
        return f"Can't do that: {e}."
    announce(f"I'd like to {summary}. Please approve it on your screen.")
    if not ask_permission(f"Friday wants to {summary}."):
        return "The user said no, so nothing was done."
    try:
        return run()
    except Exception as e:
        return f"That failed: {e}"