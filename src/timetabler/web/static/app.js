// The page. Texts from the data are only ever set as text, never as HTML.
"use strict";

const $ = (id) => document.getElementById(id);
const narrow = window.matchMedia("(max-width: 719px)");
const NAMES = [...$("wanted").children].map((li) => li.textContent);
const SHOWN = 10;

const state = {
  sample: false,
  files: new Map(), // lower-case name -> File
  data: null, // what the shown timetable was made from
  answer: null,
  pins: new Map(), // one lesson a week -> its row
  seed: 0,
  request: 0, // only the newest request may change the page
  busy: false,
};

/* Make an element; children are elements or texts. */
function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  node.append(...children);
  return node;
}

const key = (row) => JSON.stringify([row.section, row.course, row.kind]);

/* ---------- choosing the data ---------- */

function showSource() {
  $("sample").setAttribute("aria-pressed", String(state.sample));
  const missing = NAMES.filter((name) => !state.files.has(name.toLowerCase()));
  for (const li of $("wanted").children) {
    li.classList.toggle("have", state.files.has(li.textContent.toLowerCase()));
  }
  let text = "No data chosen yet.";
  if (state.sample) text = "Using the sample faculty.";
  else if (state.files.size) {
    text = missing.length
      ? `Still missing: ${missing.join(", ")}.`
      : "All five files are chosen.";
  }
  $("source").textContent = text;
}

/* Other data: what is shown, pinned or on its way belongs to the old data. */
function forget() {
  state.request += 1;
  setBusy(false);
  state.answer = null;
  state.pins.clear();
  $("result").hidden = true;
  $("verdict").replaceChildren();
  $("errors").replaceChildren();
}

function addFiles(list) {
  if (!list.length) return;
  const known = new Set(NAMES.map((name) => name.toLowerCase()));
  for (const name of state.files.keys()) if (!known.has(name)) state.files.delete(name);
  for (const file of list) state.files.set(file.name.toLowerCase(), file);
  state.sample = false;
  forget();
  showSource();
}

$("sample").addEventListener("click", () => {
  state.sample = !state.sample;
  state.files.clear();
  forget();
  showSource();
});
$("files").addEventListener("change", (event) => {
  addFiles([...event.target.files]);
  event.target.value = "";
});
for (const type of ["dragover", "drop"]) {
  // Anywhere on the page, so that a file dropped beside the box does not open in its place.
  document.addEventListener(type, (event) => {
    event.preventDefault();
    if (type === "drop") addFiles([...event.dataTransfer.files]);
  });
}

/* ---------- talking to the server ---------- */

function dataForm(data) {
  const form = new FormData();
  if (data.sample) form.append("sample", "1");
  for (const file of data.files) form.append("files", file, file.name);
  return form;
}

async function post(address, form) {
  let response;
  try {
    response = await fetch(address, { method: "POST", body: form });
  } catch {
    throw ["Could not reach the server, or a chosen file changed. Is it still running?"];
  }
  if (response.ok) return response;
  const body = await response.json().catch(() => ({}));
  throw body.errors ?? [`The server answered with status ${response.status}.`];
}

function showErrors(errors) {
  $("errors").replaceChildren(...errors.map((error) => el("li", {}, String(error))));
}

/* The pinned lessons in the format of the timetable file, every cell quoted. */
function pinnedCsv() {
  const quote = (cell) => `"${cell.replaceAll('"', '""')}"`;
  const lines = [...state.pins.values()].map((row) =>
    [row.section, row.course, row.kind, row.slot, row.room, row.teacher].map(quote).join(","));
  return ["SectionID,CourseID,Type,TimeSlotID,RoomID,InstructorID", ...lines].join("\n");
}

function setBusy(busy) {
  state.busy = busy;
  for (const [id, label] of [["make", "Make the timetable"],
    ["again", "Make it again, keep the pinned ones"]]) {
    $(id).textContent = busy ? "Working..." : label;
    $(id).setAttribute("aria-disabled", String(busy));
  }
}

async function make(again) {
  if (state.busy) return;
  const data = again ? state.data : { sample: state.sample, files: [...state.files.values()] };
  if (!data.sample && !data.files.length) {
    showErrors(["Choose the sample faculty or your five files first."]);
    return;
  }
  const seed = again ? state.seed + 1 : 0;
  const form = dataForm(data);
  form.append("seed", String(seed));
  form.append("steps", document.querySelector("[name=effort]:checked").value);
  form.append("keep_days_off", $("keep").checked ? "1" : "0");
  if (again && state.pins.size) form.append("pinned", pinnedCsv());
  const mine = ++state.request;
  setBusy(true);
  showErrors([]);
  $("verdict").replaceChildren(el("p", {}, "Making the timetable..."));
  try {
    const answer = await (await post("api/solve", form)).json();
    if (mine !== state.request) return;
    if (!again) state.pins.clear();
    Object.assign(state, { data, answer, seed });
    showAnswer(again);
  } catch (errors) {
    if (mine !== state.request) return;
    showErrors(Array.isArray(errors) ? errors : ["The answer could not be read."]);
    $("verdict").replaceChildren(el("p", {}, "No new timetable was made."));
    if (!again) $("result").hidden = true;
  } finally {
    if (mine === state.request) setBusy(false);
  }
}

$("setup").addEventListener("submit", (event) => {
  event.preventDefault();
  make(false);
});
$("again").addEventListener("click", () => make(true));

/* ---------- the answer ---------- */

function sentences(title, list) {
  if (!list.length) return [];
  const items = (part) => el("ul", {}, ...part.map((text) => el("li", {}, text)));
  const box = el("div", {}, el("h2", {}, title), items(list.slice(0, SHOWN)));
  if (list.length > SHOWN) {
    box.append(el("details", {}, el("summary", {}, `${list.length - SHOWN} more`),
      items(list.slice(SHOWN))));
  }
  return [box];
}

function verdictOf(answer) {
  if (answer.impossible) return `No timetable exists. ${answer.impossible}.`;
  const missing = answer.total - answer.placed;
  if (missing) {
    return `${missing} of ${answer.total} classes could not be placed. ` +
      (answer.reasons.length
        ? "No timetable can hold them all; the reasons are below."
        : "This is no proof that it cannot be done. Try Better, or unpin some classes.");
  }
  if (answer.broken.length) {
    return `All ${answer.total} classes placed, but ${answer.broken.length} rules are broken.`;
  }
  return `All ${answer.total} classes placed. No rule broken.`;
}

function showAnswer(keepView) {
  const { answer } = state;
  const good = !answer.impossible && !answer.broken.length;
  $("verdict").replaceChildren(el("p", { class: good ? "good" : "bad" }, verdictOf(answer)));
  $("result").hidden = false;
  const warnings = answer.warnings.length
    ? [el("details", {}, el("summary", {}, `Warnings about the data (${answer.warnings.length})`),
      el("ul", {}, ...answer.warnings.map((text) => el("li", {}, text))))]
    : [];
  $("problems").replaceChildren(
    ...sentences("Why it cannot be done", answer.reasons),
    ...sentences("What is wrong", answer.broken),
    ...warnings,
  );
  for (const name of ["gaps", "edges", "over", "day_off"]) {
    $(name).textContent = answer.score ? answer.score[name] : "-";
  }
  if (!keepView) $("what").value = "section";
  fill(keepView ? $("which").value : null);
}

/* ---------- downloads ---------- */

function download(blob, name) {
  const address = URL.createObjectURL(blob);
  el("a", { href: address, download: name }).click();
  setTimeout(() => URL.revokeObjectURL(address), 1000);
}

$("csv").addEventListener("click", () =>
  download(new Blob([state.answer.csv], { type: "text/csv" }), "timetable.csv"));

$("calendar").addEventListener("click", async () => {
  const form = dataForm(state.data);
  form.append("timetable", state.answer.csv);
  form.append($("what").value, $("which").value);
  form.append("first_day", $("first-day").value);
  form.append("weeks", $("weeks").value);
  const mine = state.request;
  showErrors([]);
  try {
    const blob = await (await post("api/calendar", form)).blob();
    if (mine === state.request) download(blob, "timetable.ics");
  } catch (errors) {
    if (mine === state.request) showErrors(errors);
  }
});

const today = new Date();
$("first-day").value = new Date(today.getTime() - today.getTimezoneOffset() * 60000)
  .toISOString().slice(0, 10);
showSource();
