"""Long-term memory across sessions, with mem0.

Two halves with very different costs:

- Recall, before every question: the question is embedded with a small model
  (bge-small, ~70 MB) that runs inside gemma on the CPU, and the closest saved
  memories are added to the message. A few milliseconds; Ollama isn't involved.
  (It used to run in Ollama, and on a Mac near its memory limit loading it made
  Ollama unload the chat model, which then had to reread the whole conversation.)
- Saving: mem0 asks the chat model to pull lasting facts out of the exchanges.
  On a big local model that is a minute or more of work, and it pushes your
  conversation out of the model's cache, so it is held back until you've been
  quiet for `memory_idle_s` (2 minutes) or the session ends. Exchanges waiting
  to be saved sit in a small file, so a skipped save happens next time.

Memories are stored on this computer (an embedded Qdrant folder in gemma's
config folder), or in a shared Qdrant server when `memory_qdrant_url` is set.
mem0's anonymous usage reporting is switched off.
"""

import importlib.util
import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import config_dir

MARK = "\n\n(Things you remember from earlier sessions"
USER = "default"
REQUIREMENTS = ["mem0ai>=2.2", "ollama", "fastembed"]
DEFAULT_EMBED = "BAAI/bge-small-en-v1.5"
_EMBED_DIMS = {"nomic-embed-text": 768, "mxbai-embed-large": 1024, "all-minilm": 384,
               "BAAI/bge-small-en-v1.5": 384, "BAAI/bge-base-en-v1.5": 768}
_OLD_COLLECTION = "gemma"        # 0.16.0: nomic-embed-text through Ollama


def installed() -> bool:
    return all(importlib.util.find_spec(m) is not None for m in ("mem0", "ollama", "fastembed"))


def enabled(cfg) -> bool:
    mode = str(cfg.get("memory_auto", "auto")).lower()
    return mode not in ("off", "false", "no", "0") and installed()


def store_dir() -> Path:
    return config_dir() / "mem0"


def strip_marks(text: str) -> str:
    """The user's own words: no recalled memories, no spoken-reply style note."""
    from .remote import SPOKEN_STYLE_MARK
    for mark in (MARK, SPOKEN_STYLE_MARK):
        if mark in text:
            text = text.split(mark, 1)[0]
    return text


class Recall:
    def __init__(self, cfg: Dict[str, Any]):
        self.cfg = cfg
        self._mem = None
        self._failed: Optional[str] = None
        self._lock = threading.Lock()          # one mem0 call at a time
        self.busy = False                     # a turn is running
        self.last_activity = time.monotonic()
        self.saving = False
        self.notices: List[str] = []          # shown by the REPL between turns
        self.pending_path = store_dir() / "pending.jsonl"
        self._saver: Optional[threading.Thread] = None

    # --- mem0 ----------------------------------------------------------------
    def _memory(self):
        if self._mem is not None or self._failed:
            return self._mem
        os.environ["MEM0_TELEMETRY"] = "False"     # before mem0 is imported
        import logging
        for name in ("mem0", "qdrant_client", "httpx"):    # optional-extra warnings, request logs
            logging.getLogger(name).setLevel(logging.ERROR)
        try:
            from mem0 import Memory
            url = str(self.cfg.get("ollama_url", "http://localhost:11434")).rstrip("/")
            embed = str(self.cfg.get("memory_embed_model") or DEFAULT_EMBED)
            in_ollama = str(self.cfg.get("memory_embedder", "fastembed")).lower() == "ollama"
            dims = _EMBED_DIMS.get(embed if "/" in embed else embed.split(":")[0], 768)
            if in_ollama:
                self._ensure_embedder(url, embed)
                embedder = {"provider": "ollama", "config": {
                    "model": embed, "ollama_base_url": url, "embedding_dims": dims}}
            else:
                os.environ.setdefault("FASTEMBED_CACHE_PATH", str(store_dir() / "embed-model"))
                os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")   # one-time download
                logging.getLogger("huggingface_hub").setLevel(logging.ERROR)
                embedder = {"provider": "fastembed", "config": {"model": embed, "embedding_dims": dims}}
            collection = "gemma-" + embed.split("/")[-1].split(":")[0].replace(".", "-")
            vs: Dict[str, Any] = {"collection_name": collection, "embedding_model_dims": dims}
            shared = self.cfg.get("memory_qdrant_url")
            if shared:
                vs["url"] = str(shared)
            else:
                store_dir().mkdir(parents=True, exist_ok=True)
                vs.update(path=str(store_dir() / "qdrant"), on_disk=True)
            from . import backend
            llm_model = self.cfg.get("memory_model") or self.cfg.get("model")
            openai_api = backend.is_openai(self.cfg)
            if openai_api:      # llama-server & co.: mem0's OpenAI client, pointed here
                llm = {"provider": "openai", "config": {
                    "model": llm_model, "openai_base_url": url + "/v1", "api_key": "not-needed",
                    "temperature": 0.1, "max_tokens": 1500}}
            else:
                llm = {"provider": "ollama", "config": {
                    "model": llm_model, "ollama_base_url": url, "temperature": 0.1, "max_tokens": 1500}}
            m = Memory.from_config({
                "llm": llm,
                "embedder": embedder,
                "vector_store": {"provider": "qdrant", "config": vs},
                "history_db_path": str(store_dir() / "history.db"),
            })
            if not openai_api:
                chat = m.llm.client.chat
                num_ctx = int(self.cfg.get("num_ctx", 32768) or 32768)
                keep_alive = self.cfg.get("keep_alive", "30m")

                def chat_same_ctx(**kw):
                    # Same context size as gemma's own calls (else Ollama reloads the
                    # model), and no thinking: fact extraction doesn't need it.
                    kw["think"] = False
                    kw.setdefault("options", {})["num_ctx"] = num_ctx
                    kw.setdefault("keep_alive", keep_alive)
                    return chat(**kw)

                m.llm.client.chat = chat_same_ctx
            self._mem = m
            self._carry_over(m, collection)
        except Exception as e:
            msg = str(e)
            if "already accessed" in msg or "locked" in msg.lower():
                msg = "another gemma session on this computer has the memory open"
            self._failed = msg
            self.notices.append(f"long-term memory is off for this session ({msg[:160]})")
        return self._mem

    def _carry_over(self, m, collection: str) -> None:
        """Memories saved under another embedding model are re-embedded into this
        one once (word for word: no model call), and the old collection dropped."""
        try:
            client = m.vector_store.client
            names = {c.name for c in client.get_collections().collections}
            if _OLD_COLLECTION not in names or _OLD_COLLECTION == collection:
                return
            points, _ = client.scroll(_OLD_COLLECTION, limit=1000, with_payload=True)
            for pt in points:
                text = (pt.payload or {}).get("data")
                if text:
                    m.add(text, user_id=(pt.payload or {}).get("user_id") or USER, infer=False)
            client.delete_collection(_OLD_COLLECTION)
        except Exception as e:
            self.notices.append(f"couldn't carry over older memories ({str(e)[:120]})")

    def _ensure_embedder(self, url: str, model: str) -> None:
        """Pull the small embedding model into Ollama the first time."""
        import requests
        try:
            tags = requests.get(f"{url}/api/tags", timeout=10).json().get("models", [])
            names = {t.get("name", "") for t in tags}
            if model in names or f"{model}:latest" in names:
                return
            self.notices.append(f"downloading {model} for memory search (about 0.3 GB, once)…")
            r = requests.post(f"{url}/api/pull", json={"model": model, "stream": False}, timeout=1800)
            r.raise_for_status()
        except Exception as e:
            raise RuntimeError(f"couldn't get {model} from Ollama: {e}")

    # --- recall --------------------------------------------------------------
    def search(self, text: str) -> List[str]:
        text = strip_marks(text).strip()
        if len(text) < 3:
            return []
        m = self._memory()
        if m is None:
            return []
        k = int(self.cfg.get("memory_recall_k", 5) or 5)
        floor = float(self.cfg.get("memory_min_score", 0.3) or 0.0)
        try:
            with self._lock:
                res = m.search(text, filters={"user_id": USER}, limit=k)
        except Exception:
            return []
        hits = res.get("results", res) if isinstance(res, dict) else res
        return [h["memory"] for h in hits or [] if h.get("memory") and (h.get("score") or 0) >= floor]

    def with_memories(self, user_text: str) -> str:
        hits = self.search(user_text)
        if not hits:
            return user_text
        lines = "\n".join(f"- {h}" for h in hits)
        return (f"{user_text}{MARK} that may or may not be relevant; use them only if they help:\n"
                f"{lines})")

    # --- saving --------------------------------------------------------------
    def begin_turn(self) -> None:
        self.busy = True
        self.last_activity = time.monotonic()

    def end_turn(self, user_text: str, reply: str) -> None:
        self.busy = False
        self.last_activity = time.monotonic()
        user_text = strip_marks(user_text).strip()
        if user_text and reply.strip():
            self._append_pending([{"role": "user", "content": user_text},
                                  {"role": "assistant", "content": reply.strip()[:4000]}])
        self.start_saver()

    def _append_pending(self, msgs: List[Dict[str, str]]) -> None:
        try:
            self.pending_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.pending_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(msgs) + "\n")
        except OSError:
            pass

    def pending(self) -> List[List[Dict[str, str]]]:
        try:
            lines = self.pending_path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        out = []
        for ln in lines:
            try:
                out.append(json.loads(ln))
            except ValueError:
                pass
        return out

    def save_pending(self) -> int:
        """Hand the waiting exchanges to mem0. Returns how many were saved."""
        batch = self.pending()
        if not batch:
            return 0
        m = self._memory()
        if m is None:
            return 0
        msgs = [x for pair in batch for x in pair][-40:]
        self.saving = True
        try:
            with self._lock:
                m.add(msgs, user_id=USER)
        except Exception as e:
            self.notices.append(f"couldn't save memories this time ({str(e)[:120]}); will retry")
            return 0
        finally:
            self.saving = False
        # Only drop what was saved; anything added meanwhile stays queued.
        rest = self.pending()[len(batch):]
        try:
            self.pending_path.write_text("".join(json.dumps(p) + "\n" for p in rest), encoding="utf-8")
        except OSError:
            pass
        return len(batch)

    def start_saver(self) -> None:
        if self._saver is None or not self._saver.is_alive():
            self._saver = threading.Thread(target=self._idle_loop, daemon=True, name="gemma-memory")
            self._saver.start()

    def _idle_loop(self) -> None:
        idle = float(self.cfg.get("memory_idle_s", 120) or 120)
        while True:
            time.sleep(5)
            if self.busy or self.saving or not self.pending():
                if not self.pending():
                    return
                continue
            if time.monotonic() - self.last_activity >= idle:
                self.save_pending()

    # --- browsing ------------------------------------------------------------
    def all(self) -> List[Dict[str, Any]]:
        m = self._memory()
        if m is None:
            return []
        with self._lock:
            res = m.get_all(filters={"user_id": USER}, limit=500)
        return res.get("results", res) if isinstance(res, dict) else res

    def close(self) -> None:
        """Close the embedded store cleanly (else it complains at interpreter exit)."""
        m, self._mem = self._mem, None
        try:
            if m is not None:
                m.vector_store.client.close()
        except Exception:
            pass

    def forget(self, memory_id: str) -> None:
        m = self._memory()
        if m is not None:
            with self._lock:
                m.delete(memory_id)


_INSTANCE: Optional[Recall] = None


def get(cfg) -> Optional[Recall]:
    """The session's memory, or None when it's off or mem0 isn't installed."""
    global _INSTANCE
    if not enabled(cfg):
        return None
    if _INSTANCE is None:
        _INSTANCE = Recall(cfg)
    return _INSTANCE


def flush_at_exit(console) -> None:
    """Save what's waiting before the session closes; Ctrl+C skips (kept for next time)."""
    r = _INSTANCE
    if r is None:
        return
    if not r.pending():
        r.close()
        return
    try:
        with console.status("[dim]saving memories from this session… (Ctrl+C to skip; "
                            "they'll be saved next time)[/dim]"):
            n = r.save_pending()
        if n:
            console.print(f"[dim]saved memories from {n} exchange(s)[/dim]")
    except KeyboardInterrupt:
        console.print("[dim]skipped; they'll be saved next session[/dim]")
    finally:
        r.close()


def offer_install(console) -> None:
    """Once: offer to install mem0 (long-term memory)."""
    from .voice import deps
    marker = config_dir() / ".memory-declined"
    if installed() or marker.exists() or not getattr(console, "is_terminal", False):
        return
    console.print("[yellow]Long-term memory is available:[/yellow] gemma can remember facts across "
                  "sessions (mem0). [dim]It saves during pauses, so replies stay fast.[/dim]")
    try:
        ans = console.input("Install it? [Y/n] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return
    if ans in ("", "y", "yes"):
        if not deps.install(REQUIREMENTS):
            console.print("[red]install failed;[/red] [dim]memory stays off[/dim]")
    else:
        try:
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.touch()
        except OSError:
            pass
        console.print("[dim]OK. Later: pip install mem0ai ollama fastembed, or set memory_auto: off to stop asking.[/dim]")
