# ORBIT Brain · Windows x64

A local personal chatbot with streaming replies, searchable chats, memory, response-style learning and a built-in model benchmark. This is the first milestone. Windows control, speech, file analysis and live research are future work.

![ORBIT Brain chat window](docs/orbit.png)

## Start on Windows 11

1. Sign in to GitHub and open [the latest ORBIT release](https://github.com/ProjecttLab/ORBIT/releases/latest). Download **ORBIT.exe** into a permanent folder you can write to, such as Documents\ORBIT. No administrator rights or separate Python installation are needed.
2. The app is not Microsoft Authenticode signed. If Windows warns about an unknown publisher, verify the source and compare the output of `Get-FileHash .\ORBIT.exe -Algorithm SHA256` in PowerShell with SHA256SUMS.txt on the release page. Follow your device security settings.
3. Install and open [Ollama for Windows](https://ollama.com/download/windows). Launch ORBIT.exe. The app opens in a dedicated Edge window or your default browser. Click the model name in the top left. Check the connection and download **Qwen3 1.7B** (about 1.4 GB) once.
4. Ask a question. Try “Explain binary search using a sorted list.” Use Shift+Enter for a new line. The square button stops generation at the next stream event. If loading is slow, allow time for Ollama to respond.
5. Open **Benchmarks**. Run twice, then try Qwen3 4B (about 2.5 GB download) the same way. Compare time to first text, speed and answer quality before choosing a default. Download size excludes runtime, context and working memory. A 4 GB GPU may need CPU offload.
6. For in-app updates, install [GitHub CLI](https://cli.github.com/), run `gh auth login` in Windows Terminal, select GitHub.com and follow the browser sign-in. Use an account with read access to ProjecttLab/ORBIT. Reopen ORBIT. Click **Updates → Check for updates**. GitHub CLI is optional for chat.

## What learns from you

* Each question uses recent completed messages from this chat, up to 8 exchanges and a character budget. Large messages can exhaust the model context. The prompt is capped at 4,000 typed characters and output at 1,024 generated tokens.
* **Memory** holds up to ten personal notes. ORBIT includes the newest 1,200 characters of notes. Edit or remove notes there. For example, add “I prefer C++ examples.”
* Cross-chat recall is on by default. ORBIT rebuilds a small TF-IDF index on up to 200 recent completed questions from other chats, then includes up to 600 characters from one matching exchange. This learns new vocabulary as you chat. It can miss a useful answer or retrieve an irrelevant one. Disable in Memory or Settings, especially for sensitive work.
* Click **Shorter** or **More detail** under a completed answer. On the next question ORBIT fits a local naive Bayes classifier from up to 500 of your latest labeled questions. It suggests a style for similar questions. The result depends on your labels and Qwen may ignore it. Click again to remove a label. Clear examples in Memory or switch learning off in Settings. Deleting a chat removes its examples. Deleting a note cannot erase text already quoted in a saved answer.
* No fine-tuning, cloud training, screen monitoring or automatic sharing. The model files do not change with chat. Updating the app does not retrain Qwen. Verified corrections, evaluation and optional fine-tuning are separate future steps.

## Privacy and troubleshooting

No paid API, ChatGPT account or daily chat quota is required. After the model is installed, chat can work offline. Only the two supported local model names are offered. Install models from the official Ollama library and use the default local server at 127.0.0.1:11434. Updates contact GitHub unless disabled. Model downloads contact Ollama. ORBIT does not include chats or notes in either request. Set OLLAMA_NO_CLOUD=1 in Ollama's environment if desired. Other software such as your browser, GitHub CLI and Ollama has separate settings.

Data lives in **%LOCALAPPDATA%\ORBIT\brain.sqlite3**. It is local, unencrypted data. Protect the Windows account. Close all ORBIT windows and wait three minutes for the idle server to exit before backing up, moving or deleting this file. The **builds** directory contains extracted runtime files, separate from your database. To reset everything, exit the app, back up the database and remove its data folder. Manage downloaded models separately in Ollama.

If the model is missing, run `ollama list` and try `ollama pull qwen3:1.7b`. If replies stall, close other memory-heavy applications and choose 1.7B. A stopped or interrupted answer is marked and excluded from later context. The Stop button depends on the next Ollama response and a download may continue within Ollama. Close and reopen the app if a stale browser window reports an expired session.

## How it works

| File | Role |
| --- | --- |
| launcher/main.go | Small Windows bootstrap that extracts the bundled Python runtime into a folder named by its build hash. It starts Python and exits so updates can replace the launcher. |
| app.py | Local-only HTTP server, random session token, input limits, one generation at a time, window launch and idle shutdown. |
| web/ | HTML, CSS, offline JavaScript, procedural planet and licensed Lucide icons. Model output is escaped before display. |
| store.py | SQLite storage, bounded context, TF-IDF retrieval, preference training and deletion. |
| brain.py | Local Ollama calls, streamed text, model pull and benchmark. 4,096-token context, thinking disabled, two-minute keep-alive. |
| updates.py | Private release checks via GitHub CLI, version comparison, checksum and optional signature verification, backup and replacement. |
| tools/build.py | Checks the embedded Python archive against a fixed digest and builds a single Windows executable. |
| tests/ | Standard library tests. See [progress and validation](PROGRESS.md). |

A prompt travels from the window to the authenticated loopback server. The server assembles context from SQLite and sends it only to local Ollama. It streams text back and saves the final answer. The database stays outside the program so upgrades preserve it.

## Develop and publish

Run from source with Python 3.11+ using `python app.py`. Run `python -m unittest discover -s tests -v` to test. With Go 1.23+ installed, run `python tools/build.py` from the repository root. The first build downloads the official Windows embedded Python runtime. Build output is dist/ORBIT.exe. Python's license is inside the extracted runtime. The source app checks releases but self-installation only runs under the Windows launcher.

To publish the next version, test changes, update RELEASE.md and increment VERSION (for example to 0.2.0) in the same push to main. The release workflow builds on Windows, runs the tests and packaged smoke check, then publishes a new stable GitHub Release with a matching v tag. Never overwrite a published tag. Updating source alone is not a release. Use Actions → Build and release ORBIT → Run workflow to retry a failed unpublished version.

On launch the app checks for a newer stable version if enabled. Manual checks show connection errors. **Download and restart** downloads only from the fixed private repository and checks the GitHub-reported SHA-256 checksum. The previous launcher is kept next to the new one as ORBIT.previous.exe. If restart fails, exit ORBIT and restore that file as ORBIT.exe. Back up the database before major upgrades. Future schema migrations must account for rollback.

### Optional stronger publisher verification

The default trust boundary is GitHub and the repository's release permissions. A checksum alone does not protect against someone who controls that repository. Restrict write access, protect main and review workflow changes. To require Ed25519 signatures in addition to GitHub checksums, on a trusted developer computer run `go run ./cmd/keys init`. Keep the generated release.key offline and private. Save its contents as the GitHub Actions secret ORBIT_SIGNING_SEED and the printed public key as the Actions variable ORBIT_PUBLIC_KEY. Never commit the seed, paste it in chat or distribute it with the app. A configured build signs the version and SHA-256 of the executable. Existing users can pin the independently verified public key in Updates → Update verification before taking the next update. Newly built signed versions include the key. Ed25519 update signatures are separate from Microsoft Authenticode.
