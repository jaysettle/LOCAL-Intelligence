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
    if sys.platform == "win32":
        return "sapi"
    if sys.platform == "darwin":
        return "say"
    for exe in ("espeak-ng", "espeak"):
        if shutil.which(exe):
            return exe
    return None


class Speaker:
    def __init__(self, engine: str = "auto", voice: Optional[str] = None, rate: Optional[int] = None):
        self.engine = pick_engine(engine)
        self.cmd = build_command(self.engine, voice, rate) if self.engine else None
        self._proc: Optional[subprocess.Popen] = None

    @property
    def available(self) -> bool:
        return self.cmd is not None

    def speak(self, text: str) -> None:
        """Start reading `text`; returns immediately."""
        self.stop()
        debug(f"speak engine={self.engine} chars={len(text)} cmd={self.cmd}")
        if not self.cmd or not text.strip():
            return
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
        self._started = time.monotonic()
        self._proc = subprocess.Popen(
            self.cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE, creationflags=flags,
        )
        try:
            self._proc.stdin.write(text.encode("utf-8"))
            self._proc.stdin.close()
        except OSError:
            pass

    def is_speaking(self) -> bool:
        if self._proc is None:
            return False
        code = self._proc.poll()
        if code is not None and not getattr(self, "_logged_exit", False):
            self._logged_exit = True
            err = b""
            try:
                err = self._proc.stderr.read() or b""
            except Exception:
                pass
            debug(f"speech ended exit={code} after {time.monotonic() - self._started:.1f}s "
                  f"stderr={err.decode('utf-8', 'ignore').strip()[:300]!r}")
        return code is None

    def stop(self) -> None:
        if self.is_speaking():
            debug(f"speech stopped early after {time.monotonic() - self._started:.1f}s")
            self._proc.terminate()
            try:
                self._proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self._proc = None
        self._logged_exit = False

    def say_and_wait(self, text: str) -> None:
        self.speak(text)
        if self._proc is not None:
            try:
                self._proc.wait(timeout=60)
            except subprocess.TimeoutExpired:
                self.stop()
