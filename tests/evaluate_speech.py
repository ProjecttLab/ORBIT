"""Compare first and final drafts on synthetic English. Requires FFmpeg with Flite."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import voice

QUESTIONS = (
    "Tomorrow I want to study for two hours",
    "What is the capital of Australia",
    "Write an email to my professor asking for an extension",
    "Where did I save my project files",
    "Can you show me an example of a function",
)


def words(text):
    return re.findall(r"[a-z']+", text.lower())


class Comparison(voice.Session):
    first = ""

    def finish(self):
        self.first = voice.draft(" ".join(self.segments))
        super().finish()


def score(engine, refine):
    before = after = total = 0
    for prompt in QUESTIONS:
        for speaker in ("slt", "awb", "rms", "kal"):
            raw = subprocess.check_output(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    f"flite=text='{prompt}':voice={speaker}",
                    "-ar",
                    "16000",
                    "-ac",
                    "1",
                    "-f",
                    "s16le",
                    "-",
                ]
            )
            events = []
            session = Comparison(
                engine, False, lambda *x, items=events: items.append(x), refine
            )
            data = bytes(16000) + raw + bytes(96000)
            for i in range(0, len(data), 3200):
                if not session.block(data[i : i + 3200]):
                    break
            final = next((m[1] for m in events if m[0] == "dictation"), "")
            before += words(prompt) == words(session.first)
            after += words(prompt) == words(final)
            total += 1
            print(
                json.dumps(
                    {
                        "voice": speaker,
                        "question": prompt,
                        "first": session.first,
                        "final": final,
                    }
                ),
                flush=True,
            )
    print(json.dumps({"clips": total, "first_exact": before, "final_exact": after}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, default=voice.PACK)
    parser.add_argument("--enhanced", type=Path, default=voice.ENHANCED)
    args = parser.parse_args()
    decoder = voice.Vosk(args.pack)
    try:
        score(decoder, voice.Moonshine(args.enhanced))
    finally:
        decoder.close()
