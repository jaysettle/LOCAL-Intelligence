"""/remote: the parts that don't need a phone, Tailscale or a model."""

import json
import threading
import urllib.request

import pytest

from gemma_cli import remote
from gemma_cli.remote import expose
from gemma_cli.remote.server import Hub, RemoteServer, wav_bytes


def test_transcript_hides_tool_turns_and_the_spoken_style_note():
    msgs = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "hi\n\n(Spoken conversation: answer briefly)"},
        {"role": "assistant", "content": "", "tool_calls": [{}]},
        {"role": "tool", "content": "data"},
        {"role": "assistant", "content": "hello"},
    ]
    assert remote.transcript(msgs) == [{"role": "user", "text": "hi"}, {"role": "assistant", "text": "hello"}]


def test_access_key_is_stable(monkeypatch, tmp_path):
    monkeypatch.setattr(remote, "config_dir", lambda: tmp_path)
    k = remote.access_key()
    assert len(k) >= 16 and remote.access_key() == k


def test_wav_bytes_is_a_wav():
    import numpy as np
    data = wav_bytes(np.zeros(2400, dtype="float32"), 24000)
    assert data[:4] == b"RIFF" and len(data) == 44 + 4800


@pytest.fixture
def server():
    hub = Hub("secret-key-123456789")
    hub.history = lambda: [{"role": "user", "text": "earlier"}]
    srv = RemoteServer(hub, "127.0.0.1", 0).start()
    yield hub, f"http://127.0.0.1:{srv.port}"
    srv.stop()


def _req(url, data=None, cookie=None):
    req = urllib.request.Request(url, data=data, headers={"Cookie": f"gemma_remote={cookie}"} if cookie else {})
    return urllib.request.urlopen(req, timeout=5)


def test_key_required(server):
    hub, base = server
    with pytest.raises(urllib.error.HTTPError) as e:
        _req(base + "/")
    assert e.value.code == 403
    r = _req(base + "/?k=" + hub.key)
    assert b"gemma remote" in r.read() and "gemma_remote=" in r.headers["Set-Cookie"]


def test_send_queues_a_prompt_and_approve_answers(server):
    hub, base = server
    _req(base + "/send", json.dumps({"text": " list files "}).encode(), hub.key)
    assert hub.prompts.get(timeout=1) == {"text": "list files", "spoken": False}

    result = {}
    t = threading.Thread(target=lambda: result.update(ok=hub.ask_approval("shell", "rm x", timeout=5)))
    t.start()
    while not hub.approvals:
        pass
    aid = next(iter(hub.approvals))
    _req(base + "/approve", json.dumps({"id": aid, "ok": True}).encode(), hub.key)
    t.join(5)
    assert result["ok"] is True


def test_send_with_images_saves_them_for_the_turn(server):
    import base64, os
    hub, base = server
    png = base64.b64encode(b"\x89PNG\r\n\x1a\nfake").decode()
    body = {"text": "", "images": ["data:image/png;base64," + png, "data:text/html;base64,PGI+",
                                   "data:image/jpeg;base64,!!not base64!!"]}
    assert json.loads(_req(base + "/send", json.dumps(body).encode(), hub.key).read()) == {"queued": True}
    item = hub.prompts.get(timeout=1)
    assert item["text"] == "" and len(item["images"]) == 1      # the non-image and the broken one are dropped
    path = item["images"][0]
    try:
        assert path.endswith(".png") and open(path, "rb").read().startswith(b"\x89PNG")
    finally:
        os.remove(path)


def test_thinking_switch_from_the_phone(server):
    hub, base = server
    # a session that doesn't offer the switch ignores it
    assert json.loads(_req(base + "/settings", json.dumps({"thinking": True}).encode(), hub.key).read()) == {"ok": True}
    seen = []
    hub.state["thinking"] = False
    hub.on_settings = seen.append
    out = json.loads(_req(base + "/settings", json.dumps({"thinking": True}).encode(), hub.key).read())
    assert out == {"ok": True, "thinking": True}
    assert hub.state["thinking"] is True and seen == [{"thinking": True}]
    # anything but a real true/false is ignored
    _req(base + "/settings", json.dumps({"thinking": "yes"}).encode(), hub.key)
    assert hub.state["thinking"] is True and len(seen) == 1


def test_events_start_with_the_conversation(server):
    hub, base = server
    r = _req(base + "/events", cookie=hub.key)
    first = r.readline().decode()
    assert first.startswith("data: ") and json.loads(first[6:])["history"][0]["text"] == "earlier"


def test_never_takes_over_another_sites_port(monkeypatch):
    status = {"Web": {"box.ts.net:8770": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:3000"}}}}}
    monkeypatch.setattr(expose, "_run", lambda args, timeout=15: (0, json.dumps(status)))
    assert expose.port_taken_by_other("ts", 8770, 8771)
    status["Web"]["box.ts.net:8770"]["Handlers"]["/"]["Proxy"] = "http://127.0.0.1:8771"
    assert not expose.port_taken_by_other("ts", 8770, 8771)      # our own, left from a crash
    status["Web"] = {}
    assert not expose.port_taken_by_other("ts", 8770, 8771)


def test_remote_command(tmp_path):
    from rich.console import Console
    from gemma_cli import main
    assert main._handle_command("/remote", {"model": "m"}, [{"role": "system", "content": ""}],
                                Console(), tmp_path / "s.json") == ("remote", None, None)
