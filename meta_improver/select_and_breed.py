"""Archive parent selection for Mendelian comparative evolution."""

from __future__ import annotations

import math
from typing import Any

META_BREED_VERSION = "meta_v6_mendelian_comparative"
META_VERSION = "meta_v6"

_DOMAINS = ("bbl", "mekf", "sitl")


def _score(receipt: dict[str, Any], key: str) -> float:
    """Return a finite Pareto score, or negative infinity if unavailable."""
    try:
        value = float(receipt.get("pareto", {}).get(key, float("-inf")))
    except (TypeError, ValueError, OverflowError, AttributeError):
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
    if first_id is None or second_id is None:
        return False
    try:
        return bool(first_id == second_id)
    except (TypeError, ValueError):
        return False


def _weakest_domain(receipt: dict[str, Any]) -> str:
    return min(_DOMAINS, key=lambda domain: _score(receipt, f"{domain}_utility"))


def select_parents_and_mode(archive_receipts, step_index) -> dict:
    """Choose a composite parent and complementary domain leaders."""
    try:
        receipts = [item for item in archive_receipts if isinstance(item, dict)]
    except TypeError:
        receipts = []

    safe = [item for item in receipts if item.get("hard_safety_passed") is True]
    candidates = safe or receipts

    if step_index == 1:
        origin = next(
            (item for item in candidates if str(_candidate_id(item)) == "gen_000"),
            max(candidates, key=lambda item: _score(item, "composite_score"))
            if candidates
            else None,
        )
        return {
            "mode": "reaction_norm",
            "primary_parent": origin,
            "secondary_parent": None,
            "target_focus": "all_three_domains_simultaneous",
        }

    if not candidates:
        return {
            "mode": "clonal",
            "primary_parent": None,
            "secondary_parent": None,
            "target_focus": "bbl",
        }

    composite = max(candidates, key=lambda item: _score(item, "composite_score"))
    leaders = {}
    for domain in _DOMAINS:
        scored = [
            item
            for item in candidates
            if math.isfinite(_score(item, f"{domain}_utility"))
        ]
        if scored:
            leaders[domain] = max(
                scored, key=lambda item: _score(item, f"{domain}_utility")
            )

    weakest = _weakest_domain(composite)
    leader_list = list(leaders.values())
    distinct = any(
        not _same_candidate(first, second)
        for index, first in enumerate(leader_list)
        for second in leader_list[index + 1 :]
    )

    if distinct:
        secondary = leaders.get(weakest)
        if secondary is None or _same_candidate(secondary, composite):
            alternatives = [
                (domain, leader)
                for domain, leader in leaders.items()
                if not _same_candidate(leader, composite)
            ]
            if alternatives:
                _, secondary = max(
                    alternatives,
                    key=lambda pair: _score(pair[1], f"{pair[0]}_utility"),
                )
        if secondary is not None:
            return {
                "mode": "hybridize",
                "primary_parent": composite,
                "secondary_parent": secondary,
                "target_focus": weakest,
            }

    return {
        "mode": "clonal",
        "primary_parent": composite,
        "secondary_parent": None,
        "target_focus": weakest,
    }
