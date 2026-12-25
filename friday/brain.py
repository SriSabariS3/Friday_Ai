"""Builds the message list sent to the language model, adding matches from the data library."""
from . import config, knowledge


def build_messages(question, history=None, use_kb=True, spoken=False):
    system = config.SYSTEM_PROMPT
    if spoken:
        system += " You are speaking out loud: answer in at most three short sentences, with no markdown."
    hits = knowledge.search(question) if use_kb else []
    if hits:
        context = "\n\n".join(f"[{h['source']}]\n{h['text']}" for h in hits)
        system += "\n\nNotes from the user's own data. Use them when relevant and name the file:\n" + context
    messages = [{"role": "system", "content": system}, *(history or [])[-10:]]
    messages.append({"role": "user", "content": question})
    return messages, hits