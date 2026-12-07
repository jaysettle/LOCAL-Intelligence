"""api: openai - Ollama-shaped requests to an OpenAI-compatible server and back."""
import json

from gemma_cli import agent, backend


def _sse(*events):
    return [f"data: {json.dumps(e)}".encode() for e in events] + [b"data: [DONE]"]


class FakeResp:
    def __init__(self, lines=None, body=None):
        self.lines, self.body, self.status_code = lines or [], body or {}, 200

    def raise_for_status(self):
        pass

    def iter_lines(self):
        yield from self.lines

    def json(self):
        return self.body

    def close(self):
        pass


def test_ollama_is_the_default_and_unchanged(monkeypatch):
    sent = []
    monkeypatch.setattr(backend.requests, "post", lambda url, **k: sent.append((url, k)) or FakeResp())
    backend.post_chat({"ollama_url": "http://h:11434/"}, {"model": "m"}, stream=True, timeout=5)
    assert sent[0][0] == "http://h:11434/api/chat"
    assert sent[0][1]["json"] == {"model": "m"}


def test_request_translation_tool_ids_and_options():
    payload = {
        "model": "qwen4-35b", "stream": True, "think": False, "keep_alive": "30m",
        "options": {"num_ctx": 131072, "num_predict": 5, "temperature": 0},
        "tools": [{"type": "function", "function": {"name": "read_file", "parameters": {}}}],
        "messages": [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "look", "images": ["AAAA"]},
            {"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": "read_file", "arguments": {"path": "a"}}},
                {"function": {"name": "list_dir", "arguments": {}}}]},
            {"role": "tool", "tool_name": "list_dir", "content": "x"},
            {"role": "tool", "tool_name": "read_file", "content": "y"},
        ],
    }
    body = backend.to_openai(payload)
    assert body["max_tokens"] == 5 and body["temperature"] == 0
    assert "num_ctx" not in json.dumps(body) and "keep_alive" not in body
    assert body["chat_template_kwargs"] == {"enable_thinking": False}
    assert body["tools"] == payload["tools"]
    m = body["messages"]
    assert m[1]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,AAAA")
    calls = m[2]["tool_calls"]
    assert calls[0]["function"]["arguments"] == '{"path": "a"}' and calls[0]["type"] == "function"
    # results are matched to their calls by name, whatever order they come back in
    assert m[3]["tool_call_id"] == calls[1]["id"]
    assert m[4]["tool_call_id"] == calls[0]["id"]


def test_tool_images_follow_the_tool_results_as_a_user_message():
    """view_image returns pictures on its tool message; OpenAI servers only take
    them on user messages, so they must not be dropped."""
    m = backend.to_openai({"model": "m", "messages": [
        {"role": "user", "content": "look at a.png"},
        {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "view_image", "arguments": {}}}]},
        {"role": "tool", "tool_name": "view_image", "content": "Showing a.png", "images": ["QUJD", "REVG"]},
    ]})["messages"]
    assert [x["role"] for x in m] == ["user", "assistant", "tool", "user"]
    assert "images" not in m[2]
    urls = [p["image_url"]["url"] for p in m[3]["content"] if p["type"] == "image_url"]
    assert urls == ["data:image/png;base64,QUJD", "data:image/png;base64,REVG"]


def test_stream_translation_text_thinking_tools_usage():
    lines = _sse(
        {"choices": [{"delta": {"reasoning_content": "hmm"}}]},
        {"choices": [{"delta": {"content": "Hel"}}]},
        {"choices": [{"delta": {"content": "lo"}}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"name": "read_file", "arguments": '{"pa'}}]}}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": 'th": "a"}'}}]}}]},
        {"choices": [], "usage": {"prompt_tokens": 1000, "completion_tokens": 20},
         "timings": {"predicted_ms": 1000.0}},
    )
    chunks = list(backend.translate_stream(iter(lines)))
    assert chunks[0]["message"]["thinking"] == "hmm"
    assert "".join(c["message"].get("content", "") for c in chunks) == "Hello"
    last = chunks[-1]
    assert last["done"] is True
    assert last["message"]["tool_calls"] == [{"function": {"name": "read_file", "arguments": '{"path": "a"}'}}]
    assert last["prompt_eval_count"] == 1000 and last["eval_count"] == 20
    assert last["eval_duration"] == 1_000_000_000


def test_logprobs_translation_for_decide():
    reply = {"choices": [{"message": {"content": "B"}, "logprobs": {"content": [
        {"token": "B", "logprob": -0.1, "top_logprobs": [{"token": "B", "logprob": -0.1},
                                                          {"token": "A", "logprob": -2.5}]}]}}]}
    out = backend.translate_reply(reply)
    assert out["logprobs"][0]["top_logprobs"][1] == {"token": "A", "logprob": -2.5}


def test_run_turn_through_an_openai_server(monkeypatch):
    """A whole turn: the model calls a tool, gets the result, then answers."""
    sent = []
    replies = [
        _sse({"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "c1",
             "function": {"name": "list_dir", "arguments": "{}"}}]}}]}),
        _sse({"choices": [{"delta": {"content": "Done."}}]},
             {"choices": [], "usage": {"prompt_tokens": 50, "completion_tokens": 2}}),
    ]

    def post(url, json=None, stream=False, timeout=None):
        sent.append((url, json))
        return FakeResp(lines=replies[len(sent) - 1])

    monkeypatch.setattr(backend.requests, "post", post)
    monkeypatch.setattr(agent, "execute_tool", lambda name, args, *a, **k: "a.txt")
    cfg = {"api": "openai", "ollama_url": "http://127.0.0.1:8081", "model": "qwen4-35b",
           "num_ctx": 131072, "thinking": False}
    messages = [{"role": "system", "content": "sys"}]
    events = list(agent.run_turn(cfg, messages, "what's here?"))
    assert all(u == "http://127.0.0.1:8081/v1/chat/completions" for u, _ in sent)
    second = sent[1][1]["messages"]
    assert second[-2]["tool_calls"][0]["function"]["name"] == "list_dir"
    assert second[-1]["role"] == "tool" and second[-1]["tool_call_id"] == second[-2]["tool_calls"][0]["id"]
    assert ("text", "Done.") in events
    assert agent.USAGE["ctx_tokens"] == 52


def test_server_context_and_models(monkeypatch):
    def get(url, timeout=None):
        if url.endswith("/props"):
            return FakeResp(body={"default_generation_settings": {"n_ctx": 131072}})
        return FakeResp(body={"data": [{"id": "qwen4-35b"}]})
    monkeypatch.setattr(backend.requests, "get", get)
    cfg = {"api": "openai", "ollama_url": "http://127.0.0.1:8081"}
    assert backend.server_context(cfg) == 131072
    assert backend.list_models(cfg) == ["qwen4-35b"]
    assert backend.server_context({"ollama_url": "http://x"}) is None
