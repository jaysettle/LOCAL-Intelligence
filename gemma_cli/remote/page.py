"""The phone page for /remote (one self-contained HTML document)."""

PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover, interactive-widget=resizes-content">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="gemma">
<meta name="theme-color" content="#14171c">
<title>gemma remote</title>
<style>
:root {
  --bg: #f3f4f6; --panel: #ffffff; --fg: #15181d; --muted: #646b78; --line: #dcdfe5;
  --you: #dcebff; --accent: #1f6feb; --ok: #138a52; --warn: #b26a00; --bad: #c2362c;
  --mono: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
}
@media (prefers-color-scheme: dark) { :root {
  --bg: #14171c; --panel: #1c2027; --fg: #e7e9ee; --muted: #9aa1ad; --line: #2b3039;
  --you: #1d3557; --accent: #5b9dff; --ok: #3ccf8e; --warn: #f0a742; --bad: #ff6b5e; color-scheme: dark } }
* { box-sizing: border-box; }
[hidden] { display: none !important; }
html, body { height: 100%; margin: 0; }
body { background: var(--bg); color: var(--fg); font: 16px/1.45 -apple-system, system-ui, "Segoe UI", sans-serif;
  display: flex; flex-direction: column; }
header { padding: calc(env(safe-area-inset-top) + 8px) max(14px, env(safe-area-inset-right)) 8px max(14px, env(safe-area-inset-left));
  border-bottom: 1px solid var(--line); background: var(--panel); display: flex; gap: 10px; align-items: center; }
header .where { flex: 1; min-width: 0; }
header .folder { font: 13px var(--mono); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
header .model { font-size: 12px; color: var(--muted); }
.ctx { display: flex; align-items: center; gap: 6px; font-size: 11px; color: var(--muted); margin-top: 3px; }
.ctx .bar { flex: 0 0 90px; height: 5px; border-radius: 3px; background: var(--line); overflow: hidden; }
.ctx .fill { height: 100%; width: 0; background: var(--ok); transition: width .4s; }
.ctx .fill.mid { background: var(--warn); } .ctx .fill.high { background: #e5534b; }
.dot { width: 10px; height: 10px; border-radius: 50%; background: var(--muted); flex: none; }
.dot.on { background: var(--ok); } .dot.busy { background: var(--warn); }
.iconbtn { border: 1px solid var(--line); background: var(--bg); color: var(--fg); border-radius: 10px; padding: 6px 10px; font-size: 14px; }
.iconbtn[aria-pressed="false"] { color: var(--muted); text-decoration: line-through; }
#log { flex: 1; overflow-y: auto; padding: 12px max(14px, env(safe-area-inset-right)) 12px max(14px, env(safe-area-inset-left));
  display: flex; flex-direction: column; gap: 10px; -webkit-overflow-scrolling: touch; }
#log > * { flex-shrink: 0; }   /* else a long log squashes the one-line tool rows to slivers */
.msg { max-width: 92%; padding: 9px 12px; border-radius: 14px; overflow-wrap: anywhere; }
.msg.you { align-self: flex-end; background: var(--you); border-bottom-right-radius: 4px; white-space: pre-wrap; }
.msg.bot { align-self: flex-start; background: var(--panel); border: 1px solid var(--line); border-bottom-left-radius: 4px; }
.msg.bot p { margin: 0 0 .5em; } .msg.bot p:last-child { margin: 0; }
.msg pre { background: var(--bg); border: 1px solid var(--line); border-radius: 8px; padding: 8px; overflow-x: auto; font: 13px/1.4 var(--mono); }
.msg code { font: 0.88em var(--mono); background: var(--bg); padding: 1px 4px; border-radius: 4px; }
.msg pre code { background: none; padding: 0; }
.tool { align-self: flex-start; font: 13px/1.5 var(--mono); color: var(--muted); padding: 2px 8px; border-left: 2px solid var(--line); max-width: 92%;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.tool.done { border-left-color: var(--ok); }
.note { align-self: center; font-size: 12px; color: var(--muted); text-align: center; }
.note.err { color: var(--bad); }
.approve { align-self: stretch; background: var(--panel); border: 1px solid var(--warn); border-radius: 12px; padding: 10px 12px; display: grid; gap: 8px; }
.approve .what { font: 13px var(--mono); overflow-wrap: anywhere; }
.approve .row { display: flex; gap: 8px; }
.approve button { flex: 1; padding: 10px; border-radius: 10px; border: 0; font-size: 16px; font-weight: 600; }
.approve .yes { background: var(--ok); color: #fff; } .approve .no { background: var(--line); color: var(--fg); }
footer { border-top: 1px solid var(--line); background: var(--panel);
  padding: 8px max(10px, env(safe-area-inset-right)) calc(env(safe-area-inset-bottom) + 8px) max(10px, env(safe-area-inset-left));
  display: flex; gap: 8px; align-items: flex-end; }
textarea { flex: 1; min-width: 0; resize: none; max-height: 30vh; border: 1px solid var(--line); border-radius: 18px; padding: 9px 14px;
  font: inherit; background: var(--bg); color: var(--fg); }
.round { flex: none; width: 46px; height: 46px; border-radius: 50%; border: 0; font-size: 20px; color: #fff; background: var(--accent);
  display: grid; place-items: center; touch-action: none; user-select: none; -webkit-user-select: none; -webkit-touch-callout: none; }
#mic.rec { background: var(--bad); transform: scale(1.12); }
#talk { background: var(--panel); color: var(--fg); border: 1px solid var(--line); }
#talk.on { background: var(--ok); color: #fff; border-color: var(--ok); }
#talk.on.hearing { box-shadow: 0 0 0 5px color-mix(in srgb, var(--ok) 35%, transparent); }
#stop { background: var(--bad); }
.hint { text-align: center; font-size: 12px; color: var(--muted); padding: 0 0 4px; min-height: 1em; }
.think { align-self: flex-start; max-width: 92%; font-size: 13px; color: var(--muted); border-left: 2px solid var(--line); padding: 2px 8px; }
.think summary { cursor: pointer; list-style: none; } .think summary::-webkit-details-marker { display: none; }
.think summary::before { content: "▸ "; } .think[open] summary::before { content: "▾ "; }
.think .body { white-space: pre-wrap; margin-top: 4px; max-height: 40vh; overflow-y: auto; }
.msg.you .pics { font-size: 12px; opacity: .8; margin-top: 4px; }
#tray { display: flex; gap: 8px; padding: 6px max(10px, env(safe-area-inset-left)); overflow-x: auto; background: var(--panel); border-top: 1px solid var(--line); }
#tray .pic { position: relative; flex: none; }
#tray img { width: 64px; height: 64px; object-fit: cover; border-radius: 8px; border: 1px solid var(--line); display: block; }
#tray .x { position: absolute; top: -6px; right: -6px; width: 22px; height: 22px; border-radius: 50%; border: 0; background: var(--bad); color: #fff; font-size: 13px; line-height: 22px; padding: 0; }
#attach { background: var(--panel); color: var(--fg); border: 1px solid var(--line); }
body.drop::after { content: "Drop images to attach"; position: fixed; inset: 0; display: grid; place-items: center; font-size: 22px;
  background: color-mix(in srgb, var(--accent) 25%, transparent); border: 3px dashed var(--accent); pointer-events: none; }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
</style>
</head>
<body>
<header>
  <span class="dot" id="dot" title="connection"></span>
  <div class="where"><div class="folder" id="folder">connecting…</div><div class="model" id="model"></div>
    <div class="ctx" id="ctx" hidden><span class="bar"><span class="fill" id="ctxfill"></span></span><span id="ctxtext"></span></div></div>
  <button class="iconbtn" id="think" aria-pressed="false" title="thinking: slower, but works things out first" hidden>🧠</button>
  <button class="iconbtn" id="showthink" aria-pressed="true" title="show the model's thinking" hidden>💭</button>
  <button class="iconbtn" id="speak" aria-pressed="true" title="read answers aloud">🔊</button>
</header>
<main id="log" aria-live="polite"></main>
<div class="hint" id="hint"></div>
<div id="tray" hidden></div>
<footer>
  <button class="round" id="attach" title="attach images">📎</button>
  <input type="file" id="file" accept="image/*" multiple hidden>
  <textarea id="text" rows="1" placeholder="Message gemma"></textarea>
  <button class="round" id="talk" title="conversation: just talk, it answers out loud" hidden>💬</button>
  <button class="round" id="mic" title="hold to talk" hidden>🎙</button>
  <button class="round" id="send" title="send">➤</button>
  <button class="round" id="stop" title="stop" hidden>■</button>
</footer>
<script>
const $ = (id) => document.getElementById(id);
const log = $("log");
let bot = null, botText = "", busy = false, micOK = false;
let speakOn = true;
try { speakOn = localStorage.getItem("speak") !== "0"; } catch (e) {}
$("speak").setAttribute("aria-pressed", String(speakOn));

function esc(s) { return s.replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;"}[c])); }
function md(src) {
  const parts = src.split(/```[^\n]*\n?/);
  return parts.map((p, i) => {
    if (i % 2) return "<pre><code>" + esc(p.replace(/\n$/, "")) + "</code></pre>";
    return esc(p).split(/\n{2,}/).map(par => par.trim() ? "<p>" + par
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/^(?:[-*]|\d+[.)]) +/gm, "• ")
      .replace(/\n/g, "<br>") + "</p>" : "").join("");
  }).join("");
}
function atBottom() { return log.scrollHeight - log.scrollTop - log.clientHeight < 80; }
function add(cls, html) {
  const stick = atBottom();
  const el = document.createElement("div"); el.className = cls; el.innerHTML = html; log.appendChild(el);
  if (stick) log.scrollTop = log.scrollHeight;
  return el;
}
function you(t, pics) {
  bot = null;
  add("msg you", esc(t) + (pics ? "<div class='pics'>🖼 " + pics + (pics > 1 ? " images" : " image") + "</div>" : ""));
}
function botAppend(t) {
  const stick = atBottom();
  if (!bot) { bot = add("msg bot", ""); botText = ""; }
  botText += t; bot.innerHTML = md(botText);
  if (stick) log.scrollTop = log.scrollHeight;
}
function setBusy(b) {
  busy = b; $("stop").hidden = !b; $("send").hidden = b;
  $("dot").className = "dot " + (b ? "busy" : "on");
  if (b) sending = false;
  else quietUntil = Date.now() + 1200;       // spoken sentences can still be on their way
  if (!conv) $("hint").textContent = b ? "working… tap ■ to stop" : (micOK ? "hold 🎙 to talk, or tap 💬 for a conversation" : "");
}

// --- audio: Kokoro clips from the computer, or the phone's own voice ---------
// Clips play through an <audio> element, not Web Audio: on iPhone, Web Audio is
// silenced by the ring/silent switch and media playback is not. iOS only allows
// sound after a tap, so the first tap plays a silent clip to unlock the player.
// The AudioContext is still created here, for the conversation mode's microphone.
let actx = null, unlocked = false, clipQueue = [], playing = false;
const player = new Audio();
const SILENT = "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA=";
function unlock() {
  if (!actx) { const C = window.AudioContext || window.webkitAudioContext; if (C) actx = new C(); }
  if (actx && actx.state === "suspended") actx.resume();
  if (!unlocked && !playing) {
    player.src = SILENT;
    player.play().then(() => { unlocked = true; playNext(); }).catch(() => {});
    if ("speechSynthesis" in window) { const u = new SpeechSynthesisUtterance(" "); u.volume = 0; speechSynthesis.speak(u); }
  }
}
document.addEventListener("pointerdown", unlock, { capture: true });
function playNext() {
  if (playing || !clipQueue.length) return;
  playing = true;
  player.src = clipQueue.shift();
  player.play().catch(() => {
    playing = false; clipQueue = [];
    $("hint").textContent = "Tap anywhere on the page to allow sound.";
  });
}
player.onended = player.onerror = () => { playing = false; playNext(); };
let lastMade = "";
function say(ev) {
  if (ev.made_s != null) lastMade = ` · voice ${ev.made_s}s per ${ev.seconds}s`;
  if (!speakOn) return;
  if (ev.audio) { clipQueue.push(ev.audio); playNext(); return; }
  if ("speechSynthesis" in window) speechSynthesis.speak(new SpeechSynthesisUtterance(ev.text));
}
function hush() {
  clipQueue = []; playing = false;
  try { player.pause(); player.removeAttribute("src"); player.load(); } catch (e) {}
  if ("speechSynthesis" in window) speechSynthesis.cancel();
}
$("speak").onclick = () => {
  speakOn = !speakOn; $("speak").setAttribute("aria-pressed", String(speakOn));
  try { localStorage.setItem("speak", speakOn ? "1" : "0"); } catch (e) {}
  if (!speakOn) hush();
};

// --- how full the conversation is ---------------------------------------------
function kTok(n) { return n < 10000 ? (n / 1000).toFixed(1) + "K" : Math.round(n / 1000) + "K"; }
function showCtx(used, total) {
  if (!total) return;
  used = used || 0;
  const f = Math.min(1, used / total), fill = $("ctxfill");
  $("ctx").hidden = false;
  fill.style.width = (f * 100).toFixed(1) + "%";
  fill.className = "fill" + (f >= 0.75 ? " high" : f >= 0.5 ? " mid" : "");
  $("ctxtext").textContent = "context " + Math.round(f * 100) + "% · " + kTok(used) + " of " + kTok(total) +
    " · " + kTok(Math.max(0, total - used)) + " left";
}

// --- thinking on/off (the whole session's setting, from the next message) ---------
function showThinking(on) {
  const b = $("think");
  b.hidden = $("showthink").hidden = on === undefined || on === null;
  b.setAttribute("aria-pressed", on ? "true" : "false");
}
// The model's reasoning, as it arrives, in a block that folds away; 💭 picks
// whether new blocks start open (kept on this phone).
let showThink = true, thinkEl = null, thinkStart = 0;
try { showThink = localStorage.getItem("showthink") !== "0"; } catch (e) {}
$("showthink").setAttribute("aria-pressed", String(showThink));
$("showthink").onclick = () => {
  showThink = !showThink; $("showthink").setAttribute("aria-pressed", String(showThink));
  try { localStorage.setItem("showthink", showThink ? "1" : "0"); } catch (e) {}
  log.querySelectorAll("details.think").forEach(d => d.open = showThink);
};
function thinkAppend(t) {
  const stick = atBottom();
  if (!thinkEl) {
    bot = null; thinkStart = Date.now();
    thinkEl = add("think", "");
    thinkEl.outerHTML = "<details class='think'" + (showThink ? " open" : "") + "><summary>thinking…</summary><div class='body'></div></details>";
    thinkEl = log.lastElementChild;
  }
  const body = thinkEl.querySelector(".body");
  body.textContent += t; body.scrollTop = body.scrollHeight;
  if (stick) log.scrollTop = log.scrollHeight;
}
function thinkDone() {
  if (!thinkEl) return;
  thinkEl.querySelector("summary").textContent = "thought for " + Math.max(1, Math.round((Date.now() - thinkStart) / 1000)) + "s";
  thinkEl = null;
}
$("think").onclick = () => {
  const on = $("think").getAttribute("aria-pressed") !== "true";
  showThinking(on);
  fetch("settings", { method: "POST", body: JSON.stringify({ thinking: on }) });
};

// --- events from the session ----------------------------------------------------
function connect() {
  const es = new EventSource("events");
  es.onmessage = (m) => {
    const ev = JSON.parse(m.data);
    switch (ev.type) {
      case "hello":
        log.innerHTML = ""; bot = null;
        (ev.history || []).forEach(h => h.role === "user" ? you(h.text) : botAppend(h.text) || (bot = null));
        bot = null;
        $("folder").textContent = ev.folder || "";
        $("model").textContent = (ev.model || "") + (ev.tts ? " · Kokoro voice" : " · phone's voice");
        micOK = !!ev.mic && !!(navigator.mediaDevices && window.MediaRecorder) && window.isSecureContext;
        $("mic").hidden = !micOK || conv; $("talk").hidden = !micOK;
        setBusy(!!ev.busy);
        showCtx(ev.ctx_used, ev.ctx_total);
        showThinking(ev.thinking);
        log.scrollTop = log.scrollHeight;
        break;
      case "user": thinkDone(); you(ev.text, ev.images); hush(); break;
      case "busy": setBusy(ev.busy); if (!ev.busy) { bot = null; thinkDone(); } break;
      case "text": thinkDone(); botAppend(ev.text); break;
      case "tool_start": bot = null; add("tool", "▸ " + esc(ev.name + " " + (ev.preview || ""))); break;
      case "tool_result": { const t = log.querySelector(".tool:last-of-type"); if (t) t.classList.add("done"); break; }
      case "notice": add("note", esc(ev.text)); break;
      case "error": add("note err", esc(ev.text)); break;
      case "say": say(ev); break;
      case "ctx": showCtx(ev.used, ev.total); break;
      case "settings": showThinking(ev.thinking); break;
      case "think": thinkAppend(ev.text); break;
      case "approve": {
        const card = add("approve", "<div><strong>Approve " + esc(ev.name) + "?</strong></div><div class='what'>" + esc(ev.preview || "") +
          "</div><div class='row'><button class='yes'>Approve</button><button class='no'>Deny</button></div>");
        card.dataset.id = ev.id;
        const answer = (ok) => { fetch("approve", { method: "POST", body: JSON.stringify({ id: ev.id, ok }) }); card.remove(); };
        card.querySelector(".yes").onclick = () => answer(true);
        card.querySelector(".no").onclick = () => answer(false);
        break;
      }
      case "approved": { const c = log.querySelector(`.approve[data-id="${ev.id}"]`); if (c) c.remove(); break; }
      case "bye": add("note", "Remote control ended on the computer."); $("dot").className = "dot"; es.close(); break;
    }
  };
  es.onerror = () => { $("dot").className = "dot"; };
  es.onopen = () => { $("dot").className = "dot " + (busy ? "busy" : "on"); };
}
connect();

// --- sending -----------------------------------------------------------------------
async function send(text, spoken) {
  text = (text || "").trim();
  const images = pending.splice(0); drawTray();
  if (!text && !images.length) return;
  unlock();
  await fetch("send", { method: "POST", body: JSON.stringify({ text, spoken: !!spoken, images }) });
}

// --- images: 📎, drag and drop, or paste ----------------------------------------------
// Shrunk on the phone to at most 2048 px as JPEG: a quicker upload, and iPhone
// photos (HEIC) arrive as something the computer can read.
let pending = [];
function drawTray() {
  const tray = $("tray"); tray.hidden = !pending.length; tray.innerHTML = "";
  pending.forEach((src, i) => {
    const d = document.createElement("div"); d.className = "pic";
    d.innerHTML = "<img alt='attached image'><button class='x' title='remove'>✕</button>";
    d.querySelector("img").src = src;
    d.querySelector(".x").onclick = () => { pending.splice(i, 1); drawTray(); };
    tray.appendChild(d);
  });
}
function shrink(file) {
  return new Promise((ok, bad) => {
    const url = URL.createObjectURL(file), img = new Image();
    img.onload = () => {
      const k = Math.min(1, 2048 / Math.max(img.naturalWidth, img.naturalHeight));
      const c = document.createElement("canvas");
      c.width = Math.round(img.naturalWidth * k); c.height = Math.round(img.naturalHeight * k);
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      URL.revokeObjectURL(url); ok(c.toDataURL("image/jpeg", 0.88));
    };
    img.onerror = () => { URL.revokeObjectURL(url); bad(new Error("not an image this browser can open")); };
    img.src = url;
  });
}
async function addFiles(files) {
  for (const f of Array.from(files || [])) {
    if (!f.type.startsWith("image/") || pending.length >= 4) continue;
    try { pending.push(await shrink(f)); } catch (e) { add("note err", esc(f.name + ": " + e.message)); }
  }
  drawTray();
}
$("attach").onclick = () => $("file").click();
$("file").onchange = (e) => { addFiles(e.target.files); e.target.value = ""; };
let dragDepth = 0;
document.addEventListener("dragenter", (e) => { e.preventDefault(); dragDepth++; document.body.classList.add("drop"); });
document.addEventListener("dragleave", () => { if (--dragDepth <= 0) { dragDepth = 0; document.body.classList.remove("drop"); } });
document.addEventListener("dragover", (e) => e.preventDefault());
document.addEventListener("drop", (e) => {
  e.preventDefault(); dragDepth = 0; document.body.classList.remove("drop");
  addFiles(e.dataTransfer && e.dataTransfer.files);
});
document.addEventListener("paste", (e) => {
  const files = Array.from((e.clipboardData && e.clipboardData.files) || []).filter(f => f.type.startsWith("image/"));
  if (files.length) { e.preventDefault(); addFiles(files); }
});
$("send").onclick = () => { const t = $("text").value; $("text").value = ""; grow(); send(t); };
$("stop").onclick = () => { hush(); fetch("stop", { method: "POST" }); };
$("text").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !("ontouchstart" in window)) { e.preventDefault(); $("send").click(); }
});
function grow() { const t = $("text"); t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight, innerHeight * 0.3) + "px"; }
$("text").addEventListener("input", grow);

// --- hold to talk -------------------------------------------------------------------
let stream = null, rec = null, chunks = [];
async function startRec(e) {
  e.preventDefault(); unlock(); hush();
  try {
    if (!stream) stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    chunks = [];
    rec = new MediaRecorder(stream);
    rec.ondataavailable = (ev) => ev.data.size && chunks.push(ev.data);
    rec.onstop = upload;
    rec.start();
    $("mic").classList.add("rec"); $("hint").textContent = "listening… release to send";
  } catch (err) {
    stopRec();
    const iOS = /iPhone|iPad/.test(navigator.userAgent);
    const safari = /Safari/.test(navigator.userAgent) && !/CriOS|FxiOS|EdgiOS|Brave/.test(navigator.userAgent) && !navigator.brave;
    $("hint").textContent = (iOS && !safari)
      ? "This browser won't share the microphone. Open the link in Safari (and allow the mic), or use the keyboard's 🎤 key."
      : "Microphone not allowed. Allow it for this site in the browser's settings, or use the keyboard's 🎤 key.";
  }
}
function stopRec(e) {
  if (e) e.preventDefault();
  if (rec && rec.state === "recording") rec.stop();
  $("mic").classList.remove("rec");
}
async function upload() {
  const blob = new Blob(chunks, { type: rec.mimeType || "audio/mp4" });
  if (blob.size < 2000) { $("hint").textContent = "too short — hold the button while you talk"; return; }
  $("hint").textContent = "transcribing…";
  try {
    const r = await (await fetch("transcribe", { method: "POST", body: blob, headers: { "Content-Type": blob.type } })).json();
    if (r.text) { send(r.text); $("hint").textContent = ""; }
    else $("hint").textContent = r.error || "didn't catch that — try again";
  } catch (err) { $("hint").textContent = "upload failed: " + err.message; }
}
$("mic").addEventListener("pointerdown", startRec);
$("mic").addEventListener("pointerup", stopRec);
$("mic").addEventListener("pointercancel", stopRec);
$("mic").addEventListener("contextmenu", (e) => e.preventDefault());

// --- conversation: listen, send on a pause, speak the answer, listen again -----------
// Like /voice auto in the terminal. Audio is taken straight from the microphone, the
// start and end of speech found by loudness against the room's noise floor, and
// nothing is heard while gemma is working or talking, so it never answers itself.
let conv = false, sending = false, quietUntil = 0, node = null, micSrc = null;
let ring = [], utter = null, speechRun = 0, silenceMs = 0, uttMs = 0, floor = 0.01;
const PRE_MS = 300, END_MS = 900, MIN_MS = 350, MAX_MS = 30000, START_RUN = 3;
const EXIT = /^\s*(stop|end|exit|quit)\s+(the\s+)?(conversation|voice( mode)?|listening)\W*$/i;

function speakingNow() {
  return playing || clipQueue.length > 0 ||
    ("speechSynthesis" in window && (speechSynthesis.speaking || speechSynthesis.pending));
}
function canListen() { return conv && !busy && !sending && !speakingNow() && Date.now() > quietUntil; }
function convHint(t) { if (conv) $("hint").textContent = t; }

function onFrame(x) {
  const ms = x.length / actx.sampleRate * 1000;
  if (!canListen()) {
    ring = []; utter = null; speechRun = 0;
    $("talk").classList.remove("hearing");
    if (speakingNow()) { quietUntil = Date.now() + 500; convHint("🔊 speaking — tap ■ to interrupt" + lastMade); }
    else if (busy) convHint("thinking…");
    return;
  }
  let sum = 0; for (let i = 0; i < x.length; i++) sum += x[i] * x[i];
  const rms = Math.sqrt(sum / x.length);
  const speech = rms > Math.max(0.012, floor * 3);
  if (!utter) {
    ring.push(x); let have = ring.length * ms; while (have > PRE_MS) { ring.shift(); have -= ms; }
    if (!speech) floor = floor * 0.95 + rms * 0.05;
    speechRun = speech ? speechRun + 1 : 0;
    if (speechRun >= START_RUN) { utter = ring.slice(); ring = []; uttMs = utter.length * ms; silenceMs = 0; }
    convHint("🎧 listening — just talk");
    $("talk").classList.remove("hearing");
    return;
  }
  utter.push(x); uttMs += ms; silenceMs = speech ? 0 : silenceMs + ms;
  $("talk").classList.add("hearing"); convHint("● hearing you…");
  if (silenceMs >= END_MS || uttMs >= MAX_MS) {
    const chunks = utter; utter = null; speechRun = 0; $("talk").classList.remove("hearing");
    if (uttMs - silenceMs >= MIN_MS) sendUtterance(chunks, actx.sampleRate);
  }
}

function wavFrom(chunks, rate) {
  const n = chunks.reduce((a, c) => a + c.length, 0);
  const buf = new ArrayBuffer(44 + n * 2), v = new DataView(buf);
  const str = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
  str(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); str(8, "WAVEfmt "); v.setUint32(16, 16, true);
  v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true);
  v.setUint16(32, 2, true); v.setUint16(34, 16, true); str(36, "data"); v.setUint32(40, n * 2, true);
  let o = 44;
  for (const c of chunks) for (let i = 0; i < c.length; i++, o += 2) v.setInt16(o, Math.max(-1, Math.min(1, c[i])) * 32767, true);
  return new Blob([buf], { type: "audio/wav" });
}

async function sendUtterance(chunks, rate) {
  sending = true; convHint("transcribing…");
  try {
    const r = await (await fetch("transcribe", { method: "POST", body: wavFrom(chunks, rate), headers: { "Content-Type": "audio/wav" } })).json();
    const text = (r.text || "").trim();
    if (!text) { sending = false; return; }
    if (EXIT.test(text)) { stopConv(); return; }
    await send(text, true);
    setTimeout(() => { sending = false; }, 8000);   // in case the "working" signal never comes
  } catch (e) { sending = false; convHint("couldn't send that — try again"); }
}

async function startConv() {
  unlock(); hush();
  try {
    if (!stream) stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
  } catch (err) { $("hint").textContent = "Microphone not allowed — check the browser's microphone permission."; return; }
  // Ask iOS for one audio session that records and plays at once, so playing an
  // answer doesn't cut the microphone off (Safari 16.4+; ignored elsewhere).
  try { if (navigator.audioSession) navigator.audioSession.type = "play-and-record"; } catch (e) {}
  wireMic();
  conv = true; ring = []; utter = null; floor = 0.01;
  clearInterval(watchdog); watchdog = setInterval(watch, 400);
  $("talk").classList.add("on"); $("mic").hidden = true;
  if (!speakOn) { speakOn = true; $("speak").setAttribute("aria-pressed", "true"); }
  try { navigator.wakeLock && navigator.wakeLock.request("screen"); } catch (e) {}
  convHint("🎧 listening — just talk");
}
// The microphone graph, built fresh whenever it goes quiet: on iPhone, playing an
// answer can suspend the audio context or stop the mic delivering sound, and
// rebuilding it is what turning 💬 off and on again did by hand.
let lastFrameAt = 0, watchdog = null, wasBusyOrSpeaking = false, rebuilding = false;
function wireMic() {
  try { micSrc && micSrc.disconnect(); node && node.disconnect(); } catch (e) {}
  micSrc = actx.createMediaStreamSource(stream);
  node = actx.createScriptProcessor(2048, 1, 1);
  node.onaudioprocess = (e) => {
    lastFrameAt = Date.now();
    e.outputBuffer.getChannelData(0).fill(0);            // pass nothing through to the speaker
    if (conv) onFrame(new Float32Array(e.inputBuffer.getChannelData(0)));
  };
  micSrc.connect(node); node.connect(actx.destination);  // WebKit only runs the node when it's connected
  lastFrameAt = Date.now();
}
async function rebuildMic() {
  if (rebuilding) return; rebuilding = true;
  try {
    if (actx.state !== "running") await actx.resume().catch(() => {});
    const t = stream && stream.getAudioTracks()[0];
    if (!t || t.readyState === "ended" || t.muted) {
      try { stream && stream.getTracks().forEach(x => x.stop()); } catch (e) {}
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    }
    wireMic();
  } catch (e) {
    convHint("Tap 💬 to keep talking");
  } finally { rebuilding = false; }
}
function watch() {
  if (!conv) return;
  const blocked = busy || sending || speakingNow();
  if (busy && !speakingNow()) convHint("thinking…");
  if (wasBusyOrSpeaking && !blocked) {
    rebuildMic();                                       // an answer just finished: fresh mic
    ring = []; utter = null; speechRun = 0;
    convHint("🎧 listening — just talk");
  } else if (!blocked && Date.now() - lastFrameAt > 1500) {
    rebuildMic();                                       // frames stopped arriving
  }
  wasBusyOrSpeaking = blocked;
}
function stopConv() {
  clearInterval(watchdog); watchdog = null;
  conv = false; sending = false; utter = null;
  try { micSrc && micSrc.disconnect(); node && node.disconnect(); } catch (e) {}
  node = micSrc = null;
  $("talk").classList.remove("on", "hearing"); $("mic").hidden = !micOK;
  setBusy(busy);
}
$("talk").onclick = () => (conv ? stopConv() : startConv());
</script>
</body>
</html>
"""
