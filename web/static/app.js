// Story Engine web chat (Dec 11). Talks to web/server.py; the engine does
// the story, this page only shows it. No libraries.
"use strict";

const $ = (id) => document.getElementById(id);
const chat = $("chat"), input = $("input");
const PALETTE = ["#4fd1c5", "#d58cf0", "#f2c94c", "#6fcf72", "#6aa8ff", "#ff9b7a"];
let state = null;           // the server's summary of the open playthrough
let busy = false;
let sent = JSON.parse(localStorage.getItem("sentHistory") || "[]");
let sentIndex = sent.length;

// ----- colours and names ---------------------------------------------------------

function colourFor(name) {
  if (name === "Narrator") return "#9aa0a6";
  if (state && name === state.user) return "#e8e8e8";
  let sum = 0;
  for (const ch of name) sum += ch.codePointAt(0);
  return PALETTE[sum % PALETTE.length];
}

function initials(name) {
  const words = name.replace(/[^\p{L}\p{N} ]/gu, "").split(/\s+/).filter(Boolean);
  return ((words[0] || "?")[0] + (words.length > 1 ? words[words.length - 1][0] : "")).toUpperCase();
}

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
}

// ----- messages ------------------------------------------------------------------

let lastPlace = null;

function addMessage(item) {
  const voiced = item.segments.find((s) => s.voice);
  const name = voiced ? voiced.voice : item.speaker;
  if ((item.offscreen || null) !== lastPlace) {
    lastPlace = item.offscreen || null;
    chat.appendChild(el("div", "place-divider", lastPlace ? `Meanwhile · ${lastPlace}` : "Back with you"));
  }
  const msg = el("div", "msg" + (item.user ? " user" : "") + (item.offscreen ? " offscreen" : ""));
  const avatar = el("div", "avatar", initials(name));
  avatar.style.background = colourFor(voiced ? item.speaker : name);
  const body = el("div", "body");
  const head = el("div", "head");
  const label = el("span", "name", name);
  label.style.color = colourFor(voiced ? item.speaker : name);
  head.appendChild(label);
  if (voiced) head.appendChild(el("span", "tag", `${voiced.role ? voiced.role + ", " : ""}voiced by the ${item.speaker}`));
  body.appendChild(head);
  for (const segment of item.segments) {
    body.appendChild(el("p", segment.type === "narration" ? "narr" : "speech", segment.text));
  }
  msg.append(avatar, body);
  chat.appendChild(msg);
  markLast();
  scrollDown();
}

function addNotice(text, error = false) {
  chat.appendChild(el("div", "notice" + (error ? " error" : ""), text));
  scrollDown();
}

function addSystem(label, text) {
  const box = el("div", "system");
  box.appendChild(el("div", "label", label));
  box.appendChild(el("pre", "", text));
  chat.appendChild(box);
  scrollDown(true);
}

// The ↻ (retry) button sits on the latest reply, when it isn't yours.
function markLast() {
  chat.querySelectorAll(".swipe").forEach((b) => b.remove());
  const msgs = chat.querySelectorAll(".msg");
  const last = msgs[msgs.length - 1];
  if (!last || last.classList.contains("user")) return;
  const button = el("button", "swipe", "↻ retry");
  button.title = "Regenerate the latest replies, keeping your message (/retry)";
  button.disabled = busy;
  button.onclick = () => run("retry");
  last.appendChild(button);
}

function renderAll(messages) {
  chat.textContent = "";
  lastPlace = null;
  if (state && state.premise) {
    chat.appendChild(el("div", "premise", state.premise));
  }
  for (const item of messages) addMessage(item);
  scrollDown(true);
}

function scrollDown(force = false) {
  const near = chat.scrollHeight - chat.scrollTop - chat.clientHeight < 240;
  if (force || near) chat.scrollTop = chat.scrollHeight;
}

// Your own message, shown straight away: *asterisks* are narration.
function splitUserText(text) {
  const segments = [];
  const re = /\*([^*]+)\*/g;
  let at = 0, m;
  while ((m = re.exec(text))) {
    if (text.slice(at, m.index).trim()) segments.push({ type: "dialogue", text: text.slice(at, m.index).trim() });
    segments.push({ type: "narration", text: m[1].trim() });
    at = re.lastIndex;
  }
  if (text.slice(at).trim()) segments.push({ type: "dialogue", text: text.slice(at).trim() });
  return segments;
}

// ----- state ---------------------------------------------------------------------

function setState(next) {
  if (!next) return;
  state = next;
  $("story-title").textContent = state.story;
  $("thread-title").textContent = `${state.thread} (#${state.thread_id})`;
  document.title = `${state.thread} · ${state.story}`;
  const chips = $("chips");
  chips.textContent = "";
  chips.append(el("span", "chip", `Day ${state.day}`), el("span", "chip", `Turn ${state.turn}`));
  if (state.place) chips.append(el("span", "chip", state.place));
  $("set-thinking").checked = state.settings.thinking;
  $("set-narrator").checked = state.settings.narrator;
  $("set-pov").checked = state.settings.pov;
  const length = $("set-length");
  if (!length.options.length) {
    for (const mode of state.lengths) length.appendChild(new Option(mode, mode));
  }
  length.value = state.settings.length;
  const info = $("info");
  info.textContent = "";
  const rows = [["Story", state.story], ["Playthrough", `${state.thread} (#${state.thread_id})`],
    ["You play", state.user], ["Turn", state.turn], ["Story day", state.day],
    ["Where you are", state.place || "not set yet"], ["Last scene", state.last_scene || "no replies yet this session"]];
  for (const [k, v] of rows) info.append(el("dt", "", k), el("dd", "", String(v)));
}

function setBusy(on, label = "") {
  busy = on;
  for (const id of ["send", "continue", "undo"]) $(id).disabled = on;
  chat.querySelectorAll(".swipe").forEach((b) => (b.disabled = on));
  $("status").textContent = on ? (label || "Working…") : "";
  if (!on) $("typing").hidden = true;
}

// ----- talking to the server -------------------------------------------------------

async function stream(url, payload, onItem) {
  const response = await fetch(url, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
  });
  if (!response.ok || !response.body) throw new Error(`The server answered ${response.status}.`);
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let cut;
    while ((cut = buffer.indexOf("\n")) >= 0) {
      const line = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 1);
      if (line.trim()) onItem(JSON.parse(line));
    }
  }
  if (buffer.trim()) onItem(JSON.parse(buffer));
}

function handle(item, command) {
  switch (item.kind) {
    case "message": $("typing").hidden = true; addMessage(item); break;
    case "typing":
      $("typing-name").textContent = `${item.speaker} is replying…`;
      $("typing").hidden = false; scrollDown(); break;
    case "notice": addNotice(item.text); break;
    case "error": addNotice(`Error: ${item.text}. Check that Ollama is running.`, true); break;
    case "done":
      setState(item.state);
      if (item.messages) renderAll(item.messages);
      if (item.text !== undefined) addSystem(command || "", item.text);
      if (item.note) addNotice(item.note);
      markLast();
      break;
  }
}

async function run(action, text = "", url = "/api/act", extra = {}) {
  if (busy) return;
  const think = $("think-once").checked;
  const labels = { say: "The characters are replying…", continue: "The story carries on…",
    retry: "Regenerating…", undo: "Undoing…" };
  setBusy(true, labels[action] || "Working…");
  if (action === "retry") {
    // Take the old replies off the page; the new ones stream in.
    const msgs = [...chat.querySelectorAll(".msg")];
    while (msgs.length && !msgs[msgs.length - 1].classList.contains("user")) msgs.pop().remove();
  }
  try {
    await stream(url, { action, text, think, ...extra }, (item) => handle(item, text.startsWith("/") ? text : ""));
    $("think-once").checked = false;
  } catch (error) {
    addNotice(`Lost the connection to the story engine (${error.message}). Is the server window still open?`, true);
  } finally {
    setBusy(false);
    markLast();
  }
}

function send() {
  const text = input.value.trim();
  if (!text || busy) return;
  sent.push(text);
  sent = sent.slice(-200);
  localStorage.setItem("sentHistory", JSON.stringify(sent));
  sentIndex = sent.length;
  input.value = "";
  autosize();
  if (!text.startsWith("/")) {
    addMessage({ speaker: state ? state.user : "You", user: true, segments: splitUserText(text) });
  }
  const bare = text.split(" ")[0].toLowerCase();
  if (bare === "/retry") return run("retry");
  if (bare === "/undo") return undo();
  run("say", text);
}

function undo() {
  if (busy) return;
  if (!confirm("Permanently delete your last turn and every reply to it? There is no redo.")) return;
  run("undo");
}

async function loadThreads() {
  const data = await (await fetch("/api/threads")).json();
  const list = $("thread-list");
  list.textContent = "";
  const stories = $("new-story");
  stories.textContent = "";
  for (const story of data.stories) stories.appendChild(new Option(story.title, story.id));
  if (state) stories.value = state.story_id;
  let group = null;
  for (const t of data.threads) {
    if (t.story !== group) { group = t.story; list.appendChild(el("div", "story-group", group)); }
    const button = el("button", "thread" + (t.current ? " current" : ""), `${t.title}  #${t.id}`);
    button.appendChild(el("small", "", `${t.turns} turn${t.turns === 1 ? "" : "s"} · day ${t.day} · last used ${t.updated}`));
    button.onclick = async () => { closeDrawers(); await run("load", "", "/api/load", { thread_id: t.id }); };
    list.appendChild(button);
  }
}

// ----- drawers and settings ---------------------------------------------------------

function openDrawer(side) {
  closeDrawers();
  $(side).classList.add("open");
  $("scrim").classList.add("show");
  if (side === "left") loadThreads().catch(() => {});
}
function closeDrawers() {
  for (const side of ["left", "right"]) $(side).classList.remove("open");
  $("scrim").classList.remove("show");
}

function setting(key, value) {
  run("settings", "", "/api/settings", { [key]: value });
}

function autosize() {
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight, window.innerHeight * 0.4) + "px";
}

// ----- wiring --------------------------------------------------------------------

$("send").onclick = send;
$("continue").onclick = () => run("continue");
$("undo").onclick = undo;
$("open-left").onclick = () => openDrawer("left");
$("open-right").onclick = () => openDrawer("right");
$("scrim").onclick = closeDrawers;
document.querySelectorAll("[data-close]").forEach((b) => (b.onclick = closeDrawers));
document.querySelectorAll("[data-cmd]").forEach((b) => (b.onclick = () => { closeDrawers(); run("say", b.dataset.cmd); }));
$("set-thinking").onchange = (e) => setting("thinking", e.target.checked);
$("set-narrator").onchange = (e) => setting("narrator", e.target.checked);
$("set-pov").onchange = (e) => setting("pov", e.target.checked);
$("set-length").onchange = (e) => setting("length", e.target.value);
$("new-form").onsubmit = async (e) => {
  e.preventDefault();
  closeDrawers();
  await run("new", "", "/api/new", { title: $("new-title").value.trim(), story_id: $("new-story").value });
  $("new-title").value = "";
};

input.addEventListener("input", autosize);
input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); return; }
  // Up/Down in an empty (or recalled) box walks through what you sent before.
  const recalled = sentIndex < sent.length && input.value === sent[sentIndex];
  if (e.key === "ArrowUp" && (input.value === "" || recalled) && sentIndex > 0) {
    e.preventDefault(); sentIndex -= 1; input.value = sent[sentIndex]; autosize();
  } else if (e.key === "ArrowDown" && recalled) {
    e.preventDefault(); sentIndex += 1; input.value = sent[sentIndex] || ""; autosize();
  }
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawers(); });

(async function start() {
  try {
    const data = await (await fetch("/api/state")).json();
    if (data.error) throw new Error(data.error);
    setState(data.state);
    renderAll(data.messages);
  } catch (error) {
    addNotice(`Couldn't reach the story engine (${error.message}). Start it with start_web.bat.`, true);
  }
  input.focus();
})();
