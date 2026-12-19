# Development report and acceptance checks

## v0.1.0 · ORBIT Brain

Implemented local Ollama streaming, saved chats, text search, renaming, deletion, bounded context, editable memory, local response preference training, related chat lookup, model downloads, benchmark history, the Windows launcher and private GitHub release checks. Updates preserve user data and keep one executable backup.

### Tested

- Twelve standard library tests cover chat persistence and search, memory, the learning switch, feedback deletion, benchmark isolation, request authentication, model availability, cancellation, interrupted streams, limits, version comparison and simulated upgrade integrity.
- Linux Chromium and Ollama with Qwen3 1.7B were used for a real local chat. A temporary memory about a preferred programming language was included and the model replied correctly. The history reopened with its feedback label intact.
- One warm benchmark in the Linux test environment returned first text in 1.62 seconds and generated 128 tokens at 5.2 tokens per second. This was a cloud CPU test, not an ASUS GPU measurement.
- The v0.1.0 Windows release passed the tests and packaged smoke check, including extraction, core imports, SQLite and loopback server creation. See [the Windows build](https://github.com/ProjecttLab/ORBIT/actions/runs/50523243233). The separate Check private updater workflow uses a temporary placeholder as the old executable, downloads the real release, and checks replacement and backup. It never launches the download.

### Still to validate on the ASUS laptop

1. Start the released executable from a writable folder. Check that a dedicated window opens and Ollama is detected. Once the local model is available, disconnect the network and ask three questions. Pass if responses stream and the window remains interactive.
2. Reopen the app. Verify the old conversation survives, can be found, renamed and deleted. Add a memory and check the response. Label an answer and try a similar question. Clear the example. AI adherence varies. Check that the label is gone.
3. Compare each model twice in Benchmarks. Initial targets for the second run are first text within five seconds and at least eight generated tokens per second. Record GPU memory, RAM and CPU from Task Manager. Favor responsiveness and useful answers over model size. These are goals, not measured laptop performance.
4. Check Updates with and without GitHub CLI access. A connection problem should leave chat usable. After the next stable release, back up the database, install the update, verify the new version, then reopen a saved chat. Confirm ORBIT.previous.exe exists. A live version-to-version upgrade is pending a second release.

## Candidate roadmap

- 0.2 · Fix issues from laptop tests, project folders and chat summaries.
- 0.3 · Local text and PDF retrieval with page references.
- 0.4 · Opt-in live research with sources and a calculator.
- 0.5 · Voice and approved Windows shortcuts.
- 1.0 · Reliability, migration and privacy review after sustained testing.

Model fine-tuning is a separate research milestone. First collect deliberately reviewed examples locally, reserve evaluation questions, compare against an unmodified model, and check hardware requirements. Feedback in this release trains the response-style classifier only.
