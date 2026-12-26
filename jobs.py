"""One model worker, with independently cancellable conversations."""

import threading
import time
from dataclasses import dataclass, field
from http.client import HTTPException

import answers
import brain
import ordering
import precision
import study


@dataclass
class Job:
    id: int
    kind: str
    cfg: dict
    chat: int = 0
    turn: int = 0
    question: str = ""
    cancel: brain.Cancellation = field(default_factory=brain.Cancellation)
    status: str = "Queued"
    started: float = 0
    text: str = ""
    used: str = ""
    deep: bool = False
    output: str = ""
    spec: dict | None = None
    plan: dict | None = None

    def info(self):
        return {
            "id": self.id,
            "kind": self.kind,
            "chat": self.chat,
            "turn": self.turn,
            "model": self.cfg["model"],
            "status": self.status,
            "text": self.text,
            "elapsed": int(time.monotonic() - self.started) if self.started else 0,
        }


class Jobs:
    def __init__(self, store):
        self.store = store
        self.lock = threading.RLock()
        self.items = {}
        self.serial = 0
        self.worker = None
        self.installing = False
        self.tool_result = None
        self.revision = 0
        self.warming = None
        self.last_warm = {}

    def warm(self):
        """Preload an installed local model when typing, never at sign-in."""
        with self.lock:
            if self.installing or self.items or self.warming:
                return
            model = self.store.config()["model"]
            now = time.monotonic()
            if now - self.last_warm.get(model, -300) < 240:
                return
            self.last_warm[model] = now
            self.warming = brain.Cancellation()
            threading.Thread(
                target=self._warm, args=(model, self.warming), daemon=True
            ).start()

    def _warm(self, model, stop):
        try:
            if not stop.is_set() and model in (brain.installed() or ()):
                payload = {
                    "model": model,
                    "stream": False,
                    "keep_alive": "5m",
                    "options": {"num_ctx": 4096},
                }
                with brain.request("generate", payload, stop) as response:
                    response.read(100000)
        except (OSError, HTTPException, ValueError, brain.Cancelled):
            # Actual requests have their own actionable model diagnostics.
            pass
        finally:
            with self.lock:
                self.warming = None

    def snapshot(self):
        with self.lock:
            return {
                "revision": self.revision,
                "jobs": [j.info() for j in self.items.values()],
                "tool": self.tool_result,
            }

    def start(self, kind, chat=0, question="", mode="auto", plan=None):
        with self.lock:
            if self.installing:
                raise ValueError("ORBIT is restarting for an update.")
            if kind not in ("ask", "benchmark", "pull"):
                raise ValueError("Unknown task.")
            if (
                kind == "ask"
                and chat
                and any(j.chat == chat for j in self.items.values())
            ):
                raise ValueError(
                    "Stop this reply before sending another message in this chat."
                )
            if kind != "ask" and any(j.kind != "ask" for j in self.items.values()):
                raise ValueError("A benchmark or download is already scheduled.")
            self.serial += 1
            self.revision += 1
            j = Job(self.serial, kind, self.store.config())
            if kind == "ask":
                if mode not in study.MODES:
                    raise ValueError("Choose Auto, Quick or Deep study.")
                if plan is not None:
                    if not isinstance(plan, dict) or set(plan) != {
                        "topic",
                        "level",
                        "days",
                        "minutes",
                    }:
                        raise ValueError("Choose a topic, level, days and study time.")
                    j.spec = study.options(**plan)
                elif mode == "auto":
                    j.spec = study.detect(question)
                if j.spec:
                    j.plan = study.guided(j.spec)
                else:
                    j.output = precision.contract(question)
                j.deep = not j.spec and (
                    mode == "deep"
                    or (
                        mode == "auto"
                        and not j.output
                        and not precision.SHORT.search(question)
                        and study.is_question(question)
                    )
                )
                quick = (
                    None
                    if j.spec
                    else brain.greeting(question, j.cfg.get("display_name", ""))
                )
                tag = "quick"
                if not j.spec and not quick:
                    quick = precision.calculate(question)
                    tag = "calculator"
                    if not quick:
                        quick = ordering.solve(question)
                        tag = "solver"
                    if not quick and (direct := answers.local(question, mode)):
                        tag, quick = direct
                if j.output in ("json", "row"):
                    j.deep = False
                j.question = question
                reference = None
                if not (
                    j.spec
                    or quick
                    or j.output
                    or precision.ONLY_SOURCE.search(question)
                ):
                    reference = "\n\n".join(study.checks(question)) or None
                j.chat, j.turn = self.store.begin(
                    chat,
                    question,
                    "guided" if j.plan else tag if quick else j.cfg["model"],
                    reference=reference,
                )
                if quick or j.plan:
                    self.store.finish(
                        j.turn, quick or study.plain(j.plan), "done", plan=j.plan
                    )
                    return {"chat": j.chat, "turn": j.turn, "quick": True}
            self.items[j.id] = j
            if self.worker is None:
                self.worker = threading.Thread(target=self._run, daemon=True)
                self.worker.start()
            return {"id": j.id, "chat": j.chat, "turn": j.turn}

    def _finish(self, j, state, error="", result=None):
        # Called under lock. A cancelled or deleted turn cannot be written again.
        if self.items.pop(j.id, None) is None:
            return
        self.revision += 1
        if j.turn:
            self.store.finish(
                j.turn,
                j.text if not (j.spec or j.output) or state == "done" else "",
                state,
                j.used,
                error,
                plan=j.plan,
            )
        else:
            self.tool_result = {
                "id": j.id,
                "kind": j.kind,
                "state": state,
                "error": error,
            }
            if result and j.kind == "benchmark":
                with self.store.db() as db:
                    db.execute(
                        "INSERT INTO results(model,first,speed,elapsed,tokens) VALUES(?,?,?,?,?)",
                        (
                            j.cfg["model"],
                            result["first"],
                            result["speed"],
                            result["elapsed"],
                            result["tokens"],
                        ),
                    )

    def stop(self, job_id):
        with self.lock:
            j = self.items.get(job_id)
            if j:
                if self.warming:
                    self.warming.cancel()
                j.cancel.cancel()
                self._finish(j, "stopped")
            return self.snapshot()

    def delete(self, chat):
        if chat <= 0:
            raise ValueError("Choose a chat.")
        with self.lock:
            for j in list(self.items.values()):
                if j.chat == chat:
                    self.stop(j.id)
            with self.store.db() as db:
                db.execute("DELETE FROM chats WHERE id=?", (chat,))
            self.revision += 1

    def close(self):
        with self.lock:
            if self.warming:
                self.warming.cancel()
            for key in list(self.items):
                self.stop(key)

    def _run(self):
        while True:
            with self.lock:
                if not self.items:
                    self.worker = None
                    return
                j = next(iter(self.items.values()))
                j.started = time.monotonic()
                j.status = (
                    "Connecting to Ollama"
                    if j.kind == "pull"
                    else "Waiting for the model"
                )
            result, error = None, ""
            try:
                result = self._generate(j)
            except brain.Cancelled:
                pass
            except TimeoutError:
                error = "Ollama stopped responding. Retry or switch to Qwen3 1.7B."
            except (OSError, HTTPException):
                error = "Can't reach Ollama. Open Ollama, check Model setup and retry."
            except ValueError as e:
                error = str(e)[:250]
            except Exception:  # noqa: BLE001 - isolate a failed request from queued chats
                error = "The local task failed. Check Model setup and retry."
            with self.lock:
                state = (
                    "interrupted"
                    if error
                    else "limited"
                    if result and result["truncated"]
                    else "done"
                )
                self._finish(j, state, error, result)

    def _generate(self, j):
        model = j.cfg["model"]
        if j.kind == "pull":

            def report(progress):
                with self.lock:
                    j.status = progress

            return brain.pull(model, report, j.cancel)
        bench = j.kind == "benchmark"

        def phase(status):
            with self.lock:
                j.status = status

        if j.spec:
            messages, schema = study.outline(j.spec, j.question)
            count = schema["minItems"]
            pieces = []
            phase("Designing your roadmap")

            def collect(text):
                pieces.append(text)
                n = "".join(pieces).count('"title"')
                if n:
                    phase(f"Building stage {min(n, count)} of {count}")

            result = brain.stream(model, messages, collect, j.cancel, schema=schema)
            if result and not j.cancel.is_set():
                j.plan = study.parse(j.spec, "".join(pieces), count)
                j.text = study.plain(j.plan)
                result["truncated"] = False
            return result

        if bench:
            messages = [{"role": "user", "content": brain.BENCH}]
        else:
            messages, style, recall = self.store.context(
                j.chat, j.question, j.cfg, tutor=j.deep
            )
            j.used = " · ".join(
                x
                for x in (
                    "Deep study" if j.deep else "",
                    "Source only" if precision.ONLY_SOURCE.search(j.question) else "",
                    "Related chat" if recall else "",
                    "Style preference" if style else "",
                )
                if x
            )

        if (
            not (bench or j.output or j.deep)
            and model == "qwen3:4b"
            and precision.SHORT.search(j.question)
        ):
            # 4B can stream a long planning preface even with direct mode set.
            # A bounded answer field gives short requests a strict output path.
            j.output = "short"
            messages[0]["content"] += (
                "\nRespond in a JSON object with a single field answer. Put only the final answer in that string. No analysis or preamble."
            )
        if j.output:
            chunks = []
            phase(
                {
                    "json": "Preparing JSON",
                    "row": "Filling columns",
                    "short": "Preparing short answer",
                    "number": "Calculating",
                }[j.output]
            )
            result = brain.stream(
                model,
                messages,
                chunks.append,
                j.cancel,
                deep=j.deep,
                schema=precision.schema(j.output, j.question),
                compact=j.output == "short",
                phase=phase,
            )
            if result and not j.cancel.is_set() and not result["truncated"]:
                j.text = precision.formatted(
                    j.output, "".join(chunks), j.question, reversed(messages[:-1])
                )
                if j.output == "json":
                    j.used = (j.used + " · " if j.used else "") + "JSON syntax checked"
            return result

        def emit(text):
            with self.lock:
                if not j.cancel.is_set():
                    j.text += text
                    j.status = "Generating"

        if not j.cancel.is_set():
            if j.deep:
                phase("Starting deep study")
                return brain.stream(
                    model, messages, emit, j.cancel, deep=True, phase=phase
                )
            return brain.stream(model, messages, emit, j.cancel, bench)
