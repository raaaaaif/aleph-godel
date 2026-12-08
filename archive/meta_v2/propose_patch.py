"""Meta-Genome Module 4: Hypothesis-to-Rust-Kernel Patch Synthesizer."""

from __future__ import annotations

import json
import re
import ssl
import urllib.request
from dataclasses import dataclass
from typing import Any

from tcb.config import DEFAULT_MAX_USD_BUDGET, DEFAULT_SMALL_MODEL, load_openai_api_key

META_PROPOSE_VERSION = "meta_v2_mendelian_physics_synthesizer"

# Pricing table ($ per 1M tokens) matching Foundry's gpt-6-luna / OpenAI billing
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gpt-6-luna": (0.10, 0.50),
    "gpt-5-nano": (0.05, 0.40),
    "gpt-5-mini": (0.25, 2.00),
    "gpt-4.1-nano": (0.10, 0.40),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4o-mini": (0.15, 0.60),
}


@dataclass
class SpendTracker:
    max_usd: float = DEFAULT_MAX_USD_BUDGET
    total_usd: float = 0.0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    total_calls: int = 0

    def record(self, model: str, prompt_toks: int, comp_toks: int) -> float:
        in_p, out_p = MODEL_PRICING_PER_1M.get(model, (0.25, 1.00))
        cost = (prompt_toks * in_p + comp_toks * out_p) / 1_000_000.0
        self.total_usd += cost
        self.total_prompt_tokens += prompt_toks
        self.total_completion_tokens += comp_toks
        self.total_calls += 1
        return cost

    def check_budget(self) -> None:
        if self.total_usd >= self.max_usd:
            raise RuntimeError(
                f"Hard USD budget cap reached: ${self.total_usd:.4f} >= ${self.max_usd:.2f}"
            )

    def summary(self) -> dict[str, Any]:
        return {
            "total_usd": round(self.total_usd, 6),
            "max_usd": self.max_usd,
            "total_prompt_tokens": self.total_prompt_tokens,
            "total_completion_tokens": self.total_completion_tokens,
            "total_calls": self.total_calls,
        }


def call_llm(
    *,
    system_prompt: str,
    user_prompt: str,
    tracker: SpendTracker,
    model: str = DEFAULT_SMALL_MODEL,
    max_tokens: int = 10000,
    temperature: float = 0.25,
    reasoning_effort: str = "medium",
) -> tuple[str, dict[str, Any]]:
    """Stateless OpenAI API call with strict spend guard."""
    tracker.check_budget()
    api_key = load_openai_api_key()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY not found in environment or Foundry .env file")

    use_responses = model.startswith(("gpt-6", "gpt-5", "o3", "o4"))
    if use_responses:
        url = "https://api.openai.com/v1/responses"
        payload: dict[str, Any] = {
            "model": model,
            "instructions": system_prompt,
            "input": [{"role": "user", "content": user_prompt}],
            "max_output_tokens": max_tokens,
            "reasoning": {"effort": reasoning_effort},
        }
    else:
        url = "https://api.openai.com/v1/chat/completions"
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "max_tokens": max_tokens,
            "temperature": temperature,
        }

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, context=ctx, timeout=180) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    if use_responses:
        parts: list[str] = []
        for item in data.get("output") or []:
            if item.get("type") == "message":
                for content in item.get("content") or []:
                    if content.get("type") in ("output_text", "text") and content.get("text"):
                        parts.append(str(content["text"]))
        text = "\n".join(parts).strip() or str(data.get("output_text") or "")
        usage = data.get("usage") or {}
        prompt_toks = int(usage.get("input_tokens", 0))
        completion_toks = int(usage.get("output_tokens", 0))
    else:
        text = data["choices"][0]["message"]["content"] or ""
        usage = data.get("usage", {})
        prompt_toks = int(usage.get("prompt_tokens", 0))
        completion_toks = int(usage.get("completion_tokens", 0))

    cost = tracker.record(model, prompt_toks, completion_toks)
    return text, {
        "model": model,
        "prompt_tokens": prompt_toks,
        "completion_tokens": completion_toks,
        "cost_usd": round(cost, 6),
    }


def extract_rust_code(reply: str) -> str:
    match = re.search(r"```(?:rust|rs)\s*\n(.*)```", reply, flags=re.DOTALL)
    if match:
        return match.group(1).strip() + "\n"
    match = re.search(r"```\s*\n(.*)```", reply, flags=re.DOTALL)
    if match:
        return match.group(1).strip() + "\n"
    return reply.strip() + "\n"


def propose_evolved_kernel(
    *,
    parent_rust_source: str,
    diagnostic_brief: str,
    breeding_plan: dict[str, Any],
    candidate_tag: str,
    tracker: SpendTracker,
    model: str = DEFAULT_SMALL_MODEL,
    secondary_rust_source: str | None = None,
    repair_error: str | None = None,
) -> tuple[str, str, dict[str, Any]]:
    """Propose a complete updated `crates/aleph-kernel/src/evolved.rs`."""
    system_prompt = (
        "You are an embedded Rust flight-software engineer evolving "
        "`crates/aleph-kernel/src/evolved.rs`. Produce a physics-grounded, robust kernel.\n"
        "Ground-truth APIs from types.rs:\n"
        "`crate::baseline_gen0::{cross3, quat_integrate_body, quat_normalize, quat_propagate, "
        "quat_rotate_inv}`, `crate::types::clamp_f32`, `libm::{expf, fabsf, sqrtf, tanf}`.\n"
        "`RootCause::{Nominal, NominalDynamic, TimingStaleDrift, ActuatorPlantFault, "
        "CompoundFault, HeartbeatSilence, InvalidInput}`.\n"
        "`RecoveryInput` fields: `engage: bool`, `root_cause: RootCause`, `aoi_ms: f32`, "
        "`sr_wealth: f32`, `plant_score: f32`, `pos_err_xy: [f32; 2]`, "
        "`vel_xy: [f32; 2]`, `nominal_accel_xy: [f32; 2]`, "
        "`corridor_half_width_m: f32`, `gravity_mps2: f32`, `max_tilt_rad: f32`.\n"
        "`MekfSample` fields: `capture_us: u64`, `rx_us: u64`, "
        "`gyro_rad_s: [f32; 3]`, `accel_mps2: [f32; 3]`, "
        "`mag_body: Option<[f32; 3]>`, `is_skipped_preint: bool`.\n"
        "Generator constraints:\n"
        "(a) NEVER write `#![no_std]` or `#![forbid(...)]` inside evolved.rs; it is a submodule, "
        "not the crate root.\n"
        "(b) NEVER write the words `unsafe`, `unwrap(`, `expect(`, or `panic!` ANYWHERE in "
        "evolved.rs, including comments.\n"
        "(c) ALWAYS use `crate::types::clamp_f32(x, lo, hi)` instead of `.clamp()`.\n"
        "(d) Keep evolved.rs concise (under 480 lines, minimal comments) so output completes "
        "well inside max_tokens=12000 with reasoning_effort='medium'.\n"
        "Preserve exact public signatures: `GENOME_TAG`, `new(KernelConfig)`, "
        "`step_guard(&mut self, GuardSample) -> GuardVerdict`, "
        "`step_mekf(&mut self, MekfSample) -> MekfOutput`, and "
        "`step_recovery(&self, RecoveryInput) -> RecoveryCmd`. Keep state compact and pass "
        "`cargo clippy -D warnings`. Distinguish timing and heartbeat evidence from plant faults, "
        "handle compound stale timing, keep recovery within corridor limits, and reduce stale "
        "MEKF measurement influence without regressing nominal behavior. Use only the exact "
        "types and fields listed above.\n"
        "Return a two-sentence engineering hypothesis followed by the COMPLETE updated "
        "`evolved.rs` inside a single ```rust ... ``` code fence."
    )

    mode = "hybridize" if secondary_rust_source is not None else breeding_plan.get("mode")
    user_parts = [
        "Meta version tag: `meta_v2`.",
        f"Target genome tag: `{candidate_tag}` "
        f"(set `pub const GENOME_TAG: &'static str = \"{candidate_tag}\";`).",
        f"Breeding mode: {mode} | Focus: {breeding_plan.get('target_focus')}",
        "\n--- DIAGNOSTIC BRIEF ---\n" + diagnostic_brief,
        "\n--- PRIMARY PARENT `evolved.rs` ---\n```rust\n" + parent_rust_source + "\n```",
    ]
    if secondary_rust_source is not None:
        user_parts.extend(
            [
                "\n--- SECONDARY PARENT `evolved.rs` ---\n```rust\n"
                + secondary_rust_source
                + "\n```",
                "Synthesize the strongest algorithms and safety properties from both parents "
                "into a single clean Rust module. Do not merely concatenate them or select one "
                "parent unchanged.",
            ]
        )
    if repair_error:
        user_parts.append("\n--- PREVIOUS COMPILE / PREFLIGHT ERROR TO FIX ---\n" + repair_error[:1500])

    reply, meta = call_llm(
        system_prompt=system_prompt,
        user_prompt="\n".join(user_parts),
        tracker=tracker,
        model=model,
        max_tokens=12000,
        reasoning_effort="medium",
    )
    code = extract_rust_code(reply)
    hypothesis = reply.split("```")[0].strip()[:400]
    meta["meta_version"] = "meta_v2"
    return code, hypothesis, meta
