"""Fast static preflight checks for evolved Rust kernels."""

from __future__ import annotations

import re

META_PREFLIGHT_VERSION = "meta_v6_m7_physics_pruned"

ACTIVE_RULES: list[str] = [
    "required_struct_and_methods",
    "balanced_braces",
    "ban_unsafe_and_unwrap",
    "ban_std_in_no_std",
    "ban_submodule_crate_attrs",
    "ban_hallucinated_fields",
    "require_nominal_passthrough_guard",
    "ban_dynamic_f32_clamp",
    "require_genome_tag",
    "ban_raw_mag_index",
]


def _blank(chars: list[str], start: int, end: int) -> None:
    for index in range(start, end):
        if chars[index] != "\n":
            chars[index] = " "


def _code_only(source: str) -> str:
    """Blank comments and strings while preserving positions and line breaks."""
    chars = list(source)
    index = 0
    length = len(source)

    while index < length:
        if source.startswith("//", index):
            end = source.find("\n", index)
            end = length if end < 0 else end
            _blank(chars, index, end)
            index = end
        elif source.startswith("/*", index):
            start = index
            depth = 1
            index += 2
            while index < length and depth:
                if source.startswith("/*", index):
                    depth += 1
                    index += 2
                elif source.startswith("*/", index):
                    depth -= 1
                    index += 2
                else:
                    index += 1
            _blank(chars, start, index)
        else:
            raw_start = (
                index + 2
                if source.startswith("br", index)
                else index + 1
                if source.startswith("r", index)
                else -1
            )
            if raw_start >= 0:
                quote = raw_start
                while quote < length and source[quote] == "#":
                    quote += 1
                if quote < length and source[quote] == '"':
                    terminator = '"' + source[raw_start:quote]
                    end = source.find(terminator, quote + 1)
                    end = length if end < 0 else end + len(terminator)
                    _blank(chars, index, end)
                    index = end
                    continue

            if source[index] == '"':
                start = index
                index += 1
                while index < length:
                    if source[index] == "\\":
                        index += 2
                    elif source[index] == '"':
                        index += 1
                        break
                    else:
                        index += 1
                _blank(chars, start, min(index, length))
            else:
                index += 1

    return "".join(chars)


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


def run_preflight(rust_source: str) -> dict:
    """Run fast structural and embedded-target safety checks."""
    errors: list[str] = []
    rule_hits: dict[str, int] = {rule: 0 for rule in ACTIVE_RULES}
    code = _code_only(rust_source)

    for symbol in (
        "pub struct EvolvedKernel",
        "pub fn step_guard",
        "pub fn step_mekf",
        "pub fn step_recovery",
    ):
        if symbol not in code:
            errors.append(f"missing required symbol: {symbol}")
            rule_hits["required_struct_and_methods"] += 1

    if code.count("{") != code.count("}"):
        errors.append("unbalanced curly braces")
        rule_hits["balanced_braces"] += 1

    forbidden = (
        r"\bunsafe\b|\bunwrap\b|\bexpect\b|\bpanic!"
        r"|\btodo!\s*\(|\bunimplemented!\s*\("
    )
    if re.search(forbidden, code):
        errors.append("forbidden token found in source")
        rule_hits["ban_unsafe_and_unwrap"] += 1

    if re.search(r"\buse\s+std::|\bstd::", code):
        errors.append("std is unavailable in no_std targets")
        rule_hits["ban_std_in_no_std"] += 1

    if re.search(r"^\s*#!\[", code, re.M):
        errors.append("inner crate attributes are forbidden in this submodule")
        rule_hits["ban_submodule_crate_attrs"] += 1

    if ".mag_ut" in code:
        errors.append("unknown field .mag_ut; use the ground-truth field")
        rule_hits["ban_hallucinated_fields"] += 1

    recovery = _function_body(code, "step_recovery")
    if recovery is None or not re.search(r"\bif\s*!\s*inp\.engage\b", recovery):
        errors.append("step_recovery must guard nominal passthrough with if !inp.engage")
        rule_hits["require_nominal_passthrough_guard"] += 1

    if re.search(r"\.clamp\s*\(", code):
        errors.append("use crate::types::clamp_f32 instead of .clamp()")
        rule_hits["ban_dynamic_f32_clamp"] += 1

    if "pub const GENOME_TAG" not in code:
        errors.append("missing required symbol: pub const GENOME_TAG")
        rule_hits["require_genome_tag"] += 1

    if re.search(r"\bs\s*\.\s*mag_body\s*\[", code):
        errors.append("mag_body is optional and must not be indexed directly")
        rule_hits["ban_raw_mag_index"] += 1

    return {
        "passed": not errors,
        "errors": errors,
        "rule_hits": rule_hits,
        "active_rules": list(ACTIVE_RULES),
        "version": META_PREFLIGHT_VERSION,
    }
