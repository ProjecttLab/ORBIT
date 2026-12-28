"""Typed, local actions. The client can confirm a server-held plan, never send executable steps."""

import json
import os
import re
import secrets
import sqlite3
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote_plus

import brain
import catalog
import commands as phrases
import computer
import deskfiles
import schedule

ALIASES = {
    "visual studio code": "vs code",
    "vscode": "vs code",
    "code": "vs code",
    "code editor": "vs code",
    "text editor": "notepad",
    "browser": "edge",
    "google chrome": "chrome",
    "brave browser": "brave",
    "the brave browser": "brave",
    "microsoft edge": "edge",
    "explorer": "file explorer",
    "calc": "calculator",
    "wifi": "wi-fi",
    "windows settings": "settings",
    "ms word": "word",
    "microsoft word": "word",
    "my computer": "file explorer",
    "this pc": "file explorer",
    "you tube": "youtube",
    "whats app": "whatsapp",
    "g mail": "gmail",
    "git hub": "github",
}
SOUND = {
    "increase volume": "volume up",
    "raise the volume": "volume up",
    "turn up the volume": "volume up",
    "decrease volume": "volume down",
    "lower the volume": "volume down",
    "turn down the volume": "volume down",
    "mute toggle": "toggle mute",
    "play pause": "play or pause",
    "pause music": "play or pause",
    "play music": "play or pause",
}
HELP = "Try the app or game name shown in Windows Start, “Search Gmail for invoices” or “Open VS Code and write a Python calculator”. Use Plan with AI for other wording."
LOCATION = r"(?:\s+(?:on|in|under|to) (?:the |my )?(desktop|downloads|documents|pictures)(?: folder)?)$"
SPLIT = r"(?:;\s*|\n+|,?\s+(?:and then|then|and)\s+)(?=(?:please )?(?:open|launch|bring up|give me|alert me|search|look up|research|remind|create|make|save|organise|organize|find|take|show|set|explain|ask|start|volume|check|tell me|teach|system status|toggle mute|play or pause|play .+? (?:in|on) you ?tube|draft in vs code|next track|previous track|battery status|undo)\b)"


@dataclass(frozen=True)
class Step:
    kind: str
    title: str
    detail: str = ""
    value: object = None

    def public(self):
        return {"kind": self.kind, "title": self.title, "detail": self.detail}


def clean(text):
    return re.sub(
        r"^(?:(?:hey |hi )?orbit[, ]+)?(?:(?:can|could|would) you )?(?:please )?",
        "",
        text.strip()
        if re.search(r" (containing|with text|saying) ", text, re.IGNORECASE)
        else text.strip().rstrip(".?!"),
        flags=re.IGNORECASE,
    ).strip()


def spoken_shortcuts(text):
    """Recognize a few common typed Hindi-English shortcuts, without general translation."""
    if not re.search(r"\b(?:kholo|khol do|yaad dila(?:o|na| do))\b", text, re.IGNORECASE):
        return text
    result = []
    for piece in re.split(r"\s+(?:aur|phir|fir|then)\s+", text, flags=re.IGNORECASE):
        launch = re.fullmatch(r"([\w. -]{1,70}?) (?:kholo|khol do)", piece, re.IGNORECASE)
        reminder = re.fullmatch(
            r"(?:mujhe )?(\d{1,4}) (minute|minutes|min|ghante|ghanta) (?:ke )?baad (?:mujhe )?(.{1,140}?) (?:ki |ka )?yaad dila(?:o|na| do)",
            piece,
            re.IGNORECASE,
        )
        if launch:
            result.append("Open " + launch[1])
        elif reminder:
            unit = "minutes" if reminder[2].casefold().startswith("m") else "hours"
            result.append(f"Remind me in {reminder[1]} {unit} to {reminder[3]}")
        else:
            result.append(piece)
    return " then ".join(result)


def split(text):
    text = phrases.combine(phrases.normalize(spoken_shortcuts(clean(text))))
    return [clean(x) for x in re.split(SPLIT, text, flags=re.IGNORECASE)]


def parse(raw, multi=False):
    text = clean(raw)
    low = text.casefold()
    if not low:
        return None
    if low in (
        "system status",
        "system info",
        "pc status",
        "show system status",
        "check my pc",
        "check ram",
        "ram usage",
        "battery status",
        "check battery",
        "check disk space",
        "how much ram is free",
        "what time is it",
        "what is the time",
        "what is today's date",
    ):
        return Step(
            "status", "Check this computer", "Local time, free space, RAM and battery"
        )
    if low in (
        "screenshot",
        "take screenshot",
        "take a screenshot",
        "capture my screen",
        "capture the screen",
    ):
        return Step(
            "capture",
            "Capture the primary screen",
            "Includes visible private information. Save a new PNG in Pictures.",
        )
    sound = SOUND.get(low, low)
    if sound in computer.MEDIA:
        return Step("media", sound.capitalize(), "Send one Windows media key.", sound)
    if low in ("mute", "unmute", "mute volume", "unmute volume"):
        return Step(
            "media",
            "Toggle mute",
            "This toggles the current sound state in either direction.",
            "toggle mute",
        )
    alert = re.fullmatch(
        r"(?:give me|set) (?:a |an )?(.{1,80}?) (?:alert|reminder) (?:in|after) (.+)",
        text,
        re.IGNORECASE,
    )
    if alert:
        task = alert[1] if alert[1].casefold() != "break" else "take a break"
        return parse(f"Remind me in {alert[2]} to {task}")
    remind = re.fullmatch(
        r"(?:remind me|alert me|(?:set|create|add)(?: a)? reminder) (.+)",
        text,
        re.IGNORECASE,
    )
    if remind:
        title, due, daily = schedule.parse(remind[1])
        return Step(
            "remind",
            "Schedule a reminder",
            title
            + "\n"
            + schedule.when(due)
            + (" · repeats daily" if daily else " · once"),
            (title, due, daily),
        )
    timer = re.fullmatch(
        r"(?:set |start )?(?:a )?(?:timer (?:for )?)?(\d{1,5})[ -]?(seconds?|minutes?|hours?)(?: timer)?",
        low,
    )
    if timer and "timer" in low:
        return parse(f"Remind me in {timer[1]} {timer[2]} Timer finished")
    query = phrases.search(text, computer.SEARCH["youtube"])
    if query:
        title, url = query
        return Step("web", title, url, url)
    code = re.fullmatch(r"draft in vs code (.+)", text, re.I)
    if code:
        return Step("code", "Draft code locally and open in VS Code", value=code[1])
    search = re.fullmatch(
        r"(?:search (?:the )?(google|youtube|github|web|wikipedia)(?: for)?|google|look up on google) (.+)",
        text,
        re.IGNORECASE,
    )
    if search:
        site = (search[1] or "google").lower().replace("web", "google")
        url = computer.SEARCH[site] + quote_plus(search[2])
        return Step("web", "Search " + site.title() + " in your browser", url, url)
    if low.startswith(("research ", "look up ")):
        term = re.sub(r"^(?:research|look up) ", "", text, flags=re.IGNORECASE)
        if len(term) > 200:
            raise ValueError("Use a short research topic of up to 200 characters.")
        return Step(
            "research",
            "Get live Wikipedia excerpts",
            "Send only this topic to English Wikipedia: " + term,
            term,
        )
    opened = re.fullmatch(
        r"(?:open|launch|start|go to|bring up|pull up(?: my coding environment in)?) (?:my |the )?(.+)",
        low,
    )
    if opened:
        target = re.sub(r"^(?:(?:this |a )?(?:game|app) (?:called |named )?)", "", opened[1])
        if target != "whats app":
            target = target.removesuffix(" app")
        name = ALIASES.get(target, target)
        if name in computer.APPS:
            return Step(
                "app",
                "Open " + name.title(),
                "Use the installed Windows application.",
                name,
            )
        if name == "whatsapp":
            match = catalog.lookup(name, suggest=False)
            if match:
                return Step("installed", "Open " + match[0], "Windows Start menu", match)
            name = "whatsapp web"
        if name in computer.SITES:
            return Step(
                "web",
                "Open " + name.title(),
                computer.SITES[name],
                computer.SITES[name],
            )
        folder = name.removesuffix(" folder")
        if folder in deskfiles.FOLDERS:
            return Step(
                "folder",
                "Open " + folder.title(),
                "Show the folder in File Explorer.",
                folder,
            )
        settings = name.removesuffix(" settings")
        if settings in computer.SETTINGS:
            return Step(
                "settings",
                "Open " + settings.title() + " in Settings",
                "Review changes yourself in Windows.",
                settings,
            )
        if re.fullmatch(
            r"(?:https://)?(?:[a-z0-9](?:[a-z0-9-]{0,60}[a-z0-9])?\.)+[a-z]{2,20}/?",
            name,
        ) and not name.rstrip("/").endswith(
            (".local", ".internal", ".exe", ".bat", ".cmd", ".ps1", ".lnk", ".com.com")
        ):
            url = "https://" + name.removeprefix("https://").rstrip("/") + "/"
            return Step("web", "Open website in your browser", url, url)
        match = catalog.lookup(name)
        if match:
            source = "Steam" if match[1] == "steam" else "Windows Start menu"
            return Step("installed", "Open " + match[0], source + " · " + match[2], match)
    if re.fullmatch(
        r"(?:organize|organise|sort|tidy(?: up)?|clean up) (?:my |the )?downloads(?: folder| by type)?",
        low,
    ):
        return Step("sort", "Organize Downloads")
    if low in (
        "undo organization",
        "undo organisation",
        "undo last cleanup",
        "undo last move",
        "undo downloads organization",
    ):
        return Step("undo", "Undo Downloads moves", value=0)
    match = re.search(LOCATION, text, re.IGNORECASE)
    location = match[1].lower() if match else None
    core = text[: match.start()] if match else text
    finding = re.fullmatch(
        r"(?:find|locate|search for) (?:my |the )?(?:(?:files?|documents?) (?:named |called |matching )?)?(.+)",
        core,
        re.IGNORECASE,
    )
    if finding and (
        location
        or re.search(
            r"\b(?:files?|documents?|my|resume|résumé|cv|pdf|notes|report)\b|\.\w{1,8}$",
            core,
            re.IGNORECASE,
        )
    ):
        term = finding[1].strip('" ')
        if not 1 <= len(term) <= 100 or any(x in term for x in ("/", "\\", ":")):
            raise ValueError("Enter part of a file name, without a path.")
        locations = [location] if location else list(deskfiles.FOLDERS)
        return Step(
            "find",
            "Find files matching “" + term + "”",
            "Names only in " + ", ".join(a.title() for a in locations),
            (locations, term),
        )
    saving = re.fullmatch(
        r"save (?:the |your )?(?:last |previous )?(?:answer|reply|response)(?: as (.+))?",
        core,
        re.IGNORECASE,
    )
    if saving:
        return Step(
            "export",
            "Save last reply",
            value=(location or "documents", saving[1] or "ORBIT notes.txt"),
        )
    create = re.fullmatch(
        r"(?:create|make|new)(?: me)? (?:a |an )?(?:new )?(folder|directory|python project|practice file|text file|file|note)(?: (?:called |named )?(.+))?",
        core,
        re.IGNORECASE,
    )
    if create:
        kind = create[1].lower()
        raw_name = create[2] or ""
        content = ""
        if kind in ("file", "note", "text file"):
            parts = re.split(
                r"\s+(?:containing|with text|saying)\s+",
                raw_name,
                maxsplit=1,
                flags=re.IGNORECASE,
            )
            raw_name = parts[0]
            content = parts[1] if len(parts) > 1 else ""
        name = raw_name.strip('" ')
        folder = location or "desktop"
        if kind == "python project":
            return Step(
                "project",
                "Create Python project",
                value=(folder, name or "Python practice"),
            )
        if kind in ("folder", "directory"):
            return Step("mkdir", "Create folder", value=(folder, name or "New folder"))
        if kind == "practice file":
            return Step(
                "practice",
                "Create Python practice file",
                value=(folder, name or "practice.py"),
            )
        return Step(
            "write", "Create a text file", value=(folder, name or "Notes.txt", content)
        )
    if multi and re.match(r"(?:explain|teach|tell me|ask orbit|ask brain)\b", low):
        return Step("chat", "Ask ORBIT Brain", text, text)
    return None


COMMAND_SCHEMA = {
    "type": "object",
    "properties": {
        "commands": {"type": "array", "items": {"type": "string"}, "maxItems": 6}
    },
    "required": ["commands"],
    "additionalProperties": False,
}
PLANNER = """Convert the user's Windows tasks to English commands in order. Use only these patterns:
Open APP
Search YouTube for TOPIC
Search Gmail for emails from NAME
Search Gmail for TOPIC
Draft in VS Code TASK
Search Google for TOPIC
Research TOPIC
Find files named NAME
Create a folder called NAME
Create a Python project called NAME
Remind me in N minutes to TASK
Remind me daily at HH:MM to TASK
System status
Volume up
Volume down
Example: code editor and break alert in 15 min -> {"commands":["Open VS Code","Remind me in 15 minutes to take a break"]}
For unsafe or unsupported requests return {"commands":[]}."""


def validate_suggestion(raw):
    error = "I couldn't match this to supported commands. Try Actions for examples."
    try:
        obj = json.loads(raw)
        commands = obj["commands"]
        if not isinstance(commands, list) or not 1 <= len(commands) <= 6:
            raise ValueError
        for command in commands:
            if (
                not isinstance(command, str)
                or not command.isprintable()
                or re.search(
                    r"\b(?:TASK|TOPIC|APP|NAME|FOLDER|SITE|HH:MM)\b|[<>]", command
                )
                or len(command) > 240
                or len(split(command)) != 1
            ):
                raise ValueError
            step = parse(command)
            if not step or step.kind not in {
                "app",
                "installed",
                "code",
                "web",
                "folder",
                "research",
                "find",
                "mkdir",
                "project",
                "remind",
                "status",
                "media",
            }:
                raise ValueError
            if (
                step.kind == "web"
                and step.value not in computer.SITES.values()
                and not step.value.startswith(phrases.GMAIL)
                and not step.value.startswith(tuple(computer.SEARCH.values()))
            ):
                raise ValueError
            if step.kind in ("project", "mkdir"):
                deskfiles.leaf(step.value[1])
        text = " then ".join(commands)
        if len(text) > 1200 or split(text) != [clean(c) for c in commands]:
            raise ValueError
        return {"command": text}
    except (TypeError, ValueError, KeyError) as exc:
        raise ValueError(error) from exc


class Assistant:
    def __init__(self, store, jobs, roots=None):
        self.store = store
        self.jobs = jobs
        self.roots = roots if roots is not None else deskfiles.roots_for_user()
        self.guard = threading.Lock()
        self.pending = {}
        self.spoken = None
        self.thinking = None
        self.active = None
        self.found = {}
        with store.db() as db:
            db.executescript(schedule.SCHEMA)

    def suggest(self, text):
        """Only return editable text. Neither filesystem nor history is exposed to the model."""
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= 600:
            raise ValueError("Describe a task in up to 600 characters.")
        if re.search(
            r"\b(?:delete|erase|wipe|remove|format drive|powershell|cmd|shutdown|reboot|send|purchase|buy|pay)\b",
            text,
            re.IGNORECASE,
        ):
            raise ValueError(
                "I can't plan that action. Choose a supported tool in Actions."
            )
        try:
            return validate_suggestion(json.dumps({"commands": split(text)}))
        except ValueError:
            pass
        stop = brain.Cancellation()
        with self.jobs.lock:
            if self.jobs.installing or self.jobs.items or self.active or self.thinking:
                raise ValueError(
                    "Try again after your current task, or use a direct command."
                )
            self.thinking = stop
        try:
            model = self.store.config()["model"]
            if model not in (brain.installed() or []):
                raise ValueError(
                    "Start Ollama and download your selected model in Model setup, or use a direct command."
                )
            output = []
            brain.stream(
                model,
                [
                    {"role": "system", "content": PLANNER},
                    {"role": "user", "content": text},
                ],
                output.append,
                stop,
                schema=COMMAND_SCHEMA,
                compact=True,
            )
            if stop.is_set():
                raise brain.Cancelled()
            suggestion = validate_suggestion("".join(output))
            if len(split(suggestion["command"])) < len(split(text)):
                raise ValueError(
                    "The model missed a step. Try shorter commands separated by “then”."
                )
            return suggestion
        except TimeoutError as exc:
            raise ValueError(
                "The local model took too long. Try an example from Actions or use the smaller model."
            ) from exc
        except brain.Cancelled as exc:
            raise ValueError("Planning stopped.") from exc
        finally:
            with self.jobs.lock:
                self.thinking = None

    def prepare(self, cmd, chat=0, route="auto", batch=None):
        if route not in ("auto", "chat", "assistant"):
            raise ValueError("Choose Auto, Chat or Assistant.")
        if route == "chat":
            return {"chat": True}
        parts = split(cmd) if len(cmd) <= 1200 else []
        if len(parts) > 6:
            raise ValueError("Use up to six supported actions separated by “then”.")
        steps = [parse(x, len(parts) > 1) for x in parts]
        if not steps or not any(t and t.kind != "chat" for t in steps):
            if route == "auto":
                return {"chat": True}
            raise ValueError(HELP)
        if (
            steps.count(None)
            or sum(s.kind == "chat" for s in steps) > 1
        ):
            raise ValueError(
                "I couldn't plan every step. Use up to six supported actions separated by “then”."
            )
        if chat and not self.store.turns(chat):
            raise ValueError("This chat no longer exists.")
        if batch is not None:
            steps = [Step("undo", "Undo Downloads moves", value=batch)]
        ready = [
            self.resolve(step, chat)
            for step in sorted(steps, key=lambda x: x.kind == "chat")
        ]
        key = secrets.token_urlsafe(24)
        with self.guard:
            now = time.monotonic()
            self.pending = {k: v for k, v in self.pending.items() if v[0] > now}
            while len(self.pending) >= 12:
                del self.pending[next(iter(self.pending))]
            self.pending[key] = (now + 180, cmd, chat, ready)
        return {"token": key, "steps": [s.public() for s in ready]}

    def resolve(self, s, chat):
        if s.kind == "code":
            task = s.value
            if re.fullmatch(r"(?:(?:a |the )?(?:\w+ )?(?:code|program|script) (?:for |to )?)?(?:this|it|that)", task, re.I):
                turns = self.store.turns(chat) if chat else []
                previous = next((t["answer"] for t in reversed(turns)
                                 if t["model"] != "assistant" and t["answer"]), "")
                if not previous:
                    raise ValueError("Describe what the program should do, or ask in a chat with an earlier answer.")
                task = "Write code based on the previous answer:\n" + previous[:2500]
            name = "ORBIT-Draft-" + secrets.token_hex(5) + ".txt"
            path = deskfiles.allowed_dir(self.roots["documents"]) / name
            detail = task + "\n\nNew plain text file: " + str(path)
            detail += "\nUses your local Ollama model. Review the code before saving it as source. ORBIT will not run it."
            return Step(s.kind, s.title, detail, (path, task))
        if s.kind in ("sort", "undo"):
            root = self.roots["downloads"]
            batch_id = 0
            if s.kind == "sort":
                rows = deskfiles.organize(root)
            else:
                with self.store.db() as db:
                    item = db.execute(
                        "SELECT * FROM batches WHERE id=? OR ?=0 ORDER BY id DESC LIMIT 1",
                        (s.value, s.value),
                    ).fetchone()
                if not item or item["root"] != str(root):
                    raise ValueError(
                        "No matching set of moves to undo in this Downloads folder."
                    )
                batch_id = item["id"]
                rows = json.loads(item["moves"])
            if not rows:
                raise ValueError(
                    "No eligible files to move. ORBIT skips existing names, apps, links and hidden files."
                )
            preview = "\n".join(
                f"{name} → {category}"
                if not batch_id
                else f"{category}/{name} → Downloads"
                for name, category, _ in rows
            )
            return Step(
                s.kind,
                s.title + f" · {len(rows)} files",
                str(root) + "\n" + preview,
                (root, rows, batch_id),
            )
        if s.kind in (
            "mkdir",
            "write",
            "project",
            "practice",
            "export",
            "capture",
            "folder",
        ):
            if s.kind == "folder":
                path = deskfiles.allowed_dir(self.roots[s.value])
                return Step("folder", s.title, str(path), path)
            if s.kind == "capture":
                filename = time.strftime("ORBIT %Y-%m-%d %H-%M-%S.png")
                path = deskfiles.allowed_dir(self.roots["pictures"]) / filename
                return Step("capture", s.title, s.detail + "\n" + str(path), path)
            folder, label, *content = s.value
            name = deskfiles.leaf(label.strip('" '))
            body = None
            if s.kind in ("write", "export", "practice"):
                ext = Path(name).suffix.lower()
                if s.kind == "practice":
                    if not ext:
                        name += ".py"
                    elif ext != ".py":
                        raise ValueError("A practice file must end in .py.")
                    body = '# Practice with Python\n# TODO: change this function and add your own tests.\n\ndef greet(name):\n    return f"Hello, {name}!"\n\nprint(greet("World"))\n'
                else:
                    if not ext:
                        name += ".txt"
                    elif ext not in (".md", ".txt"):
                        raise ValueError("Choose a .txt or .md file.")
                    if s.kind == "export":
                        body = next(
                            (
                                t["answer"]
                                for t in reversed(self.store.turns(chat))
                                if t["state"] == "done"
                                and t["model"] != "assistant"
                                and t["answer"]
                            ),
                            None,
                        )
                        if not body:
                            raise ValueError("Ask a question first in this chat.")
                    else:
                        body = content[0]
            path = deskfiles.allowed_dir(self.roots[folder]) / deskfiles.leaf(name)
            if os.path.lexists(path):
                raise ValueError(f"{name} already exists. Choose another name.")
            detail = str(path)
            if s.kind == "project":
                detail += "\nNew folder with main.py and README.md. No code will run."
            if body:
                detail += "\n\n" + body[:650] + ("…" if len(body) > 650 else "")
            return Step(s.kind, s.title, detail, (path, body))
        return s

    def run(self, key):
        with self.guard:
            if self.active:
                raise ValueError("Another PC action is running.")
            plan = self.pending.pop(key, None)
            if not plan or plan[0] < time.monotonic():
                raise ValueError(
                    "This preview expired or has already run. Preview the command again."
                )
            _, cmd, chat, steps = plan
            cancel = brain.Cancellation()
            self.active = cancel
        try:
            with self.jobs.lock:
                if self.jobs.installing or (
                    chat and any(j.chat == chat for j in self.jobs.items.values())
                ):
                    raise ValueError("Use a new chat while this one is busy.")
                chat, turn = self.store.begin(chat, cmd, "assistant")
            reports = []
            reveal = []
            follow = None
            for step in steps:
                if cancel.is_set():
                    reports.append(
                        "Stopped. Earlier completed actions remain in place."
                    )
                    break
                if step.kind == "chat":
                    follow = step.value
                    continue
                try:
                    reports.append(self.perform(step, cancel, reveal))
                except (
                    OSError,
                    subprocess.SubprocessError,
                    ValueError,
                    sqlite3.Error,
                ) as exc:
                    reason = (
                        str(exc)
                        if isinstance(exc, ValueError)
                        else "Check the folder, app installation or Windows permissions."
                    )
                    reports.append(
                        "Could not finish “"
                        + step.title
                        + "”. "
                        + reason
                        + " Later steps were skipped."
                    )
                    break
            with self.jobs.lock:
                self.store.finish(turn, "\n\n".join(reports), "done")
                self.jobs.revision += 1
                if reveal:
                    self.found = {turn: reveal}
                if follow and not cancel.is_set() and self.store.turns(chat):
                    self.jobs.start("ask", chat, follow)
            return {"chat": chat, "turn": turn, "matches": len(reveal)}
        finally:
            with self.guard:
                self.active = None

    def perform(self, s, cancel, results):
        value = s.value
        if s.kind == "installed":
            catalog.launch(value)
            return "Sent to Windows · " + s.title
        if s.kind == "code":
            path, task = value
            editor = computer.executable("vs code")
            model = self.store.config()["model"]
            if model not in (brain.installed() or []):
                raise ValueError("Start Ollama and install the selected model in Model setup.")
            output = []
            try:
                stats = brain.stream(
                    model,
                    [
                        {"role": "system", "content": "Draft a single source file. Return just the code without Markdown fences. Use comments for any explanation."},
                        {"role": "user", "content": task},
                    ],
                    output.append, cancel,
                )
            except brain.Cancelled:
                return "Stopped before saving code."
            except TimeoutError as exc:
                raise ValueError("Code generation timed out. Try a smaller request.") from exc
            if cancel.is_set():
                return "Stopped before saving code."
            body = "".join(output).strip()
            fenced = re.fullmatch(r"```[^\n]*\n(.*?)\n```", body, re.S)
            if fenced:
                body = fenced[1].strip()
            if not body or stats.get("truncated"):
                raise ValueError("The model did not finish the draft. Try a smaller request.")
            deskfiles.write_new(path, (body + "\n").encode("utf-8"))
            if cancel.is_set():
                return "Stopped after saving the draft to " + str(path)
            try:
                subprocess.Popen([str(editor), "--new-window", str(path)], cwd=editor.parent)
            except OSError:
                return "Saved the draft to " + str(path) + ". Could not open VS Code."
            return "Draft sent to VS Code · " + str(path) + "\nReview the code before use. Nothing was executed."
        if s.kind == "status":
            return computer.status()
        if s.kind in ("app", "media", "settings", "web", "folder"):
            computer.launch(s.kind, value)
            return "Sent to Windows · " + s.title
        if s.kind == "research":
            return computer.research(value)
        if s.kind == "remind":
            with self.store.db() as db:
                db.execute(
                    "INSERT INTO reminders(title,due,daily) VALUES(?,?,?)", value
                )
            return "Reminder saved · " + s.detail
        if s.kind == "capture":
            deskfiles.write_new(value, computer.screen())
            return "Screenshot saved\n" + str(value)
        if s.kind == "find":
            locations, term = value
            files, limit = deskfiles.find(
                [self.roots[k] for k in locations], term, cancel
            )
            offset = len(results)
            results.extend(files)
            answer = (
                "\n".join(f"{i}. {path}" for i, path in enumerate(files, offset + 1))
                or "No matching files found in accessible folders."
            )
            return answer + (
                "\nPartial results. Try a narrower search." if limit else ""
            )
        if s.kind in ("mkdir", "project", "write", "practice", "export"):
            path, body = value
            deskfiles.allowed_dir(path.parent)
            if body is None:
                path.mkdir()
                if s.kind == "project":
                    deskfiles.write_new(
                        path / "main.py",
                        b'def main():\n    print("Hello from ORBIT!")\n\n\nif __name__ == "__main__":\n    main()\n',
                    )
                    deskfiles.write_new(
                        path / "README.md",
                        b"# Python project\n\nRun with Python 3 from this folder using python main.py.\n",
                    )
            else:
                deskfiles.write_new(path, body.encode("utf-8"))
            return "Created\n" + str(path)
        if s.kind in ("sort", "undo"):
            root, rows, previous = value
            done = deskfiles.relocate(root, rows, bool(previous))
            with self.store.db() as db:
                if previous:
                    left = [r for r in rows if tuple(r) not in done]
                    if left:
                        db.execute(
                            "UPDATE batches SET moves=? WHERE id=?",
                            (json.dumps(left), previous),
                        )
                    else:
                        db.execute("DELETE FROM batches WHERE id=?", (previous,))
                elif done:
                    schedule.save_batch(db, root, done)
            count = len(done)
            return (
                f"{'Restored' if previous else 'Moved'} {count} of {len(rows)} files. "
                + (
                    "Changed or conflicting files were skipped. "
                    if count < len(rows)
                    else ""
                )
                + ("Undo is available in Assistant." if count and not previous else "")
            )
        raise ValueError("Unknown task.")

    def voice_offer(self, text):
        """Resolve one named launch. This separate, one-use offer cannot run a chat plan."""
        with self.guard:
            self.spoken = None
        if not isinstance(text, str) or not 1 <= len(text) <= 140 or not text.isprintable():
            return {}
        text = text.strip().rstrip(".,!?")
        direct = re.fullmatch(r"(?:hey )?(whats ?app|brave(?: browser)?)", text, re.I)
        if direct:
            text = "open " + direct[1]
        parts = split(text)
        if len(parts) != 1 or not re.match(
            r"^(open|launch|start|bring up|pull up|go to) ", parts[0], re.I
        ):
            return {}
        try:
            step = parse(parts[0])
        except ValueError:
            return {}
        if not step:
            return {}
        if step.kind == "app":
            target = {"vs code": "V S Code", "word": "Microsoft Word"}.get(
                step.value, step.value.title()
            )
        elif step.kind == "installed":
            target = step.value[0]
        elif step.kind == "web" and step.value in computer.SITES.values():
            site = next(k for k, v in computer.SITES.items() if v == step.value)
            target = {"whatsapp web": "WhatsApp Web", "gmail": "Gmail",
                      "youtube": "YouTube"}.get(site, site.title())
        else:
            return {}
        key = secrets.token_urlsafe(24)
        with self.guard:
            self.spoken = (key, time.monotonic() + 35, step)
        return {"token": key, "target": target}

    def voice_launch(self, key, approved):
        with self.guard:
            if not self.spoken or self.spoken[0] != key:
                raise ValueError("Voice confirmation expired.")
            _, expiry, step = self.spoken
            self.spoken = None
        if not approved:
            return {}
        if time.monotonic() >= expiry or self.jobs.installing:
            raise ValueError("Please ask again after ORBIT is ready.")
        if step.kind == "installed":
            catalog.launch(step.value)
        else:
            computer.launch(step.kind, step.value)
        return {"sent": True}

    def action(self, op, data):
        idx = int(data.get("id", 0))
        if op == "voice-plan":
            return self.voice_offer(data.get("text"))
        if op in ("voice-run", "voice-drop"):
            return self.voice_launch(data.get("token"), op == "voice-run")
        if op == "suggest":
            return self.suggest(data.get("command"))
        if op == "execute":
            return self.run(data.get("token", ""))
        if op == "cancel":
            with self.jobs.lock:
                if data.get("planning") and self.thinking:
                    self.thinking.cancel()
            with self.guard:
                self.pending.pop(data.get("token", ""), None)
                if data.get("running") and self.active:
                    self.active.cancel()
            return {}
        if op == "reveal":
            files = self.found.get(idx, [])
            i = int(data.get("index", -1))
            if not 0 <= i < len(files):
                raise ValueError("Run your file search again.")
            path = files[i]
            for parent in path.parents:
                deskfiles.allowed_dir(parent)
                if parent in self.roots.values():
                    break
            else:
                raise ValueError("Run your file search again.")
            deskfiles.identity(path)
            computer.launch("reveal", path)
            return {}
        if op == "undo":
            return self.prepare("Undo last move", batch=idx)
        with self.store.db() as db:
            if op == "reminder":
                schedule.acknowledge(db, idx, data.get("choice"))
            elif op == "routine":
                title = data.get("title", "").strip()
                cmd = data.get("command", "").strip()
                if not (1 <= len(title) <= 45 and 1 <= len(cmd) <= 1200):
                    raise ValueError("Enter a short routine name and a command.")
                try:
                    db.execute(
                        "INSERT INTO routines(title,command) VALUES(?,?)", (title, cmd)
                    )
                except sqlite3.IntegrityError as exc:
                    raise ValueError("This routine name is already in use.") from exc
            elif op == "remove-routine":
                db.execute("DELETE FROM routines WHERE id=?", (idx,))
            elif op == "due":
                return [r for r in schedule.reminders(db) if r["due"] <= time.time()]
            elif op != "dashboard":
                raise ValueError("Unknown assistant operation.")
            return schedule.dashboard(db)
