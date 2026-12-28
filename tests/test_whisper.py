"""Private name corrections, model switching and failure recovery."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import voice
from app import Orbit
from spellings import Spellings


class VocabularyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.words = Spellings(Path(tmp.name) / "Speech")

    def test_save_remove_and_reopen(self):
        app = Orbit(self.words.path.parent.parent)
        self.addCleanup(app.jobs.close)
        self.assertEqual(app.action("assistant-spellings", {}), {})
        app.action("assistant-save-spelling", {"heard": "Ammon", "use": "Aman"})
        self.assertEqual(self.words.apply("Email from AMMON."), "Email from Aman.")
        self.assertEqual(app.action("assistant-forget-spelling", {"heard": "ammon"}), {})
        self.assertEqual(self.words.apply("Email from Ammon."), "Email from Ammon.")

    def test_whole_words_longest_match_and_no_recursion(self):
        self.words.change("braves", "Brave")
        self.words.change("brave", "Brave Browser")
        self.words.change("brave browser", "Brave")
        self.assertEqual(self.words.apply("Open braves"), "Open Brave")
        self.assertEqual(self.words.apply("Open brave browser"), "Open Brave")
        self.assertEqual(self.words.apply("unbrave bravery"), "unbrave bravery")

    def test_controls_cannot_be_reassigned(self):
        for phrase in ("not", "don't", "no", "hey orbit", "cancel", "yes confirm",
                       "open brave", "a 7", "never", "one", "next\x00word"):
            with self.assertRaises(ValueError, msg=phrase):
                self.words.change(phrase, "Windows")
            with self.assertRaises(ValueError, msg=phrase):
                self.words.change("Aman", phrase)

    def test_bad_file_never_breaks_dictation(self):
        self.words.change("braves", "Brave")
        self.words.path.write_text("{")
        self.assertEqual(self.words.apply("open braves"), "open braves")

    def test_saved_spelling_keeps_the_uncorrected_alternate(self):
        self.words.change("Ammon", "Aman")
        events = []
        engine = unittest.mock.Mock()
        session = voice.Session(engine, False, lambda *msg: events.append(msg), spellings=self.words)
        session.segments = ["Find emails from Ammon"]
        session.finish()
        self.assertEqual(events[-2:], [("alternate", "Find emails from Ammon"),
                                       ("dictation", "Find emails from Aman")])

    def test_whisper_is_opt_in_and_load_failure_falls_back(self):
        for whisper in (True, False):
            with (
                patch("voice.Whisper", side_effect=ImportError()) as load,
                patch("voice.Vosk", side_effect=ValueError()),
                patch("voice.send") as send,
                patch("voice.threading.Thread"),
            ):
                self.assertEqual(voice.run("wake", whisper=whisper), 1)
                self.assertEqual(load.call_count, int(whisper))
                self.assertEqual(unittest.mock.call("fallback") in send.call_args_list, whisper)

    def test_wake_hint_needs_independent_agreement(self):
        for words, expected in [("in brave", "open brave"), ("open word", "open word"),
                                ("not brave", "not brave")]:
            engine = unittest.mock.Mock()
            engine.tail_bytes = 3200
            engine.decode.side_effect = [(True, "hey orbit open brave"), (True, words)]
            engine.final.return_value = b'{"text":"open brave"}'
            events = []
            session = voice.Session(engine, True, lambda *event: events.append(event))
            session.block(bytes(3200))
            self.assertIn(("dictation", expected), events)
            self.assertEqual(session.launch_hint, "")

    def test_dont_decode_silence_or_overlong_clip(self):
        recognizer = voice.Whisper.__new__(voice.Whisper)
        self.assertEqual(recognizer(bytes(32000)), "")
        self.assertEqual(recognizer(b"\x00\x40" * (16 * voice.RATE)), "")

    def test_truncated_download_preserves_other_pack(self):
        folder = self.words.path.parent
        folder.mkdir()
        original = folder / "moonshine"
        original.mkdir()
        (original / "ready").write_text("1")
        with (patch("voice.BASE", folder), patch("voice.WHISPER", folder / "new"),
              patch("voice.ENHANCED", original), patch("voice.install"),
              patch("voice.send"), patch("voice.download", side_effect=ValueError("bad"))):
            with self.assertRaises(ValueError):
                voice.install_enhanced(whisper=True)
            self.assertEqual(list(folder.iterdir()), [original])
