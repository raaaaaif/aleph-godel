#!/usr/bin/env python3
"""Assemble all real RSI campaign traces and build `saved_dbs/aleph_godel_observatory_db`.

Runs 6 paired real 8 kHz Betaflight Monte Carlo disturbances on frozen `gen_000` vs
SGM-certified `champion_gold` (for Tab 2 Failure Cone Collapse), pulls exact recorded
Ghost Fleet traces (`bf_double_burst_compound`), UZH-FPV Leica traces (`uzh_fwd5_stall_450ms`),
adversary counterexample trace, and full SGM CTHS lineage ledger into a portable
`elodin-db v0.22.0` archive ready for native Metal `elodin editor`.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from observatory.stream_evolution import build_observatory_db
from tcb.config import MUTABLE_OBJECT_FILE, cargo_env
from tcb.sitl_gate import run_sitl_scenario

ARCHIVE_DIR = REPO_ROOT / "archive"
EVIDENCE_DIR = REPO_ROOT / "evidence"

MC_CONE_SPECS: list[dict[str, Any]] = [
    {
        "id": f"mc_cone_{k:02d}",
        "duration_s": 15.5,
        "fault_mode": "fifo_rescued",
        "stall1_start_s": 10.1 + 0.08 * (k % 3),
        "stall1_ms": 470.0 + 20.0 * k,
        "stall2_start_s": 11.6,
        "stall2_ms": 200.0 + 18.0 * k if k % 2 == 0 else 0.0,
        "gust_start_s": 10.1,
        "gust_duration_s": 2.1,
        "gust_force_n": (1.65 + 0.07 * k) * (1.0 if k % 2 == 0 else -1.0),
        "mass_scale": 1.0 + 0.04 * k,
        "motor0_scale": 0.96 - 0.04 * k,
        "motor0_onset_s": 10.1,
        "cruise_vx": 2.0 + 0.04 * k,
        "record_trace": True,
    }
    for k in range(6)
]


def _build_kernel_for(candidate_id: str) -> None:
    src = ARCHIVE_DIR / candidate_id / "evolved.rs"
    if not src.exists():
        raise FileNotFoundError(f"Missing archived evolved.rs for {candidate_id}")
    # Write fresh bytes so mtime advances to NOW and Cargo always recompiles!
    MUTABLE_OBJECT_FILE.write_bytes(src.read_bytes())
    subprocess.run(
        ["cargo", "build", "--release", "-p", "aleph-ffi", "-p", "aleph-bbl"],
        cwd=REPO_ROOT,
        env=cargo_env(),
        check=True,
        capture_output=True,
    )


def _run_mc_batch(candidate_id: str) -> list[list[dict[str, Any]]]:
    _build_kernel_for(candidate_id)
    out_dir = EVIDENCE_DIR / f"mc_cone_{candidate_id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    traces: list[list[dict[str, Any]]] = []
    for spec in MC_CONE_SPECS:
        out_p = out_dir / f"{spec['id']}.json"
        if out_p.exists():
            rec = json.loads(out_p.read_text(encoding="utf-8"))
        else:
            rec = run_sitl_scenario(dict(spec), out_p)
        traces.append(list(rec.get("trace", [])))
    return traces


def _build_lineage_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    gen0 = json.loads((ARCHIVE_DIR / "gen_000/receipt.json").read_text(encoding="utf-8"))
    rows.append(
        {
            "candidate_id": "gen_000",
            "level": "L0",
            "meta_version": "meta_v0",
            "sgm_certified": True,
            "composite_score": gen0["pareto"]["composite_score"],
            "pareto_hv": gen0["pareto"]["pareto_hypervolume"],
            "worst_margin_m": gen0["sitl"]["worst_corridor_margin_m"],
            "sgm_e_value": 1.0,
            "sgm_threshold": 32.9,
            "alpha_remaining": 0.05,
            "m7_flash_bytes": gen0["silicon"]["cortex_m7"]["flash_bytes"],
            "bbl_fpr_pct": gen0["bbl"]["mean_nominal_fpr_pct"],
            "note": "Frozen baseline (aleph-margin + fixed-dt fsw/mekf)",
        }
    )

    for ledger_name in ("sgm_ledger_l3_ablation.json", "sgm_ledger.json"):
        lp = EVIDENCE_DIR / ledger_name
        if not lp.exists():
            continue
        led = json.loads(lp.read_text(encoding="utf-8"))
        for ent in led.get("entries", []):
            cid = ent["candidate_id"]
            rec_p = ARCHIVE_DIR / cid / "receipt.json"
            rec = json.loads(rec_p.read_text(encoding="utf-8")) if rec_p.exists() else {}
            meta = ent.get("metadata", {})
            res = ent.get("result", {})
            rows.append(
                {
                    "candidate_id": cid,
                    "level": ent.get("level", "L3"),
                    "meta_version": meta.get("meta_version", "meta_v0"),
                    "sgm_certified": bool(res.get("certified", False)),
                    "composite_score": float(rec.get("pareto", {}).get("composite_score", meta.get("composite_score", meta.get("l4_composite", 0.0)))),
                    "pareto_hv": float(rec.get("pareto", {}).get("pareto_hypervolume", meta.get("pareto_hv", 0.0))),
                    "worst_margin_m": float(rec.get("sitl", {}).get("worst_corridor_margin_m", 0.0)),
                    "sgm_e_value": float(res.get("max_e_value", 1.0)),
                    "sgm_threshold": float(res.get("threshold_inv_alpha", 32.9)),
                    "alpha_remaining": float(ent.get("alpha_remaining", 0.05)),
                    "m7_flash_bytes": int(rec.get("silicon", {}).get("cortex_m7", {}).get("flash_bytes", 15896)),
                    "bbl_fpr_pct": float(rec.get("bbl", {}).get("mean_nominal_fpr_pct", 0.0)),
                    "note": str(res.get("reason", ""))[:96],
                }
            )
    return rows


def main() -> None:
    champ_id = "champion_gold"
    gen0_sitl_p = EVIDENCE_DIR / "sitl_dev_gen_000/bf_double_burst_compound.json"
    champ_sitl_p = EVIDENCE_DIR / f"sitl_dev_{champ_id}/bf_double_burst_compound.json"
    gen0_sitl = json.loads(gen0_sitl_p.read_text(encoding="utf-8")).get("trace", [])
    champ_sitl = json.loads(champ_sitl_p.read_text(encoding="utf-8")).get("trace", [])

    # Monte Carlo failure cone collapse (6 real 8 kHz pairs: gen_000 vs champion_gold)
    print("[OBSERVATORY] Running 6 paired Monte Carlo Betaflight 8 kHz runs for gen_000...")
    mc_gen0 = _run_mc_batch("gen_000")
    print("[OBSERVATORY] Running 6 paired Monte Carlo Betaflight 8 kHz runs for champion_gold...")
    mc_champ = _run_mc_batch(champ_id)

    # Worst adversary trace from Round 1
    adv_trace: list[dict[str, Any]] = []
    adv_r1_p = EVIDENCE_DIR / "adversary_round1.json"
    if adv_r1_p.exists():
        adv_r1 = json.loads(adv_r1_p.read_text(encoding="utf-8"))
        wspec = adv_r1.get("worst_spec")
        if wspec:
            adv_dir = EVIDENCE_DIR / f"adversary_r1_{adv_r1['champion_id']}"
            adv_file = adv_dir / f"{wspec['id']}.json"
            if adv_file.exists():
                adv_trace = json.loads(adv_file.read_text(encoding="utf-8")).get("trace", [])
    if not adv_trace:
        adv_trace = mc_gen0[0]

    # UZH-FPV Leica ground truth traces (gen_000 vs champion_gold)
    uzh_g0_all = json.loads((ARCHIVE_DIR / "gen_000/mekf_traces.json").read_text(encoding="utf-8"))
    uzh_ch_all = json.loads((ARCHIVE_DIR / champ_id / "mekf_traces.json").read_text(encoding="utf-8"))
    uzh_key = "uzh_fwd5_stall_450ms" if "uzh_fwd5_stall_450ms" in uzh_ch_all else next(iter(uzh_ch_all.keys()))
    uzh_gen0 = uzh_g0_all[uzh_key]
    uzh_champ = uzh_ch_all[uzh_key]

    sgm_ledger = json.loads((EVIDENCE_DIR / "sgm_ledger.json").read_text(encoding="utf-8"))
    lineage_rows = _build_lineage_rows()

    db_path = REPO_ROOT / "saved_dbs/aleph_godel_observatory_db"
    summary = build_observatory_db(
        db_path=db_path,
        gen0_sitl_trace=gen0_sitl,
        champ_sitl_trace=champ_sitl,
        mc_gen0_traces=mc_gen0,
        mc_champ_traces=mc_champ,
        adversary_trace=adv_trace,
        uzh_gen0_trace=uzh_gen0,
        uzh_champ_trace=uzh_champ,
        sgm_ledger=sgm_ledger,
        lineage_summary=lineage_rows,
    )
    (EVIDENCE_DIR / "observatory_db_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print("[OBSERVATORY BUILT]", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
