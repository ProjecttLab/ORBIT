"""End-to-end local actions against fictional files. No access to the tester's desktop."""

import datetime
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import deskfiles
import schedule
from app import Orbit


class LocalActions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.roots = {key: self.home / name for key, name in deskfiles.FOLDERS.items()}
        for folder in self.roots.values():
            folder.mkdir()
        self.app = Orbit(self.home, roots=self.roots)
        self.addCleanup(self.app.jobs.close)
        self.downloads = self.roots["downloads"]
        self.desktop = self.roots["desktop"]

    def plan(self, text, chat=0, route="auto"):
        return self.app.action("prepare", {"message": text, "route": route, "id": chat})

    def run_plan(self, plan):
        return self.app.action("assistant-execute", {"token": plan["token"]})

    def send(self, text, chat=0):
        result = self.run_plan(self.plan(text, chat))
        return self.app.store.turns(result["chat"])[-1]

    def test_routes(self):
        for q in [
            "What is recursion?",
            "Explain how to open VS Code",
            "I want to learn Python",
            "Suggest a study plan",
            "Write a Python function to reverse a linked list.",
            "Print the words open notepad",
            "open cmd.exe",
            "Run powershell",
            "Open /tmp/file",
            "Open file:///tmp/a",
            "Open javascript:foo",
        ]:
            self.assertEqual(self.plan(q), {"chat": True}, q)
        self.assertEqual(self.plan("Open Notepad", route="chat"), {"chat": True})
        with self.assertRaises(ValueError):
            self.plan("Delete every file", route="assistant")
        with self.assertRaises(ValueError):
            self.plan("Open notepad then launch missing_app")
        with self.assertRaises(ValueError):
            self.plan(" then ".join(["Open notepad"] * 7))

    def test_preview_one_use_and_expiry(self):
        preview = self.plan("Create a folder called Classes on my desktop")
        self.assertFalse((self.desktop / "Classes").exists())
        self.app.action("assistant-cancel", preview)
        with self.assertRaises(ValueError):
            self.run_plan(preview)
        preview = self.plan("Create a folder called Classes on my desktop")
        with (
            patch("time.monotonic", return_value=time.monotonic() + 200),
            self.assertRaises(ValueError),
        ):
            self.run_plan(preview)
        preview = self.plan("Create a folder called Classes on my desktop")
        self.app.action(
            "assistant-execute",
            {"token": preview["token"], "steps": [{"kind": "delete"}]},
        )
        self.assertTrue((self.desktop / "Classes").is_dir())
        with self.assertRaises(ValueError):
            self.run_plan(preview)

    def test_multi_step(self):
        with patch("computer.launch") as launch:
            turn = self.send(
                "Hey Orbit, open VS Code then open GitHub then create a Python project called Demo on Desktop"
            )
            self.assertEqual(launch.call_count, 2)
            self.assertEqual(launch.call_args_list[0].args, ("app", "vs code"))
            self.assertEqual(turn["model"], "assistant")
            self.assertIn("Created", turn["answer"])
        self.assertTrue((self.desktop / "Demo" / "main.py").is_file())
        self.assertTrue((self.desktop / "Demo" / "README.md").is_file())

    def test_partial_failure(self):
        with patch("computer.launch", side_effect=OSError):
            result = self.send(
                "Create a folder named First then open VS Code then create a folder named Last"
            )
        self.assertIn("skipped", result["answer"])
        self.assertTrue((self.desktop / "First").exists())
        self.assertFalse((self.desktop / "Last").exists())

    def test_mixed_chat(self):
        with patch.object(self.app.jobs, "start") as start:
            t = self.send(
                "Explain Python functions and create a practice file on my desktop"
            )
        start.assert_called_once_with("ask", t["chat"], "Explain Python functions")
        self.assertIn("def greet", (self.desktop / "practice.py").read_text())

    def test_name_constraints_and_stale_preview(self):
        for file in (
            "CON",
            "com1.txt",
            "nul.txt",
            "../x",
            "draft.exe",
            "a:stream",
            "a\\b",
            "a/b",
            "bad.bat",
            "file.jpg.lnk",
        ):
            with self.assertRaises(ValueError, msg=file):
                self.plan("create a file called " + file)
        p = self.plan("make a note called Ideas containing Try again")
        target = self.desktop / "Ideas.txt"
        target.write_text("important")
        self.run_plan(p)
        self.assertEqual(target.read_text(), "important")
        self.assertIn(
            "Created",
            self.send(
                "create a text file named Plan.txt containing Hello in Documents"
            )["answer"],
        )
        self.assertEqual((self.roots["documents"] / "Plan.txt").read_text(), "Hello")

    def test_organize_and_undo_after_reload(self):
        for file in [
            "resume.pdf",
            "notes.txt",
            "photo.png",
            "setup.exe",
            "page.url",
            "run.cmd",
            "folder.lnk",
            "~draft.txt",
        ]:
            (self.downloads / file).write_text(file)
        p = self.plan("Organize my downloads folder")
        (self.downloads / "notes.txt").write_text("changed after preview")
        self.run_plan(p)
        self.assertEqual(
            {f.name for f in self.downloads.iterdir() if f.is_dir()},
            {"Documents", "Images"},
        )
        self.assertEqual(
            (self.downloads / "Documents/resume.pdf").read_text(), "resume.pdf"
        )
        self.assertTrue((self.downloads / "notes.txt").is_file())
        app = Orbit(self.home, roots=self.roots)
        batch = app.action("assistant-dashboard", {})["batches"][0]
        self.assertEqual(batch["count"], 2)
        (self.downloads / "resume.pdf").write_text("new")
        preview = app.action("assistant-undo", {"id": batch["id"]})
        app.action("assistant-execute", preview)
        self.assertEqual((self.downloads / "resume.pdf").read_text(), "new")
        self.assertTrue((self.downloads / "photo.png").is_file())
        self.assertEqual(
            app.action("assistant-dashboard", {})["batches"][0]["count"], 1
        )

    def test_links_skipped(self):
        target = self.home / "private"
        target.mkdir()
        try:
            (self.downloads / "Documents").symlink_to(target, target_is_directory=True)
        except OSError:
            self.skipTest("Symbolic links are unavailable in this account")
        (self.downloads / "data.pdf").touch()
        (target / "HiddenTarget.txt").write_text("ignored")
        self.assertEqual(deskfiles.organize(self.downloads), ())
        self.assertNotIn(
            "HiddenTarget.txt", self.send("Find my HiddenTarget in downloads")["answer"]
        )

    def test_find_and_reveal_without_file_contents(self):
        path = self.desktop / "my Resume.PDF"
        path.write_text("private data")
        turn = self.send("Find my resume")
        self.assertIn(path.name, turn["answer"])
        self.assertNotIn("private data", turn["answer"])
        with patch("computer.launch") as launch:
            self.app.action(
                "assistant-reveal", {"id": turn["id"], "index": 0, "path": "bad.exe"}
            )
            launch.assert_called_once_with("reveal", path)
        with self.assertRaises(ValueError):
            self.app.action("assistant-reveal", {"id": turn["id"], "index": -1})
        messages, *_ = self.app.store.context(
            turn["chat"], "my resume", self.app.store.config()
        )
        self.assertNotIn(path.name, str(messages))

    def test_export(self):
        chat = self.app.action("start", {"message": "What is 4+5?", "kind": "ask"})[
            "chat"
        ]
        self.send("Save last answer as math.md in documents", chat)
        self.assertEqual((self.roots["documents"] / "math.md").read_text(), "9")

    def test_media_capture_and_settings(self):
        with (
            patch("computer.screen", return_value=b"fake png"),
            patch("computer.launch") as launch,
        ):
            self.send("take a screenshot then open bluetooth settings then volume up")
            self.assertEqual(launch.call_args_list[0].args, ("settings", "bluetooth"))
            self.assertEqual(launch.call_args_list[1].args, ("media", "volume up"))
        self.assertEqual(
            next(self.roots["pictures"].glob("*.png")).read_bytes(), b"fake png"
        )
        self.assertIn("Free space", self.send("system status")["answer"])

    def test_browser(self):
        with patch("computer.launch") as launch:
            p = self.plan("Open YouTube and search for C++ for beginners")
            launch.assert_not_called()
            self.run_plan(p)
            launch.assert_called_once_with(
                "web",
                "https://www.youtube.com/results?search_query=C%2B%2B+for+beginners",
            )
        with patch("urllib.request.urlopen") as get:
            data = {
                "query": {
                    "pages": {
                        "2": {"pageid": 2, "title": "Topic", "extract": "Description."}
                    }
                }
            }
            get.return_value.__enter__.return_value.read.return_value = json.dumps(
                data
            ).encode()
            self.assertIn(
                "https://en.wikipedia.org/?curid=2",
                self.send("Research clouds")["answer"],
            )

    def test_routines(self):
        data = {"title": "Lab", "command": "Open calculator then open notepad"}
        board = self.app.action("assistant-routine", data)
        self.assertEqual(board["routines"][0]["command"], data["command"])
        with self.assertRaises(ValueError):
            self.app.action("assistant-routine", data)
        self.assertFalse(
            self.app.action(
                "assistant-remove-routine", {"id": board["routines"][0]["id"]}
            )["routines"]
        )

    def test_alerts(self):
        self.send("Remind me in 10 minutes to stretch")
        self.assertFalse(self.app.action("assistant-due", {}))
        with self.app.store.db() as db:
            db.execute("UPDATE reminders SET due=0")
        app = Orbit(self.home, roots=self.roots)
        due = app.action("assistant-due", {})[0]
        self.assertEqual(due["title"], "stretch")
        app.action("assistant-reminder", {"id": due["id"], "choice": "snooze"})
        self.assertFalse(app.action("assistant-due", {}))
        app.action("assistant-reminder", {"id": due["id"], "choice": "done"})
        self.assertFalse(app.action("assistant-dashboard", {})["reminders"])

    def test_recurring(self):
        dt = datetime.datetime(2026, 8, 1, 20, 0)
        title, due, daily = schedule.parse("to study daily at 7 PM", dt)
        self.assertEqual((title, daily), ("study", "19:00"))
        self.assertEqual(
            datetime.datetime.fromtimestamp(due), datetime.datetime(2026, 8, 2, 19, 0)
        )
        with self.app.store.db() as db:
            db.execute(
                "INSERT INTO reminders(title,due,daily) VALUES(?,?,?)",
                (title, due, daily),
            )
            schedule.acknowledge(db, 1, "done", datetime.datetime(2026, 8, 2, 21))
            self.assertEqual(
                datetime.datetime.fromtimestamp(schedule.reminders(db)[0]["due"]),
                datetime.datetime(2026, 8, 3, 19),
            )
        for bad in [
            "to study",
            "at 26:00 sleep",
            "at 9:72 sleep",
            "at 13 pm lunch",
            "in 0 seconds stop",
        ]:
            with self.assertRaises(ValueError, msg=bad):
                schedule.parse(bad, dt)

    def test_parse_request_without_model(self):
        with patch("brain.stream") as model:
            text = "Bring up my code editor and give me a break alert in 20 minutes"
            proposal = self.app.assistant.suggest(text)
            self.assertEqual(
                [s["kind"] for s in self.plan(proposal["command"])["steps"]],
                ["app", "remind"],
            )
            model.assert_not_called()
        self.send("Create a note called Idea containing Try again!")
        self.assertEqual((self.desktop / "Idea.txt").read_text(), "Try again!")

    def test_constrained_suggestion(self):
        def stream(model, messages, emit, stop, **kwargs):
            self.assertEqual(len(messages), 2)
            self.assertEqual(messages[1]["content"], "I need my school directory ready")
            self.assertIn("commands", kwargs["schema"]["properties"])
            emit('{"commands":["Create a folder called School","Open Notepad"]}')

        with (
            patch("brain.installed", return_value=["qwen3:1.7b"]),
            patch("brain.stream", side_effect=stream),
            patch("computer.launch") as launch,
        ):
            proposal = self.app.action(
                "assistant-suggest", {"command": "I need my school directory ready"}
            )
            self.assertFalse(self.app.assistant.pending)
            plan = self.plan(proposal["command"])
            self.assertFalse((self.desktop / "School").exists())
            launch.assert_not_called()
            self.run_plan(plan)
            self.assertTrue((self.desktop / "School").is_dir())
            launch.assert_called_once_with("app", "notepad")

    def test_unsupported_plans(self):
        import assistant

        for commands in (
            [],
            ["Run CMD"],
            ["Open example.org"],
            ["Take a screenshot"],
            ["Remind me in 30 minutes to TASK"],
            ["Open Calculator then open Notepad"],
            ["Open Notepad"] * 7,
            ["Open Notepad", "Delete files"],
            [False],
            ["Create a folder called ../other"],
        ):
            with self.assertRaises(ValueError):
                assistant.validate_suggestion(json.dumps({"commands": commands}))
        with self.assertRaises(ValueError):
            self.app.assistant.suggest("Delete everything")
        self.assertFalse(self.app.assistant.pending)

    def test_stop_planner(self):
        import threading
        from concurrent.futures import ThreadPoolExecutor

        started = threading.Event()

        def stall(model, messages, emit, stop, **kwargs):
            started.set()
            self.assertTrue(stop.event.wait(3))

        with (
            patch("brain.installed", return_value=["qwen3:1.7b"]),
            patch("brain.stream", side_effect=stall),
            ThreadPoolExecutor(1) as pool,
        ):
            result = pool.submit(
                self.app.assistant.suggest, "Could you give me an editor?"
            )
            self.assertTrue(started.wait(2))
            self.app.action("assistant-cancel", {"planning": True})
            with self.assertRaisesRegex(ValueError, "stopped"):
                result.result(timeout=2)
            self.assertFalse(self.app.assistant.thinking)

    def test_find_across_steps_and_forget(self):
        for name in ("notes", "report"):
            (self.desktop / (name + ".txt")).write_text("Test")
        turn = self.send("Find my notes then find my report")
        self.assertIn("2. ", turn["answer"])
        self.app.action("delete", {"id": turn["chat"]})
        with self.assertRaises(ValueError):
            self.app.action("assistant-reveal", {"id": turn["id"], "index": 1})

    def test_hinglish_and_alert(self):
        with patch("brain.stream") as model:
            for query, expected in [
                (
                    "calculator kholo aur 15 minute baad mujhe paani peene ki yaad dilao",
                    "paani peene",
                ),
                (
                    "Could you pull up my coding environment in VS Code and give me a stretch reminder after 30 minutes",
                    "stretch",
                ),
            ]:
                command = self.app.assistant.suggest(query)["command"]
                plan = self.plan(command)
                self.assertEqual([s["kind"] for s in plan["steps"]], ["app", "remind"])
                self.assertIn(expected, plan["steps"][-1]["detail"])
            model.assert_not_called()

    def test_missing_step(self):
        def stub(model, messages, emit, stop, **kwargs):
            emit('{"commands":["Open Notepad"]}')

        with (
            patch("brain.installed", return_value=["qwen3:1.7b"]),
            patch("brain.stream", side_effect=stub),
            self.assertRaisesRegex(ValueError, "missed a step"),
        ):
            self.app.assistant.suggest("Start my favourite app then open Notepad")
