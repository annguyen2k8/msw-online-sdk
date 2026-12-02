#!/usr/bin/env python3
"""Audit the Android/Termux runtime environment for browser, CDP, Python, and WebSocket capabilities."""

import importlib.util
import json
import platform
import shutil
import socket
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "protocol" / "runtime" / "environment_audit.json"


def cmd_output(cmd: list[str]) -> str | None:
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        return res.stdout.strip() or res.stderr.strip() or None
    except Exception:
        return None


def check_port(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=1.0):
            return True
    except OSError:
        return False


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    browsers = {}
    for b in ["chromium", "chromium-browser", "google-chrome", "firefox", "termux-open-url"]:
        browsers[b] = shutil.which(b)

    py_modules = {}
    for mod in ["aiohttp", "websockets", "socketio", "engineio", "playwright", "selenium", "httpx", "curl_cffi"]:
        spec = importlib.util.find_spec(mod)
        py_modules[mod] = spec is not None

    cdp_ports = {str(p): check_port("127.0.0.1", p) for p in [9222, 9223, 9229]}

    data = {
        "audited_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "node_version": cmd_output(["node", "--version"]),
        "npm_version": cmd_output(["npm", "--version"]),
        "termux_binaries": browsers,
        "android_tools": {
            "am": shutil.which("am"),
            "pm": shutil.which("pm"),
        },
        "cdp_ports_localhost": cdp_ports,
        "python_modules": py_modules,
        "selected_approach": (
            "Direct Engine.IO v4 / Socket.IO v5 WebSocket client via Python aiohttp "
            "(authorized guest session from /authorize, read-only public RPCs and lifecycle observation) "
            "because no desktop browser, Playwright, or CDP endpoint is available in Termux."
        ),
    }
    OUT.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
