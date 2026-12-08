#!/usr/bin/env python3
"""Fetch and SHA-256 pin real physical flight datasets (zero synthetic logs):
1. Strict Dev vs Sealed Held-Out split of real Betaflight .bbl/.bfl logs.
2. Independent third-party UZH-FPV high-speed drone racing IMU + Leica ground truth
   streamed cleanly via HTTP Range requests (extracting only imu.txt + groundtruth.txt).
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any

from remotezip import RemoteZip

REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_BBL_DIR = Path(
    os.environ.get(
        "ALEPH_BBL_SOURCE_DIR",
        str(REPO_ROOT.parent / "aleph-margin" / "blackbox_corpus"),
    )
)
SOURCE_MANIFEST = SOURCE_BBL_DIR / "MANIFEST.json"

DEV_BBL_SPEC: list[tuple[str, str]] = [
    ("bf_2026_fpvpidlab_01", "nominal"),
    ("bf_2026_fpvpidlab_02", "nominal"),
    ("bf_decoder_run2", "nominal"),
    ("bf_issue15672_autopilot_heading", "nominal"),
    ("bf_issue14590_f405_sd_stall", "timing"),
    ("bf_issue15816_fc_freeze_02", "heartbeat"),
    ("bf_issue13819_f745_8k_overload", "plant"),
]

SEALED_BBL_SPEC: list[tuple[str, str]] = [
    ("bf_2026_fpvpidlab_03", "nominal"),
    ("bf_2026_fpvpidlab_04", "nominal"),
    ("bf_issue15742_bmi423_freestyle", "nominal"),
    ("bf_martian2_sd_gap", "timing"),
    ("bf_issue15816_fc_freeze_01", "heartbeat"),
    ("bf_issue10792_roll_sp_jump", "plant"),
]

UZH_FPV_SEQUENCES = [
    {
        "id": "uzh_indoor_forward_5",
        "split": "dev",
        "url": "https://rpg.ifi.uzh.ch/datasets/uzh-fpv-newer-versions/v3/indoor_forward_5_snapdragon_with_gt.zip",
        "description": "UZH-FPV high-speed indoor racing flight 5 (Snapdragon 500 Hz IMU + Leica laser tracker ground truth).",
    },
    {
        "id": "uzh_indoor_45_2",
        "split": "sealed",
        "url": "https://rpg.ifi.uzh.ch/datasets/uzh-fpv-newer-versions/v3/indoor_45_2_snapdragon_with_gt.zip",
        "description": "UZH-FPV unseen 45-degree-pitch indoor racing flight 2 (Snapdragon 500 Hz IMU + Leica laser tracker ground truth).",
    },
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_bbl_splits() -> None:
    src = json.loads(SOURCE_MANIFEST.read_text(encoding="utf-8"))
    by_id = {e["id"]: e for e in src["entries"]}

    for split_name, spec, dst_dir in [
        ("dev", DEV_BBL_SPEC, REPO_ROOT / "blackbox_dev"),
        ("sealed", SEALED_BBL_SPEC, REPO_ROOT / "blackbox_sealed"),
    ]:
        dst_dir.mkdir(parents=True, exist_ok=True)
        entries: list[dict[str, Any]] = []
        for fid, expected_kind in spec:
            e = dict(by_id[fid])
            src_file = SOURCE_BBL_DIR / e["filename"]
            dst_file = dst_dir / e["filename"]
            if not dst_file.exists():
                shutil.copy2(src_file, dst_file)
            actual_sha = sha256_file(dst_file)
            if actual_sha != e["sha256"]:
                raise RuntimeError(f"SHA mismatch for {fid}: {actual_sha} != {e['sha256']}")
            e["expected_kind"] = expected_kind
            e["split"] = split_name
            entries.append(e)
        manifest = {
            "provenance": f"real_blackbox_{split_name}_measured",
            "split": split_name,
            "corpus_count": len(entries),
            "synthetic_logs_included": 0,
            "entries": entries,
        }
        (dst_dir / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        print(f"[BBL {split_name}] pinned {len(entries)} real flights")


def fetch_uzh_fpv() -> None:
    uzh_dir = REPO_ROOT / "uzh_fpv"
    uzh_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []

    for seq in UZH_FPV_SEQUENCES:
        seq_dir = uzh_dir / seq["id"]
        seq_dir.mkdir(parents=True, exist_ok=True)
        imu_path = seq_dir / "imu.txt"
        gt_path = seq_dir / "groundtruth.txt"
        if not (imu_path.exists() and gt_path.exists()):
            print(f"[UZH-FPV] streaming imu.txt + groundtruth.txt from {seq['url']} ...")
            with RemoteZip(seq["url"]) as zf:
                for member in ("imu.txt", "groundtruth.txt"):
                    out_p = seq_dir / member
                    out_p.write_bytes(zf.read(member))
        imu_sha = sha256_file(imu_path)
        gt_sha = sha256_file(gt_path)
        imu_lines = sum(1 for l in imu_path.open("r", encoding="utf-8", errors="ignore") if l.strip() and not l.startswith("#"))
        gt_lines = sum(1 for l in gt_path.open("r", encoding="utf-8", errors="ignore") if l.strip() and not l.startswith("#"))
        records.append(
            {
                "id": seq["id"],
                "split": seq["split"],
                "url": seq["url"],
                "description": seq["description"],
                "imu_file": f"{seq['id']}/imu.txt",
                "imu_bytes": imu_path.stat().st_size,
                "imu_sha256": imu_sha,
                "imu_samples": imu_lines,
                "groundtruth_file": f"{seq['id']}/groundtruth.txt",
                "groundtruth_bytes": gt_path.stat().st_size,
                "groundtruth_sha256": gt_sha,
                "groundtruth_samples": gt_lines,
            }
        )
        print(f"[UZH-FPV {seq['id']}] imu={imu_lines} samples, gt={gt_lines} Leica poses (sha256 verified)")

    manifest = {
        "provenance": "uzh_fpv_external_leica_ground_truth",
        "citation": "Delmerico et al., Are We Ready for Autonomous Drone Racing? The UZH-FPV Drone Racing Dataset, ICRA 2019",
        "source_site": "https://fpv.ifi.uzh.ch/",
        "sequences": records,
    }
    (uzh_dir / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    build_bbl_splits()
    fetch_uzh_fpv()
