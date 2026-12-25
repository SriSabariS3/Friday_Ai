"""Talks to Ollama, the free tool that runs AI models on your own computer."""
import json

import ollama

from . import config


def installed_models():
    """Names of downloaded models, or None if Ollama isn't running."""
    try:
        return {m.model for m in ollama.list().models}
    except Exception:
        return None


def has_model(name, installed):
    return name in installed or f"{name}:latest" in installed


def ask(messages, model=None):
    reply = ollama.chat(model=model or config.CHAT_MODEL, messages=messages)
    return reply["message"]["content"]


def stream(messages, model=None):
    for part in ollama.chat(model=model or config.CHAT_MODEL, messages=messages, stream=True):
        yield part["message"]["content"]


def ask_json(prompt, model=None):
    reply = ollama.chat(
        model=model or config.CHAT_MODEL,
        messages=[{"role": "user", "content": prompt}],
        format="json",
    )
    return json.loads(reply["message"]["content"])


def look(image_path, question="Describe this image in detail."):
    reply = ollama.chat(
        model=config.VISION_MODEL,
        messages=[{"role": "user", "content": question, "images": [str(image_path)]}],
    )
    return reply["message"]["content"]


def embed(texts):
    return ollama.embed(model=config.EMBED_MODEL, input=texts)["embeddings"]


def chat_tools(messages, tools, model=None):
    """One chat turn where the model may ask to use one of `tools`. Returns the reply message."""
    return ollama.chat(model=model or config.CHAT_MODEL, messages=messages, tools=tools)["message"]