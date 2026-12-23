"""Small, bounded reference calculations for study questions. No code execution."""

import ast
import re
from fractions import Fraction

from precision import numeric_text


def search_trace(question):
    """Trace standard exact binary search on one explicit ascending integer list."""
    if not re.search(r"\bbinary[ _]search\b", question, re.IGNORECASE) or re.search(
        r"\b(?:descending|upper|lower bound|one.based|1.based|round up|ceiling|rotated|bisect|leftmost|rightmost)\b",
        question,
        re.IGNORECASE,
    ):
        return ""
    arrays = re.findall(r"\[\s*(-?\d{1,15}(?:\s*,\s*-?\d{1,15}){0,99})\s*\]", question)
    targets = re.findall(
        r"\b(?:find|search for|look for|locate|target(?: is| of)?|key(?: is| of)?)[ :=]+(-?\d{1,15})(?!\w|\.\d)",
        question,
        re.IGNORECASE,
    )
    if len(arrays) != 1 or len(targets) != 1:
        return ""
    numbers = [int(n) for n in arrays[0].split(",")]
    if numbers != sorted(numbers):
        return ""
    target = int(targets[0])
    lo, hi = 0, len(numbers) - 1
    checks = []
    while lo <= hi:
        mid = (lo + hi) // 2
        x = numbers[mid]
        checks.append(f"index {mid} = {x}")
        if x == target:
            outcome = f"found at zero-based index {mid}"
            break
        if x < target:
            lo = mid + 1
        else:
            hi = mid - 1
    else:
        outcome = "absent"
    return (
        f"Checked trace (inclusive bounds, round down) for {target}: "
        + " → ".join(checks)
        + ". Result: "
        + outcome
        + "."
    )


def group_stats(question):
    """Summarize explicit SQL example rows of the form ('category', integer)."""
    if not (
        re.search(r"\b(?:SQL|SQLite|SELECT|query)\b", question, re.IGNORECASE)
        and re.search(
            r"\b(?:avg|average|sum|group|mean|total)\b", question, re.IGNORECASE
        )
    ):
        return ""
    pair = r"""\(\s*['"][\w .-]{1,30}['"]\s*,\s*-?\d{1,12}\s*\)"""
    blocks = re.findall(rf"{pair}(?:\s*,\s*{pair})+", question)
    if (
        len(blocks) != 1
        or len(blocks[0]) > 1200
        or re.search(r"\bNULL\b", question, re.IGNORECASE)
    ):
        return ""
    rows = re.findall(
        r"""\(\s*['"]([\w .-]{1,30})['"]\s*,\s*(-?\d{1,12})\s*\)""", blocks[0]
    )
    # Skip partial lists if a row uses another type or syntax.
    if (
        question.count("(") > len(rows) + 1
        or len(rows) > 32
        or re.search(r"""\(\s*['"]""", question.replace(blocks[0], ""))
    ):
        return ""
    groups = {}
    for key, n in rows:
        groups.setdefault(key, []).append(int(n))
    if len(groups) > 8:
        return ""
    stats = []
    for group, values in groups.items():
        total = sum(values)
        mean = Fraction(total, len(values))
        stats.append(
            f"{group!r} count={len(values)}, sum={total}, avg={numeric_text(mean)}"
        )
    return (
        "Checked group aggregates for all the supplied example rows (before filtering): "
        + "; ".join(stats)
        + ". Apply any HAVING condition to these results before showing the output."
    )


def time_budget(question):
    if not re.search(r"\bsessions?\b", question, re.IGNORECASE):
        return ""
    times = re.findall(r"\b(\d{1,3})[ -]?min(?:ute)?s?\b", question, re.IGNORECASE)
    if len(times) != 1 or not 5 <= int(times[0]) <= 240:
        return ""
    n = int(times[0])
    return f"If budgeting {n} minutes per session, one valid split is {n // 5} minutes of review, {n - 2 * (n // 5)} minutes of guided practice and {n // 5} minutes of independent exercises."


def distinct_examples(question):
    """Use the distinct values of small example inputs to check ranking exercises."""
    if not re.search(
        r"\b(?:distinct|unique)\b", question, re.IGNORECASE
    ) or not re.search(
        r"\b(?:largest|smallest|rank|maximum|minimum)\b", question, re.IGNORECASE
    ):
        return ""
    arrays = re.findall(
        r"\[(?:\s*-?\d{1,12}(?:\s*,\s*-?\d{1,12}){0,11})?\s*\]", question
    )
    if not arrays or len(arrays) > 8 or question.count("[") != len(arrays):
        return ""
    descending = bool(re.search(r"\b(?:largest|maximum)\b", question, re.IGNORECASE))
    order = "descending" if descending else "ascending"
    samples = []
    for arr in arrays:
        values = {int(x) for x in re.findall(r"-?\d+", arr)}
        samples.append(f"{arr} → {sorted(values, reverse=descending)}")
    return (
        f"Reference only for checking examples. Distinct values in {order} order: "
        + "; ".join(samples)
        + ". Respect any limits on the requested algorithm itself."
    )


def trace_for_prompt(question):
    """Keep exact intermediate values near the question in small model contexts."""
    if not (trace := search_trace(question) or python_list_trace(question)):
        return ""
    return (
        "\n\nLocal trace for this input:\n"
        + trace
        + "\nUse the complete result above exactly in your answer, including the last step. "
        "Explain it briefly. Follow the requested length, examples and format."
    )


def checks(question):
    return [
        s
        for fn in (
            search_trace,
            group_stats,
            column_stats,
            time_budget,
            distinct_examples,
            python_list_trace,
        )
        if (s := fn(question))
    ]


def python_list_trace(question):
    """Track shared list defaults for a tiny, literal-only subset of Python.

    Read syntax, never run the snippet. Require a single plain function that
    appends its first argument to a list and returns it, then literal calls.
    """
    start = re.search(r"^def [a-zA-Z_]\w*\(", question, re.MULTILINE)
    if not start or "append(" not in question or question.count("def ") != 1:
        return ""
    if question[: start.start()].rstrip().split("\n")[-1].lstrip().startswith("@"):
        return ""
    source = question[start.start() :].split("```")[0].strip()
    if len(source) > 1600:
        return ""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return ""
    if not 2 <= len(tree.body) <= 13:
        return ""
    fn, *calls = tree.body
    if (
        not isinstance(fn, ast.FunctionDef)
        or fn.decorator_list
        or len(fn.body) != 2
        or fn.name == "print"
    ):
        return ""
    args = fn.args
    if (
        args.posonlyargs
        or args.kwonlyargs
        or args.vararg
        or args.kwarg
        or len(args.args) != 2
        or len(args.defaults) != 1
        or not isinstance(args.defaults[0], ast.List)
        or any(a.annotation for a in args.args)
        or fn.returns
        or getattr(fn, "type_params", None)
    ):
        return ""
    item, container = (a.arg for a in args.args)
    if item == container:
        return ""

    def named(node, expected):
        return isinstance(node, ast.Name) and node.id == expected

    step, ret = fn.body
    if not (
        isinstance(step, ast.Expr)
        and isinstance(step.value, ast.Call)
        and isinstance(step.value.func, ast.Attribute)
        and step.value.func.attr == "append"
        and named(step.value.func.value, container)
        and len(step.value.args) == 1
        and named(step.value.args[0], item)
        and not step.value.keywords
        and isinstance(ret, ast.Return)
        and named(ret.value, container)
    ):
        return ""

    def literal_list(node):
        if not isinstance(node, ast.List) or len(node.elts) > 12:
            return None
        if any(
            not isinstance(x, ast.Constant) or type(x.value) != int or x.value > 10**12
            for x in node.elts
        ):
            return None
        return [x.value for x in node.elts]

    shared = literal_list(args.defaults[0])
    if shared is None:
        return ""
    log = []
    for stmt in calls:
        if not isinstance(stmt, ast.Expr) or not isinstance(stmt.value, ast.Call):
            return ""
        call = stmt.value
        output = named(call.func, "print")
        if output:
            if (
                len(call.args) != 1
                or call.keywords
                or not isinstance(call.args[0], ast.Call)
            ):
                return ""
            call = call.args[0]
        if not (
            named(call.func, fn.name)
            and not call.keywords
            and len(call.args) in (1, 2)
            and isinstance(call.args[0], ast.Constant)
            and type(call.args[0].value) == int
            and call.args[0].value <= 10**12
        ):
            return ""
        values = shared if len(call.args) == 1 else literal_list(call.args[1])
        if values is None:
            return ""
        values.append(call.args[0].value)
        label = "shared default" if values is shared else "separate argument"
        log.append(f"{label} {'prints' if output else 'returns'} {values!r}")
    trace = "; ".join(log)
    if len(trace) > 650:
        return ""
    return f"Static trace of the original calls, in order: {trace}. The corrected signature should use {container}=None with an 'if {container} is None:' guard before appending."


def column_stats(question):
    """Summarize unambiguous single-column numeric examples with SQL NULLs."""
    if not re.search(r"\b(?:SELECT|SQL)\b", question, re.IGNORECASE):
        return ""
    token = r"(?:-?\d{1,12}|NULL)"
    columns = re.findall(
        rf"\bvalues?\s*:?\s*({token}(?:\s*,\s*{token}){{1,31}})(?=\s*(?:,?\s+(?:what|find|calculate|give|return|select)\b|[?!.](?!\d)|$))",
        question,
        re.IGNORECASE,
    )
    if len(columns) != 1:
        return ""
    items = columns[0].split(",")
    nums = [int(x) for x in items if x.strip().upper() != "NULL"]
    return f"Before filtering, COUNT(*)={len(items)}, COUNT(column)={len(nums)}, SUM(column)={sum(nums) if nums else 'NULL'}. COUNT(*) includes NULL rows. Other aggregates here skip NULL."


def review_python(answer):
    """Flag a few visible problems in complete Python examples. Never run model code."""
    if "```" not in answer or len(answer) > 20000:
        return ""
    for block in re.findall(
        r"```(?:py|python3?)\s*\n([\s\S]*?)```", answer, re.IGNORECASE
    )[:6]:
        if len(block) > 6000:
            continue
        try:
            tree = ast.parse(block)
        except SyntaxError as exc:
            return f"Python syntax check failed near line {exc.lineno or 1} of a code block. Check indentation and whether the example is complete."
        except (ValueError, RecursionError):
            continue
        for scope in ast.walk(tree):
            if not isinstance(
                scope, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef)
            ):
                continue
            # Only diagnose a direct comparison in the very first loop test.
            # Skip expressions with guards or intervening assignments.
            missing = set()
            for stmt in scope.body:
                check = stmt
                if (
                    isinstance(stmt, ast.Assign)
                    and len(stmt.targets) == 1
                    and isinstance(stmt.targets[0], ast.Name)
                ):
                    name = stmt.targets[0].id
                    if (
                        isinstance(stmt.value, ast.Constant)
                        and stmt.value.value is None
                    ):
                        missing.add(name)
                    else:
                        missing.discard(name)
                    continue
                if isinstance(stmt, ast.For):
                    if not isinstance(stmt.target, ast.Name) or not isinstance(
                        stmt.iter, ast.Name
                    ):
                        missing.clear()
                        continue
                    missing.discard(stmt.target.id)
                    check = stmt.body[0]
                if isinstance(check, (ast.If, ast.While)) and isinstance(
                    check.test, ast.Compare
                ):
                    test = check.test
                    if len(test.ops) == 1 and isinstance(
                        test.ops[0], (ast.Lt, ast.Gt, ast.LtE, ast.GtE)
                    ):
                        for node in (test.left, test.comparators[0]):
                            if isinstance(node, ast.Name) and node.id in missing:
                                return f"On line {test.lineno}, {node.id} starts as None. Ordering a number against None can raise TypeError. Check for None before comparing."
                missing.clear()
    return ""
