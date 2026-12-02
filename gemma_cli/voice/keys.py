"""Keyboard input while voice mode runs: single keys without Enter, and the space bar.

A terminal is sent key PRESSES, never releases, so "hold space to talk" needs
help:
- Windows: GetAsyncKeyState reports whether space is physically down right now.
  A space has to arrive in this console's own input first, so holding space in
  another window never starts a recording.
- macOS/Linux: the only signal is the stream of auto-repeated spaces a held key
  produces. Repeats arriving soon after the first press mean "held", and the
  repeats stopping means "released". No repeats means it was a tap, and then a
  second tap ends the recording.
SpaceTracker is that decision, kept free of I/O so it can be tested.
"""

import contextlib
import os
import sys
import time
from typing import Callable, Optional

ESC = "\x1b"


class SpaceTracker:
    """Decides when a push-to-talk recording that began with a space press is over."""

    HOLD_WINDOW = 0.8   # repeats must start within this long for it to be a hold
    REPEAT_GAP = 0.2    # spaces closer than this are auto-repeats of one press
    RELEASE_GAP = 0.3   # hold (no probe): this long without a repeat = released

    def __init__(self, now: float, key_down: Optional[Callable[[], bool]] = None):
        self.start = now
        self.last = now
        self.key_down = key_down
        self.mode: Optional[str] = None   # "hold" | "tap"
        self.done = False
        if key_down is not None:
            self.mode = "hold" if key_down() else "tap"

    def on_space(self, now: float) -> None:
        gap = now - self.last
        self.last = now
        if self.mode == "hold":
            return                         # auto-repeat while held
        if self.mode == "tap":
            if gap > self.REPEAT_GAP:      # a new press, not a repeat
                self.done = True
            return
        # Undecided (no probe): the first repeat of a held key arrives after the
        # OS's initial repeat delay (~0.25-0.5 s on macOS), so any space inside
        # the hold window means "held". A quick double tap lands here too and
        # simply ends RELEASE_GAP later, when no more spaces come.
        if now - self.start <= self.HOLD_WINDOW:
            self.mode = "hold"
        else:
            self.done = True

    def tick(self, now: float) -> None:
        if self.key_down is not None:
            if self.mode == "hold" and not self.key_down():
                self.done = True
            return
        if self.mode is None and now - self.start > self.HOLD_WINDOW:
            self.mode = "tap"
        elif self.mode == "hold" and now - self.last > self.RELEASE_GAP:
            self.done = True


class _PosixKeys:
    def __init__(self):
        self.fd = sys.stdin.fileno()
        self._saved = None

    def __enter__(self):
        import termios
        import tty
        self._saved = termios.tcgetattr(self.fd)
        tty.setcbreak(self.fd)
        return self

    def __exit__(self, *exc):
        self._restore()

    def _restore(self):
        if self._saved is not None:
            import termios
            termios.tcsetattr(self.fd, termios.TCSADRAIN, self._saved)

    @contextlib.contextmanager
    def suspended(self):
        """Normal line input (for prompts and agent turns) inside voice mode."""
        import tty
        self._restore()
        try:
            yield
        finally:
            tty.setcbreak(self.fd)

    def get(self, timeout: float = 0.03) -> str:
        """Characters typed since the last call ('' if none). An escape
        SEQUENCE (arrow keys etc.) comes back as '' so only a bare Esc is Esc."""
        import select
        if not select.select([self.fd], [], [], timeout)[0]:
            return ""
        data = os.read(self.fd, 64).decode("utf-8", "ignore")
        if data.startswith(ESC) and len(data) > 1:
            return ""
        return data

    def drain(self) -> None:
        while self.get(0):
            pass

    key_down = None   # no physical key state on POSIX terminals


class _WinKeys:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    @contextlib.contextmanager
    def suspended(self):
        yield

    def get(self, timeout: float = 0.03) -> str:
        import msvcrt
        end = time.monotonic() + timeout
        while not msvcrt.kbhit():
            if time.monotonic() >= end:
                return ""
            time.sleep(0.01)
        out = []
        while msvcrt.kbhit():
            ch = msvcrt.getwch()
            if ch in ("\x00", "\xe0"):     # arrow / function key: swallow its second half
                msvcrt.getwch()
                continue
            out.append(ch)
        return "".join(out)

    def drain(self) -> None:
        import msvcrt
        while msvcrt.kbhit():
            msvcrt.getwch()

    @staticmethod
    def key_down() -> bool:
        import ctypes
        return bool(ctypes.windll.user32.GetAsyncKeyState(0x20) & 0x8000)


def open_keys():
    return _WinKeys() if sys.platform == "win32" else _PosixKeys()
