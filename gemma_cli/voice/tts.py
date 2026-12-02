"""Read text aloud with the operating system's own voice.

No packages and no downloads: Windows uses System.Speech (SAPI) through
PowerShell, macOS uses `say`, Linux uses espeak-ng / espeak / spd-say if one is
installed. Each runs as a child process, so speech can be cut off mid-sentence
(Esc or Space while it talks) by ending that process.
"""

import os
import shutil
import subprocess
import sys
import time
from typing import List, Optional


def debug(msg: str) -> None:
    """GEMMA_VOICE_DEBUG=1 appends voice events to .gemma/voice-debug.log in the working folder."""
    if not os.environ.get("GEMMA_VOICE_DEBUG"):
        return
    try:
        os.makedirs(".gemma", exist_ok=True)
        with open(os.path.join(".gemma", "voice-debug.log"), "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except OSError:
        pass

_PS_SCRIPT = (
    "[Console]::InputEncoding = [Text.Encoding]::UTF8; "
    "Add-Type -AssemblyName System.Speech; "
    "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
    "{voice}{rate}"
    "$s.Speak([Console]::In.ReadToEnd())"
)


def _ps_quote(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def build_command(engine: str, voice: Optional[str] = None, rate: Optional[int] = None) -> Optional[List[str]]:
    """The command that reads stdin aloud, or None if the engine isn't usable here.

    rate: words per minute on macOS/Linux; -10..10 on Windows.
    """
    if engine == "sapi":
        ps = shutil.which("powershell") or shutil.which("pwsh")
        if not ps:
            return None
        script = _PS_SCRIPT.format(
            voice=f"$s.SelectVoice({_ps_quote(voice)}); " if voice else "",
            rate=f"$s.Rate = {int(rate)}; " if rate is not None else "",
        )
        return [ps, "-NoProfile", "-NonInteractive", "-Command", script]
    if engine == "say":
        if not shutil.which("say"):
            return None
        cmd = ["say"]
        if voice:
            cmd += ["-v", voice]
        if rate:
            cmd += ["-r", str(int(rate))]
        return cmd + ["-f", "-"]
    if engine in ("espeak-ng", "espeak"):
        exe = shutil.which(engine)
        if not exe:
            return None
        cmd = [exe]
        if voice:
            cmd += ["-v", voice]
        if rate:
            cmd += ["-s", str(int(rate))]
        return cmd + ["--stdin"]
    return None


def pick_engine(choice: str = "auto") -> Optional[str]:
    if choice and choice not in ("auto", "system"):
        return choice
    if choice != "system":
        try:
            from . import kokoro
            if kokoro.installed():
                return "kokoro"
        except Exception:
            pass
    if sys.platform == "win32":
        return "sapi"
    if sys.platform == "darwin":
        return "say"
    for exe in ("espeak-ng", "espeak"):
        if shutil.which(exe):
            return exe
    return None


_PS_LOOP = (
    "[Console]::InputEncoding = [Text.Encoding]::UTF8; "
    "Add-Type -AssemblyName System.Speech; "
    "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
    "{voice}{rate}"
    "while (($l = [Console]::In.ReadLine()) -ne $null) {{ "
    "if ($l) {{ $s.Speak($l) }}; [Console]::Out.WriteLine('.'); [Console]::Out.Flush() }}"
)


class SpeechQueue:
    """Says sentences one after another as they arrive, on a background thread,
    so the first sentence of an answer is spoken while the rest is still being
    written.

    Windows keeps one PowerShell/SAPI process running for the whole voice
    session (starting PowerShell takes about a second, too slow per sentence);
    it reads a line, speaks it and answers "." when done. macOS and Linux start
    `say` / espeak per sentence, which is quick. stop() empties the queue and
    cuts off the sentence being spoken.
    """

    def __init__(self, engine: str = "auto", voice: Optional[str] = None, rate: Optional[int] = None,
                 speed: Optional[float] = None, note=None):
        import queue
        import threading

        self.engine = pick_engine(engine)
        self._kokoro = None
        self._play_until = 0.0
        if self.engine == "kokoro":
            try:
                from .kokoro import KokoroVoice
                self._kokoro = KokoroVoice(voice, speed)
                self._kokoro.load()
                self.cmd = ["kokoro"]
            except Exception as e:
                debug(f"kokoro failed to load: {e!r}")
                if note:
                    note(f"Kokoro voice unavailable ({e}); using the system voice.")
                self._kokoro = None
                self.engine, voice = pick_engine("system"), None
        if self._kokoro is None:
            self.cmd = build_command(self.engine, voice, rate) if self.engine else None
        self._voice, self._rate = voice, rate
        self._q: "queue.Queue[str]" = queue.Queue()
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None   # the sentence being spoken (say/espeak)
        self._ps: Optional[subprocess.Popen] = None     # the long-running SAPI process
        self._gen = 0                                   # bumped by stop(): drop what was queued
        if self.cmd:
            if self.engine == "sapi":
                self._start_ps()
            threading.Thread(target=self._worker, daemon=True, name="gemma-speech").start()

    @property
    def available(self) -> bool:
        return self.cmd is not None

    def _start_ps(self) -> None:
        ps = self.cmd[0]
        script = _PS_LOOP.format(
            voice=f"$s.SelectVoice({_ps_quote(self._voice)}); " if self._voice else "",
            rate=f"$s.Rate = {int(self._rate)}; " if self._rate is not None else "",
        )
        self._ps = subprocess.Popen(
            [ps, "-NoProfile", "-NonInteractive", "-Command", script],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    def say(self, sentence: str) -> None:
        if self.cmd and sentence and sentence.strip():
            self._q.put((self._gen, " ".join(sentence.split())))

    def busy(self) -> bool:
        # queued, being made, or still playing (Kokoro plays in the background)
        return self._q.unfinished_tasks > 0 or time.monotonic() < self._play_until

    def wait(self, timeout: float = 60.0) -> None:
        end = time.monotonic() + timeout
        while self.busy() and time.monotonic() < end:
            time.sleep(0.05)

    def _speak_one(self, sentence: str, gen: int) -> None:
        if self._kokoro is not None:
            import sounddevice as sd
            # Made while the previous sentence is still playing, so there's no gap.
            audio, sr = self._kokoro.synth(sentence)
            while time.monotonic() < self._play_until and gen == self._gen:
                time.sleep(0.01)
            if gen != self._gen:
                return
            sd.play(audio, sr)
            self._play_until = time.monotonic() + len(audio) / sr + 0.05
            return
        if self.engine == "sapi":
            with self._lock:
                if self._ps is None or self._ps.poll() is not None:
                    self._start_ps()
                ps = self._ps
            try:
                ps.stdin.write((sentence + "\n").encode("utf-8"))
                ps.stdin.flush()
                ps.stdout.readline()          # "." once it has been said (or "" if killed)
            except (OSError, ValueError):
                pass
            return
        with self._lock:
            self._proc = subprocess.Popen(self.cmd, stdin=subprocess.PIPE,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            proc = self._proc
        try:
            proc.stdin.write(sentence.encode("utf-8"))
            proc.stdin.close()
        except OSError:
            pass
        proc.wait()

    def _worker(self) -> None:
        while True:
            gen, sentence = self._q.get()
            if gen == self._gen:
                started = time.monotonic()
                try:
                    self._speak_one(sentence, gen)
                except Exception as e:
                    debug(f"speech failed: {e!r}")
                debug(f"said {len(sentence)} chars in {time.monotonic() - started:.1f}s")
            self._q.task_done()

    def stop(self) -> None:
        """Drop everything queued and cut off the current sentence."""
        self._gen += 1
        if self._kokoro is not None and self._play_until:
            self._play_until = 0.0
            try:
                import sounddevice as sd
                sd.stop()
            except Exception:
                pass
        with self._lock:
            for p in (self._proc, self._ps if self.busy() else None):   # an idle SAPI process stays
                if p is not None and p.poll() is None:
                    p.kill()
            if self._ps is not None and self._ps.poll() is not None:
                self._ps = None
        while True:
            try:
                self._q.get_nowait()
            except Exception:
                break
            self._q.task_done()

    def close(self) -> None:
        self.stop()
        if self._ps is not None:
            try:
                self._ps.kill()
            except Exception:
                pass
