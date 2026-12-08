"""Meta-Genome Module 1: Failure Diagnostics & Archive Evidence Builder (Meta v0).

Meta v0 provides basic scalar summaries of the parent receipt.
Under L4 metacognitive self-modification, this module may be rewritten to inspect
raw archive diffs, per-flight `.bbl` timing/WARP traces, UZH-FPV NEES/stall curves,
and Betaflight 3-gate failure dynamics from the archive filesystem.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

META_DIAGNOSE_VERSION = "v0_scalar_summary"


def build_diagnostic_brief(
    parent_receipt: dict[str, Any],
    archive_dir: Path,
    recent_failures: list[dict[str, Any]],
) -> str:
    """Summarize parent performance and top failing cases for the patch proposer."""
    _ = archive_dir
    pareto = parent_receipt.get("pareto", {})
    paired = parent_receipt.get("paired_utilities", {})
    worst = sorted(paired.items(), key=lambda kv: kv[1])[:5]

    lines = [
        f"Parent candidate: {parent_receipt.get('candidate_id', 'unknown')}",
        f"Composite score: {pareto.get('composite_score', 0.0):.4f} | "
        f"Pareto HV: {pareto.get('pareto_hypervolume', 0.0):.4f}",
        f"Domain means: BBL={pareto.get('bbl_utility', 0.0):.3f}, "
        f"MEKF_UZH={pareto.get('mekf_utility', 0.0):.3f}, "
        f"SITL={pareto.get('sitl_utility', 0.0):.3f}",
        "Lowest-scoring cases:",
    ]
    for name, val in worst:
        lines.append(f"  - {name}: utility={val:.3f}")

    if recent_failures:
        last = recent_failures[-1]
        lines.append(
            f"Last rejected attempt ({last.get('candidate_id')}): {last.get('reason', 'rejected')}"
        )
    return "\n".join(lines)
