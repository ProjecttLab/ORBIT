"""Replay identical synthetic dictation prompts with one selected offline model."""
import argparse
import json
from pathlib import Path
import re
import statistics
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import voice

PHRASES = [
    "open WhatsApp",
    "open Brave",
    "open YouTube and play piano lessons",
    "open Gmail and search for emails from Aman",
    "open V S Code and write a python function to reverse a list",
    "remind me in twenty minutes to take a break",
    "explain the difference between a list and a tuple in Python",
    "How do I sort an array using merge sort",
]


def normalize(text):
    return re.sub("[^a-z0-9]", "", text.lower().replace("twenty", "20"))


def run(engine, model):
    elapsed = []
    exact = 0
    for text in PHRASES:
        for speaker in ("slt", "awb", "rms", "kal"):
            raw = subprocess.check_output([
                "ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                f"flite=text={text}:voice={speaker}", "-ar", "16000", "-ac", "1",
                "-f", "s16le", "-",
            ])
            audio = bytes(16000) + raw + bytes(96000)
            events = []
            session = voice.Session(engine, False, lambda *x: events.append(x), model)
            start = time.monotonic()
            for i in range(0, len(audio), 3200):
                if not session.block(audio[i : i + 3200]):
                    break
            elapsed.append(time.monotonic() - start)
            draft = next((x[1] for x in events if x[0] == "dictation"), "")
            exact += normalize(draft) == normalize(text)
            print(json.dumps(dict(speaker=speaker, prompt=text, draft=draft)), flush=True)
    print(json.dumps(dict(clips=len(elapsed), exact=exact, median_seconds=statistics.median(elapsed))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=["standard", "moonshine", "whisper"])
    parser.add_argument("--pack", type=Path, default=voice.PACK)
    parser.add_argument("--model-dir", type=Path)
    args = parser.parse_args()
    decoder = voice.Vosk(args.pack)
    model = None
    try:
        if args.model == "moonshine":
            model = voice.Moonshine(args.model_dir or voice.ENHANCED)
        elif args.model == "whisper":
            model = voice.Whisper(args.model_dir or voice.WHISPER)
        run(decoder, model)
    finally:
        decoder.close()
