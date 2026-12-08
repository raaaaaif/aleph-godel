#!/usr/bin/env python3
"""Bundle real measured `aleph-godel` evidence JSONs for the static inspection observatory."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = REPO_ROOT / "evidence"
ARCHIVE = REPO_ROOT / "archive"
OUT_JS = REPO_ROOT / "observatory/dashboard/evidence_bundle.js"


def _load(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def main() -> None:
    campaign = _load(EVIDENCE / "rsi_campaign_summary.json")
    sealed = _load(EVIDENCE / "sealed_final_eval.json")
    ledger = _load(EVIDENCE / "sgm_ledger.json")
    l3_ledger = _load(EVIDENCE / "sgm_ledger_l3_ablation.json")
    repro_sil = _load(EVIDENCE / "repro_silicon_gate.json")
    gen0 = _load(ARCHIVE / "gen_000/receipt.json")
    l3_best = _load(ARCHIVE / "l3_004/receipt.json")
    l4_best = _load(ARCHIVE / "champion_gold/receipt.json")

    # Compact UZH-FPV sealed traces for SVG attitude-error overlay
    uzh_g0 = _load(ARCHIVE / "sealed_gen_000/mekf_traces.json")
    uzh_ch = _load(ARCHIVE / "sealed_l4_sgm_champion/mekf_traces.json")
    uzh_key = "uzh_45_2_stall_450ms" if "uzh_45_2_stall_450ms" in uzh_ch else (next(iter(uzh_ch.keys())) if uzh_ch else "")
    uzh_curve = []
    if uzh_key and uzh_key in uzh_g0 and uzh_key in uzh_ch:
        g0_pts = uzh_g0[uzh_key]
        ch_pts = uzh_ch[uzh_key]
        stride = max(1, len(ch_pts) // 160)
        for i in range(0, min(len(g0_pts), len(ch_pts)), stride):
            uzh_curve.append(
                {
                    "t": round(float(ch_pts[i]["t_s"]), 2),
                    "g0": round(float(g0_pts[i]["att_err_deg"]), 2),
                    "ch": round(float(ch_pts[i]["att_err_deg"]), 2),
                }
            )

    bundle = {
        "campaign": campaign,
        "sealed": sealed,
        "sgm_ledger": ledger,
        "l3_ledger": l3_ledger,
        "gen0_silicon": gen0.get("silicon", {}),
        "l3_silicon": l3_best.get("silicon", {}),
        "l4_silicon": repro_sil if repro_sil else l4_best.get("silicon", {}),
        "l4_dev_pareto": l4_best.get("pareto", {}),
        "uzh_sealed_curve": uzh_curve,
        "uzh_sealed_case": uzh_key,
    }
    OUT_JS.parent.mkdir(parents=True, exist_ok=True)
    OUT_JS.write_text(
        "window.ALEPH_GODEL_EVIDENCE = " + json.dumps(bundle, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    print(f"Wrote {OUT_JS.relative_to(REPO_ROOT)} ({OUT_JS.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
