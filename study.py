"""Route study requests, ground answers in local lessons, and schedule roadmaps."""

import json
import re

from lessons import TRACKS
from study_checks import checks

LEVELS = ("Beginner", "Intermediate", "Advanced")
MODES = ("auto", "deep", "quick")
TUTOR = (
    "You are ORBIT, a patient tutor. Answer the specific question first in simple language. "
    "Respect the learner's level and requested format. Explain why, showing useful steps, "
    "a small worked example with its result and a way to check it. "
    "Check calculations, assumptions, edge cases and common misconceptions before answering. "
    "For a quiz, ask one question and wait for the learner to try before revealing the solution. "
    "Add practice only if asked or giving an open-ended lesson. For debugging, give the predicted output, cause and minimal fix. "
    "Distinguish known facts from assumptions. Say when unsure. Never invent quotes, sources, "
    "links or exam requirements. You have no browser and cannot run code. Use fenced code blocks."
)
ROAD = re.compile(
    r"\b(road ?map|(?:study|learning|revision|preparation)\s+(?:plan|schedule|path|timetable)|learning path|syllabus for)\b",
    re.IGNORECASE,
)
LEARN = re.compile(
    r"^(?:please |hey orbit[, ]+)?(?:(?:i (?:want to|wanna|would like to|need to|wish to)|help me|how (?:can|do|should) i|let['’]s) )?(?:learn|study|start learning|master)\s+(.+)",
    re.IGNORECASE,
)
# Auto reserves a second reasoning pass for requests that ask for it.
# A basic definition or comparison should start streaming directly.
REASONING = re.compile(
    r"\b(?:deep (?:study|dive)|in depth|in detail|detailed (?:explanation|solution)|"
    r"proof|prove|derive|derivation|step[- ]by[- ]step|worked examples?|walk me through|"
    r"teach me|quiz me|explain (?:each|every) step|solve and explain|from first principles)\b",
    re.IGNORECASE,
)
ALIAS = {
    "python": "Python",
    "python programming": "Python",
    "python 3": "Python",
    "python3": "Python",
    "sql": "SQL",
    "sqlite": "SQL",
    "dsa": "DSA",
    "data structures and algorithms": "DSA",
    "data structures & algorithms": "DSA",
}
LIMITS = {"title": 70, "learn": 240, "task": 220, "check": 180, "answer": 240}


def is_question(question):
    if re.search(
        r"\b(briefly|one (?:word|number|sentence)|just the answer|quick answer|in short)\b",
        question,
        re.IGNORECASE,
    ):
        return False
    # An available local trace already supplies the intermediate values.
    # Use the direct tutor for that explanation unless Deep study is selected.
    return bool(REASONING.search(question) or ROAD.search(question)) and not checks(
        question
    )


def options(topic, level="Beginner", days=28, minutes=45):
    if not isinstance(topic, str) or not 1 <= len(topic.strip()) <= 140:
        raise ValueError("Enter a topic or goal in 1–140 characters.")
    if level not in LEVELS:
        raise ValueError("Choose a learning level.")
    if (
        type(days) != int
        or not 1 <= days <= 365
        or type(minutes) != int
        or not 5 <= minutes <= 480
    ):
        raise ValueError("Choose 1–365 days and 5–480 minutes per day.")
    topic = topic.strip()
    return {
        "topic": ALIAS.get(topic.casefold(), topic),
        "level": level,
        "days": days,
        "minutes": minutes,
    }


def detect(question):
    """Only turn clear learning goals into a roadmap. Keep specific questions as chat."""
    text = " ".join(question.split()).strip(" .!?")
    low = text.casefold()
    match = LEARN.match(text)
    marker = ROAD.search(text)
    if not match and not marker:
        return None
    if len(text) > 270 or re.search(
        r"\b(no roadmap|don't|do not|instead of|what is a roadmap|define|summarize|review (?:my|this)|translate|product roadmap|project roadmap)\b",
        low,
    ):
        return None
    if (
        match
        and not marker
        and re.search(
            r"\b(how to|why|what|examples?|explain|difference|error|debug|notes|flashcards?|quiz|questions?)\b",
            low,
        )
    ):
        return None
    length = re.search(
        r"\b(\d+|a(?= (?:week|month)\b)|one|two|three|four|six|eight)[ -]*(day|week|month)s?\b",
        low,
    )
    daily = re.search(
        r"\b(\d+|one|two|half)(?:\s+an)?[ -]*(min(?:ute)?|h(?:ou)?r)s?\b", low
    )

    def number(value):
        return (
            float(value)
            if value.isdigit()
            else {
                "a": 1,
                "one": 1,
                "two": 2,
                "three": 3,
                "four": 4,
                "six": 6,
                "eight": 8,
                "half": 0.5,
            }[value]
        )

    days = (
        int(number(length[1]) * {"day": 1, "week": 7, "month": 30}[length[2]])
        if length
        else 28
    )
    mins = (
        int(number(daily[1]) * (1 if daily[2].startswith("m") else 60)) if daily else 45
    )
    level = (
        "Advanced"
        if re.search(r"\badvanced\b", low)
        and not re.search(r"beginner|scratch|zero", low)
        else "Intermediate"
        if re.search(r"\bintermediate\b", low)
        else "Beginner"
    )
    if match and (not marker or match.start(1) < marker.start()):
        topic = re.split(
            r"(?:[.!?;,]\s*|\s+and\s+)(?:(?:please\s+)?(?:give|build|make|generate|create|suggest|design|provide|show|i want)\b)",
            match[1],
            1,
            flags=re.IGNORECASE,
        )[0]
        topic = re.sub(r"\s+(?:road ?map|study plan)$", "", topic, flags=re.IGNORECASE)
    else:
        after = text[marker.end() :].strip(" ,:-")
        before = text[: marker.start()].strip()
        if re.match(r"^for (?:me|myself|beginners?)(?:\b|$)", after, re.IGNORECASE):
            topic = before
        elif re.match(
            r"^(?:for|of|on|to|in|about)\s+", after, re.IGNORECASE
        ) and not re.match(
            r"^(?:for|in)\s+(?:\d|(?:a|one|two|three|four|six|eight)\s+(?:day|week|month|hour))",
            after,
            re.IGNORECASE,
        ):
            topic = re.sub(
                r"^(?:for|of|on|to|in|about)\s+(?:learning |learn |study |studying )?",
                "",
                after,
                flags=re.IGNORECASE,
            )
        elif (
            after
            and (not before or before.casefold().endswith((" a", " the", " my")))
            and not re.match(
                r"^(?:for|in)\s+(?:\d|(?:a|one|two|three|four|six|eight)\s+(?:day|week|month|hour))",
                after,
                re.IGNORECASE,
            )
        ):
            topic = after
        else:
            topic = before
    topic = re.sub(
        r"^(?:(?:can|could|would) you |please |i (?:want|need) |build |give |provide |create |make |generate |design |me |my |a |an |the |complete |detailed |personalized |beginner |advanced |intermediate |step.by.step |\d+[ -]*(?:day|week|month)s? )+",
        "",
        topic + " ",
        flags=re.IGNORECASE,
    ).strip()
    topic = re.split(
        r"(?:\s+|,\s*)(?:from (?:scratch|zero|basics|beginner)|as a beginner|for (?:a )?beginners?|in \d|for \d|over \d|within \d|(?:in|for|over) (?:a|one|two|three|four|six|eight) (?:day|week|month|hour)|for me\b|with \d|\d+\s*(?:min|hour)|please\b|(?:and )?i (?:can|have))",
        topic,
        1,
        flags=re.IGNORECASE,
    )[0].strip(" .,!?")
    if (
        not topic
        or topic.casefold()
        in {"i", "my", "this", "it", "a", "me", "that", "the", "learning", "study"}
        or len(topic) > 140
    ):
        return None
    if (
        re.search(r"\bdsa\b", low)
        and "placement" in low
        and not re.search(r"java|c\+\+|javascript", low)
    ):
        topic = "DSA"
    if (
        level == "Beginner"
        and re.search(r"\bto (?:an? )?advanced\b", low)
        and "advanced" not in topic.casefold()
    ):
        topic += " from beginner to advanced"
    return options(topic, level, days, mins)


def guided(spec):
    if spec["topic"] not in TRACKS or spec["level"] != "Beginner":
        return None
    steps = TRACKS[spec["topic"]]
    return schedule(spec, steps, True)


def schedule(spec, steps, builtin=False):
    days = spec["days"]
    n = len(steps)
    items = []
    for i, step in enumerate(steps):
        start = 1 + i * days // n
        end = max(start, (i + 1) * days // n)
        span = f"Day {start}" if end == start else f"Days {start}–{end}"
        items.append(dict(**step, span=span))
    return dict(**spec, steps=items, builtin=builtin)


def plain(plan):
    lines = [
        f"{plan['topic']} · {plan['level']} · {plan['days']} days · {plan['minutes']} min/day"
    ]
    for i, t in enumerate(plan["steps"], 1):
        lines.extend(["", f"{i}. {t['span']} — {t['title']}", t["learn"]])
        if "example" in t:
            lines.extend([t["example"], "Output: " + t["output"]])
        lines.extend(
            ["Practice: " + t["task"], "Check: " + t["check"], "Answer: " + t["answer"]]
        )
    return "\n".join(lines)


def outline(spec, question):
    count = min(6, max(2, (spec["days"] + 3) // 4))
    keys = {
        k: {"type": "string", "minLength": 3, "maxLength": v} for k, v in LIMITS.items()
    }
    schema = {
        "type": "array",
        "minItems": count,
        "maxItems": count,
        "items": {
            "type": "object",
            "properties": keys,
            "required": list(keys),
            "additionalProperties": False,
        },
    }
    system = (
        "Design a practical learning sequence. Use distinct, specific topics. Put prerequisites before applications. "
        "Each stage needs a short title, one concrete concept to learn, a hands-on task with an observable result, "
        "one precise self-check question and a correct short answer. End with a small applied project or test. "
        "Teach facts about the requested subject from the very first stage. Write each learn field as a mini lesson, "
        "using plain language. Ask a factual question starting with What, How or Why. Avoid yes/no questions. "
        "Answer with a specific fact and explanation. Example of the desired detail for a different subject: "
        "Check: What is the area of a 3 m by 4 m rectangle? Answer: 12 square meters, because area equals length times width. "
        "Avoid repeated concepts, links and invented facts. Return only the JSON array."
    )
    brief = f"{spec['topic']}. Level: {spec['level']}. {spec['days']} days at {spec['minutes']} minutes per day. {count} stages. Request: {question[:300]}"
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": brief},
    ], schema


def parse(spec, text, count):
    try:
        rows = json.loads(text)
        if not isinstance(rows, list) or len(rows) != count:
            raise ValueError
        titles = set()
        clean = []
        for row in rows:
            if not isinstance(row, dict) or set(row) != set(LIMITS):
                raise ValueError
            if any(
                not isinstance(row[k], str) or not 3 <= len(row[k].strip()) <= n
                for k, n in LIMITS.items()
            ):
                raise ValueError
            title = row["title"].strip().casefold()
            if title in titles:
                raise ValueError
            # Some small models append their answer to the self-check field.
            head, sep, _ = row["check"].partition("?")
            if sep and len(head.strip()) >= 3:
                row["check"] = head + "?"
            question = set(re.findall(r"\w+", row["check"].casefold()))
            solution = set(re.findall(r"\w+", row["answer"].casefold()))
            if len(question) >= 4 and not (
                solution
                - question
                - {
                    "yes",
                    "no",
                    "you",
                    "can",
                    "the",
                    "is",
                    "it",
                    "a",
                    "an",
                    "are",
                    "by",
                    "to",
                    "of",
                }
            ):
                raise ValueError
            titles.add(title)
            clean.append({k: row[k].strip() for k in LIMITS})
        return schedule(spec, clean)
    except (TypeError, ValueError):
        raise ValueError(
            "The model returned an incomplete or repetitive plan. Retry with a narrower topic or the 4B model."
        ) from None


def reference(question):
    """Select a relevant example from the shipped material, never a model-generated URL."""
    text = question.casefold()
    terms = set(re.findall(r"\b\w{3,}\b", text))
    best = 0
    ref = None
    for name, rows in TRACKS.items():
        for t in rows:
            hit = terms & set(re.findall(r"\b\w{3,}\b", t["title"].casefold()))
            hit -= {
                "with",
                "and",
                "for",
                "data",
                "your",
                "you",
                "the",
                "first",
                "how",
                "python",
                "sql",
                "dsa",
            }
            score = len(hit) * 2 + int(name.casefold() in terms)
            if name == "Python" and "python" not in terms and "python3" not in terms:
                continue
            if name == "SQL" and not {"sql", "sqlite"} & terms:
                continue
            if name == "DSA" and "dsa" not in terms and len(hit) < 2:
                continue
            if (
                name == "Python"
                and "python" in terms
                and "loop" in terms
                and "loops" in t["title"]
            ):
                score += 3
            if (
                name == "Python"
                and "python" in terms
                and "range" in terms
                and "range(" in t["check"]
            ):
                score += 4
            if (
                name == "Python"
                and "python" in terms
                and "dictionary" in terms
                and "dictionaries" in t["title"]
            ):
                score += 3
            if score >= 3 and score > best:
                best = score
                ref = (name, t)
    return ref


# Short concept notes for common mistakes. Do not reuse worked outputs from other problems.
CONCEPTS = [
    # Earth orbit and tilt. NASA Space Place, "What Causes the Seasons?"
    # https://spaceplace.nasa.gov/seasons/en/
    (
        r"\b(?:opposite seasons|cause.* seasons|seasons (?:on|in)|perihelion|aphelion|earth.s orbit)\b|\bearth\b.*\b(?:closest|farthest|tilt|sun)\b",
        "Earth's axis is tilted about 23.4 degrees. Tilt toward the Sun means longer days and more direct sunlight, with the reverse in the other hemisphere. Orbital distance varies slightly, with perihelion in early January and aphelion in early July. Check any premise against these facts.",
    ),
    (
        r"\b(?:electromagnetic waves?|vacuum|sound waves?|speed of sound|sound.*empty space)\b",
        "Mechanical waves transfer energy via interacting particles of a medium. Electromagnetic radiation propagates even through a vacuum. Speed in a material can depend on the material.",
    ),
    (
        r"def\s+\w+\([^)]*=\s*(?:\[\s*\]|\{\s*\}|set\(\))|mutable default",
        "Python evaluates defaults once when defining a function. Calls omitting an argument share that object. A supplied argument uses its own object. Track mutations by object identity. Intervening calls with explicit values leave the shared default unchanged. A None sentinel with 'is None' preserves explicitly passed empty containers.",
    ),
    (
        r"\b(?:distinct|unique)\b.*\b(?:smallest|largest|rank|minimum|maximum)\b|\b(?:smallest|largest|rank|minimum|maximum)\b.*\b(?:distinct|unique)\b",
        "For distinct ranks, equal values never advance the rank. Skip any value already held before updating candidates. Keep different ranks strictly ordered. For fixed k, hold only k slots initialized to None. Insert into the first empty or strictly worse slot, shifting lower ranks. A growing seen set costs O(n) space. Never initialize with a finite integer that can occur in the data.",
    ),
    (
        r"\b(?:binary search|binary_search)\b",
        "For standard exact search on ascending data with inclusive bounds, start with indices 0 and n-1, mid=(lo+hi)//2. Stop on equality. If a[mid] is smaller, set lo=mid+1, otherwise hi=mid-1. Distinguish indices from values. Follow any variant explicitly requested.",
    ),
    (
        r"\b(?:sql|sqlite|select)\b.*\b(?:average|count|sum|group|total|avg)\b",
        "WHERE filters rows before grouping. To filter on a group aggregate use GROUP BY and HAVING. Calculate the aggregate from every qualifying row in each group before applying a group threshold.",
    ),
    (
        r"\b(?:sql|sqlite|select)\b.*\b(?:null|join)\b",
        "NULL needs IS NULL. COUNT(column) ignores NULL. A filter on right-side values in WHERE can remove unmatched LEFT JOIN rows.",
    ),
    (
        r"\b(?:python|list)\b.*\b(?:shallow|deepcopy|nested list|aliasing|copy)\b",
        "Assignment binds another name to the same object. A shallow copy shares nested mutable elements. Mutating a shared child (for example, calling a method on it) affects both views. Replacing a slot in the new outer list affects only that outer list.",
    ),
    (
        r"\b(?:bfs|breadth.first search|dijkstra)\b",
        "BFS minimizes edge count on an unweighted graph. Dijkstra requires nonnegative edge weights for its usual guarantee.",
    ),
    (
        r"\b(?:probability|sampling)\b.*\bwithout replacement\b",
        "After each draw update both the remaining population and remaining favorable outcomes. Multiply conditional probabilities for an ordered sequence.",
    ),
]


def concepts(question):
    return (
        checks(question)
        + [
            note
            for pattern, note in CONCEPTS
            if re.search(pattern, question, re.IGNORECASE | re.DOTALL)
        ][:2]
    )
