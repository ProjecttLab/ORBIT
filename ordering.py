"""Finite ordering puzzles. Use a complete parse or leave the entire question to chat."""

import itertools
import math
import re
from dataclasses import dataclass

COUNTS = {
    word: n
    for n, word in enumerate(
        ["zero", "one", "two", "three", "four", "five", "six", "seven"]
    )
}
COUNTS.update({str(n): n for n in range(8)})
COUNTS.update(first=1, second=2, third=3, fourth=4, fifth=5, sixth=6, seventh=7)
HEADER = re.compile(
    r"(?:(?:order|arrange|schedule|sequence|items|people|tasks|talks|events|jobs|speakers|positions)[: ]+|"
    r"(\w+) (?:items|people|tasks|talks|events|jobs|speakers|positions)[: ]+)"
    r"([A-Za-z][\w-]*(?:(?:, ?(?:and )?| and )[A-Za-z][\w-]*){1,6})"
    r"(?: (?:each )?(?:occupy|take|have) one (?:slot|position)(?:,? (?:from )?1 (?:to|through) (\d+))?)?",
    re.IGNORECASE,
)
REQUEST = re.compile(
    r"(?:find|give|list|show|what (?:is|are)) (?:(?:all|every|the|a|possible|valid|legal|correct) )*(?:orders?|sequences?|arrangements?|solutions?|schedules?)(?: and (?:briefly )?(?:explain|justify)(?: why(?: there are no others| it works| it is unique)?)?)?",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Rule:
    subject: str
    relation: str
    other: str | None
    distance: int | None
    negate: bool

    def matches(self, positions):
        left = positions[self.subject]
        delta = left - positions[self.other] if self.other else left
        if self.relation == "before":
            ok = delta < 0 if self.distance is None else delta == -self.distance
        elif self.relation == "after":
            ok = delta > 0 if self.distance is None else delta == self.distance
        elif self.relation == "adjacent":
            ok = abs(delta) == 1
        else:
            ok = left == self.distance
        return ok != self.negate


def parse_rule(text, names):
    parts = re.fullmatch(
        r"([\w-]+) (?:(?:is|comes|runs|goes|must be|must come) )?(not )?(.+)",
        text,
        re.IGNORECASE,
    )
    if not parts or parts[1] not in names:
        return None
    subject, negative, predicate = parts.groups()
    rel = re.fullmatch(
        r"(?:(immediately|directly) |(?:exactly )?(\w+) (?:slots?|places?|positions?) )?(before|after) ([\w-]+)",
        predicate,
        re.IGNORECASE,
    )
    if rel and rel[4] in names:
        if rel[2] and not COUNTS.get(rel[2].lower()):
            return None
        offset = 1 if rel[1] else COUNTS.get((rel[2] or "").lower())
        return Rule(subject, rel[3].lower(), rel[4], offset, bool(negative))
    adjacent = re.fullmatch(
        r"(?:next to|adjacent to|beside) ([\w-]+)", predicate, re.IGNORECASE
    )
    if adjacent and adjacent[1] in names:
        return Rule(subject, "adjacent", adjacent[1], None, bool(negative))
    position = re.fullmatch(
        r"(?:(?:in |at )?(?:position |slot )?)?(\w+)", predicate, re.IGNORECASE
    )
    if position:
        label = position[1].lower()
        index = len(names) if label == "last" else COUNTS.get(label)
        if index and index <= len(names):
            return Rule(subject, "fixed", None, index, bool(negative))
    return None


def solve(question):
    if len(question) > 700:
        return None
    lines = [" ".join(t.split()) for t in re.split(r"[.;?\n]", question) if t.strip()]
    if not 2 <= len(lines) <= 14:
        return None
    header = HEADER.fullmatch(lines.pop(0))
    if not header:
        return None
    names = re.split(r", ?(?:and )?| and ", header[2], flags=re.IGNORECASE)
    n = len(names)
    if len({t.casefold() for t in names}) != n or any(
        t.casefold() in {"or", "and", "not", "if", "then"} for t in names
    ):
        return None
    if header[1] and COUNTS.get(header[1].lower()) != n:
        return None
    if header[3] and header[3] != str(n):
        return None
    if REQUEST.fullmatch(lines[-1]):
        lines.pop()
    if not lines:
        return None
    rules = [parse_rule(line, names) for line in lines]
    if None in rules:
        return None
    counts = [0] * len(rules)
    matches = []
    for order in itertools.permutations(names):
        positions = {label: i for i, label in enumerate(order, 1)}
        for i, rule in enumerate(rules):
            if not rule.matches(positions):
                break
            counts[i] += 1
        else:
            matches.append(order)
    count = len(matches)
    if not count:
        answer = "No order satisfies every condition."
    elif count == 1:
        answer = "Only valid order: " + " → ".join(matches[0])
    else:
        if count > 50:
            return None
        answer = f"{count} valid orders:\n" + "\n".join(
            " → ".join(order) for order in matches
        )
    trail = "\n".join(
        f"- {line}: {left} remaining" for line, left in zip(lines, counts)
    )
    return f"{answer}\n\nI checked all {math.factorial(n)} permutations, placing each item once. Applying each rule in sequence left these counts:\n{trail}"
