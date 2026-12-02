"""Putting the /remote server where the phone can reach it.

Preferred: `tailscale serve` on one HTTPS port. The link is then
https://<this machine>.<tailnet>.ts.net:<port>/ — reachable only from your own
devices on the tailnet, with a real certificate, so the phone's microphone works.
Only that one port's serve entry is ever added or removed; anything else in the
machine's serve config (or Funnel) is left alone. Without Tailscale, the server
listens on the LAN address over plain HTTP.
"""

import json
import os
import shutil
import socket
import subprocess
import sys
from typing import Optional, Tuple


def tailscale_cli() -> Optional[str]:
    exe = shutil.which("tailscale")
    if exe:
        return exe
    for p in (r"C:\Program Files\Tailscale\tailscale.exe",
              "/Applications/Tailscale.app/Contents/MacOS/Tailscale"):
        if os.path.exists(p):
            return p
    return None


def _run(args, timeout=15) -> Tuple[int, str]:
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, creationflags=flags)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return 1, str(e)


def tailnet_name(cli: str) -> Optional[str]:
    code, out = _run([cli, "status", "--json"])
    if code != 0:
        return None
    try:
        start = out.index("{")
        d = json.loads(out[start:out.rindex("}") + 1])
        name = (d.get("Self") or {}).get("DNSName", "").rstrip(".")
        return name if name and d.get("CertDomains") else None
    except (ValueError, json.JSONDecodeError):
        return None


def port_taken_by_other(cli: str, https_port: int, local_port: int) -> bool:
    """Is this HTTPS port already serving something other than gemma's own
    proxy (another site, a Funnel)? Then leave it alone."""
    code, out = _run([cli, "serve", "status", "--json"])
    if code != 0 or "{" not in out:
        return False
    try:
        d = json.loads(out[out.index("{"):out.rindex("}") + 1])
    except (ValueError, json.JSONDecodeError):
        return False
    ours = f"127.0.0.1:{local_port}"
    for host, cfg in (d.get("Web") or {}).items():
        if host.endswith(f":{https_port}"):
            return ours not in json.dumps(cfg)
    return str(https_port) in (d.get("TCP") or {})


def serve_on(cli: str, https_port: int, local_port: int) -> Tuple[bool, str]:
    code, out = _run([cli, "serve", "--bg", f"--https={https_port}", f"http://127.0.0.1:{local_port}"], timeout=30)
    return code == 0, out.strip()


def serve_off(cli: str, https_port: int) -> None:
    _run([cli, "serve", f"--https={https_port}", "off"])


def lan_address() -> str:
    """This machine's address on the local network (for the plain-HTTP fallback)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()
