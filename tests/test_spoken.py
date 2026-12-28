"""No real programs, account logins or microphones needed."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app import Orbit
import computer
import voice


class SpokenActions(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.root = Path(home.name)
        self.app = Orbit(self.root)
        self.addCleanup(self.app.jobs.close)
        self.row = ("WhatsApp", "start", "Example.WhatsApp!App")
        apps = patch("catalog.installed", return_value=(self.row,))
        self.apps = apps.start()
        self.addCleanup(apps.stop)

    def plan(self, text):
        return self.app.action("assistant-voice-plan", {"text": text})

    def confirm(self, offer):
        return self.app.action("assistant-voice-run", offer)

    def test_single_use_only_after_approval(self):
        with patch("computer.launch") as run:
            offer = self.plan("Open Brave browser.")
            self.assertEqual(offer["target"], "Brave")
            run.assert_not_called()
            offer["target"] = "Word"
            self.assertTrue(self.confirm(offer)["sent"])
            run.assert_called_once_with("app", "brave")
            with self.assertRaises(ValueError):
                self.confirm(offer)

    def test_whatsapp_desktop_vs_web_is_announced(self):
        with patch("catalog.launch") as local, patch("computer.launch") as web:
            for cmd in ("hey WhatsApp", "open what's app", "orbin WhatsApp app"):
                plan = self.plan(cmd)
                self.assertEqual(plan["target"], "WhatsApp")
                self.confirm(plan)
                local.assert_called_with(self.row)
            self.apps.return_value = ()
            plan = self.plan("open WhatsApp")
            self.assertEqual(plan["target"], "WhatsApp Web")
            web.assert_not_called()
            self.confirm(plan)
            web.assert_called_once_with("web", "https://web.whatsapp.com/")

    def test_cancel_misheard_word_and_expiry(self):
        with patch("computer.launch") as run:
            word = self.plan("open word")
            self.assertEqual(word["target"], "Microsoft Word")
            self.app.action("assistant-voice-drop", word)
            with self.assertRaises(ValueError):
                self.confirm(word)
            old = self.plan("open brave")
            newer = self.plan("open youtube")
            with self.assertRaises(ValueError):
                self.confirm(old)
            with patch("assistant.time.monotonic", return_value=10**12):
                with self.assertRaises(ValueError):
                    self.confirm(newer)
            run.assert_not_called()

    def test_manual_only(self):
        for text in ("open example.org", "write a note", "open Brave then open Word",
                     "open powershell", "do not open WhatsApp", "open Gmail and find mail from Aman",
                     "open VS Code and write some code", "open downloads", "yes confirm", "open file:///c"):
            self.assertEqual(self.plan(text), {}, text)
        manual = self.app.action("prepare", {"message": "open Brave"})
        with self.assertRaises(ValueError):
            self.confirm(manual)

    def test_confirm_requires_agreement_and_confidence(self):
        for text in ("no", "yesterday", "yes don't", "yes cancel", "no yes", "maybe", ""):
            self.assertNotEqual(voice.decision(text, "yes", 1, 1), "approve")
        self.assertEqual(voice.decision("yes", "yes", 0.77, 1), "unclear")
        self.assertEqual(voice.decision("yes confirm", "yes confirm", 0.91, 1), "approve")
        self.assertEqual(voice.decision("yes confirm", "cancel", 1, 1), "cancel")

    def test_brave_standard_user_install(self):
        path = self.root / "BraveSoftware/Brave-Browser/Application/brave.exe"
        path.parent.mkdir(parents=True)
        path.touch()
        with patch.dict(os.environ, {"LOCALAPPDATA": str(self.root)}, clear=True):
            self.assertEqual(computer.executable("brave"), path)

    def test_scoped_corrections(self):
        self.assertEqual(voice.rescore("open what sap", "open what sap"), "open WhatsApp")
        self.assertEqual(voice.rescore("oh than brave", "open brave"), "open brave")
        for text in ("open word", "open chrome", "don't open brave", "not brave", "brave story"):
            self.assertEqual(voice.rescore(text, "open brave"), text)

    def test_silence_stops_confirmation(self):
        class Quiet:
            dictation = 1
            approval = 2
            def reset(self, rec):
                pass
            def decode(self, rec, data):
                return False, ""
        check = voice.Confirmation(Quiet())
        for _ in range(79):
            self.assertIsNone(check.block(bytes(3200)))
        self.assertEqual(check.block(bytes(3200)), "timeout")
