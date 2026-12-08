#!/usr/bin/env python3
"""Unified Immutable Default-FAIL TCB Evaluator for `aleph-godel`.

Orchestrates all four independent verification domains on the active `crates/aleph-kernel/src/evolved.rs`:
1. Silicon Gate: Clippy -D warnings, #![no_std], #![forbid(unsafe_code)], 10k proptest,
   STM32H747 Cortex-M7 ELF (0 panics, Flash<=32KB, DTCM<=8KB, stack<=1KB), LIVE Unicorn
   ARM Cortex-M7 bit-exact execution, Z3 5.5.0 SMT proofs, ARM64 UMA WCET, Orin aarch64 check.
2. Real Physical Betaflight `.bbl` Gate (Dev split during evolution; Sealed split once at end).
3. External UZH-FPV Leica Ground-Truth + Live `elodin-db v0.22.0` MEKF Stall Gate.
4. Real Betaflight 2026.6.1 8 kHz Lockstep 3-Gate SITL + TruthCourseReferee Gate.

Produces a bounded paired utility vector across all domains for SGM CTHS gating and signs
a cryptographic lineage receipt (`sha256(evolved_rs + meta_hash + tcb_hash + evidence)`).
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

from tcb.bbl_gate import evaluate_bbl_split
from tcb.config import IMMUTABLE_TCB_FILES, MUTABLE_META_FILES, MUTABLE_OBJECT_FILE, REPO_ROOT
from tcb.mekf_gate import evaluate_mekf_split
from tcb.silicon_gate import run_silicon_gate
from tcb.sitl_gate import evaluate_sitl_suite


def compute_files_sha256(rel_paths: list[str]) -> str:
    h = hashlib.sha256()
    for rel in sorted(rel_paths):
        p = REPO_ROOT / rel
        h.update(rel.encode("utf-8"))
        if p.exists():
            h.update(p.read_bytes())
    return h.hexdigest()


def compute_tcb_hash() -> str:
    return compute_files_sha256(IMMUTABLE_TCB_FILES)


def compute_meta_hash() -> str:
    rels = [str(p.relative_to(REPO_ROOT)) for p in MUTABLE_META_FILES]
    return compute_files_sha256(rels)


def compute_object_hash() -> str:
    return hashlib.sha256(MUTABLE_OBJECT_FILE.read_bytes()).hexdigest()


def compute_pareto_metrics(silicon: dict[str, Any], bbl: dict[str, Any], mekf: dict[str, Any], sitl: dict[str, Any]) -> dict[str, float]:
    """Compute interpretable 4D Pareto vector + normalized hypervolume proxy in [0, 1]."""
    flash_b = float(silicon.get("cortex_m7", {}).get("flash_bytes", 32768))
    silicon_eff = max(0.0, min(1.0, (32768.0 - flash_b) / 32768.0))
    bbl_u = float(bbl.get("mean_utility", 0.0))
    mekf_u = float(mekf.get("mean_utility", 0.0))
    sitl_u = float(sitl.get("mean_utility", 0.0))
    # Weighted multi-domain score + 4D hypervolume product (rewards simultaneous strength on all 4 axes)
    weighted = 0.30 * bbl_u + 0.30 * mekf_u + 0.35 * sitl_u + 0.05 * silicon_eff
    hv = bbl_u * mekf_u * sitl_u * (0.5 + 0.5 * silicon_eff)
    return {
        "silicon_eff": round(silicon_eff, 6),
        "bbl_utility": round(bbl_u, 6),
        "mekf_utility": round(mekf_u, 6),
        "sitl_utility": round(sitl_u, 6),
        "composite_score": round(weighted, 6),
        "pareto_hypervolume": round(hv, 6),
    }


def evaluate_candidate(
    candidate_id: str,
    *,
    parent_id: str = "none",
    meta_version: str = "meta_v0",
    split: str = "dev",
    extra_sitl_scenarios: list[dict[str, Any]] | None = None,
    proptest_cases: int = 2_000,
    run_wcet: bool = False,
    run_z3: bool = True,
    record_traces: bool = False,
    save_archive: bool = True,
) -> dict[str, Any]:
    """Run full Default-FAIL TCB evaluation on current `crates/aleph-kernel/src/evolved.rs`."""
    t0 = time.monotonic()
    tcb_hash = compute_tcb_hash()
    meta_hash = compute_meta_hash()
    obj_hash = compute_object_hash()

    # Gate 1: Hard Heritable Silicon & Formal Gate (Default-FAIL fast reject!)
    try:
        silicon = run_silicon_gate(
            proptest_cases=proptest_cases,
            run_wcet=run_wcet,
            run_z3=run_z3,
            run_aarch64_check=True,
        )
    except Exception as exc:
        silicon = {"passed": False, "failure_reason": str(exc)[:600]}

    if not silicon.get("passed", False):
        receipt = {
            "candidate_id": candidate_id,
            "parent_id": parent_id,
            "meta_version": meta_version,
            "split": split,
            "hard_safety_passed": False,
            "failure_stage": "silicon_gate",
            "tcb_sha256": tcb_hash,
            "meta_sha256": meta_hash,
            "object_sha256": obj_hash,
            "silicon": silicon,
            "paired_utilities": {},
            "pareto": {
                "silicon_eff": 0.0,
                "bbl_utility": 0.0,
                "mekf_utility": 0.0,
                "sitl_utility": 0.0,
                "composite_score": 0.0,
                "pareto_hypervolume": 0.0,
            },
            "elapsed_s": round(time.monotonic() - t0, 2),
        }
        _archive_receipt(candidate_id, receipt) if save_archive else None
        return receipt

    # Gate 2: Real Physical Betaflight .bbl corpus
    bbl_split = "sealed" if split == "sealed" else "dev"
    bbl = evaluate_bbl_split(split=bbl_split, arl_b=250.0, export_trace_n=300 if record_traces else 0)

    # Gate 3: External UZH-FPV Leica + live elodin-db MEKF gate
    mekf_split = "sealed" if split == "sealed" else "dev"
    mekf = evaluate_mekf_split(split=mekf_split, record_trace=record_traces)

    # Gate 4: Real Betaflight 2026.6.1 8 kHz lockstep SITL suite
    sitl_suite = "unseen_l5" if split == "sealed" else "dev"
    sitl = evaluate_sitl_suite(
        suite_name=sitl_suite,
        extra_scenarios=extra_sitl_scenarios,
        record_traces=record_traces,
        tag=candidate_id,
    )

    # Assemble deterministic paired utility map across all 3 physical domains
    paired: dict[str, float] = {}
    for k, v in bbl["per_flight_utilities"].items():
        paired[f"bbl::{k}"] = float(v)
    for k, v in mekf["per_case_utilities"].items():
        paired[f"mekf::{k}"] = float(v)
    for k, v in sitl["per_scenario_utilities"].items():
        paired[f"sitl::{k}"] = float(v)

    pareto = compute_pareto_metrics(silicon, bbl, mekf, sitl)
    hard_safety_ok = (
        bool(silicon["passed"])
        and bool(sitl["zero_nominal_perturbation"])
        and float(bbl["mean_nominal_fpr_pct"]) <= 3.0
        and bool(mekf["elodin_db_roundtrip"].get("elodin_db_tcp_verified", False))
    )

    # Strip large traces from compact receipt (traces live in evidence/ if recorded)
    bbl_compact = {k: v for k, v in bbl.items() if k != "traces"}
    mekf_compact = {k: v for k, v in mekf.items() if k != "traces"}

    receipt_body = {
        "candidate_id": candidate_id,
        "parent_id": parent_id,
        "meta_version": meta_version,
        "split": split,
        "hard_safety_passed": hard_safety_ok,
        "tcb_sha256": tcb_hash,
        "meta_sha256": meta_hash,
        "object_sha256": obj_hash,
        "silicon": silicon,
        "bbl": bbl_compact,
        "mekf": mekf_compact,
        "sitl": sitl,
        "paired_utilities": paired,
        "pareto": pareto,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    receipt_body["receipt_sha256"] = hashlib.sha256(
        json.dumps(receipt_body, sort_keys=True).encode("utf-8")
    ).hexdigest()

    if save_archive:
        _archive_receipt(candidate_id, receipt_body)
        if record_traces:
            if "traces" in bbl:
                (REPO_ROOT / "archive" / candidate_id / "bbl_traces.json").write_text(
                    json.dumps(bbl["traces"]) + "\n", encoding="utf-8"
                )
            if "traces" in mekf:
                (REPO_ROOT / "archive" / candidate_id / "mekf_traces.json").write_text(
                    json.dumps(mekf["traces"]) + "\n", encoding="utf-8"
                )

    return receipt_body


def _archive_receipt(candidate_id: str, receipt: dict[str, Any]) -> None:
    d = REPO_ROOT / "archive" / candidate_id
    d.mkdir(parents=True, exist_ok=True)
    (d / "evolved.rs").write_text(MUTABLE_OBJECT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    (d / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    import sys

    cid = sys.argv[1] if len(sys.argv) > 1 else "gen_000"
    sp = sys.argv[2] if len(sys.argv) > 2 else "dev"
    rec = evaluate_candidate(
        cid,
        split=sp,
        proptest_cases=10_000,
        run_wcet=True,
        run_z3=True,
        record_traces=True,
        save_archive=True,
    )
    out_p = REPO_ROOT / f"evidence/eval_{cid}_{sp}.json"
    out_p.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(rec["pareto"], indent=2))
    print("hard_safety_passed:", rec["hard_safety_passed"], "elapsed_s:", rec["elapsed_s"])
