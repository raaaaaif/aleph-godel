"""HARNESS-SHIFT (arXiv:2612.06385) Disagreement Acquisition & Consensus Fallback.

Identifies flight scenarios or blackbox logs where two admissible candidates
(both passing existing regression witnesses) disagree on verdict or safety margin,
promotes high-information disagreement witnesses, and bounds accuracy shift by the
fraction of inputs where admissible edits diverge.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping


@dataclass(frozen=True)
class DisagreementSummary:
    total_cases: int
    disagreement_cases: list[str]
    disagreement_fraction: float
    preserved_regressions: int
    total_regressions: int
    preservation_ok: bool


def analyze_harness_shift(
    baseline_outcomes: Mapping[str, dict[str, Any]],
    candidate_outcomes: Mapping[str, dict[str, Any]],
    regression_keys: set[str],
    *,
    score_delta_tol: float = 0.08,
) -> DisagreementSummary:
    """Compare two admissible revisions across shared evaluation cases."""
    shared = sorted(set(baseline_outcomes.keys()) & set(candidate_outcomes.keys()))
    disagreements: list[str] = []
    preserved = 0
    total_reg = 0

    for k in shared:
        b = baseline_outcomes[k]
        c = candidate_outcomes[k]
        b_pass = bool(b.get("passed", False))
        c_pass = bool(c.get("passed", False))
        b_score = float(b.get("score", 0.0))
        c_score = float(c.get("score", 0.0))

        if b_pass != c_pass or abs(c_score - b_score) >= score_delta_tol:
            disagreements.append(k)

        if k in regression_keys:
            total_reg += 1
            if (not b_pass) or (c_pass and c_score >= b_score - 0.03):
                preserved += 1

    frac = (len(disagreements) / len(shared)) if shared else 0.0
    return DisagreementSummary(
        total_cases=len(shared),
        disagreement_cases=disagreements,
        disagreement_fraction=round(frac, 4),
        preserved_regressions=preserved,
        total_regressions=total_reg,
        preservation_ok=(preserved == total_reg),
    )
