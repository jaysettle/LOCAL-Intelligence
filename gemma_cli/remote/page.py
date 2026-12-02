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
#stop { background: var(--bad); }
.hint { text-align: center; font-size: 12px; color: var(--muted); padding: 0 0 4px; min-height: 1em; }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
</style>
</head>
<body>
<header>
  <span class="dot" id="dot" title="connection"></span>
  <div class="where"><div class="folder" id="folder">connecting…</div><div class="model" id="model"></div></div>
  <button class="iconbtn" id="speak" aria-pressed="true" title="read answers aloud">🔊</button>
</header>
<main id="log" aria-live="polite"></main>
<div class="hint" id="hint"></div>
<footer>
  <textarea id="text" rows="1" placeholder="Message gemma"></textarea>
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
function you(t) { bot = null; add("msg you", esc(t)); }
function botAppend(t) {
  const stick = atBottom();
  if (!bot) { bot = add("msg bot", ""); botText = ""; }
  botText += t; bot.innerHTML = md(botText);
  if (stick) log.scrollTop = log.scrollHeight;
}
function setBusy(b) {
  busy = b; $("stop").hidden = !b; $("send").hidden = b;
  $("dot").className = "dot " + (b ? "busy" : "on");
  $("hint").textContent = b ? "working… tap ■ to stop" : (micOK ? "hold 🎙 to talk" : "");
}

// --- audio: Kokoro clips from the computer, or the phone's own voice ---------
let actx = null, nextAt = 0, sources = [];
function unlock() {
  if (!actx) { const C = window.AudioContext || window.webkitAudioContext; if (C) actx = new C(); }
  if (actx && actx.state === "suspended") actx.resume();
}
document.addEventListener("pointerdown", unlock, { capture: true });
async function playClip(url) {
  if (!actx) return;
  try {
    const buf = await (await fetch(url)).arrayBuffer();
    const audio = await actx.decodeAudioData(buf);
    const src = actx.createBufferSource(); src.buffer = audio; src.connect(actx.destination);
    nextAt = Math.max(nextAt, actx.currentTime + 0.05); src.start(nextAt); nextAt += audio.duration;
    sources.push(src); src.onended = () => { sources = sources.filter(s => s !== src); };
  } catch (e) {}
}
let sayChain = Promise.resolve();
function say(ev) {
  if (!speakOn) return;
  if (ev.audio) { sayChain = sayChain.then(() => playClip(ev.audio)); return; }
  if ("speechSynthesis" in window) speechSynthesis.speak(new SpeechSynthesisUtterance(ev.text));
}
function hush() {
  sources.forEach(s => { try { s.stop(); } catch (e) {} }); sources = []; nextAt = 0;
  sayChain = Promise.resolve();
  if ("speechSynthesis" in window) speechSynthesis.cancel();
}
$("speak").onclick = () => {
  speakOn = !speakOn; $("speak").setAttribute("aria-pressed", String(speakOn));
  try { localStorage.setItem("speak", speakOn ? "1" : "0"); } catch (e) {}
  if (!speakOn) hush();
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
        $("folder").textContent = ev.folder || ""; $("model").textContent = ev.model || "";
        micOK = !!ev.mic && !!(navigator.mediaDevices && window.MediaRecorder) && window.isSecureContext;
        $("mic").hidden = !micOK;
        setBusy(!!ev.busy);
        log.scrollTop = log.scrollHeight;
        break;
      case "user": you(ev.text); hush(); break;
      case "busy": setBusy(ev.busy); if (!ev.busy) bot = null; break;
      case "text": botAppend(ev.text); break;
      case "tool_start": bot = null; add("tool", "▸ " + esc(ev.name + " " + (ev.preview || ""))); break;
      case "tool_result": { const t = log.querySelector(".tool:last-of-type"); if (t) t.classList.add("done"); break; }
      case "notice": add("note", esc(ev.text)); break;
      case "error": add("note err", esc(ev.text)); break;
      case "say": say(ev); break;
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
async function send(text) {
  text = (text || "").trim(); if (!text) return;
  unlock();
  await fetch("send", { method: "POST", body: JSON.stringify({ text }) });
}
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
</script>
</body>
</html>
"""
