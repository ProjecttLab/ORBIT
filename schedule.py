"""Local wall-clock reminders, saved routines and reversible move records."""

import json
import re
import time
from datetime import datetime, timedelta

SCHEMA = """
CREATE TABLE IF NOT EXISTS reminders(
 id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, due INTEGER NOT NULL,
 daily TEXT NOT NULL, alert INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS routines(
 id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL COLLATE NOCASE UNIQUE, command TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS batches(
 id INTEGER PRIMARY KEY AUTOINCREMENT, root TEXT NOT NULL, moves TEXT NOT NULL, created INTEGER NOT NULL);
"""


def parse(text, now=None):
    now = now or datetime.now()
    daily = bool(re.search(r"\b(?:daily|every day|everyday)\b", text, re.IGNORECASE))
    s = re.sub(r"\b(?:daily|every day|everyday)\b", "", text, flags=re.IGNORECASE)
    delta = re.search(
        r"\bin (\d{1,5})\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?|days?)\b",
        s,
        re.IGNORECASE,
    )
    if delta and not daily:
        scale = {"s": 1, "m": 60, "h": 3600, "d": 86400}[delta[2][0].lower()]
        seconds = int(delta[1]) * scale
        if not 1 <= seconds <= 366 * 86400:
            raise ValueError("Choose a delay between one second and a year.")
        due = now + timedelta(seconds=seconds)
        s = s[: delta.start()] + " " + s[delta.end() :]
    else:
        tomorrow = re.search(r"\btomorrow\b", s, re.IGNORECASE)
        today = re.search(r"\btoday\b", s, re.IGNORECASE)
        if today and tomorrow:
            raise ValueError("Choose today or tomorrow.")
        s = re.sub(r"\b(?:today|tomorrow)\b", "", s, flags=re.IGNORECASE)
        at = re.search(
            r"\bat\s+(\d{1,2})(?::([0-5]\d))?\s*(am|pm)?\b(?!:)", s, re.IGNORECASE
        )
        if not at:
            raise ValueError(
                "Try “Remind me to study daily at 7 PM” or “Remind me in 20 minutes to stretch”."
            )
        h = int(at[1])
        if at[3]:
            if not 1 <= h <= 12:
                raise ValueError("Choose a time from 1 to 12 with AM or PM.")
            h = h % 12 + (12 if at[3].lower() == "pm" else 0)
        if h >= 24:
            raise ValueError("Choose an hour between 0 and 23.")
        due = now.replace(hour=h, minute=int(at[2] or 0), second=0, microsecond=0)
        if today and due <= now:
            raise ValueError("That time has passed today. Try tomorrow.")
        if tomorrow or due <= now:
            due += timedelta(days=1)
        s = s[: at.start()] + " " + s[at.end() :]
    s = " ".join(s.split()).strip(" ,.")
    s = re.sub(r"^(?:(?:to|for|about) )+", "", s, flags=re.IGNORECASE)
    if not 1 <= len(s) <= 180:
        raise ValueError("Include a short reminder message.")
    return s, int(due.timestamp()), due.strftime("%H:%M") if daily else ""


def when(stamp):
    return datetime.fromtimestamp(stamp).strftime("%a %d %b · %I:%M %p")


def reminders(db):
    return [
        dict(r) | {"when": when(r["due"])}
        for r in db.execute("SELECT * FROM reminders ORDER BY due")
    ]


def acknowledge(db, idx, choice, now=None):
    row = db.execute("SELECT * FROM reminders WHERE id=?", (idx,)).fetchone()
    if not row:
        return
    now = now or datetime.now()
    if choice == "remove" or (choice == "done" and not row["daily"]):
        db.execute("DELETE FROM reminders WHERE id=?", (idx,))
        return
    if choice == "snooze":
        next_due = now + timedelta(minutes=10)
    elif choice == "done":
        h, m = map(int, row["daily"].split(":"))
        next_due = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if next_due <= now:
            next_due += timedelta(days=1)
    else:
        raise ValueError("Unknown reminder action.")
    db.execute(
        "UPDATE reminders SET alert=0,due=? WHERE id=?",
        (int(next_due.timestamp()), idx),
    )


def dashboard(db):
    return {
        "reminders": reminders(db),
        "routines": [
            dict(r) for r in db.execute("SELECT * FROM routines ORDER BY title")
        ],
        "batches": [
            {
                "id": r["id"],
                "count": len(json.loads(r["moves"])),
                "when": when(r["created"]),
            }
            for r in db.execute("SELECT * FROM batches ORDER BY id DESC LIMIT 10")
        ],
    }


def save_batch(db, root, rows):
    db.execute(
        "INSERT INTO batches(root,moves,created) VALUES(?,?,?)",
        (str(root), json.dumps(rows), int(time.time())),
    )
    db.execute(
        "DELETE FROM batches WHERE id NOT IN (SELECT id FROM batches ORDER BY id DESC LIMIT 10)"
    )
