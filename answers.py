"""Small offline answers when the entire task matches a calculation or study note."""

import json
import re
from fractions import Fraction
from pathlib import Path

import precision
import study_checks
import study_notes

# A small static subset, filtered for single, widely used capital names.
CAPITALS = {
    k.casefold(): v
    for k, v in json.loads(
        Path(__file__).with_name("capitals.json").read_text(encoding="utf-8")
    )["capitals"].items()
}
ALIASES = {
    "uk": "united kingdom",
    "uae": "united arab emirates",
    "czech republic": "czechia",
    "türkiye": "turkey",
}
NUM = r"(?:\d{1,15}(?:\.\d{1,9})?)"
PREFIX = r"(?:(?:calculate|compute|find|what is|what's|how much is|tell me)(?: the)? )?"
UNITS = {
    "time": (
        ("s second seconds sec secs", 1),
        ("min minute minutes mins", 60),
        ("h hr hrs hour hours", 3600),
        ("d day days", 86400),
        ("wk week weeks", 604800),
    ),
    "length": (
        ("mm millimeter millimeters millimetre millimetres", 1),
        ("cm centimeter centimeters centimetre centimetres", 10),
        ("m meter meters metre metres", 1000),
        ("km kilometer kilometers kilometre kilometres", 1000000),
        ("inch inches", Fraction(254, 10)),
        ("ft foot feet", Fraction(3048, 10)),
        ("mi mile miles", 1609344),
    ),
    "mass": (
        ("mg milligram milligrams", 1),
        ("g gram grams", 1000),
        ("kg kilogram kilograms", 1000000),
    ),
    "volume": (
        ("ml milliliter milliliters millilitre millilitres", 1),
        ("l liter liters litre litres", 1000),
    ),
}
SCALE = {
    a: (k, scale, units.split()[0])
    for k, options in UNITS.items()
    for units, scale in options
    for a in units.split()
}


def measure(q):
    direct = re.fullmatch(
        rf"(?:convert |what is |what's |how much is )?({NUM}) *([a-z]+) (?:to|in|into|as) ([a-z]+)",
        q,
    )
    inverse = re.fullmatch(
        rf"how many ([a-z]+) (?:are (?:there )?)?in ({NUM}) *([a-z]+)", q
    )
    budget = re.fullmatch(
        rf"(?:(?:if )?i (?:have|study|practice|practise|spend) )?({NUM}) *(minutes?|hours?|mins?|hrs?) (?:per day|a day|daily) for (\d{{1,5}}) days?[.?, ]+(?:how many |total (?:in )?)(hours?|minutes?|seconds?)(?: (?:is that|in total|is this|do i have))?",
        q,
    )
    if budget:
        quantity, unit, days, out = budget.groups()
        count = Fraction(quantity) * int(days)
        working = (
            f"{quantity} × {days} = {precision.numeric_text(count)} {SCALE[unit][2]}"
        )
    elif direct or inverse:
        if direct:
            quantity, unit, out = direct.groups()
        else:
            out, quantity, unit = inverse.groups()
        count = Fraction(quantity)
        working = ""
    else:
        return None
    if unit not in SCALE or out not in SCALE or SCALE[unit][0] != SCALE[out][0]:
        return None
    value = count * SCALE[unit][1] / SCALE[out][1]
    text = with_unit(value, " " + SCALE[out][2])
    if not budget:
        return text
    if (
        out.startswith("hour")
        and value.denominator != 1
        and (value * 60).denominator == 1
    ):
        h, m = divmod(int(value * 60), 60)
        text = f"{h} h {m} min"
    return f"**{text}** in total.\n\n{working}."


def with_unit(number, unit):
    # Keep the unit on both sides when displaying a non-terminating decimal.
    return precision.numeric_text(number).replace(" ≈ ", unit + " ≈ ") + unit


def percentages(q):
    delta = re.fullmatch(
        rf"{PREFIX}(?:percent|percentage|%) (?:change|increase|decrease|growth|drop) from ({NUM}) to ({NUM})",
        q,
    )
    if delta:
        start, end = map(Fraction, delta.groups())
        if not start:
            return "Percentage change from zero is undefined because the starting value is the denominator."
        change = (end - start) * 100 / start
        direction = "increase" if change > 0 else "decrease" if change < 0 else "change"
        value = with_unit(abs(change), "%")
        return f"**{value} {direction}**\n\n({delta[2]} − {delta[1]}) ÷ {delta[1]} × 100 = {with_unit(change, '%')}"
    relation = re.fullmatch(
        rf"(?:what (?:percent|percentage|%) (?:is )?({NUM}) (?:out of|of)|({NUM}) is what (?:percent|percentage) of|({NUM}) out of) +({NUM})(?: (?:as a percentage|in percent|in percentage))?",
        q,
    )
    ratio = re.fullmatch(
        rf"({NUM}) */ *({NUM}) (?:as a percentage|in percent|in percentage)", q
    )
    if relation or ratio:
        if ratio:
            a, b = ratio.groups()
        else:
            a = relation[1] or relation[2] or relation[3]
            b = relation[4]
        if not Fraction(b):
            return "A percentage needs a nonzero total."
        pct = Fraction(a) * 100 / Fraction(b)
        return f"{with_unit(pct, '%')}\n\n{a} ÷ {b} × 100"
    price = re.fullmatch(rf"(increase|decrease|reduce) ({NUM}) by ({NUM}) *%", q)
    if price:
        start = Fraction(price[2])
        rate = Fraction(price[3])
        result = start * (1 + (1 if price[1] == "increase" else -1) * rate / 100)
        return precision.numeric_text(result)
    mean = re.fullmatch(
        rf"{PREFIX}(?:average|mean|sum) of (-?{NUM}(?: *, *-?{NUM}){{1,30}})",
        re.sub(r" *,? +and +", ", ", q),
    )
    if mean:
        a = [Fraction(x.strip()) for x in mean[1].split(",")]
        total = sum(a)
        return precision.numeric_text(total if "sum" in q else total / len(a))
    return None


def binary(q):
    if not re.fullmatch(
        r"(?:(?:explain|trace|show|perform|run|demonstrate|walk me through)(?: a)? )?binary search (?:for|to find) -?\d{1,15} (?:in|on) \[[0-9, -]+\](?: step by step)?",
        q,
    ):
        return None
    trace = study_checks.search_trace(q)
    if not trace:
        return None
    target = q.split(" in " if " in " in q else " on ")[0].split()[-1]
    pairs = re.findall(r"index (\d+) = (-?\d+)", trace)
    rows = []
    for i, (idx, n) in enumerate(pairs, 1):
        reason = (
            "found it"
            if int(n) == int(target)
            else "search right"
            if int(n) < int(target)
            else "search left"
        )
        rows.append(f"{i}. Index {idx} holds {n}. " + reason.capitalize() + ".")
    label = (
        f"Found {target} at zero-based index {pairs[-1][0]}."
        if "found at" in trace
        else f"{target} is absent. The search interval is empty."
    )
    return (
        "**"
        + label
        + "**\n\n"
        + "\n".join(rows)
        + "\n\nEach comparison removes half the remaining sorted range. Time is O(log n)."
    )


def python_range(q):
    call = re.fullmatch(
        r"(?:what (?:does|is|will) |(?:explain|evaluate|show) )?(?:python )?(?:list\()?range\( *(-?\d{1,10}(?: *, *-?\d{1,10}){0,2}) *\)(\))?(?: (?:return|produce|generate|in python))?",
        q,
    )
    if not call or ("list(" in q) != bool(call[2]):
        return None
    params = list(map(int, call[1].split(",")))
    if len(params) == 3 and params[2] == 0:
        return "Python raises ValueError because the step of a range cannot be zero."
    values = range(*params)
    sample = str(list(values[:18]))
    if len(values) > 18:
        sample = sample[:-1] + ", …]" + f" ({len(values)} values)"
    return f"`{sample}`\n\nPython's range starts at {values.start}, steps by {values.step} and excludes the stop value {values.stop}. The values above are shown as a list."


def local(question, mode):
    """Never override complex instructions, source-only work or an explicit deep request."""
    if (
        mode == "deep"
        or len(question) > 480
        or precision.ONLY_SOURCE.search(question)
        or precision.contract(question)
    ):
        return None
    # Uppercase prefixes can change SI magnitudes (e.g. Mm versus mm).
    if re.search(r"(?<![a-zA-Z])(?:M[mglL]|M[G]|K[gG]|[Mm][Ss])(?![a-zA-Z])", question):
        return None
    q = " ".join(question.casefold().split()).rstrip("?!").rstrip()
    q = re.sub(r"^please ", "", q)
    if q.endswith("."):
        q = q[:-1].rstrip()
    geo = re.fullmatch(
        r"(?:(?:what(?:'s| is)|name|tell me) (?:the )?)?capital(?: city)? of (?:the )?([a-zü ]{2,38}?)(?:[.?!, ]+(?:reply|answer|respond)(?: in| with)? (?:one word|just the name))?",
        q,
    )
    if geo:
        capital = CAPITALS.get(ALIASES.get(geo[1], geo[1]))
        if capital:
            return "geography", capital
    for fn in (percentages, measure, binary, python_range):
        if result := fn(q):
            return ("study" if fn in (binary, python_range) else "calculator"), result
    if result := study_notes.answer(q):
        return "study", result
    return None
