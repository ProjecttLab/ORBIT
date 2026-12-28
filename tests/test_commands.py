"""No live accounts, model calls or desktop launches in these tests."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import unquote

import brain
import catalog
import voice
from app import Orbit


class CommandTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.docs = self.root / "Documents"
        self.docs.mkdir()
        self.app = Orbit(self.root, roots={"documents": self.docs})
        self.addCleanup(self.app.jobs.close)
        self.desk = self.app.assistant
        self.rows = (("WhatsApp", "start", "Vendor.WhatsApp_123!App"),
                     ("Minecraft Launcher", "start", "Game.Launcher"))
        self.mock = patch("catalog.installed", return_value=self.rows)
        self.inventory = self.mock.start()
        self.addCleanup(self.mock.stop)

    def test_voice_only_changes_launch_words(self):
        self.assertEqual(voice.draft("orbin WhatsApp app"), "open WhatsApp")
        self.assertEqual(voice.draft("open what's app"), "open WhatsApp")
        self.assertEqual(voice.draft("open v s coat then open you tube"), "open VS Code then open YouTube")
        self.assertEqual(voice.draft("explain a note pad and you tube"), "explain a note pad and you tube")
        self.assertEqual(voice.draft("open g mail and search for note pad"), "open Gmail and search for note pad")

    def test_two_pass_command_ranking(self):
        self.assertTrue(voice.keep_first("open YouTube and play piano lessons", "Open you to bend play piano lessons.", 0.4))
        self.assertFalse(voice.keep_first("elton minecraft launcher", "Open mine craft launcher.", 0.95))
        self.assertTrue(voice.keep_first("open Gmail and search for 7 invoices", "Open Gmail and search for invoices", 0.1))
        self.assertTrue(voice.keep_first("do not open whatsapp", "open WhatsApp", 0.5))
        self.assertEqual(voice.draft("open what's up"), "open WhatsApp")
        self.assertEqual(voice.draft("tell me what's up"), "tell me what's up")
        self.assertEqual(voice.draft("open mail and search for a mail from Arjun"), "Open Gmail and search for emails from Arjun")
        self.assertEqual(voice.draft("open vs code and right a python function"), "open VS Code and write a python function")

    def test_restricted_decoder_does_not_replace_unrelated_commands(self):
        for phrase in ("open minecraft", "orbin whats app", "do not open calculator",
                       "open calculator 2", "open gmail", "where is the library"):
            self.assertEqual(voice.rescore(phrase, "open calculator"), phrase)
        self.assertEqual(voice.rescore("open calculater", "open calculator"), "open calculator")

    def test_local_match_and_browser_fallback(self):
        with patch("catalog.launch") as launch:
            plan = self.desk.prepare("Hey Orbit, Orbin WhatsApp app then open the game called Minecraft Launcher")
            self.assertEqual([s["kind"] for s in plan["steps"]], ["installed", "installed"])
            launch.assert_not_called()
            self.desk.run(plan["token"])
            self.assertEqual([c.args[0] for c in launch.call_args_list], list(self.rows))
        self.inventory.return_value = ()
        step = self.desk.prepare("open whats app")["steps"][0]
        self.assertEqual(step["detail"], "https://web.whatsapp.com/")

    def test_only_exact_unique_local_entries_may_run(self):
        with self.assertRaisesRegex(ValueError, "Minecraft Launcher"):
            self.desk.prepare("Open Minecraf Launcher")
        self.inventory.return_value = self.rows + (("Minecraft Launcher", "start", "Two"),)
        with self.assertRaisesRegex(ValueError, "Several"):
            self.desk.prepare("Open Minecraft Launcher")
        with self.assertRaisesRegex(ValueError, "changed"):
            catalog.launch(("Other", "start", "other"))
        self.assertFalse(self.desk.pending)

    def test_reject_shell_arguments_and_uninstallers(self):
        data = [{"Name": "Example", "AppID": "Games.Title!Game"}]
        data += [{"Name": n, "AppID": "Demo"} for n in (
            "cmd", "PowerShell", "Uninstall Game", "a.exe", "A/B", "Reset PC", "Windows Terminal")]
        data += [{"Name": "Game", "AppID": i} for i in (
            "c:/a.exe", "demo --flag", "../app", "target&other", "demo|next", None)]
        self.assertEqual(list(catalog.entries(data)), [("Example", "start", "Games.Title!Game")])

    def test_steam_links_only_supply_numeric_ids(self):
        directory = self.root / "Microsoft/Windows/Start Menu/Programs/Steam"
        directory.mkdir(parents=True)
        for name, url in (("Racing", "steam://rungameid/1234"),
                          ("Other", "https://example.com"), ("Invalid", "steam://rungameid/12 --foo")):
            (directory / (name + ".url")).write_bytes(("URL=" + url + "\r\n").encode())
        with patch.dict(os.environ, {"APPDATA": str(self.root), "ProgramData": ""}):
            self.assertEqual(list(catalog.steam_games()), [("Racing", "steam", "1234")])

    def test_gmail_youtube_chain(self):
        with patch("computer.launch") as launch:
            plan = self.desk.prepare(
                "Open my G Mail and search for emails from Aman Nikhar then open You Tube and play rock and roll #1"
            )
            self.assertEqual(len(plan["steps"]), 2)
            launch.assert_not_called()
            self.desk.run(plan["token"])
            first, second = [c.args[1] for c in launch.call_args_list]
            self.assertEqual(first, "https://mail.google.com/mail/u/0/#search/from%3A%22Aman%20Nikhar%22")
            self.assertEqual(second, "https://www.youtube.com/results?search_query=rock+and+roll+%231")

    def test_search_modes(self):
        for phrase, tail in (
            ("Search Gmail for invoices & receipts", "invoices & receipts"),
            ("Find emails from a+b@example.com in Gmail", "from:a+b@example.com"),
            ("Open Gmail and find mail from Aman", "from:Aman"),
            ("Play C++ on YouTube", "C++"),
        ):
            item = self.desk.prepare(phrase)["steps"][0]
            self.assertTrue(unquote(item["detail"]).endswith(tail), item)
        self.assertEqual(self.desk.prepare("Open Gmail", route="chat"), {"chat": True})

    def test_code_requires_review_and_goes_to_new_text_file(self):
        editor = self.root / "Code.exe"
        def generate(model, messages, emit, stop):
            self.assertIn("reverse a list", messages[-1]["content"])
            emit("```python\nprint('demo')\n```")
            return {"truncated": False}

        with patch("computer.executable", return_value=editor), \
                patch("brain.installed", return_value=[self.app.store.config()["model"]]), \
                patch("brain.stream", side_effect=generate) as stream, \
                patch("subprocess.Popen") as launch:
            plan = self.desk.prepare("Open VS Code and write Python code to reverse a list")
            self.assertEqual(plan["steps"][0]["kind"], "code")
            stream.assert_not_called()
            launch.assert_not_called()
            self.desk.run(plan["token"])
            path, = self.docs.glob("*.txt")
            self.assertEqual(path.read_text(), "print('demo')\n")
            launch.assert_called_once_with([str(editor), "--new-window", str(path)], cwd=editor.parent)

    def test_stop_code_before_save(self):
        def interrupt(model, messages, emit, stop):
            self.desk.action("cancel", {"running": True})
            self.assertTrue(stop.is_set())
            raise brain.Cancelled()

        with patch("computer.executable"), \
                patch("brain.installed", return_value=[self.app.store.config()["model"]]), \
                patch("brain.stream", side_effect=interrupt), patch("subprocess.Popen") as launch:
            plan = self.desk.prepare("Open VS Code and draft a program to read a CSV")
            self.desk.run(plan["token"])
            launch.assert_not_called()
            self.assertFalse(list(self.docs.iterdir()))

    def test_unrelated_requests_stay_in_chat(self):
        for phrase in ("How to open Gmail and search for an email?", "Write a Python function",
                       "Explain how to open a game", "I want to know what WhatsApp is"):
            self.assertEqual(self.desk.prepare(phrase), {"chat": True})
