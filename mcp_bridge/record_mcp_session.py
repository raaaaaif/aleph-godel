#!/usr/bin/env python3
"""Mandatory Recording Wrapper for Live `aleph-godel` MCP & ChatGPT Web Sessions.

Guarantees that NO live MCP session runs unrecorded:
1. Creates `mcp_captures/<session_id>/` with `frames/` and `mcp_events.jsonl`.
2. Launches `mcp_bridge/server.py` locally on 127.0.0.1 with a fresh 192-bit token.
3. Optionally opens an ephemeral `cloudflared` quick tunnel (`--tunnel`) for ChatGPT Web.
4. Continuously captures clean desktop/window frames via macOS `screencapture -x` (at 1 Hz
   or on-demand trigger) AND logs every JSON-RPC MCP tool call + result + timing so all live
   usage is preserved for the final 1080p studio demo film.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _frame_loop(frames_dir: Path, stop_ev: threading.Event, interval_s: float) -> None:
    idx = 0
    while not stop_ev.is_set():
        out = frames_dir / f"frame_{idx:05d}.png"
        subprocess.run(["screencapture", "-x", str(out)], check=False, capture_output=True)
        idx += 1
        stop_ev.wait(interval_s)


def main() -> None:
    ap = argparse.ArgumentParser(description="Record a live aleph-godel MCP session.")
    ap.add_argument("--session-name", default=f"mcp_{int(time.time())}")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--tunnel", action="store_true", help="Expose ephemeral cloudflared HTTPS URL for ChatGPT Web")
    ap.add_argument("--fps-interval", type=float, default=1.5, help="Seconds between screen capture frames (0 disables)")
    ap.add_argument("--duration-s", type=float, default=0.0, help="Optional auto-stop duration in seconds (0 = until SIGINT)")
    args = ap.parse_args()

    session_dir = REPO_ROOT / "mcp_captures" / args.session_name
    frames_dir = session_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    events_log = session_dir / "mcp_events.jsonl"
    events_log.touch(exist_ok=True)

    port = args.port or _free_port()
    token = secrets.token_urlsafe(24)

    env = os.environ.copy()
    env["ALEPH_MCP_PORT"] = str(port)
    env["ALEPH_MCP_TOKEN"] = token
    env["ALEPH_MCP_LOG"] = str(events_log)

    uv_bin = shutil.which("uv") or str(Path.home() / ".local/bin/uv")
    srv_cmd = [
        uv_bin,
        "run",
        "--with",
        "fastapi",
        "--with",
        "uvicorn",
        "python3",
        str(REPO_ROOT / "mcp_bridge/server.py"),
    ]
    srv = subprocess.Popen(srv_cmd, cwd=REPO_ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    tunnel_proc: subprocess.Popen[str] | None = None
    public_url: str | None = None
    if args.tunnel:
        cf = shutil.which("cloudflared")
        if not cf:
            srv.terminate()
            raise RuntimeError("cloudflared binary not found on PATH")
        tunnel_proc = subprocess.Popen(
            [cf, "tunnel", "--url", f"http://127.0.0.1:{port}", "--no-autoupdate"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        t_wait = time.monotonic()
        assert tunnel_proc.stdout is not None
        while time.monotonic() - t_wait < 20.0:
            line = tunnel_proc.stdout.readline()
            if not line:
                break
            m = re.search(r"(https://[a-zA-Z0-9.-]+\.trycloudflare\.com)", line)
            if m:
                public_url = f"{m.group(1)}/mcp/{token}"
                break

    local_url = f"http://127.0.0.1:{port}/mcp/{token}"
    meta = {
        "session_name": args.session_name,
        "started_epoch": time.time(),
        "local_health_url": f"http://127.0.0.1:{port}/health",
        "events_log": str(events_log.relative_to(REPO_ROOT)),
        "frames_dir": str(frames_dir.relative_to(REPO_ROOT)),
        "tunnel_enabled": bool(args.tunnel),
    }
    # Never write the bearer path token to repo-tracked files; print only to operator terminal
    (session_dir / "session_meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"[MCP RECORDING] session_dir={session_dir}")
    print(f"[MCP LOCAL]     {local_url}")
    if public_url:
        print(f"[MCP TUNNEL]    {public_url}")
    sys.stdout.flush()

    stop_ev = threading.Event()
    cap_thread: threading.Thread | None = None
    if args.fps_interval > 0:
        cap_thread = threading.Thread(target=_frame_loop, args=(frames_dir, stop_ev, args.fps_interval), daemon=True)
        cap_thread.start()

    def _shutdown(*_a: object) -> None:
        stop_ev.set()

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    t0 = time.monotonic()
    try:
        while not stop_ev.is_set():
            if args.duration_s > 0 and (time.monotonic() - t0) >= args.duration_s:
                break
            if srv.poll() is not None:
                break
            time.sleep(0.25)
    finally:
        stop_ev.set()
        if cap_thread:
            cap_thread.join(timeout=3.0)
        if tunnel_proc:
            tunnel_proc.terminate()
            tunnel_proc.wait(timeout=5)
        srv.terminate()
        srv.wait(timeout=5)
        n_frames = len(list(frames_dir.glob("frame_*.png")))
        n_events = sum(1 for _ in events_log.open("r", encoding="utf-8")) if events_log.exists() else 0
        meta["ended_epoch"] = time.time()
        meta["frames_captured"] = n_frames
        meta["mcp_events_logged"] = n_events
        (session_dir / "session_meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        print(f"[MCP RECORDED] frames={n_frames} events={n_events} meta={session_dir / 'session_meta.json'}")


if __name__ == "__main__":
    main()
