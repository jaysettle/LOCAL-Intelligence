"""Speech to text with faster-whisper, on the GPU when it works and the CPU when not.

`voice_stt_model: auto` picks small.en on an NVIDIA GPU and base.en on the CPU:
on the CPU small.en is accurate but too slow to keep up with live dictation.
The GPU path needs CUDA 12's cuBLAS and cuDNN 9 libraries; when they aren't
there, loading fails and this falls back to the CPU instead of giving up.
"""

import os
import sys
import threading
from typing import Callable, Optional

from .audio import SAMPLE_RATE

# Whisper's well-known inventions on silence and noise. Dropped only when they
# are the WHOLE transcript.
_HALLUCINATIONS = {
    "", ".", "you", "thank you.", "thank you", "thanks for watching!", "thanks for watching.",
    "bye.", "bye", "so", "uh", "um", "hmm",
}


def _add_cuda_dll_dirs() -> None:
    """Windows: make pip-installed CUDA libraries (nvidia-cublas-cu12, nvidia-cudnn-cu12)
    findable. CTranslate2 loads them by name, which searches PATH."""
    if sys.platform != "win32":
        return
    for base in sys.path:
        nv = os.path.join(base, "nvidia")
        if not os.path.isdir(nv):
            continue
        for lib in ("cublas", "cudnn", "cuda_runtime"):
            bin_dir = os.path.join(nv, lib, "bin")
            if os.path.isdir(bin_dir):
                os.environ["PATH"] = bin_dir + os.pathsep + os.environ.get("PATH", "")
                try:
                    os.add_dll_directory(bin_dir)
                except (OSError, AttributeError):
                    pass


def _cuda_devices() -> int:
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count()
    except Exception:
        return 0


def _model_name(choice: str, device: str, language: str) -> str:
    if choice and choice != "auto":
        return choice
    name = "small" if device == "cuda" else "base"
    return f"{name}.en" if (language or "en").startswith("en") else name


class Transcriber:
    def __init__(self, model: str = "auto", device: str = "auto", language: str = "en",
                 note: Callable[[str], None] = print):
        self.choice = model or "auto"
        self.want_device = device or "auto"
        self.language = language or None
        self.note = note
        self.model = None
        self.device = None
        self.name = None
        self._lock = threading.Lock()   # one transcription at a time

    def load(self) -> None:
        import logging
        import numpy as np
        try:
            import ctranslate2
            ctranslate2.set_log_level(logging.ERROR)   # no "try the MPS backend" tips
        except Exception:
            pass
        os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
        # Windows without Developer Mode: a screenful of "no symlinks" advice per
        # model; the cache works anyway. Also huggingface_hub's warning that the
        # progress bars we just turned off can't be turned on, and the
        # unauthenticated-requests note (the models are public).
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
        import warnings
        warnings.filterwarnings("ignore", message=".*progress bars.*")
        warnings.filterwarnings("ignore", message=".*cache-system uses symlinks.*")
        logging.getLogger("huggingface_hub").setLevel(logging.ERROR)
        from faster_whisper import WhisperModel

        if self.want_device in ("auto", "cuda") and _cuda_devices() > 0:
            _add_cuda_dll_dirs()
            name = _model_name(self.choice, "cuda", self.language)
            try:
                model = WhisperModel(name, device="cuda", compute_type="float16")
                # The CUDA libraries load lazily: run once so a missing cuDNN shows up now.
                list(model.transcribe(np.zeros(SAMPLE_RATE // 2, dtype=np.float32), language="en")[0])
                self.model, self.device, self.name = model, "cuda", name
                return
            except Exception as e:
                if self.want_device == "cuda":
                    raise
                first = str(e).strip().splitlines()[0] if str(e).strip() else type(e).__name__
                self.note(f"GPU speech recognition unavailable ({first[:120]}); using the CPU.")
        name = _model_name(self.choice, "cpu", self.language)
        self.model = WhisperModel(name, device="cpu", compute_type="int8")
        self.device, self.name = "cpu", name

    def transcribe(self, pcm: bytes, fast: bool = False) -> str:
        """Text for 16 kHz int16 mono audio. `fast` = greedy, for live partials."""
        import numpy as np

        if not pcm:
            return ""
        audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        with self._lock:
            segments, _info = self.model.transcribe(
                audio,
                language=self.language,
                beam_size=1 if fast else 5,
                condition_on_previous_text=False,
                without_timestamps=True,
            )
            kept = [s.text.strip() for s in segments
                    if not (s.no_speech_prob > 0.6 and s.avg_logprob < -1.0)]
        text = " ".join(t for t in kept if t).strip()
        return "" if text.lower() in _HALLUCINATIONS else text


def peak_level(pcm: bytes) -> float:
    """0..1 loudness of a frame, for the level meter."""
    try:
        import numpy as np
        a = np.frombuffer(pcm, dtype=np.int16)
        return float(np.abs(a).max()) / 32768.0 if a.size else 0.0
    except Exception:
        return 0.0


def seconds(pcm: Optional[bytes]) -> float:
    return len(pcm or b"") / (SAMPLE_RATE * 2)
