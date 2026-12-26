"""Regression checks for quick answers, normal model routing and Windows startup."""

import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import MagicMock, patch

import answers
import brain
import study
from app import VERSION, Orbit, sync_installed_version


class Answers(TestCase):
    def reply(self, text):
        result = answers.local(text, "auto")
        self.assertIsNotNone(result, text)
        return result[1]

    def test_calculations(self):
        for question, value in [
            ("What percentage is 13 out of 25?", "52%"),
            ("What is the percentage increase from 0 to 25?", "undefined"),
            ("percentage drop from 200 to 180", "10% decrease"),
            ("12 is what percent of 15?", "80%"),
            ("15/40 as a percentage", "37.5%"),
            ("1 out of 3 as a percentage", "100/3% ≈ 33.33333333%"),
            ("What percentage is 4 of 0?", "nonzero"),
            ("increase 20 by 2.5%", "20.5"),
            ("Reduce 180 by 25%", "135"),
            ("Mean of 1, 2, and 6", "3"),
            ("Calculate the sum of -1, 2, 4", "5"),
            ("what is the average of 0.1 and 0.2?", "0.15"),
        ]:
            with self.subTest(question=question):
                self.assertIn(value, self.reply(question))

    def test_dimensions_and_exact_time(self):
        self.assertEqual(self.reply("Convert 1 mile to ft"), "5280 ft")
        self.assertEqual(self.reply("5 feet in cm"), "152.4 cm")
        self.assertEqual(self.reply("How many grams are there in 3.05 kg?"), "3050 g")
        self.assertEqual(self.reply("2.5 l to ml"), "2500 ml")
        self.assertIn(
            "2 h 15 min",
            self.reply("I study 45 minutes daily for 3 days. How many hours in total?"),
        )
        for n in (0, 1, 4, 19, 33, 180, 720):
            self.assertEqual(self.reply(f"{n} hours in seconds"), f"{n * 3600} s")

    def test_search_and_range(self):
        for target in range(-9, 13):
            values = [-8, -1, 0, 7, 9]
            answer = self.reply(f"Trace binary search for {target} in {values}.")
            if target in values:
                self.assertIn(f"index {values.index(target)}.", answer)
            else:
                self.assertIn("absent", answer)
        self.assertIn("[6, 4, 2]", self.reply("list(range(6, 1, -2))"))
        self.assertIn("ValueError", self.reply("range(1, 3, 0)"))
        self.assertLess(len(self.reply("range(9999999999)")), 300)

    def test_exact_study_topics_and_geography(self):
        self.assertEqual(self.reply("What's the capital of Canada?"), "Ottawa")
        self.assertEqual(self.reply("Capital of India"), "New Delhi")
        self.assertIn(
            "base case", self.reply("What is recursion? Give a short example.")
        )
        self.assertIn("tuple", self.reply("Compare lists and tuples in Python."))
        self.assertIn("filters", self.reply("WHERE vs HAVING in SQL"))
        self.assertIn("BFS", self.reply("Compare DFS and BFS in DSA."))

    def test_do_not_discard_requirements(self):
        for q in [
            "1 kg to m",
            "3 Mm to m",
            "5 kg in liters",
            "0.1 + 0.2 in Python",
            "What is a list in Python? Give the answer in Hindi.",
            "What is recursion in Rust?",
            "Compare stacks and queues in SQL",
            "Explain BFS vs DFS in Python",
            "What is the capital of Australia? Include a source.",
            "What is the capital of Georgia?",
            "What is a compiler? Answer in two sentences.",
            "Compare BFS and DFS in a table",
            "What is recursion? Use only the text above.",
            "Give only JSON. What is recursion?",
            "Trace binary search for 1 in [3, 1]",
            "Binary search for 1 in [1,2] in Java",
            "Explain range(1,3) in JavaScript",
            "range(2))",
            "range(1+1)",
            "range(" + "9" * 512 + ")",
            "1 week in days and explain how",
            "thanks, explain Python",
        ]:
            with self.subTest(q=q):
                self.assertIsNone(answers.local(q, "auto"))
        self.assertIsNone(answers.local("What is recursion?", "deep"))
        self.assertIsNone(brain.greeting("Hello, how do I write Python?"))
        self.assertIsNotNone(brain.greeting("Thanks, Orbit!"))
        self.assertTrue(
            study.is_question("Prove that there are infinitely many primes.")
        )
        self.assertFalse(study.is_question("What is a variable?"))


class Routing(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.app = Orbit(self.root, launcher=self.root / "ORBIT.exe")
        self.addCleanup(self.app.jobs.close)

    def test_unified_send_and_preview(self):
        with patch("computer.launch") as launch, patch("brain.stream") as stream:
            result = self.app.action(
                "send", {"message": "Open Calculator", "route": "auto"}
            )
            self.assertIn("preview", result)
            launch.assert_not_called()
            self.assertFalse(self.app.jobs.snapshot()["jobs"])
            for q, model in (
                ("hi", "quick"),
                ("Compare stack and queue", "study"),
                ("125 minutes to seconds", "calculator"),
                ("Capital of France", "geography"),
            ):
                res = self.app.action("send", {"message": q, "route": "auto"})
                self.assertTrue(res["quick"])
                self.assertEqual(self.app.store.turns(res["chat"])[-1]["model"], model)
            stream.assert_not_called()

    def test_no_preload_without_desktop_or_installed_model(self):
        with (
            patch("brain.installed", return_value=[]) as names,
            patch("brain.request") as request,
        ):
            self.app.action("state", {})
            names.assert_not_called()
            self.app.launcher = None
            self.app.action("warm", {})
            names.assert_not_called()
            self.app.launcher = self.root / "ORBIT.exe"
            self.app.action("warm", {})
            self.wait_warm()
            request.assert_not_called()

    def wait_warm(self):
        deadline = time.monotonic() + 4
        while self.app.jobs.warming and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertIsNone(self.app.jobs.warming)

    def test_preload_is_limited_and_contains_no_draft(self):
        model = self.app.store.config()["model"]
        with (
            patch("brain.installed", return_value=[model]),
            patch("brain.request") as request,
        ):
            self.app.action("warm", {"message": "private draft"})
            self.wait_warm()
            self.app.action("warm", {})
            request.assert_called_once()
            endpoint, payload, _ = request.call_args.args
            self.assertEqual(endpoint, "generate")
            self.assertEqual(payload["model"], model)
            self.assertEqual(set(payload), {"model", "stream", "keep_alive", "options"})
            self.assertNotIn("private draft", str(payload))
            self.assertFalse(self.app.jobs.snapshot()["jobs"])

    def test_warmup_never_blocks_local_answer_or_close(self):
        entered = Event()

        def stalled(endpoint, payload, stop):
            entered.set()
            stop.event.wait(4)
            raise brain.Cancelled()

        with (
            patch("brain.installed", return_value=[self.app.store.config()["model"]]),
            patch("brain.request", side_effect=stalled),
        ):
            self.app.action("warm", {})
            self.assertTrue(entered.wait(3))
            self.assertTrue(self.app.action("send", {"message": "3 kg to g"})["quick"])
            self.app.jobs.close()
            self.wait_warm()

    def test_display_version_only_for_matching_installation(self):
        reg = MagicMock()
        exe = self.root / "ORBIT.exe"
        exe.touch()
        other = self.root / "elsewhere.exe"
        other.touch()
        with patch.dict(sys.modules, {"winreg": reg}):
            reg.QueryValueEx.side_effect = lambda k, v: (
                str(self.root) if v == "InstallLocation" else "0.1.0",
                1,
            )
            sync_installed_version(other)
            reg.SetValueEx.assert_not_called()
            sync_installed_version(exe)
            reg.SetValueEx.assert_called_once_with(
                reg.OpenKey.return_value.__enter__.return_value,
                "DisplayVersion",
                0,
                reg.REG_SZ,
                VERSION,
            )
            reg.OpenKey.side_effect = PermissionError()
            sync_installed_version(exe)
