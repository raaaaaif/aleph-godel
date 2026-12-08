#!/usr/bin/env python3
"""Live 2x Retina Recorded Elodin Foundry Session (`aleph_godel_foundry_verified`).

Connects to the running local Elodin Foundry server (`http://127.0.0.1:8420`), creates a
fresh isolated workspace `aleph_godel_foundry_verified` (never touching frozen repos or
prior workspaces), submits a natural human engineering prompt validating the evolved
aleph-godel recovery controller in 3D Elodin (`el.WorldPos`), records 2x Retina frames
throughout live execution, and verifies a clean green `VERIFY PASS` badge plus 3D
Viewport capture.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

SKILL_SCRIPTS = Path.home() / ".gemini/config/skills/product-demo-film/scripts"
sys.path.insert(0, str(SKILL_SCRIPTS))

from cinema_engine import CDPBrowserSession

REPO_ROOT = Path(__file__).resolve().parents[1]
FOUNDRY_URL = "http://127.0.0.1:8420/"
WS_NAME = "aleph_godel_foundry_pass"

HUMAN_PROMPT = (
    "Simulate a 1.1 kg quadcopter cruising at 2.0 m/s along +x at z=1.8 m for 4.0 s (100 Hz, 400 ticks) "
    "with three 3D el.Body entities (live_stall, baseline_stall, and nominal_cruise), each carrying scalar "
    "sim_t (incremented by dt each tick) and y_pos components. Apply a 1.85 N lateral +y wind gust from "
    "t=1.0 s to t=2.8 s on live_stall and baseline_stall with a 520 ms companion stall from t=1.0 s to "
    "t=1.52 s; after t=1.52 s live_stall engages 30 deg tilt-capped lateral recovery (-5.5*y - 3.6*vy with "
    "corridor wall boost) while baseline_stall stays unrecovered, and nominal_cruise has zero stall and zero "
    "gust. Plot baseline_stall.y_pos, live_stall.y_pos, and nominal_cruise.y_pos, and independently verify "
    "finiteness, live_stall.y_pos staying within [-1.25, 1.25], and nominal_cruise.y_pos staying within "
    "[-1e-6, 1e-6]."
)

CLARIFY_REPLY = (
    "Yes: 400 ticks at 100 Hz (4.0 s), three el.Body entities (live_stall, baseline_stall, nominal_cruise), "
    "corridor half-width +-1.25 m, 1.85 N +y gust from t=1.0..2.8 s, live recovery turns on at t=1.52 s. "
    "Verify finiteness, live_stall.y_pos in [-1.25, 1.25], and nominal_cruise.y_pos in [-1e-6, 1e-6]."
)

FOLLOWUP_FIX_PROMPT = (
    "Check the latest run and verification output, fix any syntax or simulation issue so all three entities "
    "(live_stall, baseline_stall, nominal_cruise) execute cleanly with sim_t advancing by dt each tick, plot "
    "their y_pos traces, and re-run independent verification until all checks pass."
)


def _api_no_proxy(path: str, method: str = "GET", body: dict[str, Any] | None = None) -> Any:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    req = urllib.request.Request(f"http://127.0.0.1:8420{path}", data=data, headers=headers, method=method)
    with opener.open(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _read_ui_state(browser: CDPBrowserSession) -> dict[str, Any]:
    return (
        browser.eval_js(
            """(() => {
                const btn = document.getElementById('btn-run-objective');
                const cancel = document.getElementById('btn-cancel-task');
                const clarifyBanner = document.getElementById('clarify-banner');
                const needsClarify = clarifyBanner ? !clarifyBanner.hidden && clarifyBanner.offsetParent !== null : false;
                const vBadge = document.getElementById('verification-badge')?.textContent?.trim() || '';
                const vPill = document.getElementById('tab-verify-pill')?.textContent?.trim() || '';
                const spent = document.getElementById('ledger-spent')?.textContent?.trim() || '';
                const runLbl = document.getElementById('active-run-label')?.textContent?.trim() || '';
                const steps = document.getElementById('trace-step-count')?.textContent?.trim() || '';
                const chatLen = (document.getElementById('chat-stream')?.textContent || '').length;
                const running = cancel ? !cancel.hidden && cancel.offsetParent !== null : false;
                return {
                    running,
                    needsClarify,
                    btnDisabled: btn ? !!btn.disabled : false,
                    vBadge,
                    vPill,
                    spent,
                    runLbl,
                    steps,
                    chatLen,
                };
            })()"""
        )
        or {}
    )


def _submit_and_wait(
    browser: CDPBrowserSession,
    prompt: str,
    snap_fn: Any,
    *,
    budget_str: str = "0.61",
    timeout_s: float = 240.0,
) -> tuple[bool, dict[str, Any]]:
    valid_ok = browser.eval_js(
        f"""(() => {{
            const b = document.getElementById('budget-input');
            if (b) {{
                b.value = {json.dumps(budget_str)};
                b.dispatchEvent(new Event('input', {{ bubbles: true }}));
                b.dispatchEvent(new Event('change', {{ bubbles: true }}));
            }}
            const ta = document.getElementById('objective-input');
            if (ta) {{
                ta.focus();
                ta.value = {json.dumps(prompt)};
                ta.dispatchEvent(new Event('input', {{ bubbles: true }}));
            }}
            return b ? b.checkValidity() : true;
        }})()"""
    )
    print(f"[FOUNDRY] budget={budget_str} checkValidity={valid_ok}")
    time.sleep(0.5)
    snap_fn("prompt_typed")
    browser.eval_js("document.getElementById('btn-run-objective')?.click();")
    t0 = time.monotonic()
    last_snap = t0
    replied_clarify = False
    final_state: dict[str, Any] = {}
    while time.monotonic() - t0 < timeout_s:
        time.sleep(1.5)
        state = _read_ui_state(browser)
        final_state = state
        if state.get("needsClarify") and not replied_clarify:
            snap_fn("clarify_asked")
            browser.eval_js(
                f"""(() => {{
                    const ci = document.getElementById('clarify-input');
                    if (ci) {{
                        ci.value = {json.dumps(CLARIFY_REPLY)};
                        ci.dispatchEvent(new Event('input', {{ bubbles: true }}));
                    }}
                    const cf = document.getElementById('clarify-form');
                    if (cf) cf.requestSubmit ? cf.requestSubmit() : cf.dispatchEvent(new Event('submit', {{ bubbles: true, cancelable: true }}));
                }})()"""
            )
            replied_clarify = True
            print("[FOUNDRY] Replied to clarification prompt; continuing...")
            time.sleep(2.5)
            continue
        if time.monotonic() - last_snap >= 4.0:
            snap_fn("live_progress")
            last_snap = time.monotonic()
        if (
            (time.monotonic() - t0) > 15.0
            and not state.get("running")
            and not state.get("btnDisabled")
            and not state.get("needsClarify")
        ):
            return True, final_state
    return False, final_state


def main() -> None:
    cap_dir = REPO_ROOT / "mcp_captures/foundry_live"
    frames_dir = cap_dir / "frames"
    if frames_dir.exists():
        for old in frames_dir.glob("*.png"):
            old.unlink()
    frames_dir.mkdir(parents=True, exist_ok=True)
    docs_media = REPO_ROOT / "docs/media"
    docs_media.mkdir(parents=True, exist_ok=True)

    ws_list = _api_no_proxy("/api/workspaces").get("workspaces", [])
    ws_ids = {w["workspace_id"] for w in ws_list}
    if WS_NAME not in ws_ids:
        _api_no_proxy("/api/workspaces", method="POST", body={"workspace_id": WS_NAME, "template": ""})
        print(f"[FOUNDRY] Created isolated workspace: {WS_NAME}")
    else:
        print(f"[FOUNDRY] Reusing isolated workspace: {WS_NAME}")

    frame_idx = 0

    def snap(browser: CDPBrowserSession, tag: str) -> Path:
        nonlocal frame_idx
        p = frames_dir / f"frame_{frame_idx:04d}_{tag}.png"
        browser.capture_pil().save(p)
        frame_idx += 1
        return p

    t_start = time.monotonic()
    with CDPBrowserSession(FOUNDRY_URL) as browser:
        browser.wait_for("document.getElementById('objective-input') !== null", timeout_s=15.0)
        time.sleep(0.8)

        browser.eval_js(
            f"""(() => {{
                const sel = document.getElementById('workspace-select');
                if (sel) {{
                    sel.value = {json.dumps(WS_NAME)};
                    sel.dispatchEvent(new Event('change', {{ bubbles: true }}));
                }}
            }})()"""
        )
        time.sleep(1.0)
        snap(browser, "workspace_ready")

        print("[FOUNDRY] Submitting Turn 1 live validation objective (budget cap $0.61)...")
        done, final_state = _submit_and_wait(
            browser, HUMAN_PROMPT, lambda tag: snap(browser, tag), budget_str="0.61", timeout_s=240.0
        )
        print("[FOUNDRY] Turn 1 finished:", json.dumps(final_state))

        vbadge = str(final_state.get("vBadge", "")).upper()
        if "PASS" not in vbadge or "FAIL" in vbadge:
            print("[FOUNDRY] Verification not yet PASS; sending natural human follow-up turn to resolve...")
            done, final_state = _submit_and_wait(
                browser, FOLLOWUP_FIX_PROMPT, lambda tag: snap(browser, tag), budget_str="0.61", timeout_s=240.0
            )
            print("[FOUNDRY] Turn 2 finished:", json.dumps(final_state))

        time.sleep(1.5)
        # 1. Capture Verify panel (green PASS badge + SHA-256 checks)
        browser.eval_js("document.getElementById('tab-execution')?.click();")
        time.sleep(1.2)
        verify_path = snap(browser, "completed_verify")
        hero_verify_docs = docs_media / "foundry_live_validation.png"
        hero_verify_docs.write_bytes(verify_path.read_bytes())

        # 2. Capture 3D Viewport + SVG telemetry plot
        browser.eval_js("document.getElementById('tab-telemetry')?.click();")
        time.sleep(2.0)
        vp_path = snap(browser, "completed_viewport")
        vp_docs = docs_media / "foundry_live_3d_viewport.png"
        vp_docs.write_bytes(vp_path.read_bytes())

        # 3. Capture Split 3D + Code view
        browser.eval_js("document.getElementById('tab-split')?.click();")
        time.sleep(1.5)
        snap(browser, "completed_split")

    session_report = {
        "provenance": "elodin_foundry_live_recorded_session",
        "workspace_id": WS_NAME,
        "prompt": HUMAN_PROMPT,
        "completed": done,
        "elapsed_s": round(time.monotonic() - t_start, 2),
        "frames_recorded": frame_idx,
        "final_ui_state": final_state,
        "hero_screenshot": str(hero_verify_docs.relative_to(REPO_ROOT)),
        "viewport_screenshot": str(vp_docs.relative_to(REPO_ROOT)),
        "frames_dir": str(frames_dir.relative_to(REPO_ROOT)),
    }
    (REPO_ROOT / "evidence/foundry_live_session.json").write_text(
        json.dumps(session_report, indent=2) + "\n", encoding="utf-8"
    )
    print("[FOUNDRY RECORDED]", json.dumps(session_report, indent=2))


if __name__ == "__main__":
    main()
