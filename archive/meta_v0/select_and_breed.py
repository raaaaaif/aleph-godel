"""Meta-Genome Module 2: Archive Parent Selection & Inheritance Operator (Meta v0).

Meta v0 uses single-lineage greedy clonal selection (always mutating the current best).
Under L4 metacognitive self-modification, this module may evolve into Mendelian comparative
evolution (clonal repair, multi-domain reaction-norm mutation, cross-lineage hybridization
across diverse MAP-Elites / Pareto archive niches).
"""

from __future__ import annotations

from typing import Any

META_BREED_VERSION = "v0_clonal_greedy"


def select_parents_and_mode(
    archive_receipts: list[dict[str, Any]],
    step_index: int,
) -> dict[str, Any]:
    """Select parent receipt(s) and mutation operator from the valid archive."""
    _ = step_index
    valid = [r for r in archive_receipts if r.get("hard_safety_passed", False)]
    if not valid:
        valid = archive_receipts
    best = max(valid, key=lambda r: float(r.get("pareto", {}).get("composite_score", 0.0)))
    return {
        "mode": "clonal",
        "primary_parent": best,
        "secondary_parent": None,
        "target_focus": "overall_composite",
    }
