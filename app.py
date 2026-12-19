"""ORBIT Brain — local-only desktop service."""

import argparse
import ctypes
import http.server
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from pathlib import Path

import brain
import updates
from store import MODELS, STYLES, Store

ROOT = Path(__file__).resolve().parent
VERSION = (ROOT / "VERSION").read_text().strip()
HOME = Path(os.getenv("LOCALAPPDATA") or Path.home() / ".local/share") / "ORBIT"
WEB = {
    "index.html": "text/html",
    "app.js": "text/javascript",
    "style.css": "text/css",
    "orb.js": "text/javascript",
    "logo.svg": "image/svg+xml",
    "icons.svg": "image/svg+xml",
}


def field(data, name, limit):
    value = data.get(name, "")
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"Enter {name} (1–{limit} characters).")
    return value.strip()


class Orbit:
    def __init__(self, home, launcher=None):
        self.store = Store(home / "brain.sqlite3")
        self.launcher = launcher
        self.job = threading.Lock()
        self.stop = threading.Event()
        self.restart = False
        self.last_seen = time.monotonic()
        self.token = secrets.token_urlsafe(32)
        bundled = ROOT / "channel.json"
        if bundled.exists() and not self.store.config()["key"]:
            self.store.save(**json.loads(bundled.read_text()))

    def action(self, op, data):
        s = self.store
        idx = int(data.get("id", 0))
        if op == "heartbeat":
            return {}
        if op == "state":
            return dict(
                **s.snapshot(str(data.get("search", ""))[:100]),
                version=VERSION,
                windows=bool(self.launcher),
                repo=updates.REPO,
                models=MODELS,
            )
        if op == "models":
            return {"installed": brain.installed()}
        if op == "chat":
            with s.db() as db:
                return [
                    dict(t)
                    for t in db.execute(
                        "SELECT * FROM turns WHERE chat=? ORDER BY id", (idx,)
                    )
                ]
        if op == "stop":
            self.stop.set()
            return {}
        if op == "check":
            cfg = s.config()
            return updates.release(VERSION, cfg["key"])[0]
        if not self.job.acquire(False):
            raise ValueError("Wait for the current task to finish or stop it first.")
        try:
            if self.restart:
                raise ValueError("Restart ORBIT to finish updating.")
            if op == "settings":
                if data["model"] not in MODELS:
                    raise ValueError("Unsupported model.")
                s.save(
                    model=data["model"],
                    **{k: "1" if data[k] else "0" for k in ("learn", "recall", "auto")},
                )
            elif op == "channel":
                key = data["key"].strip()
                updates.check_key(key)
                s.save(key=key)
            elif op == "install":
                cfg = s.config()
                updates.install(self.launcher, cfg["key"], VERSION, data["version"])
                self.restart = True
            else:
                with s.db() as db:
                    if op == "rename":
                        db.execute(
                            "UPDATE chats SET title=? WHERE id=?",
                            (field(data, "title", 80), idx),
                        )
                    elif op == "delete":
                        db.execute("DELETE FROM chats WHERE id=?", (idx,))
                    elif op == "note":
                        body = field(data, "note", 250)
                        if idx:
                            db.execute(
                                "UPDATE notes SET body=? WHERE id=?", (body, idx)
                            )
                        else:
                            if (
                                db.execute("SELECT count(*) FROM notes").fetchone()[0]
                                >= 10
                            ):
                                raise ValueError(
                                    "Limit of 10 notes. Edit or remove one first."
                                )
                            db.execute("INSERT INTO notes(body) VALUES(?)", (body,))
                    elif op == "forget":
                        db.execute("DELETE FROM notes WHERE id=?", (idx,))
                    elif op == "feedback" and (
                        data["style"] in STYLES or data["style"] is None
                    ):
                        db.execute(
                            "UPDATE turns SET style=? WHERE id=? AND state='done'",
                            (data["style"], idx),
                        )
                    elif op == "reset":
                        db.execute("UPDATE turns SET style=NULL")
                    else:
                        raise ValueError("Unknown action.")
            return {}
        finally:
            self.job.release()

    def stream(self, op, d, send):
        if not self.job.acquire(False):
            raise ValueError("Another task is running.")
        turn, parts, state = None, [], "interrupted"
        used = ""
        try:
            self.stop.clear()
            cfg = self.store.config()
            model = cfg["model"]
            if op == "pull":
                brain.pull(model, send, self.stop)
                return
            if model not in (brain.installed() or []):
                raise ValueError(
                    "Open Model setup to connect Ollama and download the selected model."
                )
            bench = op == "benchmark"
            if bench:
                messages = [dict(role="user", content=brain.BENCH)]
            else:
                q = field(d, "message", 4000)
                chat, turn = self.store.begin(int(d.get("id", 0)), q, model)
                messages, style, recall = self.store.context(chat, q, cfg)
                used = " · ".join(
                    x
                    for x in (
                        "Related chat" if recall else "",
                        "Style preference" if style else "",
                    )
                    if x
                )
                send(chat=chat, turn=turn, style=style, recall=recall)

            def emit(text):
                parts.append(text)
                send(delta=text)

            result = brain.stream(model, messages, emit, self.stop, bench)
            if result:
                if bench:
                    with self.store.db() as db:
                        db.execute(
                            "INSERT INTO results(model,first,speed,elapsed,tokens) VALUES(?,?,?,?,?)",
                            (
                                model,
                                result["first"],
                                result["speed"],
                                result["elapsed"],
                                result["tokens"],
                            ),
                        )
                state = "limited" if result["truncated"] else "done"
                send(metrics=result)
            else:
                state = "stopped"
        finally:
            try:
                if turn:
                    self.store.finish(turn, "".join(parts), state, used)
            finally:
                self.job.release()


def error_message(exc):
    if isinstance(exc, (ConnectionError, socket.timeout)):
        return "Connection failed or timed out. Check Ollama or your network and retry."
    if isinstance(exc, ValueError):
        return str(exc)[:250]
    if isinstance(exc, PermissionError):
        return "ORBIT needs a writable folder. Move ORBIT.exe to a folder you own."
    if isinstance(exc, OSError):
        return "Could not complete the request. Check the connection, release settings or disk space."
    return "This task failed. Check the setup and try again."


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def header(self, kind, code=200):
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        self.end_headers()

    def do_GET(self):
        name = self.path.strip("/") or "index.html"
        if self.headers.get("Host") != self.server.host or name not in WEB:
            return self.send_error(404)
        self.header(WEB[name])
        self.wfile.write((ROOT / "web" / name).read_bytes())

    def do_POST(self):
        app = self.server.app
        if (
            self.headers.get("Host") != self.server.host
            or self.headers.get("Origin") != "http://" + self.server.host
            or not secrets.compare_digest(self.headers.get("X-Orbit", ""), app.token)
        ):
            return self.send_error(403)
        app.last_seen = time.monotonic()
        op = self.path.removeprefix("/api/")
        streamed = op in ("ask", "benchmark", "pull")
        self.header("application/x-ndjson" if streamed else "application/json")

        def send(**obj):
            self.wfile.write((json.dumps(obj) + "\n").encode())
            self.wfile.flush()

        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n <= 65536:
                raise ValueError("Invalid request size.")
            data = json.loads(self.rfile.read(n))
            if streamed:
                app.stream(op, data, send)
                send(done=True)
            else:
                send(value=app.action(op, data))
                if app.restart and op == "install":
                    threading.Timer(1.2, self.server.shutdown).start()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            send(error=error_message(e))


def desktop(url):
    if sys.platform == "win32":
        for env in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            edge = (
                Path(os.environ.get(env, "")) / "Microsoft/Edge/Application/msedge.exe"
            )
            if edge.is_absolute() and edge.is_file():
                subprocess.Popen([str(edge), "--app=" + url, "--window-size=1240,820"])
                return
    webbrowser.open(url)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--launcher", type=Path)
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--data", type=Path, default=HOME)
    parser.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args()
    if args.smoke_test:
        with tempfile.TemporaryDirectory() as tmp:
            app = Orbit(Path(tmp), args.launcher)
            assert app.action("state", {})["version"] == VERSION
            assert all((ROOT / "web" / name).is_file() for name in WEB)
            with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler):
                pass
        return
    args.data.mkdir(parents=True, exist_ok=True)
    session = args.data / "session"
    if sys.platform == "win32":
        lock = open(args.data / "running.lock", "a+b")
        import msvcrt

        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            existing = session.read_text()
            import re

            if re.fullmatch(r"http://127\.0\.0\.1:\d+/#[-\w]+", existing):
                desktop(existing)
            return
    app = Orbit(args.data, args.launcher)
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.app = app
        server.host = "127.0.0.1:" + str(server.server_port)
        url = "http://" + server.host + "/#" + app.token
        session.write_text(url)
        if args.headless:
            print(url, flush=True)
        else:
            desktop(url)

            def idle():
                while True:
                    time.sleep(15)
                    if time.monotonic() - app.last_seen > 150 and not app.job.locked():
                        server.shutdown()
                        return

            threading.Thread(target=idle, daemon=True).start()
        server.serve_forever()
    session.unlink(missing_ok=True)
    if sys.platform == "win32":
        lock.close()
    if app.restart:
        subprocess.Popen([str(args.launcher)])


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        if sys.platform == "win32" and "--smoke-test" not in sys.argv:
            ctypes.windll.user32.MessageBoxW(0, str(e), "ORBIT could not start", 16)
        raise
