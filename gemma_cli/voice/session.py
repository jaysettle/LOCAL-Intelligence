"""The two voice loops: push-to-talk dictation and hands-free conversation.

Both take `send(text, approver_wrap=None) -> reply`, which runs one agent turn
exactly as if the text had been typed (rendered, saved to the session) and
returns the assistant's final text. They return when the user leaves voice mode
and always give the terminal and the microphone back, whatever happened.
"""

import re
import shutil
import sys
import threading
import time
from typing import Callable, Optional

from . import deps
from .audio import BYTES_PER_SECOND, Mic, describe_input_device
from .endpoint import Endpointer
from .keys import ESC, SpaceTracker, open_keys
from .speakable import SentenceStream
from .stt import Transcriber, peak_level
from .tts import SpeechQueue, debug

Send = Callable[..., str]

_EXIT_PHRASES = re.compile(
    r"^\s*(stop|exit|end|leave|quit|turn off)\s+(the\s+)?(voice( mode)?|listening)\W*$", re.I)


# ---------------------------------------------------------------------------
# One status line, redrawn in place
# ---------------------------------------------------------------------------

class _StatusLine:
    """Redrawn only when its text changes, and at most ~10 times a second: the
    loops call show() on every 30 ms audio frame."""

    MIN_INTERVAL = 0.1

    def __init__(self):
        self.shown = False
        self._last = None
        self._at = 0.0

    def show(self, text: str, force: bool = False) -> None:
        now = time.monotonic()
        if text == self._last or (not force and self.shown and now - self._at < self.MIN_INTERVAL):
            return
        width = max(20, shutil.get_terminal_size((100, 20)).columns - 1)
        if len(text) > width:
            text = "…" + text[-(width - 1):]   # live dictation: keep the newest words
        sys.stdout.write("\r" + text.ljust(width) + "\r")
        sys.stdout.flush()
        self.shown, self._last, self._at = True, text, now

    def clear(self) -> None:
        if self.shown:
            width = max(20, shutil.get_terminal_size((100, 20)).columns - 1)
            sys.stdout.write("\r" + " " * width + "\r")
            sys.stdout.flush()
            self.shown, self._last = False, None


def _meter(level: float) -> str:
    bars = min(8, int(level * 24))
    return "▮" * bars + "·" * (8 - bars)


# ---------------------------------------------------------------------------
# Shared setup
# ---------------------------------------------------------------------------

def _prepare(cfg, console):
    """Packages, speech model and microphone; None if voice can't run here."""
    if not sys.stdin.isatty():
        console.print("[red]Voice mode needs an interactive terminal.[/red]")
        return None
    if not deps.ensure(console):
        return None
    stt = Transcriber(cfg.get("voice_stt_model", "auto"), cfg.get("voice_stt_device", "auto"),
                      cfg.get("voice_language", "en"),
                      note=lambda m: console.print(f"[dim]{m}[/dim]"))
    with console.status("[dim]loading speech recognition (the first time downloads the model)…[/dim]"):
        try:
            stt.load()
        except Exception as e:
            console.print(f"[red]Couldn't load speech recognition:[/red] {e}")
            return None
    mic = Mic(cfg.get("voice_input_device"))
    try:
        mic.start()
    except Exception as e:
        console.print(f"[red]Couldn't open the microphone:[/red] {e}")
        return None
    console.print(f"[dim]mic: {describe_input_device(mic.device)} · speech: {stt.name} on {stt.device}[/dim]")
    return stt, mic


def _edit_prompt(default: str) -> str:
    """Show the dictated text as an editable prompt; Enter sends it."""
    try:
        from prompt_toolkit import prompt
        return prompt("> ", default=default).strip()
    except (EOFError, KeyboardInterrupt):
        return ""
    except Exception:
        # No prompt_toolkit console (rare): plain input, text shown above it.
        print(f"> {default}")
        try:
            extra = input("Enter to send, or type a replacement: ").strip()
        except (EOFError, KeyboardInterrupt):
            return ""
        return extra or default


# ---------------------------------------------------------------------------
# /voice : push to talk
# ---------------------------------------------------------------------------

def _record_ptt(mic: Mic, keys, stt: Transcriber, status: _StatusLine) -> Optional[bytes]:
    """Record from the space press that started it until release (or the second
    tap). Shows live text while recording. None if cancelled with Esc."""
    now = time.monotonic()
    tracker = SpaceTracker(now, key_down=keys.key_down)
    mic.resume()
    buf = bytearray()
    partial = {"text": "", "busy": False}
    last_partial_at = now
    interval = 0.6

    def run_partial(snapshot: bytes):
        try:
            text = stt.transcribe(snapshot, fast=True)
            if text:
                partial["text"] = text
        except Exception:
            pass
        finally:
            partial["busy"] = False

    level = 0.0
    try:
        while not tracker.done:
            frame = mic.read(0.02)
            while frame is not None:
                buf += frame
                level = max(level * 0.8, peak_level(frame))
                frame = mic.read(0)
            typed = keys.get(0.0)
            t = time.monotonic()
            if ESC in typed:
                return None
            for _ in range(typed.count(" ")):
                tracker.on_space(t)
            tracker.tick(t)

            if (not partial["busy"] and len(buf) >= BYTES_PER_SECOND // 2
                    and t - last_partial_at >= interval):
                partial["busy"] = True
                last_partial_at = t
                started = t
                threading.Thread(target=run_partial, args=(bytes(buf[-30 * BYTES_PER_SECOND:]),),
                                 daemon=True).start()
                # Slow machine: ask less often rather than queue up.
                interval = max(0.6, (time.monotonic() - started) * 1.5)
            hint = "release SPACE to finish" if tracker.mode != "tap" else "tap SPACE to finish"
            status.show(f"● {_meter(level)} {partial['text'] or '(' + hint + ')'}")
        # A little tail so the last word isn't clipped.
        end = time.monotonic() + 0.25
        while time.monotonic() < end:
            frame = mic.read(0.03)
            if frame:
                buf += frame
        return bytes(buf)
    finally:
        mic.pause()
        keys.drain()   # the auto-repeated spaces


def run_ptt(cfg, console, send: Send) -> None:
    ready = _prepare(cfg, console)
    if not ready:
        return
    stt, mic = ready
    mic.pause()
    hold = ("hold SPACE and talk, release to finish" if sys.platform == "win32"
            else "hold SPACE and talk (or tap to start, tap again to stop)")
    console.print(f"[bold]voice[/bold] — {hold}. Enter types instead. Esc leaves voice mode.")
    status = _StatusLine()
    try:
        with open_keys() as keys:
            while True:
                status.show("🎙  ready — SPACE to talk · Esc to leave")
                typed = keys.get(0.05)
                if not typed:
                    continue
                if ESC in typed:
                    break
                if not typed.startswith(" "):
                    # Typing (or Enter): a normal text prompt for this turn.
                    status.clear()
                    seed = "" if typed in ("\r", "\n") else typed.strip("\r\n")
                    with keys.suspended():
                        text = _edit_prompt(seed)
                        if text in ("/exit", "/quit"):
                            break
                        if text:
                            send(text)
                    continue

                pcm = _record_ptt(mic, keys, stt, status)
                if pcm is None:
                    status.clear()
                    console.print("[dim](cancelled)[/dim]")
                    continue
                status.show("… transcribing", force=True)
                text = stt.transcribe(pcm)
                status.clear()
                if not text:
                    console.print("[dim](didn't catch that — try again)[/dim]")
                    continue
                with keys.suspended():
                    text = _edit_prompt(text)
                    if text:
                        send(text)
    except KeyboardInterrupt:
        pass
    finally:
        status.clear()
        mic.close()
    console.print("[dim]voice mode off[/dim]")


# ---------------------------------------------------------------------------
# /voice auto : hands-free conversation
# ---------------------------------------------------------------------------

def _offer_kokoro(console) -> None:
    """Once: offer the natural Kokoro voice instead of the system one."""
    from ..config import config_dir
    from . import kokoro
    declined = config_dir() / ".kokoro-declined"
    if kokoro.installed() or declined.exists():
        return
    console.print("[yellow]A much more natural voice is available:[/yellow] Kokoro, which runs on this "
                  f"computer [dim](about {kokoro.DOWNLOAD_MB} MB to download).[/dim]")
    try:
        ans = console.input("Install it? [Y/n] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return
    if ans in ("", "y", "yes"):
        if not kokoro.install(note=lambda m: console.print(f"[dim]{m}[/dim]")):
            console.print("[red]Kokoro install failed;[/red] [dim]using the system voice.[/dim]")
    else:
        try:
            declined.parent.mkdir(parents=True, exist_ok=True)
            declined.touch()
        except OSError:
            pass
        console.print("[dim]Using the system voice. Later: set voice_tts: kokoro in the config.[/dim]")


def run_auto(cfg, console, send: Send) -> None:
    ready = _prepare(cfg, console)
    if not ready:
        return
    stt, mic = ready
    if cfg.get("voice_tts", "auto") == "auto":
        _offer_kokoro(console)
    with console.status("[dim]loading the voice…[/dim]"):
        speaker = SpeechQueue(cfg.get("voice_tts", "auto"), cfg.get("voice_tts_voice"),
                              cfg.get("voice_tts_rate"), speed=cfg.get("voice_tts_speed"),
                              note=lambda m: console.print(f"[dim]{m}[/dim]"))
    if speaker.engine == "kokoro":
        console.print(f"[dim]voice: Kokoro {speaker._kokoro.voice}[/dim]")
    style = cfg.get("voice_reply_style") or None
    if not speaker.available:
        console.print("[yellow]No text-to-speech found on this system[/yellow] "
                      "[dim](Linux: sudo apt install espeak-ng). Replies will be text only.[/dim]")
    import webrtcvad
    vad = webrtcvad.Vad(int(cfg.get("voice_vad_aggressiveness", 2)))
    ep = Endpointer(end_ms=int(cfg.get("voice_silence_ms", 800)))
    max_chars = int(cfg.get("voice_max_spoken_chars", 600))

    console.print("[bold]voice auto[/bold] — just talk; a pause sends it and the answer is read aloud. "
                  "Esc or Space skips the reading; Esc leaves (or say \"stop voice mode\").")
    status = _StatusLine()

    def approver_wrap(approver):
        def wrapped(name, args):
            status.clear()
            speaker.wait()
            speaker.say("I need your approval on screen.")
            speaker.wait(10)
            return approver(name, args)
        return wrapped

    try:
        with open_keys() as keys:
            mic.resume()
            level = 0.0
            while True:
                typed = keys.get(0.0)
                if ESC in typed:
                    break
                frame = mic.read(0.03)
                if frame is None:
                    continue
                level = max(level * 0.8, peak_level(frame))
                try:
                    speech = vad.is_speech(frame, 16000)
                except Exception:
                    speech = False
                utterance = ep.push(frame, speech)
                status.show(("● hearing " if ep.triggered else "🎙  listening ") + _meter(level))
                if utterance is None:
                    continue

                mic.pause()
                status.show("… transcribing", force=True)
                text = stt.transcribe(utterance)
                status.clear()
                if not text:
                    mic.resume()
                    continue
                if _EXIT_PHRASES.match(text):
                    break
                console.print(f"[bold green]>[/bold green] {text}")
                # Sentences are spoken as the answer is written, not after it.
                stream = SentenceStream(max_chars)
                t0 = time.monotonic()
                first = {"at": None}

                def on_text(piece):
                    for sentence in stream.feed(piece):
                        if first["at"] is None:
                            first["at"] = time.monotonic() - t0
                        speaker.say(sentence)

                with keys.suspended():
                    reply = send(text, approver_wrap=approver_wrap, on_text=on_text, style=style)
                for sentence in stream.finish():
                    speaker.say(sentence)
                debug(f"reply chars={len(reply or '')} spoken chars={stream.spoken} "
                      f"first sentence at {first['at']} s, answer done at {time.monotonic() - t0:.1f} s "
                      f"tts={speaker.available}")
                if speaker.busy():
                    # Esc here only skips the reading; Esc while listening leaves.
                    while speaker.busy():
                        status.show("🔊 speaking — Space/Esc to skip")
                        k = keys.get(0.05)
                        if ESC in k or " " in k:
                            debug(f"skip key pressed: {k!r}")
                            speaker.stop()
                            break
                    status.clear()
                    time.sleep(0.25)   # let the room go quiet before listening again
                keys.drain()
                ep.reset()
                mic.resume()
    except KeyboardInterrupt:
        pass
    finally:
        status.clear()
        speaker.close()
        mic.close()
    console.print("[dim]voice mode off[/dim]")
