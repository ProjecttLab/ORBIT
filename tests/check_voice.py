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
    print(
        "Verified near miss, wake phrase, command and rearming using synthetic audio."
    )


if __name__ == "__main__":
    decoder = voice.Vosk()
    try:
        exercise(decoder, Path(__file__).parent / "speech")
    finally:
        decoder.close()
