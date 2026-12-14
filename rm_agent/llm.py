"""Small optional LLM wrapper around Groq's OpenAI-compatible API.
Without a key (or if a call fails) callers fall back to rules and templates."""
import json
import os
import re
import urllib.request

from . import config


class LLM:
    def __init__(self):
        self.enabled = config.USE_LLM
        self.last_error = None

    def complete(self, system: str, user: str, max_tokens: int = 400) -> str | None:
        if not self.enabled:
            return None
        body = json.dumps({"model": config.LLM_MODEL, "max_tokens": max_tokens, "temperature": 0.4,
                           "messages": [{"role": "system", "content": system},
                                        {"role": "user", "content": user}]}).encode()
        req = urllib.request.Request(config.GROQ_URL, body, {
            "Content-Type": "application/json", "Authorization": f"Bearer {os.environ['GROQ_API_KEY']}",
            "User-Agent": "rm-copilot/0.1"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)["choices"][0]["message"]["content"].strip()
        except Exception as e:  # noqa: BLE001
            self.last_error = str(e)
            return None

    def json(self, system: str, user: str) -> dict | None:
        out = self.complete(system, user)
        if not out:
            return None
        m = re.search(r"\{.*\}", out, re.S)
        try:
            return json.loads(m.group(0)) if m else None
        except json.JSONDecodeError:
            return None
