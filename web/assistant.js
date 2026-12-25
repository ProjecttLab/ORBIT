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
    lastRead = 0;
  let warned = "",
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
    $("#wakeBadge").hidden = !wake;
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
        button("halt", "Stop remaining steps", "square"),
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
        "<details><summary>Supported tools</summary><p>Notepad, Calculator, Paint, File Explorer, VS Code, Chrome, Edge, Firefox, Word, Excel and PowerPoint. Apps must already be installed.</p><p>Try “Open sound settings”, “Volume down”, “Toggle mute”, “Next track”, “Open Downloads”, “Search Google for internships” or “Research the Moon”. Research retrieves English Wikipedia excerpts.</p></details>" +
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
  function voice() {
    show(
      "Voice & tray",
      native
        ? "<p>Use the microphone to dictate into the composer. Check the words and press Send yourself. Windows speech recognition requires a local English recognizer and microphone access.</p>" +
            button(
              "mic",
              listening ? "Stop listening" : "Start dictation",
              "mic",
            ) +
            button(
              "read",
              readReplies
                ? "Turn off spoken replies"
                : "Read new replies aloud",
              "volume-2",
            ) +
            button(
              "wake",
              wake ? "Stop listening for Hey ORBIT" : "Enable Hey ORBIT",
              "radio",
            ) +
            "<p>While enabled, the microphone listens locally for “Hey Orbit”. Wait for the chime, then dictate. This turns off on exit.</p>" +
            button(
              "tray",
              tray ? "Close exits the app" : "Keep running when closed",
              "monitor",
            ) +
            "<p>" +
            (tray
              ? "Close now hides ORBIT. Right-click the tray icon to exit."
              : "Close exits ORBIT. Tray mode is optional for this session.") +
            " Use Ctrl + Alt + Space to bring ORBIT to the front when the shortcut is available.</p>"
        : "<p>Voice input, speech playback and tray mode need the installed Windows app. Typed commands work without a microphone.</p>",
    );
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
    if (msg === "listen" || msg === "idle") {
      listening = msg === "listen";
      if (listening) notify("Listening…");
    } else if (msg === "wakeOn" || msg === "wakeOff") wake = msg === "wakeOn";
    else if (msg === "speaking" || msg === "silent")
      speaking = msg === "speaking";
    else if (msg === "tick") {
      pollDue().catch(() => {});
      return;
    } else if (msg === "focus") promptBox.focus();
    else if (msg.startsWith("error:")) notify(msg.slice(6));
    else if (msg.startsWith("dictation:")) {
      lastVoice = msg.slice(10);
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
    if (op === "voice") {
      voice();
      if (lastVoice)
        panel.insertAdjacentHTML(
          "beforeend",
          button("insert", "Insert last dictation", "mic"),
        );
      return;
    }
    if (op === "insert") {
      if (promptBox.value.length + lastVoice.length >= 4000)
        throw Error("Your draft is too long.");
      close();
      promptBox.value += (promptBox.value ? " " : "") + lastVoice;
      resize();
      return;
    }
    if (op === "mic") {
      if (!native) return voice();
      close();
      post(listening ? "stopListening" : "dictate");
      return;
    }
    if (op === "read") {
      readReplies = !readReplies;
      if (!readReplies) post("quiet");
      return voice();
    }
    if (op === "wake") {
      post(wake ? "disableWake" : "enableWake");
      close();
      return;
    }
    if (op === "tray") {
      tray = !tray;
      post(tray ? "trayOn" : "trayOff");
      return voice();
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
