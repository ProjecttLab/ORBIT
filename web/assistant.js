"use strict";
// Explicit user gestures are the only path to the privileged assistant API.
const Desk = (() => {
  let route = "auto",
    current = null,
    running = false,
    planning = null,
    board = null,
    resultTurn = 0,
    matches = 0;
  let wake = false,
    listening = false,
    speaking = false,
    tray = false,
    readReplies = false,
    readBack = true,
    askBeforeOpening = false,
    lastRead = 0;
  let startup = false,
    enhanced = false,
    enhancedReady = false,
    whisper = false,
    whisperReady = false,
    startupBlocked = false,
    packReady = false,
    useWindows = false,
    talkShortcut = false,
    focusShortcut = false;
  let voiceMode = "off",
    voiceProblem = "",
    voiceNote = "",
    liveNote = "",
    micLevel = 0,
    progressMB = 0;
  let warned = "",
    alternate = "",
    pendingAlternate = "",
    lastVoice = "";
  const native = window.chrome?.webview;
  const post = (s) => native?.postMessage(s);
  const call = (op, data = {}) => api("assistant-" + op, data);
  const shortcuts = [
    ["app-window", "Open apps", "Open VS Code then open GitHub"],
    ["files", "Find a file", "Find my resume"],
    ["timer", "Set a reminder", "Remind me in 30 minutes to take a break"],
    [
      "folder-plus",
      "Start a project",
      "Create a Python project called Practice on my desktop",
    ],
    ["globe", "Search YouTube", "Search YouTube for Python tutorials"],
    ["monitor", "PC status", "System status"],
  ];
  const samples = [
    ...shortcuts,
    ["layers", "Organize files", "Organize my Downloads folder"],
    [
      "file-text",
      "Create a note",
      "Create a note called Ideas containing Learn Python in Documents",
    ],
    [
      "download",
      "Save a reply",
      "Save last answer as Study notes.md in Documents",
    ],
    ["camera", "Screenshot", "Take a screenshot"],
    ["app-window", "Installed game", "Open the game called Minecraft Launcher"],
    ["globe", "Find email", "Open Gmail and find emails from Aman"],
    ["file-text", "Draft code", "Open VS Code and write a Python function to reverse a list"],
    ["book-open", "Live excerpts", "Research binary search"],
    ["volume-2", "Volume", "Volume up"],
    ["settings", "Settings", "Open Bluetooth settings"],
    [
      "brain-circuit",
      "Brain + Assistant",
      "Explain Python functions and create a practice file on my desktop",
    ],
  ];
  const button = (op, label, i = "", id = "", cls = "secondary") =>
    '<button type="button" class="' +
    cls +
    '" data-desk="' +
    op +
    '" data-key="' +
    esc(id) +
    '">' +
    (i ? icon(i) : "") +
    esc(label) +
    "</button>";
  const row = (body) => '<div class="row wrap">' + body + "</div>";
  const line = (title, detail) =>
    '<div class="caption"><h3>' +
    esc(title) +
    "</h3><p>" +
    esc(detail) +
    "</p></div>";

  function sync() {
    const active = route === "assistant";
    for (const el of document.querySelectorAll("[data-route]"))
      el.setAttribute("aria-pressed", el.dataset.route === route);
    document.body.classList.toggle("assistantMode", active);
    $("#deskLink").classList.toggle("selected", active);
    $("#deskHome").hidden = !active || !!chat;
    $("#deskShortcuts").hidden = !active || !!chat;
    $("#welcome").hidden = !!chat || active;
    $("#quick").hidden = !!chat || active;
    $("#depth").hidden = active;
    promptBox.placeholder = active
      ? "Try “Open VS Code then remind me in 30 minutes to stretch”"
      : route === "auto"
        ? "Ask a question or give a PC command…"
        : "Ask ORBIT Brain…";
    $("#mic").classList.toggle("recording", listening);
    $("#mic").title = listening ? "Stop listening" : "Dictate a message";
    paintVoice();
    $("#silence").hidden = !speaking;
  }
  function select(mode) {
    route = mode;
    sync();
    promptBox.focus();
  }
  function fill(text) {
    close();
    promptBox.value = text;
    if (route === "chat") select("assistant");
    resize();
    promptBox.focus();
    promptBox.select();
  }
  function preview(data, message) {
    current = { ...data, message };
    const steps = data.steps
      .map(
        (s, i) =>
          "<li><span>" +
          (i + 1) +
          "</span>" +
          line(s.title, s.detail) +
          "</li>",
      )
      .join("");
    show(
      "Review actions",
      '<div id="review"><ol>' +
        steps +
        "</ol></div><p>Only these steps will run. A failed step stops the remaining steps. This preview expires in 3 minutes.</p>" +
        row(
          button("dismiss", "Cancel", "", "", "") +
            (data.steps.some((s) => s.kind === "undo")
              ? ""
              : button("save", "Save routine", "plus")) +
            button(
              "run",
              data.steps.length === 1
                ? "Run action"
                : "Run " + data.steps.length + " steps",
              "play",
              "",
              "primary",
            ),
        ),
    );
    $("#review")
      .closest("dialog")
      .querySelector('[data-desk="dismiss"]')
      .focus();
  }
  async function execute() {
    if (!current || running) return;
    const work = current;
    current = null;
    running = true;
    const old = chat;
    show(
      "Running actions",
      '<div class="live" role="status">Working through the reviewed steps…</div><p>Stop skips any remaining steps. Completed actions stay in place.</p>' +
        button("halt", "Stop", "square"),
    );
    try {
      const outcome = await call("execute", { token: work.token });
      resultTurn = outcome.turn;
      matches = outcome.matches;
      if (promptBox.value.trim() === work.message) {
        promptBox.value = "";
        drafts.delete(old);
      }
      close();
      await syncJobs();
      await openChat(outcome.chat);
      await refresh();
      if (readReplies && !activeChat()) maybeSpeak();
      await pollDue();
    } catch (e) {
      show(
        "Action unavailable",
        "<p>" + esc(e.message) + "</p>" + button("dismiss", "Back to my draft"),
      );
    } finally {
      running = false;
    }
  }
  function result(t) {
    let html = esc(t.answer).replace(
      /https:\/\/en\.wikipedia\.org\/\?curid=\d+/g,
      (url) =>
        '<a href="' +
        url +
        '" target="_blank" rel="noopener noreferrer">Read source ↗</a>',
    );
    if (t.id === resultTurn && matches) {
      html +=
        '<div class="reveal">' +
        Array.from({ length: matches }, (_, i) =>
          button("reveal", "Show " + (i + 1), "folder-open", i),
        ).join("") +
        "</div>";
    }
    return '<div class="pc-report">' + html + "</div>";
  }
  function examples() {
    return (
      '<div class="command-grid">' +
      samples
        .map(([i, title, cmd], n) => button("example", title, i, n))
        .join("") +
      "</div>"
    );
  }
  async function menu() {
    board = await call("dashboard");
    show(
      "Assistant",
      row(
        button("ai", "Plan with AI", "brain-circuit") +
          button("timers", "Reminders", "bell") +
          button("routines", "Routines", "layers") +
          button("voice", "Voice & tray", "mic"),
      ) +
        "<h3>Try a command</h3>" +
        examples() +
        "<p>Choose an example to edit. Use “then” for up to six steps. Files stay in Desktop, Documents, Pictures and Downloads. You can also open a website by domain name.</p>" +
        "<details><summary>Supported tools</summary><p>Notepad, Calculator, Paint, File Explorer, VS Code, Chrome, Edge, Firefox, Word, Excel and PowerPoint. Use the exact name from Windows Start for other apps and games. Try “Open WhatsApp” or “Open YouTube and play a piano tutorial”. Choose a match to play in YouTube. Gmail searches open in your browser. VS Code drafts use Ollama and create a new text file in Documents.</p><p>Try “Open sound settings”, “Volume down”, “Toggle mute”, “Next track”, “Open Downloads”, “Search Google for internships” or “Research the Moon”. Research retrieves English Wikipedia excerpts.</p></details>" +
        (board.batches.length
          ? "<h3>Undo Downloads moves</h3>" +
            board.batches
              .map((b) =>
                row(
                  line(b.count + " files", b.when) +
                    button("undo", "Review undo", "undo-2", b.id),
                ),
              )
              .join("")
          : ""),
    );
  }
  function planForm(text = promptBox.value.trim()) {
    show(
      "Plan with AI",
      "<p>ORBIT checks familiar commands first. If needed, it sends only this task to your local Ollama model. Check the steps before running them.</p>" +
        '<label>What would you like to do?<textarea id="aiRequest" rows="4" maxlength="600" placeholder="Bring up my code editor and give me a break alert in 20 minutes">' +
        esc(text) +
        "</textarea></label>" +
        row(
          button("dismiss", "Cancel") +
            button(
              "suggest",
              "Suggest commands",
              "brain-circuit",
              "",
              "primary",
            ),
        ),
    );
    $("#aiRequest").focus();
  }
  async function suggest() {
    const command = $("#aiRequest").value.trim();
    if (!command) throw Error("Enter a task.");
    const request = { command };
    planning = request;
    show(
      "Planning locally",
      '<div class="live" role="status">Writing a suggestion…</div><p>No actions will run.</p>' +
        button("dismiss", "Stop", "square"),
    );
    try {
      const proposal = await call("suggest", { command });
      if (!dialog.open || planning !== request) return;
      show(
        "Check the suggestion",
        line("Your request", command) +
          '<label>Suggested commands<textarea rows="4" maxlength="1200" id="proposal">' +
          esc(proposal.command) +
          "</textarea></label>" +
          "<p>AI can miss details. Edit these commands if needed. No actions have run.</p>" +
          row(
            button("dismiss", "Cancel") +
              button("editProposal", "Use as draft") +
              button(
                "reviewProposal",
                "Review actions",
                "arrow-right",
                "",
                "primary",
              ),
          ),
      );
    } catch (e) {
      if (dialog.open && planning === request) {
        planForm(command);
        issue(e);
      }
    } finally {
      if (planning === request) planning = null;
    }
  }
  function routineForm(text = promptBox.value.trim()) {
    show(
      "Save routine",
      '<label>Name<input id="routineName" maxlength="45" placeholder="Study time"></label><label>Steps<textarea rows="4" id="commands" maxlength="1200" placeholder="Open VS Code then open GitHub">' +
        esc(text) +
        "</textarea></label><p>Saved locally. Every run starts with a fresh preview.</p>" +
        row(
          button("routines", "Back") +
            button("saveRoutine", "Save routine", "check", "", "primary"),
        ),
    );
  }
  async function routines() {
    board = await call("dashboard");
    show(
      "Routines",
      "<p>Save a sequence you use often. Times such as “in 10 minutes” are calculated when you run it.</p>" +
        (board.routines
          .map(
            (r) =>
              '<div class="box">' +
              line(r.title, r.command) +
              row(
                button("removeRoutine", "Remove", "trash-2", r.id, "danger") +
                  button("useRoutine", "Review", "play", r.id, "primary"),
              ) +
              "</div>",
          )
          .join("") ||
          '<div class="box">' +
            line(
              "Study session",
              "Open VS Code then open GitHub then remind me in 30 minutes to stretch",
            ) +
            button("useStudy", "Try this routine", "play") +
            "</div>") +
        button("newRoutine", "New routine", "plus", "", "primary"),
    );
  }
  async function timers() {
    board = await call("dashboard");
    show(
      "Reminders",
      "<p>Local time. Keep ORBIT open or in the tray. Overdue reminders appear when you reopen it.</p>" +
        '<label>Remind me to<input id="reminderText" maxlength="160" placeholder="Revise Python"></label><div class="row"><label>When<select id="when"><option value="once">Next occurrence</option><option value="tomorrow">Tomorrow</option><option value="daily">Every day</option></select></label><label>Time<input id="clock" type="time" value="19:00"></label></div>' +
        row(
          button("quickTimer", "25 min focus timer", "timer") +
            button("setTimer", "Review", "arrow-right", "", "primary"),
        ) +
        "<h3>Scheduled · " +
        board.reminders.length +
        "</h3>" +
        (board.reminders
          .map(
            (r) =>
              '<div class="box">' +
              line(r.title, r.when + (r.daily ? " · daily" : "")) +
              row(
                (r.due <= Date.now() / 1000
                  ? button("done", "Done", "check", r.id) +
                    button("snooze", "Snooze 10 min", "timer", r.id)
                  : "") + button("remove", "Remove", "trash-2", r.id, "danger"),
              ) +
              "</div>",
          )
          .join("") || "<p>No reminders yet.</p>"),
    );
  }
  const states = {
    off: [
      "Voice setup",
      "Microphone off",
      "Use dictation once or turn on the wake phrase.",
    ],
    install: [
      "Downloading",
      "Getting offline speech ready",
      "Downloading and verifying the English voice pack…",
    ],
    whisper: [
      "Downloading",
      "Setting up Whisper English",
      "Downloading and verifying the offline model. You can cancel this download.",
    ],
    enhance: [
      "Downloading",
      "Setting up enhanced English",
      "Checking the voice files. This may take a few minutes.",
    ],
    loading: [
      "Starting…",
      "Starting the microphone",
      "Waiting for your default Windows input…",
    ],
    armed: [
      "Hey Orbit on",
      "Listening for “Hey Orbit”",
      "Try “Hey Orbit, open Calculator” or pause for the chime before speaking.",
    ],
    dictating: [
      "Listening…",
      "Listening for your command",
      "Speak for up to a minute with offline English. Pause to finish, then review the draft.",
    ],
    meter: [
      "Mic test",
      "Testing the microphone",
      "Speak for a few seconds. Watch the level move.",
    ],
    readback: [
      "Speaking",
      "ORBIT is reading back your request",
      "Listen for the name of the app or website.",
    ],
    confirming: [
      "Confirm?",
      "Say “yes, confirm” or “cancel”",
      "Only the named app or website can open. Silence cancels the request.",
    ],
    paused: [
      "Voice paused",
      "Listening paused",
      "Voice resumes after playback or when Windows is unlocked and awake.",
    ],
    fault: [
      "Check mic",
      "Voice needs attention",
      "Check Windows input and privacy settings below.",
    ],
  };
  function paintVoice() {
    const info = states[voiceMode] || states.off;
    const badge = $("#wakeBadge");
    badge.hidden = !native;
    badge.dataset.mode = voiceMode;
    badge.title = info[1] + " · Voice & tray";
    $("#voiceLabel").textContent = info[0];
    const set = (key, label, value, disabled = false) => {
      const el = panel.querySelector('[data-desk="' + key + '"]');
      if (!el) return;
      el.setAttribute("aria-checked", String(value));
      el.disabled = disabled;
      el.querySelector("strong").textContent = label;
    };
    set("startup", "Start with Windows", startup);
    const warning = $("#startupWarning");
    if (warning) warning.hidden = !startup || !startupBlocked;
    if (!$("#voiceCard")) return;
    const busy = ["install", "enhance", "whisper"].includes(voiceMode);
    const talking = ["readback", "confirming"].includes(voiceMode);
    const testing = voiceMode === "meter";
    set("readBack", "Spoken commands", readBack, busy);
    set("askBeforeOpening", "Ask before opening", askBeforeOpening,
        !readBack || busy || talking || listening);
    $("#orbitSpeaker").disabled = busy || talking || testing || listening;
    panel.querySelector('[data-desk="sampleVoice"]').disabled = $("#orbitSpeaker").disabled;
    panel.querySelector('[data-desk="cancelTurn"]').hidden = !talking;
    $("#voiceCard").dataset.mode = voiceMode;
    $("#voiceTitle").textContent = info[1];
    $("#voiceInfo").textContent =
      busy && progressMB
        ? "Downloaded " +
          progressMB +
          (["enhance", "whisper"].includes(voiceMode)
            ? " MB. Verifying the English packs…"
            : " of about 55 MB. Both files are checked before use.")
        : info[2];
    if (voiceMode === "readback" && askBeforeOpening)
      $("#voiceInfo").textContent = "Wait for the gold ring before answering.";
    $("#voiceIssue").hidden = !voiceProblem;
    $("#voiceIssue").textContent = voiceProblem;
    $("#voiceStatus").hidden = !(liveNote || voiceNote);
    $("#voiceStatus").textContent = liveNote || voiceNote;
    $("#micLevel").value = micLevel;
    $("#micLevel").hidden = !["armed", "dictating", "meter"].includes(
      voiceMode,
    );
    $("#voiceStart").hidden = startup || wake || busy || testing || listening;
    set(
      "enhance",
      "Enhanced English · Moonshine",
      enhanced,
      busy || listening || testing || talking || useWindows,
    );
    set("whisper", "Whisper · English", whisper, busy || listening || testing || talking || useWindows);
    $("#whisperHint").textContent = whisperReady
      ? "Installed. Uses your CPU to check short phrases after you pause."
      : "Optional download of about 230 MB plus 55 MB if the standard pack is missing. Runs locally after setup.";
    $("#neuralHint").textContent = useWindows
      ? "Turn off Windows speech to use offline English."
      : enhancedReady
        ? "A second offline pass refines each short phrase after you finish. This can take a few seconds."
        : "Optional download from PyPI and GitHub, about 133 MB plus 55 MB if standard speech is missing. Uses your CPU. Does not turn on wake listening.";
    $("#firstPass").hidden = !alternate;
    $("#firstText").textContent = alternate;
    $("#finalText").textContent = lastVoice;
    set("tray", "Keep running when closed", tray);
    set("read", "Read new replies aloud", readReplies);
    set("wake", "Listen for “Hey Orbit”", wake, busy);
    $("#voiceHint").textContent =
      useWindows && wake
        ? "Windows speech is selected. Turn off wake listening to switch engines."
        : packReady
          ? "Offline English is installed. Listening uses the default Windows microphone."
          : "Enabling Hey Orbit downloads the 55 MB English pack from PyPI and Alpha Cephei once. Recognition then runs offline.";
    $("#winSpeech").hidden = busy || (wake && useWindows);
    $("#fixVoice").hidden = voiceMode !== "fault";
    $("#voiceInsert").hidden = !lastVoice;
    $("#voiceKeys").textContent =
      (focusShortcut ? "Ctrl + Alt + Space opens ORBIT. " : "") +
      (talkShortcut
        ? "Ctrl + Alt + M starts dictation."
        : "The dictation shortcut is unavailable. Use the microphone button.");
    const test = panel.querySelector('[data-desk="testMic"]');
    test.disabled = busy || listening || talking;
    test.textContent = testing ? "Stop test" : "Test microphone";
    panel.querySelector('[data-desk="cancelVoice"]').hidden = !busy;
    panel.querySelector('[data-desk="mic"]').hidden = busy || testing;
    panel.querySelector('[data-desk="mic"]').textContent = listening
      ? "Stop dictation"
      : "Dictate";
  }

  const option = (key, caption) =>
    '<button type="button" role="switch" aria-checked="false" class="voiceOption" data-desk="' +
    key +
    '"><span><strong></strong><small>' +
    esc(caption) +
    "</small></span><i></i></button>";
  function loginOption() {
    return (
      option(
        "startup",
        "Open in the tray when you sign in. Microphone access is separate.",
      ) +
      '<div id="startupWarning" hidden><p>Windows has disabled startup for ORBIT. Turn it on in Startup apps.</p>' +
      button("startupSettings", "Open Startup apps") +
      "</div>"
    );
  }
  function listSpellings(data) {
    const list = $("#savedSpellings");
    if (!list) return;
    list.replaceChildren();
    for (const [heard, use] of Object.entries(data)) {
      const entry = document.createElement("div");
      entry.className = "row";
      const name = document.createElement("span");
      name.textContent = heard + " → " + use;
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "secondary";
      remove.textContent = "Remove";
      remove.dataset.desk = "forgetSpelling";
      remove.dataset.key = heard;
      remove.setAttribute("aria-label", "Remove " + heard);
      entry.append(name, remove);
      list.append(entry);
    }
  }

  function voice() {
    if (!native)
      return show(
        "Voice & tray",
        "<p>Voice, tray and automatic startup are available in the installed Windows app.</p>",
      );
    show(
      "Voice & tray",
      '<section id="voiceCard"><div class="voiceTitle">' +
        icon("audio-lines") +
        '<h3 id="voiceTitle"></h3></div><p id="voiceInfo"></p><meter id="micLevel" aria-label="Microphone level" min="0" max="100" low="4" high="100" optimum="60" value="0"></meter><p role="status" id="voiceStatus"></p><p role="alert" id="voiceIssue" class="problem"></p>' +
        row(
          button("testMic", "Test microphone") +
            button("mic", "Dictate") +
            button("cancelVoice", "Cancel download") +
            '<span id="fixVoice">' +
            button("retryVoice", "Retry", "refresh-cw") +
            "</span>",
        ) +
        "</section>" +
        '<div id="voiceStart">' +
        button(
          "voiceStart",
          "Enable Hey Orbit at sign-in",
          "radio",
          "",
          "primary",
        ) +
        "<p>Starts ORBIT in the tray at Windows sign-in and enables wake listening now and on future launches.</p></div>" +
        '<section class="voiceGroup">' +
        loginOption() +
        option("tray", "Right-click the tray icon to quit.") +
        option("wake", "Say Hey Orbit, then give your command after the chime.") +
        option("readBack", "Hear ORBIT repeat the target and open it. Turn off for silent drafts.") +
        option("askBeforeOpening", "Turn on to require “yes, confirm” or “cancel” after the gold ring appears. Leave off to open after readback.") +
        option(
          "enhance",
          "Refine live English drafts offline. Compare both versions in Voice & tray.",
        ) +
        option("whisper", "Check English dictation with OpenAI’s Whisper Base model. Longer processing time on slower PCs.") +
        '<p id="whisperHint"></p><p>Choose one extra model at a time. Turning both off uses standard speech. Wake detection and spoken approvals always use the standard pack in offline mode.</p>' +
        option("read", "Read completed chat replies with the selected voice.") +
        "</section>" +
        '<section class="speakerChoice"><label for="orbitSpeaker">ORBIT voice</label>' +
        '<select id="orbitSpeaker"><option value="">Automatic · English preferred</option></select>' +
        row(button("sampleVoice", "Preview voice", "volume-2") + button("cancelTurn", "Cancel request", "square")) +
        "<p>Choose a voice installed on this PC. Nearby voices or recordings can trigger launches even with ORBIT hidden. Enable Ask before opening in shared spaces.</p>" +
        "</section>" +
        '<details id="mySpellings"><summary>My spellings</summary>' +
        '<p>Fix names and terms in offline English drafts. Matching words change everywhere in future drafts. Check the original under Compare alternate transcript.</p>' +
        '<div class="wordPair"><label>Heard<input id="wordHeard" placeholder="Ammon" maxlength="48"></label>' +
        '<label>Use instead<input id="wordUse" placeholder="Aman" maxlength="48"></label></div>' +
        button("saveSpelling", "Save spelling", "plus") +
        '<p id="spellingNote" role="status"></p><div id="savedSpellings"></div></details>' +
        '<p id="neuralHint"></p><p id="voiceHint"></p><div id="voiceInsert"><p id="finalText"></p>' +
        button("insert", "Insert last dictation", "mic") +
        '<details id="firstPass" hidden><summary>Compare alternate transcript</summary><p id="firstText"></p>' +
        button("original", "Use alternate transcript", "mic") +
        "</details>" +
        "</div>" +
        '<details id="voiceHelp"><summary>Microphone and startup settings</summary><p>Choose your input in Sound. Allow desktop apps to use the microphone. Check that Windows allows ORBIT in Startup apps.</p>' +
        row(
          button("micSettings", "Permissions") +
            button("soundSettings", "Sound") +
            button("startupSettings", "Startup apps"),
        ) +
        '<div id="winSpeech">' +
        button("windowsWake", "Use Windows speech instead", "mic") +
        "<p>This enables wake listening with a compatible English speech pack. No ORBIT voice download is required.</p></div></details>" +
        '<p id="voiceKeys"></p><p>Spoken commands can open one app or known site at a time. Other requests need on-screen review. ORBIT does not save recordings. Use the tray menu to turn off the microphone.</p>',
    );
    $("#mySpellings").addEventListener("toggle", async (event) => {
      if (!event.target.open) return;
      try {
        listSpellings(await call("spellings"));
      } catch (err) {
        if ($("#spellingNote")) $("#spellingNote").textContent = err.message;
      }
    });
    $("#orbitSpeaker").addEventListener("change", (event) => post("speaker:" + event.target.value));
    paintVoice();
    post("voiceInfo");
  }
  async function reviewCommand(cmd, fresh = false) {
    if (!cmd.trim()) throw Error("Enter your command.");
    const p = await api("prepare", {
      message: cmd,
      id: fresh ? 0 : chat,
      route: "assistant",
    });
    preview(p, cmd);
  }
  async function pollDue() {
    const due = await call("due");
    $("#dueCount").textContent = due.length || "";
    const bar = $("#alertBar");
    bar.hidden = !due.length;
    const mark = due.map((x) => x.id + "-" + x.due).join();
    if (mark === warned) return;
    warned = mark;
    if (!due.length) return;
    const r = due[0];
    bar.innerHTML =
      line(
        r.title,
        r.when + (due.length > 1 ? " · +" + (due.length - 1) + " more" : ""),
      ) +
      row(
        button("snooze", "Snooze 10 min", "timer", r.id) +
          button("done", "Done", "check", r.id, "primary"),
      );
    post("reminder");
  }
  const speak = (id) => {
    const t = turns.find((x) => x.id === id);
    if (native && t?.answer)
      post(
        "say:" +
          t.answer
            .replace(/`{3}[\s\S]*?`{3}/g, " Code example. ")
            .replace(/[#*`]/g, "")
            .slice(0, 2200),
      );
  };
  function maybeSpeak() {
    const t = turns.at(-1);
    if (readReplies && t?.state === "done" && !t.plan && lastRead !== t.id) {
      lastRead = t.id;
      speak(t.id);
    }
  }
  function voiceEvent(e) {
    const msg = String(e.data);
    const live = $("#voicePreview");
    if (msg === "refining") {
      liveNote = "Refining transcript offline…";
      if (!dialog.open && !wake) notify(liveNote);
      return paintVoice();
    }
    if (msg.startsWith("alternate:")) {
      pendingAlternate = msg.slice(10);
      return;
    }
    if (msg.startsWith("partial:")) {
      if (!listening) return;
      const words = msg.slice(8);
      live.querySelector("span").textContent = words;
      live.hidden = dialog.open;
      live.scrollTop = live.scrollHeight;
      liveNote = words;
      if ($("#voiceCard")) paintVoice();
      return;
    }
    if (
      /^(?:idle$|listen$|dictation:|voiceState:|voiceError:|notice:)/.test(msg)
    ) {
      live.hidden = true;
      live.querySelector("span").textContent = "";
      liveNote = "";
    }
    if (msg.startsWith("options:")) {
      [
        startup,
        tray,
        wake,
        readReplies,
        packReady,
        talkShortcut,
        useWindows,
        focusShortcut,
        startupBlocked = false,
        enhanced = false,
        enhancedReady = false,
        readBack = true,
        whisper = false,
        whisperReady = false,
        askBeforeOpening = false,
      ] = msg
        .slice(8)
        .split(",")
        .map((x) => x === "1");
    } else if (msg.startsWith("speakers:")) {
      const picker = $("#orbitSpeaker");
      if (!picker) return;
      const { names, selected } = JSON.parse(msg.slice(9));
      picker.replaceChildren(new Option("Automatic · English preferred", ""));
      for (const name of names) picker.add(new Option(name, name));
      picker.value = selected;
    } else if (msg.startsWith("heardText:")) {
      lastVoice = msg.slice(10);
      alternate = pendingAlternate;
      pendingAlternate = "";
      voiceNote = "Heard “" + lastVoice + "”";
    } else if (msg.startsWith("voiceState:")) {
      voiceMode = msg.slice(11);
      if (voiceMode !== "fault") voiceProblem = "";
      if (!["install", "enhance", "whisper"].includes(voiceMode)) progressMB = 0;
      if (voiceMode !== "dictating") listening = false;
      if (!["armed", "dictating", "meter"].includes(voiceMode)) micLevel = 0;
    } else if (msg.startsWith("level:")) {
      micLevel = Number(msg.slice(6)) || 0;
      const el = $("#micLevel");
      if (el) el.value = micLevel;
      return;
    } else if (msg.startsWith("download:")) {
      progressMB = Number(msg.slice(9)) || 0;
    } else if (msg.startsWith("voiceError:")) {
      voiceProblem = msg.slice(11);
      if (!$("#voiceCard")) notify(voiceProblem);
    } else if (msg.startsWith("tested:")) {
      const strong = Number(msg.slice(7)) > 7;
      voiceNote = strong
        ? "Audio detected. Say Hey Orbit to test wake listening when enabled."
        : "Very little sound detected. Check your input, mute switch and microphone volume.";
      if (!$("#voiceCard")) notify(voiceNote);
    } else if (msg === "openVoice") {
      if (!dialog.open) voice();
      return;
    } else if (msg === "heardWake") {
      voiceNote = "Wake phrase detected. Speak after the chime.";
      if ($("#voiceCard") && dialog.open) close();
      // The native ring gives wake feedback without taking focus.
    } else if (msg.startsWith("notice:")) {
      voiceNote = msg.slice(7);
      notify(voiceNote);
    } else if (msg === "listen" || msg === "idle") {
      listening = msg === "listen";
      pendingAlternate = "";
      if (listening && !wake) notify("Listening…");
    } else if (msg === "wakeOn" || msg === "wakeOff") wake = msg === "wakeOn";
    else if (msg === "speaking" || msg === "silent")
      speaking = msg === "speaking";
    else if (msg === "tick") {
      pollDue().catch(() => {});
      return;
    } else if (msg === "focus") promptBox.focus();
    else if (msg.startsWith("error:")) {
      if ($("#voiceCard")) voiceProblem = msg.slice(6);
      else notify(msg.slice(6));
    } else if (msg.startsWith("dictation:")) {
      lastVoice = msg.slice(10);
      alternate = pendingAlternate;
      pendingAlternate = "";
      voiceNote = alternate
        ? "Two transcripts available. Review the wording before sending."
        : "Dictation ready. Review the draft before sending.";
      if (!dialog.open && !promptBox.value.trim()) {
        promptBox.value = lastVoice;
        resize();
        promptBox.focus();
      } else notify("Dictation ready. Open Voice & tray to insert it.");
    }
    sync();
  }
  async function handle(op, key, b) {
    const id = Number(key);
    if (op === "home") {
      close();
      select("assistant");
      if (chat) await openChat(0);
      return;
    }
    if (op === "menu") return menu();
    if (op === "ai") return planForm();
    if (op === "suggest") return suggest();
    if (op === "editProposal") return fill($("#proposal").value);
    if (op === "reviewProposal") {
      const cmd = $("#proposal").value.trim();
      await reviewCommand(cmd);
      promptBox.value = cmd;
      resize();
      return;
    }
    if (op === "example") return fill(samples[id][2]);
    if (op === "timers") return timers();
    if (op === "routines") return routines();
    if (op === "voice") return voice();
    if (op === "voiceStart") {
      voiceNote = "";
      voiceProblem = "";
      post("startupOn");
      post("enableWake");
      return;
    }
    if (op === "startup") return post(startup ? "startupOff" : "startupOn");
    if (op === "saveSpelling" || op === "forgetSpelling") {
      const save = op === "saveSpelling";
      const note = $("#spellingNote");
      try {
        const words = save
          ? await call("save-spelling", { heard: $("#wordHeard").value, use: $("#wordUse").value })
          : await call("forget-spelling", { heard: key });
        if (!note.isConnected) return;
        listSpellings(words);
        note.textContent = save ? "Saved on this PC." : "Removed.";
        if (save) {
          $("#wordHeard").value = "";
          $("#wordUse").value = "";
          $("#wordHeard").focus();
        }
      } catch (err) {
        note.textContent = err.message;
      }
      return;
    }
    if (op === "whisper") {
      voiceNote = "";
      progressMB = 0;
      return post(whisper ? "whisperOff" : "whisperOn");
    }
    if (op === "enhance") {
      voiceNote = "";
      progressMB = 0;
      return post(enhanced ? "enhanceOff" : "enhanceOn");
    }
    if (op === "cancelVoice")
      return post(["enhance", "whisper"].includes(voiceMode) ? "cancelEnhance" : "disableWake");
    if (op === "testMic") {
      voiceNote = "";
      voiceProblem = "";
      return post(voiceMode === "meter" ? "stopListening" : "testMic");
    }
    if (
      [
        "retryVoice",
        "windowsWake",
        "soundSettings",
        "micSettings",
        "startupSettings",
      ].includes(op)
    ) {
      voiceNote = "";
      voiceProblem = "";
      return post(op);
    }
    if (op === "insert" || op === "original") {
      const target = op === "original" ? alternate : lastVoice;
      if (!target) return;
      const currentDraft = promptBox.value;
      const replace =
        currentDraft === alternate ||
        currentDraft === lastVoice ||
        !currentDraft;
      const next = replace ? target : currentDraft + " " + target;
      if (next.length > 4000) throw Error("Your draft is too long.");
      close();
      promptBox.value = next;
      resize();
      return;
    }
    if (op === "mic") {
      if (!native) return voice();
      close();
      post(listening ? "stopListening" : "dictate");
      return;
    }
    if (op === "askBeforeOpening")
      return post(askBeforeOpening ? "askBeforeOpeningOff" : "askBeforeOpeningOn");
    if (op === "readBack") return post(readBack ? "readBackOff" : "readBackOn");
    if (op === "sampleVoice") return post("sampleVoice");
    if (op === "cancelTurn") return post("stopListening");
    if (op === "read") {
      readReplies = !readReplies;
      post(readReplies ? "readOn" : "readOff");
      if (!readReplies) post("quiet");
      return paintVoice();
    }
    if (op === "wake") {
      voiceNote = "";
      voiceProblem = "";
      post(wake ? "disableWake" : "enableWake");
      return;
    }
    if (op === "tray") {
      tray = !tray;
      post(tray ? "trayOn" : "trayOff");
      return paintVoice();
    }
    if (op === "speak") return speak(id);
    if (op === "silence") return post("quiet");
    if (op === "dismiss") return close();
    if (op === "run") return execute();
    if (op === "halt") {
      b.disabled = true;
      await call("cancel", { running: true });
      return;
    }
    if (op === "save" && current) {
      const cmd = current.message;
      await cancel();
      return routineForm(cmd);
    }
    if (op === "newRoutine") return routineForm();
    if (op === "saveRoutine") {
      await call("routine", {
        title: $("#routineName").value,
        command: $("#commands").value,
      });
      return routines();
    }
    if (op === "useRoutine")
      return reviewCommand(
        board.routines.find((r) => r.id === id).command,
        true,
      );
    if (op === "useStudy")
      return reviewCommand(
        "Open VS Code then open GitHub then remind me in 30 minutes to stretch",
        true,
      );
    if (op === "removeRoutine") {
      await call("remove-routine", { id });
      return routines();
    }
    if (op === "undo")
      return preview(await call("undo", { id }), "Undo last move");
    if (op === "setTimer") {
      const text = $("#reminderText").value.trim(),
        when = $("#when").value,
        t = $("#clock").value;
      if (!text || !t || /\b(?:daily|tomorrow|at \d|in \d)\b/i.test(text))
        throw Error(
          "Enter the reminder text without a time, then choose a time below.",
        );
      return reviewCommand(
        "Remind me to " +
          text +
          " " +
          (when === "once" ? "" : when + " ") +
          "at " +
          t,
        true,
      );
    }
    if (op === "quickTimer")
      return reviewCommand("Remind me in 25 minutes to take a break", true);
    if (["snooze", "remove", "done"].includes(op)) {
      if (op === "remove" && b.dataset.sure !== "yes") {
        b.textContent = "Confirm removal";
        b.dataset.sure = "yes";
        return;
      }
      await call("reminder", { choice: op, id });
      await pollDue();
      if (dialog.open && $("#clock")) await timers();
      return;
    }
    if (op === "reveal") return call("reveal", { id: resultTurn, index: id });
  }
  async function cancel() {
    if (planning) {
      planning = null;
      await call("cancel", { planning: true });
    }
    if (current) {
      const token = current.token;
      current = null;
      await call("cancel", { token });
    }
  }
  function init() {
    $("#deskShortcuts").innerHTML =
      '<div class="shortcut-grid">' +
      shortcuts
        .map(([i, title], n) => button("example", title, i, n, "shortcut"))
        .join("") +
      '</div><div class="deskOptions">' +
      button("routines", "Routines", "layers", "", "") +
      button("timers", "Reminders", "bell", "", "") +
      button("voice", "Voice & tray", "mic", "", "") +
      "</div>";
    document.addEventListener("click", (e) => {
      const b = e.target.closest("[data-desk],[data-route]");
      if (!b || installing) return;
      if (b.dataset.route) select(b.dataset.route);
      else handle(b.dataset.desk, b.dataset.key, b).catch(issue);
    });
    dialog.addEventListener("close", () => {
      if (!dialog.open) cancel().catch(issue);
    });
    native?.addEventListener("message", voiceEvent);
    pollDue().catch(() => {});
    if (!native) setInterval(() => pollDue().catch(() => {}), 10000);
    sync();
  }
  return {
    init,
    loginPanel: () =>
      native
        ? '<section class="voiceGroup">' + loginOption() + "</section>"
        : "",
    paintVoice,
    select,
    preview,
    sync,
    maybeSpeak,
    result,
    listenButton: (id) =>
      native ? button("speak", "Listen", "volume-2", id, "") : "",
    get route() {
      return route;
    },
    get running() {
      return running;
    },
  };
})();
