"""Kokoro: a natural-sounding voice that runs on this computer.

An 82M-parameter speech model (Apache 2.0) run with onnxruntime through the
kokoro-onnx package. The int8 model is used: about 90 MB, roughly 4x faster than
the full one on a CPU and nearly as good — on an M4 MacBook Air a sentence takes
about a second to make, so speech still starts while the answer is being written.

The model files are downloaded once into gemma's config folder. Voices are named
like af_heart: a/b = American/British English, f/m = female/male.
"""

import os
import threading
from pathlib import Path
from typing import Callable, Optional, Tuple

from ..config import config_dir
from .tts import debug

PACKAGES = {"kokoro_onnx": "kokoro-onnx>=0.4"}
_RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
FILES = {"model": "kokoro-v1.0.int8.onnx", "voices": "voices-v1.0.bin"}
DEFAULT_VOICE = "af_heart"
DOWNLOAD_MB = 120


def model_dir() -> Path:
    return config_dir() / "kokoro"


def installed() -> bool:
    import importlib.util
    if any(importlib.util.find_spec(m) is None for m in PACKAGES):
        return False
    return all((model_dir() / f).is_file() for f in FILES.values())


def install(note: Callable[[str], None] = print) -> bool:
    """pip-install kokoro-onnx and download the model. True when ready."""
    import importlib.util
    from . import deps

    need = [req for mod, req in PACKAGES.items() if importlib.util.find_spec(mod) is None]
    if need and not deps.install(need):
        return False
    import requests

    d = model_dir()
    d.mkdir(parents=True, exist_ok=True)
    for name in FILES.values():
        dest = d / name
        if dest.is_file():
            continue
        note(f"downloading {name}…")
        tmp = dest.with_suffix(dest.suffix + ".part")
        try:
            with requests.get(_RELEASE + name, stream=True, timeout=60) as r:
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
            os.replace(tmp, dest)
        except Exception as e:
            note(f"download failed: {e}")
            try:
                tmp.unlink()
            except OSError:
                pass
            return False
    return installed()


def _lang(voice: str) -> str:
    return "en-gb" if voice[:1] == "b" else "en-us"


class KokoroVoice:
    """Turns a sentence into audio (float32 samples, sample rate)."""

    def __init__(self, voice: Optional[str] = None, speed: Optional[float] = None):
        self.voice = voice or DEFAULT_VOICE
        self.speed = float(speed or 1.0)
        self._k = None
        self._lock = threading.Lock()

    def load(self) -> None:
        from kokoro_onnx import Kokoro
        d = model_dir()
        self._k = Kokoro(str(d / FILES["model"]), str(d / FILES["voices"]))
        if self.voice not in self._k.get_voices():
            debug(f"kokoro: unknown voice {self.voice!r}, using {DEFAULT_VOICE}")
            self.voice = DEFAULT_VOICE
        self.synth("Ready.")          # the first run is slow; get it out of the way

    def synth(self, text: str) -> Tuple["object", int]:
        with self._lock:
            return self._k.create(text, voice=self.voice, speed=self.speed, lang=_lang(self.voice))
