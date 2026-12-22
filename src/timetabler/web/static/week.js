// The week of one section, teacher or room as a table. Uses $, el, state and narrow of app.js.
"use strict";

/* ---------- the week ---------- */

function fill(wanted) {
  const list = state.answer[`${$("what").value}s`];
  $("which").replaceChildren(...list.map((item) => el("option", { value: item.id }, item.label)));
  if (list.some((item) => item.id === wanted)) $("which").value = wanted;
  showWeek();
}

function lessonCard(row, what) {
  const pinned = state.pins.has(key(row));
  const pin = el("button", {
    type: "button",
    class: "pin",
    "aria-pressed": String(pinned),
    "aria-label": `Pin ${row.name}, ${row.kind.toLowerCase()}, ${row.day} ${row.start}`,
  }, pinned ? "Pinned" : "Pin");
  pin.addEventListener("click", () => {
    const on = !state.pins.delete(key(row));
    if (on) state.pins.set(key(row), row);
    pin.setAttribute("aria-pressed", String(on));
    pin.textContent = on ? "Pinned" : "Pin";
    countPins();
  });
  const details = [
    what !== "section" && `Section ${row.section}`,
    what !== "teacher" && row.teacherName,
    what !== "room" && `Room ${row.room}`,
  ].filter(Boolean);
  return el("div", { class: `lesson ${row.kind.toLowerCase()}`, "data-lesson": key(row),
    "data-slot": row.slot },
  el("strong", {}, row.name),
  el("span", { class: "kind" }, `${row.kind} - ${row.course}`),
  ...details.map((text) => el("span", {}, text)),
  pin);
}

function table(days, rows, what, caption) {
  const head = el("tr", {}, el("th", { scope: "col" }, "Time"),
    ...days.map((day) => el("th", { scope: "col" }, day)));
  const body = state.answer.times.map(([start, end]) =>
    el("tr", {}, el("th", { scope: "row" }, el("span", {}, start), el("span", {}, end)),
      ...days.map((day) => {
        const here = rows.filter((r) => r.day === day && r.start === start && r.end === end);
        return el("td", {}, ...(here.length
          ? here.map((row) => lessonCard(row, what))
          : [el("span", { class: "hidden" }, "free")]));
      })));
  return el("table", {}, el("caption", { class: narrow.matches ? "day" : "hidden" }, caption),
    el("thead", {}, head), el("tbody", {}, ...body));
}

function showWeek() {
  const what = $("what").value;
  const id = $("which").value;
  const rows = state.answer.rows.filter((row) => row[what] === id);
  const label = $("which").selectedOptions[0]?.textContent ?? "";
  const title = `${what[0].toUpperCase()}${what.slice(1)} ${label}: ` +
    `${rows.length} ${rows.length === 1 ? "class" : "classes"} a week`;
  $("title").textContent = title;
  const { days } = state.answer;
  $("week").replaceChildren(...(narrow.matches
    ? days.map((day) => table([day], rows, what, day))
    : [table(days, rows, what, title)]));
  $("calendar").disabled = !rows.length;
  countPins();
}

function countPins() {
  const n = state.pins.size;
  $("pins").textContent = `${n} ${n === 1 ? "class" : "classes"} pinned`;
  $("unpin").disabled = !n;
}

function step(by) {
  const select = $("which");
  const n = select.options.length;
  if (!n) return;
  select.selectedIndex = (select.selectedIndex + by + n) % n;
  showWeek();
}

$("what").addEventListener("change", () => fill(null));
$("which").addEventListener("change", showWeek);
$("previous").addEventListener("click", () => step(-1));
$("next").addEventListener("click", () => step(1));
narrow.addEventListener("change", () => state.answer && showWeek());
$("unpin").addEventListener("click", () => {
  state.pins.clear();
  showWeek();
});
