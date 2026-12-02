"""The optional voice packages: which are missing, and installing them on request."""

import importlib
import importlib.util
import subprocess
import sys
from typing import List

# import name -> pip requirement
PACKAGES = {
    "numpy": "numpy",
    "sounddevice": "sounddevice>=0.4.6",
    "faster_whisper": "faster-whisper>=1.0",
    "webrtcvad": "webrtcvad-wheels>=2.0.11",
}


def missing() -> List[str]:
    """pip requirements for the voice packages that aren't importable."""
    return [req for mod, req in PACKAGES.items() if importlib.util.find_spec(mod) is None]


def install(requirements: List[str]) -> bool:
    """pip-install into the interpreter gemma runs on. True on success."""
    cmd = [sys.executable, "-m", "pip", "install", *requirements]
    print(" ".join(cmd))
    ok = subprocess.call(cmd) == 0
    importlib.invalidate_caches()
    return ok


def ensure(console) -> bool:
    """True when voice can run; offers to install what's missing first."""
    need = missing()
    if not need:
        return True
    console.print(
        "[yellow]Voice mode needs a few packages that aren't installed:[/yellow] "
        f"{', '.join(need)}\n[dim]About 150 MB, plus a speech model (75-500 MB) downloaded "
        "on first use. Everything runs on this computer.[/dim]"
    )
    try:
        ans = console.input("Install them now? [y/N] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    if ans not in ("y", "yes"):
        console.print('[dim]Later: pip install "local-intelligence[voice]"[/dim]')
        return False
    if not install(need) or missing():
        console.print("[red]Install failed.[/red] "
                      "[dim]On Linux, sounddevice also needs the PortAudio library "
                      "(sudo apt install libportaudio2).[/dim]")
        return False
    return True
