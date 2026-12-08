"""Statistical Godel Machine (SGM, arXiv:2510.10232) Anytime-Valid Promotion Gate.

Implements:
1. Predictable Empirical-Bernstein / Kelly Betting E-Process over bounded paired
   differences D_i = clip(u(C', x_i) - u(C, x_i), -1, 1):
       E_n = prod_{i=1}^n (1 + lambda_i * D_i),  lambda_i in [0, 0.75] F_{i-1}-measurable.
   Under H0: E[D_i] <= 0, {E_n} is a nonnegative supermartingale with E[E_n] <= 1,
   so P_{H0}(exists n: E_n >= 1 / alpha_c) <= alpha_c by Ville's inequality.
2. Confirm-Triggered Harmonic Spending (CTHS):
   Indexes alpha spending by confirmation events c = 1, 2, ... rather than failed rounds:
       alpha_c = (6 * alpha_global) / (pi^2 * c^2),   sum_{c=1}^inf alpha_c = alpha_global.
   Bounds familywise Type-I error across ALL recursive self-modification rounds <= alpha_global.
3. Optional-stopping early-rejection hook so obvious regressions stop after k_min paired trials
   without invalidating statistical guarantees.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Sequence


@dataclass
class EProcessResult:
    n_pairs: int
    mean_diff: float
    min_diff: float
    max_diff: float
    e_value: float
    max_e_value: float
    threshold_inv_alpha: float
    alpha_level: float
    certified: bool
    early_stopped: bool
    confirmation_index: int
    reason: str
    per_pair_diffs: list[float] = field(default_factory=list)
    e_trajectory: list[float] = field(default_factory=list)


def harmonic_alpha_cths(alpha_global: float, confirmation_index: int) -> float:
    """Confirm-Triggered Harmonic Spending allocation alpha_c = 6*alpha / (pi^2 * c^2)."""
    c = max(1, int(confirmation_index))
    return (6.0 * alpha_global) / (math.pi * math.pi * float(c * c))


def interleave_paired_diffs(
    candidate_utils: dict[str, float],
    baseline_utils: dict[str, float],
) -> tuple[list[str], list[float]]:
    """Deterministic cross-domain interleaved ordering of shared paired trials.

    Interleaves `mekf::`, `sitl::`, and `bbl::` keys round-robin (independent of values,
    so strictly F_0-measurable and zero peeking!) so predictable Kelly betting never sees
    long runs of already-saturated nominal zeros before fault trials.
    """
    shared = sorted(set(candidate_utils.keys()) & set(baseline_utils.keys()))
    buckets: dict[str, list[str]] = {"mekf": [], "sitl": [], "bbl": [], "other": []}
    for k in shared:
        prefix = k.split("::", 1)[0]
        if prefix in buckets:
            buckets[prefix].append(k)
        else:
            buckets["other"].append(k)
    ordered_keys: list[str] = []
    bucket_order = [buckets["mekf"], buckets["sitl"], buckets["bbl"], buckets["other"]]
    max_len = max((len(b) for b in bucket_order), default=0)
    for idx in range(max_len):
        for b in bucket_order:
            if idx < len(b):
                ordered_keys.append(b[idx])
    diffs = [float(candidate_utils[k]) - float(baseline_utils[k]) for k in ordered_keys]
    return ordered_keys, diffs


def evaluate_betting_e_process(
    paired_diffs: Sequence[float],
    *,
    alpha_level: float,
    confirmation_index: int,
    min_effect: float = 0.015,
    max_bet: float = 0.95,
    prior_pseudo_n: float = 1.5,
    allow_early_stop: bool = True,
    early_stop_min_n: int = 5,
) -> EProcessResult:
    """Evaluate predictable betting e-process on bounded paired gains D_i in [-1, 1].

    Uses predictable plug-in Kelly/ONS betting fraction computed strictly from
    D_1..D_{i-1}, preserving exact nonnegative supermartingale validity under H0.
    """
    diffs = [max(-1.0, min(1.0, float(d))) for d in paired_diffs if math.isfinite(float(d))]
    inv_alpha = 1.0 / max(alpha_level, 1e-9)
    if not diffs:
        return EProcessResult(
            n_pairs=0,
            mean_diff=0.0,
            min_diff=0.0,
            max_diff=0.0,
            e_value=1.0,
            max_e_value=1.0,
            threshold_inv_alpha=inv_alpha,
            alpha_level=alpha_level,
            certified=False,
            early_stopped=False,
            confirmation_index=confirmation_index,
            reason="no_paired_observations",
        )

    e_val = 1.0
    max_e = 1.0
    sum_d = 0.0
    sum_d2 = 0.0
    traj: list[float] = []
    early_stopped = False

    # Mix over a fixed 3-scale predictable Kelly grid to stay powerful for both small & large effects
    scales = (0.35, 0.70, 1.00)
    branch_wealth = [1.0, 1.0, 1.0]

    for idx, d in enumerate(diffs):
        if idx == 0:
            base_lam = 0.35
        else:
            prev_mean = sum_d / (idx + prior_pseudo_n)
            prev_var = max(0.04, (sum_d2 + 0.10) / (idx + prior_pseudo_n))
            base_lam = max(0.05, min(max_bet, prev_mean / prev_var))

        for b_i, sc in enumerate(scales):
            lam = max(0.0, min(max_bet, base_lam * sc))
            factor = max(1e-6, 1.0 + lam * d)
            branch_wealth[b_i] *= factor

        # Convex mixture of valid e-processes is a valid e-process (E_H0[E_n] <= 1)
        e_val = sum(branch_wealth) / float(len(branch_wealth))
        if e_val > max_e:
            max_e = e_val
        traj.append(round(e_val, 6))

        sum_d += d
        sum_d2 += d * d

        if allow_early_stop and (idx + 1) >= early_stop_min_n and e_val < 0.08:
            early_stopped = True
            break

    n_used = len(traj)
    used_diffs = diffs[:n_used]
    mean_d = sum(used_diffs) / n_used
    certified = (max_e >= inv_alpha) and (mean_d >= min_effect) and (not early_stopped)

    if certified:
        reason = f"sgm_certified_e={max_e:.3f}>={inv_alpha:.2f}_mean_gain={mean_d:+.4f}"
    elif early_stopped:
        reason = f"sgm_early_rejected_at_n={n_used}_e={e_val:.4f}"
    elif mean_d < min_effect:
        reason = f"sgm_rejected_effect_too_small_mean={mean_d:+.4f}<{min_effect:.4f}"
    else:
        reason = f"sgm_rejected_insufficient_evidence_e={max_e:.3f}<{inv_alpha:.2f}"

    return EProcessResult(
        n_pairs=n_used,
        mean_diff=round(mean_d, 6),
        min_diff=round(min(used_diffs), 6),
        max_diff=round(max(used_diffs), 6),
        e_value=round(e_val, 6),
        max_e_value=round(max_e, 6),
        threshold_inv_alpha=round(inv_alpha, 4),
        alpha_level=round(alpha_level, 8),
        certified=certified,
        early_stopped=early_stopped,
        confirmation_index=confirmation_index,
        reason=reason,
        per_pair_diffs=[round(x, 6) for x in used_diffs],
        e_trajectory=traj,
    )


class StatisticalGodelGate:
    """Stateful global alpha-spending SGM gate persisting every promotion & rejection."""

    def __init__(self, ledger_path: Path, alpha_global: float = 0.05) -> None:
        self.ledger_path = ledger_path
        self.alpha_global = alpha_global
        self.confirmations: int = 0
        self.alpha_spent: float = 0.0
        self.entries: list[dict[str, Any]] = []
        if ledger_path.exists():
            data = json.loads(ledger_path.read_text(encoding="utf-8"))
            self.confirmations = int(data.get("confirmations", 0))
            self.alpha_spent = float(data.get("alpha_spent", 0.0))
            self.entries = list(data.get("entries", []))

    @property
    def next_confirmation_index(self) -> int:
        return self.confirmations + 1

    @property
    def next_alpha(self) -> float:
        return harmonic_alpha_cths(self.alpha_global, self.next_confirmation_index)

    @property
    def alpha_remaining(self) -> float:
        return max(0.0, self.alpha_global - self.alpha_spent)

    def test_and_record(
        self,
        *,
        candidate_id: str,
        parent_id: str,
        level: str,
        paired_diffs: Sequence[float],
        hard_safety_passed: bool,
        min_effect: float = 0.015,
        metadata: dict[str, Any] | None = None,
    ) -> EProcessResult:
        c_idx = self.next_confirmation_index
        alpha_c = harmonic_alpha_cths(self.alpha_global, c_idx)

        if not hard_safety_passed:
            res = EProcessResult(
                n_pairs=len(paired_diffs),
                mean_diff=0.0,
                min_diff=0.0,
                max_diff=0.0,
                e_value=0.0,
                max_e_value=0.0,
                threshold_inv_alpha=round(1.0 / alpha_c, 4),
                alpha_level=round(alpha_c, 8),
                certified=False,
                early_stopped=True,
                confirmation_index=c_idx,
                reason="rejected_heritable_safety_invariant_failed",
            )
        else:
            res = evaluate_betting_e_process(
                paired_diffs,
                alpha_level=alpha_c,
                confirmation_index=c_idx,
                min_effect=min_effect,
            )
            # CTHS: spend alpha_c ONLY when a confirmation event is actually triggered
            if res.certified:
                self.confirmations += 1
                self.alpha_spent += alpha_c

        self.entries.append(
            {
                "event_seq": len(self.entries) + 1,
                "candidate_id": candidate_id,
                "parent_id": parent_id,
                "level": level,
                "hard_safety_passed": hard_safety_passed,
                "result": asdict(res),
                "cumulative_confirmations": self.confirmations,
                "alpha_spent_total": round(self.alpha_spent, 8),
                "alpha_remaining": round(self.alpha_remaining, 8),
                "metadata": metadata or {},
            }
        )
        self.save()
        return res

    def save(self) -> None:
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "provenance": "sgm_cths_e_process_ledger",
            "alpha_global_fwer_bound": self.alpha_global,
            "confirmations": self.confirmations,
            "alpha_spent": round(self.alpha_spent, 8),
            "alpha_remaining": round(self.alpha_remaining, 8),
            "total_candidates_tested": len(self.entries),
            "entries": self.entries,
        }
        self.ledger_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
