"""Real sockets in the two previously uninterruptible parts of an Ollama call."""

import http.server
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import brain
from app import Orbit


class Stall(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        if self.server.partial:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"message":{"content":"Partial text"}}\n')
            self.wfile.flush()
        self.server.waiting.set()
        self.connection.settimeout(getattr(self.server, "stall_timeout", 6))
        try:
            if self.connection.recv(1) == b"":
                self.server.closed.set()
        except ConnectionResetError:
            self.server.closed.set()
        except TimeoutError:
            pass


class JobTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = Orbit(Path(tmp.name))
        self.addCleanup(self.app.jobs.close)
        server = self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Stall)
        server.waiting = threading.Event()
        server.closed = threading.Event()
        server.partial = False
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, args=(0.03,), daemon=True).start()
        port = patch.object(brain, "PORT", server.server_port)
        port.start()
        self.addCleanup(port.stop)

    def start(self, message="Explain binary search"):
        return self.app.action("start", {"kind": "ask", "message": message})

    def stop(self, request):
        before = time.monotonic()
        self.app.action("stop", {"id": request["id"]})
        self.assertTrue(self.server.closed.wait(2), "connection left open")
        self.assertLess(time.monotonic() - before, 2)
        return self.app.action("chat", {"id": request["chat"]})[0]

    def test_stop_before_response_headers(self):
        j = self.start()
        self.assertTrue(self.server.waiting.wait(2))
        self.assertEqual(self.stop(j)["state"], "stopped")
        self.assertFalse(self.app.jobs.items)
        self.assertTrue(self.start("hello")["quick"])

    def test_stop_mid_stream_and_keep_partial(self):
        self.server.partial = True
        j = self.start()
        self.assertTrue(self.server.waiting.wait(2))
        for n in range(200):
            if self.app.action("progress", {})["jobs"][0]["text"]:
                break
            time.sleep(0.005)
        t = self.stop(j)
        self.assertEqual((t["answer"], t["state"]), ("Partial text", "stopped"))

    def test_cancel_custom_plan_and_create_guided_during_inference(self):
        self.server.partial = True
        generated = self.start("Create a roadmap for astronomy")
        self.assertTrue(self.server.waiting.wait(2))
        instant = self.start("I want to learn Python")
        self.assertTrue(instant["quick"])
        self.assertEqual(self.app.store.plans()[0]["topic"], "Python")
        t = self.stop(generated)
        self.assertEqual((t["answer"], t["state"]), ("", "stopped"))
        self.assertNotIn("plan", t)

    def test_structured_stop_does_not_leak_a_partial_record(self):
        self.server.partial = True
        start = self.start("Return only a valid JSON object with a name.")
        self.assertTrue(self.server.waiting.wait(2))
        self.assertEqual(self.app.jobs.snapshot()["jobs"][0]["text"], "")
        turn = self.stop(start)
        self.assertEqual((turn["answer"], turn["state"]), ("", "stopped"))

    def test_manage_chats_during_stall(self):
        a = self.start()
        self.assertTrue(self.server.waiting.wait(2))
        b = self.start("This waits for the model")
        self.assertEqual(self.app.jobs.snapshot()["jobs"][1]["status"], "Queued")
        self.app.action("rename", {"id": a["chat"], "title": "Renamed"})
        self.app.action("note", {"note": "I study computer science"})
        self.assertEqual(
            len(self.app.action("state", {"search": "Renamed"})["chats"]), 1
        )
        self.app.action("delete", {"id": b["chat"]})
        c = self.start("hi")
        self.app.action("delete", {"id": c["chat"]})
        self.assertFalse(self.server.closed.is_set())
        self.app.action("delete", {"id": a["chat"]})
        self.assertTrue(self.server.closed.wait(2))
        worker = self.app.jobs.worker
        if worker:
            worker.join(2)
        self.assertEqual(self.app.store.snapshot()["chats"], [])
        self.assertEqual(self.app.action("chat", {"id": a["chat"]}), [])

    def test_stale_stop_does_not_interrupt_next_task(self):
        first = self.start()
        self.assertTrue(self.server.waiting.wait(2))
        second = self.start("next request")
        self.server.waiting.clear()
        self.stop(first)
        self.assertTrue(self.server.waiting.wait(2))
        self.app.action("stop", {"id": first["id"]})
        self.assertEqual(list(self.app.jobs.items), [second["id"]])

    def test_stall_times_out(self):
        with patch.object(brain, "STALL_SECONDS", 0.25):
            j = self.start()
            self.assertTrue(self.server.closed.wait(3))
            worker = self.app.jobs.worker
            if worker:
                worker.join(2)
        t = self.app.action("chat", {"id": j["chat"]})[0]
        self.assertIn("retry", t["error"].lower())

    def test_interrupt_download_or_benchmark(self):
        for kind in ["pull", "benchmark"]:
            self.server.waiting.clear()
            self.server.closed.clear()
            a = self.app.action("start", {"kind": kind})
            self.assertTrue(self.server.waiting.wait(2))
            self.app.action("stop", {"id": a["id"]})
            self.assertTrue(self.server.closed.wait(2))
            self.assertEqual(self.app.jobs.tool_result["state"], "stopped")
