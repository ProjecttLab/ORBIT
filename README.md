# ORBIT · Windows x64

**[Download the Windows installer](https://github.com/ProjecttLab/ORBIT/releases/latest/download/ORBIT-Setup.exe)** · [Releases](https://github.com/ProjecttLab/ORBIT/releases/latest)

One Windows app for local chat, study and computer tasks. ORBIT Brain handles questions, memory and roadmaps. ORBIT Assistant can open apps, find files, create projects and set reminders. You review actions before they run. Built-in commands work without an AI model.

![ORBIT Brain chat window](docs/orbit.png)

## Install on Windows 10 or 11 x64

1. Close the old ORBIT window. If v0.1.0 is stuck, restart Windows once to free the old session. Your chats, preferences and models remain in place.
2. Download **ORBIT-Setup.exe** from [the latest release](https://github.com/ProjecttLab/ORBIT/releases/latest) and run it. Select **Next**, **Install**, then **Finish**. On a fresh interactive installation, **Start ORBIT in the tray when I sign in to Windows** is selected. Clear it to opt out. You can also choose a desktop shortcut. The recommended location is `%LOCALAPPDATA%\Programs\ORBIT`.
3. The files are not Microsoft Authenticode signed. Windows may show an unknown publisher warning. Check the source and compare the output of `Get-FileHash .\ORBIT-Setup.exe -Algorithm SHA256` in PowerShell against SHA256SUMS.txt on that release. Follow your device security settings.
4. Open **ORBIT** in the Start menu. Its Windows window uses [Microsoft WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) (included with Windows 11) and .NET Framework 4.8. No browser window or separate Python installation is needed. After setup you can remove the downloaded installer. Uninstall through Settings → Apps → Installed apps. Chats, settings and Ollama models are preserved.
5. Try “hello”. For AI answers, install and open [Ollama for Windows](https://ollama.com/download/windows) if needed. Click the model name and select Qwen3 1.7B (about 1.4 GB) to start. Already installed models are reused. Compare the 4B model (about 2.5 GB) using Benchmarks if desired. A 4 GB GPU may require CPU offload. Performance varies with available memory and laptop power settings.
6. Use **Updates → Check for updates → Download and restart**. From v0.3.1 onward no GitHub login or CLI is required. If an older updater fails, close ORBIT and run the latest installer once over your existing copy.

## Find ORBIT in Windows

Press the Windows key and type **ORBIT**. You can also press **Win + R**, type `ORBIT`, and press Enter. Setup registers the app for your Windows account and adds it to **Settings → Apps → Installed apps**.

If Start search has not updated yet, press **Win + R**, type `shell:Programs`, and open **ORBIT**. If the shortcut is missing, close ORBIT and run **ORBIT-Setup.exe** again using the same Windows account. Setup recreates the shortcut while preserving conversations and local models.

A portable copy from v0.1.0 or v0.2.0 may only exist in Downloads. Starting in v0.2.1, the compatibility download named **ORBIT.exe** opens the same setup wizard when launched outside the registered install location. Complete Setup once. Start the installed copy from Start thereafter. The installer and any old standalone download can be removed from Downloads after checking the Start shortcut. Leave the copy in the installation folder in place.

## Use the Windows assistant

Click **Assistant** in the sidebar for a new command or choose a mode above your current conversation. **Auto** recognizes supported PC tasks and passes other messages to Brain. **Chat** keeps typed messages in conversation. **Assistant** checks commands and shows help if it cannot plan one. **Actions** opens examples, reminders, routines, voice settings and recent Downloads moves.

![Assistant with shortcuts, voice and routines](docs/assistant.png)

1. Try **Open Calculator then remind me in 25 minutes to take a break**. Check both steps in **Review actions** and click **Run 2 steps**. Use **Cancel** to change your request. A preview expires after three minutes and only works once.
2. Choose **Save routine** from a preview to keep a sequence. **Routines → Review** creates a fresh preview each time. A request can have up to six steps. Use “then” to separate them. Stop skips remaining steps. It cannot reverse finished actions or interrupt every Windows call.
3. For other wording, click **Plan with AI**, enter the task and select **Suggest commands**. ORBIT tries its built-in commands first. For unfamiliar requests it sends only that task to your local Ollama model. You can stop it while it works. Edit the suggestion and verify the names, times and number of steps before approving. AI can omit or invent details. The model cannot run a command itself.

| Try typing | What happens after approval |
| --- | --- |
| Open the game called Minecraft Launcher | Looks for the installed title in Windows Start. Some Steam shortcuts also work. Use the exact display name. |
| Open WhatsApp | Tries the installed app first. The preview shows WhatsApp Web when the app is unavailable. |
| Open Gmail and find emails from Aman | Opens a sender search in Gmail in the default browser. Sign in if needed and check the account. |
| Open YouTube and play a Python tutorial | Opens results so you can select the video to play. |
| Open VS Code and write a Python function to reverse a list | After approval, asks your selected local Ollama model for a draft. Opens a new text file in Documents with VS Code. Review it and use Save As to choose a source extension. |
| Open VS Code then open GitHub | Launches an installed app and opens a website in your browser. Actions lists the supported apps. |
| Find my resume in Documents | Searches file names. Click Show beside a numbered match to select it in Explorer. |
| Create a Python project called First on Desktop | Creates a folder with main.py and README.md. Running Python is up to you. |
| Explain Python functions and create a practice file on my desktop | Creates practice.py and then sends the question to Brain. One Brain question can accompany a plan. It runs last. |
| Save last reply as Revision.md in Documents | Copies your most recent completed Brain answer from the current chat. |
| Create a note called Ideas containing Build a website in Documents | Writes a new text note. |
| Organize my Downloads | Shows eligible files and category folders. After a move, open Actions → Review undo. |
| Remind me daily at 7 PM to practise SQL | Schedules a daily reminder. Reminders has Done, Snooze and Remove controls. |
| Calculator kholo aur 15 minute baad mujhe paani peene ki yaad dilao | Recognizes a limited typed Hindi-English shortcut for opening an app and setting a reminder. |
| Research binary search | Sends the topic to English Wikipedia and shows up to three introductory excerpts and links. This requires internet access. |
| Search YouTube for Python loops | Opens a search in your browser. Google, GitHub and Wikipedia searches are also supported. |
| System status | Shows time and disk space, with RAM and battery when available. |
| Open Bluetooth settings | Opens a Windows page for you to review. You control the setting. |
| Volume down | Sends one media key. Also try Toggle mute or Next track. |
| Take a screenshot | Saves a PNG of the primary screen, including visible private information, in Pictures. |

### Voice, Windows startup and reminders

**Already installed?** After updating, open **Settings → Start with Windows** and turn it on. Updates keep your existing choice. If Windows has disabled ORBIT, choose **Open Startup apps** and allow ORBIT there. Sign out and back in to check. Look in the notification area, including the hidden icons menu. Use **Ctrl + Alt + Space** or the Start menu to open ORBIT. Silent installations still require the startup task to be selected explicitly.

1. Open **Settings → Voice & startup**. **Enable Hey Orbit at sign-in** starts setup now and registers ORBIT in the tray for your Windows account. The first download needs internet, about 55 MB of data and around 200 MB of free space for installation. Microphone access is optional. You can start ORBIT with Windows without enabling voice.
2. Click **Test microphone** and speak. Watch the input meter. If it stays flat, expand **Microphone and startup settings**. In **Permissions**, allow microphone access for desktop apps. In **Sound**, choose the correct default input. Check the physical mute key. Retry after changing the input.
3. Wait for **Listening for “Hey Orbit”**. Say **Hey Orbit**, pause for the chime, then say **Open Brave** or **Open WhatsApp**. Blue means listening and purple means processing or speaking. Wait for ORBIT to repeat the target. When the ring turns gold, say **Yes, confirm** or **Cancel**. Silence cancels. ORBIT announces the launch before sending it to Windows. If WhatsApp is missing from Start, you will hear “WhatsApp Web” before approval.
4. **Ctrl + Alt + M** starts dictation without the wake phrase. **Ctrl + Alt + Space** brings the window back. Both depend on shortcut availability. To hear responses, enable **Read new replies aloud** or use **Listen** on a reply. Windows voice output reads up to 2,200 characters and skips fenced code.
5. With **Keep running when closed**, closing hides the app. Right-click the tray icon to disable listening or exit. Wake listening pauses during spoken replies, sleep and session lock. Preferences persist across normal exits. Reminders need ORBIT running and the PC awake. Windows can delay alerts. Overdue reminders appear when ORBIT returns.

#### Spoken confirmation and voice choice

**Spoken confirmation** is on by default when wake listening is enabled. In **Voice & tray** choose an installed Windows voice and use **Preview voice**. The voice also applies to optional spoken chat replies. Turn spoken confirmation off for silent drafts. No voice training or cloud account is needed.

One named app, game or built-in website can open after approval. Other requests stay in the editor for review. Click a green check to see a draft. The microphone button and Ctrl + Alt + M are for dictating text. If you hear the wrong app, say **Cancel** and start again with **Hey Orbit**. The offline English pack compares a limited confirmation vocabulary against regular dictation. The optional Windows engine uses Windows speech recognition.

Short requests can be read aloud even with the app hidden. Anyone nearby or recorded audio can answer. This feature cannot identify the speaker. Turn it off in shared spaces. Switching off the microphone, locking the session or sleeping cancels pending approval.

#### Live transcription and optional Enhanced English

The standard offline pack shows a live preview without replacing a typed draft. Pause to finish speaking. It allows a short pause between phrases and stops after about one minute. Final text goes into an empty editor. To append it to an existing draft, open **Voice & tray → Insert last dictation**. Stopping discards the current unfinished recording.

For an optional **Whisper Base English** pass, open **Voice & tray → Whisper · English**. If you use Windows speech, turn off wake listening first. With the offline engine, you can pick either Whisper or Moonshine, or turn both off for standard recognition. Existing settings carry over. Whisper uses the quantized [sherpa-onnx model](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models) and the same pinned runtime as Moonshine. The download is about 230 MB plus the 55 MB standard pack if missing. Allow around 750 MB of free space for installation. See WHISPER-LICENSE.txt for the OpenAI MIT license. No cloud API or key is needed.

Whisper runs on your CPU after you pause. Only short phrases with a first transcript are eligible. Clear shortcuts can skip this step. Individual phrases over 15 seconds keep their first pass. The wake and approval recognizers work independently of Whisper. On slower hardware, extra processing time is possible. If you have trouble with a one-breath command, pause for the chime before giving the command.

**Voice & tray → My spellings** saves up to 50 word or phrase replacements for offline English dictation. For example, enter “Ammon” under Heard and “Aman” under Use instead. This replaces matching words across future drafts, so prefer specific phrases. Remove an entry to stop applying it. Replacements are stored as text in the local Speech folder and removed when the current installer uninstalls ORBIT. They do not change the model, train on audio or change the confirmation vocabulary.

For the lighter Moonshine pass, open **Settings → Voice & startup → Enhanced English · Moonshine**. If Windows speech is selected, first turn off wake listening to leave that engine. Installing Enhanced English downloads about 133 MB from PyPI and GitHub, plus standard speech if missing. Allow around 600 MB free for setup. No Ollama or paid account is needed. You can use the microphone button without enabling always-on wake listening.

Moonshine runs on the CPU after you pause. It works on individual phrases up to 15 seconds. Longer uninterrupted phrases and recognized shortcuts keep the standard result. If the two passes disagree about digits or certain negations, ORBIT favors the first one. **Compare alternate transcript** shows another reading when available. **Use alternate transcript** swaps an unchanged voice draft or appends to an edited draft. Check the wording before sending. Names, accents and background noise can cause mistakes. These changes apply to offline English. The optional Windows speech engine uses its own recognition.

The additional pack uses [sherpa-onnx 2.0.4](https://pypi.org/project/sherpa-onnx/2.0.4/) and the [quantized English Moonshine Base model](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models). SHA-256 verification precedes extraction. The English model license is in the installed pack. Turning the option off keeps the files for reuse. Uninstalling with the current installer removes the Speech directory.

![Voice and startup controls](docs/voice.png)

The offline recognizer uses the default microphone. The voice worker downloads versioned [Vosk binaries](https://pypi.org/project/vosk/0.3.45/) and the [small US English model](https://alphacephei.com/vosk/models) on request. It verifies both SHA-256 checksums before installation in the local ORBIT Speech folder. Recognition then runs locally. Audio is processed in memory and no recordings are stored. Submitted text follows your chat and action settings. For an alternative with no ORBIT speech download, choose **Use Windows speech instead**. This requires an installed English Windows recognizer. That option also enables wake listening.

**Start with Windows** registers the installed launcher with the current user's Windows sign-in apps. It starts after sign-in. If Windows blocks it, open **Startup apps** and check that ORBIT is allowed. The installer also offers the startup option without microphone access. On the next normal launch, ORBIT updates the version shown under **Installed apps** for this account. In-app updates preserve the original uninstaller. If your original installer was older than 1.1, switch off startup and wake listening before uninstalling or run the latest Setup once to update the uninstaller.

### Boundaries and privacy

An app lookup can run a fixed Windows Get-StartApps query and check Steam Start menu shortcuts. The catalog stays in memory for up to five minutes. ORBIT only launches exact unique matches after review. Close matches are suggestions. Some entries with unusual names or identifiers, system tools and games with no Start menu entry are unavailable. Review the app name and publisher yourself. Only use shortcuts and apps you trust. Site searches send your search terms to the selected site through your browser. ORBIT does not access your inbox. Code drafts use the local model and never run automatically. “Write code for this” can include the first 2,500 characters of the previous answer shown in the preview.

The assistant supports a fixed set of actions. It cannot run arbitrary terminal instructions, send messages, make purchases, delete user files, read arbitrary webpages or automate clicks inside other apps. The chat model does not operate your computer. Windows voice output and the optional Windows recognizer depend on the installed speech components.

File operations use Desktop, Documents, Pictures and Downloads. Search checks up to 20,000 entries, six subfolder levels and 25 results per search, with a six-second budget. Downloads organization previews up to 60 eligible top-level files per batch. It skips executables, shortcuts, links, unsupported names and conflicts. Undo tracks the last ten batches and skips changed or conflicting files. It may leave empty folders. New files use exclusive creation. Keep backups. Some redirected or cloud-only folders may be skipped. Windows and OneDrive may sync files you save to a synced folder.

Commands, paths, results, routines, reminders and undo records can contain personal information. ORBIT stores them locally. Deleting a chat does not reverse actions or clear the separate routines, reminders and undo records. PC action reports are excluded from Brain context and cross-chat retrieval. Approved browser searches and live lookups send the displayed query to the selected service. Screenshots are saved locally and are not sent to the model.

## Try the chat tools

- **Settings → Display name** personalizes the greeting for this Windows account. Leave it blank for a neutral greeting. Existing chats keep their original text.
- Try `Calculate (12.5 + 7.5) / 4` or `What is 7.5% of 240?`. The **Local calculator** handles standalone arithmetic with parentheses, +, −, × and ÷, including fractions. It uses exact rational arithmetic and never executes input as Python.
- Try `Arrange Red, Blue, Green. Blue is last. Red is immediately before Green. List all orders.` The **Local solver** enumerates every ordering of two to seven unique labels. Use one rule per sentence. It supports position, before/after, distance and adjacency. If a rule is unclear or there are over 50 solutions, ORBIT leaves the request to the model. Only replies labeled Local solver have passed this enumeration.
- Try `Return only a JSON object. Read "unit: kg, value: 3" into keys unit and value.` ORBIT checks syntax and rejects duplicate keys and incomplete replies. Check that every field matches the source. Numeric-only and JSON replies appear after validation. For a simple record try “Return one line: City | Country | Population.” Columns are checked for presence and order. Values can still be wrong. Stop also works during this step.
- To limit an answer to a passage, start with “Use only this passage” and include it in quotes. ORBIT omits notes, previous chats and study references, and skips earlier turns when you include a quote or line break. A model can still infer something the source does not say.
- **Copy code** copies an individual fenced block. Formulas in completed answers use local [KaTeX](https://katex.org/) 0.19.1 with native MathML. Unsupported formulas can remain as text. Whole-answer copy preserves the original text.
- ORBIT flags a few Python problems in completed fenced examples, including syntax errors and simple unguarded comparisons against `None`. A missing warning gives no assurance that the code works.

See the [text test report](docs/text-evaluation.md) for prompts, measured results and mistakes to watch for.

## Study

**Fast answers.** In Auto or Quick, ORBIT can answer clear percentage changes, averages, unit conversions, daily time budgets, Python ranges, sorted binary search traces, and some introductory CS questions and capital names locally. Try “Convert 1.5 hours to minutes” or “Compare lists and tuples in Python.” Look for the label under each response. Questions with additional requirements normally go to the model. Use Deep study when you need the model to elaborate on a study topic.

While you type a longer draft in Auto or Chat, the installed app can ask Ollama to load the selected local model. This sends an empty load request with model settings. Draft text stays in the editor. Starting ORBIT at Windows sign-in does not trigger this model load. Long chats, a cold model and CPU-only inference can still be slow. See the [response tests](docs/response-tests.md).

**Local calculation** can also show a reference separately from a longer explanation. Try “Trace binary search for 8 in [1, 4, 6, 8, 9]. Include Java code.” Click the heading to collapse it. ORBIT can also calculate simple SQL aggregates from literal rows, list distinct ranks, suggest session budgets and trace a small subset of Python functions that append integers to a default list. These tools never execute SQL or Python from the chat. Check that they recognized your inputs. The model may disagree with them.

In **Auto**, ask “I want to learn Python in 30 days, 45 minutes a day.” To set your own options, open **Study** and choose a topic, level, days and minutes per day. The defaults are Beginner, 28 days and 45 minutes a day. You can choose 1–365 days and 5–480 minutes. For short plans several steps may fall on one day. The daily split between learning, practice and review is a suggestion.

![ORBIT showing a Python roadmap](docs/study.png)

- **Beginner Python, DSA and SQL** open immediately from local lessons. Read the example, predict the output, do the exercise and try the self-check before clicking **Show answer**. Python ends with a study tracker. DSA uses Python examples for placement practice. SQL uses SQLite. Reading links open in your browser only when clicked. ORBIT displays code as text. You need your own interpreter or database to run it.
- **Mark complete** saves a step. Go back to **Study → Your roadmaps** to continue. Click a completed step and **Undo completion** to revisit it. Deleting a chat also deletes its roadmaps and progress.
- **Teach me** and **Quiz me** use local Ollama. **Auto** answers everyday questions directly and reserves extended reasoning for prompts such as proofs, worked examples and detailed explanations. Choose **Deep study** for a detailed explanation on demand or **Quick** for normal chat without extended reasoning. **Simplify** asks for an easier example. If ORBIT misreads your topic or schedule, use the Study form.
- **Other topics and levels** use local Qwen3 to draft two to six stages. ORBIT checks the structure and rejects missing fields, repeated titles and some repeated answers. These checks cannot establish factual accuracy. Check important facts with a textbook or official documentation. Study uses local information and does not train the model on these sessions.
- Deep study can take minutes. ORBIT skips private reasoning text and streams the answer. If reasoning reaches 900 thinking chunks or about 45 seconds before any answer, ORBIT retries once in direct mode. This limit applies to reasoning only. Direct 4B chat also asks Qwen to skip planning. ORBIT interrupts some recognizable planning prefaces that would otherwise appear as an answer. This check can miss drafts or interrupt a legitimate answer with the same wording. For short 4B requests, ORBIT uses a structured answer limited to 320 tokens and waits for it to finish before display. Use **Stop** or **Esc** to cancel.

## Chat controls

- An exact greeting such as “hello”, “hi”, “hey ORBIT” or “namaste” gets a labeled local quick reply without loading Qwen. Guided beginner plans, simple acknowledgements and supported calculations, introductory study questions and ordering puzzles also work without a model. Most open-ended questions go to Ollama. Ollama may take time to load the model after an idle period.
- Click **Stop** or press **Esc** in the chat to cancel a reply, including before the first word. Partial ordinary chat text stays visible and is excluded from future context. Incomplete structured replies are discarded. To replace a running request, type a new one and click **Send instead**.
- Open another chat, search, edit memories or change settings while a reply is running. Drafts stay in memory as you switch. The status at the top opens **Active tasks**. It lets you stop a background reply, queued question, benchmark or download. ORBIT runs one Ollama task at a time to conserve memory.
- To delete a chat, click **… → Delete chat → Delete chat**. Deleting the active chat cancels its request. Other chats continue. Deleting chats does not erase separate memory notes. There are no file attachments in this version.
- Exit the app, using the tray menu if enabled, to cancel pending work and stop the packaged local service. If Ollama stops sending data for 45 seconds during a chat, ORBIT offers Retry. If Ollama itself is still loading a model, it may take time to free resources after cancellation.

## What learns from you

When present, the display name is included in ordinary chat context. Recognized JSON-only, number-only and source-only requests skip profile data, general memory notes and retrieval from other chats. Short requests also skip learned length preferences.

* Chat answers use recent completed messages from this chat, up to 8 exchanges and a character budget. Large messages can exhaust the model context. The prompt is capped at 4,000 typed characters and generation at 1,024 tokens for ordinary chat or 2,048 for deep answers, generated plans, column templates and JSON. Reasoning counts toward this limit. Roadmap history uses a short outline to save context. Custom plans use the requested topic and schedule directly.
* **Memory** holds up to ten personal notes. ORBIT includes the newest 1,200 characters of notes. Edit or remove notes there. For example, add “I prefer C++ examples.”
* Cross-chat recall is on by default. ORBIT rebuilds a small TF-IDF index on up to 200 recent completed questions from other chats, then includes up to 600 characters from one matching exchange. This learns new vocabulary as you chat. It can miss a useful answer or retrieve an irrelevant one. Disable in Memory or Settings, especially for sensitive work.
* Click **Shorter** or **More detail** under a completed answer. On the next question ORBIT fits a local naive Bayes classifier from up to 500 of your latest labeled questions. It suggests a style for similar questions. The result depends on your labels and Qwen may ignore it. Click again to remove a label. Clear examples in Memory or switch learning off in Settings. Deleting a chat removes its examples. Deleting a note cannot erase text already quoted in a saved answer.
* No fine-tuning, cloud training, screen monitoring or automatic sharing. The model files do not change with chat. Updating the app does not retrain Qwen. Verified corrections, evaluation and optional fine-tuning are separate future steps.

## Privacy and troubleshooting

No paid API, ChatGPT account or daily chat quota is required. After the model is installed, chat can work offline. Only the two supported local model names are offered. Install models from the official Ollama library and use the default local server at 127.0.0.1:11434. Updates contact GitHub unless disabled. Model downloads contact Ollama. ORBIT does not include chats or notes in either request. Set OLLAMA_NO_CLOUD=1 in Ollama's environment if desired. Other software such as your browser, GitHub CLI and Ollama has separate settings.

Data lives in **%LOCALAPPDATA%\ORBIT\brain.sqlite3**. It is local, unencrypted data. Protect the Windows account. Close ORBIT and let it exit before backing up, moving or deleting this file. The **builds** directory contains extracted runtime files, separate from your database. To reset everything, exit the app, back up the database and remove its data folder. Manage downloaded models separately in Ollama.

If the model is missing, run `ollama list` and try `ollama pull qwen3:1.7b`. If replies stall, close other memory-heavy applications and choose 1.7B. A stopped or interrupted answer is marked and excluded from later context. Ollama manages its own downloads and may retain partially downloaded data after cancellation.

## How it works

| File | Role |
| --- | --- |
| launcher/main.go | Small Windows bootstrap that extracts the bundled Python runtime into a folder named by its build hash. It starts Python and exits so updates can replace the launcher. |
| launcher/setup_windows.go | Checks the current user’s installation path and starts the embedded installer for unregistered copies. |
| app.py | Local-only HTTP server, random session token, input limits, per-request dispatch and desktop lifetime. |
| commands.py and catalog.py | Speech corrections, compound requests and local Start menu lookup. |
| assistant.py and web/assistant.js | Command parsing, optional local planning, confirmation, action results and the assistant controls. |
| deskfiles.py and computer.py | Known folders, bounded search, file operations, supported apps, media keys, PC status and live Wikipedia queries. |
| schedule.py | Local routines, reminders and undo history. |
| windows/Assistant.cs and windows/Voice.cs | Windows speech, audio worker control, tray, sign-in settings, hotkeys and capture. |
| voice.py | Local speech worker, verified pack setup, wake recognition, live captions and optional second-pass transcription. |
| jobs.py | One model worker with a queue, live per-chat progress and individual cancellation. |
| windows/ | WinForms shell, WebView2 integration, icon and per-user installer. |
| web/ | HTML, CSS, offline JavaScript, procedural planet and licensed Lucide icons and bundled KaTeX (see web/KATEX-LICENSE.txt). Model output is escaped before display. |
| store.py | SQLite storage, bounded context, TF-IDF retrieval, preference training and deletion. |
| brain.py | Local Ollama calls, streamed text, model pull and benchmark. 4,096-token context, bounded reasoning for study and a five-minute keep-alive. |
| study.py and lessons.py | Recognize goals, schedule offline lessons, select context for tutoring and validate generated plans. |
| answers.py, study_notes.py and capitals.json | Whole-question matching, exact arithmetic, short CS explanations and an offline selection of capital names. |
| precision.py and ordering.py | Local arithmetic and ordering tools, clock arithmetic, evidence prompts and response format checks. |
| study_checks.py | Bounded reference calculations for supported examples of binary search, SQL grouping, distinct ranks and session budgets. The model may still misstate the results. |
| web/study.js | Roadmap form, progress and lesson controls. |
| updates.py | Public release checks over HTTPS, version comparison, checksum and optional signature verification, backup and replacement. |
| tools/build.py | Checks the embedded Python archive against a fixed digest and builds the installer and the backward-compatible update executable. |
| tests/ | Standard library tests. See [progress and validation](PROGRESS.md). |

A prompt travels from the window to the authenticated loopback server. Guided roadmaps go straight to SQLite. For a model reply the server builds a local prompt and sends it only to Ollama. It streams text back and saves the final answer. The database stays outside the program so upgrades preserve it.

## Develop and publish

Run from source with Python 3.11+ using `python app.py`. Source mode opens your browser and runs until interrupted in the terminal. Run `python -m unittest discover -s tests -v` to test. Optional browser checks use Playwright with Chromium. Run `python tests/ui_check.py` against a stalled test server, or add `--real` with Ollama and Qwen3 1.7B installed. Run `python tests/assistant_ui.py` to exercise the assistant in Chromium with temporary folders and a simulated Windows bridge.

On Windows x64 with Go 1.23+, .NET Framework 4.8, Inno Setup 6 and WebView2 Runtime, run `python tools/build.py`. Builds use the official embedded Python distribution and WebView2 SDK with pinned SHA-256 hashes. The outputs are dist/ORBIT.exe, dist/ORBIT-Setup.exe and dist/SHA256SUMS.txt. Python and WebView2 license files are in the extracted runtime. Only packaged Windows builds install updates.

To publish the next version, test changes, update RELEASE.md and increment VERSION (for example to 1.2.1) in the same push to main. The release workflow builds on Windows, runs the tests and packaged smoke check, then publishes a new stable GitHub Release with a matching v tag. Never overwrite a published tag. Updating source alone is not a release. Use Actions → Build and release ORBIT → Run workflow to retry a failed unpublished version.

On launch the app checks for a newer stable version if enabled. Manual checks show connection errors. **Download and restart** downloads only from the fixed public repository and checks the GitHub-reported SHA-256 checksum. The previous launcher is kept next to the new one as ORBIT.previous.exe. If restart fails, exit ORBIT and restore that file as ORBIT.exe. Back up the database before major upgrades. Future schema migrations must account for rollback.

### Optional stronger publisher verification

The default trust boundary is GitHub and the repository's release permissions. A checksum alone does not protect against someone who controls that repository. Restrict write access, protect main and review workflow changes. To require Ed25519 signatures in addition to GitHub checksums, on a trusted developer computer run `go run ./cmd/keys init`. Keep the generated release.key offline and private. Save its contents as the GitHub Actions secret ORBIT_SIGNING_SEED and the printed public key as the Actions variable ORBIT_PUBLIC_KEY. Never commit the seed, paste it in chat or distribute it with the app. A configured build signs the version and SHA-256 of the executable. Existing users can pin the independently verified public key in Updates → Update verification before taking the next update. Newly built signed versions include the key. Ed25519 update signatures are separate from Microsoft Authenticode.

## Geography data

The offline capital names in `capitals.json` are selected country and capital fields from [GeoNames countryInfo.txt](https://download.geonames.org/export/dump/countryInfo.txt), used under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The subset omits other fields and does not update automatically.
