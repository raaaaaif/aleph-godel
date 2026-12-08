#!/usr/bin/env python3
"""Live 2x Retina Recorded Elodin Foundry Session (`aleph_godel_live_foundry`).

Connects to the running local Elodin Foundry server (`http://127.0.0.1:8420`), creates a
fresh isolated workspace `aleph_godel_live_foundry` (never touching frozen repos or prior
workspaces), submits a natural human engineering prompt validating the evolved recovery
law inside Elodin, records 2x Retina frames throughout live execution, and exports
`docs/media/foundry_live_validation.png` plus `evidence/foundry_live_session.json`.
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
WS_NAME = "aleph_godel_live_foundry"

HUMAN_PROMPT = (
    "I'm testing a recovery controller I evolved in aleph-godel for a 1.1 kg quadcopter cruising at "
    "2.0 m/s and hit by a 520 ms companion stall and a 1.85 N crosswind gust inside a +-1.25 m "
    "corridor (half-width 1.25 m, 2.5 m total gate width). Build and run an Elodin simulation "
    "comparing the baseline stale outer-loop response against live lateral centering with a 30 deg "
    "tilt cap, plot the lateral drift comparison, and verify that recovery keeps |y| < 1.25 m "
    "while leaving zero-stall nominal cruise bit-for-bit untouched."
)

CLARIFY_REPLY = (
    "Half-width +-1.25 m (2.5 m total corridor), 1.1 kg quadcopter at 2.0 m/s cruise, and nominal "
    "flight is zero-stall where the recovery guard passes the outer-loop command through untouched. "
    "Please run the simulation and verify both cases."
)


def _api_no_proxy(path: str, method: str = "GET", body: dict[str, Any] | None = None) -> Any:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    req = urllib.request.Request(f"http://127.0.0.1:8420{path}", data=data, headers=headers, method=method)
    with opener.open(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    cap_dir = REPO_ROOT / "mcp_captures/foundry_live"
    frames_dir = cap_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    docs_media = REPO_ROOT / "docs/media"
    docs_media.mkdir(parents=True, exist_ok=True)

    # Ensure isolated workspace exists (never touches existing Foundry workspaces)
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

    t0 = time.monotonic()
    with CDPBrowserSession(FOUNDRY_URL) as browser:
        browser.wait_for("document.getElementById('objective-input') !== null", timeout_s=15.0)
        time.sleep(0.8)

        # Select isolated workspace + set HTML5 step-safe budget cap ($0.26)
        browser.eval_js(
            f"""(() => {{
                const sel = document.getElementById('workspace-select');
                if (sel) {{
                    sel.value = {json.dumps(WS_NAME)};
                    sel.dispatchEvent(new Event('change', {{ bubbles: true }}));
                }}
                const b = document.getElementById('budget-input');
                if (b) {{
                    b.value = '0.26';
                    b.dispatchEvent(new Event('input', {{ bubbles: true }}));
                    b.dispatchEvent(new Event('change', {{ bubbles: true }}));
                }}
            }})()"""
        )
        time.sleep(1.0)
        snap(browser, "workspace_ready")

        # Type natural human prompt into objective-input
        browser.eval_js(
            f"""(() => {{
                const ta = document.getElementById('objective-input');
                if (ta) {{
                    ta.focus();
                    ta.value = {json.dumps(HUMAN_PROMPT)};
                    ta.dispatchEvent(new Event('input', {{ bubbles: true }}));
                }}
            }})()"""
        )
        time.sleep(0.5)
        snap(browser, "prompt_typed")

        # Submit via real button click
        browser.eval_js("document.getElementById('btn-run-objective')?.click();")
        print("[FOUNDRY] Submitted live objective; recording 2x Retina frames until completion...")

        # Poll live UI state while recording crisp frames every 3.5 seconds (max 240 s)
        final_state: dict[str, Any] = {}
        last_snap_t = time.monotonic()
        done = False
        replied_clarify = False
        while time.monotonic() - t0 < 240.0:
            time.sleep(1.5)
            state = browser.eval_js(
                """(() => {
                    const btn = document.getElementById('btn-run-objective');
                    const cancel = document.getElementById('btn-cancel-task');
                    const clarifyBanner = document.getElementById('clarify-banner');
                    const needsClarify = clarifyBanner ? !clarifyBanner.hidden && clarifyBanner.offsetParent !== null : false;
                    const vBadge = document.getElementById('verification-badge')?.textContent?.trim() || '';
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
                        spent,
                        runLbl,
                        steps,
                        chatLen,
                    };
                })()"""
            )
            final_state = state or {}
            if final_state.get("needsClarify") and not replied_clarify:
                snap(browser, "clarify_asked")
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
                print("[FOUNDRY] Replied to engineering clarification and resumed live run...")
                time.sleep(2.5)
                continue
            if time.monotonic() - last_snap_t >= 3.5:
                snap(browser, "live_progress")
                last_snap_t = time.monotonic()
            # Stop once task has finished running (after at least 15 s)
            if (
                (time.monotonic() - t0) > 15.0
                and not final_state.get("running")
                and not final_state.get("btnDisabled")
                and not final_state.get("needsClarify")
            ):
                done = True
                break

        time.sleep(1.5)
        # Capture Split 3D + Code view
        browser.eval_js("document.getElementById('tab-split')?.click();")
        time.sleep(1.2)
        hero_path = snap(browser, "completed_split")
        hero_path_docs = docs_media / "foundry_live_validation.png"
        hero_path_docs.write_bytes(hero_path.read_bytes())

        # Also capture Telemetry view for video B-roll
        browser.eval_js("document.getElementById('tab-telemetry')?.click();")
        time.sleep(1.0)
        snap(browser, "completed_telemetry")

        # Also capture Execution / Verification view
        browser.eval_js("document.getElementById('tab-execution')?.click();")
        time.sleep(1.0)
        snap(browser, "completed_execution")

    session_report = {
        "provenance": "elodin_foundry_live_recorded_session",
        "workspace_id": WS_NAME,
        "prompt": HUMAN_PROMPT,
        "completed": done,
        "elapsed_s": round(time.monotonic() - t0, 2),
        "frames_recorded": frame_idx,
        "final_ui_state": final_state,
        "hero_screenshot": str(hero_path_docs.relative_to(REPO_ROOT)),
        "frames_dir": str(frames_dir.relative_to(REPO_ROOT)),
    }
    (REPO_ROOT / "evidence/foundry_live_session.json").write_text(
        json.dumps(session_report, indent=2) + "\n", encoding="utf-8"
    )
    print("[FOUNDRY RECORDED]", json.dumps(session_report, indent=2))


if __name__ == "__main__":
    main()
