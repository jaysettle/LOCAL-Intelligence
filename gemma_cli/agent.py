#!/usr/bin/env python3
"""
Agentic loop over Ollama /api/chat with native function calling.

run_turn() is a generator that yields typed events so the renderer can display
streaming text, thinking, and tool activity however it likes:

    ("think",        str)   incremental reasoning tokens
    ("text",         str)   incremental assistant answer tokens
    ("tool_start",   dict)  {"name","args"} — a tool is about to run
    ("tool_result",  dict)  {"name","args","result"} — tool finished
    ("notice",       str)   a dim status line (compaction, loop warnings)
    ("error",        str)   fatal error message
    ("done",         None)  turn complete

The conversation `messages` list is mutated in place so callers keep history
across turns. Images the user attaches ride on their user message; images a
tool returns (view_image) ride on that tool's message - Ollama honours both.

Small-model reliability harness (context compaction, malformed tool-call rescue,
loop detection, empty-turn nudge) is inspired by patterns in the MIT-licensed
lutelute/local-cli project.
"""

import json
import time
from typing import Any, Dict, Iterator, List, Optional, Tuple

import requests

from .tools import OLLAMA_TOOLS, execute_tool
from .tools.image_tools import encode_user_images

Event = Tuple[str, Any]

_CHARS_PER_TOKEN = 4  # rough heuristic for the compaction budget

# Tools that change the machine. ONE list, used for both the --approve gate in
# run_turn and the tool list of read-only child runs: two copies drift, and a
# new writing tool added to only one would slip past approval mode or past the
# read-only children (observed: a child writing INDEX.md before this guard).
MUTATING_TOOLS = frozenset({"write_file", "write_spreadsheet", "edit_file", "delete_file", "shell"})


class AgentError(Exception):
    pass


def encode_images(paths: Optional[List[str]]) -> List[str]:
    """Base64 images for the model from files the user attached (normalised,
    and tiled when large - see image_tools)."""
    return encode_user_images(paths)[0]


# What the last model call reported, for the status line: how full the context
# is (prompt + reply tokens, cached ones included) and generation speed.
USAGE: Dict[str, Any] = {"ctx_tokens": None, "tok_per_s": None}


def _record_usage(chunk: Dict) -> None:
    try:
        prompt = int(chunk.get("prompt_eval_count") or 0)
        out = int(chunk.get("eval_count") or 0)
        if prompt or out:
            USAGE["ctx_tokens"] = prompt + out
        dur = int(chunk.get("eval_duration") or 0)
        if out > 1 and dur > 0:
            USAGE["tok_per_s"] = out / (dur / 1e9)
    except (TypeError, ValueError):
        pass


def _parse_args(raw) -> Dict:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {"_raw": raw}
    return {}


def _chat_once(cfg: Dict[str, Any], messages: List[Dict], model: str, on_token=None) -> str:
    """A single completion, returned whole (compaction summaries, skill capture).

    This streams even though the caller wants one string. With `stream: false`
    Ollama sends nothing at all until generation finishes, so requests' read
    timeout has to cover the entire generation — and on hardware where the model
    spills to CPU that blows past any sane timeout and the whole result is lost.
    Streaming makes the timeout mean what it should: the gap between chunks.

    `on_token` receives text as it arrives, so a caller can show progress.
    """
    url = f"{cfg['ollama_url'].rstrip('/')}/api/chat"
    payload = {
        "model": model,
        "messages": messages,
        "stream": True,
        "keep_alive": cfg.get("keep_alive", "30m"),
        "options": {"num_ctx": int(cfg.get("num_ctx", 32768))},
    }
    if not cfg.get("thinking", True):
        payload["think"] = False
    resp = requests.post(url, json=payload, stream=True, timeout=int(cfg.get("timeout", 600)))
    resp.raise_for_status()

    parts: List[str] = []
    for line in resp.iter_lines():
        if not line:
            continue
        try:
            chunk = json.loads(line)
        except json.JSONDecodeError:
            continue
        piece = (chunk.get("message") or {}).get("content")
        if piece:
            parts.append(piece)
            if on_token is not None:
                try:
                    on_token(piece)
                except Exception:
                    pass
        if chunk.get("done"):
            break
    return "".join(parts)


def warm_up(cfg: Dict[str, Any], messages: List[Dict]) -> Optional["threading.Thread"]:
    """Have Ollama read the system prompt and tool list now, in the background.

    The first turn of a session otherwise pays for it: ~4,000 tokens is ~90 s on
    a 27B model on a laptop, before a single word of the answer. The request is
    the one run_turn will send (same model, tools, context size, thinking flag)
    minus the user's message, so Ollama's prompt cache then holds that prefix and
    the real turn starts at once. Generates one token; errors are ignored.
    """
    import threading

    if not messages or messages[0].get("role") != "system" or not cfg.get("ollama_url") or not cfg.get("model"):
        return None
    payload = {
        "model": cfg["model"],
        # Qwen's template refuses a conversation with no user message. Anything
        # after the system prompt is irrelevant: only the shared prefix is reused.
        "messages": [messages[0], {"role": "user", "content": "."}],
        "tools": OLLAMA_TOOLS,
        "stream": False,
        "keep_alive": cfg.get("keep_alive", "30m"),
        "options": {"num_ctx": int(cfg.get("num_ctx", 32768)), "num_predict": 1},
    }
    if not cfg.get("thinking", True):
        payload["think"] = False
    url = f"{cfg['ollama_url'].rstrip('/')}/api/chat"

    def run():
        try:
            requests.post(url, json=payload, timeout=int(cfg.get("timeout", 600)))
        except Exception:
            pass

    t = threading.Thread(target=run, daemon=True, name="gemma-warm-up")
    t.start()
    return t


def _maybe_compact(cfg: Dict[str, Any], messages: List[Dict]) -> Optional[str]:
    """Summarize old turns when the transcript nears the context budget.

    Cuts at the last user-message boundary so a tool message is never orphaned
    from its assistant tool_calls. Returns a notice string if it compacted.
    """
    num_ctx = int(cfg.get("num_ctx", 32768))
    ratio = float(cfg.get("compact_at_ratio", 0.75))
    budget_chars = num_ctx * _CHARS_PER_TOKEN * ratio

    total = sum(len(str(m.get("content", ""))) for m in messages)
    if total < budget_chars or len(messages) < 8:
        return None

    last_user = max((i for i, m in enumerate(messages) if m.get("role") == "user"), default=None)
    if last_user is None or last_user <= 1:
        return None
    middle = messages[1:last_user]
    if len(middle) < 4:
        return None

    convo = "\n".join(f"{m.get('role')}: {m.get('content', '')}" for m in middle if m.get("content"))
    prompt = (
        "Summarize this earlier part of a conversation in 5-8 concise bullet points. "
        "Preserve decisions made, file paths touched, and any facts needed to continue:\n\n" + convo
    )
    model = cfg.get("fast_model") or cfg["model"]
    try:
        summary = _chat_once(cfg, [{"role": "user", "content": prompt}], model)
    except Exception:
        return None  # compaction is best-effort; keep going uncompacted
    if not summary.strip():
        return None

    messages[:] = (
        [messages[0], {"role": "system", "content": "[Summary of earlier conversation]\n" + summary}]
        + messages[last_user:]
    )
    return f"compacted {len(middle)} earlier messages to fit the context window"


_REMOTE_WARNED: set = set()


def run_turn(
    cfg: Dict[str, Any],
    messages: List[Dict],
    user_text: str,
    image_paths: Optional[List[str]] = None,
    approver=None,
    cancel=None,
    *,
    tools: Optional[List[Dict]] = None,
    max_iters: Optional[int] = None,
    think: Optional[bool] = None,
) -> Iterator[Event]:
    """One user turn. Top-level turns get long-term memory (recall.py): the
    closest saved memories ride along with the question, and the exchange is
    queued to be saved during the next pause."""
    top_level = tools is None and think is None and max_iters is None
    rc = None
    if top_level and user_text:
        try:
            from . import recall
            rc = recall.get(cfg)
        except Exception:
            rc = None
    if rc is None:
        yield from _run_turn_top(cfg, messages, user_text, image_paths, approver, cancel,
                                 tools=tools, max_iters=max_iters, think=think)
        return
    asked = user_text
    rc.begin_turn()
    reply = ""
    try:
        user_text = rc.with_memories(user_text)
        for ev in _run_turn_top(cfg, messages, user_text, image_paths, approver, cancel):
            if ev[0] == "text":
                reply += str(ev[1])
            yield ev
    finally:
        rc.end_turn(asked, reply)


def _run_turn_top(
    cfg: Dict[str, Any],
    messages: List[Dict],
    user_text: str,
    image_paths: Optional[List[str]] = None,
    approver=None,
    cancel=None,
    *,
    tools: Optional[List[Dict]] = None,
    max_iters: Optional[int] = None,
    think: Optional[bool] = None,
) -> Iterator[Event]:
    """Run one user turn (see _run_turn), with the thinking decision in front.

    decide_thinking: off | shadow | on. In shadow mode a fast typed decision
    ("does this need step-by-step reasoning?") is asked and logged to
    .gemma/decisions.jsonl with the turn's duration, and nothing else changes.
    In on mode a confident "simple" sends the turn with thinking off - measured,
    thinking is ~85% of a trivial turn on an 8 GB card. Only top-level turns
    are checked: callers passing tools/think/max_iters (child runs) chose already.
    """
    mode = str(cfg.get("decide_thinking") or "off").lower()
    top_level = tools is None and think is None and max_iters is None
    if mode not in ("shadow", "on") or not top_level or not cfg.get("thinking", True) or not user_text:
        yield from _run_turn(cfg, messages, user_text, image_paths, approver, cancel,
                             tools=tools, max_iters=max_iters, think=think)
        return

    from . import decide as dm

    if dm.is_remote(cfg):
        host = str(cfg.get("decide_url"))
        if host not in _REMOTE_WARNED:
            _REMOTE_WARNED.add(host)
            yield ("notice", f"decisions are sent to {host} - the text of your prompts leaves this machine")
    d = dm.thinking_check(cfg, user_text)
    a = d.answers.get("effort")
    skip = mode == "on" and dm.skip_thinking(cfg, d)
    if skip:
        yield ("notice", f"thinking off for this turn: simple request "
                         f"({(a.confidence or 0):.0%} sure, decided in {d.seconds:.1f}s)")
    elif a is not None and a.error:
        yield ("notice", f"thinking decision unavailable ({a.error}) - thinking stays on")
    start = time.perf_counter()
    finished = False
    try:
        for event in _run_turn(cfg, messages, user_text, image_paths, approver, cancel,
                               think=False if skip else None):
            if event[0] == "done":
                finished = True
            yield event
    finally:
        dm.log_decision({
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "point": "thinking",
            "mode": mode,
            "backend": d.backend,
            "model": d.model,
            "prompt": user_text[:200],
            "answer": a.value if a else None,
            "confidence": a.confidence if a else None,
            "probabilities": a.probabilities if a else {},
            "error": a.error if a else "no answer",
            "decide_seconds": d.seconds,
            "thinking_used": not skip,
            "turn_seconds": round(time.perf_counter() - start, 1),
            "finished": finished,
        })


def _run_turn(
    cfg: Dict[str, Any],
    messages: List[Dict],
    user_text: str,
    image_paths: Optional[List[str]] = None,
    approver=None,
    cancel=None,
    *,
    tools: Optional[List[Dict]] = None,
    max_iters: Optional[int] = None,
    think: Optional[bool] = None,
) -> Iterator[Event]:
    """Run one user turn to completion (through any number of tool calls).

    tools / max_iters / think override the defaults for one call. Child runs
    (see run_child) use them to give a subtask a narrower tool set, a smaller
    iteration budget, and thinking off.

    approver: optional callable (name, args) -> bool. When set, MUTATING_TOOLS
    (file writes, spreadsheets, edits, deletes, shell) are gated on its approval.
    cancel: optional threading.Event. When set mid-turn, the current response is
    stopped cooperatively (the HTTP stream is closed) and the turn ends.
    """
    def _cancelled() -> bool:
        return cancel is not None and cancel.is_set()
    user_msg: Dict[str, Any] = {"role": "user", "content": user_text}
    images, image_note = encode_user_images(image_paths)
    if image_note:
        # Tell the model what it is looking at (a screenshot in tiles), or that an
        # attachment failed - otherwise it describes an image it never received.
        user_msg["content"] = f"{user_text}\n\n{image_note}" if user_text else image_note
    if images:
        user_msg["images"] = images
    messages.append(user_msg)

    notice = _maybe_compact(cfg, messages)
    if notice:
        yield ("notice", notice)

    url = f"{cfg['ollama_url'].rstrip('/')}/api/chat"
    max_iters = int(max_iters if max_iters is not None else cfg.get("max_tool_iterations", 25))
    tools = OLLAMA_TOOLS if tools is None else tools
    # Only ever SEND the field when disabling: models without a thinking mode
    # reject it, and the default must keep working for them.
    think_on = cfg.get("thinking", True) if think is None else bool(think)
    mutating = MUTATING_TOOLS

    recent_sigs: List[str] = []  # for loop detection
    empty_nudges = 0
    loop_nudges = 0
    max_loop_nudges = int(cfg.get("max_loop_nudges", 2))

    for _iteration in range(max_iters):
        payload = {
            "model": cfg["model"],
            "messages": messages,
            "tools": tools,
            "stream": True,
            "keep_alive": cfg.get("keep_alive", "30m"),
            "options": {"num_ctx": int(cfg.get("num_ctx", 32768))},
        }
        if not think_on:
            payload["think"] = False

        content_acc = ""
        tool_calls: List[Dict] = []

        try:
            resp = requests.post(url, json=payload, stream=True, timeout=int(cfg.get("timeout", 600)))
            resp.raise_for_status()
        except requests.exceptions.ConnectionError:
            yield ("error", f"Cannot reach Ollama at {cfg['ollama_url']}. Is it running? (Try: ollama serve)")
            return
        except Exception as e:
            yield ("error", f"Ollama request failed: {e}")
            return

        try:
            for line in resp.iter_lines():
                if _cancelled():
                    try:
                        resp.close()
                    except Exception:
                        pass
                    messages.append({"role": "assistant", "content": content_acc})
                    yield ("notice", "stopped")
                    yield ("done", None)
                    return
                if not line:
                    continue
                try:
                    chunk = json.loads(line)
                except json.JSONDecodeError:
                    continue

                msg = chunk.get("message") or {}

                thinking = msg.get("thinking")
                if thinking:
                    yield ("think", thinking)

                content = msg.get("content")
                if content:
                    content_acc += content
                    yield ("text", content)

                for tc in msg.get("tool_calls") or []:
                    fn = tc.get("function") or {}
                    tool_calls.append({"name": fn.get("name", ""), "args": _parse_args(fn.get("arguments"))})

                if chunk.get("done"):
                    _record_usage(chunk)
                    break
        except Exception as e:
            yield ("error", f"Stream interrupted: {e}")
            return

        if not tool_calls:
            # Empty turn (no answer, no tools): nudge once before giving up.
            if not content_acc.strip() and empty_nudges < 1:
                empty_nudges += 1
                messages.append({"role": "assistant", "content": ""})
                messages.append({
                    "role": "user",
                    "content": "You returned nothing. Either call a tool to make progress or give your final answer now.",
                })
                continue
            if not content_acc.strip():
                # Still nothing after the nudge. Say so: a silent end looks like a
                # hang or a crash (observed while testing a new tool).
                yield ("notice", "the model returned an empty reply - try rephrasing the request")
            messages.append({"role": "assistant", "content": content_acc})
            yield ("done", None)
            return

        # Record the assistant turn (with its tool calls) so the model sees its own actions.
        messages.append({
            "role": "assistant",
            "content": content_acc,
            "tool_calls": [{"function": {"name": t["name"], "arguments": t["args"]}} for t in tool_calls],
        })

        for idx, t in enumerate(tool_calls):
            if _cancelled():
                yield ("notice", "stopped")
                yield ("done", None)
                return
            name, args = t["name"], t["args"]

            # Rescue malformed tool-call arguments (bad JSON) instead of executing garbage.
            if isinstance(args, dict) and "_raw" in args:
                yield ("tool_start", {"name": name, "args": args})
                result = (
                    "Error: your tool arguments were not valid JSON. Re-issue the call with a "
                    "proper JSON object for the arguments."
                )
                yield ("tool_result", {"name": name, "args": args, "result": result})
                messages.append({"role": "tool", "tool_name": name, "content": result})
                continue

            # Loop detection: same call+args repeated too many times.
            sig = name + "|" + json.dumps(args, sort_keys=True, ensure_ascii=False)
            recent_sigs.append(sig)
            if recent_sigs.count(sig) >= 3:
                if loop_nudges >= max_loop_nudges:
                    # Warnings did not break the loop: end the turn rather than
                    # burn the rest of the budget (observed: 25 calls, no answer).
                    # Every outstanding call still gets a reply so the transcript
                    # stays well-formed for the next request.
                    for rest in tool_calls[idx:]:
                        messages.append({"role": "tool", "tool_name": rest["name"],
                                         "content": "Not run: the turn was stopped because the same tool call kept repeating."})
                    stop = (f"(stopped: the same tool call kept repeating with no new result after "
                            f"{loop_nudges} warning(s), so the turn was ended early)")
                    messages.append({"role": "assistant", "content": stop})
                    yield ("notice", f"loop on {name} continued after {loop_nudges} warning(s); stopping the turn")
                    yield ("text", f"\n\n_{stop}. Try rephrasing, or the task may need something the tools cannot do._\n")
                    yield ("done", None)
                    return
                loop_nudges += 1
                result = (
                    "Notice: you have already run this exact tool call twice with no change in result. "
                    "Stop repeating it — try a different approach or give your final answer."
                )
                yield ("notice", f"loop detected on {name}; nudging the model to change approach")
                yield ("tool_result", {"name": name, "args": args, "result": result})
                messages.append({"role": "tool", "tool_name": name, "content": result})
                continue

            # Approval gate for mutating actions.
            if approver is not None and name in mutating:
                if not approver(name, args):
                    result = "The user declined to run this action."
                    yield ("tool_result", {"name": name, "args": args, "result": result})
                    messages.append({"role": "tool", "tool_name": name, "content": result})
                    continue

            yield ("tool_start", {"name": name, "args": args})
            result = execute_tool(name, args)
            tool_images = list(getattr(result, "images", None) or [])
            text = str(result)
            event: Dict[str, Any] = {"name": name, "args": args, "result": text}
            if tool_images:
                event["images"] = len(tool_images)
            yield ("tool_result", event)
            tool_msg: Dict[str, Any] = {"role": "tool", "tool_name": name, "content": text}
            if tool_images:
                # The pictures ride on the result they belong to: Ollama honours
                # images on tool messages (measured - a control without them
                # hallucinated, with them the model read the marked tags exactly).
                tool_msg["images"] = tool_images
            messages.append(tool_msg)

    stop = "(stopped: reached the tool-call limit for one message)"
    messages.append({"role": "assistant", "content": stop})  # keep the transcript well-formed
    yield ("text", f"\n\n_{stop}_\n")
    yield ("done", None)


# ---------------------------------------------------------------------------
# Child runs — the primitive under every form of "recursion" here
# ---------------------------------------------------------------------------

# Tools a child may never call. Empty today; a model-callable `delegate` tool
# goes here the day it exists, which is what caps recursion depth at 1 in code
# rather than in a prompt.
CHILD_EXCLUDED_TOOLS = frozenset()

# A read-only child may not use MUTATING_TOOLS (defined at the top). Observed
# live: given a per-file skill whose last step was "write everything to
# INDEX.md", the FIRST child wrote INDEX.md with its one line - and the next
# child would have overwritten it. Writing is the synthesis turn's job.


def run_child(
    cfg: Dict[str, Any],
    task: str,
    *,
    label: str = "",
    context: str = "",
    approver=None,
    cancel=None,
    out: Optional[Dict[str, Any]] = None,
    readonly: bool = False,
) -> Iterator[Event]:
    """Run one scoped subtask in a FRESH context and hand back only its result.

    readonly=True withholds MUTATING_TOOLS from the child entirely - enforced by
    the tool list, not by asking nicely.

    Why this exists: there is one GPU, so a second context buys no speed. What it
    buys is isolation. Reading twelve documents inside the parent turn fills a
    32K window; reading them in twelve children leaves the parent with twelve
    result lines. The child's transcript is discarded on purpose.

    The child gets its own system prompt (cwd, memory, skill index — the fixed
    cost of a child, ~2-3K tokens), the task, no parent history, a smaller
    iteration budget, thinking OFF by default (measured: thinking is ~85% of a
    trivial turn on an 8 GB box, and child work is mechanical), and every tool
    except CHILD_EXCLUDED_TOOLS. It inherits the approver gate and cancel event.

    Yields ("child", (kind, payload)) for each of the child's own events so a
    renderer can show them indented, then ("child_result", {"label", "result"}).
    The result is capped at child_result_chars. If `out` is given, the result is
    also stored in out["result"] for callers iterating the events elsewhere.
    """
    from .sysprompt import build_system_prompt

    child_cfg = dict(cfg)
    child_cfg["thinking"] = bool(cfg.get("child_thinking", False))
    blocked = set(CHILD_EXCLUDED_TOOLS)
    if readonly:
        blocked |= MUTATING_TOOLS
    tools = [t for t in OLLAMA_TOOLS if t["function"]["name"] not in blocked]
    iters = int(cfg.get("child_max_tool_iterations", 10))
    cap = int(cfg.get("child_result_chars", 2000))

    messages: List[Dict] = [{"role": "system", "content": build_system_prompt(child_cfg)}]
    prompt = f"{context.strip()}\n\n{task.strip()}" if context.strip() else task.strip()

    final: List[str] = []
    calls = 0
    for kind, payload in run_turn(child_cfg, messages, prompt, approver=approver, cancel=cancel,
                                  tools=tools, max_iters=iters):
        if kind == "text":
            final.append(payload)
        elif kind == "tool_start":
            calls += 1
        yield ("child", (kind, payload))

    result = "".join(final).strip()
    if len(result) > cap:
        result = result[:cap].rstrip() + " …(truncated)"
    if out is not None:
        out["result"] = result
        out["calls"] = calls
    # `calls` makes a multi-read visible: a long PDF legitimately takes several
    # read_document pages, and a reader should be able to tell that from a loop.
    yield ("child_result", {"label": label, "result": result, "calls": calls})
