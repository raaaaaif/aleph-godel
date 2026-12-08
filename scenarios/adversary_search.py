#!/usr/bin/env python3
"""Loop 2 Co-Evolutionary Bounded Adversarial Falsifier (`elodin` SITL Monte Carlo).

Searches within physically plausible bounds (`scenarios/adversary_spec.toml`) for
disturbance combinations (multi-burst stalls, wind gusts, mass shifts, motor sag, skew)
that break or minimize corridor safety margin on the current champion Rust kernel,
freezing discovered counterexamples into `witnesses/` for permanent regression defense.
"""

from __future__ import annotations

import hashlib
import json
import random
import tomllib
from pathlib import Path
from typing import Any

from tcb.config import MUTABLE_ADVERSARY_FILE, REPO_ROOT
from tcb.sitl_gate import run_sitl_scenario


def load_adversary_spec() -> dict[str, Any]:
    return tomllib.loads(MUTABLE_ADVERSARY_FILE.read_text(encoding="utf-8"))


def sample_bounded_adversary_candidates(n: int = 4, seed: int = 2026) -> list[dict[str, Any]]:
    """Sample physically bounded compound-fault candidates inside TCB-enforced limits."""
    spec = load_adversary_spec()
    b = spec["bounds"]
    rng = random.Random(seed)
    cands: list[dict[str, Any]] = []
    for i in range(n):
        s1_ms = round(rng.uniform(max(420.0, b["stall1_ms_min"]), b["stall1_ms_max"]), 1)
        s2_ms = round(rng.uniform(180.0, b["stall2_ms_max"]), 1) if i % 2 == 0 else 0.0
        gust_n = round(rng.uniform(1.65, b["gust_force_n_max"]), 3)
        if i % 3 == 2:
            gust_n = -gust_n
        mass_s = round(rng.uniform(1.05, b["mass_scale_max"]), 3)
        m0_s = round(rng.uniform(max(0.65, b["motor0_scale_min"]), 0.95), 3)
        vx = round(rng.uniform(1.9, b["cruise_vx_max"]), 2)
        cands.append(
            {
                "id": f"adv_s{seed}_{i:02d}",
                "duration_s": 15.5,
                "fault_mode": "fifo_rescued",
                "stall1_start_s": round(rng.uniform(9.8, 10.6), 2),
                "stall1_ms": s1_ms,
                "stall2_start_s": round(rng.uniform(11.3, 12.1), 2) if s2_ms > 0 else -1.0,
                "stall2_ms": s2_ms,
                "gust_start_s": 10.0,
                "gust_duration_s": 2.3,
                "gust_force_n": gust_n,
                "mass_scale": mass_s,
                "motor0_scale": m0_s,
                "motor0_onset_s": 10.0,
                "clock_skew_ppm": round(rng.uniform(-65.0, 65.0), 1),
                "cruise_vx": vx,
                "record_trace": True,
            }
        )
    return cands


def run_adversary_round(
    *,
    champion_id: str,
    round_idx: int,
    n_probes: int = 4,
) -> dict[str, Any]:
    """Probe the current champion with bounded Monte Carlo adversaries and freeze worst counterexample."""
    probes = sample_bounded_adversary_candidates(n=n_probes, seed=20260 + round_idx * 31)
    out_dir = REPO_ROOT / "evidence" / f"adversary_r{round_idx}_{champion_id}"
    out_dir.mkdir(parents=True, exist_ok=True)

    results: list[dict[str, Any]] = []
    worst: dict[str, Any] | None = None
    worst_spec: dict[str, Any] | None = None

    for p_spec in probes:
        res = run_sitl_scenario(p_spec, out_dir / f"{p_spec['id']}.json")
        compact = {k: v for k, v in res.items() if k != "trace"}
        compact["spec"] = p_spec
        results.append(compact)
        if worst is None or float(res["corridor_margin_m"]) < float(worst["corridor_margin_m"]):
            worst = res
            worst_spec = p_spec

    frozen_witness_path: str | None = None
    if worst is not None and worst_spec is not None:
        w_dir = REPO_ROOT / "witnesses"
        w_dir.mkdir(parents=True, exist_ok=True)
        w_id = f"witness_r{round_idx}_{worst_spec['id']}"
        w_payload = {
            "witness_id": w_id,
            "discovered_against": champion_id,
            "spec": worst_spec,
            "champion_margin_m": worst["corridor_margin_m"],
            "champion_max_abs_y_m": worst["max_abs_y_m"],
            "champion_breached": worst["wall_breach"],
            "champion_utility": worst["utility"],
        }
        w_payload["witness_sha256"] = hashlib.sha256(
            json.dumps(w_payload, sort_keys=True).encode("utf-8")
        ).hexdigest()
        wp = w_dir / f"{w_id}.json"
        wp.write_text(json.dumps(w_payload, indent=2) + "\n", encoding="utf-8")
        frozen_witness_path = str(wp.relative_to(REPO_ROOT))

    return {
        "provenance": "coevolutionary_monte_carlo_adversary",
        "round_idx": round_idx,
        "champion_id": champion_id,
        "probes_run": len(results),
        "breaches_found": sum(1 for r in results if r["wall_breach"]),
        "worst_margin_m": worst["corridor_margin_m"] if worst else None,
        "worst_spec": worst_spec,
        "frozen_witness": frozen_witness_path,
        "results": results,
    }
