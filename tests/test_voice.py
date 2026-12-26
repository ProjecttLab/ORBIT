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
