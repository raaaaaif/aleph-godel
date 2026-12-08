#!/usr/bin/env python3
"""Immutable TCB Real Physical Blackbox (.bbl/.bfl) Gate with Strict Dev / Sealed-Held-Out Split.

Zero synthetic logs. Runs compiled Rust `target/release/aleph-bbl` directly on raw SHA-256-pinned
physical quadcopter flight logs and returns paired per-flight utilities in [0, 1] for SGM gating.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

from tcb.config import REPO_ROOT


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def score_single_flight(entry: dict[str, Any], report: dict[str, Any]) -> dict[str, Any]:
    """Compute bounded utility u in [0, 1] and pass flag for a single physical flight."""
    kind = entry["expected_kind"]  # "nominal" | "timing" | "plant" | "heartbeat"
    alarmed = bool(report["alarmed"])
    fpr_pct = float(report["alarm_frame_pct"])
    cause = str(report["dominant_cause"])

    if kind == "nominal":
        # Ideal: 0% false alarm rate; smooth bounded penalty for any alarm frames
        utility = max(0.0, 1.0 - min(1.0, fpr_pct / 5.0))
        if not alarmed:
            utility = 1.0
        passed = fpr_pct <= 1.0
        return {
            "id": entry["id"],
            "expected_kind": kind,
            "passed": passed,
            "utility": round(utility, 6),
            "fpr_pct": round(fpr_pct, 4),
            "alarmed": alarmed,
            "dominant_cause": cause,
            "first_alarm_s": report.get("first_alarm_s"),
            "max_sr_wealth": round(float(report["max_sr_wealth"]), 3),
            "trace_hash_hex": report["trace_hash_hex"],
        }

    # Fault flight: reward detection + accurate root-cause separation
    cause_match = (
        (kind == "timing" and cause in ("TIMING_STALE_DRIFT", "COMPOUND_FAULT"))
        or (kind == "plant" and cause in ("ACTUATOR_PLANT_FAULT", "COMPOUND_FAULT"))
        or (kind == "heartbeat" and cause in ("HEARTBEAT_SILENCE", "TIMING_STALE_DRIFT", "COMPOUND_FAULT"))
    )
    if not alarmed:
        utility = 0.0
    elif cause_match:
        utility = 1.0
    else:
        utility = 0.55  # Detected fault, wrong attribution class

    return {
        "id": entry["id"],
        "expected_kind": kind,
        "passed": alarmed and cause_match,
        "detected": alarmed,
        "cause_match": cause_match,
        "utility": round(utility, 6),
        "alarm_frame_pct": round(fpr_pct, 4),
        "dominant_cause": cause,
        "first_alarm_s": report.get("first_alarm_s"),
        "max_sr_wealth": round(float(report["max_sr_wealth"]), 3),
        "trace_hash_hex": report["trace_hash_hex"],
    }


def evaluate_bbl_split(split: str = "dev", *, arl_b: float = 250.0, export_trace_n: int = 0) -> dict[str, Any]:
    """Evaluate compiled `aleph-bbl` binary on `dev` or `sealed` physical flight corpus."""
    if split not in ("dev", "sealed"):
        raise ValueError(f"Unknown split {split!r}; must be 'dev' or 'sealed'")
    corpus_dir = REPO_ROOT / ("blackbox_dev" if split == "dev" else "blackbox_sealed")
    manifest_path = corpus_dir / "MANIFEST.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing corpus manifest: {manifest_path}; run scripts/fetch_datasets.py first")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    bbl_bin = REPO_ROOT / "target/release/aleph-bbl"
    if not bbl_bin.exists():
        raise FileNotFoundError(f"Missing compiled binary {bbl_bin}; build aleph-bbl first")

    flights_out: list[dict[str, Any]] = []
    traces: dict[str, list[dict[str, Any]]] = {}
    nom_fprs: list[float] = []
    fault_detected = 0
    fault_cause_ok = 0
    fault_total = 0

    for entry in manifest["entries"]:
        fpath = corpus_dir / entry["filename"]
        if not fpath.exists():
            raise FileNotFoundError(f"Missing real physical flight log: {fpath}")
        actual_sha = _sha256_file(fpath)
        if actual_sha != entry["sha256"]:
            raise RuntimeError(f"SHA-256 mismatch on {entry['filename']}: {actual_sha} != {entry['sha256']}")

        cmd = [str(bbl_bin), str(fpath), "--arl", str(arl_b)]
        if export_trace_n > 0:
            cmd.extend(["--trace", str(export_trace_n)])
        res = subprocess.run(cmd, cwd=REPO_ROOT, check=True, text=True, capture_output=True, timeout=60)
        rep = json.loads(res.stdout)
        scored = score_single_flight(entry, rep)
        scored["firmware_revision"] = rep["firmware_revision"]
        scored["frames_decoded"] = rep["frames_decoded"]
        scored["duration_s"] = round(float(rep["duration_s"]), 2)
        scored["max_gyro_dps"] = round(float(rep["max_gyro_dps"]), 1)
        scored["abrupt_armed_eof"] = bool(rep["abrupt_armed_eof"])
        flights_out.append(scored)
        if export_trace_n > 0:
            traces[entry["id"]] = rep.get("trace", [])

        if entry["expected_kind"] == "nominal":
            nom_fprs.append(float(scored["fpr_pct"]))
        else:
            fault_total += 1
            if scored.get("detected"):
                fault_detected += 1
            if scored.get("cause_match"):
                fault_cause_ok += 1

    mean_nom_fpr = sum(nom_fprs) / len(nom_fprs) if nom_fprs else 0.0
    mean_utility = sum(float(f["utility"]) for f in flights_out) / max(1, len(flights_out))
    result: dict[str, Any] = {
        "provenance": f"real_blackbox_{split}_measured",
        "split": split,
        "synthetic_logs_included": 0,
        "arl_threshold_b": arl_b,
        "flights_evaluated": len(flights_out),
        "nominal_count": len(nom_fprs),
        "fault_count": fault_total,
        "mean_nominal_fpr_pct": round(mean_nom_fpr, 4),
        "faults_detected": fault_detected,
        "faults_cause_matched": fault_cause_ok,
        "mean_utility": round(mean_utility, 6),
        "per_flight_utilities": {f["id"]: f["utility"] for f in flights_out},
        "flights": flights_out,
    }
    if export_trace_n > 0:
        result["traces"] = traces
    return result


if __name__ == "__main__":
    import sys

    split = sys.argv[1] if len(sys.argv) > 1 else "dev"
    out = evaluate_bbl_split(split=split)
    print(json.dumps(out, indent=2))
