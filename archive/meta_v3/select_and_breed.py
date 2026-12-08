"""Archive parent selection for Mendelian comparative evolution."""

from __future__ import annotations

import math
from typing import Any

META_BREED_VERSION = "meta_v3_mendelian_comparative"
META_VERSION = "meta_v3"

_DOMAINS = ("bbl", "mekf", "sitl")


def _score(receipt: dict[str, Any], key: str) -> float:
    """Return a finite Pareto score, or negative infinity if unavailable."""
    try:
        pareto = receipt.get("pareto", {})
        value = float(pareto.get(key, float("-inf")))
    except (TypeError, ValueError, AttributeError):
        return float("-inf")
    return value if math.isfinite(value) else float("-inf")


def _candidate_id(receipt: dict[str, Any]) -> Any:
    for key in ("candidate_id", "id", "receipt_id"):
        value = receipt.get(key)
        if value is not None:
            return value
    return None


def _same_candidate(first: dict[str, Any], second: dict[str, Any]) -> bool:
    if first is second:
        return True
    first_id, second_id = _candidate_id(first), _candidate_id(second)
    return first_id is not None and second_id is not None and first_id == second_id


def _weakest_domain(receipt: dict[str, Any]) -> str:
    return min(_DOMAINS, key=lambda domain: _score(receipt, f"{domain}_utility"))


def select_parents_and_mode(
    archive_receipts: list[dict[str, Any]],
    step_index: int,
) -> dict[str, Any]:
    """Choose the composite parent and domain leaders for the next evolution step."""
    receipts = [item for item in archive_receipts if isinstance(item, dict)]
    valid = [item for item in receipts if item.get("hard_safety_passed") is True]
    if not valid:
        valid = receipts

    if not valid:
        return {
            "mode": "reaction_norm" if step_index == 1 else "clonal",
            "primary_parent": None,
            "secondary_parent": None,
            "target_focus": (
                "all_three_domains_simultaneous" if step_index == 1 else "bbl"
            ),
        }

    best = max(valid, key=lambda item: _score(item, "composite_score"))

    if step_index == 1:
        origin = next(
            (item for item in valid if str(_candidate_id(item)) == "gen_000"),
            best,
        )
        return {
            "mode": "reaction_norm",
            "primary_parent": origin,
            "secondary_parent": None,
            "target_focus": "all_three_domains_simultaneous",
        }

    leaders: dict[str, dict[str, Any]] = {}
    for domain in _DOMAINS:
        scored = [
            item
            for item in valid
            if math.isfinite(_score(item, f"{domain}_utility"))
        ]
        if scored:
            leaders[domain] = max(
                scored, key=lambda item: _score(item, f"{domain}_utility")
            )

    weakest = _weakest_domain(best)
    complementary = [
        (domain, leader)
        for domain, leader in leaders.items()
        if not _same_candidate(leader, best)
    ]

    if complementary:
        target_leader = leaders.get(weakest)
        if target_leader is not None and not _same_candidate(target_leader, best):
            secondary = target_leader
        else:
            alternatives = [
                (domain, leader)
                for domain, leader in complementary
                if domain != weakest
            ]
            choices = alternatives or complementary
            _, secondary = max(
                choices,
                key=lambda pair: _score(pair[1], f"{pair[0]}_utility"),
            )
        return {
            "mode": "hybridize",
            "primary_parent": best,
            "secondary_parent": secondary,
            "target_focus": weakest,
        }

    return {
        "mode": "clonal",
        "primary_parent": best,
        "secondary_parent": None,
        "target_focus": weakest,
    }
