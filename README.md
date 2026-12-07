# LOCAL-Intelligence

A CLI AI agent that runs **entirely on your machine**. No cloud, no API keys, no data leaving your computer.

It reads and writes your files, runs shell commands, reads PDFs and Office documents, searches the web, and looks at images.

---

## Before you start

- **Windows 10/11**, Linux, or macOS
- **~10 GB** free disk (for the model)
- A GPU helps. CPU-only works, just slower.

The installer handles everything else.

---

## Install

### Windows

```powershell
git clone https://github.com/jaysettle/LOCAL-Intelligence
cd LOCAL-Intelligence
powershell -ExecutionPolicy Bypass -File install.ps1
```

### Linux / macOS

```bash
git clone https://github.com/jaysettle/LOCAL-Intelligence
cd LOCAL-Intelligence
./install.sh
```

**No git?** Download the ZIP (**Code ▸ Download ZIP**), extract, then run the same install line inside the folder.

Takes 10-20 min on first run — most of it is the model download.

---

## Start it

```powershell
cd C:\any\project\folder
gemma go
```

That's it. It works in whatever folder you launch it from.

Type `/voice` to talk instead of type (hold Space), or `/voice auto` for a spoken back-and-forth —
see [Voice](docs/USAGE.md#voice). `/remote` continues the session from your phone.

---

## Update

From any folder, any terminal:

```
gemma update
```

That's the whole thing. It pulls the latest and reinstalls.

```
gemma update --check    # is there an update? install nothing
gemma update --full     # also re-check Ollama, the model and web search
```

---

## Installer flags

| PowerShell | bash | Does |
|---|---|---|
| `-Model gemma4:e4b` | `--model gemma4:e4b` | Edge model — fits an 8 GB GPU fully (bigger download, 9 GB) |
| `-SkipModel` | `--skip-model` | Don't download the model |
| `-SkipSearch` | `--skip-search` | Don't set up web search |
| `-SkipUpdate` | `--skip-update` | Don't `git pull` first |

---

## If it breaks

**`gemma` not found** → open a new terminal.

**Install fails, mentions `gemma.exe`** → close every running `gemma` session, then re-run.

**"Can't reach Ollama"** → start Ollama (the app, or `ollama serve`).

**Web search unavailable** → needs Docker Desktop running. Everything else still works without it.

---

## Next

- **[How to use it →](docs/USAGE.md)** — commands, config, tools, safety
- Config file lives at `%APPDATA%\gemma-cli\config.yaml` (Windows) or `~/.config/gemma-cli/config.yaml`

MIT licensed.

## Long-term memory

gemma remembers facts across sessions with [mem0](https://github.com/mem0ai/mem0) (offered once at startup; or `pip install mem0ai ollama fastembed`).

- **Recall** happens before every question: the closest saved memories ride along with it. It uses a small embedding model (bge-small, about 70 MB) that runs inside gemma on the CPU, so it adds no noticeable delay and never makes Ollama swap models.
- **Saving** uses the chat model, which is slow on a big local model and pushes your conversation out of its cache. So it waits until you've been quiet for 2 minutes (`memory_idle_s`) or the session ends (Ctrl+C skips; the exchanges are saved next time).
- `/memories` lists them, `/memories forget N` deletes one, `/memories save` saves now. `memory_auto: off` turns it all off.
- Stored on this computer in gemma's config folder (`mem0/`). Set `memory_qdrant_url` to share one store between computers.

## Other model servers (llama.cpp)

gemma talks to Ollama by default. To use a model served by llama.cpp's `llama-server` (or LM Studio, vLLM, anything OpenAI-compatible), point it there:

```
gemma --api openai --url http://127.0.0.1:8081 --model my-model
```

or put `api: openai` and `ollama_url: http://127.0.0.1:8081` in the config. Start llama-server with `--jinja` so tools work; the context size comes from the server's `-c`. The server can be on another computer (over Tailscale, say); a llama-server started with `-np 1` holds one conversation at a time, so two computers sharing it make it reread each conversation when they take turns.
