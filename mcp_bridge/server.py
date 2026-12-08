#!/usr/bin/env python3
"""Multimodal Streamable HTTP MCP Server for `aleph-godel` (ChatGPT Web + Foundry compatible).

Binds strictly to 127.0.0.1 with a fresh 192-bit path token, exposes read-only TCB forensics,
live `elodin-db` SQL queries, `Meta v0` vs `Meta v*` cross-model L5 transfer tools, live
Betaflight 8 kHz adversary probes, and multimodal PNG visual feedback from native Elodin Editor.
Every tool call and payload is logged automatically to `mcp_captures/<session>/mcp_events.jsonl`.
"""

from __future__ import annotations

import base64
import importlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tcb.config import MUTABLE_OBJECT_FILE

TOOLS_SCHEMA: list[dict[str, Any]] = [
    {
        "name": "inspect_lineage",
        "description": "Inspect aleph-godel evolutionary archive, SGM CTHS alpha-spending ledger, L3/L4/L5 scores, and Cortex-M7/Unicorn/Z3 verification receipts.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "read_genome_code",
        "description": "Read an archived or active `#![no_std]` Rust flight kernel (`evolved.rs`) or editable `meta_improver/` Python module.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {
                    "type": "string",
                    "description": "One of: active_evolved, gen_000, meta_diagnose, meta_select, meta_preflight, meta_propose, or archive candidate_id.",
                }
            },
            "required": ["target"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "run_meta_diagnostics",
        "description": "Run Meta v0 or RSI-evolved Meta v* trace diagnostics and <100ms preflight verifier on a candidate receipt and Rust source.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "meta_profile": {"type": "string", "enum": ["meta_v0", "meta_v_star"]},
                "candidate_id": {"type": "string", "default": "gen_000"},
            },
            "required": ["meta_profile"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "run_adversary_probe",
        "description": "Run a real Betaflight 2026.6.1 8 kHz lockstep compound-fault stress test against the active Rust kernel inside bounded physical limits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "probe_id": {"type": "string", "default": "mcp_live_probe"},
                "stall1_ms": {"type": "number", "default": 520.0},
                "stall2_ms": {"type": "number", "default": 260.0},
                "gust_force_n": {"type": "number", "default": 1.85},
                "mass_scale": {"type": "number", "default": 1.15},
                "motor0_scale": {"type": "number", "default": 0.80},
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "audit_sgm_decision",
        "description": "Inspect full Statistical Godel Machine paired utility differences, betting e-process wealth trajectory, CTHS threshold 1/alpha_c, and HARNESS-SHIFT preservation.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "capture_elodin_3d_view",
        "description": "Return a live native Metal Elodin 3D Observatory screenshot PNG as a multimodal image block for visual inspection.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tab": {
                    "type": "string",
                    "enum": ["ghost_fleet", "mc_cone", "uzh_mekf", "sgm_lineage"],
                    "default": "ghost_fleet",
                }
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
]


def _load_json_if_exists(p: Path) -> Any:
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return None


def _execute_tool(name: str, args: dict[str, Any]) -> list[dict[str, Any]]:
    if name == "inspect_lineage":
        summary = _load_json_if_exists(REPO_ROOT / "evidence/rsi_campaign_summary.json") or {}
        ledger = _load_json_if_exists(REPO_ROOT / "evidence/sgm_ledger.json") or {}
        compact = {
            "campaign_summary": summary.get("headline", summary),
            "sgm_confirmations": ledger.get("confirmations", 0),
            "sgm_alpha_remaining": ledger.get("alpha_remaining", 0.05),
            "total_candidates_tested": ledger.get("total_candidates_tested", 0),
            "archive_ids": sorted(p.name for p in (REPO_ROOT / "archive").iterdir() if p.is_dir())
            if (REPO_ROOT / "archive").exists()
            else [],
        }
        return [{"type": "text", "text": json.dumps(compact, indent=2)}]

    if name == "read_genome_code":
        target = str(args.get("target", "active_evolved"))
        mapping = {
            "active_evolved": MUTABLE_OBJECT_FILE,
            "gen_000": REPO_ROOT / "crates/aleph-kernel/src/baseline_gen0.rs",
            "meta_diagnose": REPO_ROOT / "meta_improver/diagnose.py",
            "meta_select": REPO_ROOT / "meta_improver/select_and_breed.py",
            "meta_preflight": REPO_ROOT / "meta_improver/preflight_verifier.py",
            "meta_propose": REPO_ROOT / "meta_improver/propose_patch.py",
        }
        p = mapping.get(target, REPO_ROOT / "archive" / target / "evolved.rs")
        if not p.exists():
            return [{"type": "text", "text": f"Target not found: {target}"}]
        src = p.read_text(encoding="utf-8")
        return [{"type": "text", "text": src[:16000]}]

    if name == "run_meta_diagnostics":
        profile = str(args.get("meta_profile", "meta_v_star"))
        cid = str(args.get("candidate_id", "gen_000"))
        receipt = _load_json_if_exists(REPO_ROOT / "archive" / cid / "receipt.json")
        if not receipt:
            return [{"type": "text", "text": f"No archived receipt for {cid}"}]
        star_ver = "meta_v6"
        camp_p = REPO_ROOT / "evidence/rsi_campaign_summary.json"
        if camp_p.exists():
            star_ver = str(json.loads(camp_p.read_text(encoding="utf-8")).get("l4_meta_star_version", "meta_v6"))
        resolved_profile = star_ver if profile == "meta_v_star" and (REPO_ROOT / "archive" / star_ver).exists() else profile
        snap_dir = REPO_ROOT / "archive" / resolved_profile
        if snap_dir.exists() and (snap_dir / "diagnose.py").exists():
            sys.path.insert(0, str(snap_dir))
            try:
                diag_mod = importlib.import_module("diagnose")
                importlib.reload(diag_mod)
                pref_mod = importlib.import_module("preflight_verifier")
                importlib.reload(pref_mod)
                brief = diag_mod.build_diagnostic_brief(receipt, REPO_ROOT / "archive", [])
                src_p = REPO_ROOT / "archive" / cid / "evolved.rs"
                pf = pref_mod.run_preflight(src_p.read_text(encoding="utf-8") if src_p.exists() else "")
            finally:
                sys.path.remove(str(snap_dir))
        else:
            from meta_improver import diagnose as diag_mod, preflight_verifier as pref_mod

            brief = diag_mod.build_diagnostic_brief(receipt, REPO_ROOT / "archive", [])
            pf = pref_mod.run_preflight(MUTABLE_OBJECT_FILE.read_text(encoding="utf-8"))
        return [{"type": "text", "text": json.dumps({"meta_profile": profile, "brief": brief, "preflight": pf}, indent=2)}]

    if name == "run_adversary_probe":
        from tcb.sitl_gate import run_sitl_scenario

        # Enforce hard TCB physical bounds
        s1 = max(150.0, min(620.0, float(args.get("stall1_ms", 520.0))))
        s2 = max(0.0, min(350.0, float(args.get("stall2_ms", 260.0))))
        gust = max(-2.15, min(2.15, float(args.get("gust_force_n", 1.85))))
        mass = max(0.85, min(1.35, float(args.get("mass_scale", 1.15))))
        m0 = max(0.55, min(1.0, float(args.get("motor0_scale", 0.80))))
        pid = "".join(c for c in str(args.get("probe_id", "mcp_live_probe")) if c.isalnum() or c == "_")[:32]
        spec = {
            "id": pid,
            "duration_s": 15.5,
            "fault_mode": "fifo_rescued",
            "stall1_start_s": 10.2,
            "stall1_ms": s1,
            "stall2_start_s": 11.7 if s2 > 0 else -1.0,
            "stall2_ms": s2,
            "gust_start_s": 10.2,
            "gust_duration_s": 2.2,
            "gust_force_n": gust,
            "mass_scale": mass,
            "motor0_scale": m0,
            "motor0_onset_s": 10.2,
            "cruise_vx": 2.1,
            "record_trace": True,
        }
        out_p = REPO_ROOT / "evidence" / f"mcp_probe_{pid}.json"
        res = run_sitl_scenario(spec, out_p)
        compact = {k: v for k, v in res.items() if k != "trace"}
        return [{"type": "text", "text": json.dumps(compact, indent=2)}]

    if name == "audit_sgm_decision":
        ledger = _load_json_if_exists(REPO_ROOT / "evidence/sgm_ledger.json") or {"entries": []}
        return [{"type": "text", "text": json.dumps(ledger, indent=2)[:16000]}]

    if name == "capture_elodin_3d_view":
        tab = str(args.get("tab", "ghost_fleet"))
        candidates = [
            REPO_ROOT / f"docs/media/elodin_metal_{tab}.png",
            REPO_ROOT / f"media/elodin_metal_{tab}.png",
            REPO_ROOT / "docs/media/elodin_metal_ghost_fleet.png",
        ]
        for img_p in candidates:
            if img_p.exists():
                b64 = base64.b64encode(img_p.read_bytes()).decode("ascii")
                return [
                    {"type": "text", "text": f"Captured native Metal Elodin 3D Observatory view ({tab}): {img_p.name}"},
                    {"type": "image", "data": b64, "mimeType": "image/png"},
                ]
        return [{"type": "text", "text": f"No captured native Elodin 3D PNG available yet for tab={tab}"}]

    return [{"type": "text", "text": f"Unknown tool: {name}"}]


def create_app(session_token: str, event_log_path: Path) -> FastAPI:
    app = FastAPI(title="aleph-godel MCP Bridge", docs_url=None, redoc_url=None)
    event_log_path.parent.mkdir(parents=True, exist_ok=True)

    def _log(record: dict[str, Any]) -> None:
        with event_log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": time.time(), **record}) + "\n")

    @app.get("/health")
    async def health() -> JSONResponse:
        return JSONResponse({"status": "ok", "server": "aleph-godel-mcp", "tools": len(TOOLS_SCHEMA)})

    @app.get(f"/mcp/{session_token}")
    async def mcp_get() -> Response:
        return Response(status_code=405, headers={"Allow": "POST, DELETE"})

    @app.delete(f"/mcp/{session_token}")
    async def mcp_delete() -> Response:
        return Response(status_code=204)

    @app.post(f"/mcp/{session_token}")
    async def mcp_endpoint(request: Request) -> Response:
        t_start = time.monotonic()
        body = await request.json()
        method = body.get("method", "")
        req_id = body.get("id")
        params = body.get("params") or {}

        if method == "initialize":
            proto = str(params.get("protocolVersion") or "2025-03-26")
            resp_body = {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": proto,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "aleph-godel-mcp", "version": "1.0.0"},
                },
            }
            _log({"method": method, "id": req_id, "elapsed_ms": round((time.monotonic() - t_start) * 1000, 1), "summary": f"protocol {proto}"})
            return JSONResponse(resp_body, headers={"Mcp-Session-Id": f"ag-{secrets.token_hex(8)}"})
        elif method.startswith("notifications/"):
            _log({"method": method, "elapsed_ms": round((time.monotonic() - t_start) * 1000, 1), "summary": "client notification"})
            return Response(status_code=202)
        elif method == "ping":
            resp_body = {"jsonrpc": "2.0", "id": req_id, "result": {}}
        elif method == "tools/list":
            resp_body = {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS_SCHEMA}}
            _log({"method": method, "id": req_id, "elapsed_ms": round((time.monotonic() - t_start) * 1000, 1), "summary": f"{len(TOOLS_SCHEMA)} tools advertised"})
        elif method == "tools/call":
            tname = str(params.get("name", ""))
            targs = dict(params.get("arguments") or {})
            content = _execute_tool(tname, targs)
            resp_body = {"jsonrpc": "2.0", "id": req_id, "result": {"content": content, "isError": False}}
            _log({"method": method, "tool": tname, "args": targs, "id": req_id, "elapsed_ms": round((time.monotonic() - t_start) * 1000, 1), "blocks": len(content)})
        else:
            resp_body = {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }
            _log({"method": method, "id": req_id, "elapsed_ms": round((time.monotonic() - t_start) * 1000, 1), "summary": "method not found"})

        return JSONResponse(resp_body)

    return app


if __name__ == "__main__":
    import uvicorn

    sess = os.environ.get("ALEPH_GODEL_MCP_SESSION", time.strftime("%Y%m%d_%H%M%S"))
    token = os.environ.get("ALEPH_MCP_TOKEN") or os.environ.get("ALEPH_GODEL_MCP_TOKEN") or secrets.token_urlsafe(24)
    port = int(os.environ.get("ALEPH_MCP_PORT") or os.environ.get("ALEPH_GODEL_MCP_PORT") or "8425")
    log_env = os.environ.get("ALEPH_MCP_LOG")
    log_p = Path(log_env) if log_env else (REPO_ROOT / "mcp_captures" / sess / "mcp_events.jsonl")
    print(f"[aleph-godel-mcp] listening on 127.0.0.1:{port} (log={log_p})", flush=True)
    uvicorn.run(create_app(token, log_p), host="127.0.0.1", port=port, log_level="warning")
