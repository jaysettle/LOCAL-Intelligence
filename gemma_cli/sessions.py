#!/usr/bin/env python3
"""
Session persistence: save/restore a conversation so `gemma go --resume` can pick
up where you left off. Sessions are stored per-project under .gemma/sessions/.

A session file is JSON: {created, updated, cwd, model, messages}. The system
prompt (messages[0]) is NOT stored — it is rebuilt fresh each launch so the date,
working directory, and memory are always current. Only user/assistant/tool turns
are persisted.
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple


def session_dir() -> Path:
    return Path.cwd() / ".gemma" / "sessions"


def new_session_path() -> Path:
    return session_dir() / f"{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"


def _without_images(messages: List[Dict]) -> List[Dict]:
    """Copies of the turns with images replaced by a note.

    view_image can put several base64 screenshots into one turn; saving them
    would rewrite megabytes of JSON after every turn, into a project folder that
    may well be synced. The session keeps the text of what was seen; the pictures
    can be looked at again.
    """
    out: List[Dict] = []
    for m in messages:
        if isinstance(m, dict) and m.get("images"):
            m = dict(m)
            n = len(m.pop("images") or [])
            note = f"[{n} image(s) were attached here; images are not kept in saved sessions]"
            m["content"] = f"{m.get('content') or ''}\n{note}".strip()
        out.append(m)
    return out


def save_session(path: Path, messages: List[Dict], model: str) -> None:
    """Persist a conversation (excluding the system prompt at index 0)."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        body = messages[1:] if messages and messages[0].get("role") == "system" else list(messages)
        body = _without_images(body)
        created = _read_created(path)
        data = {
            "created": created,
            "updated": datetime.now().isoformat(timespec="seconds"),
            "cwd": str(Path.cwd()),
            "model": model,
            "messages": body,
        }
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass  # persistence is best-effort; never crash the session over it


def _read_created(path: Path) -> str:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8")).get("created", "")
        except Exception:
            pass
    return datetime.now().isoformat(timespec="seconds")


def list_sessions() -> List[Tuple[Path, Dict]]:
    """Return (path, metadata) for saved sessions in this project, newest first."""
    d = session_dir()
    if not d.is_dir():
        return []
    out = []
    for p in d.glob("*.json"):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            data = {}
        out.append((p, data))
    out.sort(key=lambda t: t[1].get("updated", ""), reverse=True)
    return out


def latest_session() -> Optional[Path]:
    sessions = list_sessions()
    return sessions[0][0] if sessions else None


def load_session(path: Path) -> List[Dict]:
    """Return the stored message turns (without the system prompt)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        msgs = data.get("messages", [])
        return msgs if isinstance(msgs, list) else []
    except Exception:
        return []


def summarize(path: Path, meta: Dict) -> str:
    """A one-line description for the /sessions list."""
    msgs = meta.get("messages", [])
    first_user = next((m.get("content", "") for m in msgs if m.get("role") == "user"), "")
    preview = (first_user[:50] + "…") if len(first_user) > 50 else first_user
    updated = meta.get("updated", "?")
    return f"{path.name}  [{updated}]  {len(msgs)} msgs  {preview!r}"


# --- a stopped task, and picking it back up (--cont) ---------------------------

STOPPED = "(stopped by the user before finishing)"
CONTINUE_PROMPT = ("Continue where you left off: finish what I asked for before you were stopped. "
                   "Don't redo steps that already finished; check their results above.")


def mark_stopped(messages: List[Dict], partial: str = "") -> None:
    """Close an interrupted turn so the transcript stays valid and says so.

    Tool calls the stop cut off get a "not run" result (OpenAI-style servers
    reject a call without one), and the turn ends with an assistant message
    holding whatever answer had streamed so far plus STOPPED."""
    if not messages or messages[-1].get("role") == "system":
        return
    # tool calls in the last assistant message that never got a result
    for i in range(len(messages) - 1, -1, -1):
        m = messages[i]
        if m.get("role") == "assistant":
            if m.get("tool_calls"):
                answered = sum(1 for x in messages[i + 1:] if x.get("role") == "tool")
                for tc in m["tool_calls"][answered:]:
                    messages.append({"role": "tool", "tool_name": (tc.get("function") or {}).get("name", ""),
                                     "content": "(not run: stopped by the user)"})
            break
        if m.get("role") == "user":
            break
    last = messages[-1]
    partial = (partial or "").strip()
    if last.get("role") == "assistant" and not last.get("tool_calls"):
        text = (last.get("content") or "").strip() or partial
        if not text.endswith(STOPPED):
            last["content"] = f"{text}\n\n{STOPPED}" if text else STOPPED
        return
    messages.append({"role": "assistant", "content": f"{partial}\n\n{STOPPED}" if partial else STOPPED})


def was_stopped(messages: List[Dict]) -> bool:
    """Did the conversation end on a turn the user stopped?"""
    if not messages:
        return False
    last = messages[-1]
    return last.get("role") == "assistant" and (last.get("content") or "").rstrip().endswith(STOPPED)
