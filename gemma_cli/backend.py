"""Which kind of model server gemma talks to.

Everything in gemma speaks Ollama's /api/chat: requests are built in Ollama's
shape and replies are read as Ollama's newline-delimited JSON chunks. With
`api: openai` (GEMMA_API=openai) the same requests go to an OpenAI-compatible
server instead - llama.cpp's llama-server, LM Studio, vLLM - and its replies are
turned back into Ollama-shaped chunks, so the rest of gemma doesn't change.
`ollama_url` is then that server's address (http://127.0.0.1:8081, no /v1).

Why: a new model often runs in llama.cpp days or weeks before Ollama supports
it, and some need llama.cpp options Ollama doesn't expose (keeping part of the
model on disk, for one).
"""

import json
from typing import Any, Dict, Iterator, List, Optional

import requests


def is_openai(cfg: Dict[str, Any]) -> bool:
    return str(cfg.get("api") or "ollama").strip().lower() == "openai"


def server_name(cfg: Dict[str, Any]) -> str:
    return "the model server" if is_openai(cfg) else "Ollama"


def post_chat(cfg: Dict[str, Any], payload: Dict[str, Any], stream: bool, timeout: float):
    """POST an Ollama-shaped chat request; returns a response whose iter_lines()
    yields Ollama-shaped JSON lines (stream) or whose json() is Ollama-shaped."""
    base = str(cfg["ollama_url"]).rstrip("/")
    if not is_openai(cfg):
        extra = {"stream": True} if stream else {}
        return requests.post(f"{base}/api/chat", json=payload, timeout=timeout, **extra)
    body = to_openai(payload)
    body["stream"] = bool(stream)
    resp = requests.post(f"{base}/v1/chat/completions", json=body, stream=stream, timeout=timeout)
    return _Translated(resp, stream)


def list_models(cfg: Dict[str, Any], timeout: float = 5) -> List[str]:
    base = str(cfg["ollama_url"]).rstrip("/")
    if not is_openai(cfg):
        r = requests.get(f"{base}/api/tags", timeout=timeout)
        r.raise_for_status()
        return [m.get("name", "") for m in r.json().get("models", [])]
    r = requests.get(f"{base}/v1/models", timeout=timeout)
    r.raise_for_status()
    return [m.get("id", "") for m in r.json().get("data", [])]


def server_context(cfg: Dict[str, Any], timeout: float = 5) -> Optional[int]:
    """The context size the server was started with (llama-server's /props).
    Ollama sets it per request from num_ctx instead, so None there."""
    if not is_openai(cfg):
        return None
    try:
        r = requests.get(f"{str(cfg['ollama_url']).rstrip('/')}/props", timeout=timeout)
        r.raise_for_status()
        n = int((r.json().get("default_generation_settings") or {}).get("n_ctx") or 0)
        return n or None
    except Exception:
        return None


# --- request: Ollama -> OpenAI ------------------------------------------------

def to_openai(payload: Dict[str, Any]) -> Dict[str, Any]:
    body: Dict[str, Any] = {"model": payload.get("model", ""), "messages": _messages(payload.get("messages") or [])}
    if payload.get("tools"):
        body["tools"] = payload["tools"]          # Ollama's tool list is already OpenAI's shape
    opts = payload.get("options") or {}
    if "num_predict" in opts:
        body["max_tokens"] = opts["num_predict"]
    for key in ("temperature", "top_p", "top_k", "seed"):
        if key in opts:
            body[key] = opts[key]
    if payload.get("think") is False:
        body["chat_template_kwargs"] = {"enable_thinking": False}
    if payload.get("logprobs"):
        body["logprobs"] = True
        body["top_logprobs"] = int(payload.get("top_logprobs") or 0)
    if payload.get("stream"):
        body["stream_options"] = {"include_usage": True}
    return body


def _messages(messages: List[Dict]) -> List[Dict]:
    """Ollama messages -> OpenAI messages. Tool calls get ids, and each tool
    result is matched to the call it answers (OpenAI servers require both)."""
    out: List[Dict] = []
    waiting: List[Dict[str, str]] = []           # calls not yet answered, oldest first
    tool_pics: List[str] = []                    # pictures from tool results (view_image)
    n = 0

    def flush_pics() -> None:
        # OpenAI servers take pictures only on user messages, so a tool's images
        # follow its results as one (sent with the tool message, they'd be lost
        # and the model would describe a picture it never got).
        if tool_pics:
            out.append({"role": "user", "content": [{"type": "text", "text": "(The images from the tool results above.)"}]
                        + [_image_part(i) for i in tool_pics]})
            tool_pics.clear()

    for m in messages:
        role = m.get("role")
        content = m.get("content") or ""
        if role != "tool":
            flush_pics()
        if role == "assistant" and m.get("tool_calls"):
            calls = []
            for tc in m["tool_calls"]:
                fn = tc.get("function") or {}
                n += 1
                cid = tc.get("id") or f"call_{n}"
                args = fn.get("arguments")
                calls.append({"id": cid, "type": "function", "function": {
                    "name": fn.get("name", ""),
                    "arguments": args if isinstance(args, str) else json.dumps(args or {}, ensure_ascii=False)}})
                waiting.append({"id": cid, "name": fn.get("name", "")})
            out.append({"role": "assistant", "content": content, "tool_calls": calls})
        elif role == "tool":
            name = m.get("tool_name") or m.get("name") or ""
            match = next((w for w in waiting if w["name"] == name), waiting[0] if waiting else None)
            if match is not None:
                waiting.remove(match)
            out.append({"role": "tool", "content": content,
                        "tool_call_id": m.get("tool_call_id") or (match["id"] if match else f"call_{n}")})
            tool_pics.extend(m.get("images") or [])
        elif role == "user" and m.get("images"):
            parts: List[Dict] = [{"type": "text", "text": content}] if content else []
            parts.extend(_image_part(i) for i in m["images"])
            out.append({"role": "user", "content": parts})
        else:
            out.append({"role": role, "content": content})
    flush_pics()
    return out


def _image_part(b64: str) -> Dict[str, Any]:
    return {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}}


# --- reply: OpenAI -> Ollama ---------------------------------------------------

def _usage_fields(usage: Optional[Dict], timings: Optional[Dict]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    if usage:
        out["prompt_eval_count"] = usage.get("prompt_tokens") or 0
        out["eval_count"] = usage.get("completion_tokens") or 0
    if timings:
        # llama-server: prompt_n counts only newly read tokens; cache_n the reused ones
        if not usage:
            out["prompt_eval_count"] = (timings.get("prompt_n") or 0) + (timings.get("cache_n") or 0)
            out["eval_count"] = timings.get("predicted_n") or 0
        ms = timings.get("predicted_ms")
        if ms:
            out["eval_duration"] = int(ms * 1e6)
    return out


def _logprobs(choice: Dict) -> List[Dict]:
    return [{"token": p.get("token", ""), "logprob": p.get("logprob", 0.0),
             "top_logprobs": [{"token": t.get("token", ""), "logprob": t.get("logprob", 0.0)}
                              for t in p.get("top_logprobs") or []]}
            for p in ((choice.get("logprobs") or {}).get("content") or [])]


def translate_stream(lines: Iterator[bytes]) -> Iterator[Dict[str, Any]]:
    """OpenAI server-sent events -> Ollama chunks. Tool calls arrive in pieces
    (name first, arguments a few characters at a time) and are sent on whole,
    together with the final done chunk."""
    calls: Dict[int, Dict[str, str]] = {}
    usage = timings = None
    for raw in lines:
        if not raw:
            continue
        line = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            break
        try:
            ev = json.loads(data)
        except json.JSONDecodeError:
            continue
        if ev.get("error"):
            raise RuntimeError(str((ev["error"] or {}).get("message") or ev["error"]))
        usage = ev.get("usage") or usage
        timings = ev.get("timings") or timings
        for ch in ev.get("choices") or []:
            delta = ch.get("delta") or {}
            msg: Dict[str, Any] = {"role": "assistant"}
            if delta.get("reasoning_content"):
                msg["thinking"] = delta["reasoning_content"]
            if delta.get("content"):
                msg["content"] = delta["content"]
            for tc in delta.get("tool_calls") or []:
                slot = calls.setdefault(int(tc.get("index") or 0), {"name": "", "arguments": ""})
                fn = tc.get("function") or {}
                slot["name"] += fn.get("name") or ""
                slot["arguments"] += fn.get("arguments") or ""
            if len(msg) > 1:
                yield {"message": msg, "done": False}
    final: Dict[str, Any] = {"message": {"role": "assistant", "content": ""}, "done": True}
    if calls:
        final["message"]["tool_calls"] = [{"function": {"name": c["name"], "arguments": c["arguments"] or "{}"}}
                                          for _, c in sorted(calls.items())]
    final.update(_usage_fields(usage, timings))
    yield final


def translate_reply(data: Dict[str, Any]) -> Dict[str, Any]:
    choice = (data.get("choices") or [{}])[0]
    m = choice.get("message") or {}
    msg: Dict[str, Any] = {"role": "assistant", "content": m.get("content") or ""}
    if m.get("reasoning_content"):
        msg["thinking"] = m["reasoning_content"]
    if m.get("tool_calls"):
        msg["tool_calls"] = [{"function": {"name": (tc.get("function") or {}).get("name", ""),
                                           "arguments": (tc.get("function") or {}).get("arguments") or "{}"}}
                             for tc in m["tool_calls"]]
    out: Dict[str, Any] = {"message": msg, "done": True}
    lp = _logprobs(choice)
    if lp:
        out["logprobs"] = lp
    out.update(_usage_fields(data.get("usage"), data.get("timings")))
    return out


class _Translated:
    """Looks like the requests response gemma's Ollama code reads."""

    def __init__(self, resp, stream: bool):
        self._resp = resp
        self._stream = stream
        self.status_code = getattr(resp, "status_code", 200)

    def raise_for_status(self) -> None:
        self._resp.raise_for_status()

    def iter_lines(self) -> Iterator[bytes]:
        if not self._stream:
            yield json.dumps(self.json()).encode()
            return
        for chunk in translate_stream(self._resp.iter_lines()):
            yield json.dumps(chunk).encode()

    def json(self) -> Dict[str, Any]:
        return translate_reply(self._resp.json())

    def close(self) -> None:
        try:
            self._resp.close()
        except Exception:
            pass
