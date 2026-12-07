"""Ctrl+C keeps a stopped task marked; --cont picks it back up."""
from gemma_cli import main as gm
from gemma_cli.sessions import STOPPED, CONTINUE_PROMPT, mark_stopped, was_stopped


def test_stop_after_the_question_only():
    m = [{"role": "system", "content": "s"}, {"role": "user", "content": "do it"}]
    mark_stopped(m, "Half an ans")
    assert m[-1] == {"role": "assistant", "content": f"Half an ans\n\n{STOPPED}"}
    assert was_stopped(m)


def test_unanswered_tool_calls_get_a_result():
    m = [{"role": "user", "content": "do it"},
         {"role": "assistant", "content": "", "tool_calls": [
             {"function": {"name": "a", "arguments": {}}}, {"function": {"name": "b", "arguments": {}}}]},
         {"role": "tool", "tool_name": "a", "content": "ok"}]
    mark_stopped(m)
    assert [x["role"] for x in m] == ["user", "assistant", "tool", "tool", "assistant"]
    assert m[3]["tool_name"] == "b" and "not run" in m[3]["content"]
    assert was_stopped(m)


def test_partial_answer_already_saved_is_marked_once():
    m = [{"role": "user", "content": "q"}, {"role": "assistant", "content": "part"}]
    mark_stopped(m)
    mark_stopped(m)
    assert m[-1]["content"] == f"part\n\n{STOPPED}" and len(m) == 2


def test_finished_conversation_is_not_stopped():
    assert not was_stopped([{"role": "user", "content": "q"}, {"role": "assistant", "content": "done"}])
    assert not was_stopped([])


def test_ctrl_c_mid_answer_keeps_the_partial_text(monkeypatch):
    m = [{"role": "user", "content": "q"}]

    def events():
        yield ("text", "Step one is ")
        raise KeyboardInterrupt

    class R:
        whole_lines = False

        def consume(self, evs):
            for _ in evs:
                pass

    class C:
        def print(self, *a, **k):
            pass

    monkeypatch.setattr("gemma_cli.statusline.StatusBar", lambda *a, **k: type("B", (), {"enabled": False})())
    gm._render_turn({}, m, C(), R(), events())
    assert m[-1]["content"].startswith("Step one is") and was_stopped(m)


def test_cont_flag_resumes_and_continues(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    from gemma_cli.sessions import save_session, new_session_path
    save_session(new_session_path(), [{"role": "user", "content": "build it"},
                                      {"role": "assistant", "content": STOPPED}], "m")
    ran = []
    monkeypatch.setattr(gm, "_preflight", lambda *a: None)
    monkeypatch.setattr(gm, "_memory_start", lambda *a: None)
    monkeypatch.setattr(gm, "_memory_exit", lambda *a: None)
    monkeypatch.setattr(gm, "_run_once", lambda cfg, msgs, con, r, text, **k: ran.append(text))
    monkeypatch.setattr(gm, "_read_prompt", lambda c: (_ for _ in ()).throw(EOFError()))
    monkeypatch.setenv("GEMMA_WARM_UP", "false")
    gm.main(["--cont", "--no-thinking"])
    assert ran == [CONTINUE_PROMPT]
