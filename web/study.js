"use strict";
const studyBooks = {
  Python: ["Python tutorial", "https://docs.python.org/3/tutorial/"],
  DSA: ["Open Data Structures", "https://opendatastructures.org/ods-python/"],
  SQL: ["SQLite reference", "https://www.sqlite.org/lang_select.html"],
};

async function studyHub() {
  const plans = await api("roadmaps");
  show(
    "Study",
    `
 <form id="builder">
 <label>What do you want to learn?<input id="topic" placeholder="Try Python or computer networks" required maxlength="140" autocomplete="off"></label>
 <div class="presets">${Object.keys(studyBooks)
   .map(
     (name) =>
       `<button type="button" class="secondary" data-topic="${name}">${name}</button>`,
   )
   .join("")}</div>
 <div class="choices">
 <label>Level<select id="level"><option>Beginner</option><option>Intermediate</option><option>Advanced</option></select></label>
 <label>Days<input id="days" type="number" min="1" max="365" value="28" required></label>
 <label>Min per day<input id="minutes" type="number" min="5" max="480" value="45" required></label>
 </div>
 <p id="planHint">Beginner Python, DSA and SQL include offline lessons. Other plans use your local AI and may take a few minutes.</p>
 <button class="primary">${icon("layers")}Create roadmap</button>
 </form>
 ${
   plans.length
     ? `<div class="saved"><h3>Your roadmaps</h3>${plans
         .map(
           (p) => `<button class="panel-button" data-resume="${p.turn}">
 <span>${esc(p.topic)}<small>${esc(p.level)} · ${p.days}d · ${p.minutes} min/day</small></span>
 <span>${p.completed}/${p.count}</span>${icon("chevron-right")}</button>`,
         )
         .join("")}</div>`
     : ""
 }
 <p>In chat, Auto recognizes learning goals. Choose Deep study for a detailed explanation or Quick to skip extra thinking. AI answers can contain mistakes.</p>`,
  );
  const form = $("#builder"),
    topic = $("#topic"),
    level = $("#level");
  const hint = () => {
    const ready =
      level.value === "Beginner" &&
      /^(python|dsa|sql)$/i.test(topic.value.trim());
    $("#planHint").textContent = ready
      ? "Ready offline. Includes worked examples, practice and self-checks."
      : "Beginner Python, DSA and SQL include offline lessons. Other plans use your local AI and may take a few minutes.";
  };
  form.oninput = hint;
  form.querySelectorAll("[data-topic]").forEach(
    (button) =>
      (button.onclick = () => {
        topic.value = button.dataset.topic;
        level.value = "Beginner";
        hint();
      }),
  );
  form.onsubmit = async (e) => {
    e.preventDefault();
    const plan = {
      topic: topic.value.trim(),
      level: level.value,
      days: $("#days").valueAsNumber,
      minutes: $("#minutes").valueAsNumber,
    };
    const message = `Build a ${plan.days}-day ${plan.level.toLowerCase()} roadmap for ${plan.topic}. I have ${plan.minutes} minutes a day.`;
    try {
      await ask({ message, plan, fresh: true });
    } catch (e) {
      issue(e);
    }
  };
  panel.querySelectorAll("[data-resume]").forEach(
    (b) =>
      (b.onclick = async () => {
        const p = plans.find((p) => p.turn === Number(b.dataset.resume));
        try {
          await openChat(p.chat);
          scrollPlan(p.turn);
        } catch (e) {
          issue(e);
        }
      }),
  );
  topic.focus();
}

function scrollPlan(id) {
  $("#plan" + id)?.scrollIntoView({ block: "start" });
}

function renderPlan({ id, plan: p }) {
  const n = p.steps.length,
    completed = p.done.length;
  const next = p.steps.findIndex((s, i) => !p.done.includes(i));
  const learn = Math.round(p.minutes * 0.3),
    review = Math.max(1, Math.round(p.minutes * 0.2));
  const book = p.builtin ? studyBooks[p.topic] : null;
  return `<section id="plan${id}" data-turn="${id}" class="roadmap">
 <div class="plan-head">
 <div class="goal"><h3>${esc(p.topic)}</h3><span class="count">${completed === n ? "Complete" : completed + " of " + n + " done"}</span></div>
 <div class="schedule">${esc(p.level)} · ${p.days} day${p.days === 1 ? "" : "s"} · ${p.minutes} min/day</div>
 <progress value="${completed}" max="${n}" aria-label="Roadmap progress"></progress>
 <div class="routine">${icon("timer")}Learn ${learn} min · Practice ${p.minutes - learn - review} min · Review ${review} min</div>
 ${p.days < n || p.days * p.minutes < n * 20 ? '<div class="notice">This is a fast overview. Allow more time for projects and review.</div>' : ""}
 ${book ? `<a target="_blank" rel="noreferrer noopener" href="${book[1]}">${book[0]} ${icon("arrow-up-right")}</a>` : '<div class="notice">Local AI plan · Check facts and answers against your course material.</div>'}
 </div>
 ${p.steps
   .map(
     (
       s,
       i,
     ) => `<details class="unit" data-unit="${i}" ${i === next ? "open" : ""}>
 <summary><span class="number">${p.done.includes(i) ? icon("check") : i + 1}</span><span><small>${esc(s.span)}</small>${esc(s.title)}</span>${icon("chevron-down")}</summary>
 <div class="lesson">
 <p>${esc(s.learn)}</p>
 ${s.example ? `<pre><code>${esc(s.example)}</code><samp>${esc(s.output)}</samp></pre>` : ""}
 <h4>Try it</h4><p>${esc(s.task)}</p>
 <div class="check"><h4>Check yourself</h4>${esc(s.check)}
 <details><summary>Show answer</summary><p>${esc(s.answer)}</p></details></div>
 <div class="lesson-actions">
 <button data-study="teach" title="Get an explanation with your local AI">${icon("book-open")}Teach me</button>
 <button data-study="quiz" title="Ask your local AI for a new practice question">${icon("graduation-cap")}Quiz me</button>
 <button data-study="mark" class="secondary">${p.done.includes(i) ? "Undo completion" : "Mark complete"}</button></div>
 </div></details>`,
   )
   .join("")}</section>`;
}

async function followLesson(action, id, index) {
  const t = turns.find((t) => t.id === id);
  if (!t) return;
  if (action === "mark") {
    const p = t.plan,
      completed = !p.done.includes(index);
    const result = await api("study-progress", { id, index, completed });
    const target = $("#plan" + id);
    if (!target) return;
    const current = turns.find((t) => t.id === id);
    current.plan.done = result.done;
    target.outerHTML = renderPlan(current);
    const focus =
      $("#plan" + id + " .unit[open] summary") || $("#plan" + id + " .goal");
    focus.scrollIntoView({ block: "nearest" });
    if (completed && result.done.length === p.steps.length)
      notify("Roadmap complete. Try a final practice question.");
    return;
  }
  if (activeChat())
    return notify(
      "Stop the current reply or wait for it to finish before asking in this chat.",
    );
  const unit = t.plan?.steps[index];
  const topic = unit
    ? `${t.plan.topic} (${t.plan.level}) — ${unit.title}. ${unit.learn}`
    : t.question.slice(0, 450);
  const instruction =
    action === "simplify"
      ? "Explain this more simply with a different everyday example."
      : action === "teach"
        ? "Teach this lesson step by step. Work through an example, explain why it works and give me a practice task."
        : "Quiz me on this topic. Ask one new question and wait for my attempt. Do not show the answer yet.";
  await ask({ message: instruction + "\n\n" + topic, mode: "deep" });
}

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-study]");
  if (!b || installing) return;
  b.disabled = true;
  try {
    await followLesson(
      b.dataset.study,
      Number(b.closest("[data-turn]").dataset.turn),
      Number(b.closest("[data-unit]").dataset.unit),
    );
  } catch (e) {
    issue(e);
  } finally {
    b.disabled = false;
  }
});
