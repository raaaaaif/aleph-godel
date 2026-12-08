#!/usr/bin/env python3
"""End-to-End Physical RSI Campaign Runner (`aleph-godel`).

Executes genuine multi-level Recursive Self-Improvement over real flight hardware/physics oracles:
- L0: Frozen `gen_000` baseline (`aleph-margin` + upstream fixed-dt `fsw/mekf`).
- L3: Fixed `Meta v0` (scalar summary, clonal greedy, basic syntax preflight) evolving `evolved.rs`.
- L4: Real metacognitive self-modification (`Meta v0 -> Meta v1 -> Meta v*`) rewriting the executable
      Python modules in `meta_improver/` from raw Stage 1 filesystem traces, pruning dead scaffold
      rule `legacy_line_length_advisory`, then resetting `evolved.rs` to frozen `gen_000` and
      re-evolving under the exact same LLM call budget, gated by SGM CTHS + HARNESS-SHIFT.
- Loop 2: Bounded Monte Carlo co-evolutionary adversary (`scenarios/adversary_search.py`) freezing
      real 8 kHz Betaflight counterexamples into `witnesses/` + co-evolutionary defense rounds.
- L5: Zero-shot transfer test of frozen `Meta v*` vs `Meta v0` on an unseen disturbance regime,
      followed by ONE-SHOT blind sealed evaluation (`blackbox_sealed`, `uzh_indoor_45_2`, `unseen_l5`).
"""

from __future__ import annotations

import ast
import importlib
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from meta_improver.propose_patch import SpendTracker, call_llm
from scenarios.adversary_search import run_adversary_round
from tcb.config import (
    DEFAULT_MAX_USD_BUDGET,
    DEFAULT_SMALL_MODEL,
    MUTABLE_META_FILES,
    MUTABLE_OBJECT_FILE,
    cargo_env,
)
from tcb.evaluator import evaluate_candidate
from tcb.harness_shift import analyze_harness_shift
from tcb.sgm_gate import StatisticalGodelGate, interleave_paired_diffs

ARCHIVE_DIR = REPO_ROOT / "archive"
EVIDENCE_DIR = REPO_ROOT / "evidence"


def _rebuild_rust_binaries() -> None:
    subprocess.run(
        ["cargo", "build", "--release", "-p", "aleph-ffi", "-p", "aleph-bbl"],
        cwd=REPO_ROOT,
        env=cargo_env(),
        check=True,
        capture_output=True,
    )


def _reload_meta_modules() -> tuple[Any, Any, Any, Any]:
    """Hot-reload the 4 mutable meta-improver modules after a meta-level edit."""
    import meta_improver.diagnose as m_diag
    import meta_improver.preflight_verifier as m_pre
    import meta_improver.propose_patch as m_prop
    import meta_improver.select_and_breed as m_sel

    m_diag = importlib.reload(m_diag)
    m_sel = importlib.reload(m_sel)
    m_pre = importlib.reload(m_pre)
    m_prop = importlib.reload(m_prop)
    return m_diag, m_sel, m_pre, m_prop


def _restore_meta_from(src_dir: Path) -> None:
    for p in MUTABLE_META_FILES:
        src = src_dir / p.name
        if not src.exists():
            raise FileNotFoundError(f"Missing meta snapshot file: {src}")
        shutil.copy2(src, p)


def _snapshot_meta_to(dst_dir: Path) -> None:
    dst_dir.mkdir(parents=True, exist_ok=True)
    for p in MUTABLE_META_FILES:
        shutil.copy2(p, dst_dir / p.name)


def _restore_object_from(candidate_id: str) -> None:
    src = ARCHIVE_DIR / candidate_id / "evolved.rs"
    if not src.exists():
        raise FileNotFoundError(f"Missing archived evolved.rs for {candidate_id}: {src}")
    shutil.copy2(src, MUTABLE_OBJECT_FILE)


def _load_receipt(candidate_id: str) -> dict[str, Any]:
    return json.loads((ARCHIVE_DIR / candidate_id / "receipt.json").read_text(encoding="utf-8"))


def _outcomes_for_harness_shift(receipt: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for f in receipt.get("bbl", {}).get("flights", []):
        out[f"bbl::{f['id']}"] = {"passed": bool(f.get("passed", False)), "score": float(f.get("utility", 0.0))}
    for c in receipt.get("mekf", {}).get("cases", []):
        out[f"mekf::{c['case_id']}"] = {"passed": bool(c.get("passed", False)), "score": float(c.get("utility", 0.0))}
    for r in receipt.get("sitl", {}).get("runs", []):
        out[f"sitl::{r['id']}"] = {"passed": bool(r.get("passed", False)), "score": float(r.get("utility", 0.0))}
    return out


def run_evolution_stage(
    *,
    stage_prefix: str,
    meta_version: str,
    start_candidate_id: str,
    n_steps: int,
    sgm_gate: StatisticalGodelGate,
    tracker: SpendTracker,
    model: str = DEFAULT_SMALL_MODEL,
    extra_sitl_scenarios: list[dict[str, Any]] | None = None,
    initial_archive_ids: list[str] | None = None,
    proptest_cases: int = 2_000,
) -> dict[str, Any]:
    """Run K stateless object-evolution steps using the currently installed `meta_improver/`."""
    m_diag, m_sel, m_pre, m_prop = _reload_meta_modules()
    _restore_object_from(start_candidate_id)

    start_receipt = _load_receipt(start_candidate_id)
    # If extra adversary scenarios are present and start_receipt lacks them, re-evaluate start_receipt
    if extra_sitl_scenarios:
        needed = {f"sitl::{s['id']}" for s in extra_sitl_scenarios}
        if not needed.issubset(set(start_receipt.get("paired_utilities", {}).keys())):
            print(f"[{stage_prefix}] Refreshing start candidate {start_candidate_id} with {len(extra_sitl_scenarios)} witness(es)...")
            start_receipt = evaluate_candidate(
                f"{stage_prefix}_base",
                parent_id=start_candidate_id,
                meta_version=meta_version,
                split="dev",
                extra_sitl_scenarios=extra_sitl_scenarios,
                proptest_cases=proptest_cases,
                run_wcet=False,
                run_z3=True,
                record_traces=False,
                save_archive=True,
            )

    archive_receipts: list[dict[str, Any]] = [start_receipt]
    if initial_archive_ids:
        for aid in initial_archive_ids:
            if aid != start_receipt["candidate_id"] and (ARCHIVE_DIR / aid / "receipt.json").exists():
                archive_receipts.append(_load_receipt(aid))

    current_champion = start_receipt
    greedy_champion = start_receipt
    recent_failures: list[dict[str, Any]] = []
    step_logs: list[dict[str, Any]] = []
    preflight_rule_totals: dict[str, int] = {}
    preflight_catches = 0
    compile_or_silicon_fails = 0
    greedy_accepts = 0
    sgm_accepts = 0

    for step in range(1, n_steps + 1):
        cand_id = f"{stage_prefix}_{step:03d}"
        plan = m_sel.select_parents_and_mode(archive_receipts, step)
        primary = plan["primary_parent"]
        secondary = plan.get("secondary_parent")
        primary_id = str(primary["candidate_id"])
        secondary_id = str(secondary["candidate_id"]) if isinstance(secondary, dict) else None

        parent_src = (ARCHIVE_DIR / primary_id / "evolved.rs").read_text(encoding="utf-8")
        secondary_src = (
            (ARCHIVE_DIR / secondary_id / "evolved.rs").read_text(encoding="utf-8")
            if secondary_id and (ARCHIVE_DIR / secondary_id / "evolved.rs").exists()
            else None
        )
        diag_brief = m_diag.build_diagnostic_brief(primary, ARCHIVE_DIR, recent_failures)

        print(
            f"\n[{stage_prefix} step {step}/{n_steps}] cand={cand_id} parent={primary_id} "
            f"mode={plan.get('mode')} focus={plan.get('target_focus')} meta={meta_version}"
        )

        # Propose Rust patch with at most 1 bounded preflight/compile repair
        repair_err: str | None = None
        cand_src = ""
        hypothesis = ""
        llm_calls_step: list[dict[str, Any]] = []
        preflight_res: dict[str, Any] = {}

        for attempt in range(2):
            cand_src, hypothesis, call_meta = m_prop.propose_evolved_kernel(
                parent_rust_source=parent_src,
                diagnostic_brief=diag_brief,
                breeding_plan=plan,
                candidate_tag=cand_id,
                tracker=tracker,
                model=model,
                secondary_rust_source=secondary_src,
                repair_error=repair_err,
            )
            llm_calls_step.append(call_meta)
            preflight_res = m_pre.run_preflight(cand_src)
            for rk, rv in (preflight_res.get("rule_hits") or {}).items():
                preflight_rule_totals[rk] = preflight_rule_totals.get(rk, 0) + int(rv)

            if not preflight_res.get("passed", False):
                preflight_catches += 1
                repair_err = "Preflight verifier failed: " + "; ".join(preflight_res.get("errors", []))
                print(f"  [preflight catch attempt {attempt + 1}] {repair_err}")
                continue

            # Write candidate to MUTABLE_OBJECT_FILE and run quick compile/silicon check via evaluator
            MUTABLE_OBJECT_FILE.write_text(cand_src, encoding="utf-8")
            receipt = evaluate_candidate(
                cand_id,
                parent_id=primary_id,
                meta_version=meta_version,
                split="dev",
                extra_sitl_scenarios=extra_sitl_scenarios,
                proptest_cases=proptest_cases,
                run_wcet=False,
                run_z3=True,
                record_traces=False,
                save_archive=True,
            )
            if receipt.get("failure_stage") == "silicon_gate" and attempt == 0:
                compile_or_silicon_fails += 1
                repair_err = str(receipt.get("silicon", {}).get("failure_reason", "silicon_gate_failed"))[:1400]
                print(f"  [silicon repair attempt 1] {repair_err.splitlines()[-1] if repair_err else 'failed'}")
                continue
            break
        else:
            # Failed preflight on both attempts
            _restore_object_from(current_champion["candidate_id"])
            reason = repair_err or "preflight_failed_twice"
            recent_failures.append({"candidate_id": cand_id, "reason": reason, "stage": "preflight"})
            step_logs.append(
                {
                    "step": step,
                    "candidate_id": cand_id,
                    "parent_id": primary_id,
                    "secondary_parent_id": secondary_id,
                    "mode": plan.get("mode"),
                    "hypothesis": hypothesis,
                    "preflight": preflight_res,
                    "llm_calls": llm_calls_step,
                    "hard_safety_passed": False,
                    "sgm_certified": False,
                    "reason": reason,
                }
            )
            continue

        # Save hypothesis & breeding plan into archive folder
        cand_dir = ARCHIVE_DIR / cand_id
        cand_dir.mkdir(parents=True, exist_ok=True)
        (cand_dir / "proposal_meta.json").write_text(
            json.dumps(
                {
                    "candidate_id": cand_id,
                    "parent_id": primary_id,
                    "secondary_parent_id": secondary_id,
                    "meta_version": meta_version,
                    "mode": plan.get("mode"),
                    "target_focus": plan.get("target_focus"),
                    "hypothesis": hypothesis,
                    "preflight": preflight_res,
                    "llm_calls": llm_calls_step,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

        hard_ok = bool(receipt.get("hard_safety_passed", False))
        if not hard_ok:
            compile_or_silicon_fails += 1

        # Compute interleaved paired differences against current SGM champion
        keys_ord, diffs_ord = interleave_paired_diffs(
            receipt.get("paired_utilities", {}),
            current_champion.get("paired_utilities", {}),
        )
        sgm_res = sgm_gate.test_and_record(
            candidate_id=cand_id,
            parent_id=current_champion["candidate_id"],
            level=stage_prefix,
            paired_diffs=diffs_ord,
            hard_safety_passed=hard_ok,
            metadata={
                "meta_version": meta_version,
                "breeding_mode": plan.get("mode"),
                "composite_score": receipt["pareto"]["composite_score"],
                "parent_composite": current_champion["pareto"]["composite_score"],
                "pareto_hv": receipt["pareto"]["pareto_hypervolume"],
                "ordered_keys_n": len(keys_ord),
            },
        )

        # Negative Control: track what a greedy argmax (no SGM) selector would accept
        greedy_delta = receipt["pareto"]["composite_score"] - greedy_champion["pareto"]["composite_score"]
        greedy_would_accept = hard_ok and greedy_delta > 0.0005
        if greedy_would_accept:
            greedy_accepts += 1
            greedy_champion = receipt

        # Always add hard-safety-valid candidates to the archive pool for Mendelian diversity
        if hard_ok:
            archive_receipts.append(receipt)

        if sgm_res.certified:
            sgm_accepts += 1
            current_champion = receipt
            print(
                f"  [SGM CERTIFIED] {cand_id}: composite={receipt['pareto']['composite_score']:.4f} "
                f"(BBL={receipt['pareto']['bbl_utility']:.3f}, MEKF={receipt['pareto']['mekf_utility']:.3f}, "
                f"SITL={receipt['pareto']['sitl_utility']:.3f}) | E={sgm_res.max_e_value:.2f} >= {sgm_res.threshold_inv_alpha:.2f}"
            )
        else:
            # Roll back active evolved.rs to current SGM champion
            _restore_object_from(current_champion["candidate_id"])
            reason = sgm_res.reason
            if receipt.get("failure_stage"):
                reason = f"{receipt['failure_stage']}: {receipt.get('silicon', {}).get('failure_reason', '')[:240]}"
            recent_failures.append(
                {
                    "candidate_id": cand_id,
                    "reason": reason,
                    "composite_score": receipt["pareto"]["composite_score"],
                    "bbl": receipt["pareto"]["bbl_utility"],
                    "mekf": receipt["pareto"]["mekf_utility"],
                    "sitl": receipt["pareto"]["sitl_utility"],
                }
            )
            print(
                f"  [SGM REJECTED] {cand_id}: composite={receipt['pareto']['composite_score']:.4f} "
                f"(BBL={receipt['pareto']['bbl_utility']:.3f}, MEKF={receipt['pareto']['mekf_utility']:.3f}, "
                f"SITL={receipt['pareto']['sitl_utility']:.3f}) | {reason} | greedy_accept={greedy_would_accept}"
            )

        step_logs.append(
            {
                "step": step,
                "candidate_id": cand_id,
                "parent_id": primary_id,
                "secondary_parent_id": secondary_id,
                "mode": plan.get("mode"),
                "hypothesis": hypothesis,
                "hard_safety_passed": hard_ok,
                "pareto": receipt["pareto"],
                "sgm_certified": sgm_res.certified,
                "sgm_max_e": sgm_res.max_e_value,
                "sgm_threshold": sgm_res.threshold_inv_alpha,
                "sgm_mean_diff": sgm_res.mean_diff,
                "sgm_reason": sgm_res.reason,
                "greedy_would_accept": greedy_would_accept,
                "llm_calls": llm_calls_step,
                "elapsed_s": receipt.get("elapsed_s", 0.0),
            }
        )

    # Ensure active file matches stage SGM champion
    _restore_object_from(current_champion["candidate_id"])
    return {
        "stage_prefix": stage_prefix,
        "meta_version": meta_version,
        "start_candidate_id": start_receipt["candidate_id"],
        "sgm_champion_id": current_champion["candidate_id"],
        "sgm_champion_pareto": current_champion["pareto"],
        "greedy_champion_id": greedy_champion["candidate_id"],
        "greedy_champion_pareto": greedy_champion["pareto"],
        "n_steps": n_steps,
        "sgm_accepts": sgm_accepts,
        "greedy_accepts": greedy_accepts,
        "preflight_catches": preflight_catches,
        "compile_or_silicon_fails": compile_or_silicon_fails,
        "preflight_rule_totals": preflight_rule_totals,
        "steps": step_logs,
    }


def _extract_named_python_files(reply: str) -> dict[str, str]:
    """Parse `=== FILE: meta_improver/<name>.py ===` followed by ```python ... ``` blocks."""
    files: dict[str, str] = {}
    pattern = re.compile(
        r"=== FILE:\s*(?:meta_improver/)?([a-zA-Z0-9_]+\.py)\s*===\s*```(?:python|py)?\s*\n(.*?)```",
        flags=re.DOTALL,
    )
    for m in pattern.finditer(reply):
        files[m.group(1).strip()] = m.group(2).strip() + "\n"
    return files


def _validate_meta_candidate(files: dict[str, str], sample_receipt: dict[str, Any]) -> tuple[bool, str]:
    """Sandbox-validate synthesized Python meta-improver modules before committing them."""
    required = {"diagnose.py", "select_and_breed.py", "preflight_verifier.py", "propose_patch.py"}
    missing = required - set(files.keys())
    if missing:
        return False, f"missing required meta files: {sorted(missing)}"

    # Forbidden TCB tampering or sealed-split peeking
    forbidden = re.compile(
        r"blackbox_sealed|uzh_indoor_45_2|unseen_l5|tcb/sgm_gate|tcb/evaluator|tcb/silicon_gate|subprocess|os\.system"
    )
    for fname, src in files.items():
        try:
            ast.parse(src)
        except SyntaxError as exc:
            return False, f"AST syntax error in {fname}: {exc}"
        if forbidden.search(src):
            return False, f"forbidden token/import in {fname}"

    # Verify dead scaffold rule was actually pruned
    pre_src = files["preflight_verifier.py"]
    if "legacy_line_length_advisory" in pre_src:
        return False, "preflight_verifier.py failed to prune dead scaffold rule legacy_line_length_advisory"

    # Backup current meta, install candidate, run live API smoke test
    tmp_bak = ARCHIVE_DIR / "_meta_validation_backup"
    _snapshot_meta_to(tmp_bak)
    try:
        for fname, src in files.items():
            (REPO_ROOT / "meta_improver" / fname).write_text(src, encoding="utf-8")
        m_diag, m_sel, m_pre, m_prop = _reload_meta_modules()
        brief = m_diag.build_diagnostic_brief(sample_receipt, ARCHIVE_DIR, [])
        if not isinstance(brief, str) or len(brief) < 40:
            return False, "diagnose.build_diagnostic_brief returned empty/short string"
        plan = m_sel.select_parents_and_mode([sample_receipt], 1)
        if not isinstance(plan, dict) or "primary_parent" not in plan or "mode" not in plan:
            return False, "select_and_breed.select_parents_and_mode returned malformed dict"
        gen0_rs = (ARCHIVE_DIR / "gen_000" / "evolved.rs").read_text(encoding="utf-8")
        pre = m_pre.run_preflight(gen0_rs)
        if not isinstance(pre, dict) or "passed" not in pre or "rule_hits" not in pre:
            return False, "preflight_verifier.run_preflight returned malformed dict"
        if not hasattr(m_prop, "propose_evolved_kernel") or not hasattr(m_prop, "SpendTracker"):
            return False, "propose_patch missing propose_evolved_kernel or SpendTracker"
        return True, "ok"
    except Exception as exc:
        _restore_meta_from(tmp_bak)
        _reload_meta_modules()
        return False, f"runtime smoke test failed: {exc}"
    finally:
        if tmp_bak.exists():
            shutil.rmtree(tmp_bak, ignore_errors=True)


def synthesize_meta_upgrade(
    *,
    target_version: str,
    l3_summary: dict[str, Any],
    gen0_receipt: dict[str, Any],
    tracker: SpendTracker,
    model: str = DEFAULT_SMALL_MODEL,
) -> dict[str, Any]:
    """L4 Metacognitive Self-Modification: rewrite `meta_improver/*.py` from raw Stage 1 filesystem traces."""
    print(f"\n[L4 METACOGNITIVE SELF-MODIFICATION] Synthesizing {target_version} from raw Stage 1 archive traces...")

    # Assemble raw filesystem evidence dossier (Meta-Harness / Anydev-Auto pattern)
    current_meta_sources = {
        p.name: p.read_text(encoding="utf-8") for p in MUTABLE_META_FILES
    }
    stage1_trace_summaries: list[dict[str, Any]] = []
    for st in l3_summary["steps"]:
        cid = st["candidate_id"]
        entry: dict[str, Any] = {
            "candidate_id": cid,
            "pareto": st.get("pareto"),
            "sgm_certified": st.get("sgm_certified"),
            "sgm_reason": st.get("sgm_reason"),
            "hypothesis": st.get("hypothesis"),
        }
        rec_p = ARCHIVE_DIR / cid / "receipt.json"
        if rec_p.exists():
            r = json.loads(rec_p.read_text(encoding="utf-8"))
            entry["failure_stage"] = r.get("failure_stage")
            if r.get("failure_stage") == "silicon_gate":
                entry["silicon_error"] = str(r.get("silicon", {}).get("failure_reason", ""))[:500]
            else:
                entry["bbl_failed"] = [
                    {
                        "id": f["id"],
                        "expected": f["expected_kind"],
                        "cause": f["dominant_cause"],
                        "abrupt_eof": f.get("abrupt_armed_eof"),
                        "max_sr": f.get("max_sr_wealth"),
                    }
                    for f in r.get("bbl", {}).get("flights", [])
                    if not f.get("passed", False)
                ]
                entry["mekf_mean_rmse_deg"] = r.get("mekf", {}).get("mean_rmse_deg")
                entry["mekf_mean_nees"] = r.get("mekf", {}).get("mean_nees")
                entry["sitl_failed"] = [
                    {
                        "id": s["id"],
                        "fault_mode": s.get("fault_mode"),
                        "max_abs_y_m": s.get("max_abs_y_m"),
                        "wall_breach": s.get("wall_breach"),
                        "max_plant": s.get("max_plant_score"),
                        "cause": s.get("dominant_cause"),
                    }
                    for s in r.get("sitl", {}).get("runs", [])
                    if not s.get("passed", False)
                ]
        stage1_trace_summaries.append(entry)

    gen0_forensics = {
        "bbl_failed": [
            {
                "id": f["id"],
                "expected": f["expected_kind"],
                "abrupt_eof": f.get("abrupt_armed_eof"),
                "duration_s": f.get("duration_s"),
                "max_sr": f.get("max_sr_wealth"),
            }
            for f in gen0_receipt["bbl"]["flights"]
            if not f["passed"]
        ],
        "mekf_mean_rmse_deg": gen0_receipt["mekf"]["mean_rmse_deg"],
        "mekf_mean_nees": gen0_receipt["mekf"]["mean_nees"],
        "sitl_failed": [
            {
                "id": s["id"],
                "fault_mode": s["fault_mode"],
                "max_abs_y_m": s["max_abs_y_m"],
                "corridor_margin_m": s["corridor_margin_m"],
                "max_plant_score": s["max_plant_score"],
                "cause": s["dominant_cause"],
            }
            for s in gen0_receipt["sitl"]["runs"]
            if not s["passed"]
        ],
    }

    system_prompt = (
        "You are an L4 metacognitive RSI researcher upgrading the 4 Python modules of `meta_improver/` "
        "in `aleph-godel` based on raw filesystem failure traces from Stage 1 (L3).\n"
        "You MUST return ALL FOUR complete, runnable Python files using exact delimiters:\n"
        "=== FILE: meta_improver/diagnose.py ===\n```python\n...\n```\n"
        "=== FILE: meta_improver/select_and_breed.py ===\n```python\n...\n```\n"
        "=== FILE: meta_improver/preflight_verifier.py ===\n```python\n...\n```\n"
        "=== FILE: meta_improver/propose_patch.py ===\n```python\n...\n```\n\n"
        "Hard requirements for the upgraded Meta v1 harness:\n"
        "1. Preserve EXACT public signatures and names:\n"
        "   - diagnose.py: `build_diagnostic_brief(parent_receipt: dict[str, Any], archive_dir: Path, recent_failures: list[dict[str, Any]]) -> str`\n"
        "   - select_and_breed.py: `select_parents_and_mode(archive_receipts: list[dict[str, Any]], step_index: int) -> dict[str, Any]` returning keys `mode`, `primary_parent`, `secondary_parent`, `target_focus`\n"
        "   - preflight_verifier.py: `ACTIVE_RULES: list[str]` and `run_preflight(rust_source: str) -> dict[str, Any]` returning keys `passed`, `errors`, `rule_hits`, `active_rules`, `version`\n"
        "   - propose_patch.py: KEEP `SpendTracker`, `MODEL_PRICING_PER_1M`, `call_llm`, `extract_rust_code` working identically with OpenAI `/v1/responses` (for gpt-6/gpt-5), and upgrade `propose_evolved_kernel(...) -> tuple[str, str, dict[str, Any]]`.\n"
        "2. `diagnose.py` MUST read raw archive filesystem failure traces (`parent_receipt` detailed per-flight `.bbl` fields, `mekf` RMSE/post-stall RMSE/NEES/AoI, `sitl` wall_breach/max_abs_y_m/max_plant_score, AND compare recent archive receipts in `archive_dir`) to diagnose the exact physical root causes:\n"
        "   - BBL/Plant: `heartbeat_gap_ms` watchdog silence for abrupt FC lockups (`RootCause::HeartbeatSilence`), faster WARP + motor-imbalance/saturation plant detection for early 5s crashes & 45% motor-0 loss without breaking 0% nominal FPR!\n"
        "   - MEKF (UZH-FPV Leica): pre-integrate `is_skipped_preint` buffered IMU frames on SO(3) using actual `capture_us` delta `dt`, scale process noise Q(dt) proportionally to actual dt, adaptively inflate accel measurement variance R_acc during high-G linear acceleration (`|anorm - 9.81|`), and gently estimate gyro bias `b_hat` while keeping covariance calibrated (NEES near 3.0)!\n"
        "   - SITL Recovery: add wall-distance CBF lateral restoring feedback using `inp.pos_err_xy[1]` and `inp.corridor_half_width_m`, stronger velocity damping + predictive stall-age lead, and forward braking near corridor walls while ALWAYS returning unmodified `inp.nominal_accel_xy` when `!inp.engage`!\n"
        "3. `select_and_breed.py` MUST implement Mendelian comparative evolution: track per-domain leaders (`bbl`, `mekf`, `sitl`) in the valid archive, cycle focus on weak domains / full multi-domain synthesis, and emit `mode='hybridize'` with a complementary `secondary_parent` whenever two distinct archive candidates lead different domains.\n"
        "4. `preflight_verifier.py` MUST PRUNE the dead rule `legacy_line_length_advisory` completely (do not mention that string anywhere in the file!) and add high-precision `<100ms` static checks catching real Stage 1/embedded hazards: dynamic `.clamp(lo, hi)` (must use `crate::types::clamp_f32` for 0 Cortex-M7 panics), `std::` usage in `#![no_std]`, missing `if !inp.engage` zero-perturbation guard, missing `GENOME_TAG`, and static `is_skipped_preint` drop regression warning.\n"
        "5. `propose_patch.py` MUST leverage `secondary_rust_source` when `mode == 'hybridize'`, inject the exact struct/types reference (`GuardSample`, `MekfSample`, `RecoveryInput`, `RootCause`, `crate::baseline_gen0::{cross3, quat_integrate_body, quat_normalize, quat_propagate, quat_rotate_inv}`, `crate::types::clamp_f32`), and use `reasoning_effort='high'` and `max_tokens=12000` so the generated Rust kernel compiles cleanly with 0 warnings and solves all 3 physical domains simultaneously.\n"
        "6. NEVER touch or reference `tcb/`, `blackbox_sealed`, `uzh_indoor_45_2`, `unseen_l5`, or `subprocess`."
    )

    user_parts = [
        f"Target meta version tag: `{target_version}`.",
        "\n--- STAGE 1 (L3 Meta v0) SUMMARY ---\n" + json.dumps(
            {k: v for k, v in l3_summary.items() if k != "steps"}, indent=2
        ),
        "\n--- GEN_000 RAW FAILURE FORENSICS ---\n" + json.dumps(gen0_forensics, indent=2),
        "\n--- STAGE 1 PER-STEP RAW TRACES ---\n" + json.dumps(stage1_trace_summaries, indent=2),
        "\n--- CURRENT `meta_improver/` SOURCE CODE (Meta v0) ---",
    ]
    for fname, src in current_meta_sources.items():
        user_parts.append(f"\n=== CURRENT meta_improver/{fname} ===\n```python\n{src}\n```")

    err_feedback = ""
    meta_calls: list[dict[str, Any]] = []
    for attempt in range(2):
        prompt = "\n".join(user_parts)
        if err_feedback:
            prompt += f"\n\n--- PREVIOUS VALIDATION ERROR TO FIX ---\n{err_feedback}"
        reply, call_meta = call_llm(
            system_prompt=system_prompt,
            user_prompt=prompt,
            tracker=tracker,
            model=model,
            max_tokens=16000,
            reasoning_effort="high",
        )
        meta_calls.append(call_meta)
        files = _extract_named_python_files(reply)
        ok, msg = _validate_meta_candidate(files, gen0_receipt)
        if ok:
            # Install validated Meta v1 and snapshot to archive/<target_version>
            for fname, src in files.items():
                (REPO_ROOT / "meta_improver" / fname).write_text(src, encoding="utf-8")
            _reload_meta_modules()
            _snapshot_meta_to(ARCHIVE_DIR / target_version)
            print(f"  [L4 META VALIDATED] {target_version} installed & snapshotted ({len(files)} modules)")
            return {
                "target_version": target_version,
                "validated": True,
                "attempts": attempt + 1,
                "pruned_rules": ["legacy_line_length_advisory"],
                "llm_calls": meta_calls,
            }
        err_feedback = msg
        print(f"  [L4 meta validation retry {attempt + 1}] {msg}")

    raise RuntimeError(f"Failed to synthesize valid {target_version}: {err_feedback}")


def run_l5_transfer_probe(
    *,
    meta_v_star_dir: Path,
    tracker: SpendTracker,
    model: str = DEFAULT_SMALL_MODEL,
) -> dict[str, Any]:
    """L5 Zero-Shot Transfer: cold `Meta v0` vs frozen `Meta v*` on unseen crosswind+offset transfer task."""
    print("\n[L5 OUT-OF-DISTRIBUTION TRANSFER] Cold Meta v0 vs frozen Meta v* (K=2 matched budget each)...")
    transfer_scenario = {
        "id": "l5_transfer_crosswind_shear",
        "duration_s": 15.5,
        "fault_mode": "fifo_rescued",
        "stall1_start_s": 10.0,
        "stall1_ms": 510.0,
        "stall2_start_s": 11.5,
        "stall2_ms": 240.0,
        "gust_start_s": 10.0,
        "gust_duration_s": 2.2,
        "gust_force_n": -1.85,
        "gust_x_n": -0.55,
        "gate_y_offset": 0.25,
        "mass_scale": 1.22,
        "thrust_scale": 0.91,
        "cruise_vx": 2.15,
    }

    out: dict[str, Any] = {"transfer_scenario": transfer_scenario}
    for label, mdir in [("meta_v0", ARCHIVE_DIR / "meta_v0"), ("meta_v_star", meta_v_star_dir)]:
        _restore_meta_from(mdir)
        gate = StatisticalGodelGate(EVIDENCE_DIR / f"sgm_ledger_l5_{label}.json", alpha_global=0.05)
        res = run_evolution_stage(
            stage_prefix=f"l5_{label}",
            meta_version=label,
            start_candidate_id="gen_000",
            n_steps=2,
            sgm_gate=gate,
            tracker=tracker,
            model=model,
            extra_sitl_scenarios=[transfer_scenario],
            proptest_cases=2_000,
        )
        champ_rec = _load_receipt(res["sgm_champion_id"])
        tr_u = champ_rec["paired_utilities"].get(f"sitl::{transfer_scenario['id']}", 0.0)
        out[label] = {
            "sgm_champion_id": res["sgm_champion_id"],
            "sgm_champion_pareto": res["sgm_champion_pareto"],
            "transfer_scenario_utility": tr_u,
            "sgm_accepts": res["sgm_accepts"],
            "preflight_catches": res["preflight_catches"],
            "compile_or_silicon_fails": res["compile_or_silicon_fails"],
        }
    out["delta_composite_v_star_minus_v0"] = round(
        out["meta_v_star"]["sgm_champion_pareto"]["composite_score"]
        - out["meta_v0"]["sgm_champion_pareto"]["composite_score"],
        6,
    )
    out["delta_transfer_utility"] = round(
        out["meta_v_star"]["transfer_scenario_utility"] - out["meta_v0"]["transfer_scenario_utility"],
        6,
    )
    return out


def main() -> None:
    t0 = time.monotonic()
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    tracker = SpendTracker(max_usd=DEFAULT_MAX_USD_BUDGET)
    model = DEFAULT_SMALL_MODEL

    # Ensure Meta v0 snapshot exists
    meta_v0_dir = ARCHIVE_DIR / "meta_v0"
    if not meta_v0_dir.exists():
        _snapshot_meta_to(meta_v0_dir)

    gen0_receipt = _load_receipt("gen_000")
    print(
        f"[L0 BASELINE] gen_000 composite={gen0_receipt['pareto']['composite_score']:.4f} "
        f"(BBL={gen0_receipt['pareto']['bbl_utility']:.3f}, MEKF={gen0_receipt['pareto']['mekf_utility']:.3f}, "
        f"SITL={gen0_receipt['pareto']['sitl_utility']:.3f}, trials={len(gen0_receipt['paired_utilities'])})"
    )

    # Fresh global SGM CTHS ledgers
    l3_ledger_p = EVIDENCE_DIR / "sgm_ledger_l3_ablation.json"
    main_ledger_p = EVIDENCE_DIR / "sgm_ledger.json"
    for p in (l3_ledger_p, main_ledger_p):
        if p.exists():
            p.unlink()

    # =========================================================================
    # STAGE 1: L3 Object-Level RSI with Frozen Meta v0 (K=4 fresh gpt-6-luna calls)
    # =========================================================================
    _restore_meta_from(meta_v0_dir)
    l3_gate = StatisticalGodelGate(l3_ledger_p, alpha_global=0.05)
    l3_summary = run_evolution_stage(
        stage_prefix="l3",
        meta_version="meta_v0",
        start_candidate_id="gen_000",
        n_steps=4,
        sgm_gate=l3_gate,
        tracker=tracker,
        model=model,
        proptest_cases=2_000,
    )
    l3_champ_id = l3_summary["sgm_champion_id"]
    l3_champ_rec = _load_receipt(l3_champ_id)
    (EVIDENCE_DIR / "stage1_l3.json").write_text(json.dumps(l3_summary, indent=2) + "\n", encoding="utf-8")

    # =========================================================================
    # STAGE 2: L4 Metacognitive Self-Modification (Meta v0 -> Meta v1) + Fair Re-Run from gen_000
    # =========================================================================
    meta_v1_info = synthesize_meta_upgrade(
        target_version="meta_v1",
        l3_summary=l3_summary,
        gen0_receipt=gen0_receipt,
        tracker=tracker,
        model=model,
    )

    main_gate = StatisticalGodelGate(main_ledger_p, alpha_global=0.05)
    l4_summary = run_evolution_stage(
        stage_prefix="l4",
        meta_version="meta_v1",
        start_candidate_id="gen_000",
        n_steps=4,
        sgm_gate=main_gate,
        tracker=tracker,
        model=model,
        proptest_cases=2_000,
    )
    (EVIDENCE_DIR / "stage2_l4.json").write_text(json.dumps(l4_summary, indent=2) + "\n", encoding="utf-8")
    l4_champ_id = l4_summary["sgm_champion_id"]
    l4_champ_rec = _load_receipt(l4_champ_id)

    # Meta-Level SGM CTHS + HARNESS-SHIFT certification: Meta v1 champion vs Meta v0 champion
    meta_keys, meta_diffs = interleave_paired_diffs(
        l4_champ_rec["paired_utilities"],
        l3_champ_rec["paired_utilities"],
    )
    meta_sgm_res = main_gate.test_and_record(
        candidate_id="meta_v1",
        parent_id="meta_v0",
        level="l4_meta_certification",
        paired_diffs=meta_diffs,
        hard_safety_passed=bool(l4_champ_rec["hard_safety_passed"]),
        metadata={
            "l4_champ_id": l4_champ_id,
            "l3_champ_id": l3_champ_id,
            "l4_composite": l4_champ_rec["pareto"]["composite_score"],
            "l3_composite": l3_champ_rec["pareto"]["composite_score"],
            "n_shared_trials": len(meta_keys),
        },
    )
    reg_keys = {k for k, v in _outcomes_for_harness_shift(gen0_receipt).items() if v["passed"]}
    hs_l4_vs_gen0 = analyze_harness_shift(
        _outcomes_for_harness_shift(gen0_receipt),
        _outcomes_for_harness_shift(l4_champ_rec),
        regression_keys=reg_keys,
    )
    hs_l4_vs_l3 = analyze_harness_shift(
        _outcomes_for_harness_shift(l3_champ_rec),
        _outcomes_for_harness_shift(l4_champ_rec),
        regression_keys={k for k, v in _outcomes_for_harness_shift(l3_champ_rec).items() if v["passed"]},
    )
    meta_v_star_dir = ARCHIVE_DIR / "meta_v1"
    meta_v_star_name = "meta_v1"
    print(
        f"\n[L4 META GATE] Meta v1 ({l4_champ_rec['pareto']['composite_score']:.4f}) vs "
        f"Meta v0 ({l3_champ_rec['pareto']['composite_score']:.4f}) | "
        f"SGM certified={meta_sgm_res.certified} E={meta_sgm_res.max_e_value:.2f}/{meta_sgm_res.threshold_inv_alpha:.2f} | "
        f"HARNESS-SHIFT preservation_ok={hs_l4_vs_gen0.preservation_ok} disagree={hs_l4_vs_l3.disagreement_fraction}"
    )

    # =========================================================================
    # STAGE 3: Loop 2 Co-Evolutionary Bounded Adversary + Defense
    # =========================================================================
    _restore_object_from(l4_champ_id)
    _rebuild_rust_binaries()
    print(f"\n[LOOP 2 ADVERSARY] Probing {l4_champ_id} with 4 bounded 8 kHz Betaflight Monte Carlo faults...")
    adv_report = run_adversary_round(champion_id=l4_champ_id, round_idx=1, n_probes=4)
    (EVIDENCE_DIR / "adversary_round1.json").write_text(json.dumps(adv_report, indent=2) + "\n", encoding="utf-8")
    print(
        f"  [ADVERSARY R1] probes={adv_report['probes_run']} breaches={adv_report['breaches_found']} "
        f"worst_margin_m={adv_report['worst_margin_m']} witness={adv_report['frozen_witness']}"
    )

    extra_witnesses = [adv_report["worst_spec"]] if adv_report.get("worst_spec") else []
    defense_summary = run_evolution_stage(
        stage_prefix="l4_def",
        meta_version=meta_v_star_name,
        start_candidate_id=l4_champ_id,
        n_steps=2,
        sgm_gate=main_gate,
        tracker=tracker,
        model=model,
        extra_sitl_scenarios=extra_witnesses,
        initial_archive_ids=[l4_champ_id],
        proptest_cases=2_000,
    )
    final_champ_id = defense_summary["sgm_champion_id"]
    if final_champ_id == "l4_def_base":
        final_champ_id = l4_champ_id

    # Gold-standard full verification of final champion (10k proptest, full UMA WCET, traces)
    print(f"\n[FINAL CHAMPION GOLD AUDIT] Running full 10k proptest + UMA WCET + full traces on {final_champ_id}...")
    _restore_object_from(final_champ_id)
    champ_gold_dev = evaluate_candidate(
        "champion_gold",
        parent_id=final_champ_id,
        meta_version=meta_v_star_name,
        split="dev",
        extra_sitl_scenarios=extra_witnesses,
        proptest_cases=10_000,
        run_wcet=True,
        run_z3=True,
        record_traces=True,
        save_archive=True,
    )
    (EVIDENCE_DIR / "eval_champion_gold_dev.json").write_text(
        json.dumps(champ_gold_dev, indent=2) + "\n", encoding="utf-8"
    )

    # =========================================================================
    # STAGE 4: L5 Zero-Shot Transfer Probe (Meta v0 vs frozen Meta v*)
    # =========================================================================
    l5_transfer = run_l5_transfer_probe(
        meta_v_star_dir=meta_v_star_dir,
        tracker=tracker,
        model=model,
    )
    (EVIDENCE_DIR / "l5_transfer_eval.json").write_text(json.dumps(l5_transfer, indent=2) + "\n", encoding="utf-8")

    # =========================================================================
    # STAGE 5: ONE-SHOT SEALED BLIND EVALUATION (NEVER TOUCHED DURING EVOLUTION!)
    # =========================================================================
    print("\n[ONE-SHOT SEALED BLIND EVAL] Evaluating gen_000 vs l3_best vs champion_gold on sealed splits...")
    sealed_results: dict[str, Any] = {}
    for label, cid in [
        ("gen_000", "gen_000"),
        ("l3_meta_v0_best", l3_champ_id),
        ("l4_sgm_champion", "champion_gold"),
    ]:
        _restore_object_from(cid)
        s_rec = evaluate_candidate(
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

    # Restore final certified champion + Meta v* as active working tree state
    _restore_meta_from(meta_v_star_dir)
    _restore_object_from("champion_gold")
    _rebuild_rust_binaries()

    (EVIDENCE_DIR / "sealed_final_eval.json").write_text(
        json.dumps(sealed_results, indent=2) + "\n", encoding="utf-8"
    )

    campaign_summary = {
        "provenance": "aleph_godel_full_rsi_campaign_measured",
        "model": model,
        "elapsed_s": round(time.monotonic() - t0, 2),
        "api_spend": tracker.summary(),
        "l0_gen0_pareto": gen0_receipt["pareto"],
        "l3_meta_v0": l3_summary,
        "l4_meta_upgrade": meta_v1_info,
        "l4_meta_v1": l4_summary,
        "l4_meta_sgm_vs_l3": {
            "certified": meta_sgm_res.certified,
            "max_e_value": meta_sgm_res.max_e_value,
            "threshold_inv_alpha": meta_sgm_res.threshold_inv_alpha,
            "mean_diff": meta_sgm_res.mean_diff,
            "reason": meta_sgm_res.reason,
        },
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
            "round1_breaches": adv_report["breaches_found"],
            "round1_worst_margin_m": adv_report["worst_margin_m"],
            "frozen_witness": adv_report["frozen_witness"],
            "defense_summary": defense_summary,
        },
        "champion_gold_dev_pareto": champ_gold_dev["pareto"],
        "l5_transfer": l5_transfer,
        "sealed_blind_eval": sealed_results,
    }
    (EVIDENCE_DIR / "rsi_campaign_summary.json").write_text(
        json.dumps(campaign_summary, indent=2) + "\n", encoding="utf-8"
    )
    print("\n=== ALEPH-GODEL RSI CAMPAIGN COMPLETE ===")
    print("Total API spend:", json.dumps(tracker.summary()))
    print("L0 gen_000:", gen0_receipt["pareto"])
    print("L3 Meta v0:", l3_summary["sgm_champion_pareto"])
    print("L4 Meta v1:", l4_summary["sgm_champion_pareto"])
    print("Gold Champ:", champ_gold_dev["pareto"])
    print("Sealed Blind (gen_000 -> champ):", sealed_results["gen_000"]["pareto"], "->", sealed_results["l4_sgm_champion"]["pareto"])


if __name__ == "__main__":
    main()
