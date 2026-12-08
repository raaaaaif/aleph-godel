#!/usr/bin/env python3
"""Capture Crisp Native Metal `elodin editor` 3D Observatory Visuals Across All 4 Tabs.

Launches real `elodin-db v0.22.0` + native Metal/Bevy `elodin editor` against
`saved_dbs/aleph_godel_observatory_db` and `observatory/schematic.py`, locates the exact
`elodin` macOS window ID via Quartz CGWindowListCopyWindowInfo, switches cleanly across
all 4 `elodin.ui` tabs, and writes:
  - `docs/media/elodin_metal_ghost_fleet.png`
  - `docs/media/elodin_metal_mc_cone.png`
  - `docs/media/elodin_metal_uzh_mekf.png`
  - `docs/media/elodin_metal_sgm_lineage.png`
  - Optional playback burst frames in `media/frames/elodin_metal/` for the 1080p demo film.
"""

from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tcb.config import ELODIN_BIN, ELODIN_DB_BIN, ELODIN_PYTHON


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _find_elodin_window_id() -> tuple[int, tuple[int, int, int, int]] | None:
    """Query macOS window list via AppleScript/Python Quartz to find exact Elodin window ID & bounds."""
    py_probe = r'''
import json
try:
    import Quartz
    wins = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID)
    for w in wins:
        owner = str(w.get("kCGWindowOwnerName", "")).lower()
        name = str(w.get("kCGWindowName", "")).lower()
        b = w.get("kCGWindowBounds", {})
        if ("elodin" in owner or "elodin" in name) and float(b.get("Width", 0)) >= 400:
            print(json.dumps({
                "id": int(w["kCGWindowNumber"]),
                "x": int(b["X"]), "y": int(b["Y"]),
                "w": int(b["Width"]), "h": int(b["Height"]),
            }))
            raise SystemExit(0)
except Exception:
    pass
print("{}")
'''
    for py in ("/usr/bin/python3", sys.executable):
        res = subprocess.run([py, "-c", py_probe], text=True, capture_output=True, check=False)
        if res.returncode == 0 and res.stdout.strip().startswith("{"):
            import json

            d = json.loads(res.stdout.strip().splitlines()[-1])
            if "id" in d:
                return int(d["id"]), (int(d["x"]), int(d["y"]), int(d["w"]), int(d["h"]))
    return None


def _click_at(x: int, y: int) -> None:
    """Send a synthetic mouse click at screen coordinates (x, y) via Quartz CGEvent."""
    py_click = f"""
import Quartz, time
pt = (float({x}), float({y}))
for ev_type in (Quartz.kCGEventMouseMoved, Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp):
    ev = Quartz.CGEventCreateMouseEvent(None, ev_type, pt, Quartz.kCGMouseButtonLeft)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)
    time.sleep(0.05)
"""
    subprocess.run(["/usr/bin/python3", "-c", py_click], check=False, capture_output=True)


def _capture_window(win_id: int | None, out_path: Path) -> bool:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if win_id is not None:
        r = subprocess.run(["screencapture", "-x", "-o", "-l", str(win_id), str(out_path)], check=False)
        if r.returncode == 0 and out_path.exists() and out_path.stat().st_size > 10_000:
            return True
    r2 = subprocess.run(["screencapture", "-x", str(out_path)], check=False)
    return r2.returncode == 0 and out_path.exists()


def _resize_and_front_elodin() -> None:
    script = '''
tell application "System Events"
    repeat with p in (every process whose name contains "elodin")
        set frontmost of p to true
        try
            set position of window 1 of p to {60, 48}
            set size of window 1 of p to {1440, 860}
        end try
    end repeat
end tell
'''
    subprocess.run(["osascript", "-e", script], check=False, capture_output=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Capture native Metal Elodin 3D Observatory views.")
    ap.add_argument("--db", default=str(REPO_ROOT / "saved_dbs/aleph_godel_observatory_db"))
    ap.add_argument("--burst-frames", type=int, default=12, help="Number of animated playback burst frames to record")
    args = ap.parse_args()

    db_path = Path(args.db)
    if not db_path.exists():
        raise FileNotFoundError(f"Observatory DB missing: {db_path}")

    port = _free_port()
    addr = f"127.0.0.1:{port}"
    env = os.environ.copy()
    env["ELODIN_ASSETS_DIR"] = str(REPO_ROOT / "observatory/assets")
    env["PATH"] = f"{ELODIN_BIN.parent}:{ELODIN_PYTHON.parent}:{env.get('PATH', '')}"

    db_proc = subprocess.Popen(
        [str(ELODIN_DB_BIN), "run", addr, str(db_path)],
        cwd=REPO_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    time.sleep(1.5)

    ed_proc = subprocess.Popen(
        [str(ELODIN_BIN), "editor", addr, "--schematic", str(REPO_ROOT / "observatory/schematic.py")],
        cwd=REPO_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )

    try:
        win_info = None
        for _ in range(30):
            time.sleep(0.5)
            _resize_and_front_elodin()
            win_info = _find_elodin_window_id()
            if win_info is not None:
                break

        time.sleep(3.5)  # Allow Metal pipelines, PBR .glb meshes, and Cranelift @ui.kernel to warm
        _resize_and_front_elodin()
        time.sleep(0.8)
        win_info = _find_elodin_window_id()
        win_id = win_info[0] if win_info else None
        bounds = win_info[1] if win_info else (60, 48, 1440, 860)
        wx, wy, ww, wh = bounds
        print(f"[ELODIN METAL] window_id={win_id} bounds={bounds}")

        # Tab bar in Elodin editor sits near top-left inside window (~y = wy + 46)
        # Approximate x offsets for the 4 tabs: Ghost Fleet, Monte Carlo Cone, UZH-FPV Leica MEKF, SGM Lineage Audit
        tab_specs = [
            ("ghost_fleet", wx + 135, wy + 44),
            ("mc_cone", wx + 305, wy + 44),
            ("uzh_mekf", wx + 475, wy + 44),
            ("sgm_lineage", wx + 650, wy + 44),
        ]
        docs_media = REPO_ROOT / "docs/media"
        docs_media.mkdir(parents=True, exist_ok=True)

        # Capture Tab 1 immediately (already active on launch)
        _capture_window(win_id, docs_media / "elodin_metal_ghost_fleet.png")
        print("  captured docs/media/elodin_metal_ghost_fleet.png")

        # Capture animated burst on Tab 1 (press Space to toggle playback if paused)
        if args.burst_frames > 0:
            burst_dir = REPO_ROOT / "media/frames/elodin_metal"
            burst_dir.mkdir(parents=True, exist_ok=True)
            for idx in range(args.burst_frames):
                _capture_window(win_id, burst_dir / f"ghost_{idx:03d}.png")
                time.sleep(0.25)

        # Click Tabs 2, 3, 4 and capture each
        for slug, tx, ty in tab_specs[1:]:
            _click_at(tx, ty)
            time.sleep(1.8)
            out_p = docs_media / f"elodin_metal_{slug}.png"
            _capture_window(win_id, out_p)
            print(f"  captured {out_p.relative_to(REPO_ROOT)}")

    finally:
        ed_proc.terminate()
        db_proc.terminate()
        try:
            ed_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            ed_proc.kill()
        try:
            db_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            db_proc.kill()


if __name__ == "__main__":
    main()
