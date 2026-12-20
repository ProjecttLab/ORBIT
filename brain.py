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


def greeting(message):
    # Only exact greetings bypass inference. Keep all substantive prompts intact.
    if re.fullmatch(r"(hi|hello|hey|namaste)(?:[ ,]+orbit)?[!?. ]*", message, re.I):
        return "Hello, Aman! What would you like to work on?"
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


def stream(model, messages, emit, stop, bench=False):
    if model not in MODELS:
        raise ValueError("Choose a supported model.")
    start, first = time.monotonic(), None
    opts = {
        "num_ctx": 4096,
        "num_predict": 128 if bench else 1024,
        "temperature": 0 if bench else 0.5,
    }
    data = dict(
        model=model,
        messages=messages,
        stream=True,
        think=False,
        keep_alive="5m",
        options=opts,
    )
    with request("chat", data, stop) as r:
        for line in r:
            if stop.is_set():
                return None
            if first is None and time.monotonic() - start > STALL_SECONDS:
                raise TimeoutError()
            item = json.loads(line)
            if item.get("error"):
                raise ValueError("Ollama stopped generating. Try the smaller model.")
            text = item.get("message", {}).get("content", "")
            if text:
                if first is None:
                    first = time.monotonic()
                emit(text)
            if item.get("done"):
                if first is None:
                    raise ValueError("The model returned an empty reply.")
                count = item.get("eval_count", 0)
                seconds = item.get("eval_duration", 0) / 1e9
                return dict(
                    first=round(first - start, 2),
                    elapsed=round(time.monotonic() - start, 2),
                    tokens=count,
                    speed=round(count / seconds, 1) if seconds else None,
                    truncated=item.get("done_reason") == "length",
                )
    raise ValueError("Ollama disconnected before finishing. Try again.")


def pull(model, send, stop):
    if model not in MODELS:
        raise ValueError("Unknown model.")
    with request("pull", dict(model=model, stream=True), stop) as r:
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
