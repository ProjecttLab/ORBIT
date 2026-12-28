"""Offline decoder check run explicitly with the packaged Python and speech model."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(sys.executable).parent))
import voice


def exercise(engine, samples):
    events = []
    session = voice.Session(engine, True, lambda *item: events.append(item))

    def speak(file):
        audio = bytes(16000) + (samples / file).read_bytes() + bytes(64000)
        for i in range(0, len(audio), 3200):
            assert session.block(audio[i : i + 3200])

    speak("near-miss.pcm")
    assert events == [("armed",)], events
    speak("hey-orbit.pcm")
    assert events[-2:] == [("woke",), ("listen",)], events
    speak("calculator.pcm")
    assert events[-3:] == [("dictation", "open calculator"), ("idle",), ("armed",)], (
        events
    )
    events.clear()
    speak("combined.pcm")
    assert ("woke",) in events and ("dictation", "open calculator") in events, events
    assert events[-1] == ("armed",), events
    print(
        "Verified near miss, wake phrase, combined command and rearming using synthetic audio."
    )


def verify_approval(decoder, samples):
    for name in ("confirm", "cancel", "yesterday"):
        check = voice.Confirmation(decoder)
        pcm = bytes(16000) + (samples / (name + ".pcm")).read_bytes() + bytes(96000)
        for i in range(0, len(pcm), 3200):
            answer = check.block(pcm[i : i + 3200])
            if answer:
                break
        assert answer and (answer == "approve") == (name == "confirm"), (name, answer)
    print("Verified spoken confirmation, cancellation and a near miss.")


def check_whisper(model, samples):
    phrase = model((samples / "lesson.pcm").read_bytes()).lower()
    assert "python" in phrase and "list" in phrase, phrase
    assert not model(bytes(32000))
    print("Verified packaged offline Whisper with speech and silence.", phrase)


if __name__ == "__main__" and "--whisper" in sys.argv:
    check_whisper(voice.Whisper(), Path(__file__).parent / "speech")
elif __name__ == "__main__":
    decoder = voice.Vosk()
    try:
        samples = Path(__file__).parent / "speech"
        exercise(decoder, samples)
        verify_approval(decoder, samples)
        neural = voice.Moonshine()
        events = []
        session = voice.Session(decoder, False, lambda *x: events.append(x), neural)
        pcm = bytes(16000) + (samples / "lesson.pcm").read_bytes() + bytes(96000)
        for i in range(0, len(pcm), 3200):
            if not session.block(pcm[i : i + 3200]):
                break
        assert any(x[0] == "partial" for x in events), events
        assert ("refining",) in events, events
        assert any(
            x[0] == "dictation" and "python" in x[1].lower() and "list" in x[1].lower()
            for x in events
        ), events
        assert any(x[0] == "alternate" for x in events), events
        print("Verified enhanced offline model and transcript comparison", events[-3:])
    finally:
        decoder.close()
