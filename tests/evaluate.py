"""Run text cases against a real local model in an isolated ORBIT profile. Prints JSONL."""

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import brain
from app import VERSION, Orbit
from store import MODELS


def run(args):
    cases = json.loads(args.cases.read_text(encoding="utf-8"))
    if args.model not in (brain.installed() or []):
        raise SystemExit("Start Ollama with the chosen local model installed.")
    for i in args.only or range(1, len(cases) + 1):
        case = cases[i - 1]
        with tempfile.TemporaryDirectory() as tmp:
            app = Orbit(Path(tmp))
            app.store.save(model=args.model, auto="0", recall="0")
            chat = 0
            for j, prompt in enumerate(case["messages"], 1):
                start = time.monotonic()
                job = app.action(
                    "start",
                    {"kind": "ask", "id": chat, "message": prompt, "mode": args.mode},
                )
                chat = job["chat"]
                first = None
                phases = []
                while running := app.jobs.snapshot()["jobs"]:
                    item = running[0]
                    if item["status"] not in phases:
                        phases.append(item["status"])
                    if item["text"] and first is None:
                        first = time.monotonic() - start
                    if time.monotonic() - start >= args.timeout:
                        app.jobs.stop(job["id"])
                        break
                    time.sleep(0.05)
                elapsed = time.monotonic() - start
                turn = app.store.turns(chat)[-1]
                print(
                    json.dumps(
                        {
                            "version": VERSION,
                            "model": args.model,
                            "answered_by": turn["model"],
                            "mode": args.mode,
                            "case": i,
                            "title": case["title"],
                            "turn": j,
                            "question": prompt,
                            "answer": turn["answer"] if turn["state"] == "done" else "",
                            "omitted_partial": bool(turn["answer"])
                            and turn["state"] != "done",
                            "state": turn["state"],
                            "error": turn["error"],
                            "phases": phases,
                            "first": round(first if first is not None else elapsed, 2)
                            if turn["answer"]
                            else None,
                            "elapsed": round(elapsed, 2),
                        }
                    ),
                    flush=True,
                )
            app.jobs.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model", choices=MODELS, default=MODELS[0])
    p.add_argument("--mode", choices=["auto", "quick", "deep"], default="auto")
    p.add_argument(
        "--cases", type=Path, default=Path(__file__).with_name("text_cases.json")
    )
    p.add_argument("--only", nargs="+", type=int)
    p.add_argument("--timeout", type=float, default=240)
    run(p.parse_args())
