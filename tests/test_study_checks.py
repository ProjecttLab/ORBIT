import random
import sqlite3
import unittest
from contextlib import closing

import study_checks


class StudyCalculations(unittest.TestCase):
    def test_search(self):
        for n in range(1, 35):
            a = list(range(-n, n, 2))
            for target in range(-n - 1, n + 1):
                trace = study_checks.search_trace(f"Binary search for {target} in {a}.")
                self.assertIn(f"index {(n - 1) // 2} = {a[(n - 1) // 2]}", trace)
                if target in a:
                    self.assertIn(
                        f"found at zero-based index {a.index(target)}.", trace
                    )
                else:
                    self.assertIn("absent", trace)

    def test_ambiguous_search(self):
        for q in (
            "Find 12 in [12,4]",
            "Find 0.1 in [0,1,2]",
            "Find 3 in [1,2] or [3]",
            "Find 2 in [2,3] with one-based indices",
            "Find 3 and find 2 in [2,3]",
            "Find 4 in []",
        ):
            self.assertFalse(study_checks.search_trace("Binary search. " + q))

    def test_group_aggregates(self):
        rng = random.Random(41)
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE daily(team, total)")
            for i in range(30):
                rows = [(rng.choice("FGH"), rng.randint(-20, 20)) for _ in range(10)]
                db.execute("DELETE FROM daily")
                db.executemany("INSERT INTO daily VALUES(?,?)", rows)
                note = study_checks.group_stats(
                    "SQL average with " + " , ".join(map(str, rows))
                )
                for name, n, total, avg in db.execute(
                    "SELECT team,COUNT(*),SUM(total),AVG(total) FROM daily GROUP BY team"
                ):
                    part = (
                        note.split(f"{name!r} count={n}, sum={total}, avg=")[1]
                        .split(";")[0]
                        .split(". Apply")[0]
                    )
                    self.assertAlmostEqual(avg, float(part.split("≈")[-1]), places=6)

    def test_no_guessing(self):
        for q in (
            "('H', 12), ('F', NULL)",
            "('H', 12), ('C', 4), ('F', 8.5)",
            "('H', 12), ('F', -5), ('F', 'b')",
        ):
            self.assertFalse(study_checks.group_stats("SQL average of " + q))

    def test_example_values(self):
        self.assertIn(
            "→ [-4, -6, -10]",
            study_checks.distinct_examples("Third largest distinct: [-6, -4, -10, -4]"),
        )
        self.assertIn(
            "→ [2, 4]",
            study_checks.distinct_examples("Smallest unique values [2, 4, 4]"),
        )
        self.assertFalse(study_checks.distinct_examples("Largest distinct [a, b, c]"))
        self.assertIn("7 minutes", study_checks.time_budget("Two 37-minute sessions"))
        self.assertFalse(
            study_checks.time_budget(
                "One session for 15 minutes, another for 30 minutes"
            )
        )

    def test_static_trace(self):
        fn = "def collect(point, scores=[42]):\n    scores.append(point)\n    return scores\n"
        calls = "collect(70)\nprint(collect(15, [8]))\nprint(collect(6))"
        trace = study_checks.python_list_trace("Please explain this.\n" + fn + calls)
        self.assertIn("separate argument prints [8, 15]", trace)
        self.assertIn("shared default prints [42, 70, 6]", trace)
        self.assertIn("scores=None", trace)
        for code in [
            fn + "print(collect(get_value()))",
            fn + "collect(4, None)",
            fn + "print(collect(25))\nother()",
            fn.replace("scores.append", "scores.insert") + calls,
            "@cache\n" + fn + calls,
        ]:
            self.assertFalse(study_checks.python_list_trace(code))

    def test_null_aggregates(self):
        result = study_checks.column_stats(
            "SQL values: -6, NULL, 0, 4. Calculate the sum."
        )
        self.assertIn("COUNT(*)=4, COUNT(column)=3, SUM(column)=-2", result)
        self.assertIn(
            "SUM(column)=NULL", study_checks.column_stats("SQL with values NULL, NULL.")
        )
        self.assertFalse(study_checks.column_stats("SQL with values 4, 8, 1.2."))

    def test_python_review(self):
        code = "```python\ndef best(values):\n    x = None\n    for v in values:\n        if v < x:\n            x=v\n    return x\n```"
        self.assertIn("TypeError", study_checks.review_python(code))
        self.assertIn(
            "syntax", study_checks.review_python(code.replace("v < x:", "v < x"))
        )
        self.assertFalse(
            study_checks.review_python(code.replace("v < x:", "x is None or v < x:"))
        )
        self.assertFalse(study_checks.review_python(code.replace("x = None", "x = 0")))
        self.assertFalse(study_checks.review_python(code.replace("python", "text")))
        self.assertFalse(study_checks.review_python(code[:-3]))
