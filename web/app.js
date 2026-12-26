"use strict";
const $ = (s) => document.querySelector(s);
const rail = $("#history"),
  dialog = $("dialog"),
  panel = $("#panel"),
  promptBox = $("#prompt");
const transcript = $("#transcript"),
  esc = (s) =>
    String(s ?? "").replace(
      /[&<>"']/g,
      (c) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[c],
    );
const icon = (name) =>
  '<svg aria-hidden="true"><use href="icons.svg#' + name + '"></use></svg>';
const token = location.hash.slice(1) || sessionStorage.getItem("session");
if (token) sessionStorage.setItem("session", token);
history.replaceState(null, "", "/");
document
  .querySelectorAll("[data-icon]")
  .forEach((el) => (el.innerHTML = icon(el.dataset.icon)));
let state,
  chat = 0,
  turns = [],
  installed = null,
  installing = false,
  noticeTimer,
  update = null,
  queryN = 0;
let jobs = [],
  revision = -1,
  pollTimer,
  serial = 0,
  view = 0,
  readID = 0,
  sidebarID = 0,
  submitting = false;
const drafts = new Map();
const samples = [
  "Write a Python function to reverse a linked list. Explain the code with an example.",
  "Explain binary search in simple English. Walk me through a small example.",
  "Create a 7-day DSA study plan for my campus placements. Give me one practice problem per day.",
];
function btn(act, text, i = "", cls = "", id = "", title = "") {
  return (
    '<button class="' +
    cls +
    '" data-act="' +
    act +
    '" data-id="' +
    esc(id) +
    '" title="' +
    esc(title || text) +
    '">' +
    (i ? icon(i) : "") +
    esc(text) +
    "</button>"
  );
}
function notify(text) {
  const el = $("#toast");
  el.textContent = text;
  el.hidden = false;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => (el.hidden = true), 4500);
}
function issue(e) {
  const msg = e.message || String(e);
  if (dialog.open) {
    $("#warning")?.remove();
    panel.insertAdjacentHTML(
      "beforeend",
      '<p class="problem" id="warning">' + esc(msg) + "</p>",
    );
    $("#warning").scrollIntoView({ block: "nearest" });
  } else notify(msg);
}
async function api(op, data = {}) {
  const res = await fetch("/api/" + op, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Orbit": token },
    body: JSON.stringify(data),
  });
  if (!res.ok) throw Error("Session expired. Reopen ORBIT.");
  const obj = await res.json();
  if (obj.error) throw Error(obj.error);
  return obj.value;
}
function name(model) {
  if (model === "assistant") return "PC assistant";
  if (model === "study") return "Local study notes";
  if (model === "geography") return "GeoNames · offline";
  if (model === "guided") return "Guided roadmap";
  if (model === "calculator") return "Local calculator";
  if (model === "solver") return "Local solver";
  if (model === "quick") return "Quick reply";
  return model === "qwen3:4b" ? "Qwen3 4B" : "Qwen3 1.7B";
}
function available() {
  return installed?.includes(state.config.model);
}
function renderStatus() {
  const display = state.config.display_name;
  $("#profileName").textContent = display || "Local user";
  $(".avatar").textContent = Array.from(display || "O")[0].toUpperCase();
  $("#helloName").textContent = display ? ", " + display : "!";
  $("#modelName").textContent = name(state.config.model);
  $("#connection").classList.toggle("connected", !!available());
  $("#status").textContent = available()
    ? "Local model"
    : installed === null
      ? "Set up Ollama"
      : "Get model";
  $("#version").textContent = update?.available
    ? "New version"
    : "v" + state.version;
  $("#version").classList.toggle("ready", !!update?.available);
  $("#memoryCount").textContent = state.notes.length || "";
}
function historyHTML(list) {
  return list
    .map(
      (c) =>
        '<div class="row history ' +
        (chat === c.id ? "current" : "") +
        '"><button data-act="open" data-id="' +
        c.id +
        '">' +
        (jobs.some((j) => j.chat === c.id)
          ? '<span class="pulse"></span>'
          : icon("message-square")) +
        '<span class="ellipsis">' +
        esc(c.title) +
        "</span></button>" +
        btn("edit", "", "ellipsis", "", c.id, "Chat options") +
        "</div>",
    )
    .join("");
}
async function refresh() {
  const id = ++sidebarID;
  const fresh = await api("state");
  if (id !== sidebarID) return;
  state = fresh;
  renderStatus();
  renderRail();
}
function renderRail() {
  rail.innerHTML =
    historyHTML(state.chats) || '<div class="empty">No conversations yet</div>';
}
async function models() {
  installed = (await api("models")).installed;
  renderStatus();
}
function show(title, body) {
  $("h2").textContent = title;
  panel.innerHTML = body;
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}
function close() {
  dialog.close();
  document.body.classList.remove("open");
}
function toggle(key, label) {
  return (
    '<label class="toggle"><input type="checkbox" id="' +
    key +
    '" ' +
    (state.config[key] === "1" ? "checked" : "") +
    ">" +
    esc(label) +
    "</label>"
  );
}
function modelChoice() {
  return (
    '<label>Local model<select id="model">' +
    state.models
      .map(
        (m) =>
          '<option value="' +
          m +
          '" ' +
          (state.config.model === m ? "selected" : "") +
          ">" +
          name(m) +
          (installed?.includes(m)
            ? " · Installed"
            : m.endsWith("4b")
              ? " · ~2.5 GB"
              : " · ~1.4 GB") +
          "</option>",
      )
      .join("") +
    "</select></label>"
  );
}
function setup() {
  let body = modelChoice();
  if (installed === null) {
    body +=
      '<div class="box"><h3>Connect Ollama</h3><p>1. Install Ollama for Windows and open it.<br>2. Return here and check the connection.<br>3. Download a model to start chatting offline.</p><a class="btn" target="_blank" rel="noreferrer" href="https://ollama.com/download/windows">Get Ollama ' +
      icon("arrow-up-right") +
      "</a>" +
      btn("recheck", "Check connection", "refresh-cw", "secondary") +
      "</div>";
  } else if (!available()) {
    body +=
      '<div class="box"><h3>Download ' +
      name(state.config.model) +
      "</h3><p>Ollama is connected. Download the model once to use it offline. This may take a few minutes.</p>" +
      btn("pull", "Download model", "download", "primary") +
      "</div>";
  } else {
    body +=
      '<div class="box"><h3>Ready on this device</h3><p>Ollama is running. ORBIT releases the model after five idle minutes.</p>' +
      btn("close", "Back to chat", "check", "primary") +
      "</div>";
  }
  show(
    "Model setup",
    body +
      "<p>Start with 1.7B to use less memory. Try 4B for more complex questions and compare both in Benchmarks.</p>",
  );
}
async function settings(changes = {}) {
  const c = state.config;
  await api("settings", {
    model: c.model,
    learn: c.learn === "1",
    recall: c.recall === "1",
    auto: c.auto === "1",
    ...changes,
  });
  await refresh();
}
function preferences() {
  show(
    "Settings",
    btn(
      "model",
      name(state.config.model) + " · Model setup",
      "cpu",
      "panel-button",
    ) +
      Desk.loginPanel() +
      '<button class="panel-button" data-desk="voice">' +
      icon("mic") +
      "Voice &amp; startup</button>" +
      '<div class="row"><label>Display name (optional)<input maxlength="32" id="displayName" placeholder="Your name" value="' +
      esc(state.config.display_name) +
      '"></label>' +
      btn("saveName", "Save", "check", "secondary") +
      "</div>" +
      toggle("learn", "Learn response style from my feedback") +
      "<p>Shorter and More detail train a small local preference model on your questions. It never modifies Qwen’s weights. Turn this off to stop applying your preferences.</p>" +
      toggle("recall", "Find related messages in other chats") +
      "<p>Include up to one matching exchange from your last 200 completed turns. Keyword matches can be wrong. Recent messages from this chat are usually included. Source-only requests can omit prior context.</p>" +
      toggle("auto", "Check GitHub for updates on launch") +
      "<p>Switches save automatically. ORBIT stores chats and preferences locally in an unencrypted SQLite file in %LOCALAPPDATA%\\ORBIT.</p>" +
      btn(
        "updates",
        "Updates · v" + state.version,
        "circle-arrow-down",
        "secondary",
      ),
  );
  Desk.paintVoice();
}
function memory() {
  const rows = state.notes
    .map(
      (n) =>
        '<div class="box"><p>' +
        esc(n.body) +
        '</p><div class="row">' +
        btn("editNote", "Edit", "pencil", "", n.id) +
        btn("forget", "Remove", "trash-2", "danger", n.id) +
        "</div></div>",
    )
    .join("");
  const examples = state.samples
    .map(
      (t) =>
        '<div class="row"><div class="ellipsis">' +
        esc(t.question) +
        "</div><small>" +
        (t.style === "brief" ? "Shorter" : "More detail") +
        "</small>" +
        btn("clearOne", "", "x", "", t.id, "Forget feedback") +
        "</div>",
    )
    .join("");
  show(
    "Memory",
    toggle("recall", "Find related messages in other chats") +
      "<p>ORBIT compares your question with up to 200 recent exchanges on this device. It can include one related exchange. Matches may be wrong.</p><p>Keep up to 10 notes for future chats. ORBIT includes your most recent notes in the local prompt, up to 1,200 characters.</p>" +
      btn("editNote", "Add a memory", "plus", "primary") +
      rows +
      "<h3>Response preferences · " +
      state.samples.length +
      "</h3><p>Use Shorter or More detail below a reply to teach ORBIT your preference for similar questions. The latest 500 examples are used.</p>" +
      examples +
      (examples
        ? btn("reset", "Clear all feedback", "trash-2", "danger")
        : "") +
      btn("settings", "Learning settings", "settings", "secondary"),
  );
}
function benchmark() {
  const rows = state.results
    .map(
      (r) =>
        '<div class="box"><h3>' +
        name(r.model) +
        "</h3><p>" +
        r.first +
        " s to first text · " +
        (r.speed ?? "—") +
        " tokens/s<br>" +
        r.tokens +
        " tokens in " +
        r.elapsed +
        " s · " +
        esc(r.created) +
        " UTC</p></div>",
    )
    .join("");
  show(
    "Benchmarks",
    modelChoice() +
      "<p>Compare the same binary search question with each local model. The first run may include model loading. Run each twice with your laptop plugged in.</p>" +
      (available()
        ? btn("run", "Run benchmark", "play", "primary")
        : btn("model", "Set up model", "cpu", "primary")) +
      "<h3>Recent results</h3>" +
      (rows || "<p>No runs yet. Results stay on this device.</p>"),
  );
}
function updatesPage(msg = "") {
  show(
    "Updates",
    '<div class="box"><h3>ORBIT · v' +
      state.version +
      "</h3><p>" +
      esc(state.repo) +
      " · Stable releases</p>" +
      (update?.available
        ? "<h3>Version " +
          esc(update.version) +
          " available</h3><p>" +
          esc(update.notes) +
          "</p>" +
          (state.windows
            ? btn("install", "Download and restart", "download", "primary")
            : "<p>Automatic installation requires the Windows app.</p>")
        : "") +
      '<p id="updateStatus">' +
      esc(msg || (update && !update.available ? "You’re up to date." : "")) +
      "</p>" +
      btn("check", "Check for updates", "refresh-cw", "secondary") +
      "</div>" +
      "<p>Updates download directly from GitHub. No account or GitHub CLI required. ORBIT checks the SHA-256 checksum before installing.</p>" +
      toggle("auto", "Check on launch") +
      '<details><summary>Update verification</summary><p>ORBIT checks the SHA-256 digest from GitHub. A trusted publisher key also requires a valid Ed25519 signature. Only enter a public key you verified separately.</p><label>Optional signing public key<input id="pub" value="' +
      esc(state.config.key) +
      '" placeholder="Base64 public key"></label>' +
      btn("saveKey", "Save key", "", "secondary") +
      "</details>",
  );
}
function codeBlock(text, language = "") {
  const header = text.match(/^([a-zA-Z0-9+#.-]{1,20})[ \t]*\r?\n/);
  if (
    !language &&
    header &&
    /^(python3?|py|js|ts|typescript|javascript|json|jsx|tsx|yaml|xml|html|css|rust|go|java|c|c#|c\+\+|cpp|csharp|sh|bash|powershell|sql|php|ruby|text|plaintext|markdown|diff|kotlin|swift|r|scala|dart|lua)$/i.test(
      header[1],
    )
  ) {
    language = header[1];
    text = text.slice(header[0].length);
  }
  return (
    '<div class="snippet"><div class="snippet-bar">' +
    esc(language || "Code") +
    '<button data-act="copyCode">' +
    icon("copy") +
    "Copy code</button></div><pre><code>" +
    esc(text.replace(/^\r?\n/, "").replace(/\r?\n$/, "")) +
    "</code></pre></div>"
  );
}
function content(s) {
  return s
    .split("\x60\x60\x60")
    .map((part, i) =>
      i % 2
        ? codeBlock(part)
        : esc(part)
            .replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>")
            .replace(
              /^#{1,4} +(.+)$/gm,
              '<strong class="section-title">$1</strong>',
            )
            .replace(/`([^`\n]+)`/g, "<code>$1</code>"),
    )
    .join("");
}
function question(s) {
  return (
    '<article class="user"><div class="bubble">' + esc(s) + "</div></article>"
  );
}
function assistant(text, meta = "") {
  return (
    '<article><div class="by"><img src="logo.svg" alt="">ORBIT <small>' +
    esc(meta) +
    '</small></div><div class="reply">' +
    text +
    "</div></article>"
  );
}
function localReference(t) {
  if (!t.reference) return "";
  return (
    '<details class="local-check" open><summary>Local calculation</summary><div>' +
    esc(t.reference) +
    "</div><small>Check the inputs against your question. ORBIT calculates this separately from the model.</small></details>"
  );
}
function renderTurn(t) {
  const actions =
    t.state === "done" &&
    !t.plan &&
    state.models.includes(t.model) &&
    state.config.learn === "1"
      ? btn(
          "brief",
          "Shorter",
          "align-left",
          t.style === "brief" ? "active" : "",
          t.id,
        ) +
        btn(
          "detail",
          "More detail",
          "layers",
          t.style === "detail" ? "active" : "",
          t.id,
        )
      : "";
  if (t.state === "pending") {
    return (
      question(t.question) +
      localReference(t) +
      assistant(
        '<span id="stream"></span><div class="live" role="status"></div>',
        name(t.model),
      )
    );
  }
  return (
    question(t.question) +
    localReference(t) +
    (t.code_warning
      ? '<div class="code-warning" role="note"><strong>Check this Python example</strong>' +
        esc(t.code_warning) +
        "</div>"
      : "") +
    assistant(
      t.model === "assistant"
        ? Desk.result(t)
        : t.plan
          ? renderPlan(t)
          : t.used?.includes("JSON syntax checked")
            ? codeBlock(t.answer, "json")
            : content(t.answer),
      name(t.model) + (t.used ? " · " + t.used : ""),
    ) +
    '<article class="actions">' +
    (t.answer ? btn("copy", "Copy", "copy", "", t.id) : "") +
    (t.answer && !t.plan ? Desk.listenButton(t.id) : "") +
    actions +
    (t.used?.includes("Deep study") && t.state === "done"
      ? btn("simplify", "Simplify", "layers", "", t.id) +
        btn("practice", "Quiz me", "book-open", "", t.id)
      : "") +
    (t.state === "done"
      ? ""
      : '<span class="notice">' +
        (t.error
          ? esc(t.error)
          : t.state === "stopped"
            ? "Stopped"
            : t.state === "limited"
              ? "Reply limit reached"
              : esc(t.state)) +
        "</span>" +
        btn("retry", "Retry", "rotate-ccw", "", t.id)) +
    "</article>"
  );
}
function bottom() {
  transcript.scrollTop = transcript.scrollHeight;
}
function talking(yes) {
  transcript.hidden = !yes;
  $("#welcome").hidden = yes;
  $("#quick").hidden = yes;
  document.body.classList.toggle("talking", yes);
  Desk.sync();
}
// Typeset finished responses locally. Never interpret user code or contact a CDN.
function typeset() {
  if (!window.katex) return;
  const chunks =
    /\$\$([\s\S]{1,1500}?)\$\$|\\\[([\s\S]{1,1500}?)\\\]|\\\(([^\n]{1,600}?)\\\)|(?<![\\$])\$([^$\n]{1,500})\$(?!\d)/g;
  for (const reply of transcript.querySelectorAll(".reply")) {
    if (reply.querySelector(".roadmap, #stream, .pc-report")) continue;
    const walk = document.createTreeWalker(reply, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walk.nextNode()) {
      const node = walk.currentNode;
      if (!node.parentElement.closest("pre,code") && /[$\\]/.test(node.data))
        nodes.push(node);
    }
    let left = 80;
    for (const node of nodes) {
      const parts = document.createDocumentFragment();
      let pos = 0;
      for (const match of node.data.matchAll(chunks)) {
        if (left-- <= 0) break;
        const expr = (match[1] || match[2] || match[3] || match[4]).trim();
        if (
          !expr ||
          /\\(?:href|url|html|includegraphics|def|gdef|newcommand)/i.test(
            expr,
          ) ||
          (match[4] && !/[\\=+*^_<>/]|^[a-zA-Z]$/.test(expr))
        )
          continue;
        const displayMode = !!(match[1] || match[2]);
        const span = document.createElement("span");
        span.className = displayMode ? "formula block" : "formula";
        try {
          katex.render(expr, span, {
            displayMode,
            output: "mathml",
            strict: "error",
            trust: false,
            maxSize: 8,
            maxExpand: 150,
            throwOnError: true,
          });
        } catch {
          continue;
        }
        parts.append(node.data.slice(pos, match.index), span);
        pos = match.index + match[0].length;
      }
      if (pos) {
        parts.append(node.data.slice(pos));
        node.replaceWith(parts);
      }
    }
  }
}
function paint() {
  transcript.innerHTML = turns.map(renderTurn).join("");
  typeset();
  talking(!!chat);
  renderActivity();
}
async function loadTurns(scroll = false) {
  const n = ++readID,
    id = chat;
  const next = id ? await api("chat", { id }) : [];
  if (n !== readID || id !== chat) return;
  const follow = scroll || nearEnd();
  turns = next;
  paint();
  if (follow) {
    const latest = turns.at(-1);
    if (latest?.plan) scrollPlan(latest.id);
    else bottom();
  }
}
async function openChat(id) {
  close();
  if (chat !== id) drafts.set(chat, promptBox.value);
  view++;
  chat = id;
  turns = [];
  paint();
  renderRail();
  promptBox.value = drafts.get(id) || "";
  resize();
  promptBox.focus();
  await loadTurns(true);
}
function resize() {
  $("#replace").hidden = !activeChat() || !promptBox.value.trim();
  promptBox.style.height = "auto";
  promptBox.style.height = Math.min(160, promptBox.scrollHeight) + "px";
  $("#length").textContent =
    promptBox.value.length > 3500 ? promptBox.value.length + "/4000" : "";
}
function nearEnd() {
  return (
    transcript.scrollHeight - transcript.scrollTop - transcript.clientHeight <
    100
  );
}
function activeChat() {
  return chat && jobs.find((j) => j.chat === chat);
}
function progressText(job) {
  if (job.status === "Queued")
    return "Queued · another task is using the model";
  if (job.kind === "pull") return job.status;
  const phase =
    job.elapsed >= 6 && job.status === "Waiting for the model"
      ? "Still waiting for Ollama"
      : job.status;
  return phase + " · " + job.elapsed + "s";
}
function renderActivity() {
  const current = activeChat(),
    send = $("#send");
  const follow = nearEnd();
  if (current && $("#stream")) {
    const target = $("#stream");
    if (target.textContent !== current.text) target.textContent = current.text;
    $(".live").textContent = progressText(current);
    if (follow) bottom();
  }
  if (send.classList.contains("stopping") !== !!current)
    send.innerHTML = current ? icon("square") + "Stop" : icon("arrow-up");
  $("#replace").hidden = !current || !promptBox.value.trim();
  send.title = current ? "Stop generating (Esc)" : "Send message";
  send.setAttribute("aria-label", send.title);
  send.classList.toggle("stopping", !!current);
  $("#progress").hidden = !jobs.length;
  const first = jobs[0];
  if (first) {
    const label =
      first.kind === "ask"
        ? "Reply"
        : first.kind === "pull"
          ? "Model download"
          : "Benchmark";
    const title =
      label +
      " · " +
      (first.status === "Queued" ? "Queued" : first.elapsed + "s") +
      (jobs.length > 1 ? " +" + (jobs.length - 1) : "");
    $("#progressTitle").textContent = title;
  }
  if (dialog.open && $("#tasks")) {
    const ids = jobs.map((j) => j.id).join();
    if ($("#tasks").dataset.ids !== ids) taskPage();
    else
      for (const j of jobs) $("#status" + j.id).textContent = progressText(j);
  }
}
function taskPage() {
  show(
    "Active tasks",
    '<div id="tasks" data-ids="' +
      jobs.map((j) => j.id).join() +
      '">' +
      jobs
        .map(
          (j) =>
            '<div class="box"><h3>' +
            esc(
              j.chat
                ? state.chats.find((c) => c.id === j.chat)?.title || "Chat"
                : j.kind === "pull"
                  ? "Model download"
                  : "Benchmark",
            ) +
            '</h3><p id="status' +
            j.id +
            '">' +
            esc(progressText(j)) +
            '</p><div class="row">' +
            (j.chat
              ? btn("open", "Open chat", "message-square", "", j.chat)
              : "") +
            btn("stop", "Stop", "square", "danger", j.id) +
            "</div></div>",
        )
        .join("") +
      (jobs.length ? "" : "<p>No active tasks.</p>") +
      "</div><p>ORBIT runs one model request at a time. You can keep working in other chats.</p>",
  );
}
async function syncJobs(scroll = false) {
  const n = ++serial;
  clearTimeout(pollTimer);
  try {
    const data = await api("progress");
    if (n !== serial) return;
    const changed = revision !== data.revision;
    const finished = jobs.filter((j) => !data.jobs.some((k) => k.id === j.id));
    jobs = data.jobs;
    revision = data.revision;
    renderActivity();
    if (changed || scroll) {
      await Promise.all([refresh(), loadTurns(scroll)]);
      if (n !== serial) return;
      if (finished.some((j) => j.chat === chat)) Desk.maybeSpeak();
      const tool = data.tool;
      if (tool && finished.some((j) => j.id === tool.id)) {
        await models();
        const end =
          tool.error ||
          (tool.state === "stopped"
            ? "Stopped"
            : tool.kind === "pull"
              ? "Model downloaded"
              : "Benchmark saved");
        if (dialog.open && $("#tasks") && !jobs.length) {
          if (tool.kind === "pull") setup();
          else benchmark();
          if (tool.error) issue(Error(end));
        } else notify(end);
      }
    }
  } finally {
    if (n === serial && jobs.length)
      pollTimer = setTimeout(() => syncJobs().catch(issue), 170);
  }
}
async function stopJob(id) {
  if (!id) return;
  await api("stop", { id });
  await syncJobs();
}
async function ask({
  message = promptBox.value.trim(),
  mode = $("#depth").value,
  plan = null,
  fresh = false,
} = {}) {
  if (!message || submitting || (!fresh && activeChat())) return;
  if (
    !chat &&
    mode === "auto" &&
    !plan &&
    /^(?:please )?(?:(?:create|generate|make|build|give)(?: me)? )?(?:a )?(?:road ?map|study plan)[.!?]*$/i.test(
      message,
    )
  ) {
    return studyHub();
  }
  const old = chat,
    page = view;
  submitting = true;
  try {
    const classify =
      !plan &&
      !fresh &&
      Desk.route !== "chat" &&
      message === promptBox.value.trim();
    const start = await api(classify ? "send" : "start", {
      kind: "ask",
      message,
      id: fresh ? 0 : old,
      mode,
      plan,
      route: Desk.route,
    });
    if (start.preview) {
      if (view === page && old === chat && !dialog.open)
        return Desk.preview(start.preview, message);
      return;
    }
    if (view === page) {
      if (fresh) {
        drafts.set(old, promptBox.value);
        promptBox.value = "";
        close();
      } else if (promptBox.value.trim() === message) {
        promptBox.value = "";
        drafts.delete(old);
      }
      chat = start.chat;
      resize();
    } else if (!fresh && drafts.get(old)?.trim() === message)
      drafts.delete(old);
    await syncJobs(view === page);
    if (view === page) {
      if (start.quick && chat === start.chat) Desk.maybeSpeak();
      if (!dialog.open) promptBox.focus();
    }
  } finally {
    submitting = false;
  }
}
async function task(kind) {
  const job = await api("start", { kind });
  jobs.push({ ...job, kind, status: "Queued", elapsed: 0 });
  taskPage();
  await syncJobs();
}
async function check(manual = true) {
  if (manual) updatesPage("Checking GitHub…");
  try {
    update = await api("check");
    renderStatus();
    if (manual && dialog.open && $("#updateStatus")) updatesPage();
  } catch (e) {
    update = null;
    renderStatus();
    if (manual && dialog.open && $("#updateStatus")) updatesPage(e.message);
  }
}
async function action(a, id) {
  if (a === "collapse")
    return document.body.classList.toggle(
      matchMedia("(max-width:820px)").matches ? "open" : "closed",
    );
  if (installing) return;
  if (a === "study") {
    if (Desk.route === "assistant") Desk.select("auto");
    return studyHub();
  }
  if (a === "simplify" || a === "practice") return followLesson(a, id);
  if (a === "tasks") return taskPage();
  if (a === "stop") return stopJob(id);
  if (a === "replace" && activeChat()) {
    const here = view;
    await stopJob(activeChat().id);
    if (here === view) await ask();
    return;
  }
  if (a === "send" && activeChat()) return stopJob(activeChat().id);
  if (a === "close" && !Desk.running) return close();
  if (a === "new" || a === "open") return openChat(id);
  if (a === "send") return ask();
  if (a === "sample") {
    promptBox.value = samples[id];
    resize();
    return promptBox.focus();
  }
  if (a === "model" || a === "recheck") {
    await models();
    return setup();
  }
  if (a === "saveName") {
    await api("profile", { name: $("#displayName").value });
    await refresh();
    close();
    return notify("Profile saved on this device");
  }
  if (a === "settings") return preferences();
  if (a === "memory") return memory();
  if (a === "bench") {
    await models();
    return benchmark();
  }
  if (a === "run" || a === "pull")
    return task(a === "run" ? "benchmark" : "pull");
  if (a === "search") {
    show(
      "Search chats",
      '<input id="search" placeholder="Search titles and messages" aria-label="Search"><div id="found">' +
        historyHTML(state.chats) +
        "</div>",
    );
    $("#search").focus();
    return;
  }
  if (a === "edit") {
    const c = state.chats.find((x) => x.id === id);
    return show(
      "Chat options",
      '<label>Title<input id="title" maxlength="80" value="' +
        esc(c?.title || "") +
        '"></label><div class="row">' +
        btn("confirmDelete", "Delete chat", "trash-2", "danger", id) +
        btn("rename", "Save title", "check", "primary", id) +
        "</div>",
    );
  }
  if (a === "confirmDelete")
    return show(
      "Delete this chat?",
      '<p>This removes all messages, roadmaps, progress and feedback for this chat. You cannot undo it.</p><div class="row">' +
        btn("close", "Cancel") +
        btn("delete", "Delete chat", "trash-2", "danger", id) +
        "</div>",
    );
  if (a === "delete" || a === "rename") {
    await api(a, { id, title: $("#title")?.value });
    close();
    if (a === "delete") {
      if (id === chat) {
        promptBox.value = "";
        await openChat(0);
      }
      drafts.delete(id);
      await syncJobs();
    } else await refresh();
    return;
  }
  if (a === "copy")
    return navigator.clipboard
      .writeText(turns.find((t) => t.id === id).answer)
      .then(() => notify("Copied"));
  if (a === "retry") {
    promptBox.value = turns.find((t) => t.id === id).question;
    return ask();
  }
  if (a === "brief" || a === "detail" || a === "clearOne") {
    const style =
      a === "clearOne" || turns.find((t) => t.id === id)?.style === a
        ? null
        : a;
    await api("feedback", { id, style });
    await refresh();
    const t = turns.find((t) => t.id === id);
    if (t) t.style = style;
    paint();
    if (a === "clearOne") return memory();
    return notify(
      style ? "Preference learned for similar questions" : "Preference removed",
    );
  }
  if (a === "editNote")
    return show(
      id ? "Edit memory" : "Add a memory",
      '<label>What should ORBIT remember?<textarea id="note" rows="4" maxlength="250" placeholder="I prefer examples in Python.">' +
        esc(state.notes.find((n) => n.id === id)?.body) +
        "</textarea></label>" +
        btn("note", "Save memory", "check", "primary", id),
    );
  if (a === "reset")
    return show(
      "Clear response preferences?",
      "<p>Keep all chats and notes. Remove all training labels.</p>" +
        btn("confirmReset", "Clear all feedback", "trash-2", "danger"),
    );
  if (["note", "forget", "confirmReset"].includes(a)) {
    await api(a === "confirmReset" ? "reset" : a, {
      id,
      note: $("#note")?.value,
    });
    if (a === "confirmReset") {
      turns.forEach((t) => (t.style = null));
      paint();
    }
    await refresh();
    return memory();
  }
  if (a === "updates") return updatesPage();
  if (a === "saveKey") {
    await api("channel", { key: $("#pub").value });
    await refresh();
    update = null;
    return updatesPage("Verification setting saved.");
  }
  if (a === "check") return check();
  if (a === "install") {
    installing = true;
    show(
      "Updating ORBIT",
      "<p>Downloading and verifying the update. ORBIT will reopen automatically.</p>",
    );
    try {
      await api("install", { version: update.version });
      show("Restarting", "<p>You can close this window.</p>");
      window.chrome?.webview?.postMessage("restart");
    } catch (e) {
      installing = false;
      throw e;
    }
  }
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-act]");
  if (b?.dataset.act === "copyCode") {
    navigator.clipboard
      .writeText(b.closest(".snippet").querySelector("code").textContent)
      .then(() => notify("Code copied"))
      .catch(issue);
    return;
  }
  if (b) action(b.dataset.act, Number(b.dataset.id) || 0).catch(issue);
});
dialog.addEventListener("cancel", (e) => {
  if (installing || Desk.running) e.preventDefault();
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !dialog.open && activeChat()) {
    e.preventDefault();
    stopJob(activeChat().id).catch(issue);
  }
  if (e.ctrlKey && e.key.toLowerCase() === "k" && !dialog.open) {
    e.preventDefault();
    action("new", 0).catch(issue);
  }
  if (
    e.key === "Enter" &&
    !e.shiftKey &&
    !e.isComposing &&
    e.target === promptBox
  ) {
    e.preventDefault();
    if (activeChat()) {
      if (promptBox.value.trim())
        notify("Choose Send instead to stop the reply and send your draft.");
    } else ask().catch(issue);
  }
});
let warmTimer,
  warmAfter = 0;
promptBox.addEventListener("input", () => {
  resize();
  clearTimeout(warmTimer);
  if (!state?.windows || !available() || Date.now() < warmAfter) return;
  warmTimer = setTimeout(() => {
    if (
      document.hidden ||
      document.activeElement !== promptBox ||
      promptBox.value.trim().length < 12 ||
      Desk.route === "assistant" ||
      jobs.length ||
      submitting
    )
      return;
    warmAfter = Date.now() + 240000;
    api("warm").catch(() => {});
  }, 500);
});
panel.addEventListener("input", async (e) => {
  if (e.target.id === "search") {
    const n = ++queryN;
    try {
      const { chats } = await api("state", { search: e.target.value });
      if (n === queryN && $("#found"))
        $("#found").innerHTML =
          historyHTML(chats) || "<p>No matching chats</p>";
    } catch (err) {
      issue(err);
    }
  }
});
panel.addEventListener("change", async (e) => {
  const t = e.target;
  try {
    if (t.id === "model") {
      const bench = $("h2").textContent === "Benchmarks";
      await settings({ model: t.value });
      if (bench) benchmark();
      else setup();
    } else if (
      t.type === "checkbox" &&
      ["learn", "recall", "auto"].includes(t.id)
    ) {
      await settings({ [t.id]: t.checked });
      paint();
    }
  } catch (err) {
    issue(err);
  }
});
async function init() {
  await syncJobs();
  Desk.init();
  promptBox.focus();
  window.chrome?.webview?.postMessage("ready");
  await models();
  // Ollama can start after ORBIT when Windows signs in. Only check for the
  // installed model when the window is restored. This does not load it.
  if (state.windows) {
    window.addEventListener("focus", () => {
      if (!available()) models().catch(() => {});
    });
  }
  if (state.config.auto === "1") check(false);
  setInterval(
    () => api("heartbeat").catch(() => notify("Reopen ORBIT to reconnect.")),
    30000,
  );
}
init().catch((e) => {
  window.chrome?.webview?.postMessage(
    "test-error during startup: " + e.message,
  );
  issue(e);
});
