# Changelog

## 0.17.1

- `gemma --cont` (same as --resume/--continue): if you stopped the last answer with Ctrl+C (or Esc in --live), gemma reopens that session and carries on with the task right away, without redoing the steps that already finished. Ctrl+C now keeps the part of the answer already written, and tool calls the stop cut off are recorded as not run.
- Voice on Windows: no more screens of Hugging Face warnings (symlinks, progress bars) while the speech model loads.

## 0.17.0

- Models served by llama.cpp's llama-server (or LM Studio, vLLM, any OpenAI-compatible server), not just Ollama: `--api openai --url http://HOST:PORT` (or `api: openai` and `ollama_url` in the config, or `GEMMA_API=openai`). Useful when a new model runs in llama.cpp before Ollama supports it. Every tool works, including view_image, and long-term memory uses the same server. The context size is read from the server.
- /remote: a 🧠 button turns thinking on or off from the phone, and 💭 shows or hides the model's thinking.
- /remote: send pictures from the phone with 📎, drag and drop, or paste (up to 4, shrunk to 2048 px before sending).

## 0.16.1

- Fix: long-term memory could make every reply take minutes. Its search model ran in Ollama, and on a computer near its memory limit loading it made Ollama unload the chat model, which then reread the whole conversation before answering (past the 10-minute limit for a long one). Memory search now runs inside gemma on the CPU (fastembed, bge-small, about 70 MB downloaded once), so Ollama only ever holds the chat model. Memories saved with 0.16.0 are carried over automatically. `memory_embedder: ollama` brings back the old behavior.

## 0.16.0

- Long-term memory across sessions, with mem0. Before each question the closest saved memories are found with a small embedding model (nomic-embed-text, pulled into Ollama automatically) and sent along with it, which takes about a hundredth of a second. Lasting facts are pulled out of your exchanges by the chat model only after 2 minutes without a question (`memory_idle_s`) or when the session ends, so replies stay fast while you're talking. Exchanges waiting to be saved survive a skipped save.
- `/memories` lists what gemma remembers; `/memories forget N` deletes one; `/memories save` saves now.
- gemma offers to install it once (`pip install mem0ai ollama`, or the `memory` extra). `memory_auto: off` turns it off. Memories are stored on each computer; `memory_qdrant_url` points every computer at one shared Qdrant server instead. mem0's usage reporting is switched off.

## 0.15.3

- /remote: the phone page shows how much of the context window is used and how much is left (a bar plus "context 12% · 3.9K of 32K · 28K left"), updated after every model call.
- /remote: a phone dropping its connection no longer prints a traceback in the terminal.

## 0.15.2 — phone conversation keeps listening; answers arrive sooner

- After an answer the phone stopped hearing you until 💬 was turned off and on: on iPhone,
  playing the answer can suspend the page's audio context or stop the mic delivering sound. The
  page now asks iOS for a record-and-play audio session, and a watchdog rebuilds the microphone
  after every answer and whenever sound stops arriving — what the off/on did by hand.
- Spoken sentences are sent as AAC instead of WAV: an 11 s sentence is 70 KB instead of 530 KB.
- While it speaks, the page shows how long the computer took to make the voice
  ("voice 1.2s per 9s"), to tell a slow computer from a slow connection.


## 0.15.1 — hear the answers on an iPhone

- Spoken answers play through an `<audio>` element instead of Web Audio, which an iPhone's
  silent switch mutes; the first tap unlocks it with a silent clip.
- `/remote` offers to install Kokoro (once) and loads it before printing the link, and says
  which voice the phone will hear; the page header shows it too.


## 0.15.0 — hands-free conversation on the phone

The `/remote` page gets 💬: tap it once and just talk, like `/voice auto`. A pause sends what you
said, the answer is read aloud, and it listens again. The page finds speech by loudness against
the room's own noise floor, keeps 300 ms from before you started so the first word isn't
clipped, and hears nothing while gemma is working or speaking, so it never answers itself.
Answers come short and spoken, as in `/voice auto`. Tap 💬 again (or say "stop conversation")
to end it; ■ interrupts an answer. Lists in answers now show as bullets.


## 0.14.2 — phone page fixes

- Send and Stop no longer both show: the page's own button style was overriding `hidden`.
- Tool rows were squashed to thin dotted lines once the conversation filled the screen.
- When the phone's browser refuses the microphone (on iPhone, browsers other than Safari can),
  the page says to open the link in Safari or use the keyboard's dictation key.


## 0.14.1 — it knows which model it is

The system prompt now names the model and the Ollama server, so "what model is this?" gets an
answer instead of a hunt through log files.


## 0.14.0 — /remote: continue the session from your phone

`/remote` hands the running session to a web page on your phone: type, or hold the mic button
and talk, and read (or hear) the answers there. The session keeps running on the computer — same
folder, tools and conversation — and the terminal mirrors everything. Enter or Esc in the
terminal takes it back.

- **Reach.** The page is put on your tailnet with `tailscale serve` on one HTTPS port (8770): a
  real certificate, so the phone's microphone works, and never on the public internet. Only that
  port's entry is added and removed; a port already serving another site is left alone. Without
  Tailscale it falls back to plain HTTP on the LAN, where typing and the keyboard's dictation
  work.
- **Access key.** The link carries a key, kept in gemma's config folder so a link saved to the
  home screen keeps working; delete `remote-key` there to revoke every saved link.
- **Voice.** Recordings (AAC from Safari, Opus from Chrome) are decoded with PyAV and transcribed
  by the same faster-whisper as `/voice`; answers are spoken sentence by sentence with Kokoro audio
  made on the computer, or the phone's own voice when Kokoro isn't installed.
- **Approvals.** In `--approve` mode, the approve/deny buttons appear on the phone.
- The terminal prints a QR code for the link (new dependency: `qrcode`, pure Python).


## 0.13.0 — a natural voice: Kokoro

`/voice auto` can now speak with **Kokoro**, an 82M-parameter open speech model (Apache 2.0)
that runs on this computer through onnxruntime — far more natural than SAPI or `say`. The first
`/voice auto` offers to install it (the kokoro-onnx package plus a ~120 MB download into gemma's
config folder); saying no is remembered and the system voice stays. With it installed,
`voice_tts: auto` picks it.

The int8 model is used: on an M4 MacBook Air's CPU a sentence takes about 1.2 s to make, against
2.5 s for the full model, with little audible difference. Each sentence is made while the one
before it is playing, so answers still start as they're written and run without gaps.

`voice_tts_voice` picks the voice (default `af_heart`; also af_bella, am_michael, bf_emma,
bm_george and more — a/b = American/British, f/m = female/male) and `voice_tts_speed` the pace.


## 0.12.0 — voice answers start right away

**Spoken while it's written.** `/voice auto` used to wait for the whole answer, then start a
speech process (on Windows, PowerShell alone takes about a second). Now each sentence is spoken
as soon as it's finished, and Windows keeps one SAPI process running for the whole voice session.

**Short spoken answers.** Each utterance asks for one to three plain sentences unless you ask
for detail (`voice_reply_style`; empty turns it off). On Qwen3.8-27B on an M4 MacBook Air:
"why is the sky blue" went from 35 s of markdown to 10 s.

**Warm-up.** At startup gemma has Ollama read the system prompt (~4,000 tokens with the tool
list) in the background, so the first answer no longer waits ~90 s for it (`warm_up: false` to
turn off).

**Hybrid models (Qwen3.5+/3.8): use `num_batch 128`.** Their recurrent layers can only rewind
to checkpoints saved at batch boundaries, so with the default 512 every new question re-read up
to ~500 tokens of the prompt: 13 s on the MacBook Air, against 3.5 s with 128 — with no loss in
cold prompt speed. Set it in the model's Modelfile (`PARAMETER num_batch 128`).


## 0.11.1 — readable in Windows PowerShell

Windows PowerShell paints its background with the console's dark-magenta colour, so anything rich
printed in magenta — the model name on the new status line, and every path or `/command` it
highlights — was invisible there. Those now use bright magenta, the folder is cyan instead of
dark blue, and the context bar's empty part is a plain line rather than a faint shade.

## 0.11.0 — voice mode, and a status line above the prompt

**`/voice`: push to talk.** Hold Space and talk; the words appear live in the terminal as you
speak, and on release they land in an editable prompt — Enter sends. faster-whisper runs locally
(small.en on an NVIDIA GPU, base.en on the CPU, falling back to the CPU when CUDA libraries are
missing). Windows reads the real key state, so hold-and-release is exact; macOS/Linux infer it
from key auto-repeat and also accept tap-to-start, tap-to-stop.

**`/voice auto`: hands-free conversation.** Voice activity detection (webrtcvad) finds where you
stop talking, the text is sent, and the answer is read aloud by the system voice — SAPI on
Windows, `say` on macOS, espeak on Linux — with no extra downloads. Only the readable part is
spoken: code, tables and URLs are skipped, paths shortened, long answers cut at a sentence. The
microphone is paused while the model works and while it speaks, so it never hears itself.

The voice packages are optional (`[voice]` extra); the first `/voice` offers to install them.
macOS's first microphone open often fails with PortAudio -9986, so opening retries.

**Status line above the prompt.** Folder, model with context size and thinking on/off, a context
bar with tokens used / total, and the last reply's speed — the token counts are the ones Ollama
reports, cached prompt tokens included. The live bar during a turn gains a `ctx` segment.


## 0.10.0 — fast decisions: skip thinking when it isn't needed (local, or with Jev)

**`decide.py`: typed decisions.** A narrow question with fixed answers — pick one, rate on a scale,
yes/no — comes back as probabilities, not prose, so code can act on it. The request and answer
shapes are TypeSafe's System One format, the API of their Jev model, so one caller works with any
backend:
- **`gemma` (default, local):** the chat model through Ollama. Options become letters, Ollama
  generates three tokens with thinking off, and the letter probabilities are read from the token
  scores. Nothing leaves the machine and nothing new is installed.
- **`systemone` (opt-in):** Jev at `https://api.typesafe.ai`, or any server speaking the format.
  The key is read from an environment variable and never stored. With TypeSafe's cloud the prompt
  text leaves the machine, and gemma says so once per session.
- A failed decision never breaks a turn: it comes back marked unknown and nothing changes.

**First use: the thinking decision.** `decide_thinking: shadow` asks "does this need step-by-step
reasoning?" before each turn and logs the answer and the turn's duration to
`.gemma/decisions.jsonl`, changing nothing; `/decisions` shows the log. `decide_thinking: on`
turns thinking off for prompts confidently judged simple. Off by default.

Measured on the RTX 2070 laptop:

| | gemma4:12b, local | Jev, cloud |
|---|---|---|
| 20 labelled prompts, 10 simple / 10 reasoning | 20/20 | 20/20 |
| Time per decision | ~0.7 s | ~0.4 s |
| "what is 2+2" as a full turn, thinking on → decided off | 12.6 s → 8.5 s | 12.6 s → 8.3 s |
| A comparison question | kept thinking | kept thinking |

gemma's own probabilities are nearly always 99%+, so its confidence is not calibrated yet — which
is why this starts in shadow mode.

**`localhost` → `127.0.0.1`.** On Windows, `localhost` tries IPv6 first; Ollama listens on IPv4
only, and each refused connection waits ~2 s before falling back (measured 2.05 s vs 0.01 s).
gemma opens a new connection for every model request, so every step of every turn paid it. The
default is now `127.0.0.1`, and a `localhost` URL in an existing config is rewritten on load.

## 0.9.0 — real Excel files: `write_spreadsheet`

Asked for "an Excel sheet of the tags", the model had no way to make one. It tried pandas through the
shell (not installed) and fell back to a CSV. The worse outcome was one step away: `write_file` to
`tags.xlsx` writes *text* into a file named `.xlsx`, which Excel refuses to open.

**`write_spreadsheet`** creates a real `.xlsx` (or a `.csv`) with openpyxl, which was already a
dependency for reading workbooks — nothing new to install.
- `rows` is **text**: CSV lines or a markdown table, first row = headers. JSON, a list of rows, a list
  of records and a dict of columns are accepted too, because small models send whatever they send.
- Numbers stay numbers so Excel can sum them; codes with a leading zero (`007`) stay text; `=SUM(...)`
  is a formula. The header row is bold and frozen, columns are sized to their content.
- An existing file is never edited in place (openpyxl drops charts and pictures when it re-saves):
  replacing one needs `overwrite=true`, and the old file is backed up to `.gemma/backups/` first.
- A file open in Excel gets "close it and try again", not a traceback.
- Validated outside Python: LibreOffice Calc opened every output headless and read back exactly the
  cells written — tags with `$`, `/` and `#` in them, numbers, leading-zero codes, and a
  formula computed to its value.

**`write_file` can no longer corrupt an Office file.** Text aimed at a `.xlsx` path is turned into a
real workbook; `.docx`, `.pptx`, `.pdf`, `.xls`, `.ods` and friends are refused with a pointer to the
right tool. `edit_file` refuses them too.

**One list of mutating tools.** `write_spreadsheet` joins `write_file`, `edit_file`, `delete_file`
and `shell` in `agent.MUTATING_TOOLS`, which drives both the `--approve` prompt and the read-only
per-file child runs — a new write tool can't be added to one and forgotten in the other.

**An empty reply says so.** If the model ends a turn with no text even after the nudge, gemma prints
"the model returned an empty reply" instead of returning to the prompt in silence.

## 0.8.0 — gemma can see: `view_image`, pictures in documents, a shell that can't crash

From one real session: *"Create an excel sheet of the tags circled or squared within red boxes on
this document"*. The tags were in screenshots inside a `.docx`. `read_document` returned three lines
of text; the model could not see, did not know it could not, and thrashed for 25 tool calls — one of
which crashed the shell tool, while loop detection warned ten times and never stopped it.

**`view_image`** — the model can look at image files, and at pictures embedded in Word, PowerPoint,
Excel, OpenDocument, EPUB and PDF files (scans included: their pages are images).
- Built on measurements from the live `gemma4:12b`. **Ollama honours images on a `tool` message**,
  so the pictures ride on the `view_image` result — no injected fake user turn. A control with the
  image stripped hallucinated ("pressure sensor, pressure sensor"); with it, the model named exactly
  the marked tags, and `prompt_eval_count` rose by ~262 tokens: the image really was processed.
- **Large images go as an overview plus four overlapping zoomed tiles.** Every image costs ~260
  tokens whatever its size — the encoder shrinks it to a fixed frame. On a 1920x1080 screen with
  16 px tag text, the full frame found all four red-marked tags but **misread digits in two**
  (`PT-9079` for `PT-9779`) — plausible and wrong. As 2x2 tiles: 4/4 exact. Anything over 1280 px is
  tiled; the same applies to `/image` and `/paste`.
- Everything passes through Pillow: transparency flattened onto white, palette/CMYK/16-bit modes to
  RGB, first frame of animations, Word's EMF/WMF drawings rendered (Windows), always PNG, size-capped.
- Tools still return strings: `ToolOutput` is a `str` subclass carrying `.images`.

**`read_document` says when there are pictures** — `[Images: this document also contains 1 embedded
image(s) … call view_image …]` at the top of its output. A scanned PDF with page images is no longer a
dead end ("would need OCR"); it points at `view_image`. A picture-only document now says "(no
extractable text)" instead of printing an empty `--- part 1 ---` label.

**Shell tool: UTF-8 end to end, never crashes.** PowerShell's output was decoded with the locale's
cp1252; byte `0x9d` from `Get-Content` on a `.docx` crashed the reader thread and the tool reported
"(no output)". Now PowerShell emits UTF-8 and Python decodes it with `errors="replace"` — in a
**private console** (`CREATE_NO_WINDOW`), because switching encoding in the shared console leaked into
the user's terminal (measured: code page 437 → 65001, persisting after gemma exits). `stdin` is closed,
so a command that reads input gets EOF instead of waiting on the keyboard. Binary-looking output comes
with a pointer to `read_document` / `view_image`.

**Loop detection stops the turn.** After `max_loop_nudges` warnings (default 2) the turn ends rather
than burning the remaining budget; every outstanding tool call gets a reply and a closing assistant
message is added, so the transcript stays well-formed. The tool-call-limit exit now closes the
transcript too.

**Also:** `/image` accepts quoted paths with spaces and refuses a missing file instead of silently
sending no image; attachments that fail are explained to the model instead of dropped; `read_file` on
an image points at `view_image`; `/check` sees the images the last answer was based on; saved sessions
drop images (a note says so) instead of rewriting megabytes of base64 after every turn.

**Verified live** on `gemma4:12b`, 8 GB RTX 2070, thinking off. The original request, verbatim,
against a stand-in `.docx` holding a 1920x1080 screenshot with 16 px tags: `view_image` → overview +
tiles → **all four marked tags exact** → a sheet written, in 4 minutes. A vague "summarize this
document" made it `read_document` first, notice the `[Images: …]` note, and look — same four tags
(46 s). An image-only PDF memo: `read_document` → "its pages are images" → `view_image` → the date,
time and contact read back correctly (31 s); before this release that ended at "would need OCR".

**Tests** — 56 new (282 total), with real files per format and Windows-only tests that drive real
PowerShell for the shell fixes.

## 0.7.2 — What the first 12-file run taught

A per-file run over a real 175-document folder (12 processed, read-only children, one parent
write, `/check` supported, 11 minutes) surfaced two readability gaps:

- **Same-named files in different subfolders were indistinguishable.** Child labels and index rows
  used the bare filename; two `…IntegrationV1.docx` files became two identical-looking rows. Labels
  and results now use the path relative to the working folder.
- **A multi-page read looked like a retry.** One PDF was `read_document`'d three times — correct
  paging of a long file, but indistinguishable from a loop because a child's harness notices (loop
  detection, compaction, "stopped") were never rendered. Child notices now show indented, and each
  result line carries `(N tool calls)` when a child made more than one.

## 0.7.1 — A pasted prompt is one prompt

Seen live in `gemma go`: a multi-line prompt pasted into the plain REPL ran as **one turn per
line**. The first line alone ("…its contents must be exactly this:") sent a thinking model into a
minutes-long spiral about the missing text, and every following line then ran as its own turn.

- The plain REPL now drains whatever is already in the console input buffer right after `input()`
  returns — a paste lands there all at once — and joins it into one prompt. Only on a real
  terminal: piped stdin keeps the strict line-by-line contract. Commands (`/…`) stay single-line,
  so `/doc-index` pasted above `/check` is still two commands.
- A second Ctrl+C landing while rich printed "bye" escaped as a traceback. The goodbye can no longer
  be interrupted into one.
- The `glob` tool accepts `"*.pdf, *.docx"`: the model copies that form from per-file skill
  frontmatter, and a literal search for a pattern containing a comma found nothing.

## 0.7.0 — Recursion, the deterministic kind; and thinking you can actually turn off

**The measurement that shaped this release.** Same trivial prompt, model warm, RTX 2070:
`think: true` took **67.4 s** (202 characters of reasoning to say "ok"); `think: false` took
**9.9 s**. Thinking was ~85% of a turn — and `--no-thinking` only *hid* it. It now disables it:
`thinking: false` in config, `GEMMA_THINKING=0`, or `--no-thinking`. Only ever sent to Ollama when
disabling, so models without a thinking mode are unaffected. Default stays on.

**Child runs** (`agent.run_child`) — the primitive under every form of recursion here. A scoped
subtask runs in a *fresh* context: its own system prompt, the task, no parent history, a smaller
tool budget (`child_max_tool_iterations: 10`), thinking off (`child_thinking: false`), and a capped
result (`child_result_chars: 2000`). Its events stream back tagged so the renderer shows them
indented; its transcript is discarded and only the result line reaches the parent. There is one
GPU, so a second context buys no speed — what it buys is **isolation**: twelve document reads in
children leave the parent's 32K window holding twelve lines.

**Per-file skills** — a skill with `mode: per-file` and a `glob:` runs once per matching file in a
child, then a synthesis turn over the results. **The control flow is in Python.** The model never
decides to recurse; a 12B would over-recurse exactly the way it over-triggers skills. Capped at
`per_file_max_items: 12`, and it says so when it caps. Works in both REPLs. **Children are
read-only** — no `write_file`/`edit_file`/`delete_file`/`shell`, withheld from their tool list
rather than requested in a prompt. The first live run showed why: with a skill ending in "write
everything to INDEX.md", child #1 wrote INDEX.md with its single line. Writing is the synthesis
turn's job; `child_writes: true` in a skill's frontmatter opts back in.

```markdown
---
name: doc-index
description: One line per document, then INDEX.md
mode: per-file
glob: "*.pdf, *.docx, *.xlsx"
---
1. Read the file with read_document. 2. Reply with one line: what it is and the key facts.
```

**`/check`** — recursion as verification. A second call (thinking off, ~10 s) re-reads the last
turn's tool results and the answer and reports unsupported claims, skipped steps and numbers that
do not match. It never rewrites the answer, so a wrong review costs nothing.

**Not built, deliberately:** a model-callable `delegate` tool. `CHILD_EXCLUDED_TOOLS` is where it
goes the day it exists, which is what caps depth at 1 in code rather than in a prompt. Worth it on
≥12 GB VRAM or a networked Ollama; marginal on 8 GB.

**Verified live** on `gemma4:12b` (8 GB RTX 2070): a per-file skill over three documents ran three
children and one synthesis turn, wrote INDEX.md once with every fact correct, and `/check` returned
`supported / none`. 9½ minutes end to end, most of it the parent's thinking.

**Tests** — 33 new (214 total).

## 0.6.0 — The status bar in the default REPL, and model text is never markup

**Status bar everywhere.** `gemma go` (and one-shot `gemma -p`) now show the same bottom bar as
`--live` while the model works: folder, GPU %, VRAM used/total, CPU %, model. It disappears when
the turn ends. `--live` gets its bar from prompt_toolkit's toolbar, which only exists while a prompt
is active; the plain REPL has no prompt during generation — exactly when the numbers matter — so it
uses a rich `Live` anchored at the bottom and everything scrolls above it. Same config keys:
`status_line`, `status_segments`, `status_refresh`. Not shown with `--approve` (its y/N prompt
cannot share the terminal with a Live) or when stdout is not a terminal.

**Whole lines under the bar.** The 0.5.5 lesson generalises: a bottom-anchored widget plus flushed
partial lines is what collapsed the `--live` output into the prompt row. So while the bar is up the
Renderer buffers streamed text and prints whole lines (`LineBuffer`, shared with the live REPL).
Output arrives line by line rather than token by token during a turn. `status_line: false` restores
token streaming without the bar.

**Model text is not markup.** Found in a pasted transcript: the model's thinking showed
`C:[/dim]Users[/dim]jsettle`. Rich reads `[...]` as markup, and a token ending in a backslash
escapes the tag after it — each thinking token was wrapped in `[dim]…[/dim]`, so `C:\` + `[/dim]`
became a literal `[/dim]` and the backslash vanished. Streamed model text now prints with markup
off; tool names, argument previews and results are escaped before being placed in our own markup.
A `[DIR]` in a directory listing or `[bold]` in an answer prints literally.

**Tests** — 20 new (181 total), including the regression for the backslash bug in both render modes,
and one for a hazard the live run exposed: `main.py` forces a "terminal" console whenever *stdin* is
a tty, so `gemma -p "..." > report.txt` would have written every bar frame into the file. The bar
now also requires stdout itself to be a tty.

## 0.5.5 — Live REPL output no longer collapses into the prompt row; Ctrl+C stops the answer

**Live REPL (`--live`).** Observed on a real Windows terminal: the answer streamed into a one- or
two-word fragment stuck bottom-left, next to the prompt, while blank space grew above it. The
cause was precise: `_consume_plain` printed every streamed token with `end=""` and `flush=True`.
prompt_toolkit's `patch_stdout` renders a *complete* line cleanly above the prompt, but a flushed
*partial* line is written on the prompt's own row and redrawn on every refresh — once per token.
Streamed text is now buffered and only whole lines are printed: at newlines, or soft-wrapped at
the last space once a line passes 100 characters. Output arrives line by line instead of token
by token, which is the price of it rendering at all under `patch_stdout`.

**Plain REPL (default).** Ctrl+C mid-answer used to escape as a `KeyboardInterrupt` traceback and
kill the whole session. It now stops the current answer, keeps the conversation, and leaves the
transcript well-formed (a stopped turn gets a placeholder assistant message, so the next request
is not two user turns in a row). A turn is minutes long on an 8 GB box; a way out that does not
cost the session is not optional.

**Tests** — 10 new, including one asserting the invariant behind the fix: `print` is never called
with `end=""` in the live renderer.

## 0.5.4 — No external command can abort the installer

Second report of the same bug class, from a machine with no real Python:

```
python.exe : Python was not found; run without arguments to install from the Microsoft Store...
At install.ps1:177 char:18
+         $vraw = (& $cand --version 2>&1) | Out-String
```

0.5.2 fixed this for git and stopped there. It is not a git problem — it is every external command
in the script. PowerShell 5.1 wraps a native command's stderr in an ErrorRecord that **throws**
under `$ErrorActionPreference = "Stop"`, so any chatty tool kills the install. Here the `python`
on PATH was the Microsoft Store alias stub, whose "Python was not found" is a perfectly good
*answer* to "is python here?" — and the installer died on it, never reaching the step that would
have installed real Python.

- New `Invoke-Native` helper runs an external command with the preference relaxed and returns
  `@{ Output; Code }`. Every probe in the script goes through it. Judge by `Code`, never by
  whether stderr spoke.
- Python detection recognises the Store placeholder by name and keeps looking, also trying
  `python3`, and reports a too-old Python instead of silently skipping it.
- After a winget install it **re-probes** rather than assuming `python` now works. A fresh install
  is often invisible to the current process; it now says to open a new terminal instead of failing
  later with a confusing pip error.
- `Get-OllamaVersion` goes through the helper too: chatty output there previously read as "no
  ollama", which would re-download a gigabyte for nothing.

Verified by reproducing the reported failure: the old line throws with the exact message from the
report, the new one recognises the placeholder and continues.

## 0.5.3 — Find gemma.exe where pip actually put it

`gemma update` was taking the inline install path on a real machine where it should have deferred.
`launcher_path()` looked for `gemma.exe` beside `sys.executable`, which is true in a venv — python.exe
and gemma.exe share `Scripts\` — and false for the common system-Python layout: with Python under
`C:\Program Files`, pip falls back to a per-user install and the shim lands in
`%APPDATA%\Python\PythonXY\Scripts`. Finding nothing, it concluded "not locked" and reinstalled in
place, which is exactly the situation the deferred path exists to avoid.

It happened to succeed, because pip renames a running executable aside rather than failing outright.
That is luck, not correctness — the leftover it can strand is the same `~`-prefixed wreckage that
jams later installs.

PATH is now consulted first (that is the shim the user actually invoked), then the interpreter's own
script directories including the per-user scheme, then the venv-style locations.

## 0.5.2 — The installer no longer dies on a chatty git

Reported from a real install: the script aborted before doing anything, with

```
git : fatal: detected dubious ownership in repository at 'C:/Users/.../LOCAL-Intelligence'
At install.ps1:73 char:20
```

`git ... 2>$null` looks harmless, but PowerShell 5.1 wraps a native command's stderr in an
ErrorRecord, which **throws** under `$ErrorActionPreference = "Stop"`. So any git complaint —
"dubious ownership" from a clone made by another account, or ordinary progress output — killed
the whole install before Ollama, the model or the CLI were touched.

Every git call in the self-update block is advisory now: run with the preference relaxed, judged
by exit code, and nothing there can stop the install. Dubious ownership is detected specifically
and answered with the command that fixes it:

```
git config --global --add safe.directory '<repo>'
```

Verified by reproducing the original failure: the old code throws, the new code warns and carries
on. Also restores the pre-pull hash of `install.ps1`, without which the "installer updated itself,
re-run it" path would have silently stopped working.

## 0.5.1 — Fixes found by running against a real model

First run against live `gemma4:12b` on an 8 GB GPU (measured 35%/65% CPU/GPU spill). It found
things no unit test could:

- **`/skill new` could time out and throw the capture away.** `_chat_once` posted `"stream": false`,
  so Ollama sends nothing until generation completes and the read timeout has to cover the entire
  generation — fine on fast hardware, a coin flip when the model spills to CPU. It observably lost a
  real capture after 600s. `_chat_once` now streams, so the timeout means the gap between chunks,
  which is what it always should have meant. `_maybe_compact` uses the same call and had the same
  latent failure, silently.
- **A failed capture now saves the transcript as an editable draft** instead of discarding the work
  the user just asked to keep.
- **`/skill new` shows progress** while generating — on CPU-spilled hardware it runs for minutes,
  and a silent terminal is indistinguishable from a hang.
- **`gemma4:e4b` is the LARGER download** (8.95 GB vs 7.04 GB for `12b`), measured from the registry
  manifest. README, CLAUDE.md and USAGE.md all called it the "smaller/faster" model, which steered
  people toward the bigger download. Reworded to what is actually true: it fits an 8 GB GPU fully.
- **`install.ps1` judges `git pull` by its exit code**, not by whether the pipeline threw — git
  writes progress to stderr and PowerShell 5.1 turns that into a terminating error.
- CLAUDE.md records two findings: the measured 35%/65% split on an RTX 2070, and an unresolved
  installer hang after the Ollama step when output is redirected (with a repro).

**Tests** — 4 new cases (147 total), including one asserting `stream` is never flipped back to false.

## 0.5.0 — `gemma update`

Update from any folder, in any terminal, without finding the repo first:

```
gemma update            # pull the latest source and reinstall
gemma update --check    # report whether new commits exist; install nothing
gemma update --full     # run the platform installer too (Ollama, model, SearXNG)
gemma update --repo <path>
```

- **Finds the checkout**: `--repo`, then `repo_dir` in config, then the package's own location
  (editable installs), then the working directory and its parents, then `~/LOCAL-Intelligence`.
  The first run records the location; the installers now record it at install time too. With no
  checkout at all it offers to clone one, so ZIP downloads get working updates.
- **The Windows lock is handled properly.** Windows holds `gemma.exe` open while it runs, and a
  pip reinstall from inside a running `gemma` is what leaves a corrupt `~ocal_intelligence*.dist-info`
  behind and jams the *next* install. So the git pull happens inline and the install is handed to a
  helper that waits for the process to exit first. Whether the lock exists is tested directly — by
  asking Windows for a write handle on `gemma.exe` — rather than inferred from `sys.argv[0]`, whose
  shape depends on which console-script launcher pip generated.
- The deferred helper waits on the parent PID with stdlib `ctypes`, not `psutil`: a compiled
  extension can fail to import at runtime, and the updater must not be the thing that breaks.
- Pull success is judged by git's return code, never by whether stderr had output — git writes
  progress to stderr, which is the old "git pull failed" false alarm.
- Installer output is written to `<config_dir>/last_update.log`.

**Tests** — 39 new cases (141 total).

## 0.4.0 — Skills, and memory you can actually find

**Skills** — reusable procedures saved as markdown, run as `/<name>`.
- `<project>/skills/<name>.md` and a global `<config_dir>/skills/<name>.md`; project wins on a
  name collision. YAML frontmatter (`name`, `description`, `when`) plus a body of steps.
- **Progressive disclosure**: only the index (names + one-line descriptions) goes into the system
  prompt — ~15 tokens per skill. Bodies load on invocation. Inlining twenty skill bodies would
  spend a third of a 32K context before the user typed anything.
- `/skill new <name>` writes a skill from the conversation that just happened: the model is asked
  to generalise the procedure, keep the commands that stay the same, and record what went wrong.
- `load_skill` tool lets the model pull in a skill itself when the request matches its `when`.
  Disable with `allow_model_skills: false` if a small model over-triggers; `/<name>` still works.
- Reporting: `/skills` in the REPL and `gemma skills [folder]` from the shell — description, scope,
  use count, last used, and whether each use came from the command or the model. Counts live in
  `.gemma/skill_usage.json` (project-local, gitignored).
- Skill names are validated against an anchored pattern, so a name from frontmatter can never
  escape the skills directory.

**Memory** — the human-writable memory files were always there; now they're findable.
- `/memory` opens the project `GEMMA.md`, `/memory global` the global one, in `$EDITOR` (or the
  system default on Windows). Both were already auto-loaded into the system prompt every run.

**Tests** — 44 new cases (104 total).

## 0.3.0 — Document reading

**New tool: `read_document`**
- Extracts text from the formats `read_file` cannot decode: PDF, Word (`.docx`), Excel
  (`.xlsx`/`.xls`), PowerPoint (`.pptx`), OpenDocument (`.odt`/`.ods`/`.odp`), RTF, EPUB,
  email (`.eml`), Jupyter notebooks, CSV/TSV and HTML.
- **Content beats the extension** — format is decided by magic bytes, and for ZIP containers by
  the marker entry inside, so a `.docx` renamed to `.doc` still reads correctly (with a note).
- **Structured, capped output** — labelled pages / sheets / slides / parts with `offset`+`limit`
  paging and a `max_chars` cap, so a long PDF cannot blow a 32K context.
- Scanned PDFs report that they have no text layer instead of returning silence; encrypted PDFs
  say so; legacy `.doc`/`.ppt` convert via LibreOffice when installed, otherwise explain the fix.
- `read_file` now redirects binary document formats to `read_document` rather than returning
  mojibake, and the system prompt tells the model which tool to reach for.

**Dependencies** — `pypdf`, `python-docx`, `openpyxl`, `python-pptx`, `striprtf`, `xlrd`. All
MIT/BSD, pure Python or prebuilt wheels. Deliberately *not* `markitdown`, whose base install pulls
`onnxruntime`+`numpy`+`protobuf` (~300 MB) for file-type sniffing and still ships no parsers; and
deliberately not `extract-msg` for `.msg`, which pulls 20+ packages including GPLv3/LGPLv3.

**Docs** — README is now installation-only; everything else moved to `docs/USAGE.md`.

**Tests** — 27 new cases (60 total), each building a real file of the format under test.

## 0.2.0 — Agent upgrades: tooling, memory, safety

**Tooling**
- `edit_file` — surgical exact-string replacement (unique match or `replace_all`);
  the safe, cheap way for a small model to change part of a file. On a near-miss
  it shows the closest matching lines to copy. `write_file` is now whole-file-only.
- `delete_file` — sends files to the OS trash / Recycle Bin (recoverable) instead
  of an irreversible `rm`.

**Memory**
- Auto-loads `GEMMA.md` (project) and a global memory file into the system prompt.
- `remember` tool appends durable facts (project or global scope).

**Sessions**
- Conversations autosave to `.gemma/sessions/`. `gemma go --resume` restores the
  latest; `/save`, `/resume`, `/sessions` manage them in the REPL.

**Reliability** (patterns inspired by the MIT-licensed lutelute/local-cli)
- Context compaction: summarizes old turns when the transcript nears `num_ctx`.
- Malformed tool-call rescue and empty-turn nudge.
- Loop detection: intervenes when the model repeats the same call.

**Safety**
- Backup-on-write: prior file versions are copied to `.gemma/backups/`.
- Approval mode: `--approve writes|all` gates mutating actions on a y/N prompt.
- Shell blocklist now checks the union of Windows + POSIX dangerous patterns.

**Plan scaffold**
- `set_plan` / `complete_step` maintain an in-session checklist to keep the model
  on task for multi-step work.

**Project**
- `tests/` pytest suite (27 cases). `send2trash` added as a dependency.

## 0.1.0 — Initial release
- Local CLI agent: Ollama + gemma4:12b, agentic tool loop, filesystem/shell/web/
  vision tools, `gemma go` project-folder awareness, Windows/Linux installers.
