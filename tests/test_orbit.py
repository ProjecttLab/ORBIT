import hashlib
import http.client
import http.server
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import brain
import updates
from app import Handler, Orbit
from store import MODELS


def result():
    return io.BytesIO(
        b'{"message":{"content":"Hello "}}\n{"message":{"content":"world"}}\n'
        b'{"done":true,"eval_count":2,"eval_duration":100000000}\n'
    )


class LocalTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.app = Orbit(self.root)
        self.store = self.app.store

    def run_job(self, kind, question="", chat=0):
        start = self.app.action("start", dict(kind=kind, message=question, id=chat))
        worker = self.app.jobs.worker
        if worker:
            worker.join(3)
            self.assertFalse(worker.is_alive())
        return start

    def ask(self, q, chat=0):
        with patch("brain.request", return_value=result()):
            t = self.run_job("ask", q, chat)
        saved = self.app.action("chat", {"id": t["chat"]})[-1]
        self.assertEqual(saved["answer"], "Hello world")
        t["style"] = "detail" if "Style preference" in saved["used"] else None
        return t

    def test_history_and_rename(self):
        c = self.ask("binary search")
        self.ask("give example", c["chat"])
        self.app.action("rename", {"id": c["chat"], "title": "Study"})
        other = Orbit(self.root)
        self.assertEqual(
            other.action("state", {"search": "example"})["chats"][0]["title"], "Study"
        )
        turns = other.action("chat", {"id": c["chat"]})
        self.assertEqual([r["answer"] for r in turns], ["Hello world"] * 2)

    def test_feedback_retraining_and_cascade(self):
        t = self.ask("binary search example")
        self.app.action("feedback", {"id": t["turn"], "style": "detail"})
        self.assertEqual(self.ask("binary search")["style"], "detail")
        self.store.save(learn="0")
        self.assertIsNone(self.ask("binary search")["style"])
        self.store.save(learn="1")
        self.app.action("delete", {"id": t["chat"]})
        self.assertEqual(self.store.snapshot()["samples"], [])
        self.assertIsNone(self.ask("binary search")["style"])

    def test_memory_and_recall(self):
        self.app.action("note", {"note": "Use Java"})
        self.ask("binary search")
        context = lambda: self.store.context(
            0, "binary search code", self.store.config()
        )
        self.assertIn("Use Java", context()[0][0]["content"])
        self.assertTrue(context()[2])
        self.store.save(recall="0")
        self.assertFalse(context()[2])
        self.app.action("forget", {"id": 1})
        self.assertNotIn("Use Java", context()[0][0]["content"])

    def test_benchmark_separate(self):
        with (
            patch("brain.installed", return_value=MODELS),
            patch("brain.request", return_value=result()),
        ):
            self.run_job("benchmark")
        self.assertEqual(self.store.snapshot()["results"][0]["tokens"], 2)
        self.assertEqual(self.store.snapshot()["chats"], [])

    def test_error_preserves_question(self):
        with (
            patch("brain.installed", return_value=MODELS),
            patch("brain.request", return_value=io.BytesIO(b"")),
        ):
            self.run_job("ask", "try again")
        self.assertEqual(self.app.action("chat", {"id": 1})[0]["state"], "interrupted")
        self.assertFalse(self.app.jobs.items)

    def test_missing_model(self):
        with patch("brain.request", side_effect=ConnectionRefusedError()):
            self.run_job("ask", "explain a binary tree")
        self.assertIn("Ollama", self.app.action("chat", {"id": 1})[0]["error"])

    def test_quick_greeting(self):
        with patch("brain.request") as net:
            for q in ["Hello", " hi!", "hey ORBIT", "hello, Orbit!"]:
                j = self.run_job("ask", q)
                self.assertTrue(j["quick"])
                self.assertEqual(
                    self.app.action("chat", {"id": j["chat"]})[0]["model"], "quick"
                )
            net.assert_not_called()
        self.assertIsNone(brain.greeting("Hello, tell me about C++"))

    def test_model_download(self):
        with patch("brain.request", return_value=io.BytesIO(b'{"status":"success"}\n')):
            brain.pull(MODELS[0], lambda **kw: None, threading.Event())
        with self.assertRaises(ValueError):
            brain.pull("cloud", None, None)

    def test_private_http(self):
        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as srv:
            srv.host = f"127.0.0.1:{srv.server_port}"
            srv.app = self.app
            thread = threading.Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            try:
                for origin, token, expected in [
                    ("https://evil.invalid", self.app.token, 403),
                    ("http://" + srv.host, "bad", 403),
                    ("http://" + srv.host, self.app.token, 200),
                ]:
                    conn = http.client.HTTPConnection(srv.host, timeout=3)
                    conn.request(
                        "POST", "/api/state", "{}", {"Origin": origin, "X-Orbit": token}
                    )
                    reply = conn.getresponse()
                    self.assertEqual(reply.status, expected)
                    reply.read()
                    conn.close()
            finally:
                srv.shutdown()

    def test_context_bound(self):
        chat = 0
        for i in range(18):
            chat, turn = self.store.begin(chat, "question" + str(i), MODELS[0])
            self.store.finish(turn, "a", "done")
        msg, _, _ = self.store.context(chat, "new", self.store.config())
        self.assertEqual(len(msg), 18)
        self.assertEqual(msg[-3]["content"], "question17")

    def test_upgrade_from_010(self):
        chat, turn = self.store.begin(0, "Saved question", MODELS[0])
        self.store.finish(turn, "Saved reply", "done")
        self.store.begin(chat, "A stuck request", MODELS[0])
        self.app.action("note", {"note": "An existing preference"})
        with self.store.db() as db:
            db.execute("ALTER TABLE turns DROP COLUMN error")
        upgraded = Orbit(self.root)
        turns = upgraded.action("chat", {"id": chat})
        self.assertEqual(turns[0]["answer"], "Saved reply")
        self.assertEqual(turns[1]["state"], "interrupted")
        self.assertEqual(
            upgraded.store.snapshot()["notes"][0]["body"], "An existing preference"
        )
        upgraded.action("delete", {"id": chat})
        self.assertEqual(upgraded.store.snapshot()["chats"], [])

    def test_version(self):
        self.assertGreater(updates.version("0.10.0"), updates.version("0.9.5"))
        for bad in ("1.0", "v1.3.2", "../1.1.1", "1.3.1-beta", "2.01.0"):
            with self.assertRaises(ValueError):
                updates.version(bad)

    def test_updates(self):
        target = self.root / "ORBIT.exe"
        target.write_bytes(b"previous version")
        blob = b"MZtest update"
        digest = "sha256:" + hashlib.sha256(blob).hexdigest()
        asset = dict(name="ORBIT.exe", size=len(blob), id=123, digest=digest)
        rel = dict(tag_name="v0.10.0", draft=False, prerelease=False, assets=[asset])

        def fetch(path, limit, binary=False):
            return blob if binary else json.dumps(rel).encode()

        with patch("updates.fetch", side_effect=fetch):
            self.assertTrue(updates.release("0.9.0", "")[0]["available"])
            self.assertFalse(updates.release("0.10.0", "")[0]["available"])
            with self.assertRaises(ValueError):
                updates.install(target, "", "0.11.0", "0.10.0")
            with self.assertRaises(ValueError):
                updates.install(target, "", "0.9.0", "0.9.1")
            with self.assertRaises(ValueError):
                updates.install(target, "A" * 43 + "=", "0.9.0", "0.10.0")
            asset["digest"] = "wrong"
            with self.assertRaisesRegex(ValueError, "checksum"):
                updates.install(target, "", "0.9.0", "0.10.0")
            self.assertEqual(target.read_bytes(), b"previous version")
            asset["digest"] = digest
            updates.install(target, "", "0.9.0", "0.10.0")
            self.assertEqual(target.read_bytes(), blob)
            self.assertEqual(
                (self.root / "ORBIT.previous.exe").read_bytes(), b"previous version"
            )
