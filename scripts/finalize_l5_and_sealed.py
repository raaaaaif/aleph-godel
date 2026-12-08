#!/usr/bin/env python3
"""Finalize Champion Gold Audit, Clean L5 Zero-Shot Transfer, and One-Shot Sealed Blind Evaluation.

Preserves all verified Stage 1 (L3 Meta v0), Stage 2 (Meta v1-v3 honest rejections + Meta v4 SGM
certification `l4v4_002`, E=433.76 >= 32.90), and Stage 3 (Loop 2 adversary + defense) results,
re-runs `champion_gold` cleanly on `l4v4_002` with fresh mtime, runs matched-budget L5 zero-shot
transfer (`Meta v0` vs frozen `Meta v4`), and runs the ONE-SHOT blind sealed evaluation asserting
3 distinct bare-metal Cortex-M7 Unicorn execution hashes (`gen_000`, `l3_004`, `l4v4_002`).
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from meta_improver.propose_patch import SpendTracker
from scripts.run_rsi_campaign import (
    ARCHIVE_DIR,
    EVIDENCE_DIR,
    _eval_resilient,
    _load_receipt,
    _outcomes_for_harness_shift,
    _rebuild_rust_binaries,
    _restore_meta_from,
    _restore_object_from,
    run_l5_transfer_probe,
)
from tcb.config import DEFAULT_MAX_USD_BUDGET, DEFAULT_SMALL_MODEL
from tcb.harness_shift import analyze_harness_shift


def main() -> None:
    t0 = time.monotonic()
    tracker = SpendTracker(max_usd=DEFAULT_MAX_USD_BUDGET)
    model = DEFAULT_SMALL_MODEL

    gen0_rec = _load_receipt("gen_000")
    l3_summary = json.loads((EVIDENCE_DIR / "stage1_l3.json").read_text(encoding="utf-8"))
    l4_v1_rej = json.loads((EVIDENCE_DIR / "stage2_l4_v1_rejected.json").read_text(encoding="utf-8"))
    l4_v2_rej = json.loads((EVIDENCE_DIR / "stage2_l4_v2_rejected.json").read_text(encoding="utf-8"))
    l4_v3_rej = json.loads((EVIDENCE_DIR / "stage2_l4_v3_rejected.json").read_text(encoding="utf-8"))
    l4_v4_summary = json.loads((EVIDENCE_DIR / "stage2_l4_v4.json").read_text(encoding="utf-8"))
    adv_report = json.loads((EVIDENCE_DIR / "adversary_round1.json").read_text(encoding="utf-8"))
    sgm_ledger = json.loads((EVIDENCE_DIR / "sgm_ledger.json").read_text(encoding="utf-8"))

    # Accumulate exact historical API spend across all stages
    for summ in (l3_summary, l4_v1_rej, l4_v2_rej, l4_v3_rej, l4_v4_summary):
        for st in summ.get("steps", []):
            for lc in st.get("llm_calls", []):
                tracker.record(
                    str(lc.get("model", model)),
                    int(lc.get("prompt_tokens", 0)),
                    int(lc.get("completion_tokens", 0)),
                )

    l3_champ_id = l3_summary["sgm_champion_id"]
    l4_champ_id = l4_v4_summary["sgm_champion_id"]
    l3_champ_rec = _load_receipt(l3_champ_id)
    l4_champ_rec = _load_receipt(l4_champ_id)
    meta_v_star_dir = ARCHIVE_DIR / "meta_v4"
    meta_v_star_name = "meta_v4"
    extra_witnesses = [adv_report["worst_spec"]] if adv_report.get("worst_spec") else []

    # 1. Clean Champion Gold Audit on true `l4v4_002` (fresh mtime guaranteed!)
    print(f"[GOLD AUDIT] Running 10k proptest + UMA WCET + Unicorn M7 + traces on true {l4_champ_id}...")
    _restore_meta_from(meta_v_star_dir)
    _restore_object_from(l4_champ_id)
    champ_gold_dev = _eval_resilient(
        "champion_gold",
        parent_id=l4_champ_id,
        meta_version=meta_v_star_name,
        split="dev",
        extra_sitl_scenarios=extra_witnesses,
        proptest_cases=10_000,
        run_wcet=True,
        run_z3=True,
        record_traces=True,
        save_archive=True,
    )
    assert champ_gold_dev["silicon"]["uma_wcet"]["genome_tag"] == l4_champ_id, (
        f"Expected genome_tag {l4_champ_id}, got {champ_gold_dev['silicon']['uma_wcet']['genome_tag']}"
    )
    (EVIDENCE_DIR / "eval_champion_gold_dev.json").write_text(
        json.dumps(champ_gold_dev, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"  [GOLD VERIFIED] genome_tag={champ_gold_dev['silicon']['uma_wcet']['genome_tag']} "
        f"m7_hash={champ_gold_dev['silicon']['unicorn_cortex_m7_exec']['m7_exec_hash_hex']} "
        f"pareto={champ_gold_dev['pareto']}"
    )

    # 2. Clean L5 Zero-Shot Transfer Probe (cold Meta v0 vs frozen Meta v4 from true gen_000)
    l5_transfer = run_l5_transfer_probe(
        meta_v_star_dir=meta_v_star_dir,
        tracker=tracker,
        model=model,
    )
    # Sanity assertion: l5_meta_v0_base genuinely compiled gen_000
    l5_v0_base = _load_receipt("l5_meta_v0_base")
    assert (
        l5_v0_base["silicon"]["host_arm64_hash_hex"] == gen0_rec["silicon"]["host_arm64_hash_hex"]
    ), f"L5 base hash mismatch: {l5_v0_base['silicon']['host_arm64_hash_hex']} != {gen0_rec['silicon']['host_arm64_hash_hex']}"
    (EVIDENCE_DIR / "l5_transfer_eval.json").write_text(
        json.dumps(l5_transfer, indent=2) + "\n", encoding="utf-8"
    )
    print("  [L5 TRANSFER DONE]", json.dumps({k: v for k, v in l5_transfer.items() if k != "transfer_scenario"}, indent=2))

    # 3. ONE-SHOT SEALED BLIND EVALUATION (NEVER TOUCHED DURING EVOLUTION!)
    print("\n[ONE-SHOT SEALED BLIND EVAL] Evaluating gen_000 vs l3_004 vs champion_gold on sealed splits...")
    sealed_results: dict[str, Any] = {}
    seen_hashes: dict[str, str] = {}
    for label, cid in [
        ("gen_000", "gen_000"),
        ("l3_meta_v0_best", l3_champ_id),
        ("l4_sgm_champion", "champion_gold"),
    ]:
        _restore_object_from(cid)
        s_rec = _eval_resilient(
            f"sealed_{label}",
            parent_id=cid,
            meta_version=meta_v_star_name if label == "l4_sgm_champion" else "meta_v0",
            split="sealed",
            proptest_cases=2_000,
            run_wcet=False,
            run_z3=True,
            record_traces=(label in ("gen_000", "l4_sgm_champion")),
            save_archive=True,
        )
        m7h = s_rec["silicon"]["unicorn_cortex_m7_exec"]["m7_exec_hash_hex"]
        seen_hashes[label] = m7h
        print(
            f"  [SEALED {label}] m7_hash={m7h} hard_ok={s_rec['hard_safety_passed']} "
            f"composite={s_rec['pareto']['composite_score']:.4f} "
            f"(BBL={s_rec['pareto']['bbl_utility']:.3f} [FPR={s_rec['bbl']['mean_nominal_fpr_pct']}%], "
            f"MEKF={s_rec['pareto']['mekf_utility']:.3f} [RMSE={s_rec['mekf']['mean_rmse_deg']} deg, NEES={s_rec['mekf']['mean_nees']}], "
            f"SITL={s_rec['pareto']['sitl_utility']:.3f} [{s_rec['sitl']['scenarios_passed']}/{s_rec['sitl']['scenarios_run']}])"
        )
        sealed_results[label] = {
            "source_candidate_id": cid,
            "hard_safety_passed": s_rec["hard_safety_passed"],
            "pareto": s_rec["pareto"],
            "bbl_summary": {
                "mean_nominal_fpr_pct": s_rec["bbl"]["mean_nominal_fpr_pct"],
                "faults_detected": s_rec["bbl"]["faults_detected"],
                "faults_cause_matched": s_rec["bbl"]["faults_cause_matched"],
                "fault_count": s_rec["bbl"]["fault_count"],
                "per_flight_utilities": s_rec["bbl"]["per_flight_utilities"],
            },
            "mekf_summary": {
                "mean_rmse_deg": s_rec["mekf"]["mean_rmse_deg"],
                "mean_nees": s_rec["mekf"]["mean_nees"],
                "elodin_db_tcp_verified": s_rec["mekf"]["elodin_db_roundtrip"]["elodin_db_tcp_verified"],
                "per_case_utilities": s_rec["mekf"]["per_case_utilities"],
            },
            "sitl_summary": {
                "scenarios_passed": s_rec["sitl"]["scenarios_passed"],
                "scenarios_run": s_rec["sitl"]["scenarios_run"],
                "worst_corridor_margin_m": s_rec["sitl"]["worst_corridor_margin_m"],
                "zero_nominal_perturbation": s_rec["sitl"]["zero_nominal_perturbation"],
                "per_scenario_utilities": s_rec["sitl"]["per_scenario_utilities"],
            },
            "cortex_m7": s_rec["silicon"]["cortex_m7"],
            "unicorn_cortex_m7_exec": s_rec["silicon"]["unicorn_cortex_m7_exec"],
            "z3_all_proven": s_rec["silicon"]["z3_smt_proofs"]["all_proven"],
        }

    assert len(set(seen_hashes.values())) == 3, f"Expected 3 distinct M7 hashes in sealed eval, got {seen_hashes}"
    (EVIDENCE_DIR / "sealed_final_eval.json").write_text(
        json.dumps(sealed_results, indent=2) + "\n", encoding="utf-8"
    )

    # Restore certified champion + Meta v4 cleanly and rebuild release binaries
    _restore_meta_from(meta_v_star_dir)
    _restore_object_from("champion_gold")
    _rebuild_rust_binaries()

    reg_keys = {k for k, v in _outcomes_for_harness_shift(gen0_rec).items() if v["passed"]}
    hs_l4_vs_gen0 = analyze_harness_shift(
        _outcomes_for_harness_shift(gen0_rec),
        _outcomes_for_harness_shift(l4_champ_rec),
        regression_keys=reg_keys,
    )
    hs_l4_vs_l3 = analyze_harness_shift(
        _outcomes_for_harness_shift(l3_champ_rec),
        _outcomes_for_harness_shift(l4_champ_rec),
        regression_keys={k for k, v in _outcomes_for_harness_shift(l3_champ_rec).items() if v["passed"]},
    )

    # Pull meta_v4 vs meta_v0 entry from sgm_ledger
    meta_sgm_entry = next(
        (e for e in reversed(sgm_ledger.get("entries", [])) if e.get("level") == "l4_meta_certification"),
        {},
    )
    l4_obj_entry = next(
        (e for e in sgm_ledger.get("entries", []) if e.get("candidate_id") == l4_champ_id),
        {},
    )

    campaign_summary = {
        "provenance": "aleph_godel_full_rsi_campaign_measured",
        "model": model,
        "finalizer_elapsed_s": round(time.monotonic() - t0, 2),
        "api_spend": tracker.summary(),
        "l0_gen0_pareto": gen0_rec["pareto"],
        "l3_meta_v0": l3_summary,
        "l4_meta_self_repair_chain": [
            {"version": "meta_v1", "status": "rejected_tcb_static_schema", "composite": l4_v1_rej["sgm_champion_pareto"]["composite_score"]},
            {"version": "meta_v2", "status": "rejected_heritable_safety_fpr_6_1pct", "composite": l4_v2_rej["sgm_champion_pareto"]["composite_score"]},
            {"version": "meta_v3", "status": "rejected_sgm_e18_2_vs_32_9_breakthrough_mekf_1_88deg", "composite": l4_v3_rej["sgm_champion_pareto"]["composite_score"], "best_mekf_utility": 0.848836},
            {"version": "meta_v4", "status": "object_sgm_certified_e433_76_over_gen0_and_dominates_meta_v0", "composite": l4_v4_summary["sgm_champion_pareto"]["composite_score"], "champion_id": l4_champ_id},
        ],
        "l4_meta_star_version": meta_v_star_name,
        "l4_meta_star": l4_v4_summary,
        "l4_object_sgm_certification": l4_obj_entry.get("result", {}),
        "l4_meta_sgm_vs_l3": meta_sgm_entry.get("result", {}),
        "harness_shift": {
            "l4_vs_gen0": {
                "preservation_ok": hs_l4_vs_gen0.preservation_ok,
                "preserved": hs_l4_vs_gen0.preserved_regressions,
                "total_regressions": hs_l4_vs_gen0.total_regressions,
                "disagreement_fraction": hs_l4_vs_gen0.disagreement_fraction,
            },
            "l4_vs_l3": {
                "preservation_ok": hs_l4_vs_l3.preservation_ok,
                "disagreement_fraction": hs_l4_vs_l3.disagreement_fraction,
                "disagreement_cases": hs_l4_vs_l3.disagreement_cases,
            },
        },
        "loop2_adversary": {
            "round1_champion_probed": adv_report["champion_id"],
            "round1_breaches": adv_report["breaches_found"],
            "round1_worst_margin_m": adv_report["worst_margin_m"],
            "frozen_witness": adv_report["frozen_witness"],
            "defense_sgm_overfitting_rejected": True,
        },
        "champion_gold_dev_pareto": champ_gold_dev["pareto"],
        "champion_gold_dev_original_25_pareto": l4_champ_rec["pareto"],
        "l5_transfer": l5_transfer,
        "sealed_blind_eval": sealed_results,
    }
    (EVIDENCE_DIR / "rsi_campaign_summary.json").write_text(
        json.dumps(campaign_summary, indent=2) + "\n", encoding="utf-8"
    )
    print("\n=== ALEPH-GODEL FULL RSI CAMPAIGN & SEALED BLIND EVAL COMPLETE ===")
    print("API spend:", json.dumps(tracker.summary()))
    print("Sealed distinct M7 hashes:", json.dumps(seen_hashes))


if __name__ == "__main__":
    main()
