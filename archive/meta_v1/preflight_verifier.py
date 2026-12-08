"""Fast static preflight checks for evolved Rust kernels."""

from __future__ import annotations

import re
from typing import Any

META_PREFLIGHT_VERSION = "v1_m7_physics_pruned"

ACTIVE_RULES: list[str] = [
    "required_struct_and_methods",
    "balanced_braces",
    "ban_unsafe_and_unwrap",
    "ban_std_in_no_std",
    "require_nominal_passthrough_guard",
    "ban_dynamic_f32_clamp",
    "require_genome_tag",
]


def _code_only(source: str) -> str:
    """Remove comments and ordinary string literals before code-level checks."""
    pattern = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*[\s\S]*?\*/')
    return pattern.sub(lambda match: re.sub(r"[^\n]", " ", match.group()), source)


def _function_body(source: str, name: str) -> str | None:
    match = re.search(r"\bfn\s+" + re.escape(name) + r"\b", source)
    if match is None:
        return None
    opening = source.find("{", match.end())
    if opening < 0:
        return None

    depth = 0
    for index in range(opening, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[opening + 1 : index]
    return None


_NUMBER = re.compile(
    r"[+-]?(?:(?:\d[\d_]*(?:\.[\d_]*)?|\.\d[\d_]*)(?:[eE][+-]?\d[\d_]*)?)"
    r"(?:f(?:32|64)|[iu](?:8|16|32|64|128|size))?"
)


def _clamp_bounds_are_literals(source: str, opening: int) -> bool:
    depth = 1
    start = opening + 1
    args: list[str] = []

    for index in range(start, len(source)):
        char = source[index]
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                args.append(source[start:index].strip())
                break
        elif char == "," and depth == 1:
            args.append(source[start:index].strip())
            start = index + 1
    else:
        return False

    return len(args) == 2 and all(_NUMBER.fullmatch(arg) for arg in args)


def run_preflight(rust_source: str) -> dict[str, Any]:
    """Run fast structural and embedded-target safety checks."""
    errors: list[str] = []
    rule_hits: dict[str, int] = {rule: 0 for rule in ACTIVE_RULES}
    code = _code_only(rust_source)

    required = (
        "pub struct EvolvedKernel",
        "pub fn step_guard",
        "pub fn step_mekf",
        "pub fn step_recovery",
    )
    for symbol in required:
        if symbol not in code:
            errors.append(f"missing required symbol: {symbol}")
            rule_hits["required_struct_and_methods"] += 1

    if code.count("{") != code.count("}"):
        errors.append("unbalanced curly braces")
        rule_hits["balanced_braces"] += 1

    if re.search(r"\bunsafe\b|\bunwrap\s*\(|\bexpect\s*\(|\bpanic!\s*\(", code):
        errors.append("forbidden unsafe/unwrap/expect/panic token")
        rule_hits["ban_unsafe_and_unwrap"] += 1

    if re.search(r"\buse\s+std::|\bstd::", code):
        errors.append("std is unavailable in no_std targets")
        rule_hits["ban_std_in_no_std"] += 1

    recovery = _function_body(code, "step_recovery")
    if recovery is None or not re.search(r"\bif\s*!\s*inp\.engage\b", recovery):
        errors.append("step_recovery must guard nominal passthrough with if !inp.engage")
        rule_hits["require_nominal_passthrough_guard"] += 1

    clamp_failed = False
    for match in re.finditer(r"\.clamp\s*\(", code):
        opening = code.find("(", match.start())
        if not _clamp_bounds_are_literals(code, opening):
            clamp_failed = True
            break
    if clamp_failed:
        errors.append("dynamic .clamp bounds are forbidden; use crate::types::clamp_f32")
        rule_hits["ban_dynamic_f32_clamp"] += 1

    if "pub const GENOME_TAG" not in code:
        errors.append("missing required symbol: pub const GENOME_TAG")
        rule_hits["require_genome_tag"] += 1

    return {
        "passed": not errors,
        "errors": errors,
        "rule_hits": rule_hits,
        "active_rules": list(ACTIVE_RULES),
        "version": META_PREFLIGHT_VERSION,
    }
