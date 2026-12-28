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
import deskfiles
import updates
from spellings import Spellings
from assistant import Assistant
from jobs import Jobs
from store import MODELS, STYLES, Store

ROOT = Path(__file__).resolve().parent
VERSION = (ROOT / "VERSION").read_text().strip()
HOME = Path(os.getenv("LOCALAPPDATA") or Path.home() / ".local/share") / "ORBIT"
WEB = {
    "index.html": "text/html",
    "katex.min.js": "text/javascript",
    "app.js": "text/javascript",
    "assistant.js": "text/javascript",
    "assistant.css": "text/css",
    "study.js": "text/javascript",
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
    def __init__(self, home, launcher=None, roots=None):
        self.store = Store(home / "brain.sqlite3")
        self.launcher = launcher
        self.jobs = Jobs(self.store)
        self.assistant = Assistant(self.store, self.jobs, roots)
        self.spellings = Spellings((HOME if launcher else home) / "Speech")
        self.restart = False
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
            return s.turns(idx)
        if op == "roadmaps":
            return s.plans()
        if op == "study-progress":
            return s.mark(idx, data.get("index"), data.get("completed"))
        if op == "warm":
            if self.launcher:
                self.jobs.warm()
            return {}
        if op == "send":
            message = field(data, "message", 4000)
            preview = self.assistant.prepare(message, idx, data.get("route", "auto"))
            if not preview.get("chat"):
                return {"preview": preview}
            return self.jobs.start("ask", idx, message, data.get("mode", "auto"))
        if op == "prepare":
            return self.assistant.prepare(
                field(data, "message", 4000), idx, data.get("route", "auto")
            )
        if op == "assistant-spellings":
            return self.spellings.read()
        if op == "assistant-save-spelling":
            return self.spellings.change(field(data, "heard", 48), field(data, "use", 48))
        if op == "assistant-forget-spelling":
            return self.spellings.change(field(data, "heard", 48))
        if op.startswith("assistant-"):
            return self.assistant.action(op.removeprefix("assistant-"), data)
        if op == "start":
            kind = data["kind"]
            return self.jobs.start(
                kind,
                idx,
                field(data, "message", 4000) if kind == "ask" else "",
                data.get("mode", "auto"),
                data.get("plan"),
            )
        if op == "stop":
            return self.jobs.stop(idx)
        if op == "progress":
            return self.jobs.snapshot()
        if op == "delete":
            with self.jobs.lock:
                self.jobs.delete(idx)
                self.assistant.found.clear()
            return {}
        if op == "check":
            return updates.release(VERSION, s.config()["key"])[0]
        if op == "install":
            with self.jobs.lock:
                if (
                    self.jobs.installing
                    or self.jobs.items
                    or self.assistant.active
                    or self.assistant.thinking
                ):
                    raise ValueError(
                        "Finish or stop active tasks before restarting for an update."
                    )
                self.jobs.installing = True
            try:
                updates.install(
                    self.launcher, s.config()["key"], VERSION, data["version"]
                )
                self.restart = True
            except Exception:
                self.jobs.installing = False
                raise
            return {}
        if op == "profile":
            name = data.get("name")
            if not isinstance(name, str) or len(name) > 32 or not name.isprintable():
                raise ValueError("Choose a display name of up to 32 characters.")
            s.save(display_name=name.strip())
        elif op == "settings":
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
        else:
            with s.db() as db:
                if op == "rename":
                    db.execute(
                        "UPDATE chats SET title=? WHERE id=?",
                        (field(data, "title", 80), idx),
                    )
                elif op == "note":
                    body = field(data, "note", 250)
                    if idx:
                        db.execute("UPDATE notes SET body=? WHERE id=?", (body, idx))
                    else:
                        if db.execute("SELECT count(*) FROM notes").fetchone()[0] >= 10:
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


def error_message(exc):
    if isinstance(exc, (ConnectionError, socket.timeout)):
        return "Connection failed or timed out. Check Ollama or your network and retry."
    if isinstance(exc, ValueError):
        return str(exc)[:250]
    if isinstance(exc, PermissionError):
        return "Windows denied access. Check the folder permissions and try again."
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
        op = self.path.removeprefix("/api/")
        self.header("application/json")

        def send(**obj):
            self.wfile.write((json.dumps(obj) + "\n").encode())
            self.wfile.flush()

        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n <= 65536:
                raise ValueError("Invalid request size.")
            data = json.loads(self.rfile.read(n))
            send(value=app.action(op, data))
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:  # noqa: BLE001 - never expose tracebacks to the UI
            send(error=error_message(e))


def serve(app, headless, smoke=False, startup=False):
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.app = app
        server.host = "127.0.0.1:" + str(server.server_port)
        url = "http://" + server.host + "/#" + app.token
        if headless or not app.launcher:
            if headless:
                print(url, flush=True)
            else:
                webbrowser.open(url)
            server.serve_forever()
            return

        window = [str(ROOT / "ORBIT.Desktop.exe"), url]
        if smoke:
            window.append("--smoke-test")
        elif startup:
            window.append("--startup")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with subprocess.Popen(window) as host:
                while host.poll() is None:
                    if app.restart:
                        try:
                            host.wait(timeout=3)
                        except subprocess.TimeoutExpired:
                            host.terminate()
                        break
                    time.sleep(0.08)
                if smoke and host.returncode:
                    raise RuntimeError("The Windows desktop test failed.")
        finally:
            app.jobs.close()
            server.shutdown()
            thread.join()


def sync_installed_version(launcher):
    """Reflect in-app updates only for this account's installed executable."""
    if not launcher or not launcher.is_file():
        return
    import winreg

    key = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\ProjecttLab.ORBIT.Desktop_is1"
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            key,
            0,
            winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE,
        ) as entry:
            folder = Path(winreg.QueryValueEx(entry, "InstallLocation")[0])
            if not folder.is_absolute() or not (folder / "ORBIT.exe").samefile(
                launcher
            ):
                return
            if winreg.QueryValueEx(entry, "DisplayVersion")[0] != VERSION:
                winreg.SetValueEx(entry, "DisplayVersion", 0, winreg.REG_SZ, VERSION)
    except (OSError, TypeError, ValueError):
        # The app is still usable if Setup metadata is absent or read-only.
        return


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--launcher", type=Path)
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--data", type=Path, default=HOME)
    parser.add_argument("--smoke-test", action="store_true")
    parser.add_argument("--startup", action="store_true")
    args = parser.parse_args()
    if args.smoke_test:
        with tempfile.TemporaryDirectory() as tmp:
            roots = {k: Path(tmp) / name for k, name in deskfiles.FOLDERS.items()}
            for folder in roots.values():
                folder.mkdir()
            app = Orbit(Path(tmp), args.launcher, roots)
            app.store.save(auto="0")
            assert app.action("state", {})["version"] == VERSION
            assert all((ROOT / "web" / name).is_file() for name in WEB)
            if args.launcher:
                serve(app, False, True)
                assert (roots["desktop"] / "OrbitSmoke" / "main.py").is_file()
        return

    args.data.mkdir(parents=True, exist_ok=True)
    with open(args.data / "running.lock", "a+b") as lock:
        if sys.platform == "win32":
            import msvcrt

            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                if args.startup:
                    return
                user = ctypes.windll.user32
                user.FindWindowW.restype = ctypes.c_void_p
                hwnd = user.FindWindowW(None, "ORBIT")
                if hwnd:
                    user.PostMessageW(ctypes.c_void_p(hwnd), 0x8085, 0, 0)
                    user.SetForegroundWindow(ctypes.c_void_p(hwnd))
                else:
                    user.MessageBoxW(
                        0,
                        "ORBIT is already running or closing. After closing v0.1.0, wait up to three minutes or restart Windows.",
                        "ORBIT",
                        64,
                    )
                return
            sync_installed_version(args.launcher)
        app = Orbit(args.data, args.launcher)
        serve(app, args.headless, startup=args.startup)
    if app.restart:
        subprocess.Popen([str(args.launcher)])


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        if sys.platform == "win32" and "--smoke-test" not in sys.argv:
            ctypes.windll.user32.MessageBoxW(0, str(e), "ORBIT could not start", 16)
        raise
