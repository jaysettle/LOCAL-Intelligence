"""Microphone input: 16 kHz mono int16, delivered as 30 ms frames.

That format is what both webrtcvad (10/20/30 ms frames at 8-48 kHz) and whisper
(16 kHz) want, so nothing is resampled. The stream stays open for the whole
voice session and is paused rather than closed between turns: opening a device
can take a noticeable moment, and a paused stream simply drops its frames.
"""

import queue
import time
from typing import Optional

SAMPLE_RATE = 16000
FRAME_MS = 30
FRAME_SAMPLES = SAMPLE_RATE * FRAME_MS // 1000   # 480
BYTES_PER_SECOND = SAMPLE_RATE * 2


class Mic:
    def __init__(self, device=None):
        self.device = device
        self._q: "queue.Queue[bytes]" = queue.Queue()
        self._stream = None
        self.paused = False

    def start(self) -> None:
        import sounddevice as sd

        def callback(indata, frames, time_info, status):  # audio thread
            if not self.paused:
                self._q.put(bytes(indata))

        # macOS often fails the FIRST open of the built-in mic with PortAudio
        # error -9986 ("Unspecified Audio Hardware Error") and succeeds right
        # after (reproduced on an M4 MacBook Air), so try a few times.
        last = None
        for attempt in range(3):
            try:
                self._stream = sd.RawInputStream(
                    samplerate=SAMPLE_RATE, channels=1, dtype="int16",
                    blocksize=FRAME_SAMPLES, device=self.device, callback=callback,
                )
                self._stream.start()
                return
            except Exception as e:
                last = e
                self.close()
                time.sleep(0.3)
        raise last

    def read(self, timeout: float = 0.05) -> Optional[bytes]:
        try:
            return self._q.get(timeout=timeout)
        except queue.Empty:
            return None

    def clear(self) -> None:
        while True:
            try:
                self._q.get_nowait()
            except queue.Empty:
                return

    def pause(self) -> None:
        self.paused = True
        self.clear()

    def resume(self) -> None:
        self.clear()
        self.paused = False

    def close(self) -> None:
        # stop() and close() separately: a stream that failed to start raises
        # on stop(), and skipping close() then leaves it holding the device,
        # which made every retry fail too.
        if self._stream is not None:
            for step in (self._stream.stop, self._stream.close):
                try:
                    step()
                except Exception:
                    pass
            self._stream = None


def describe_input_device(device=None) -> str:
    """Name of the microphone that will be used, for the banner."""
    try:
        import sounddevice as sd
        info = sd.query_devices(device, "input")
        return str(info.get("name", "default microphone"))
    except Exception:
        return "default microphone"
