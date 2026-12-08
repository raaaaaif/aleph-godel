#!/usr/bin/env python3
"""Studio-grade 1080p 30fps Product-Launch & Research Demo Film for `aleph-godel`.

Built on the `product-demo-film` cinema engine:
- Serves `observatory/dashboard/` over a local ephemeral HTTP server for crisp 2x Retina CDP captures.
- Space-Black MacBook Pro hero cold open & seamless bezel dissolve (`push_in_from_laptop`).
- Full-width cinema bands (`zoom=1.01, full_bleed=1.0`) for wide KPI strips, tables, and charts.
- Real animated native Metal `elodin editor` 3D burst + all 4 Elodin 3D Observatory tabs.
- Live recorded Elodin Foundry verification + live recorded Multimodal Streamable HTTP MCP audit.
- Space-Black MacBook Pro hero outro pull-back (`pull_back_to_laptop`) + procedural 48 kHz stereo audio.

Run:
  uv run --with pillow --with numpy --with scipy scripts/render_demo_film.py
"""

from __future__ import annotations

import functools
import http.server
import socketserver
import sys
import threading
import time
from pathlib import Path

from PIL import Image

SKILL_SCRIPTS = Path.home() / ".gemini/config/skills/product-demo-film/scripts"
sys.path.insert(0, str(SKILL_SCRIPTS))

from cinema_engine import (
    C_AMBER,
    C_CORAL,
    C_EMERALD,
    C_INDIGO,
    FPS,
    CameraState,
    CaptionState,
    CDPBrowserSession,
    FFmpegVideoWriter,
    StudioCompositor,
    TimelineDirector,
    clamp,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_MP4 = REPO_ROOT / "media/aleph_godel_demo_1080p.mp4"
DOCS_MEDIA = REPO_ROOT / "docs/media"
METAL_BURST_DIR = REPO_ROOT / "media/frames/elodin_metal"

CHAPTERS = [
    "THE CHALLENGE",
    "L0 TO L5 RSI",
    "NATIVE ELODIN",
    "SEALED LEICA",
    "CORTEX-M7 & Z3",
    "FOUNDRY & MCP",
]


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return


def _start_static_server(root_dir: Path) -> tuple[socketserver.TCPServer, int]:
    handler = functools.partial(_QuietHandler, directory=str(root_dir))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = int(httpd.server_address[1])
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def main() -> None:
    t_start = time.time()
    OUT_MP4.parent.mkdir(parents=True, exist_ok=True)
    httpd, port = _start_static_server(REPO_ROOT)
    url = f"http://127.0.0.1:{port}/observatory/dashboard/index.html"
    comp = StudioCompositor(CHAPTERS)

    try:
        with CDPBrowserSession(url) as browser, FFmpegVideoWriter(OUT_MP4, fps=FPS) as writer:
            browser.wait_for("document.getElementById('kpi-strip').children.length >= 4", timeout_s=10.0)
            time.sleep(0.5)

            director = TimelineDirector(comp, writer, total_est_s=67.9)
            cam_laptop = CameraState(zoom=1.0, cx=0.5, cy=0.5, laptop_mix=1.0, laptop_scale=0.62)
            cam_full = CameraState(zoom=1.0, cx=0.5, cy=0.5, laptop_mix=0.0, laptop_scale=0.62)

            # ------------------------------------------------------------------
            # CHAPTER 0: COLD OPEN ON SPACE-BLACK MACBOOK PRO & PUSH-IN
            # ------------------------------------------------------------------
            hero_img = browser.capture_pil()
            intro_header = [
                ("aleph-godel", "h1", (248, 246, 241, 255)),
                ("Physical Recursive Self-Improvement  ·  Elodin v0.22.0 & Cortex-M7", "sub", (158, 174, 186, 255)),
            ]
            cap_0a = CaptionState(
                0,
                "THE CHALLENGE",
                "aleph-godel: Dual-Certified Physical RSI.",
                "I built a self-improving flight-software system that rewrites embedded Rust and its own Python improver under immutable safety gates.",
                "Elodin v0.22.0 · $0.25",
                C_EMERALD,
            )
            director.hold(hero_img, cam_laptop, cap_0a, 3.6, end_card_lines=intro_header)

            cap_0b = CaptionState(
                0,
                "THE CHALLENGE",
                "Two failures compound in mid-air.",
                "When a drone computer freezes during a gust, stale attitude filters drift 23 degrees off truth while stale commands push into walls.",
                "23.1 deg baseline drift",
                C_CORAL,
            )
            director.hold(hero_img, cam_laptop, cap_0b, 3.8, end_card_lines=intro_header)
            director.push_in_from_laptop(hero_img, cap_0b, intro_header, hero_scale=0.62, dur_s=2.2)

            # ------------------------------------------------------------------
            # CHAPTER 1: L0 TO L5 RSI & DUAL SGM CTHS CERTIFICATION
            # ------------------------------------------------------------------
            kx, ky, kw, kh = browser.element_norm_box("#kpi-strip")
            cam_kpi = CameraState(zoom=1.01, cx=0.50, cy=clamp(ky + kh * 0.65, 0.34, 0.66), full_bleed=1.0)
            cap_1a = CaptionState(
                1,
                "L0 TO L5 RSI",
                "Meta v6 certifies over both Meta v0 and L0.",
                "After honest TCB and SGM rejections through v1-v5, Meta v6 hit 0.9025 Dev (7/7 BBL, 0.997 MEKF) and passed both alpha<=0.05 gates.",
                "E=35.4 (v0) · E=1127 (L0)",
                C_EMERALD,
            )
            director.move_camera(hero_img, cam_full, cam_kpi, cap_1a, 0.7, whoosh=True)
            director.hold(hero_img, cam_kpi, cap_1a, 4.4)

            y_l5 = browser.element_scroll_y("#tbl-l5", top_margin_px=180.0)
            cap_1b = CaptionState(
                1,
                "L0 TO L5 RSI",
                "Zero-shot L5 transfer on unseen gusts.",
                "Starting cold on an unseen wind-shear and offset-gate task, frozen Meta v6 certified on step 1 at E=1,631 while Meta v0 got zero.",
                "L5 E=1,631 · +0.512",
                C_INDIGO,
            )
            img_l5 = director.smooth_scroll(browser, 0.0, y_l5, cam_full, cap_1b, dur_s=0.8)
            director.log_audio("chime")
            lx, ly, lw, lh = browser.element_norm_box("#tbl-l5")
            cam_l5 = CameraState(zoom=1.01, cx=0.50, cy=clamp(ly + lh * 0.45, 0.36, 0.66), full_bleed=1.0)
            director.move_camera(img_l5, cam_full, cam_l5, cap_1b, 0.65, whoosh=True)
            director.hold(img_l5, cam_l5, cap_1b, 4.2)
            director.move_camera(img_l5, cam_l5, cam_full, cap_1b, 0.45, whoosh=False)

            # ------------------------------------------------------------------
            # CHAPTER 2: NATIVE METAL ELODIN 3D OBSERVATORY (ALL 4 TABS)
            # ------------------------------------------------------------------
            burst_files = sorted(METAL_BURST_DIR.glob("ghost_*.png"))
            cap_2a = CaptionState(
                2,
                "NATIVE ELODIN",
                "Live Apple Metal Elodin 3D arena.",
                "Both baseline and evolved Rust kernels stream into native Elodin Editor with Cranelift-JITted 3D covariance ellipsoids and PBR drones.",
                "104 FPS · Apple Metal",
                C_EMERALD,
            )
            cam_metal = CameraState(zoom=1.00, cx=0.50, cy=0.50, full_bleed=1.0)
            if burst_files:
                for bf in burst_files[:10]:
                    m_img = comp.wrap_desktop_capture(
                        Image.open(bf).convert("RGB"),
                        "Elodin Editor v0.22.0 (Apple Metal)  ·  Tab 1: Ghost Fleet 3-Gate Arena",
                        "python3 observatory/replay.py",
                        "Gen 0 Crimson vs RSI Champ Cyan",
                    )
                    director.hold(m_img, cam_metal, cap_2a, 0.42)
            else:
                m1 = comp.wrap_desktop_capture(
                    Image.open(DOCS_MEDIA / "elodin_metal_ghost_fleet.png").convert("RGB"),
                    "Elodin Editor v0.22.0 (Apple Metal)  ·  Tab 1: Ghost Fleet 3-Gate Arena",
                    "python3 observatory/replay.py",
                    "Gen 0 Crimson vs RSI Champ Cyan",
                )
                director.hold(m1, cam_metal, cap_2a, 4.2)

            cap_2b = CaptionState(
                2,
                "NATIVE ELODIN",
                "Monte Carlo cone and Leica horizons.",
                "Tab 2 tracks six paired 8 kHz Betaflight disturbances while Tab 3 compares dual artificial horizons against Leica laser ground truth.",
                "4-Tab Elodin Schematic",
                C_INDIGO,
            )
            m2 = comp.wrap_desktop_capture(
                Image.open(DOCS_MEDIA / "elodin_metal_mc_cone.png").convert("RGB"),
                "Elodin Editor v0.22.0 (Apple Metal)  ·  Tab 2: Monte Carlo Failure Cone",
                "python3 observatory/build_observatory_from_campaign.py",
                "6x2 8 kHz SITL + Adversary",
            )
            director.hold(m2, cam_metal, cap_2b, 3.2)

            m3 = comp.wrap_desktop_capture(
                Image.open(DOCS_MEDIA / "elodin_metal_uzh_mekf.png").convert("RGB"),
                "Elodin Editor v0.22.0 (Apple Metal)  ·  Tab 3: UZH-FPV Leica & MEKF",
                "elodin editor 127.0.0.1:2240 --schematic observatory/schematic.py",
                "Dual Horizon · 21 deg -> 1.3 deg",
            )
            director.hold(m3, cam_metal, cap_2b, 3.6)

            cap_2c = CaptionState(
                2,
                "NATIVE ELODIN",
                "Live statistical alpha-spending audit.",
                "Tab 4 plots every betting e-process jump, global error budget remaining, Cortex-M7 Flash size, and live SQL lineage telemetry.",
                "FWER alpha <= 0.05 · SQL",
                C_AMBER,
            )
            m4 = comp.wrap_desktop_capture(
                Image.open(DOCS_MEDIA / "elodin_metal_sgm_lineage.png").convert("RGB"),
                "Elodin Editor v0.22.0 (Apple Metal)  ·  Tab 4: SGM Lineage Audit",
                "elodin-db v0.22.0  ·  saved_dbs/aleph_godel_observatory_db",
                "124 FPS · CTHS E-Process",
            )
            director.hold(m4, cam_metal, cap_2c, 3.8)

            # ------------------------------------------------------------------
            # CHAPTER 3: ONE-SHOT SEALED BLIND EVALUATION (SWISS LEICA)
            # ------------------------------------------------------------------
            browser.set_scroll(0.0)
            time.sleep(0.2)
            cur_img = browser.capture_pil()
            cap_3a = CaptionState(
                3,
                "SEALED LEICA",
                "11.5x lower error on unseen flights.",
                "Tested blind on a never-seen 45-degree Swiss racing drone, attitude RMSE dropped from 23.10 to 2.00 degrees with 0.962 MEKF utility.",
                "2.00 deg RMSE · 11.5x cut",
                C_EMERALD,
            )
            sealed_img = director.glide_and_click(browser, cur_img, "#tab-sealed", cam_full, cap_3a)
            director.log_audio("chime")
            sx, sy, sw, sh = browser.element_norm_box("#panel-sealed .two-col-sealed")
            cam_sealed = CameraState(zoom=1.01, cx=0.50, cy=clamp(sy + sh * 0.48, 0.34, 0.64), full_bleed=1.0)
            director.move_camera(sealed_img, cam_full, cam_sealed, cap_3a, 0.7, whoosh=True)
            director.hold(sealed_img, cam_sealed, cap_3a, 4.8)
            director.move_camera(sealed_img, cam_sealed, cam_full, cap_3a, 0.45, whoosh=False)

            # ------------------------------------------------------------------
            # CHAPTER 4: BARE-METAL CORTEX-M7 UNICORN & Z3 SMT PROOFS
            # ------------------------------------------------------------------
            cap_4a = CaptionState(
                4,
                "CORTEX-M7 & Z3",
                "Verified on real Cortex-M7 machine code.",
                "The bare-metal ELF fits in 16.9 KB Flash with zero panics, matches arm64 bit-for-bit in Unicorn M7 emulation, and passes four Z3 proofs.",
                "16.9 KB · 0 panics · 0.17 us",
                C_AMBER,
            )
            sil_img = director.glide_and_click(browser, browser.capture_pil(), "#tab-silicon", cam_full, cap_4a)
            director.log_audio("chime")
            px, py, pw, ph = browser.element_norm_box("#panel-silicon .two-col-eq")
            cam_sil = CameraState(zoom=1.01, cx=0.50, cy=clamp(py + ph * 0.48, 0.34, 0.64), full_bleed=1.0)
            director.move_camera(sil_img, cam_full, cam_sil, cap_4a, 0.7, whoosh=True)
            director.hold(sil_img, cam_sil, cap_4a, 4.6)
            director.move_camera(sil_img, cam_sil, cam_full, cap_4a, 0.45, whoosh=False)

            # ------------------------------------------------------------------
            # CHAPTER 5: LIVE RECORDED ELODIN FOUNDRY (4/4 PASS + 3D) & MCP + OUTRO
            # ------------------------------------------------------------------
            cap_5a = CaptionState(
                5,
                "FOUNDRY & MCP",
                "Elodin Foundry: VERIFIED PASS (4/4).",
                "An isolated Foundry 3D workspace validated live recovery inside +-1.25 m (0.383 m peak vs 6.393 m baseline) with zero nominal drift.",
                "VERIFIED PASS 4/4 · $0.08",
                C_EMERALD,
            )
            f_img = comp.wrap_desktop_capture(
                Image.open(DOCS_MEDIA / "foundry_live_validation.png").convert("RGB"),
                "Elodin Foundry Live Session  ·  aleph_godel_foundry_pass (wind_corridor_repair_81c22a)",
                "http://127.0.0.1:8420  ·  VERIFIED PASS (4/4)  ·  sha256:d1ded7db7fe4",
                "4/4 Physics Checks PASS",
            )
            director.hold(f_img, cam_metal, cap_5a, 3.8)

            f_vp_img = comp.wrap_desktop_capture(
                Image.open(DOCS_MEDIA / "foundry_live_3d_viewport.png").convert("RGB"),
                "Elodin Foundry Live 3D Viewport  ·  3-Body Corridor Recovery & Telemetry",
                "baseline_stall (+6.39 m)  vs  live_stall (0.38 m)  vs  nominal_cruise (0.00 m)",
                "3D Viewport + Live Plot",
            )
            director.hold(f_vp_img, cam_metal, cap_5a, 3.8)

            cap_5b = CaptionState(
                5,
                "FOUNDRY & MCP",
                "Recorded multimodal Streamable HTTP MCP.",
                "A live model called all six MCP tools on dual-certified Meta v6, ran an 8 kHz Betaflight probe, and inspected the Metal Elodin view.",
                "9 JSON-RPC calls · 30.0 s",
                C_INDIGO,
            )
            mcp_img = comp.wrap_desktop_capture(
                Image.open(DOCS_MEDIA / "chatgpt_mcp_live_audit.png").convert("RGB"),
                "aleph-godel Multimodal MCP 2025-03-26  ·  Live Recorded Meta v6 Audit",
                "python3 mcp_bridge/record_mcp_session.py --tunnel",
                "Live 8 kHz SITL + 3D PNG",
            )
            director.hold(mcp_img, cam_metal, cap_5b, 4.6)

            # Outro pull-back to Space-Black MacBook Pro
            browser.set_scroll(0.0)
            browser.click("#tab-overview")
            time.sleep(0.3)
            outro_img = browser.capture_pil()
            outro_lines = [
                ("aleph-godel", "h1", (248, 246, 241, 255)),
                ("./scripts/reproduce_all.sh   ·   python3 observatory/replay.py", "mono", (59, 214, 167, 255)),
            ]
            cap_5c = CaptionState(
                5,
                "FOUNDRY & MCP",
                "Reproduce every check in one command.",
                "Run reproduce_all.sh to verify Cortex-M7 emulation, Z3 proofs, Swiss Leica telemetry, and Betaflight lockstep, or open Elodin replay.",
                "9/9 Verification Gates PASS",
                C_EMERALD,
            )
            director.pull_back_to_laptop(outro_img, cap_5c, outro_lines, hero_scale=0.62, dur_s=2.4, hold_s=4.2)

        total_dur_s = director.finalize_audio(writer)
        size_mb = OUT_MP4.stat().st_size / (1024 * 1024)
        print(f"[DONE] {OUT_MP4} ({total_dur_s:.2f}s, {size_mb:.2f} MiB) in {time.time() - t_start:.1f}s")
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    main()
