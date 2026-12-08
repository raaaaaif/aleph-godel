#!/usr/bin/env python3
"""One-command launcher for the native Metal/Bevy Elodin 3D Observatory.

Usage:
    python observatory/replay.py [--db saved_dbs/aleph_godel_observatory_db]
"""

from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import elodin.db as edb
from tcb.config import ELODIN_BIN, UPSTREAM_ASSETS


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def main() -> int:
    ap = argparse.ArgumentParser(description="Open aleph-godel Observatory in native Elodin Editor")
    ap.add_argument("--db", default=str(REPO_ROOT / "saved_dbs/aleph_godel_observatory_db"))
    ap.add_argument("--port", type=int, default=0)
    args = ap.parse_args()

    db_path = Path(args.db)
    if not db_path.exists():
        print(f"ERROR: Observatory DB not found at {db_path}. Run scripts/run_rsi_campaign.py first.", file=sys.stderr)
        return 1

    port = args.port if args.port > 0 else _free_port()
    addr = f"127.0.0.1:{port}"
    schematic = REPO_ROOT / "observatory/schematic.py"
    assets_dir = REPO_ROOT / "observatory/assets"
    if not assets_dir.exists():
        assets_dir = UPSTREAM_ASSETS

    env = os.environ.copy()
    env["ELODIN_ASSETS_DIR"] = str(assets_dir)
    env["ELODIN_ASSETS"] = str(assets_dir)

    print(f"[observatory] Serving {db_path.name} on {addr} -> launching native Elodin Editor")
    with edb.Server.start(str(db_path), addr):
        subprocess.run(
            [str(ELODIN_BIN), "editor", addr, "--schematic", str(schematic)],
            cwd=REPO_ROOT,
            env=env,
            check=False,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
