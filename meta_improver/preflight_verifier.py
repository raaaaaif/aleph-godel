"""Meta-Genome Module 3: Fast (<100ms) Pre-Flight Verifier & Rule Registry (Meta v0).

Runs BEFORE committing expensive Rust compilation, Cortex-M7 linking, or Betaflight 8 kHz SITL.
Tracks per-rule firing telemetry so the Dead-Scaffold Pruner (Anthropic Apr 2026) can prune
dead/low-value rules while L4 RSI synthesizes high-precision rules from real failure traces.
"""

from __future__ import annotations

import re
from typing import Any

META_PREFLIGHT_VERSION = "v0_basic_syntax"

# Rule registry tracked for precision & dead-scaffold pruning
ACTIVE_RULES = [
    "required_struct_and_methods",
    "balanced_braces",
    "ban_unsafe_and_unwrap",
    "legacy_line_length_advisory",  # Intentional low-signal scaffold candidate for L4 pruning
]


def run_preflight(rust_source: str) -> dict[str, Any]:
    """Fast static pre-screen of candidate `evolved.rs` before burning TCB compute."""
    errors: list[str] = []
    rule_hits: dict[str, int] = {r: 0 for r in ACTIVE_RULES}

    # Rule 1: required public API symbols
    for req in ("pub struct EvolvedKernel", "pub fn step_guard", "pub fn step_mekf", "pub fn step_recovery"):
        if req not in rust_source:
            errors.append(f"missing required symbol: {req}")
            rule_hits["required_struct_and_methods"] += 1

    # Rule 2: balanced braces
    if rust_source.count("{") != rust_source.count("}"):
        errors.append("unbalanced curly braces")
        rule_hits["balanced_braces"] += 1

    # Rule 3: ban unsafe/unwrap/expect/panic
    if re.search(r"\bunsafe\b|\bunwrap\s*\(|\bexpect\s*\(|\bpanic!\s*\(", rust_source):
        errors.append("forbidden unsafe/unwrap/expect/panic token")
        rule_hits["ban_unsafe_and_unwrap"] += 1

    # Rule 4: low-value formatting advisory (does not catch real M7/physics bugs)
    long_lines = [i for i, ln in enumerate(rust_source.splitlines(), 1) if len(ln) > 220]
    if long_lines:
        rule_hits["legacy_line_length_advisory"] += 1

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "rule_hits": rule_hits,
        "active_rules": list(ACTIVE_RULES),
        "version": META_PREFLIGHT_VERSION,
    }
