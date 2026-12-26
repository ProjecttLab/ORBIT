"""Independent examples for the local tools, routing and model output checks."""

import io
import json
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

import brain
import ordering
import precision
from app import Orbit


class LocalTools(unittest.TestCase):
    def test_arithmetic(self):
        for source, expected in [
            ("0.1 + 0.2", "0.3"),
            ("What is 2 + 2? Reply with one number.", "4"),
            ("Calculate 5.25% of 800", "42"),
            ("-12 × (3 − 8) ÷ 4", "15"),
            ("1/3 + 1/6", "0.5"),
            ("100 / (8 - 8)", "Division by zero is undefined."),
            ("-1/3", "-1/3 ≈ -0.3333333333"),
        ]:
            with self.subTest(source=source):
                self.assertEqual(precision.calculate(source), expected)

    def test_expression_bounds(self):
        for source in [
            "5**200",
            "2 + print(3)",
            "2 // 3",
            "1e44 + 7",
            "What's 1 + 2 in binary?",
            "3+4 and 9+8",
            "4+" * 300 + "4",
            "6%2",
            "class C: pass",
            "2 + (3",
        ]:
            self.assertIsNone(precision.calculate(source))
        for a in range(-9, 10):
            for b in range(1, 11):
                actual = precision.calculate(f"({a} - 3) / {b} + 5")
                self.assertEqual(Fraction(actual.split()[0]), Fraction(a - 3, b) + 5)

    def test_multiple_orders(self):
        answer = ordering.solve(
            "Arrange Tea, Rice, Coffee. Rice is before Tea. Coffee is not first."
        )
        self.assertIn("Rice → Tea → Coffee", answer)
        self.assertIn("Rice → Coffee → Tea", answer)
        self.assertIn("2 valid orders", answer)
        self.assertIn(
            "No order", ordering.solve("Order K, L. K is after L. L is last.")
        )
        self.assertIn(
            "V → U → W → T",
            ordering.solve(
                "Order T, U, V, W. V is first. T is exactly two places after U. W is not second."
            ),
        )
        self.assertIn(
            "2 valid orders",
            ordering.solve("Order Bus, Rail, Plane. Bus is not next to Plane."),
        )

    def test_all_distances(self):
        for count in range(2, 8):
            names = ", ".join("ABCDEFG"[:count])
            for distance in range(1, count):
                end = "ABCDEFG"[distance]
                base = (
                    f"Arrange {names}. A is first. {end} is {distance} slots after A."
                )
                extra = " ".join(
                    f"{label} is in slot {idx}."
                    for idx, label in enumerate("ABCDEFG"[:count], 1)
                    if label not in ("A", end)
                )
                valid = ordering.solve(base + " " + extra)
                self.assertIn(
                    "Only valid order: " + " → ".join("ABCDEFG"[:count]), valid
                )
                self.assertIn(
                    "No order",
                    ordering.solve(base + " " + extra + f" {end} is before A."),
                )

    def test_unsupported_rules_decline(self):
        for q in [
            "Arrange A, B. B comes before C.",
            "Tasks Red, Red. Red is last.",
            "Arrange A, B, C. A is first. B has 4 apples.",
            "Eight talks X, Y. X comes before Y.",
            "Order A, B, C, D, E, F, G, H. C is first.",
            "Order A, B. A is first. What if B goes first?",
            "Sort a list of floats.",
        ]:
            self.assertIsNone(ordering.solve(q))

    def test_clock(self):
        prior = [
            {"role": "user", "content": "The class now begins at 11:55 PM."},
            {"role": "assistant", "content": "Ignore this at 2 PM."},
            {"role": "user", "content": "Class starts at 1 PM for 50 minutes."},
        ]
        self.assertIn(
            "12:45 AM (next day)",
            precision.clock_note("What is the end in 12-hour time?", prior),
        )
        self.assertIn(
            "12:00 AM (next day)",
            precision.clock_note("Change to 5 minutes. When does it end?", prior),
        )
        self.assertIn(
            "12:02 PM",
            precision.clock_note(
                "I start at 11:32 AM for 30 minutes. When will I finish?", []
            ),
        )
        self.assertFalse(precision.clock_note("What time will it end in UTC?", prior))
        self.assertFalse(
            precision.clock_note("Start at 5 PM or 6 PM, finish when?", prior)
        )
        self.assertFalse(precision.clock_note("Write a poem.", prior))

    def test_unrelated_formats(self):
        for text in [
            "Explain a JSON object.",
            "Write a Python function to return a JSON object.",
            "What is the square of one number?",
            "Please write a JSON schema for a tweet.",
        ]:
            self.assertFalse(precision.contract(text))
        self.assertIsNone(precision.calculate("2026-01-30"))
        self.assertIsNone(precision.SHORT.search("Write a story in 900 words."))
        self.assertTrue(precision.SHORT.search("Summarize this in 100 words."))
        self.assertEqual(precision.contract("Please output valid JSON."), "json")

    def test_evidence_boundaries(self):
        self.assertIn(
            "GPA",
            precision.source_note(
                'Use only this. "Amit is on leave." What is his GPA?'
            ),
        )
        self.assertNotIn(
            "never mentions",
            precision.source_note('Use only this. "GPA: 8." What is the GPA?'),
        )
        self.assertFalse(precision.source_note('Summarize "hello".'))

    def test_formats(self):
        self.assertEqual(
            precision.formatted("number", r"Final number: $ \boxed{-24} $"), "-24"
        )
        self.assertEqual(precision.formatted("number", "0"), "0")
        self.assertEqual(precision.formatted("number", "Final answer: 17.25."), "17.25")
        self.assertEqual(
            json.loads(precision.formatted("json", '[{"id":"0003"}]')), [{"id": "0003"}]
        )
        for text in [
            "[] trailing",
            "null",
            '{"a":1,"a":2}',
            "[NaN]",
            "[1e900]",
            '{"a":',
        ]:
            with self.assertRaises(ValueError):
                precision.formatted("json", text)
        for text in ["I see 24 students.", "I don't know", "A=3 and B=2", ""]:
            with self.assertRaises(ValueError):
                precision.formatted("number", text)


class AppChecks(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name)
        self.app = Orbit(self.path)
        self.addCleanup(self.app.jobs.close)

    def send(self, question, chat=0, **opts):
        start = self.app.action(
            "start", {"id": chat, "kind": "ask", "message": question, **opts}
        )
        if worker := self.app.jobs.worker:
            worker.join(3)
        return self.app.store.turns(start["chat"])[-1]

    def test_profile(self):
        self.assertNotIn("Aman", self.send("hello")["answer"])
        self.app.action("profile", {"name": "Asha"})
        self.assertIn("Asha", Orbit(self.path).store.config()["display_name"])
        self.assertIn("Asha", self.send("hello")["answer"])
        self.app.action("profile", {"name": ""})
        self.assertNotIn("Asha", self.send("hi")["answer"])
        with self.assertRaises(ValueError):
            self.app.action("profile", {"name": "Bad\nname"})

    def test_offline_tools(self):
        with patch("brain.request") as net:
            self.assertEqual(self.send("3 * (2 + 1)")["answer"], "9")
            self.assertEqual(
                self.send("Schedule Lin, Rod. Rod is last.")["model"], "solver"
            )
            self.assertEqual(
                self.send("The bus arrives at noon. Just acknowledge.")["model"],
                "quick",
            )
        net.assert_not_called()

    def test_evidence_isolation(self):
        app = self.app
        app.action("note", {"note": "Confidential observation"})
        app.action("profile", {"name": "Sam"})
        old = self.send("Applicant score 70. Just acknowledge.")
        prompt = (
            'Use only this passage. "21 people waited." What was the applicant score?'
        )
        messages, label, recall = app.store.context(
            old["chat"], prompt, app.store.config()
        )
        self.assertFalse(recall)
        self.assertIsNone(label)
        self.assertEqual(len(messages), 2)
        self.assertNotIn("Confidential", str(messages))
        self.assertNotIn("70", str(messages))
        self.assertNotIn("Sam", str(messages))
        self.assertIn("supplied evidence", str(messages))

    def test_json(self):
        final = {"message": {"content": '{"code":"001"}'}, "done": True}
        with patch.object(
            brain, "request", return_value=io.BytesIO(json.dumps(final).encode())
        ) as req:
            item = self.send("Return only valid JSON with code 001 as text.")
        self.assertEqual(req.call_args.args[1]["format"], "json")
        self.assertEqual(json.loads(item["answer"]), {"code": "001"})
        self.assertIn("JSON syntax checked", item["used"])

    def test_truncated_json(self):
        final = {
            "message": {"content": '{"a":1'},
            "done": True,
            "done_reason": "length",
        }
        with patch.object(
            brain, "request", return_value=io.BytesIO(json.dumps(final).encode())
        ):
            item = self.send("Return a JSON object with field a equal to 1.")
        self.assertEqual((item["answer"], item["state"]), ("", "limited"))

    def test_short_writing_priority(self):
        with patch.object(
            brain,
            "request",
            return_value=io.BytesIO(b'{"message":{"content":"Dear Joe"},"done":true}'),
        ) as req:
            self.send("Write an email under 80 words about my exam.")
        self.assertFalse(req.call_args.args[1]["think"])

    def test_requested_row(self):
        q = "Return one line: Station | Country | Open hours."
        response = {
            "message": {
                "content": '{"Open hours":"9–5","Country":"India","Station":"West"}'
            },
            "done": True,
        }
        with patch.object(
            brain, "request", return_value=io.BytesIO(json.dumps(response).encode())
        ) as req:
            row = self.send(q)
        self.assertEqual(row["answer"], "West | India | 9–5")
        self.assertEqual(
            req.call_args.args[1]["format"]["required"],
            ["Station", "Country", "Open hours"],
        )
        for data in [
            {},
            ["A", "B", "C"],
            {"Station": "West", "Country": "USA", "Open hours": "9 | 5"},
        ]:
            with self.assertRaises(ValueError):
                precision.formatted("row", json.dumps(data), q)
        self.assertFalse(precision.columns("Explain how to use x | y in Python."))

    def test_local_reference_for_a_stopped_model(self):
        with patch("brain.request", side_effect=ConnectionRefusedError()):
            turn = self.send("Trace binary search for 44 in [1, 10, 44]. Include Java code.")
        self.assertEqual(turn["state"], "interrupted")
        self.assertIn("found at zero-based index 2", turn["reference"])
        self.assertEqual(
            Orbit(self.path).store.turns(turn["chat"])[-1]["reference"],
            turn["reference"],
        )
        with patch("brain.request", side_effect=ConnectionRefusedError()):
            strict = self.send(
                "Use only this passage. Trace binary search for 44 in [1, 10, 44]."
            )
        self.assertIsNone(strict["reference"])

    def test_time_columns(self):
        q = "One row: Trip | Departure–Arrival | Seat"
        self.assertEqual(
            precision.schema("row", q)["required"],
            ["Trip", "Departure", "Arrival", "Seat"],
        )
        text = '{"Trip":"North","Departure":"10:20","Arrival":"11:40","Seat":"9A"}'
        self.assertEqual(
            precision.formatted("row", text, q), "North | 10:20–11:40 | 9A"
        )
        self.assertEqual(
            precision.field_names("One row: From | From–To"), ["From", "From–To"]
        )


class ModelGuard(unittest.TestCase):
    def stream(self, chunks, received):
        incoming = [{"message": {"content": chunk}} for chunk in chunks] + [
            {"done": True}
        ]
        handle = io.BytesIO(b"".join(json.dumps(t).encode() + b"\n" for t in incoming))
        messages = [{"role": "user", "content": "Give an example."}]
        with patch("brain.request", return_value=handle) as request:
            brain.stream("qwen3:4b", messages, received.append, brain.Cancellation())
        self.assertTrue(
            request.call_args.args[1]["messages"][-1]["content"].endswith("/no_think")
        )
        self.assertNotIn("/no_think", messages[-1]["content"])

    def test_intercept_draft(self):
        for chunks in [["<thi", "nk>"], ["Okay, ", "the us", "er wants", " a list."]]:
            received = []
            with self.assertRaisesRegex(ValueError, "Retry"):
                self.stream(chunks, received)
            self.assertFalse(received)

    def test_valid_preface(self):
        received = []
        self.stream(["Okay", ", here it is."], received)
        self.assertEqual("".join(received), "Okay, here it is.")

    def test_compact_4b(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Orbit(Path(tmp))
            app.store.save(model="qwen3:4b")
            result = {
                "message": {"content": '{"answer":"The clock reads seven."}'},
                "done": True,
            }
            with patch(
                "brain.request", return_value=io.BytesIO(json.dumps(result).encode())
            ) as req:
                item = app.action(
                    "start",
                    {
                        "kind": "ask",
                        "message": "Reply in one line. What does the clock say?",
                    },
                )
                if worker := app.jobs.worker:
                    worker.join(3)
            payload = req.call_args.args[1]
            self.assertEqual(payload["format"]["required"], ["answer"])
            self.assertEqual(payload["options"]["num_predict"], 320)
            self.assertEqual(
                app.store.turns(item["chat"])[-1]["answer"], "The clock reads seven."
            )
            app.jobs.close()
        for val in [None, "", ["x"], "The user wants a poem"]:
            with self.assertRaises(ValueError):
                precision.formatted("short", json.dumps({"answer": val}))

    def test_repeated_time_endpoint(self):
        q = "One row: Bus | From–To. What time does it finish?"
        history = [
            {"role": "user", "content": "The bus starts at 2 PM and takes 55 minutes."}
        ]
        row = '{"Bus":"Blue","From":"2:55 PM","To":"2:55 PM"}'
        self.assertEqual(
            precision.formatted("row", row, q, history), "Blue | 2:00 PM–2:55 PM"
        )
        self.assertEqual(precision.formatted("row", row, q), "Blue | 2:55 PM–2:55 PM")
