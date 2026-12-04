# Using LOCAL-Intelligence

Everything past installation. For install steps see the [README](../README.md).

---

## Running it

`gemma` is project-aware: `cd` into a folder and it orients itself there — it sees the files,
relative paths resolve there, the shell runs there, and it can edit files there.

```powershell
cd C:\path\to\my-project
gemma go                                   # interactive chat, anchored here
gemma go C:\path\to\other-project          # or point it at a folder
```

Other forms:

```bash
gemma                                      # same as `gemma go`
gemma "what changed in this repo today?"   # one-shot, prints and exits
gemma -p "summarize todo.md"               # one-shot (explicit flag form)
gemma -i photo.jpg -p "what is this?"      # attach an image (vision)
gemma --model gemma4:e4b                   # edge model; fits an 8 GB GPU fully
gemma --no-thinking                        # hide the model's reasoning
gemma --verbose                            # show full tool output
gemma go --resume                          # pick up the last session
gemma go --approve writes                  # y/N prompt before any change
```

### Updating

```
gemma update            # pull the latest source and reinstall
gemma update --check    # report whether new commits exist; install nothing
gemma update --full     # run the full installer too (Ollama, model, SearXNG)
gemma update --repo C:\path\to\LOCAL-Intelligence   # if it can't find your checkout
```

It finds your source checkout in this order: `--repo`, the path remembered in `config.yaml`, the
package's own location (editable installs), the current folder and its parents, then
`~/LOCAL-Intelligence`. The first successful run records the location so later ones are instant.
If there's no checkout at all — a ZIP download, say — it offers to clone one.

**On Windows the install happens in a second window.** Windows holds `gemma.exe` open while it
runs, so the update pulls the source, then hands the install to a helper that waits for `gemma` to
exit first. Doing it in-place is what leaves a corrupt `~ocal_intelligence*.dist-info` behind and
jams the *next* install. The output is also written to `%APPDATA%\gemma-cli\last_update.log`.

If an update ever does fail with `WinError 32`, a `gemma` session is still running somewhere —
close every one and re-run.

### REPL commands

`/paste` · `/image <path> <prompt>` · `/clear` · `/model <tag>` · `/save` · `/resume [name]` ·
`/sessions` · `/memory [global]` · `/skills` · `/skill new <name>` · `/<skill-name>` · `/check` · `/decisions` · `/voice [auto]` · `/remote` · `/help` · `/exit`

### Pasting

Paste a multi-line prompt and it runs as **one** prompt — the REPL gathers the whole paste before
sending. Commands stay one per line, so a pasted `/doc-index` followed by `/check` runs both.

### Status line above the prompt

Before each `>` prompt the REPL prints one line: the full working folder, the model with its
context size and whether thinking is on, how full the context is (bar, %, tokens used / total) and
how fast the last reply was generated:

```
C:\work\proj  │  qwen3.8-uncensored (32K) · thinking off  │  ███░░░░░░░ 28% 9.2K/32K  │  5.0 tok/s
```

The token count is what Ollama reports for the last model call (prompt + reply, cached tokens
included). The bar turns yellow at 50% and red at 75%, where older turns start being summarized.
`status_line: false` hides it.

### Status bar

While the model works, a bar at the bottom shows the working folder, GPU %, VRAM used/total, CPU %
and the model. It goes away when the turn ends. On an 8 GB card it's how you see the CPU spill
happening in real time.

```yaml
status_line: true                                # off: no bar, tokens stream one by one
status_segments: [folder, gpu, vram, cpu, ctx, model] # pick and reorder
status_refresh: 0.5                              # seconds between samples
```

GPU numbers need `nvidia-smi`; without it the bar shows `GPU n/a`. While the bar is up, output
arrives line by line rather than token by token — a bottom-anchored bar can only render whole
lines above it. The bar is not shown with `--approve` (its y/N prompt needs the terminal).

### Live REPL (opt-in)

`gemma go --live` keeps the input live while the model answers:

- **Type-ahead queue** — start typing your next prompt while it's still responding; Enter queues it.
- **Esc** — stops the current response (queued prompts still run).
- **Alt+V** — pastes an image from the clipboard (snip with Win+Shift+S, then Alt+V).
- **Status line** — working folder plus live GPU / VRAM / CPU while it works (needs `nvidia-smi`).

It is experimental and can render awkwardly on some Windows consoles, which is why the plain
line-by-line reader is the default.

---

## Voice

Talk to it instead of typing. Needs a microphone; the first use offers to install the voice
packages (`pip install local-intelligence[voice]`: faster-whisper, sounddevice, webrtcvad) and
downloads a ~150 MB speech model. Speech recognition runs locally, on an NVIDIA GPU when CUDA 12
works and on the CPU otherwise.

**`/voice` — push to talk.** Hold Space and talk; the words appear live as you speak. Let go and
the text lands in an editable prompt: fix anything, Enter sends. On macOS/Linux you can also tap
Space to start and tap again to stop. Typing a letter or Enter instead gives a normal typed prompt
for that turn. Esc leaves voice mode.

**`/voice auto` — hands-free.** Just talk; a pause ends what you said, it's sent, and the answer
is read aloud. The first `/voice auto` offers **Kokoro**, a natural-sounding voice that runs on
this computer (about 120 MB); without it, the system voice is used (Windows SAPI, macOS `say`,
espeak on Linux). Code blocks,
tables and links are not read out — it says "the rest is on screen". Space or Esc skips the
reading; Esc while listening, or saying "stop voice mode", leaves. If a tool needs approval, it
says so out loud and waits for your y/N on screen.

```yaml
voice_stt_model: auto          # auto = small.en on GPU, base.en on CPU; or any faster-whisper name
voice_stt_device: auto         # auto | cuda | cpu
voice_language: en
voice_input_device: null       # microphone name or index; null = system default
voice_tts: auto                # auto (Kokoro if installed) | kokoro | system | sapi | say | espeak-ng
voice_tts_voice: null          # Kokoro: af_heart (default), af_bella, am_michael, bf_emma, bm_george...
                               # OS voice: "Microsoft Zira Desktop", "Samantha"
voice_tts_speed: 1.0           # Kokoro: 0.8 slower ... 1.3 faster
voice_tts_rate: null           # OS voice: Windows -10..10; macOS/Linux words per minute
voice_silence_ms: 800          # pause that ends an utterance in /voice auto
voice_vad_aggressiveness: 2    # 0-3; higher ignores more background noise
voice_max_spoken_chars: 600    # longer answers are cut at a sentence
```

Replies in `/voice auto` are spoken sentence by sentence as they're written, and each
utterance asks for a short spoken answer:

```yaml
voice_reply_style: "Spoken conversation: answer in one to three short sentences ..."   # "" = off
```

Voice mode uses the plain REPL (it isn't available under `--live`). `GEMMA_VOICE_DEBUG=1` writes
`.gemma/voice-debug.log` in the working folder.

---

## Long-term memory

gemma remembers facts across sessions with [mem0](https://github.com/mem0ai/mem0) (offered once at startup; or `pip install mem0ai ollama fastembed`).

- **Recall** happens before every question: the closest saved memories ride along with it. It uses a small embedding model (bge-small, about 70 MB) that runs inside gemma on the CPU, so it adds no noticeable delay and never makes Ollama swap models.
- **Saving** uses the chat model, which is slow on a big local model and pushes your conversation out of its cache. So it waits until you've been quiet for 2 minutes (`memory_idle_s`) or the session ends (Ctrl+C skips; the exchanges are saved next time).
- `/memories` lists them, `/memories forget N` deletes one, `/memories save` saves now. `memory_auto: off` turns it all off.
- Stored on this computer in gemma's config folder (`mem0/`). Set `memory_qdrant_url` to share one store between computers.

## Remote control from your phone

`/remote` continues the current session from your phone. gemma prints a link and a QR code; open
it on the phone (Add to Home Screen makes it feel like an app). Type, or hold 🎙 and talk; answers
stream in and are read aloud (🔊 toggles that). Tap 💬 for a hands-free conversation: just
talk, pause, hear the answer, talk again (tap 💬 again or say "stop conversation" to end). Everything still runs on the computer — the
phone is the keyboard, microphone and speaker. Enter or Esc in the terminal takes the session
back.

The page goes on your tailnet with `tailscale serve` (HTTPS, only your own devices), on port
8770 — needed for the phone's microphone. Without Tailscale it uses plain HTTP on the local
network, where the mic button is hidden but typing and the keyboard's dictation work.

```yaml
remote_port: 8771         # local port of the page
remote_https_port: 8770   # the tailnet HTTPS port
```

The link's key is stored in the config folder as `remote-key`; delete it to revoke saved links.

---

## What it can do

| Tool | Purpose |
|------|---------|
| `read_file` / `write_file` | Read files; write whole new plain-text files (fenced to allowed roots) |
| `read_document` | Read PDF, Word, Excel, PowerPoint, OpenDocument, RTF, EPUB, email, notebooks, CSV |
| `view_image` | Look at image files and at pictures inside documents |
| `write_spreadsheet` | Create a real Excel `.xlsx` (or `.csv`) from a table |
| `edit_file` | Change part of a file by exact string replacement (safe for edits) |
| `delete_file` | Delete to the OS trash / Recycle Bin (recoverable) |
| `shell` | Run **PowerShell** (Windows) or **bash** (Linux/macOS) commands |
| `glob` / `grep` / `list_directory` | Find files, search contents, browse folders |
| `web_search` / `web_fetch` | Search the web via a local SearXNG instance and read pages |
| `remember` | Persist a durable fact to project or global memory |
| `load_skill` | Pull in a saved procedure when the request matches it |
| `set_plan` / `complete_step` | Keep a checklist for multi-step tasks |
| vision | Attach an image and ask about it (Gemma is multimodal) |

---

## Reading documents

`read_document` extracts text from formats `read_file` cannot decode. Ask in plain language —
"summarise contract.pdf", "what's in the Q3 sheet of budget.xlsx" — and the agent picks the tool.

| Format | Notes |
|---|---|
| **PDF** | Per-page text. A scanned/image-only PDF is flagged as such, and its page images can be looked at with `view_image`. |
| **Word** `.docx` | Paragraphs, headings, tables. |
| **Excel** `.xlsx` `.xls` | Per sheet, as rows. Caps at 200 rows/sheet. |
| **PowerPoint** `.pptx` | Per slide, including tables and speaker notes. |
| **OpenDocument** `.odt` `.ods` `.odp` | Standard library only, no extra dependency. |
| **RTF, EPUB, `.eml`, `.ipynb`, CSV/TSV, HTML** | Supported. EPUB reads in spine order. |
| **Legacy** `.doc` `.ppt` | 97-2003 formats have no pure-Python reader. Converted automatically if LibreOffice is installed; otherwise re-save as `.docx`/`.pptx`. |

Two behaviours worth knowing:

- **Content beats the extension.** A `.docx` renamed to `.doc` is still read correctly — the file's
  magic bytes decide, and you get a note saying so.
- **Long documents page.** Output is capped (default 20,000 chars) and labelled by page/sheet/slide.
  The agent is told to fetch more with `offset` only if it actually needs it — this keeps a 400-page
  PDF from blowing the context window.

`.msg` (Outlook) is deliberately unsupported: the only maintained reader pulls in 20+ packages
including GPL-licensed ones. Export to `.eml` instead.

---

## Looking at images

The model can see. Ask about an image the way you would a document:

```
> list the tags circled in red in screens.docx and put them in a sheet
> what error is on screen in C:\shots\alarm.png
> read the handwritten notes in scan.pdf
```

`view_image` shows it image files (`.png .jpg .gif .bmp .webp .tif`) and the **pictures inside
documents** — Word, PowerPoint, Excel, OpenDocument, EPUB, PDF. `read_document` reads only text, but
it now says at the top of its output when a document also contains pictures, which is the model's cue
to look. A scanned PDF (no text at all) is flagged the same way: its pages are images, so it can be
read by looking.

**Large screenshots arrive as an overview plus four zoomed tiles.** Every image costs the model about
the same (~260 tokens), because its vision encoder shrinks each picture to a fixed size — so in a
full-HD screenshot, small text gets blurred. Measured: with 16 px tag names on a 1920x1080 screen, the
whole-frame view found every red-marked tag but misread digits in half of them (`PT-9079` for
`PT-9779`) — plausible, and wrong. As tiles it read all of them exactly. Anything wider or taller than
1280 px is tiled automatically; it costs about four times the tokens and a couple of seconds.

You can also attach an image yourself:

```
/image "C:\My Pictures\alarm screen.png" what does the red banner say     (quote paths with spaces)
/paste what is this                                                       (clipboard image)
```

`/check` looks at the same pictures the answer was based on, so it can verify image-based answers too.
Images are not kept in saved sessions — the text of what was seen is.

---

## Making spreadsheets

Ask for an Excel file and you get a real one:

```
> put the tags circled in red in screens.docx into an Excel sheet
> make a spreadsheet of the PDFs in this folder with their page counts
```

`write_spreadsheet` writes an `.xlsx` with openpyxl, which is already installed for reading
workbooks. Ask for CSV and it writes a `.csv` that opens cleanly in Excel, accents included.

- **Numbers are numbers**, so Excel can sum them. Codes with a leading zero, like `007`, stay text.
- **A cell starting with `=` is a formula.** It is calculated when the file is opened.
- **The header row is bold and frozen**, and columns are sized to fit.
- **Existing files are never edited in place.** openpyxl would drop their charts and pictures.
  Replacing a file takes `overwrite=true`, and the old copy is backed up to `.gemma/backups/` first.
- **A file open in Excel can't be replaced.** You're told to close it and try again.

`write_file` is for plain text. Pointed at a `.xlsx` it builds a real workbook rather than a corrupt
one; pointed at `.docx`, `.pptx` or `.pdf` it refuses and names the right tool.

---

## Memory — teach it things that stick

Two plain markdown files. **Both are yours to edit**; the agent also appends to them itself with
the `remember` tool.

| | File | Holds |
|---|---|---|
| **Project** | `GEMMA.md` in the project folder | Conventions, gotchas, who's who — anything specific to this codebase. Commit it. |
| **Global** | `%APPDATA%\gemma-cli\memory.md` | Facts about you and your machine that apply everywhere. |

```
/memory            # open the project GEMMA.md in your editor
/memory global     # open the global one
```

Both are loaded into the system prompt at every launch, so **edits apply on the next run**, not
mid-conversation. Keep them short — every line costs context on every single turn. A few dozen
lines of real conventions beats a hundred lines of history.

---

## Skills — teach it *how you do things*

A skill is a procedure saved as markdown and run with a slash command. The point: you work through
something fiddly once, save it, and next time it's one command.

```
/skill new deploy-api     # right after doing it — writes the procedure up from the conversation
/deploy-api               # next time
/deploy-api skip the smoke tests    # anything after the name is extra context for this run
/skills                   # what exists, and how often each gets used
```

Skills live in markdown files you can edit or hand-write:

```
<project>/skills/<name>.md          project skills — commit these
%APPDATA%\gemma-cli\skills\<name>.md   global skills — every project
```

A project skill shadows a global one with the same name.

```markdown
---
name: deploy-api
description: Deploy the API to staging and verify it
when: the user asks to deploy or ship the API
---
1. Run the test suite with the shell tool. Stop if anything fails.
2. Push to the staging remote.
3. Curl the health endpoint and confirm it returns 200.
```

`description` shows in the index and in `/skills`. `when` tells the model when a request should
trigger it — **write it as a trigger condition, not a summary**, or a small model will reach for
the skill constantly.

### How the model sees them

Only the **index** — names and one-line descriptions — goes into the system prompt. Twenty skills
cost a few hundred tokens; the full bodies would cost a third of the context window before you
typed anything. A skill body loads only when it actually runs.

The model can also pull a skill in itself via the `load_skill` tool when your request clearly
matches a `when` line. If your model over-triggers, turn that off — `/<name>` keeps working:

```yaml
allow_model_skills: false   # in config.yaml
```

### Per-file skills — one file per context

Some jobs don't fit in one context: "summarise every document in this folder" fills a 32K window
by the fourth PDF. A skill can declare that it runs **once per file**:

```markdown
---
name: doc-index
description: One line per document, then write INDEX.md
mode: per-file
glob: "*.pdf, *.docx, *.xlsx"
---
1. Read the file with read_document.
2. Reply with one line: what it is and the key facts (dates, totals, names).
3. In the final step, write all lines to INDEX.md as a table.
```

`/doc-index` then runs the procedure in a **fresh child context for each file** — thinking off,
a small tool budget, only its one-line result kept — and finishes with one normal turn over the
collected results:

```
> /doc-index
· doc-index: 3 file(s), each in its own context, thinking off
    ↳ read_document costs.xlsx
  ↳ [1/3] costs.xlsx: Expense sheet — sensor units $4,200, shipping $310
    ↳ read_document field_report.docx
  ↳ [2/3] field_report.docx: Q3 field report — north array down 6 days in August
  ...
🔧 write_file INDEX.md
Wrote INDEX.md with 3 entries.
```

The decision to split is yours (the frontmatter), never the model's. It stops at
`per_file_max_items` (12) and tells you when it did.

**Children are read-only.** They get no `write_file`, `edit_file`, `delete_file` or `shell` — enforced
by withholding the tools, not by asking. Writing (the index, the report) is the final step's job.
The first live run showed why: given a skill ending in "write everything to INDEX.md", child #1
wrote INDEX.md with its one line and child #2 would have overwritten it. A skill that genuinely
must write per file sets `child_writes: true` in its frontmatter.

Settings: `child_thinking`, `child_readonly`, `child_max_tool_iterations`, `child_result_chars`.

### Checking an answer

```
/check
```

Runs a second, thinking-free pass over the **last** turn only — the question, the tool results the
model actually received, and its answer — and reports claims the evidence doesn't support, steps it
skipped, numbers that don't match. About ten seconds. It never rewrites the answer; it tells you
what to doubt.

### Capturing a skill

`/skill new <name>` sends the current conversation back to the model and asks it to write up the
procedure, generalised — replacing this run's specific values with notes about what varies, and
keeping what went wrong and how you fixed it. It saves the file and opens it.

**Read what it wrote.** The model only saw the transcript; it will occasionally generalise the
wrong thing. It's plain markdown — fix it. The new skill is available on the next launch.

`/skill edit <name>` and `/skill delete <name>` do what they say (delete goes to the recycle bin).

Usage counts are recorded in `.gemma/skill_usage.json`, project-local and gitignored. `gemma skills`
prints the same report without starting a session.

**One caution:** a skill body is instructions the agent executes. Treat a skill file from someone
else the way you'd treat a shell script from someone else.

---

## Fast decisions — skip thinking when it isn't needed

Thinking is most of what a turn costs on a small GPU: on an 8 GB card a trivial prompt took
67 s with thinking and 10 s without. gemma can ask one quick question before each turn —
*does this need step-by-step reasoning?* — and skip thinking when the answer is a confident no.

The question is a **typed decision**: a fixed set of answers, returned as probabilities instead of
prose. By default gemma's own model answers it: the options become letters and Ollama reports how
likely each letter is, in about 0.7 s, on your machine.

```yaml
decide_thinking: shadow     # off | shadow | on
decide_threshold: 0.8       # how sure it must be before skipping thinking
```

- **shadow** asks and logs, and changes nothing. Run it for a while, then look:
  ```
  /decisions
  ```
  Each line shows the verdict, how sure it was, and how long the turn took.
- **on** turns thinking off for prompts it is confident are simple, and says so in a dim line.
  Anything unsure, or a decision that fails, keeps thinking on.

Measured on 20 labelled prompts, 10 simple and 10 that need reasoning:

| Backend | Correct | Time per decision |
|---|---|---|
| gemma4:12b, local | 20/20 | 0.7 s |
| Jev, TypeSafe's cloud | 20/20 | 0.4 s |

**Using Jev instead.** The decisions use TypeSafe's System One request format, so any server that
speaks it can answer — including their Jev model:

```yaml
decide_backend: systemone
decide_url: https://api.typesafe.ai
decide_api_key_env: TYPESAFE_API_KEY   # the key is read from this environment variable, never stored
```

With TypeSafe's cloud, **the text of your prompts leaves this machine** — gemma prints a warning the
first time it happens in a session. A self-hosted server speaking the same format stays local: point
`decide_url` at it.

---

## Sessions & safety

- **Sessions** — conversations autosave per folder; `gemma go --resume` picks up where you left off.
- **Recoverable by default** — edits back up the prior version to `.gemma/backups/`; deletes go to
  the Recycle Bin.
- **Approval mode** — `gemma go --approve writes` prompts y/N before any file change or shell command.

### Safety model

The agent runs with **your** user privileges — that's the point; it's your machine. Guard rails:

- **Writes** are restricted to `allowed_write_roots` (your home + temp + the launch folder).
- The **shell** tool blocks obviously destructive commands (drive formatting, registry-hive
  deletion, shutdown, `rm -rf /`). This is a guard rail, not a sandbox — review what you ask it to do.

---

## Configuration

- **Windows:** `%APPDATA%\gemma-cli\config.yaml`
- **Linux/macOS:** `~/.config/gemma-cli/config.yaml`

```yaml
model: gemma4:12b
num_ctx: 32768              # context window; raise if you have VRAM headroom
ollama_url: http://127.0.0.1:11434   # localhost is rewritten to this: on Windows it costs ~2 s per request
searxng_url: http://localhost:8899
keep_alive: 30m
max_tool_iterations: 25
thinking: true              # false = don't GENERATE reasoning (--no-thinking). Measured on an
                            # 8 GB RTX 2070: a trivial turn went from 67 s to 10 s. Slightly
                            # weaker on hard tasks; a big win for everything else.
show_thinking: true         # display it when it is generated
child_thinking: false       # per-file child runs: mechanical work, thinking off
child_max_tool_iterations: 10
child_result_chars: 2000
per_file_max_items: 12
allow_model_skills: true    # let the model load skills itself; /<name> works either way
allowed_write_roots:        # the agent may only write under these paths
  - C:\Users\you
  - C:\Users\you\AppData\Local\Temp
```

Any setting can be overridden by an environment variable (`GEMMA_MODEL`, `GEMMA_NUM_CTX`,
`GEMMA_OLLAMA_URL`, `GEMMA_SEARXNG_URL`, …) or a CLI flag.

**Borrowing a stronger GPU:** point `ollama_url` at another machine's Ollama and a weak laptop
runs the big model over the network.

---

## Web search

Search is powered by a local [SearXNG](https://github.com/searxng/searxng) container — no API keys,
no quotas. The installer sets it up when Docker is available. Without it every other tool still
works; search just reports that it's unavailable. To add it later: install Docker Desktop and
re-run the installer.

---

## How it works

`gemma` calls Ollama's `/api/chat` with function-calling tool definitions. When the model requests a
tool, the CLI executes it locally, feeds the result back, and loops until the model produces a final
answer — all on your hardware.
