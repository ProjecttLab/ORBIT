"""One model worker, with independently cancellable conversations."""

import threading
import time
from dataclasses import dataclass, field
from http.client import HTTPException

import brain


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

    def info(self):
        return dict(
            id=self.id,
            kind=self.kind,
            chat=self.chat,
            turn=self.turn,
            model=self.cfg["model"],
            status=self.status,
            text=self.text,
            elapsed=int(time.monotonic() - self.started) if self.started else 0,
        )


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

    def snapshot(self):
        with self.lock:
            return dict(
                revision=self.revision,
                jobs=[j.info() for j in self.items.values()],
                tool=self.tool_result,
            )

    def start(self, kind, chat=0, question=""):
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
                quick = brain.greeting(question)
                j.question = question
                j.chat, j.turn = self.store.begin(
                    chat, question, "quick" if quick else j.cfg["model"]
                )
                if quick:
                    self.store.finish(j.turn, quick, "done")
                    return dict(chat=j.chat, turn=j.turn, quick=True)
            self.items[j.id] = j
            if self.worker is None:
                self.worker = threading.Thread(target=self._run, daemon=True)
                self.worker.start()
            return dict(id=j.id, chat=j.chat, turn=j.turn)

    def _finish(self, j, state, error="", result=None):
        # Called under lock. A cancelled or deleted turn cannot be written again.
        if self.items.pop(j.id, None) is None:
            return
        self.revision += 1
        if j.turn:
            self.store.finish(j.turn, j.text, state, j.used, error)
        else:
            self.tool_result = dict(id=j.id, kind=j.kind, state=state, error=error)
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
            except Exception:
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
        if bench:
            messages = [dict(role="user", content=brain.BENCH)]
        else:
            messages, style, recall = self.store.context(j.chat, j.question, j.cfg)
            j.used = " · ".join(
                x
                for x in (
                    "Related chat" if recall else "",
                    "Style preference" if style else "",
                )
                if x
            )

        def emit(text):
            with self.lock:
                if not j.cancel.is_set():
                    j.text += text
                    j.status = "Generating"

        if not j.cancel.is_set():
            return brain.stream(model, messages, emit, j.cancel, bench)
