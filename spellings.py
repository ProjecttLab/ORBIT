"""User-approved replacements for completed dictation, separate from recognition controls."""
import json
import os
import re
import tempfile
import threading
from pathlib import Path

_LOCK = threading.Lock()
_LIMIT = 50
_RESERVED = frozenset(
    "hey hi okay orbit open launch start go to bring pull up run and then "
    "yes no confirm cancel stop never not without except dont please "
    "zero one two three four five six seven eight nine ten".split()
)


def term(raw):
    if isinstance(raw, str):
        value = " ".join(raw.split())
        if (1 <= len(value) <= 48 and 1 <= len(value.split()) <= 5
                and re.fullmatch(r"[^\W\d_]+(?:[ ’'-][^\W\d_]+)*", value)
                and not set(re.findall(r"[^\W\d_]+", value.casefold())) & _RESERVED
                and not value.casefold().endswith(("n't", "n’t"))):
            return value
    raise ValueError("Use up to five words for a name or term. Leave out digits, command words and confirmations.")


class Spellings:
    def __init__(self, folder):
        self.path = Path(folder) / "spellings.json"

    def read(self):
        try:
            with self.path.open(encoding="utf-8") as f:
                data = json.loads(f.read(16384))
        except FileNotFoundError:
            return {}
        if not isinstance(data, dict) or len(data) > _LIMIT:
            raise ValueError("Invalid spelling list.")
        return {term(k).casefold(): term(v) for k, v in data.items()}

    def change(self, heard, replacement=None):
        key = term(heard).casefold()
        with _LOCK:
            data = self.read()
            if replacement is None:
                data.pop(key, None)
            else:
                value = term(replacement)
                if key not in data and len(data) >= _LIMIT:
                    raise ValueError("Remove a spelling before adding another. The limit is 50.")
                data[key] = value
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=self.path.parent) as tmp:
                staged = Path(tmp) / "new"
                staged.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                os.replace(staged, self.path)
            return data

    def apply(self, text):
        try:
            data = self.read()
        except (ValueError, OSError):
            return text
        if not data:
            return text
        # Match once, longest first. Never feed one substitution into another.
        keys = sorted(data, key=len, reverse=True)
        pattern = r"(?<![\w'’-])(?:" + "|".join(map(re.escape, keys)) + r")(?![\w'’-])"
        result = re.sub(pattern, lambda m: data.get(m[0].casefold(), m[0]), text, flags=re.I)
        return result if len(result) <= 4000 else text
