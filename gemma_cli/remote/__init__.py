"""/remote: hand the running session to your phone.

The terminal session keeps running on this computer, with the same folder, tools
and conversation; a web page on the phone becomes its keyboard, microphone and
speaker. Everything the phone asks for still happens HERE (files, shell), and the
terminal mirrors it. Enter or Esc in the terminal takes the session back.
"""

import io
import queue
import secrets
import threading
from typing import Callable, Dict, List, Optional

from ..config import config_dir

SPOKEN_STYLE_MARK = "\n\n(Spoken conversation:"


def access_key() -> str:
    """One key per computer, kept between runs so a link saved on the phone's
    home screen keeps working. Delete the file to revoke every saved link."""
    path = config_dir() / "remote-key"
    try:
        key = path.read_text(encoding="utf-8").strip()
        if len(key) >= 16:
            return key
    except OSError:
        pass
    key = secrets.token_urlsafe(18)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(key, encoding="utf-8")
    except OSError:
        pass
    return key


def transcript(messages: List[Dict]) -> List[Dict[str, str]]:
    """The conversation as the phone shows it: what you said, what it answered."""
    out = []
    for m in messages:
        role, text = m.get("role"), (m.get("content") or "").strip()
        if role not in ("user", "assistant") or not text:
            continue
        if role == "user":
            from ..recall import MARK
            for mark in (MARK, SPOKEN_STYLE_MARK):
                text = text.split(mark, 1)[0]
        out.append({"role": role, "text": text})
    return out[-200:]


def _qr(console, url: str) -> None:
    try:
        import qrcode
    except ImportError:
        console.print("[dim](pip install qrcode to get a scannable code here)[/dim]")
        return
    q = qrcode.QRCode(border=1)
    q.add_data(url)
    q.make(fit=True)
    buf = io.StringIO()
    q.print_ascii(out=buf, invert=True)
    console.print(buf.getvalue(), highlight=False, markup=False)


class _Speech:
    """Turns answer text into sentences for the phone, with Kokoro audio when
    it is installed here (the phone's own voice reads them otherwise)."""

    def __init__(self, hub, max_chars: int):
        from ..voice.speakable import SentenceStream
        self.hub = hub
        self.max_chars = max_chars
        self.stream = SentenceStream(max_chars)
        self.voice = None
        self._q: "queue.Queue" = queue.Queue()
        self._gen = 0
        threading.Thread(target=self._worker, daemon=True, name="gemma-remote-speech").start()

    def load_kokoro(self, cfg) -> None:
        try:
            from ..voice import kokoro
            if cfg.get("voice_tts", "auto") in ("auto", "kokoro") and kokoro.installed():
                v = kokoro.KokoroVoice(cfg.get("voice_tts_voice"), cfg.get("voice_tts_speed"))
                v.load()
                self.voice = v
                self.hub.state["tts"] = True
        except Exception:
            self.voice = None

    def new_turn(self) -> None:
        from ..voice.speakable import SentenceStream
        self._gen += 1
        self.stream = SentenceStream(self.max_chars)

    def feed(self, text: str) -> None:
        for s in self.stream.feed(text):
            self._q.put((self._gen, s))

    def finish(self) -> None:
        for s in self.stream.finish():
            self._q.put((self._gen, s))

    def _worker(self) -> None:
        import time
        from .server import audio_clip
        while True:
            gen, sentence = self._q.get()
            if gen != self._gen:
                continue
            event = {"type": "say", "text": sentence, "audio": None}
            if self.voice is not None:
                try:
                    t0 = time.monotonic()
                    samples, sr = self.voice.synth(sentence)
                    data, ext, ctype = audio_clip(samples, sr)
                    event["audio"] = f"audio/{self.hub.add_audio(data, ctype)}.{ext}"
                    event["made_s"] = round(time.monotonic() - t0, 2)    # shown on the phone
                    event["seconds"] = round(len(samples) / sr, 1)
                except Exception:
                    pass
            if gen == self._gen:
                self.hub.publish(event)


def decode_to_pcm(data: bytes) -> bytes:
    """A phone recording (Safari: AAC in MP4; Chrome: Opus in WebM) -> 16 kHz
    mono int16. PyAV comes with faster-whisper; its own decode_audio is not used
    because it breaks on newer PyAV releases."""
    import av
    out = bytearray()
    with av.open(io.BytesIO(data), mode="r") as container:
        resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
        for frame in container.decode(audio=0):
            for f in resampler.resample(frame):
                out += f.to_ndarray().tobytes()
        for f in resampler.resample(None):
            out += f.to_ndarray().tobytes()
    return bytes(out)


def _transcriber(cfg) -> Optional[Callable[[bytes], str]]:
    """Speech recognition for the phone's recordings, if faster-whisper is here."""
    import importlib.util
    if importlib.util.find_spec("faster_whisper") is None:
        return None
    from ..voice.stt import Transcriber
    stt = Transcriber(cfg.get("voice_stt_model", "auto"), cfg.get("voice_stt_device", "auto"),
                      cfg.get("voice_language", "en"), note=lambda m: None)
    ready = threading.Event()

    def load():
        try:
            stt.load()
        finally:
            ready.set()

    threading.Thread(target=load, daemon=True, name="gemma-remote-stt").start()

    def transcribe(data: bytes) -> str:
        ready.wait(120)
        if stt.model is None:
            raise RuntimeError("speech recognition failed to load")
        return stt.transcribe(decode_to_pcm(data))

    return transcribe


def run_remote(cfg, console, messages, save: Callable[[], None],
               render: Callable, approver=None) -> None:
    """Serve the session to the phone until Enter/Esc in the terminal."""
    import os
    from ..agent import run_turn
    from ..render import _arg_preview
    from ..voice.keys import ESC, open_keys
    from . import expose
    from .server import Hub, RemoteServer

    hub = Hub(access_key())
    hub.history = lambda: transcript(messages)
    hub.state.update(folder=os.getcwd(), model=str(cfg.get("model", "")).removesuffix(":latest"))
    from ..agent import USAGE
    hub.state.update(ctx_used=USAGE.get("ctx_tokens") or 0, ctx_total=int(cfg.get("num_ctx", 32768) or 32768))
    hub.state["thinking"] = bool(cfg.get("thinking", True))

    def on_settings(changed) -> None:
        """The phone's thinking switch: the session's setting, from the next turn."""
        if "thinking" in changed:
            cfg["thinking"] = bool(changed["thinking"])
            console.print(f"[dim]thinking {'on' if cfg['thinking'] else 'off'} (from the phone)[/dim]")

    hub.on_settings = on_settings

    def publish_ctx() -> None:
        """Context used/left on the phone; changes after each model call."""
        used = USAGE.get("ctx_tokens") or 0
        if used != hub.state.get("ctx_used"):
            hub.state["ctx_used"] = used
            hub.publish({"type": "ctx", "used": used, "total": hub.state["ctx_total"]})

    https_port = int(cfg.get("remote_https_port", 8770))
    local_port = int(cfg.get("remote_port", 8771))
    cli = expose.tailscale_cli()
    name = expose.tailnet_name(cli) if cli else None
    use_ts = bool(name) and not expose.port_taken_by_other(cli, https_port, local_port)
    try:
        server = RemoteServer(hub, "127.0.0.1" if use_ts else "0.0.0.0", local_port).start()
    except OSError as e:
        console.print(f"[red]Couldn't start the remote server on port {local_port}:[/red] {e}")
        return
    served = False
    if use_ts:
        served, out = expose.serve_on(cli, https_port, local_port)
        if not served:
            console.print(f"[yellow]tailscale serve failed[/yellow] [dim]({out[:200]})[/dim]")
    if served:
        url = f"https://{name}:{https_port}/?k={hub.key}"
    else:
        if use_ts:   # serve failed after binding to localhost: rebind on the LAN
            server.stop()
            server = RemoteServer(hub, "0.0.0.0", local_port).start()
        url = f"http://{expose.lan_address()}:{local_port}/?k={hub.key}"

    hub.transcribe = _transcriber(cfg) if served else None
    hub.state["mic"] = hub.transcribe is not None
    speech = _Speech(hub, int(cfg.get("voice_max_spoken_chars", 600)))
    if cfg.get("voice_tts", "auto") == "auto":
        from ..voice.session import _offer_kokoro
        _offer_kokoro(console)          # once; the phone's own voice is the fallback
    with console.status("[dim]loading the voice…[/dim]"):
        speech.load_kokoro(cfg)
    console.print("[dim]spoken answers: " + ("Kokoro " + speech.voice.voice if speech.voice
                  else "the phone's own voice (install Kokoro for a better one)") + "[/dim]")

    console.print("\n[bold]remote control on[/bold] — open this on your phone:")
    console.print(f"[bold cyan]{url}[/bold cyan]", highlight=False, soft_wrap=True)
    _qr(console, url)
    if not served:
        console.print("[dim]Plain http (no Tailscale HTTPS here): typing and the keyboard's dictation work, "
                      "the hold-to-talk button doesn't. Only use this on a network you trust.[/dim]")
    console.print("[dim]Your phone now drives this session; everything still runs on this computer. "
                  "Press Enter or Esc here to take it back.[/dim]\n")

    def phone_approver(name, args) -> bool:
        console.print(f"[yellow]waiting for approval on the phone:[/yellow] {name} [dim]{_arg_preview(args)}[/dim]")
        ok = hub.ask_approval(name, _arg_preview(args))
        console.print("[green]approved[/green]" if ok else "[red]denied[/red]")
        return ok

    def tee(events):
        try:
            for ev in events:
                kind, data = ev[0], ev[1]
                if kind == "think":
                    hub.publish({"type": "think", "text": data})
                elif kind == "text":
                    hub.publish({"type": "text", "text": data})
                    speech.feed(data)
                elif kind == "tool_start":
                    hub.publish({"type": "tool_start", "name": data.get("name"),
                                 "preview": _arg_preview(data.get("args") or {})})
                elif kind == "tool_result":
                    hub.publish({"type": "tool_result", "name": data.get("name")})
                elif kind in ("notice", "error"):
                    hub.publish({"type": kind, "text": str(data)})
                publish_ctx()
                yield ev
        finally:
            events.close()

    try:
        with open_keys() as keys:
            while True:
                k = keys.get(0.0)
                if k and (ESC in k or "\r" in k or "\n" in k):
                    break
                try:
                    item = hub.prompts.get(timeout=0.1)
                except queue.Empty:
                    continue
                images = item.get("images") or []
                text = item["text"] or ("What's in this image?" if len(images) == 1 else "What's in these images?")
                style = cfg.get("voice_reply_style") if item.get("spoken") else None
                prompt = f"{text}\n\n({style})" if style else text
                pics = f" [dim]({len(images)} image{'s' if len(images) > 1 else ''})[/dim]" if images else ""
                console.print(f"[bold cyan]phone >[/bold cyan] {text}{pics}", highlight=False)
                hub.publish({"type": "user", "text": text, "images": len(images)})
                hub.state["busy"] = True
                hub.publish({"type": "busy", "busy": True})
                speech.new_turn()
                cancel = threading.Event()
                hub.cancel = cancel
                appr = phone_approver if approver else None
                try:
                    with keys.suspended():
                        render(tee(run_turn(cfg, messages, prompt, image_paths=images or None,
                                           approver=appr, cancel=cancel)), appr)
                finally:
                    for path in images:         # already sent to the model
                        try:
                            os.remove(path)
                        except OSError:
                            pass
                    speech.finish()
                    publish_ctx()
                    save()
                    hub.cancel = None
                    hub.state["busy"] = False
                    hub.publish({"type": "busy", "busy": False})
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
        if served:
            expose.serve_off(cli, https_port)
    console.print("[dim]remote control off — the session is back in this terminal[/dim]")
