// The real page, served by "timetabler serve" and driven in a headless Chrome, Chromium or Edge
// over the DevTools protocol. Run with: node --test tests/page.test.mjs
// PYTHON picks the interpreter, BROWSER_PATH the browser.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { delimiter, join } from "node:path";
import { after, before, describe, test } from "node:test";
import { fileURLToPath } from "node:url";

const ROOT = fileURLToPath(new URL("../", import.meta.url));
const { env, platform } = process;
const windows = ["Google/Chrome/Application/chrome", "Chromium/Application/chrome", "Microsoft/Edge/Application/msedge"]
  .flatMap((app) => [env.ProgramFiles, env["ProgramFiles(x86)"], env.LOCALAPPDATA].map((root) => root && join(root, `${app}.exe`)));
const mac = ["Google Chrome", "Chromium", "Microsoft Edge"].map((name) => `/Applications/${name}.app/Contents/MacOS/${name}`);
const linux = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge"]
  .flatMap((name) => [`/usr/bin/${name}`, `/snap/bin/${name}`]);
const usual = platform === "win32" ? windows : platform === "darwin" ? mac : linux;
const browser = [env.BROWSER_PATH, ...usual].find((path) => path && existsSync(path));
const missing = "no Chrome, Chromium or Edge found; set BROWSER_PATH";
if (!browser && env.CI) test("a browser is installed", () => assert.fail(missing));

let server, child, socket, scratch, session, address;
let lastId = 0;
const pending = new Map();
const errors = [];
const requests = [];
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

async function serve() {
  const PYTHONPATH = [join(ROOT, "src"), env.PYTHONPATH].filter(Boolean).join(delimiter);
  server = spawn(env.PYTHON ?? "python", ["-m", "timetabler", "serve", "--port", "0"], {
    env: { ...env, PYTHONPATH, PYTHONDONTWRITEBYTECODE: "1" },
    stdio: ["ignore", "pipe", "pipe"],
  });
  let output = "";
  for (const stream of [server.stdout, server.stderr]) stream.on("data", (part) => (output += part));
  server.on("error", (error) => (output += error.message));
  for (let i = 0; i < 200 && !address && server.exitCode === null; i++) {
    await sleep(50);
    address = output.match(/http:\/\/127\.0\.0\.1:\d+\//)?.[0];
  }
  assert.ok(address, `the server did not start: ${output}`);
}

function send(method, params = {}) {
  socket.send(JSON.stringify({ id: ++lastId, method, params, sessionId: session }));
  return new Promise((resolve, reject) => pending.set(lastId, { resolve, reject }));
}

function receive({ data }) {
  const { id, result, error, method, params } = JSON.parse(data);
  if (id) {
    const call = pending.get(id);
    pending.delete(id);
    error ? call.reject(new Error(error.message)) : call.resolve(result);
  } else if (method === "Runtime.exceptionThrown") errors.push(params.exceptionDetails.exception?.description);
  else if (method === "Runtime.consoleAPICalled" && ["error", "warning", "assert"].includes(params.type)) errors.push(JSON.stringify(params.args));
  // A refused upload is logged by the browser; everything else, a broken policy included, counts.
  else if (method === "Log.entryAdded" && params.entry.level === "error" && !/status of 400/.test(params.entry.text)) errors.push(params.entry.text);
  else if (method === "Network.requestWillBeSent") requests.push(params.request.url);
}

async function open() {
  const profile = join(scratch, "profile");
  const flags = ["--headless=new", "--disable-gpu", "--no-first-run", "--remote-debugging-port=0", `--user-data-dir=${profile}`];
  if (env.CI) flags.push("--no-sandbox");
  child = spawn(browser, [...flags, "about:blank"], { stdio: "ignore" });
  const portFile = join(profile, "DevToolsActivePort");
  let lines = [];
  // Up to a minute: on a fresh computer the first start of a browser can be very slow.
  for (let i = 0; i < 1200 && lines.length < 2; i++) {
    await sleep(50);
    if (existsSync(portFile)) lines = readFileSync(portFile, "utf8").trim().split("\n");
  }
  assert.equal(lines.length, 2, `the browser did not start (exit code ${child.exitCode})`);
  socket = new WebSocket(`ws://127.0.0.1:${lines[0]}${lines[1]}`);
  await new Promise((resolve, reject) => Object.assign(socket, { onopen: resolve, onerror: reject, onmessage: receive }));
  const { targetId } = await send("Target.createTarget", { url: "about:blank" });
  session = (await send("Target.attachToTarget", { targetId, flatten: true })).sessionId;
  for (const domain of ["Runtime", "Log", "Network", "Page", "DOM"]) await send(`${domain}.enable`);
  await send("Browser.setDownloadBehavior", { behavior: "allow", downloadPath: join(scratch, "downloads") });
}

async function close() {
  const exited = child && child.exitCode === null ? new Promise((done) => child.once("exit", done)) : null;
  if (socket?.readyState === WebSocket.OPEN) {
    session = undefined;
    send("Browser.close").catch(() => {});
  } else child?.kill();
  const timer = setTimeout(() => child?.kill(), 5000);
  await exited;
  clearTimeout(timer);
  socket?.close();
  server?.kill();
  if (scratch) rmSync(scratch, { recursive: true, force: true, maxRetries: 20, retryDelay: 100 });
}

/* ---------- what a visitor does and sees ---------- */
async function run(expression) {
  const { result, exceptionDetails } = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
  if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? exceptionDetails.text);
  return result.value;
}
async function until(expression, what = expression) {
  for (const end = Date.now() + 8000; Date.now() < end; await sleep(20)) if (await run(expression)) return;
  assert.fail(`timed out waiting for ${what}`);
}
async function view(width, scheme = "light") {
  await send("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: width < 700 });
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: scheme }] });
}
async function go() {
  await send("Page.navigate", { url: "about:blank" });
  await send("Page.navigate", { url: address });
  await until(`location.href === "${address}" && document.readyState === "complete"`);
}
async function click(selector) {
  const { x, y } = await run(`{ const node = document.querySelector('${selector}'); node.scrollIntoView({ block: "center" });
    const box = node.getBoundingClientRect(); ({ x: box.x + box.width / 2, y: box.y + box.height / 2 }) }`);
  for (const type of ["mousePressed", "mouseReleased"]) await send("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 });
}
async function press(key, code, text) {
  const event = { key, windowsVirtualKeyCode: code };
  await send("Input.dispatchKeyEvent", { ...event, type: "keyDown", text });
  await send("Input.dispatchKeyEvent", { ...event, type: "keyUp" });
}
const text = (selector) => run(`document.querySelector('${selector}')?.innerText ?? ""`);
const choose = (id, value) => run(`{ const s = document.getElementById("${id}"); s.value = "${value}"; s.dispatchEvent(new Event("change")); }`);
const done = () => until(`document.getElementById("make").textContent === "Make the timetable" && !document.getElementById("result").hidden`, "the timetable");
const lessons = () => run(`[...document.querySelectorAll("#week .lesson")].map((n) => n.dataset.lesson + " " + n.dataset.slot)`);

async function fromSample() {
  await go();
  await click("#sample");
  await click("#make");
  await done();
}

async function give(files) {
  const folder = mkdtempSync(join(scratch, "data-"));
  const paths = Object.entries(files).map(([name, content]) => {
    writeFileSync(join(folder, name), content);
    return join(folder, name);
  });
  const { root } = await send("DOM.getDocument");
  const { nodeId } = await send("DOM.querySelector", { nodeId: root.nodeId, selector: "#files" });
  await send("DOM.setFileInputFiles", { nodeId, files: paths });
}

const small = () => ({
  "TimeSlots.csv": "Day,StartTime,EndTime,TimeSlotID\nSunday,9:00,10:00,TS0\nSunday,10:00,11:00,TS1\n",
  "Courses.csv": 'CourseID,CourseName,Credits,Type\nM,<img src=x onerror=alert(1)>,2,Lecture\n',
  "Instructor.csv": "InstructorID,Name,PreferredSlots,QualifiedCourses\nT1,<b>Ada</b>,Any time,M\n",
  "Rooms.csv": "RoomID,Type,Capacity\nL1,Lecture,80\n",
  "Sections.csv": "SectionID,StudentCount,Courses\nA,20,M\n",
});

/* The lowest contrast between a visible text and what is behind it. */
const CONTRAST = `{
  const rgb = (c) => c.match(/[\\d.]+/g).map(Number);
  const light = ([r, g, b]) => [r, g, b].map((v) => v / 255)
    .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
    .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
  const behind = (node) => {
    for (; node; node = node.parentElement) {
      const colour = rgb(getComputedStyle(node).backgroundColor);
      if (colour[3] !== 0) return colour;
    }
    return [255, 255, 255];
  };
  let worst = [21, ""];
  for (const node of document.querySelectorAll("main *")) {
    const own = [...node.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    if (!own || !node.checkVisibility() || node.closest(".hidden, option")) continue;
    const [a, b] = [light(rgb(getComputedStyle(node).color)), light(behind(node))];
    const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    if (ratio < worst[0]) worst = [ratio, node.tagName + " " + node.textContent.slice(0, 40)];
  }
  worst;
}`;

describe("the page in a browser", { skip: browser ? false : missing, timeout: 180000 }, () => {
  before(async () => {
    scratch = mkdtempSync(join(tmpdir(), "timetabler-page-"));
    await serve();
    await open();
    await view(1200);
  });
  after(close);

  test("the sample becomes a checked timetable, loading nothing from elsewhere", async () => {
    await fromSample();
    assert.match(await text("#verdict"), /^All (\d+) classes placed\. No rule broken\.$/);
    for (const id of ["gaps", "edges", "over", "day_off"]) assert.match(await text(`#${id}`), /^\d+$/);
    assert.match(await text("#title"), /^Section \S+: \d+ classes a week$/);
    assert.equal(await run(`document.querySelectorAll("#week table").length`), 1);
    assert.equal(await run(`document.querySelectorAll("#week thead th").length`), 6);
    assert.ok((await lessons()).length > 0);
    assert.match(await text("#week .lesson"), /(Lecture|Lab) - /);
    assert.deepEqual(requests.filter((url) => !url.startsWith(address) && !url.startsWith("blob:") && !url.startsWith("data:") && url !== "about:blank"), []);
  });

  test("a pinned class keeps its time and room when the timetable is made again", async () => {
    await fromSample();
    const card = () => run(`document.querySelector('#week .pin[aria-pressed="true"]')?.parentElement.innerText`);
    await click("#week .pin");
    const first = await card();
    assert.equal(await text("#pins"), "1 class pinned");
    const [pinned] = await lessons();
    const all = await lessons();
    let moved = false;
    for (let attempt = 0; attempt < 3; attempt++) {
      await run(`document.getElementById("verdict").replaceChildren()`);
      await click("#again");
      await until(`document.getElementById("verdict").innerText.startsWith("All")`);
      assert.ok((await lessons()).includes(pinned), "the pinned class moved");
      assert.equal(await card(), first, "the pinned class changed its room or teacher");
      moved ||= JSON.stringify(await lessons()) !== JSON.stringify(all);
    }
    assert.ok(moved, "making it again changed nothing at all");
  });

  test("teachers and rooms can be shown, and previous and next go round", async () => {
    await fromSample();
    await choose("what", "teacher");
    assert.match(await text("#title"), /^Teacher Teacher 01 \(T01\): /);
    assert.match(await text("#week .lesson"), /Section /);
    assert.doesNotMatch(await text("#week .lesson"), /Teacher \d/);
    await click("#previous");
    const last = await run(`document.getElementById("which").options.length`);
    assert.equal(await run(`document.getElementById("which").selectedIndex`), last - 1);
    await click("#next");
    assert.equal(await run(`document.getElementById("which").selectedIndex`), 0);
    await choose("what", "room");
    assert.match(await text("#title"), /^Room R101 \(lecture\): /);
  });

  test("the CSV and the calendar can be downloaded", async () => {
    await fromSample();
    await click("#csv");
    await run(`document.getElementById("first-day").value = "2026-09-20"`);
    await run(`document.getElementById("weeks").value = "9"`);
    await click("#calendar");
    const folder = join(scratch, "downloads");
    for (const end = Date.now() + 8000; Date.now() < end; await sleep(50)) {
      if (existsSync(folder) && ["timetable.csv", "timetable.ics"].every((n) => readdirSync(folder).includes(n))) break;
    }
    assert.match(readFileSync(join(folder, "timetable.csv"), "utf8"), /^SectionID,CourseID,/);
    assert.match(readFileSync(join(folder, "timetable.ics"), "utf8"), /^BEGIN:VCALENDAR\r\n[\s\S]*COUNT=9\r\n/);
  });

  test("what the files need opens by keyboard, fits a phone and gives the sample files", async () => {
    for (const [width, scheme] of [[360, "light"], [360, "dark"]]) {
      await view(width, scheme);
      await go();
      await run(`document.querySelector("#format summary").focus()`);
      await press("Enter", 13, "\r");
      await until(`document.getElementById("format").open`);
      assert.ok((await run("document.documentElement.scrollWidth")) <= 360, "too wide");
      const [ratio, where] = await run(CONTRAST);
      assert.ok(ratio >= 4.5, `${scheme}: contrast ${ratio.toFixed(2)} at ${where}`);
    }
    await view(1200);
    await run(`document.querySelector('#wanted a[href="sample/Rooms.csv"]').focus()`);
    await press("Enter", 13, "\r");
    const file = join(scratch, "downloads", "Rooms.csv");
    for (const end = Date.now() + 8000; Date.now() < end && !existsSync(file); ) await sleep(50);
    assert.equal(readFileSync(file, "utf8"), readFileSync(join(ROOT, "data/faculty/Rooms.csv"), "utf8"));
  });

  test("errors are all shown, and names are never read as HTML", async () => {
    await go();
    await click("#make");
    assert.match(await text("#errors"), /Choose the sample faculty/);
    await give({ ...small(), "Rooms.csv": "RoomID,Type,Capacity\nL1,Hall,many\n" });
    assert.equal(await text("#source"), "All five files are chosen.");
    await click("#make");
    await until(`document.querySelectorAll("#errors li").length === 2`, "both errors");
    assert.match(await text("#errors"), /unknown Type 'Hall'[\s\S]*not a whole number/);
    assert.equal(await run(`document.getElementById("result").hidden`), true);
    await give({ "Rooms.csv": small()["Rooms.csv"] }); // only the wrong file again
    await click("#make");
    await done();
    assert.equal(await text("#errors"), "");
    assert.match(await text("#week"), /<img src=x onerror=alert\(1\)>[\s\S]*<b>Ada<\/b>/);
    assert.equal(await run(`document.querySelectorAll("main img, main b").length`), 0);
  });

  test("an impossible timetable is explained", async () => {
    await go();
    await give({ ...small(), "Rooms.csv": "RoomID,Type,Capacity\nL1,Lecture,5\n" });
    await click("#make");
    await done();
    assert.match(await text("#verdict"), /^No timetable exists\. .*no lecture room has 20 seats/);
    assert.match(await text("#problems"), /Why it cannot be done/);
  });

  test("it can be worked with the keyboard alone", async () => {
    await go();
    const tabTo = async (id) => {
      for (let i = 0; i < 80; i++) {
        if ((await run(`document.activeElement.id || document.activeElement.className`)) === id) return;
        await press("Tab", 9);
      }
      assert.fail(`${id} cannot be reached with Tab`);
    };
    const enter = () => press("Enter", 13, "\r");
    await tabTo("sample");
    await press(" ", 32, " ");
    await tabTo("make");
    const sent = () => requests.filter((url) => url.endsWith("api/solve")).length;
    const before = sent();
    await enter();
    assert.equal(await text("#make"), "Working...");
    await enter(); // a second press while it works must not start a second request
    await done();
    assert.equal(sent(), before + 1);
    await tabTo("pin");
    await enter();
    assert.equal(await text("#pins"), "1 class pinned");
    assert.equal(await run(`document.activeElement.getAttribute("aria-pressed")`), "true");
    assert.notEqual(await run(`getComputedStyle(document.activeElement).outlineStyle`), "none");
  });

  test("an answer to old data never appears", async () => {
    await go();
    // Hold the first answer back until the data has been changed.
    await run(`{ const real = window.fetch; window.fetch = async (...args) => {
      const response = await real(...args);
      await new Promise((free) => { window.release = free; });
      window.released = true;
      return response;
    }; }`);
    await click("#sample");
    await click("#make");
    await until(`Boolean(window.release)`);
    await give(small());
    assert.equal(await text("#make"), "Make the timetable");
    await run(`window.release()`);
    await until(`window.released`);
    await sleep(200);
    assert.equal(await run(`document.getElementById("result").hidden`), true);
    assert.equal(await text("#verdict"), "");
  });

  test("at 360 pixels the days follow each other and nothing scrolls sideways", async () => {
    await view(360);
    await fromSample();
    assert.equal(await run("innerWidth"), 360);
    assert.equal(await run(`document.querySelectorAll("#week table").length`), 5);
    for (const what of ["section", "teacher", "room"]) {
      await choose("what", what);
      assert.ok((await run("document.documentElement.scrollWidth")) <= 360, `${what} is too wide`);
      assert.equal(await run(`[...document.querySelectorAll("main *")].filter((n) => n.checkVisibility() && !n.closest(".hidden") && n.getBoundingClientRect().right > 361).length`), 0);
    }
    await view(1200);
    await until(`document.querySelectorAll("#week table").length === 1`);
  });

  test("light and dark both have readable text", async () => {
    const pages = [];
    for (const scheme of ["light", "dark"]) {
      await view(1200, scheme);
      await fromSample();
      await click("#week .pin");
      pages.push(await run(`getComputedStyle(document.body).backgroundColor`));
      const [ratio, where] = await run(CONTRAST);
      assert.ok(ratio >= 4.5, `${scheme}: contrast ${ratio.toFixed(2)} at ${where}`);
    }
    assert.notEqual(pages[0], pages[1]);
    await view(1200);
  });

  test("nothing went wrong on the way", () => assert.deepEqual(errors, []));
});
