"""Meta-Genome Module 4: Hypothesis-to-Rust-Kernel Patch Synthesizer (Meta v0).

Calls OpenAI API (default `gpt-6-luna`) with strict per-campaign USD budget tracking,
exact token/cost logging, zero-leak secret handling, and bounded 1-step compile repair.
"""

from __future__ import annotations

import json
import re
import ssl
import urllib.request
from dataclasses import dataclass
from typing import Any

from tcb.config import DEFAULT_MAX_USD_BUDGET, DEFAULT_SMALL_MODEL, load_openai_api_key

META_PROPOSE_VERSION = "v0_single_shot_proposer"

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
            raise RuntimeError(f"Hard USD budget cap reached: ${self.total_usd:.4f} >= ${self.max_usd:.2f}")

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
    max_tokens: int = 8000,
    temperature: float = 0.25,
    reasoning_effort: str = "medium",
) -> tuple[str, dict[str, Any]]:
    """Stateless, fresh-context OpenAI API call (Responses API for gpt-6/gpt-5) with strict spend guard."""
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
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, context=ctx, timeout=180) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    if use_responses:
        parts: list[str] = []
        for item in data.get("output") or []:
            if item.get("type") == "message":
                for c in item.get("content") or []:
                    if c.get("type") in ("output_text", "text") and c.get("text"):
                        parts.append(str(c["text"]))
        text = "\n".join(parts).strip() or str(data.get("output_text") or "")
        usage = data.get("usage") or {}
        p_tok = int(usage.get("input_tokens", 0))
        c_tok = int(usage.get("output_tokens", 0))
    else:
        text = data["choices"][0]["message"]["content"] or ""
        usage = data.get("usage", {})
        p_tok = int(usage.get("prompt_tokens", 0))
        c_tok = int(usage.get("completion_tokens", 0))

    cost = tracker.record(model, p_tok, c_tok)
    meta = {
        "model": model,
        "prompt_tokens": p_tok,
        "completion_tokens": c_tok,
        "cost_usd": round(cost, 6),
    }
    return text, meta


def extract_rust_code(reply: str) -> str:
    m = re.search(r"```(?:rust|rs)\s*\n(.*?)```", reply, flags=re.DOTALL)
    if m:
        return m.group(1).strip() + "\n"
    m2 = re.search(r"```\s*\n(.*?)```", reply, flags=re.DOTALL)
    if m2:
        return m2.group(1).strip() + "\n"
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
    _ = secondary_rust_source
    system_prompt = (
        "You are an embedded Rust flight-software engineer evolving `crates/aleph-kernel/src/evolved.rs`.\n"
        "Strict requirements:\n"
        "1. `#![no_std]`, zero `unsafe`, zero heap allocation, zero `unwrap`/`expect`/`panic!`, "
        "clippy `-D warnings` clean.\n"
        "2. Keep `pub struct EvolvedKernel` <= 6144 bytes, keep exact public method signatures: "
        "`GENOME_TAG`, `new(KernelConfig)`, `step_guard(&mut self, GuardSample) -> GuardVerdict`, "
        "`step_mekf(&mut self, MekfSample) -> MekfOutput`, `step_recovery(&self, RecoveryInput) -> RecoveryCmd`.\n"
        "3. Never use `f32::clamp(lo, hi)` with non-constant bounds (use `crate::types::clamp_f32` instead) "
        "so bare-metal ARM Cortex-M7 links with 0 reachable panic symbols.\n"
        "4. Return a 2-sentence engineering hypothesis followed by the COMPLETE updated `evolved.rs` "
        "inside a single ```rust ... ``` code fence."
    )

    user_parts = [
        f"Target genome tag: `{candidate_tag}` (set `pub const GENOME_TAG: &'static str = \"{candidate_tag}\";`).",
        f"Breeding mode: {breeding_plan.get('mode')} | Focus: {breeding_plan.get('target_focus')}",
        "\n--- DIAGNOSTIC BRIEF ---\n" + diagnostic_brief,
    ]
    if repair_error:
        user_parts.append("\n--- PREVIOUS COMPILE / PREFLIGHT ERROR TO FIX ---\n" + repair_error[:1500])
    user_parts.append("\n--- CURRENT PARENT `evolved.rs` ---\n```rust\n" + parent_rust_source + "\n```")

    reply, meta = call_llm(
        system_prompt=system_prompt,
        user_prompt="\n".join(user_parts),
        tracker=tracker,
        model=model,
    )
    code = extract_rust_code(reply)
    hypothesis = reply.split("```")[0].strip()[:400]
    return code, hypothesis, meta
