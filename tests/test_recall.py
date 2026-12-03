"""Long-term memory glue (recall.py), with a fake mem0."""
import json

from gemma_cli import recall
from gemma_cli.remote import SPOKEN_STYLE_MARK, transcript


class FakeMem:
    def __init__(self):
        self.added = []
        self.store = [{"id": "a", "memory": "Relay runs on jaslinux", "score": 0.7, "created_at": "1"},
                      {"id": "b", "memory": "Unrelated", "score": 0.1, "created_at": "2"}]

    def search(self, q, filters, limit):
        return {"results": self.store[:limit]}

    def add(self, msgs, user_id):
        self.added.append(msgs)

    def get_all(self, filters, limit):
        return {"results": self.store}

    def delete(self, mid):
        self.store = [m for m in self.store if m["id"] != mid]


def make(tmp_path, monkeypatch, **cfg):
    monkeypatch.setattr(recall, "store_dir", lambda: tmp_path)
    r = recall.Recall({"memory_idle_s": 120, **cfg})
    r._mem = FakeMem()
    r.pending_path = tmp_path / "pending.jsonl"
    monkeypatch.setattr(r, "start_saver", lambda: None)
    return r


def test_memories_ride_along_above_the_score_floor(tmp_path, monkeypatch):
    r = make(tmp_path, monkeypatch)
    out = r.with_memories("where does the relay run?")
    assert out.startswith("where does the relay run?" + recall.MARK)
    assert "Relay runs on jaslinux" in out and "Unrelated" not in out


def test_no_memories_leaves_the_question_alone(tmp_path, monkeypatch):
    r = make(tmp_path, monkeypatch)
    r._mem.store = []
    assert r.with_memories("hello there") == "hello there"


def test_exchange_is_queued_without_marks_then_saved(tmp_path, monkeypatch):
    r = make(tmp_path, monkeypatch)
    asked = "hi" + SPOKEN_STYLE_MARK + " be short)" + recall.MARK + ": - x)"
    r.begin_turn()
    r.end_turn(asked, "Hello!")
    assert not r.busy
    queued = r.pending()
    assert queued == [[{"role": "user", "content": "hi"}, {"role": "assistant", "content": "Hello!"}]]
    assert r.save_pending() == 1
    assert r._mem.added[0][0]["content"] == "hi"
    assert r.pending() == []


def test_failed_save_keeps_the_queue(tmp_path, monkeypatch):
    r = make(tmp_path, monkeypatch)
    r.end_turn("q", "a")

    def boom(*a, **k):
        raise RuntimeError("ollama down")
    r._mem.add = boom
    assert r.save_pending() == 0
    assert len(r.pending()) == 1 and r.notices


def test_empty_reply_is_not_queued(tmp_path, monkeypatch):
    r = make(tmp_path, monkeypatch)
    r.end_turn("q", "   ")
    assert r.pending() == []


def test_phone_transcript_hides_recalled_memories():
    msgs = [{"role": "user", "content": "q" + recall.MARK + ": - fact)"},
            {"role": "assistant", "content": "a"}]
    assert transcript(msgs)[0]["text"] == "q"


def test_off_switch(monkeypatch):
    monkeypatch.setattr(recall, "installed", lambda: True)
    assert recall.enabled({"memory_auto": "off"}) is False
    assert recall.enabled({}) is True


def test_run_turn_adds_memories_and_queues_the_exchange(tmp_path, monkeypatch):
    from gemma_cli import agent
    r = make(tmp_path, monkeypatch)
    monkeypatch.setattr(recall, "get", lambda cfg: r)
    seen = {}

    def fake_top(cfg, messages, user_text, *a, **k):
        seen["text"] = user_text
        yield ("text", "On jas")
        yield ("text", "linux.")
    monkeypatch.setattr(agent, "_run_turn_top", fake_top)
    evs = list(agent.run_turn({}, [], "where does the relay run?"))
    assert [e[1] for e in evs] == ["On jas", "linux."]
    assert "Relay runs on jaslinux" in seen["text"]
    assert r.pending()[0][1]["content"] == "On jaslinux."


def test_child_runs_skip_memory(tmp_path, monkeypatch):
    from gemma_cli import agent
    r = make(tmp_path, monkeypatch)
    monkeypatch.setattr(recall, "get", lambda cfg: r)
    seen = {}

    def fake_top(cfg, messages, user_text, *a, **k):
        seen["text"] = user_text
        yield ("text", "ok")
    monkeypatch.setattr(agent, "_run_turn_top", fake_top)
    list(agent.run_turn({}, [], "sub task", tools=[]))
    assert seen["text"] == "sub task" and r.pending() == []
