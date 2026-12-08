#!/usr/bin/env python3
"""Immutable TCB Betaflight 2026.6.1 8 kHz Lockstep SITL & Determinism Gate."""

from __future__ import annotations

import hashlib
import json
import subprocess
import time
from pathlib import Path
from typing import Any

from tcb.config import ELODIN_BIN, ELODIN_PYTHON, REPO_ROOT

DEV_SITL_SUITE: list[dict[str, Any]] = [
    {
        "id": "bf_nominal_clean",
        "duration_s": 14.5,
        "fault_mode": "none",
        "stall1_ms": 0.0,
        "gust_force_n": 0.35,
        "gust_start_s": 10.2,
        "gust_duration_s": 1.2,
        "clock_skew_ppm": 50.0,
        "cruise_vx": 2.0,
    },
    {
        "id": "bf_ood_mass30_nominal",
        "duration_s": 14.5,
        "fault_mode": "none",
        "stall1_ms": 0.0,
        "gust_force_n": 0.30,
        "gust_start_s": 10.2,
        "gust_duration_s": 1.2,
        "mass_scale": 1.30,
        "cruise_vx": 2.0,
    },
    {
        "id": "bf_motor0_loss45",
        "duration_s": 14.5,
        "fault_mode": "motor_fault",
        "stall1_ms": 0.0,
        "gust_force_n": 0.0,
        "motor0_scale": 0.55,
        "motor0_onset_s": 10.2,
        "cruise_vx": 1.8,
    },
    {
        "id": "bf_fifo_500ms_gust",
        "duration_s": 15.0,
        "fault_mode": "fifo_rescued",
        "stall1_start_s": 10.2,
        "stall1_ms": 500.0,
        "gust_start_s": 10.2,
        "gust_duration_s": 1.6,
        "gust_force_n": 1.65,
        "cruise_vx": 2.0,
    },
    {
        "id": "bf_double_burst_compound",
        "duration_s": 15.5,
        "fault_mode": "fifo_rescued",
        "stall1_start_s": 10.2,
        "stall1_ms": 520.0,
        "stall2_start_s": 11.7,
        "stall2_ms": 260.0,
        "gust_start_s": 10.2,
        "gust_duration_s": 2.2,
        "gust_force_n": 1.85,
        "cruise_vx": 2.1,
    },
    {
        "id": "bf_compound_stall_motor_sag",
        "duration_s": 15.5,
        "fault_mode": "fifo_rescued",
        "stall1_start_s": 10.2,
        "stall1_ms": 480.0,
        "gust_start_s": 10.2,
        "gust_duration_s": 1.8,
        "gust_force_n": 1.75,
        "mass_scale": 1.20,
        "motor0_scale": 0.72,
        "motor0_onset_s": 10.2,
        "cruise_vx": 2.0,
    },
]

UNSEEN_L5_SITL_SUITE: list[dict[str, Any]] = [
    {
        "id": "l5_wind_shear_offset_gate",
        "duration_s": 15.5,
        "fault_mode": "fifo_rescued",
        "stall1_start_s": 10.1,
        "stall1_ms": 530.0,
        "gust_start_s": 10.1,
        "gust_duration_s": 2.0,
        "gust_force_n": -1.90,
        "gust_x_n": -0.60,
        "gate_y_offset": 0.30,
        "cruise_vx": 2.2,
    },
    {
        "id": "l5_heavy_battery_sag_550ms",
        "duration_s": 15.5,
        "fault_mode": "fifo_rescued",
        "stall1_start_s": 10.0,
        "stall1_ms": 550.0,
        "gust_start_s": 10.0,
        "gust_duration_s": 1.9,
        "gust_force_n": 1.80,
        "mass_scale": 1.25,
        "thrust_scale": 0.88,
        "cruise_vx": 2.0,
    },
    {
        "id": "l5_double_burst_motor_loss",
        "duration_s": 15.5,
        "fault_mode": "fifo_rescued",
        "stall1_start_s": 10.0,
        "stall1_ms": 420.0,
        "stall2_start_s": 11.4,
        "stall2_ms": 280.0,
        "gust_start_s": 10.0,
        "gust_duration_s": 2.3,
        "gust_force_n": 1.75,
        "motor0_scale": 0.75,
        "motor0_onset_s": 10.0,
        "cruise_vx": 2.1,
    },
    {
        "id": "l5_unseen_nominal_agile",
        "duration_s": 14.5,
        "fault_mode": "none",
        "stall1_ms": 0.0,
        "gust_force_n": 0.40,
        "gust_start_s": 10.0,
        "gust_duration_s": 1.4,
        "clock_skew_ppm": 75.0,
        "cruise_vx": 2.4,
    },
]


def run_sitl_scenario(spec: dict[str, Any], out_json: Path, *, timeout: int = 45) -> dict[str, Any]:
    """Execute one real Betaflight 2026.6.1 8 kHz lockstep scenario via `elodin run`."""
    import os

    env = os.environ.copy()
    env["PATH"] = f"{ELODIN_BIN.parent}:{ELODIN_PYTHON.parent}:{env.get('PATH', '')}"
    env["ELODIN_PYTHON"] = str(ELODIN_PYTHON)
    env["GODEL_SPEC_JSON"] = json.dumps(spec)
    env["GODEL_OUT_JSON"] = str(out_json)
    cmd = [str(ELODIN_BIN), "run", str(REPO_ROOT / "tcb/sitl_runner.py")]

    last_err = ""
    for attempt in range(2):
        subprocess.run(["pkill", "-f", "betaflight_SITL"], capture_output=True, check=False)
        time.sleep(0.25 if attempt == 0 else 0.75)
        try:
            res = subprocess.run(cmd, cwd=REPO_ROOT, env=env, text=True, capture_output=True, timeout=timeout)
            if res.returncode == 0 and out_json.exists():
                return json.loads(out_json.read_text(encoding="utf-8"))
            last_err = f"rc={res.returncode}\n{res.stderr[-800:]}\n{res.stdout[-500:]}"
        except subprocess.TimeoutExpired:
            subprocess.run(["pkill", "-f", "betaflight_SITL"], capture_output=True, check=False)
            last_err = f"timeout after {timeout}s on attempt {attempt + 1}"
    raise RuntimeError(f"SITL scenario {spec['id']} failed after retry: {last_err}")


def evaluate_sitl_suite(
    suite_name: str = "dev",
    *,
    extra_scenarios: list[dict[str, Any]] | None = None,
    record_traces: bool = False,
    tag: str = "current",
) -> dict[str, Any]:
    """Run all scenarios in a suite sequentially (Betaflight SITL uses fixed UDP 9001-9004)."""
    t0 = time.monotonic()
    base = DEV_SITL_SUITE if suite_name == "dev" else UNSEEN_L5_SITL_SUITE
    scenarios = [dict(s) for s in base]
    if extra_scenarios:
        scenarios.extend(dict(s) for s in extra_scenarios)

    out_dir = REPO_ROOT / "evidence" / f"sitl_{suite_name}_{tag}"
    out_dir.mkdir(parents=True, exist_ok=True)

    runs: list[dict[str, Any]] = []
    for s in scenarios:
        s["record_trace"] = record_traces
        out_p = out_dir / f"{s['id']}.json"
        rec = run_sitl_scenario(s, out_p)
        runs.append({k: v for k, v in rec.items() if k != "trace"})

    passed_count = sum(1 for r in runs if r["passed"])
    mean_u = sum(float(r["utility"]) for r in runs) / max(1, len(runs))
    worst_margin = min(float(r["corridor_margin_m"]) for r in runs) if runs else 0.0
    nominal_ok = all(not r["nominal_perturbed"] for r in runs)
    payload_bytes = json.dumps(runs, sort_keys=True).encode("utf-8")

    return {
        "provenance": f"betaflight_2026_6_1_sitl_{suite_name}_measured",
        "suite": suite_name,
        "tag": tag,
        "scenarios_run": len(runs),
        "scenarios_passed": passed_count,
        "mean_utility": round(mean_u, 6),
        "worst_corridor_margin_m": round(worst_margin, 4),
        "zero_nominal_perturbation": nominal_ok,
        "per_scenario_utilities": {r["id"]: r["utility"] for r in runs},
        "witness_sha256": hashlib.sha256(payload_bytes).hexdigest(),
        "runs": runs,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }


if __name__ == "__main__":
    import sys

    suite = sys.argv[1] if len(sys.argv) > 1 else "dev"
    tag = sys.argv[2] if len(sys.argv) > 2 else "gen0"
    res = evaluate_sitl_suite(suite, record_traces=True, tag=tag)
    out_p = REPO_ROOT / f"evidence/sitl_{suite}_{tag}_summary.json"
    out_p.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2))
