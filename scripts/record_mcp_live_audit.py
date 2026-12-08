#!/usr/bin/env python3
"""Live Recorded Multimodal Streamable HTTP MCP Audit (`gpt-6-luna` <-> `mcp_bridge/server.py`).

Runs a genuine end-to-end MCP 2025-03-26 Streamable HTTP session:
1. Launches `mcp_bridge/server.py` locally on 127.0.0.1 with a fresh 192-bit bearer path token.
2. Performs real JSON-RPC 2.0 handshake (`initialize`, `notifications/initialized`, `tools/list`).
3. Feeds the discovered MCP tool schemas into OpenAI Responses API (`gpt-6-luna`) with a natural
   human engineering audit prompt. On every function call emitted by the model, forwards it over
   real HTTP POST JSON-RPC `tools/call` to `mcp_bridge/server.py`, feeds both text AND multimodal
   base64 PNG image blocks (`capture_elodin_3d_view`) back into the model, and logs every call to
   `mcp_captures/mcp_live_audit/mcp_events.jsonl` and `evidence/mcp_live_audit.json`.
4. Captures a crisp 2x Retina visual summary at `docs/media/chatgpt_mcp_live_audit.png`.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tcb.config import DEFAULT_SMALL_MODEL, load_openai_api_key

HUMAN_MCP_PROMPT = (
    "Can you audit the current aleph-godel champion using the connected MCP tools? "
    "Check the SGM lineage and sealed results, compare Meta v0 vs Meta v6 diagnostics on gen_000, "
    "run one live Betaflight 8 kHz adversary probe (stall1_ms=480, stall2_ms=0, gust_force_n=1.75, "
    "mass_scale=1.20, motor0_scale=0.72), and inspect the ghost_fleet Elodin 3D capture. "
    "Give me a direct technical summary of what held up and any remaining gaps."
)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _local_http(url: str, payload: dict[str, Any] | None = None) -> tuple[int, Any]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if payload is not None else "GET")
    with opener.open(req, timeout=120) as r:
        raw = r.read().decode("utf-8")
        return r.status, (json.loads(raw) if raw.strip() else {})


def _openai_responses(payload: dict[str, Any]) -> dict[str, Any]:
    api_key = load_openai_api_key()
    if not api_key:
        raise RuntimeError("Missing OPENAI_API_KEY")
    req = urllib.request.Request(
        "https://api.openai.com/v1/responses",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, context=ctx, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _md_to_html(md: str) -> str:
    out: list[str] = []
    in_list = False
    for raw in md.splitlines():
        line = raw.strip()
        if not line:
            if in_list:
                out.append("</ul>")
                in_list = False
            continue
        esc = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        esc = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc)
        esc = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", esc)
        if esc.startswith("### "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h4>{esc[4:]}</h4>")
        elif esc.startswith("## "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h3>{esc[3:]}</h3>")
        elif esc.startswith("- ") or esc.startswith("* "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{esc[2:]}</li>")
        else:
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<p>{esc}</p>")
    if in_list:
        out.append("</ul>")
    return "\n".join(out)


def _render_audit_visual(report: dict[str, Any], out_png: Path) -> None:
    skill_scripts = Path.home() / ".gemini/config/skills/product-demo-film/scripts"
    sys.path.insert(0, str(skill_scripts))
    from cinema_engine import CDPBrowserSession

    events = report.get("mcp_events", [])
    rows_html = []
    for ev in events:
        t_call = ev.get("tool") or ev.get("method", "rpc")
        lat = f"{ev.get('elapsed_ms', 0):.1f} ms"
        detail = json.dumps(ev.get("args", {}))[:68] if ev.get("args") else str(ev.get("summary", ""))[:68]
        rows_html.append(f"<tr><th>{t_call}</th><td>{detail}</td><td style='color:#30c48d'>{lat}</td></tr>")

    reply_html = _md_to_html(str(report.get("model_reply") or ""))
    img_uri = (REPO_ROOT / "docs/media/elodin_metal_ghost_fleet.png").resolve().as_uri()
    html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
body {{ margin:0; background:#10100f; color:#ecebe4; font-family:"Helvetica Neue",sans-serif; padding:18px 24px; }}
.hdr {{ display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #2c2c28; padding-bottom:10px; margin-bottom:14px; }}
.hdr h1 {{ margin:0; font-size:17px; font-weight:600; }}
.pill {{ font-family:Menlo,monospace; font-size:11px; padding:4px 9px; border:1px solid #245c47; color:#30c48d; background:#12211b; border-radius:3px; }}
.grid {{ display:grid; grid-template-columns:1.03fr 1fr; gap:16px; }}
.card {{ background:#171715; border:1px solid #2c2c28; border-radius:4px; padding:14px 16px; }}
.card h2 {{ margin:0 0 8px; font-size:12px; font-family:Menlo,monospace; color:#18b8d8; text-transform:uppercase; letter-spacing:0.05em; }}
.prompt {{ font-size:11.5px; color:#d9d8cf; background:#121210; border:1px solid #292925; padding:8px 10px; border-radius:3px; margin-bottom:10px; line-height:1.4; }}
table {{ width:100%; border-collapse:collapse; font-family:Menlo,monospace; font-size:10.5px; }}
th, td {{ text-align:left; padding:4.5px 6px; border-bottom:1px solid #242420; }}
th {{ color:#ecebe4; }} td {{ color:#9a998e; }}
.reply {{ font-size:11px; line-height:1.42; color:#dcdbd2; background:#121210; border:1px solid #292925; padding:10px 13px; border-radius:3px; max-height:700px; overflow:hidden; }}
.reply h3 {{ margin:0 0 6px; font-size:13px; color:#18b8d8; }}
.reply h4 {{ margin:8px 0 4px; font-size:11px; font-family:Menlo,monospace; color:#e2a23b; text-transform:uppercase; letter-spacing:0.04em; }}
.reply p {{ margin:0 0 6px; }}
.reply ul {{ margin:0 0 6px; padding-left:16px; }}
.reply li {{ margin-bottom:4px; }}
.reply code {{ font-family:Menlo,monospace; font-size:10.5px; color:#30c48d; background:#1a221e; padding:1px 4px; border-radius:2px; }}
.reply strong {{ color:#f5f4ee; }}
img {{ width:100%; border:1px solid #2c2c28; border-radius:3px; margin-top:10px; }}
</style></head><body>
<div class="hdr">
  <h1>Live Recorded Multimodal Streamable HTTP MCP Audit &middot; aleph-godel (MCP 2025-03-26)</h1>
  <span class="pill">RECORDED LIVE &middot; {len(events)} JSON-RPC CALLS &middot; {report.get('elapsed_s')} s</span>
</div>
<div class="grid">
  <div class="card">
    <h2>Operator Prompt &amp; Recorded JSON-RPC 2.0 Tool Trace</h2>
    <div class="prompt">{HUMAN_MCP_PROMPT}</div>
    <table><thead><tr><th>MCP Method / Tool</th><th>Arguments / Payload</th><th>Latency</th></tr></thead>
    <tbody>{''.join(rows_html)}</tbody></table>
    <img src="{img_uri}" alt="Multimodal PNG streamed via capture_elodin_3d_view">
  </div>
  <div class="card">
    <h2>Live Model Multimodal Audit ({str(report.get('model')).upper()})</h2>
    <div class="reply">{reply_html}</div>
  </div>
</div>
</body></html>"""
    html_p = REPO_ROOT / "mcp_captures/mcp_live_audit/audit_render.html"
    html_p.parent.mkdir(parents=True, exist_ok=True)
    html_p.write_text(html, encoding="utf-8")
    with CDPBrowserSession(html_p.resolve().as_uri()) as browser:
        time.sleep(0.6)
        out_png.parent.mkdir(parents=True, exist_ok=True)
        browser.capture_pil().save(out_png)


def main() -> None:
    session_dir = REPO_ROOT / "mcp_captures/mcp_live_audit"
    session_dir.mkdir(parents=True, exist_ok=True)
    events_log = session_dir / "mcp_events.jsonl"
    if events_log.exists():
        events_log.unlink()

    port = _free_port()
    token = secrets.token_urlsafe(24)
    env = os.environ.copy()
    env["ALEPH_MCP_PORT"] = str(port)
    env["ALEPH_MCP_TOKEN"] = token
    env["ALEPH_MCP_LOG"] = str(events_log)

    uv_bin = shutil.which("uv") or str(Path.home() / ".local/bin/uv")
    srv = subprocess.Popen(
        [uv_bin, "run", "--with", "fastapi", "--with", "uvicorn", "python3", str(REPO_ROOT / "mcp_bridge/server.py")],
        cwd=REPO_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    t0 = time.monotonic()
    try:
        # Wait for local health endpoint
        ok = False
        for _ in range(50):
            try:
                st, _ = _local_http(f"http://127.0.0.1:{port}/health")
                if st == 200:
                    ok = True
                    break
            except Exception:
                time.sleep(0.25)
        if not ok:
            raise RuntimeError("Local MCP server did not start")

        mcp_url = f"http://127.0.0.1:{port}/mcp/{token}"
        # 1. Real MCP 2025-03-26 JSON-RPC handshake
        _local_http(mcp_url, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
        _local_http(mcp_url, {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        _, tools_resp = _local_http(mcp_url, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        mcp_tools = tools_resp["result"]["tools"]

        # Map MCP tools directly into OpenAI Responses function tool schema
        oai_tools = [
            {
                "type": "function",
                "name": t["name"],
                "description": t["description"],
                "parameters": t["inputSchema"],
            }
            for t in mcp_tools
        ]

        # 2. Multi-turn live agent loop executing real MCP tools + multimodal PNG inspection
        convo_input: list[dict[str, Any]] = [{"role": "user", "content": HUMAN_MCP_PROMPT}]
        prev_resp_id: str | None = None
        rpc_id = 10
        total_in = 0
        total_out = 0
        reply_text = ""
        tool_transcript: list[dict[str, Any]] = []

        for _turn in range(6):
            req_payload: dict[str, Any] = {
                "model": DEFAULT_SMALL_MODEL,
                "instructions": (
                    "You are auditing the aleph-godel Physical RSI repository via live Streamable HTTP MCP tools. "
                    "Call the requested tools and base every number strictly on tool responses."
                ),
                "input": convo_input,
                "tools": oai_tools,
                "max_output_tokens": 3000,
                "reasoning": {"effort": "low"},
            }
            if prev_resp_id:
                req_payload["previous_response_id"] = prev_resp_id

            resp = _openai_responses(req_payload)
            prev_resp_id = resp.get("id")
            usage = resp.get("usage") or {}
            total_in += int(usage.get("input_tokens", 0))
            total_out += int(usage.get("output_tokens", 0))

            fn_calls = [it for it in (resp.get("output") or []) if it.get("type") == "function_call"]
            if not fn_calls:
                parts = []
                for it in resp.get("output") or []:
                    if it.get("type") == "message":
                        for c in it.get("content") or []:
                            if c.get("type") in ("output_text", "text") and c.get("text"):
                                parts.append(str(c["text"]))
                reply_text = "\n".join(parts).strip()
                break

            next_inputs: list[dict[str, Any]] = []
            multimodal_imgs: list[dict[str, Any]] = []
            for fc in fn_calls:
                tname = str(fc["name"])
                targs = json.loads(fc.get("arguments") or "{}")
                rpc_id += 1
                _, rpc_out = _local_http(
                    mcp_url,
                    {
                        "jsonrpc": "2.0",
                        "id": rpc_id,
                        "method": "tools/call",
                        "params": {"name": tname, "arguments": targs},
                    },
                )
                blocks = rpc_out.get("result", {}).get("content", [])
                text_parts: list[str] = []
                has_image = False
                for b in blocks:
                    if b.get("type") == "text":
                        text_parts.append(str(b.get("text", "")))
                    elif b.get("type") == "image" and b.get("data"):
                        has_image = True
                        multimodal_imgs.append(
                            {
                                "type": "input_image",
                                "image_url": f"data:{b.get('mimeType', 'image/png')};base64,{b['data']}",
                            }
                        )
                joined = "\n".join(text_parts)
                tool_transcript.append({"tool": tname, "args": targs, "text_chars": len(joined), "returned_image": has_image})
                next_inputs.append(
                    {
                        "type": "function_call_output",
                        "call_id": fc["call_id"],
                        "output": joined[:14000],
                    }
                )
            if multimodal_imgs:
                next_inputs.append(
                    {
                        "role": "user",
                        "content": [{"type": "input_text", "text": "Here is the live native Metal Elodin 3D PNG returned by capture_elodin_3d_view:"}] + multimodal_imgs,
                    }
                )
            convo_input = next_inputs

        raw_events = [
            json.loads(ln) for ln in events_log.read_text(encoding="utf-8").splitlines() if ln.strip()
        ]
        elapsed_s = round(time.monotonic() - t0, 2)
        report = {
            "provenance": "streamable_http_mcp_live_multimodal_recorded",
            "protocol_version": "2025-03-26",
            "model": DEFAULT_SMALL_MODEL,
            "prompt": HUMAN_MCP_PROMPT,
            "elapsed_s": elapsed_s,
            "input_tokens": total_in,
            "output_tokens": total_out,
            "tool_calls": tool_transcript,
            "server_events_count": len(raw_events),
            "mcp_events": raw_events,
            "model_reply": reply_text,
        }
        (REPO_ROOT / "evidence/mcp_live_audit.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
        _render_audit_visual(report, REPO_ROOT / "docs/media/chatgpt_mcp_live_audit.png")
        print(
            f"[MCP LIVE AUDIT COMPLETE] elapsed={elapsed_s}s tools_called={len(tool_transcript)} "
            f"server_events={len(raw_events)} reply_chars={len(reply_text)}"
        )
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=5)
        except subprocess.TimeoutExpired:
            srv.kill()


if __name__ == "__main__":
    main()
