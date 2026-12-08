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
    """Query macOS Quartz CGWindowListCopyWindowInfo via built-in Swift to get exact Elodin window ID & bounds."""
    swift_probe = r'''
import CoreGraphics
import Foundation
if let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] {
    for w in list {
        let owner = (w[kCGWindowOwnerName as String] as? String ?? "").lowercased()
        let name = (w[kCGWindowName as String] as? String ?? "").lowercased()
        if let b = w[kCGWindowBounds as String] as? [String: Any],
           let width = b["Width"] as? Double, width >= 500,
           let height = b["Height"] as? Double, height >= 400,
           (owner.contains("elodin") || name.contains("ghost fleet")) {
            let wid = w[kCGWindowNumber as String] as? Int ?? 0
            let x = Int(b["X"] as? Double ?? 0)
            let y = Int(b["Y"] as? Double ?? 0)
            print("{\"id\":\(wid),\"x\":\(x),\"y\":\(y),\"w\":\(Int(width)),\"h\":\(Int(height))}")
            exit(0)
        }
    }
}
print("{}")
'''
    res = subprocess.run(["swift", "-e", swift_probe], text=True, capture_output=True, check=False, timeout=20)
    if res.returncode == 0 and res.stdout.strip().startswith("{"):
        import json

        d = json.loads(res.stdout.strip().splitlines()[-1])
        if "id" in d:
            return int(d["id"]), (int(d["x"]), int(d["y"]), int(d["w"]), int(d["h"]))
    return None


def _click_at(x: int, y: int) -> None:
    """Send a synthetic mouse click at screen coordinates (x, y) via macOS built-in Swift CGEvent."""
    swift_click = f"""
import CoreGraphics
import Foundation
let pt = CGPoint(x: {x}.0, y: {y}.0)
if let move = CGEvent(mouseEventSource: nil, mouseType: .mouseMoved, mouseCursorPosition: pt, mouseButton: .left) {{
    move.post(tap: .cghidEventTap)
}}
usleep(60000)
if let down = CGEvent(mouseEventSource: nil, mouseType: .leftMouseDown, mouseCursorPosition: pt, mouseButton: .left) {{
    down.post(tap: .cghidEventTap)
}}
usleep(60000)
if let up = CGEvent(mouseEventSource: nil, mouseType: .leftMouseUp, mouseCursorPosition: pt, mouseButton: .left) {{
    up.post(tap: .cghidEventTap)
}}
"""
    subprocess.run(["swift", "-e", swift_click], check=False, capture_output=True, timeout=15)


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

        time.sleep(8.5)  # Allow Metal pipelines + playback cursor to reach mid-gust rescue (t ~ 12 s)
        _resize_and_front_elodin()
        time.sleep(0.6)
        win_info = _find_elodin_window_id()
        win_id = win_info[0] if win_info else None
        bounds = win_info[1] if win_info else (60, 48, 1440, 860)
        wx, wy, ww, wh = bounds
        print(f"[ELODIN METAL] window_id={win_id} bounds={bounds}")

        # Exact left-of-close-button x-centers for the 4 tabs inside the 1440px window
        tab_specs = [
            ("ghost_fleet", wx + 55, wy + 80),
            ("mc_cone", wx + 185, wy + 80),
            ("uzh_mekf", wx + 315, wy + 80),
            ("sgm_lineage", wx + 435, wy + 80),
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
