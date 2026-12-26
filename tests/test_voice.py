import ctypes
import hashlib
import io
import queue
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import voice


class FakeDecoder:
    wake, dictation, short = "wake", "dictation", "short"

    def __init__(self):
        self.next = False, ""
        self.resets = []

    def reset(self, rec):
        self.resets.append(rec)

    def decode(self, rec, audio):
        return self.next

    def process(self, *args):
        return 1

    def final(self, rec):
        return b'{"text":""}'


class VoiceTests(unittest.TestCase):
    def setUp(self):
        self.engine = FakeDecoder()
        self.events = []
        self.emit = lambda *event: self.events.append(event)
        self.session = voice.Session(self.engine, True, self.emit)

    def test_require_complete_phrase(self):
        for word in [
            "orbit",
            "hey robert",
            "hey orbit [unk]",
            "the earth is in orbit",
            "hello",
        ]:
            self.engine.next = True, word
            self.assertTrue(self.session.block(b""))
        self.engine.next = False, "hey orbit"
        self.session.block(b"")
        self.session.block(b"")
        self.assertEqual(self.events, [("armed",)])

    def test_wake_draft_rearm(self):
        for phrase in ("hey orbit", "okay orbit", "hi orbit"):
            self.engine.next = True, phrase
            self.session.block(b"")
            self.assertEqual(self.events[-2:], [("woke",), ("listen",)])
            self.engine.next = True, "remind me in twenty five minutes to stretch"
            self.assertTrue(self.session.block(b""))
            self.assertEqual(
                self.events[-3:],
                [
                    ("dictation", "remind me in 25 minutes to stretch"),
                    ("idle",),
                    ("armed",),
                ],
            )

    def test_silence_and_manual(self):
        self.session.switch("dictate")
        for _ in range(90):
            self.session.block(b"")
        self.assertEqual(self.events[-1], ("armed",))
        self.assertFalse(any(x[0] == "dictation" for x in self.events))
        single = voice.Session(self.engine, False, self.emit)
        self.engine.next = True, "my draft"
        self.assertFalse(single.block(b"test"))
        self.assertEqual(self.events[-1], ("idle",))

    def test_combined_command_needs_aligned_audio(self):
        self.engine.next = True, "hey orbit open calculator"
        self.engine.tail_bytes = 3210
        self.session.block(bytes(3200))
        self.assertEqual(self.events, [("armed",)])
        self.session.block(bytes(3200))
        self.assertIn(("dictation", "open calculator"), self.events)
        self.assertEqual(self.events[-1], ("armed",))
        self.assertFalse(self.session.recent)

    def test_live_revision_and_pause(self):
        self.session.switch("dictate")
        for result in [
            (False, "explain pie"),
            (False, "explain python"),
            (True, "explain python loops"),
        ]:
            self.engine.next = result
            self.session.block(b"test")
        self.assertFalse(any(m[0] == "dictation" for m in self.events))
        self.engine.next = False, ""
        for _ in range(5):
            self.session.block(b"test")
        self.engine.next = True, "with an example"
        self.session.block(b"test")
        self.engine.next = False, ""
        for _ in range(9):
            self.session.block(b"test")
        self.assertIn(("partial", "explain python"), self.events)
        self.assertEqual(
            self.events[-3], ("dictation", "explain python loops with an example")
        )

    def test_minute_limit(self):
        self.session.switch("dictate")
        self.engine.next = False, "a long question"
        for _ in range(600):
            self.session.block(b"x")
        self.assertEqual(self.events.count(("partial", "a long question")), 1)
        self.assertEqual(self.events[-3], ("dictation", "a long question"))

    def test_command_spelling(self):
        self.assertEqual(
            voice.draft("open v s code then open git hub"),
            "open VS Code then open GitHub",
        )
        self.assertEqual(
            voice.draft("write about a note pad"), "write about a note pad"
        )

    def test_two_pass_private_review(self):
        clips = []

        def refine(audio):
            clips.append(audio)
            return "Explain what recursion means."

        session = voice.Session(self.engine, True, self.emit, refine)
        self.engine.next = True, "hey orbit"
        session.block(b"private before wake")
        self.engine.next = True, "explain what reduction means"
        session.block(b"only this")
        self.assertEqual(clips, [b"only this"])
        self.assertIn(("alternate", "explain what reduction means"), self.events)
        self.assertEqual(
            self.events[-3:],
            [("dictation", "Explain what recursion means."), ("idle",), ("armed",)],
        )
        self.assertFalse(session.clips or session.audio)

    def test_failed_refinement_keeps_first_draft(self):
        def fail(audio):
            raise RuntimeError("failed")

        self.engine.next = True, "what is a compiler"
        for refine in (
            fail,
            lambda _: "",
            lambda _: "a " * 25,
            lambda _: "sure sure sure sure sure",
        ):
            self.events.clear()
            session = voice.Session(self.engine, False, self.emit, refine)
            self.assertFalse(session.block(bytes(3200)))
            self.assertEqual(self.events[-2], ("dictation", "what is a compiler"))
            self.assertNotIn("alternate", [event[0] for event in self.events])

    def test_skip_neural_on_silence_and_known_shortcuts(self):
        decoder = voice.Moonshine.__new__(voice.Moonshine)
        self.assertEqual(decoder(bytes(32000)), "")
        self.assertEqual(decoder(b"\x00\x40" * 16 * voice.RATE), "")
        self.engine.next = True, "open calculator"
        session = voice.Session(
            self.engine, False, self.emit, lambda _: self.fail("shortcut")
        )
        self.assertFalse(session.block(bytes(3200)))
        self.assertNotIn(("refining",), self.events)

    def test_protect_numbers_negation_and_conflicts(self):
        for first, other in [
            ("remind me in 15 minutes", "Remind me in 50 minutes."),
            ("do not send", "Do send"),
            ("don't close the window", "Close the window."),
        ]:
            self.assertTrue(voice.protect_original(first, other, 0.1))
        self.assertTrue(
            voice.protect_original(
                "meet me at the library", "We have an early train.", 0.98
            )
        )
        self.assertFalse(
            voice.protect_original(
                "tell me about python", "Tell me about Python.", 0.98
            )
        )

    def test_guard_preserves_both_choices(self):
        self.engine.next = True, "remind me in 15 minutes"
        session = voice.Session(
            self.engine, False, self.emit, lambda _: "Remind me in 50 minutes."
        )
        session.block(bytes(3200))
        self.assertEqual(
            self.events[-3:],
            [
                ("alternate", "Remind me in 50 minutes."),
                ("dictation", "remind me in 15 minutes"),
                ("idle",),
            ],
        )

    def test_refined_duration_and_spelling(self):
        self.assertEqual(
            voice.draft("Remind me in Twenty Five minutes."), "Remind me in 25 minutes."
        )
        self.assertEqual(voice.draft("Open Git Hub."), "Open GitHub.")

    def test_missing_enhanced_archive_contents(self):
        def archive(url, sha, path, prev, limit):
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("sherpa_onnx/../../outside", "invalid")
            return path.stat().st_size

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("voice.BASE", Path(tmp)),
            patch("voice.ENHANCED", Path(tmp) / "test"),
            patch("voice.install"),
            patch("voice.download", side_effect=archive),
        ):
            with self.assertRaisesRegex(ValueError, "Unexpected path"):
                voice.install_enhanced()
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_no_old_draft(self):
        self.session.switch("dictate")
        self.session.block(b"discard me")
        self.session.switch("wake")
        self.assertFalse(self.session.recent)
        self.assertIn("dictation", self.engine.resets)
        self.assertNotIn("discard me", str(self.events))

    def test_durations_and_plain_chat(self):
        self.assertEqual(
            voice.draft("start a timer for five minutes"), "start a timer for 5 minutes"
        )
        self.assertEqual(
            voice.draft("why do we need five minutes"), "why do we need five minutes"
        )

    def test_audio_layout_and_meter(self):
        self.assertEqual(ctypes.sizeof(voice.Format), 18)
        self.assertEqual(ctypes.sizeof(voice.Header), 48)
        self.assertEqual(voice.level(bytes(3200)), 0)
        self.assertEqual(voice.level(b"\x00\x80" * 10), 100)

    def test_disconnect_quits(self):
        control = queue.Queue()
        with patch("sys.stdin", io.StringIO("dictate\n")):
            voice.commands(control)
        self.assertEqual(
            (control.get_nowait(), control.get_nowait()), ("dictate", "quit")
        )

    def test_pack_integrity(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("urllib.request.urlopen") as url,
        ):
            response = io.BytesIO(b"wrong")
            response.geturl = lambda: "https://example.test"
            url.return_value = response
            with self.assertRaisesRegex(ValueError, "checksum"):
                voice.download(
                    "https://example.test",
                    hashlib.sha256(b"correct").hexdigest(),
                    Path(tmp) / "part",
                    0,
                )

    def test_pack_setup(self):
        def archive(url, sha, dest, prev):
            with zipfile.ZipFile(dest, "w") as z:
                if url.endswith(".whl"):
                    for name in voice.LIBS:
                        z.writestr("vosk/" + name, b"fixture")
                    z.writestr("vosk/__init__.py", b"excluded")
                else:
                    z.writestr(voice.MODEL + "/am/final.mdl", b"fixture")
            return dest.stat().st_size

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("voice.BASE", Path(tmp)),
            patch("voice.PACK", Path(tmp) / "test"),
            patch("voice.download", side_effect=archive) as get,
        ):
            voice.install()
            voice.install()
            self.assertEqual(get.call_count, 2)
            self.assertFalse((voice.PACK / "vosk" / "__init__.py").exists())
            self.assertTrue((voice.PACK / "ready").is_file())

    def test_mic_error(self):
        with (
            patch("voice.Microphone", side_effect=OSError()),
            patch("voice.send") as send,
            patch("voice.threading.Thread"),
        ):
            self.assertEqual(voice.run("meter"), 1)
            send.assert_called_once_with("micError")
