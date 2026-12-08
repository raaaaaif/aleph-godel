"""Archive parent selection and Mendelian comparative evolution."""

from __future__ import annotations

import math
from typing import Any

META_BREED_VERSION = "v1_mendelian_comparative"
META_VERSION = "meta_v1"

_DOMAINS = ("bbl", "mekf", "sitl")
_UTILITY_KEYS = {domain: f"{domain}_utility" for domain in _DOMAINS}


def _score(receipt: dict[str, Any], key: str) -> float:
    """Return a finite numeric score, using negative infinity when unavailable."""
    try:
        value = float(receipt.get("pareto", {}).get(key, float("-inf")))
    except (TypeError, ValueError, AttributeError):
        return float("-inf")
    return value if math.isfinite(value) else float("-inf")


def _candidate_id(receipt: dict[str, Any]) -> Any:
    for key in ("candidate_id", "id", "receipt_id"):
        if receipt.get(key) is not None:
            return receipt[key]
    return None


def _same_candidate(first: dict[str, Any], second: dict[str, Any]) -> bool:
    if first is second:
        return True
    first_id, second_id = _candidate_id(first), _candidate_id(second)
    return first_id is not None and second_id is not None and first_id == second_id


def _weakest_domain(receipt: dict[str, Any]) -> str:
    return min(_DOMAINS, key=lambda domain: _score(receipt, _UTILITY_KEYS[domain]))


def select_parents_and_mode(
    archive_receipts: list[dict[str, Any]],
    step_index: int,
) -> dict[str, Any]:
    """Select the best lineage, domain leaders, and an evolution mode."""
    valid = [receipt for receipt in archive_receipts if receipt.get("hard_safety_passed") is True]
    if not valid:
        valid = archive_receipts

    if not valid:
        return {
            "mode": "reaction_norm" if step_index == 1 else "clonal",
            "primary_parent": None,
            "secondary_parent": None,
            "target_focus": (
                "all_three_domains_simultaneous" if step_index == 1 else "bbl"
            ),
        }

    best = max(valid, key=lambda receipt: _score(receipt, "composite_score"))
    if step_index == 1:
        origin = next(
            (
                receipt
                for receipt in valid
                if str(_candidate_id(receipt)) == "gen_000"
            ),
            best,
        )
        return {
            "mode": "reaction_norm",
            "primary_parent": origin,
            "secondary_parent": None,
            "target_focus": "all_three_domains_simultaneous",
        }

    leaders = {
        domain: max(valid, key=lambda receipt: _score(receipt, _UTILITY_KEYS[domain]))
        for domain in _DOMAINS
    }
    weakest = _weakest_domain(best)
    distinct_leaders = [
        domain
        for domain in _DOMAINS
        if not _same_candidate(leaders[domain], best)
    ]

    if distinct_leaders:
        complementary = leaders[weakest]
        if _same_candidate(complementary, best):
            complementary = max(
                (leaders[domain] for domain in distinct_leaders),
                key=lambda receipt: max(
                    _score(receipt, _UTILITY_KEYS[domain])
                    for domain in distinct_leaders
                    if not _same_candidate(leaders[domain], best)
                ),
            )
        return {
            "mode": "hybridize",
            "primary_parent": best,
            "secondary_parent": complementary,
            "target_focus": weakest,
        }

    return {
        "mode": "clonal",
        "primary_parent": best,
        "secondary_parent": None,
        "target_focus": weakest,
    }
