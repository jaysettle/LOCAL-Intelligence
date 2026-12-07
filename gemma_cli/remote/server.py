"""The web server behind /remote: one page, an event stream, and a few POSTs.

Standard library only (ThreadingHTTPServer). It listens on 127.0.0.1 and is put
on the tailnet with `tailscale serve`, which adds HTTPS (phones only let a page
use the microphone over HTTPS) and keeps it off the public internet. Without
Tailscale it listens on the machine's LAN address over plain HTTP: typing and the
phone keyboard's own dictation still work, the hold-to-talk button doesn't.

Every request needs the access key, from the link (?k=...) once, then a cookie.
"""

import io
import json
import socketserver
import queue
import secrets
import threading
import time
import wave
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

from .page import PAGE

COOKIE = "gemma_remote"


def wav_bytes(samples, sample_rate: int) -> bytes:
    """float32 samples in -1..1 -> a 16-bit mono WAV file."""
    import numpy as np
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(sample_rate))
        w.writeframes(pcm)
    return buf.getvalue()


def audio_clip(samples, sample_rate: int):
    """(bytes, extension, content type) for a spoken sentence: AAC in MP4 when
    PyAV can encode it (about 1/8 the size of WAV, which matters over a phone
    connection), else WAV."""
    try:
        import av
        import numpy as np
        buf = io.BytesIO()
        with av.open(buf, "w", format="mp4") as out:
            st = out.add_stream("aac", rate=int(sample_rate))
            st.bit_rate = 48000
            st.layout = "mono"
            frame = av.AudioFrame.from_ndarray(np.asarray(samples, dtype="float32").reshape(1, -1),
                                               format="fltp", layout="mono")
            frame.sample_rate = int(sample_rate)
            for pkt in st.encode(frame):
                out.mux(pkt)
            for pkt in st.encode(None):
                out.mux(pkt)
        return buf.getvalue(), "m4a", "audio/mp4"
    except Exception:
        return wav_bytes(samples, sample_rate), "wav", "audio/wav"


MAX_IMAGES = 4
MAX_IMAGE_BYTES = 15 * 1024 * 1024


def save_images(data_urls) -> List[str]:
    """Images from the phone (data: URLs) -> temporary files for the turn.
    Anything that isn't a base64 image, or is too big, is dropped."""
    import base64
    import binascii
    import tempfile
    paths: List[str] = []
    for url in (data_urls if isinstance(data_urls, list) else [])[:MAX_IMAGES]:
        if not isinstance(url, str) or not url.startswith("data:image/") or ";base64," not in url:
            continue
        head, b64 = url.split(",", 1)
        ext = head[len("data:image/"):].split(";", 1)[0].lower()
        ext = {"jpeg": "jpg", "png": "png", "webp": "webp", "gif": "gif"}.get(ext)
        if ext is None or len(b64) > MAX_IMAGE_BYTES * 4 // 3 + 4:
            continue
        try:
            raw = base64.b64decode(b64, validate=True)
        except (binascii.Error, ValueError):
            continue
        fd, path = tempfile.mkstemp(prefix="gemma-phone-", suffix="." + ext)
        with open(fd, "wb") as f:
            f.write(raw)
        paths.append(path)
    return paths


class Hub:
    """What the page and the session share: queued prompts from the phone,
    events going out to every open page, audio clips, pending approvals."""

    def __init__(self, key: str):
        self.key = key
        self.prompts: "queue.Queue[Dict[str, Any]]" = queue.Queue()
        self._clients: List["queue.Queue[str]"] = []
        self._lock = threading.Lock()
        self.audio: Dict[str, bytes] = {}
        self._audio_order: List[str] = []
        self.approvals: Dict[str, Dict[str, Any]] = {}
        self.history: Callable[[], List[Dict[str, str]]] = lambda: []
        self.state: Dict[str, Any] = {"busy": False, "mic": False, "tts": False, "folder": "", "model": ""}
        self.cancel: Optional[threading.Event] = None
        self.transcribe: Optional[Callable[[bytes], str]] = None
        self.on_settings: Optional[Callable[[Dict[str, Any]], None]] = None

    # --- events out -------------------------------------------------------
    def subscribe(self) -> "queue.Queue[str]":
        q: "queue.Queue[str]" = queue.Queue()
        with self._lock:
            self._clients.append(q)
        return q

    def unsubscribe(self, q) -> None:
        with self._lock:
            if q in self._clients:
                self._clients.remove(q)

    def publish(self, event: Dict[str, Any]) -> None:
        data = json.dumps(event, default=str)
        with self._lock:
            for q in self._clients:
                q.put(data)

    def clients(self) -> int:
        with self._lock:
            return len(self._clients)

    def add_audio(self, data: bytes, ctype: str = "audio/wav") -> str:
        clip = secrets.token_hex(8)
        with self._lock:
            self.audio[clip] = (data, ctype)
            self._audio_order.append(clip)
            while len(self._audio_order) > 200:          # keep memory bounded
                self.audio.pop(self._audio_order.pop(0), None)
        return clip

    # --- approvals --------------------------------------------------------
    def ask_approval(self, name: str, preview: str, timeout: float = 600) -> bool:
        aid = secrets.token_hex(6)
        slot = {"event": threading.Event(), "ok": False}
        self.approvals[aid] = slot
        self.publish({"type": "approve", "id": aid, "name": name, "preview": preview})
        answered = slot["event"].wait(timeout)
        self.approvals.pop(aid, None)
        self.publish({"type": "approved", "id": aid, "ok": bool(answered and slot["ok"])})
        return bool(answered and slot["ok"])


def _handler(hub: Hub):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):          # keep the terminal clean
            pass

        # --- helpers ------------------------------------------------------
        def _authed(self) -> bool:
            q = parse_qs(urlparse(self.path).query)
            if q.get("k", [""])[0] == hub.key:
                return True
            jar = cookies.SimpleCookie(self.headers.get("Cookie", ""))
            return COOKIE in jar and secrets.compare_digest(jar[COOKIE].value, hub.key)

        def _send(self, code: int, body: bytes, ctype: str, extra: Optional[Dict[str, str]] = None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code: int = 200):
            self._send(code, json.dumps(obj).encode(), "application/json")

        def _body(self) -> bytes:
            n = int(self.headers.get("Content-Length") or 0)
            return self.rfile.read(n) if n else b""

        # --- routes -------------------------------------------------------
        def do_GET(self):
            path = urlparse(self.path).path
            if not self._authed():
                self._send(403, b"This link needs its access key. Run /remote in gemma for a fresh link.",
                           "text/plain; charset=utf-8")
                return
            if path in ("/", "/index.html"):
                self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8",
                           {"Set-Cookie": f"{COOKIE}={hub.key}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Strict"})
            elif path == "/events":
                self._events()
            elif path.startswith("/audio/"):
                clip = hub.audio.get(path.rsplit("/", 1)[-1].split(".", 1)[0])
                if clip is None:
                    self._send(404, b"", "text/plain")
                else:
                    self._send(200, clip[0], clip[1])
            else:
                self._send(404, b"", "text/plain")

        def do_POST(self):
            path = urlparse(self.path).path
            if not self._authed():
                self._json({"error": "forbidden"}, 403)
                return
            if path == "/send":
                try:
                    d = json.loads(self._body() or b"{}")
                except ValueError:
                    d = {}
                text = (d.get("text") or "").strip()
                images = save_images(d.get("images"))
                if text or images:
                    item = {"text": text, "spoken": bool(d.get("spoken"))}
                    if images:
                        item["images"] = images
                    # spoken: from hands-free conversation, so ask for a short spoken answer
                    hub.prompts.put(item)
                self._json({"queued": bool(text or images)})
            elif path == "/stop":
                if hub.cancel is not None:
                    hub.cancel.set()
                self._json({"ok": True})
            elif path == "/approve":
                try:
                    d = json.loads(self._body() or b"{}")
                except ValueError:
                    d = {}
                slot = hub.approvals.get(str(d.get("id")))
                if slot:
                    slot["ok"] = bool(d.get("ok"))
                    slot["event"].set()
                self._json({"ok": bool(slot)})
            elif path == "/settings":
                try:
                    d = json.loads(self._body() or b"{}")
                except ValueError:
                    d = {}
                changed = {}
                if isinstance(d.get("thinking"), bool) and "thinking" in hub.state:
                    changed["thinking"] = d["thinking"]
                if changed:
                    hub.state.update(changed)
                    if hub.on_settings is not None:
                        hub.on_settings(changed)
                    hub.publish({"type": "settings", **changed})
                self._json({"ok": True, **changed})
            elif path == "/transcribe":
                data = self._body()
                if hub.transcribe is None:
                    self._json({"error": "speech recognition is not installed on this computer"}, 503)
                    return
                try:
                    self._json({"text": hub.transcribe(data)})
                except Exception as e:
                    self._json({"error": f"couldn't understand the recording ({e})"}, 500)
            else:
                self._json({"error": "not found"}, 404)

        def _events(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            q = hub.subscribe()
            try:
                hello = {"type": "hello", "history": hub.history(), **hub.state}
                self.wfile.write(f"data: {json.dumps(hello, default=str)}\n\n".encode())
                self.wfile.flush()
                while True:
                    try:
                        data = q.get(timeout=15)
                        self.wfile.write(f"data: {data}\n\n".encode())
                    except queue.Empty:
                        self.wfile.write(b": keep-alive\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            finally:
                hub.unsubscribe(q)

    return Handler


class _Server(ThreadingHTTPServer):
    allow_reuse_address = True

    def server_bind(self):
        # HTTPServer.server_bind looks up this machine's full DNS name, which
        # can take half a minute on a laptop; nothing here uses it.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def handle_error(self, request, client_address):
        # A phone dropping its connection (screen lock, app switch) is normal;
        # don't print a traceback into the session for it.
        import sys
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)


class RemoteServer:
    def __init__(self, hub: Hub, host: str = "127.0.0.1", port: int = 0):
        self.hub = hub
        self.httpd = _Server((host, port), _handler(hub))
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True, name="gemma-remote")

    def start(self) -> "RemoteServer":
        self._thread.start()
        return self

    def stop(self) -> None:
        self.hub.publish({"type": "bye"})
        time.sleep(0.1)
        self.httpd.shutdown()
        self.httpd.server_close()
