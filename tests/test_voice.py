"""Voice mode: the logic that doesn't need a microphone, speakers or a model."""

import sys

import pytest

from gemma_cli.voice.endpoint import Endpointer
from gemma_cli.voice.keys import SpaceTracker
from gemma_cli.voice.speakable import ON_SCREEN, to_speech
from gemma_cli.voice import tts


# --- what gets read aloud ---------------------------------------------------

def test_speech_drops_code_blocks_and_says_so():
    md = "Here is the fix.\n\n```python\nprint('hi')\n```\n\nRun it again."
    out = to_speech(md)
    assert "print" not in out
    assert out.startswith("Here is the fix. Run it again.")
    assert out.endswith(ON_SCREEN)


def test_speech_strips_markdown_and_shortens_paths():
    md = "## Done\n- Edited **`C:\\Users\\me\\proj\\app.py`**\n- See [the docs](https://x.y/z)"
    out = to_speech(md)
    assert out == "Done. Edited app.py. See the docs."


def test_speech_skips_tables():
    out = to_speech("Results:\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\nAll good.")
    assert "|" not in out and "All good." in out and out.endswith(ON_SCREEN)


def test_speech_caps_length_at_a_sentence():
    md = " ".join(f"Sentence number {i} is here." for i in range(100))
    out = to_speech(md, max_chars=120)
    assert out.endswith(ON_SCREEN)
    body = out[: -len(ON_SCREEN)].strip()
    assert len(body) <= 120 and body.endswith(".")


def test_speech_empty_and_code_only():
    assert to_speech("") == ""
    assert to_speech("```\nonly code\n```") == ON_SCREEN


def test_bare_urls_are_not_spelled_out():
    assert to_speech("Go to https://example.com/a/b?c=d now") == "Go to a link now."


# --- where an utterance ends -------------------------------------------------

F = b"\x00\x00" * 480   # one 30 ms frame


def _feed(ep, pattern):
    """pattern: string of 's' (speech) / '.' (silence), one char per frame."""
    out = []
    for ch in pattern:
        got = ep.push(F, ch == "s")
        if got is not None:
            out.append(len(got) // len(F))
    return out


def test_utterance_ends_after_silence():
    ep = Endpointer(start_ms=90, end_ms=300, pre_ms=90, min_speech_ms=90)
    frames = _feed(ep, "...." + "s" * 20 + "." * 15)
    assert len(frames) == 1
    assert 20 <= frames[0] <= 20 + 3 + 10   # speech + pre-roll + a little tail
    assert not ep.triggered


def test_short_noise_does_not_trigger():
    ep = Endpointer(start_ms=150, end_ms=300)
    assert _feed(ep, "ss..ss..s" + "." * 20) == []
    assert not ep.triggered


def test_too_little_speech_is_dropped():
    ep = Endpointer(start_ms=90, end_ms=300, min_speech_ms=600)
    assert _feed(ep, "sssss" + "." * 15) == []


def test_max_length_cuts_a_monologue():
    ep = Endpointer(start_ms=30, end_ms=900, max_ms=900)
    assert _feed(ep, "s" * 40) == [30]


def test_pause_shorter_than_end_ms_keeps_one_utterance():
    ep = Endpointer(start_ms=90, end_ms=600, pre_ms=90, min_speech_ms=90)
    assert len(_feed(ep, "s" * 10 + "." * 10 + "s" * 10 + "." * 25)) == 1


# --- push-to-talk: hold vs tap ----------------------------------------------

def test_held_space_ends_when_repeats_stop():
    t = SpaceTracker(0.0)
    for i in range(1, 20):
        t.on_space(0.3 + i * 0.05)     # auto-repeat after the initial delay
        t.tick(0.3 + i * 0.05)
    assert t.mode == "hold" and not t.done
    t.tick(1.25 + SpaceTracker.RELEASE_GAP + 0.01)
    assert t.done


def test_tap_then_tap_again():
    t = SpaceTracker(0.0)
    t.tick(1.0)
    assert t.mode == "tap" and not t.done
    t.tick(5.0)
    assert not t.done                   # talking for a while
    t.on_space(5.1)
    assert t.done


def test_tap_mode_ignores_repeats_of_the_stopping_press_only_once():
    t = SpaceTracker(0.0)
    t.tick(1.0)
    t.on_space(3.0)
    assert t.done


def test_windows_probe_decides_hold_and_release():
    down = {"v": True}
    t = SpaceTracker(0.0, key_down=lambda: down["v"])
    assert t.mode == "hold"
    t.on_space(0.5)                     # repeats while held change nothing
    t.tick(1.0)
    assert not t.done
    down["v"] = False
    t.tick(1.1)
    assert t.done


def test_windows_quick_tap_becomes_tap_mode():
    t = SpaceTracker(0.0, key_down=lambda: False)
    assert t.mode == "tap"
    t.tick(3.0)
    assert not t.done
    t.on_space(3.0)
    assert t.done


# --- speaking ---------------------------------------------------------------

def test_tts_commands():
    sapi = tts._PS_SCRIPT.format(voice="$s.SelectVoice('Zira'); ", rate="$s.Rate = 2; ")
    assert "SelectVoice('Zira')" in sapi and "ReadToEnd" in sapi
    assert tts._ps_quote("it's") == "'it''s'"
    assert tts.pick_engine("espeak") == "espeak"
    if sys.platform == "darwin":
        assert tts.build_command("say", "Samantha", 200) == ["say", "-v", "Samantha", "-r", "200", "-f", "-"]
    assert tts.build_command("nonsense") is None


# --- the command itself -------------------------------------------------------

@pytest.fixture
def handle(tmp_path):
    from rich.console import Console
    from gemma_cli import main
    console = Console(record=True, width=120)

    def run(line):
        return main._handle_command(line, {"model": "m"}, [{"role": "system", "content": ""}],
                                    console, tmp_path / "s.json")
    run.console = console
    return run


def test_voice_command_modes(handle):
    assert handle("/voice") == ("voice", "ptt", None)
    assert handle("/voice auto") == ("voice", "auto", None)
    assert handle("/voice loud") == ("handled", None, None)
    assert "usage" in handle.console.export_text()


def test_last_reply_is_the_final_answer():
    from gemma_cli.main import _last_reply
    msgs = [
        {"role": "user", "content": "q"},
        {"role": "assistant", "content": "", "tool_calls": [{}]},
        {"role": "tool", "content": "data"},
        {"role": "assistant", "content": "the answer"},
    ]
    assert _last_reply(msgs) == "the answer"
    assert _last_reply(msgs[:3]) == ""


def test_status_line_redraws_only_on_change(monkeypatch, capsys):
    from gemma_cli.voice import session
    line = session._StatusLine()
    for _ in range(50):
        line.show("listening")
    line.show("hearing")             # too soon after the last draw: skipped
    line.show("… transcribing", force=True)
    out = capsys.readouterr().out
    assert out.count("listening") == 1 and "hearing" not in out and "transcribing" in out


# --- status line above the prompt ---------------------------------------------

def test_prompt_line_shows_folder_model_and_context():
    from gemma_cli import agent, statusline
    agent._record_usage({"done": True, "prompt_eval_count": 9000, "eval_count": 200,
                         "eval_duration": 40_000_000_000})
    line = statusline.prompt_line({"model": "qwen3.8-uncensored:latest", "num_ctx": 32768,
                                   "thinking": False}, cwd="/work/proj")
    assert "/work/proj" in line and "qwen3.8-uncensored" in line and ":latest" not in line
    assert "(32K)" in line and "thinking off" in line
    assert "28%" in line and "███" in line and "9.2K/32K" in line and "5.0 tok/s" in line


# --- speaking while the answer is written --------------------------------------

def _stream(md, step=3, max_chars=600):
    from gemma_cli.voice.speakable import SentenceStream
    s, out = SentenceStream(max_chars), []
    for i in range(0, len(md), step):
        out += s.feed(md[i:i + step])
    return out + s.finish()


def test_sentences_come_out_before_the_line_ends():
    from gemma_cli.voice.speakable import SentenceStream
    s = SentenceStream()
    assert s.feed("The sky is blue. It sc") == ["The sky is blue."]
    assert s.feed("atters light.") == []          # last sentence: wait for more
    assert s.finish() == ["It scatters light."]


def test_stream_skips_code_and_tables_and_says_so():
    md = "Here you go.\n```py\nprint('x')\n```\n| a | b |\n|---|---|\nAll set."
    assert _stream(md) == ["Here you go.", "All set.", ON_SCREEN]


def test_stream_strips_markdown_like_to_speech():
    assert _stream("## Done\n- Edited **`C:\\x\\y\\app.py`**\n") == ["Done.", "Edited app.py."]


def test_stream_respects_the_budget():
    out = _stream(" ".join(f"Sentence {i} is here." for i in range(50)), max_chars=60)
    assert out[-1] == ON_SCREEN and sum(len(x) for x in out[:-1]) <= 60


def test_speech_queue_without_an_engine_is_quiet():
    q = tts.SpeechQueue("nonsense")
    q.say("hello")
    assert not q.available and not q.busy()


def test_voice_send_appends_the_spoken_style(monkeypatch, tmp_path):
    from rich.console import Console
    from gemma_cli import main
    seen = {}
    monkeypatch.setattr(main, "_run_once", lambda cfg, m, c, r, text, approver=None, on_text=None:
                        seen.update(text=text, on_text=on_text))
    monkeypatch.setattr(main, "save_session", lambda *a: None)
    from gemma_cli.voice import session as vs
    monkeypatch.setattr(vs, "run_auto", lambda cfg, console, send: send("hi", style="be brief", on_text=print))
    main._run_voice("auto", {"model": "m"}, [{"role": "system", "content": ""}], Console(), None, tmp_path / "s.json")
    assert seen["text"] == "hi\n\n(be brief)" and seen["on_text"] is print


def test_auto_engine_prefers_kokoro_only_when_installed(monkeypatch):
    from gemma_cli.voice import kokoro
    monkeypatch.setattr(kokoro, "installed", lambda: True)
    assert tts.pick_engine("auto") == "kokoro"
    assert tts.pick_engine("system") != "kokoro"
    monkeypatch.setattr(kokoro, "installed", lambda: False)
    assert tts.pick_engine("auto") != "kokoro"


def test_kokoro_language_from_voice_name():
    from gemma_cli.voice.kokoro import _lang
    assert _lang("bf_emma") == "en-gb" and _lang("af_heart") == "en-us"
