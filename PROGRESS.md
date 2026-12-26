# Development report and acceptance checks

## v1.3.0 · Offline English dictation

- The voice worker can align a recognized two-word wake phrase with buffered audio, recover a following command, show changing words, join phrases across brief pauses and return an editable draft. It only buffers the most recent four seconds while waiting for a wake phrase. Offline dictation has a one-minute limit.
- Optional Moonshine Base English uses a verified download and refines individual short phrases locally. The worker keeps the first pass if the second pass fails, changes digits or certain negatives, or differs greatly from a high-confidence result. A user can compare alternate readings. The model can still make mistakes.
- Local validation covered 114 unit tests, a smoke check and a Chromium run with a simulated Windows bridge. Checks cover live text, download controls, switching transcripts, rearming, cancellation, no automatic submission and fallback after errors.
- On a development set of 12 synthetic clips, the raw second pass made more word errors than the first. After adding disagreement checks, a separate [five-sentence comparison](tests/evaluate_speech.py) across four Flite voices gave 8 of 20 exact word sequences on the first pass and 14 of 20 on the final draft. These are small synthetic tests on Linux. They do not estimate a particular laptop microphone or speaker's accuracy.
- In a separate simulated wake test with four voices, three recognized the combined “Hey Orbit open calculator” command. None of 20 negative examples (including “Hey Robert”) activated the assistant in that run. Use the microphone button when wake detection misses a phrase. Windows CI checks a smaller synthetic set with the packaged worker.

## v1.2.0 · Faster routine answers and Windows startup

- Auto sends ordinary questions directly to the local model and reserves deeper reasoning for explicit study requests. Complete matches for calculations, introductory CS topics, sorted search traces and selected capital names can be answered offline. Each reply identifies its source. The Windows editor can preload an installed model while you type. The request contains no draft text.
- Settings has a separate Start with Windows switch. A fresh interactive setup selects this option. Silent setup still defaults to off. Existing users keep their choice. The check for a Windows-disabled entry is read-only. The installed launcher refreshes its own Installed apps version after an in-app update.
- Local validation covered 103 unit tests and Chromium checks for the startup and voice controls with a simulated Windows bridge, previews, Stop, chat switching, drafts, calculations and roadmaps. Windows CI exercises installation, sign-in launch, restore, version synchronization, speech and uninstall.
- The [response tests](docs/response-tests.md) compare v1.1.0 and three v1.2.0 runs. The seven local answers consistently finished under one second. Model requests still timed out in some runs. The results describe a small set of developer-selected prompts, with no claim of general parity with a hosted AI.

## v1.1.0 · Wake listening and Windows sign-in

- In v1.0, wake mode reset on exit and required an installed Windows English recognizer. This release adds an optional offline Vosk worker, input meter, keyboard dictation, automatic rearming, recovery after device errors and sleep, and saved startup, tray and speech settings. The installer and in-app controls are per user. Wake and startup are disabled initially.
- The command and voice engines are separate. The worker receives a fixed mode over a private process interface, loads a verified speech pack, reads the Windows default microphone and sends level readings and draft text to the desktop shell. The user still reviews each action. The fallback uses Windows speech.
- Local checks include 93 unit tests and Chromium UI runs with a simulated Windows bridge. Tests exercise audio levels, errors, pack integrity, one-time setup, dictation timeouts and the return to wake listening after a draft. The full chat tests also exercise Stop and switching tasks.
- In a small Linux test with four FFmpeg Flite voices, one early detector reacted to an unrelated command. The final replay with a complete wake phrase, pause and “open calculator” produced that draft for all four voices. The separate near-miss and ordinary speech clips did not wake the assistant in that run. These short synthetic tests do not predict accuracy for a particular speaker or room.
- The Windows release check installs the speech pack using the packaged interpreter, exercises the deployed decoder with test audio, verifies opt-in sign-in registration, simulates a hidden launch, restores the window and checks uninstall cleanup. See [build results](https://github.com/ProjecttLab/ORBIT/actions). The public update check uses v1.0.0 as the previous release.
- Device validation remains necessary for physical audio input and output, real Windows sign-in, lock and resume, false wakes and the laptop's battery and CPU use. Verify the input level with Test microphone, try a few wake commands and check that disabling the microphone stops listening. The supported workflow is wake phrase, chime, command, then user review.

## v1.0.0 · Integrated Windows assistant

Brain and Assistant share one window and the existing local database. Auto routes supported requests. The optional local planner can suggest editable text. Only a user-approved preview authorizes the stored steps. App commands and results use separate turns excluded from model context. No extra Python runtime dependency is needed.

### Validation

- The assistant tests use temporary folders. They cover cancellation, stale previews, repeated execution attempts, malformed proposals, missing steps, creation and export, filename restrictions, links, conflicting destinations, undo after restart, routine storage and daily reminders.
- The Chromium assistant checks simulate the Windows message bridge and app launches. They exercise the planner editor, preview cancellation, project creation, file search and reveal, undo, routines, reminders, dictation and speech controls. A separate chat test uses a stalled server to check Stop, draft preservation, deletion and recovery.
- With real local Qwen3 1.7B on a Linux CPU, a request for Python loop tutorials produced a YouTube search. An earlier planning prompt timed out during model loading. Another run left a placeholder in a reminder and omitted one action in a mixed-language request. The shorter prompt, validation and direct command shortcuts address those examples. A correct translation is never guaranteed. The tests also retrieved live English Wikipedia excerpts for binary search. A real-model browser check stopped a reply and answered Tokyo in a new request.
- The [Windows release workflow](https://github.com/ProjecttLab/ORBIT/actions) runs the unit suite, builds the installer and checks installation, shortcuts, the native window, tray setup, study progress, creation of a temporary Python project, update replacement and removal. The public updater workflow verifies the new download and a v0.4.0 backup separately.

### Checks that require a user device

1. On Windows, dictate “Open Calculator”. The draft should remain editable with no app launch. Cancel a preview and confirm Calculator stays closed. Repeat and approve it. Try “Hey Orbit” and the tray microphone switch. Confirm the microphone is released when disabled.
2. Select spoken replies, ask a short question and stop playback. Verify Windows language, voice and microphone availability. Check Ctrl + Alt + Space and a reminder after hiding the window. Reopen after an overdue reminder.
3. Review a screenshot of a non-sensitive desktop, media keys, sound, battery readings and any redirected Windows folders. Check GPU and RAM use with the smaller model before trying 4B. These hardware checks are outside the automated test results.

### Remaining scope

Live research is limited to Wikipedia excerpts and browser searches. General browser automation, full document analysis and generation, control of arbitrary programs, model fine-tuning and always-on service installation are outside this release.

## v0.4.0 · Answer quality and study checks

- Three complete runs of the 12-case text suite used the default local Qwen3 1.7B model. Two additional runs used ten other questions. See [evaluation, timing, answer logs and known failures](docs/text-evaluation.md). The tools and prompts changed. The model weights did not.
- Local arithmetic and order enumeration bypass Ollama for supported questions. The user can inspect a separate calculation for supported study examples. Python warnings cover a small set of problems. They cannot guarantee correctness.
- The app checks number-only, JSON and templated row output. The local profile name is optional. A temporary profile created with v0.3.1 retained its note, setting and study progress after opening with v0.4.0, v0.3.1 and v0.4.0 again.
- Browser checks cover copying code, rendering equations, preserving prices, blocking links in math, stopping a stalled request and opening a subsequent chat with real local Ollama.
- The installer and public download checks run separately on Windows. Use [Actions](https://github.com/ProjecttLab/ORBIT/actions) for their results.

## v0.3.1 · Public updater

ORBIT checks the repository's public GitHub release over HTTPS without a sign-in. The integration check reads real release assets, verifies the downloaded executable checksum and checks the backup.

## v0.3.0 · Study

- The Study form creates a roadmap in a new chat. Auto recognizes common learning goals, Deep study enables extended reasoning for tutoring, and Quick skips extra reasoning. SQLite stores progress with each roadmap.
- The test suite runs all 10 Python, 7 DSA and 6 SQL worked examples against their expected outputs. It tests schedule parsing, bad input, restart and deletion, hidden reasoning, direct fallback, malformed model output and cancellation during a generated plan. The app never executes example code.
- Chromium acceptance checks cover a 30-day Python plan, revealing an answer, saving the first step, reloading, resuming at step two, creating a 12-day SQL plan, stopping a quiz and deleting both chats. The guided plan appeared in under a second on two test runs. The Windows build also checks a greeting, ten Python steps and a progress change in the installed window.
- On a Linux CPU test instance, Qwen3 1.7B correctly explained range(2, 8, 2) with 2, 4, 6 and an excluded upper bound. First visible text took about 38 seconds and the answer finished in about 142 seconds. A revised two-stage networking plan took about 48 seconds. The first draft repeated questions as answers. New checks reject simple repetitions and hide text after a self-check question mark.
- Still to validate on the ASUS laptop are speed, power use and memory with both local models. Try a full lesson, compare Quick and Deep study, check the worked answer yourself, and confirm that Stop and reopening a saved plan work while offline. Model answers are not independently fact-checked.

## v0.2.1 · Windows installation and discovery

- First launch from a download or a previously portable update now opens Setup. The installed copy starts the assistant directly. Setup shows a welcome screen, registers a Start shortcut, desktop shortcut when selected, Windows Run command and per-user uninstall entry.
- The Windows release workflow checks the installed paths, shortcut targets and registry entries. On a clean Windows runner, Get-StartApps returned ORBIT with the ID ProjecttLab.ORBIT.Desktop. It also launches the installed window, simulates an update, exercises a first run through the compatibility download, and verifies uninstall.
- Personal Windows Search indexing and shortcuts still depend on the Windows account and device. Re-running Setup restores a missing shortcut.

## v0.2.0 · Windows desktop and cancellation

- Added an installable WinForms app using WebView2, a Start menu shortcut, an optional desktop shortcut, a per-user uninstaller and automatic shutdown. Existing data stays in the same SQLite file.
- Replaced the global busy lock with independently cancellable requests and a single model queue. Stop interrupts socket reads before headers and during streaming. A chat can be renamed, opened or deleted during inference. An interrupted turn offers Retry.
- A simple greeting is handled locally and labeled Quick reply. Model responses show elapsed time. The model stays warm for five minutes when possible.
- Automated checks cover blocked sockets, queue isolation, stale stop requests, active-chat deletion, feedback, memory and updates. Browser testing with Qwen3 1.7B on a cloud CPU confirmed cancellation, active-chat deletion and a subsequent working chat. It did not measure the ASUS laptop.
- Windows release checks install ORBIT in an isolated folder, launch its native window with a temporary database, send a greeting through the UI and uninstall. The separate private updater check uses the previous release and validates the new download and backup.
- Remaining device checks include timing Qwen on the laptop, verifying Start menu shortcuts and a real user session across restart. Project folders and summaries remain future work.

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
4. Check Updates with and without GitHub CLI access. A connection problem should leave chat usable. After the next stable release, back up the database, install the update, verify the new version, then reopen a saved chat. Confirm ORBIT.previous.exe exists. Test with an existing user profile before relying on automatic upgrades.

## Candidate roadmap

- 0.3.x · Refine study quality and performance, project folders and chat summaries.
- Future · Local text and PDF retrieval with page references.
- 0.4 · Opt-in live research with sources and a calculator.
- 0.5 · Voice and approved Windows shortcuts.
- 1.0 · Reliability, migration and privacy review after sustained testing.

Model fine-tuning is a separate research milestone. First collect deliberately reviewed examples locally, reserve evaluation questions, compare against an unmodified model, and check hardware requirements. Feedback in this release trains the response-style classifier only.
