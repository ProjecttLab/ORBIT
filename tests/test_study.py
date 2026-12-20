"""Study content, routing, reasoning limits and progress storage."""

import contextlib
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import brain
import study
from app import Orbit
from lessons import TRACKS


def response(*messages):
    rows = [{"message": m} for m in messages] + [{"done": True}]
    return io.BytesIO(b"".join(json.dumps(x).encode() + b"\n" for x in rows))


class StudyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.app = Orbit(self.path)
        self.addCleanup(self.app.jobs.close)

    def ask(self, message, **extra):
        start = self.app.action("start", dict(kind="ask", message=message, **extra))
        worker = self.app.jobs.worker
        if worker:
            worker.join(3)
            self.assertFalse(worker.is_alive())
        return self.app.store.turns(start["chat"])[-1]

    def test_trusted_examples(self):
        # Only the hard-coded source fixtures from lessons.py run here.
        for subject, steps in TRACKS.items():
            for row in steps:
                with self.subTest(subject=subject, lesson=row["title"]):
                    self.assertTrue(all(row.values()))
                    if subject == "SQL":
                        with contextlib.closing(sqlite3.connect(":memory:")) as db:
                            actual = "\n".join(
                                " | ".join(map(str, r))
                                for r in db.execute(row["example"])
                            )
                    else:
                        with contextlib.redirect_stdout(io.StringIO()) as log:
                            exec(compile(row["example"], "<lesson>", "exec"), {})  # noqa: S102 - repository fixtures only
                        actual = log.getvalue().strip()
                    self.assertEqual(actual, row["output"])

    def test_intent(self):
        cases = [
            ("I want to learn Python", "Python", 28, 45),
            ("I want to learn Python. Give me a roadmap", "Python", 28, 45),
            ("Python roadmap for one month", "Python", 30, 45),
            ("Roadmap of Python", "Python", 28, 45),
            ("I want to learn Python in a month", "Python", 30, 45),
            (
                "Create a 7-day DSA study plan for my campus placements. Give me one practice problem per day.",
                "DSA",
                7,
                45,
            ),
            ("Study plan for SQL", "SQL", 28, 45),
            (
                "Generate a roadmap for learning JavaScript in 3 weeks",
                "JavaScript",
                21,
                45,
            ),
            ("Python roadmap in 2 weeks for 30 minutes a day", "Python", 14, 30),
            (
                "Build a 14-day beginner roadmap for Python. I have 45 minutes a day.",
                "Python",
                14,
                45,
            ),
            ("Give me a roadmap to learn Python from scratch", "Python", 28, 45),
        ]
        for q, topic, days, minutes in cases:
            with self.subTest(q=q):
                self.assertEqual(
                    study.detect(q), study.options(topic, days=days, minutes=minutes)
                )
        for q in [
            "I want to learn how to read a file",
            "Review my roadmap",
            "Explain a Python loop",
            "A product roadmap",
            "Don't generate a roadmap for SQL",
            "What is a roadmap?",
        ]:
            self.assertIsNone(study.detect(q))
        self.assertIsNone(study.guided(study.options("Python", level="Advanced")))
        self.assertIsNone(study.reference("What is the range of f(x)?"))
        self.assertIsNone(study.reference("Explain Python decorators"))
        self.assertIsNone(study.detect("Study notes on Python classes"))

    def test_progress_survives_restart_and_deletes_with_chat(self):
        with patch("brain.request") as net:
            t = self.ask("I want to learn Python in 2 weeks")
            net.assert_not_called()
        p = t["plan"]
        self.assertTrue(p["builtin"])
        self.assertEqual(len(p["steps"]), 10)
        self.assertIn("14", p["steps"][-1]["span"])
        self.assertIn(p["steps"][0]["example"], t["answer"])
        for _ in range(2):
            self.app.action(
                "study-progress", {"id": t["id"], "index": 0, "completed": True}
            )
        reopened = Orbit(self.path)
        self.assertEqual(reopened.action("roadmaps", {})[0]["completed"], 1)
        self.assertEqual(reopened.store.turns(t["chat"])[0]["plan"]["done"], [0])
        reopened.store.mark(t["id"], 0, False)
        self.assertEqual(reopened.store.plans()[0]["completed"], 0)
        reopened.action("delete", {"id": t["chat"]})
        self.assertEqual(reopened.store.plans(), [])
        with self.assertRaises(ValueError):
            reopened.store.mark(t["id"], 0, True)

    def test_bad_inputs(self):
        for plan in [
            [],
            {},
            study.options("X") | {"level": "Basic"},
            study.options("X") | {"minutes": 0},
            study.options("X") | {"days": True},
        ]:
            with self.assertRaises(ValueError):
                self.ask("Build it", plan=plan)
        with self.assertRaises(ValueError):
            self.ask("Hello", mode="foo")
        self.assertEqual(self.app.store.snapshot()["chats"], [])

    def test_tutor_private_thinking(self):
        with patch(
            "brain.request",
            return_value=response(
                {"thinking": "PRIVATE"}, {"content": "Here is a lesson."}
            ),
        ) as call:
            t = self.ask("Explain Python range with a worked example")
        payload = call.call_args.args[1]
        self.assertTrue(payload["think"])
        self.assertIn("range(2, 8, 2)", payload["messages"][0]["content"])
        self.assertEqual(t["answer"], "Here is a lesson.")
        self.assertIn("Deep study", t["used"])
        self.assertNotIn("PRIVATE", str(t))
        with patch(
            "brain.request", return_value=response({"content": "Hello"})
        ) as call:
            self.ask("Explain Python loops", mode="quick")
        self.assertFalse(call.call_args.args[1]["think"])

    def test_reasoning_limit_retries_once(self):
        with (
            patch.object(brain, "THINK_SECONDS", 0),
            patch(
                "brain.request",
                side_effect=[
                    response({"thinking": "PRIVATE"}),
                    response({"content": "Direct answer"}),
                ],
            ) as call,
        ):
            t = self.ask("Show me recursion", mode="deep")
        self.assertEqual(
            [args.args[1]["think"] for args in call.call_args_list], [True, False]
        )
        self.assertEqual(t["answer"], "Direct answer")

    def test_generated_plan(self):
        spec = study.options("Geometry", days=7, minutes=25)
        row = {
            "title": "Rectangle",
            "learn": "Area is measured in square units.",
            "task": "Draw a 2 by 4 rectangle.",
            "check": "What is the area? It is 8.",
            "answer": "Eight square units.",
        }
        row2 = {
            "title": "Square",
            "learn": "All sides have equal length.",
            "task": "Draw a square of side 3.",
            "check": "What is the perimeter?",
            "answer": "Twelve units.",
        }
        data = json.dumps([row, row2])
        with patch(
            "brain.request",
            return_value=response({"content": data[:30]}, {"content": data[30:]}),
        ) as call:
            t = self.ask("My geometry goal", plan=spec)
        self.assertEqual(call.call_args.args[1]["format"]["minItems"], 2)
        self.assertFalse(t["plan"]["builtin"])
        self.assertEqual(t["plan"]["steps"][0]["check"], "What is the area?")
        self.assertNotIn('"title"', t["answer"])
        for invalid in [
            [row, row],
            [row, {}],
            [row],
            [row, row2 | {"answer": "The perimeter is what?"}],
        ]:
            with self.assertRaises(ValueError):
                study.parse(spec, json.dumps(invalid), 2)
        with patch(
            "brain.request", return_value=response({"content": "unfinished JSON"})
        ):
            t = self.ask("My geometry goal", plan=spec)
        self.assertEqual(t["state"], "interrupted")
        self.assertEqual(t["answer"], "")
        self.assertNotIn("plan", t)
