"""Reviewed definitions and tiny examples for unambiguous introductory study prompts."""

import re

# Short entries are intentionally self-contained. Longer questions should go to the model.
NOTES = {
    "algorithm": (
        "An algorithm is a finite set of steps for solving a problem.",
        "To find the largest number, start with the first and keep the larger value at each comparison.",
    ),
    "variable in python": (
        "A Python variable is a name that refers to an object.",
        "After `score = 8`, the expression `score + 2` gives 10.",
    ),
    "function in python": (
        "A function packages a reusable calculation or action and can return a value to its caller.",
        "The function `def double(x): return 2 * x` makes `double(4)` return 8.",
    ),
    "list in python": (
        "A Python list is an ordered sequence you can change after creating it.",
        "With `scores = [6, 8]`, calling `scores.append(9)` changes it to `[6, 8, 9]`.",
    ),
    "tuple in python": (
        "A tuple is an ordered sequence whose slots cannot be reassigned. An object inside a tuple can still be mutable.",
        "For `point = (3, 4)`, `point[0]` gives 3 and `point[0] = 7` raises TypeError.",
    ),
    "dictionary in python": (
        "A dictionary stores values under unique, hashable keys.",
        'With `scores = {"Asha": 85}`, `scores["Asha"]` gives 85.',
    ),
    "set in python": (
        "A set is an unordered collection of distinct, hashable elements.",
        "`len({4, 4, 9})` gives 2 because 4 appears only once in the set.",
    ),
    "recursion": (
        "Recursion solves a problem by calling the same function on a smaller case. A base case stops the calls.",
        "To sum 1 through 3, use `S(n) = n + S(n − 1)` with `S(0) = 0`. Then `S(3) = 3 + 2 + 1 + 0 = 6`.",
    ),
    "stack": (
        "A stack removes the most recently added item first (LIFO).",
        "Push A, then B. The next pop returns B, like undoing your latest edit.",
    ),
    "queue": (
        "A standard queue removes the oldest waiting item first (FIFO).",
        "If jobs A and B arrive in that order, A is served first.",
    ),
    "linked list": (
        "A linked list is a sequence of nodes connected by references.",
        "In `A → B → C`, inserting X after A only requires changing links to make `A → X → B → C`.",
    ),
    "hash map": (
        "A hash map uses a hash of a key to locate its value. Lookups typically take O(1) time on average and can take O(n) in the worst case.",
        "Use a student ID as the key and a score as the value.",
    ),
    "time complexity": (
        "Time complexity describes how the work an algorithm does grows with input size.",
        "Examining every item in a list of n elements once takes O(n) time.",
    ),
    "space complexity": (
        "Space complexity measures how memory requirements grow with input size.",
        "Adding numbers using one running total takes O(1) extra space under the usual fixed-width arithmetic assumption.",
    ),
    "dynamic programming": (
        "Dynamic programming solves overlapping subproblems once and reuses their results.",
        "For stairs climbed one or two at a time, the number of ways to reach step n is the sum for steps n−1 and n−2. Starting with 1 way at step 0 and 1 at step 1 gives 3 ways at step 3.",
    ),
    "primary key": (
        "A primary key uniquely identifies each row of a table. In standard SQL its columns cannot be NULL.",
        "A student ID can be the primary key even if several students share a name.",
    ),
    "foreign key": (
        "A foreign key links columns in one table to a unique or primary key in a referenced table.",
        "A non-null enrollment.student_id must match an existing student ID when the constraint is enforced.",
    ),
    "sql": (
        "SQL is a language for querying and managing data in relational databases.",
        "`SELECT name FROM students WHERE score >= 70` returns the names of students who scored at least 70.",
    ),
    "database": (
        "A database is an organized collection of data that can be stored, searched and updated.",
        "A college database might link students to courses through an enrollments table.",
    ),
    "compiler": (
        "A compiler translates a program from one language into another representation, such as machine code or bytecode.",
        "For example, the Java compiler turns a Java source file into bytecode that the Java Virtual Machine can run.",
    ),
    "operating system": (
        "An operating system manages hardware resources and provides services to applications.",
        "When two apps are open, the operating system schedules their CPU time and manages their memory.",
    ),
    "api": (
        "An API is a defined way for software components to request data or operations from each other.",
        "A weather app can send a city name to a weather API and receive the forecast.",
    ),
    "ram": (
        "RAM is fast working memory that holds programs and data currently in use. Ordinary RAM loses its contents when power is removed.",
        "An open document uses RAM while a saved copy stays on storage.",
    ),
    "machine learning": (
        "Machine learning uses examples to fit a model that makes predictions or decisions on new data.",
        "A spam filter learns patterns from emails labeled spam or legitimate.",
    ),
    "overfitting": (
        "Overfitting happens when a model learns patterns specific to the training examples that do not generalize well.",
        "High training accuracy together with low validation accuracy can be a warning sign.",
    ),
}
COMPARISONS = {
    ("list", "tuple"): (
        "In Python, a **list** can change after creation. A **tuple** keeps the same items in the same positions, although a mutable item inside it can still change.",
        "Use a list such as `[70, 85]` for scores you will append to. Use a tuple such as `(3, 4)` for a fixed coordinate.",
    ),
    ("list", "set"): (
        "A Python **list** preserves order and duplicates. A **set** holds distinct, hashable elements without positional indexing.",
        "`len([2, 2, 4])` is 3 and `len({2, 2, 4})` is 2.",
    ),
    ("stack", "queue"): (
        "A **stack** returns the newest item first (LIFO). A standard **queue** returns the oldest first (FIFO).",
        "Add A followed by B. A stack returns B first and a queue returns A first.",
    ),
    ("where", "having"): (
        "In SQL, **WHERE** filters individual rows before grouping. **HAVING** filters groups after aggregation.",
        "`WHERE score >= 70` keeps qualifying scores. `HAVING AVG(score) >= 70` keeps groups whose average qualifies.",
    ),
    ("primary key", "foreign key"): (
        "A **primary key** identifies a row in its own table. A **foreign key** references a key in another table or the same table.",
        "students.id identifies a student. enrollments.student_id references that ID and may occur in many enrollment rows.",
    ),
    ("compiler", "interpreter"): (
        "A **compiler** translates a program to another representation. An **interpreter** carries out instructions as it processes them.",
        "Many runtimes use both. CPython compiles source to bytecode and interprets the bytecode.",
    ),
    ("process", "thread"): (
        "A **process** has its own address space. **Threads** in one process share that address space but have separate stacks and execution state.",
        "A desktop app can run a background calculation on a worker thread while its main thread handles clicks.",
    ),
    ("ram", "rom"): (
        "Ordinary **RAM** is volatile working memory. **ROM** retains its contents without power and is intended mainly for reading.",
        "Running apps use RAM. Some devices hold startup instructions in ROM or flash memory.",
    ),
    ("bfs", "dfs"): (
        "**BFS** explores one distance level at a time with a queue. **DFS** follows a path deeply before backtracking using a stack or recursion.",
        "BFS finds a shortest path by edge count in an unweighted graph. DFS is useful for exploring connected components.",
    ),
}
ALIAS = {
    "python list": "list in python",
    "python function": "function in python",
    "python tuple": "tuple in python",
    "python dictionary": "dictionary in python",
    "python set": "set in python",
    "python variable": "variable in python",
    "recursion in programming": "recursion",
    "recursion in dsa": "recursion",
    "hashmap": "hash map",
    "primary key in sql": "primary key",
    "foreign key in sql": "foreign key",
    "fifo queue": "queue",
    "lifo stack": "stack",
}


def answer(text):
    if len(text) > 150:
        return None
    # Accept whole requests. Never discard qualifiers, supplied examples or formats.
    body = re.sub(
        r"(?:[.?, ]+(?:(?:give|show)(?: me)? |with )(?:a |an |one )?(?:short |simple |small )?example| in simple (?:words|terms|english))$",
        "",
        text,
    ).strip(" .?")
    m = re.fullmatch(
        r"(?:what is|what's|define|explain|what do you mean by) (?:a |an |the )?([a-z ]{2,48})",
        body,
    )
    entry = None
    if m:
        key = m[1]
        entry = NOTES.get(ALIAS.get(key, key))
    if not entry:
        contrast = re.fullmatch(
            r"(?:(?:explain |what is |what's )?(?:the )?difference between |compare )?(?:a |an )?([a-z ]{1,15}?) (vs\.?|versus|and|with) (?:a |an )?([a-z ]{1,15}?)(?: in (python|sql|dsa|dbms))?",
            body,
        )
        if not contrast:
            return None
        if (
            contrast[2] in ("and", "with")
            and "difference between " not in body
            and not body.startswith("compare ")
        ):
            return None
        # Only answer a comparison in a subject covered by that exact example.
        normalize = {
            "lists": "list",
            "tuples": "tuple",
            "sets": "set",
            "queues": "queue",
            "stacks": "stack",
            "processes": "process",
            "threads": "thread",
            "compilers": "compiler",
            "interpreters": "interpreter",
        }
        a, b = (normalize.get(w, w) for w in (contrast[1], contrast[3]))
        domains = {
            "python": {"list", "tuple", "set"},
            "sql": {"where", "having", "primary key", "foreign key"},
            "dbms": {"where", "having", "primary key", "foreign key"},
            "dsa": {"stack", "queue", "bfs", "dfs"},
        }
        if contrast[4] and not {a, b} <= domains[contrast[4]]:
            return None
        entry = COMPARISONS.get((a, b)) or COMPARISONS.get((b, a))
    if not entry:
        return None
    return "\n\n".join(entry)
