"""Ollama runs on this laptop only. Never forward requests via proxies or redirects."""

import http.client
import json
import re
import socket
import threading
import time

from store import MODELS

BENCH = (
    "Explain binary search in simple English with an example and its time complexity."
)


class Cancelled(Exception):
    pass


class Cancellation:
    """Interrupt an in-flight Ollama read, even before the first HTTP header."""

    def __init__(self):
        self.lock = threading.Lock()
        self.event = threading.Event()
        self.socket = None

    def attach(self, sock):
        with self.lock:
            if self.event.is_set():
                raise Cancelled()
            self.socket = sock

    def is_set(self):
        return self.event.is_set()

    def cancel(self):
        with self.lock:
            self.event.set()
            if self.socket is not None:
                try:
                    self.socket.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                self.socket = None


def greeting(message, display_name=""):
    # Only exact greetings bypass inference. Keep all substantive prompts intact.
    if re.fullmatch(
        r"(hi|hello|hey|namaste)(?:[ ,]+orbit)?[!?. ]*", message, re.IGNORECASE
    ):
        return (
            "Hello, " + display_name if display_name else "Hello"
        ) + "! What would you like to work on?"
    if re.fullmatch(
        r"(?:thanks|thank you)(?:[ ,]+orbit)?[!?. ]*", message, re.IGNORECASE
    ):
        return "You're welcome!"
    if re.fullmatch(
        r"(?:(?:hi|hey|hello)[ ,]+)?(?:orbit[ ,]+)?how are you(?: today)?[!?. ]*",
        message,
        re.IGNORECASE,
    ):
        return "I'm ready to help. What are you working on?"
    if re.search(
        r"(?:^|[.!?]\s+)(?:just|only) acknowledge[.! ]*$", message, re.IGNORECASE
    ):
        return "Noted for this chat."
    return None


PORT = 11434
STALL_SECONDS = 45


def request(endpoint, payload=None, stop=None):
    conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=2)
    try:
        conn.connect()
        if stop is not None:
            stop.attach(conn.sock)
        conn.sock.settimeout({"tags": 2, "pull": 90}.get(endpoint, STALL_SECONDS))
        conn.request(
            "GET" if payload is None else "POST",
            "/api/" + endpoint,
            None if payload is None else json.dumps(payload),
            {"Content-Type": "application/json", "Connection": "close"},
        )
        response = conn.getresponse()
        if response.status != 200:
            response.close()
            if response.status == 404:
                raise ValueError("Model missing. Open Model setup to download it.")
            raise ValueError(
                "Ollama refused the request. Check the model and available memory in Model setup."
            )
        return response
    except BaseException:
        conn.close()
        raise


def installed():
    try:
        with request("tags") as r:
            names = [
                x["name"] for x in json.load(r)["models"] if not x.get("remote_host")
            ]
            return [m for m in MODELS if m in names]
    except (OSError, ValueError, KeyError, http.client.HTTPException):
        return None


THINK_SECONDS = 45


def _draft_prefix(text):
    """Some local builds emit a planning preface in the answer channel."""
    start = text.lstrip().lower()
    return any(
        key.startswith(start) or start.startswith(key)
        for key in ("okay", "the user", "let me", "first, the user", "<think>")
    )


def stream(
    model,
    messages,
    emit,
    stop,
    bench=False,
    *,
    deep=False,
    schema=None,
    phase=None,
    compact=False,
):
    if model not in MODELS:
        raise ValueError("Choose a supported model.")
    start, first = time.monotonic(), None
    opts = {
        "num_ctx": 4096,
        "num_predict": 128
        if bench
        else 320
        if compact
        else 2048
        if deep or schema
        else 1024,
        "temperature": 0 if bench else 0.6 if deep else 0.2 if schema else 0.1,
    }
    # Reinforce the direct setting for 4B, which sometimes ignores think=False.
    direct = model == "qwen3:4b" and not (deep or bench or schema)
    if direct and messages and messages[-1]["role"] == "user":
        last = messages[-1]
        messages = [
            *messages[:-1],
            {**last, "content": last["content"] + "\n/no_think"},
        ]
    pending = ""
    data = {
        "model": model,
        "messages": messages,
        "stream": True,
        "think": deep,
        "keep_alive": "5m",
        "options": opts,
    }
    if schema:
        data["format"] = schema
    thinking = 0
    with request("chat", data, stop) as r:
        for line in r:
            if stop.is_set():
                return None
            item = json.loads(line)
            if item.get("error"):
                raise ValueError("Ollama stopped generating. Try the smaller model.")
            message = item.get("message", {})
            text = message.get("content", "")
            # Ollama sends private thinking separately. Count progress only.
            if deep and first is None and not text:
                if message.get("thinking"):
                    thinking += 1
                    if thinking == 1 and phase:
                        phase("Working through your question")
                if (
                    item.get("done")
                    or thinking >= 900
                    or time.monotonic() - start > THINK_SECONDS
                ):
                    break
            if (
                not thinking
                and first is None
                and not text
                and time.monotonic() - start > STALL_SECONDS
            ):
                raise TimeoutError()
            if direct and first is None and (pending or text):
                pending += text
                if _draft_prefix(pending):
                    if re.search(
                        r"^\s*<think>|\bthe user (?:wants|asked|is asking|needs|has asked)\b",
                        pending,
                        re.IGNORECASE,
                    ):
                        raise ValueError(
                            "Qwen3 4B started drafting without answering. Retry or switch to 1.7B."
                        )
                    if len(pending) < 80 and not item.get("done"):
                        continue
                text, pending = pending, ""
            if text:
                if first is None:
                    first = time.monotonic()
                emit(text)
            if item.get("done"):
                if first is None:
                    raise ValueError("The model returned an empty reply.")
                count = item.get("eval_count", 0)
                seconds = item.get("eval_duration", 0) / 1e9
                return {
                    "first": round(first - start, 2),
                    "elapsed": round(time.monotonic() - start, 2),
                    "tokens": count,
                    "speed": round(count / seconds, 1) if seconds else None,
                    "truncated": item.get("done_reason") == "length",
                }
    if deep and first is None and not stop.is_set():
        # Release the previous connection before retrying on low-end hardware.
        if phase:
            phase("Reasoning limit reached · answering directly")
        return stream(model, messages, emit, stop)
    raise ValueError("Ollama disconnected before finishing. Try again.")


def pull(model, send, stop):
    if model not in MODELS:
        raise ValueError("Unknown model.")
    with request("pull", {"model": model, "stream": True}, stop) as r:
        for line in r:
            if stop.is_set():
                return
            item = json.loads(line)
            if item.get("error"):
                break
            total = item.get("total")
            status = item.get("status", "Downloading")
            if total:
                status += f" · {round(item.get('completed', 0) * 100 / total)}%"
            send(progress=status)
            if status == "success":
                return
    raise ValueError(
        "Model download failed. Check your connection and available disk space."
    )
