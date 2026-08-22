#!/usr/bin/env python3
"""geezcodE launcher — installs missing deps, builds the UI on first run, then starts the server."""
import os
import socket
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORT = 8000
NPM = "npm.cmd" if os.name == "nt" else "npm"


def step(cmd, cwd=None):
    display = " ".join(cmd) if isinstance(cmd, list) else cmd
    print(f"  ▶ {display}")
    res = subprocess.run(cmd, cwd=cwd)
    if res.returncode != 0:
        sys.exit(f"[geezcodE] step failed: {display}")
    return res


def deps_installed() -> bool:
    try:
        import fastapi  # noqa: F401
        import httpx  # noqa: F401
        import pydantic  # noqa: F401
        import uvicorn  # noqa: F401
        import websockets  # noqa: F401
        return True
    except Exception:
        return False


def node_major() -> int | None:
    try:
        out = subprocess.check_output(["node", "--version"], text=True).strip()
        return int(out.lstrip("v").split(".")[0])
    except Exception:
        return None


def is_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((HOST, port))
        except OSError:
            return True
        return False


def bootstrap() -> None:
    print()
    print("  ____ ____ ____ ____  ____  _____  ____")
    print(" / ___/ ___/ ___/ ___||  _ \\| ____|/ ___|")
    print("| | _| | _| |  _| |   | |_) |  _| | |  _")
    print("| |_| | |_| | |_| |___|  _ <| |___| |_| |")
    print(" \\____|\\____|\\____|____|_| \\_\\_____|\\____|")
    print("  Architect . Build . Ship")
    print()
    print(f"  geezcodE launcher · {HOST}:{PORT}")
    print()

    if not deps_installed():
        print("[geezcodE] Python dependencies missing — installing…")
        step([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"], cwd=ROOT)

    major = node_major()
    if major is None:
        sys.exit("[geezcodE] Node.js is required. Install Node 20+ from https://nodejs.org and retry.")
    if major < 20:
        sys.exit(f"[geezcodE] Node.js {major}.x is too old — Node 20+ is required.")

    dist = ROOT / "frontend" / "dist" / "index.html"
    if not dist.exists():
        print("[geezcodE] Frontend not built — building now (first run takes a few minutes)…")
        step([NPM, "install"], cwd=str(ROOT / "frontend"))
        step([NPM, "run", "build"], cwd=str(ROOT / "frontend"))
    else:
        print("[geezcodE] Frontend build found.")

    print("[geezcodE] Environment ready.")


def main():
    bootstrap()
    if is_open(PORT):
        print(f"geezcodE already running on http://{HOST}:{PORT}")
    else:
        threading.Timer(1.5, lambda: webbrowser.open(f"http://{HOST}:{PORT}")).start()
        subprocess.call(
            [sys.executable, "-m", "uvicorn", "server.main:app",
             "--host", HOST, "--port", str(PORT)],
            cwd=ROOT,
        )


if __name__ == "__main__":
    main()