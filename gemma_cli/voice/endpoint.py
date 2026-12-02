"""Find where an utterance starts and ends in a stream of audio frames.

Pure logic, no audio library: each 30 ms frame arrives with a speech/no-speech
verdict (from webrtcvad in practice, from a list in the tests). Speech has to
last `start_ms` before it counts, so a cough or a click does not start a turn;
`pre_ms` of audio from just before that point is kept so the first syllable is
not clipped. The utterance ends after `end_ms` of silence, or at `max_ms`.
"""

from collections import deque
from typing import Optional


class Endpointer:
    def __init__(self, frame_ms: int = 30, start_ms: int = 150, end_ms: int = 800,
                 max_ms: int = 30000, pre_ms: int = 300, min_speech_ms: int = 250):
        self.frame_ms = frame_ms
        self._start_frames = max(1, start_ms // frame_ms)
        self._end_frames = max(1, end_ms // frame_ms)
        self._max_frames = max(1, max_ms // frame_ms)
        self._min_speech_frames = max(1, min_speech_ms // frame_ms)
        self._pre = deque(maxlen=max(self._start_frames, pre_ms // frame_ms))
        self.reset()

    def reset(self) -> None:
        self._pre.clear()
        self._run = 0            # consecutive speech frames while idle
        self.triggered = False   # inside an utterance
        self._frames = []
        self._silence = 0        # trailing silent frames inside an utterance
        self._speech = 0         # speech frames inside an utterance

    def push(self, frame: bytes, is_speech: bool) -> Optional[bytes]:
        """Feed one frame. Returns the utterance's audio when one has just ended."""
        if not self.triggered:
            self._pre.append(frame)
            self._run = self._run + 1 if is_speech else 0
            if self._run >= self._start_frames:
                self.triggered = True
                self._frames = list(self._pre)
                self._speech = self._run
                self._silence = 0
                self._pre.clear()
            return None

        self._frames.append(frame)
        if is_speech:
            self._speech += 1
            self._silence = 0
        else:
            self._silence += 1
        if self._silence >= self._end_frames or len(self._frames) >= self._max_frames:
            return self._finish()
        return None

    def _finish(self) -> Optional[bytes]:
        # Keep a little of the trailing silence (whisper likes a clean ending),
        # drop the rest.
        keep = len(self._frames) - max(0, self._silence - 5)
        frames, speech = self._frames[:keep], self._speech
        self.reset()
        if speech < self._min_speech_frames:
            return None
        return b"".join(frames)
