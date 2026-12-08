#!/usr/bin/env python3
"""Build & stream the portable 4-tab `aleph-godel` Elodin-DB Observatory archive.

Populates a real `elodin-db v0.22.0` database with:
  Tab 1 (Ghost Fleet 3-Gate Arena): Gen 0 vs RSI Champion synchronized 3D poses,
        corridor drift, crosswind & recovery 3D vectors, live @ui.kernel covariance
        ellipsoids, and structured SGM/RSI event log (`godel.events`).
  Tab 2 (Monte Carlo Failure Cone): Gen 0 crimson dispersion cloud vs RSI Champion
        cyan tube + worst co-evolving Adversary counterexample trajectory.
  Tab 3 (UZH-FPV Leica & MEKF): Real external UZH-FPV Leica 6-DoF pose vs Gen 0
        fixed-dt MEKF vs RSI pre-integrated MEKF + covariance ellipsoids + attitude errors.
  Tab 4 (SGM Lineage Audit): Generation-by-generation SGM betting e-process,
        global FWER alpha-wealth remaining, STM32H747 Flash KB, and .bbl FPR%.
"""

from __future__ import annotations

import json
import math
import shutil
import socket
import sys
from pathlib import Path
from typing import Any

import elodin.db as edb

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _pose7(quat: list[float], pos: list[float], y_offset: float = 0.0) -> list[float]:
    return [
        float(quat[0]),
        float(quat[1]),
        float(quat[2]),
        float(quat[3]),
        float(pos[0]),
        float(pos[1]) + y_offset,
        float(pos[2]),
    ]


def build_observatory_db(
    *,
    db_path: Path,
    gen0_sitl_trace: list[dict[str, Any]],
    champ_sitl_trace: list[dict[str, Any]],
    mc_gen0_traces: list[list[dict[str, Any]]],
    mc_champ_traces: list[list[dict[str, Any]]],
    adversary_trace: list[dict[str, Any]],
    uzh_gen0_trace: list[dict[str, Any]],
    uzh_champ_trace: list[dict[str, Any]],
    sgm_ledger: dict[str, Any],
    lineage_summary: list[dict[str, Any]],
) -> dict[str, Any]:
    """Write all 4 observatory tabs cleanly into a portable `elodin-db` directory."""
    if db_path.exists():
        shutil.rmtree(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    port = _free_port()
    addr = f"127.0.0.1:{port}"
    base_us = 1_700_000_000_000_000

    mc_pairs = min(6, len(mc_gen0_traces), len(mc_champ_traces))
    total_rows = 0

    with edb.Server.start(str(db_path), addr), edb.Client.connect(addr) as client:
        # 1. Ghost Fleet (Tab 1) writer
        ghost_w = client.table_writer(
            {
                "champ.world_pos": edb.f64[7].labeled("qx", "qy", "qz", "qw", "x", "y", "z"),
                "gen0.world_pos": edb.f64[7].labeled("qx", "qy", "qz", "qw", "x", "y", "z"),
                "champ.cov6": edb.f64[6],
                "gen0.cov6": edb.f64[6],
                "champ.wind": edb.f64[3].labeled("fx", "fy", "fz"),
                "champ.recovery_vec": edb.f64[3].labeled("ax", "ay", "az"),
                "champ.corridor_y": edb.f64,
                "gen0.corridor_y": edb.f64,
                "champ.aoi_ms": edb.f64,
                "champ.sr_wealth_log": edb.f64,
            }
        )

        n_ghost = min(len(gen0_sitl_trace), len(champ_sitl_trace))
        for i in range(n_ghost):
            g0 = gen0_sitl_trace[i]
            ch = champ_sitl_trace[i]
            t_us = base_us + int(round(float(ch["t_s"]) * 1e6))
            # Amplify covariance ellipsoid gently so 3D uncertainty bubble reads cleanly at 1:1 scale
            ch_cov = [float(x) * 2.2 for x in ch.get("cov6", [0.04, 0, 0, 0.04, 0, 0.04])]
            g0_cov = [float(x) * 2.2 for x in g0.get("cov6", [0.04, 0, 0, 0.04, 0, 0.04])]
            rec_xy = ch.get("rec_xy", [0.0, 0.0])
            sr_log = math.log10(max(1.0, float(ch.get("sr_wealth", 1.0))))
            ghost_w.write(
                timestamp_us=t_us,
                values={
                    "champ.world_pos": _pose7(ch["quat"], ch["pos"]),
                    "gen0.world_pos": _pose7(g0["quat"], g0["pos"]),
                    "champ.cov6": ch_cov,
                    "gen0.cov6": g0_cov,
                    "champ.wind": [float(w) for w in ch.get("wind", [0.0, 0.0, 0.0])],
                    "champ.recovery_vec": [float(rec_xy[0]), float(rec_xy[1]), 0.0],
                    "champ.corridor_y": float(ch["pos"][1]),
                    "gen0.corridor_y": float(g0["pos"][1]),
                    "champ.aoi_ms": float(ch.get("aoi_ms", 0.0)),
                    "champ.sr_wealth_log": sr_log,
                },
            )
            total_rows += 1
        ghost_w.close()

        # 2. Monte Carlo Failure Cone (Tab 2) writer (y_offset = +8.0 m)
        mc_schema: dict[str, Any] = {
            "mc_adversary.world_pos": edb.f64[7].labeled("qx", "qy", "qz", "qw", "x", "y", "z"),
        }
        for k in range(mc_pairs):
            mc_schema[f"mc_gen0_{k}.world_pos"] = edb.f64[7].labeled("qx", "qy", "qz", "qw", "x", "y", "z")
            mc_schema[f"mc_champ_{k}.world_pos"] = edb.f64[7].labeled("qx", "qy", "qz", "qw", "x", "y", "z")
        mc_w = client.table_writer(mc_schema)

        n_mc = min(
            [len(adversary_trace)]
            + [len(mc_gen0_traces[k]) for k in range(mc_pairs)]
            + [len(mc_champ_traces[k]) for k in range(mc_pairs)]
        ) if mc_pairs > 0 and adversary_trace else 0
        for i in range(n_mc):
            adv = adversary_trace[i]
            t_us = base_us + int(round(float(adv["t_s"]) * 1e6))
            vals: dict[str, Any] = {"mc_adversary.world_pos": _pose7(adv["quat"], adv["pos"], y_offset=8.0)}
            for k in range(mc_pairs):
                vals[f"mc_gen0_{k}.world_pos"] = _pose7(mc_gen0_traces[k][i]["quat"], mc_gen0_traces[k][i]["pos"], y_offset=8.0)
                vals[f"mc_champ_{k}.world_pos"] = _pose7(mc_champ_traces[k][i]["quat"], mc_champ_traces[k][i]["pos"], y_offset=8.0)
            mc_w.write(timestamp_us=t_us, values=vals)
            total_rows += 1
        mc_w.close()

        # 3. UZH-FPV Leica & MEKF (Tab 3) writer (y_offset = -8.0 m)
        mekf_w = client.table_writer(
            {
                "leica.world_pos": edb.f64[7].labeled("qx", "qy", "qz", "qw", "x", "y", "z"),
                "mekf_gen0.world_pos": edb.f64[7].labeled("qx", "qy", "qz", "qw", "x", "y", "z"),
                "mekf_champ.world_pos": edb.f64[7].labeled("qx", "qy", "qz", "qw", "x", "y", "z"),
                "mekf_gen0.cov6": edb.f64[6],
                "mekf_champ.cov6": edb.f64[6],
                "mekf_gen0.att_err_deg": edb.f64,
                "mekf_champ.att_err_deg": edb.f64,
            }
        )
        n_uzh = min(len(uzh_gen0_trace), len(uzh_champ_trace))
        for i in range(n_uzh):
            u0 = uzh_gen0_trace[i]
            uc = uzh_champ_trace[i]
            t_us = base_us + int(round(float(uc["t_s"]) * 1e6))
            pos_shifted = [float(uc["gt_pos"][0]) + 10.0, float(uc["gt_pos"][1]), max(0.3, float(uc["gt_pos"][2]) + 2.2)]
            mekf_w.write(
                timestamp_us=t_us,
                values={
                    "leica.world_pos": _pose7(uc["gt_quat"], pos_shifted, y_offset=-8.0),
                    "mekf_gen0.world_pos": _pose7(u0["est_quat"], pos_shifted, y_offset=-8.0),
                    "mekf_champ.world_pos": _pose7(uc["est_quat"], pos_shifted, y_offset=-8.0),
                    "mekf_gen0.cov6": [max(1e-4, float(x) * 6.0) for x in u0["cov6"]],
                    "mekf_champ.cov6": [max(1e-4, float(x) * 6.0) for x in uc["cov6"]],
                    "mekf_gen0.att_err_deg": float(u0["att_err_deg"]),
                    "mekf_champ.att_err_deg": float(uc["att_err_deg"]),
                },
            )
            total_rows += 1
        mekf_w.close()

        # 4. RSI Lineage & SGM Ledger (Tab 4) + structured `godel.events` log stream
        rsi_w = client.table_writer(
            {
                "rsi.composite_score": edb.f64,
                "rsi.pareto_hv": edb.f64,
                "rsi.worst_margin_m": edb.f64,
                "rsi.sgm_e_log": edb.f64,
                "rsi.sgm_thresh_log": edb.f64,
                "rsi.alpha_remaining": edb.f64,
                "rsi.m7_flash_kb": edb.f64,
                "rsi.bbl_fpr_pct": edb.f64,
            }
        )
        entries = sgm_ledger.get("entries", [])
        n_lin = max(len(lineage_summary), 1)
        span_us = max(1_000_000, int((float(champ_sitl_trace[-1]["t_s"]) if champ_sitl_trace else 15.0) * 1e6))
        for idx, row in enumerate(lineage_summary):
            t_us = base_us + int(span_us * (idx / max(1, n_lin - 1)))
            e_val = max(1e-3, float(row.get("sgm_e_value", 1.0)))
            thresh = max(1.0, float(row.get("sgm_threshold", 33.0)))
            rsi_w.write(
                timestamp_us=t_us,
                values={
                    "rsi.composite_score": float(row.get("composite_score", 0.0)),
                    "rsi.pareto_hv": float(row.get("pareto_hv", 0.0)),
                    "rsi.worst_margin_m": float(row.get("worst_margin_m", 0.0)),
                    "rsi.sgm_e_log": math.log10(e_val),
                    "rsi.sgm_thresh_log": math.log10(thresh),
                    "rsi.alpha_remaining": float(row.get("alpha_remaining", 0.05)),
                    "rsi.m7_flash_kb": float(row.get("m7_flash_bytes", 15896)) / 1024.0,
                    "rsi.bbl_fpr_pct": float(row.get("bbl_fpr_pct", 0.0)),
                },
            )
            client.send_msg(
                "godel.events",
                {
                    "candidate": row.get("candidate_id"),
                    "level": row.get("level", "L3"),
                    "meta": row.get("meta_version", "meta_v0"),
                    "certified": bool(row.get("sgm_certified", False)),
                    "score": round(float(row.get("composite_score", 0.0)), 4),
                    "e_value": round(e_val, 2),
                    "flash_kb": round(float(row.get("m7_flash_bytes", 0)) / 1024.0, 2),
                    "note": row.get("note", ""),
                },
                timestamp_us=t_us,
            )
            total_rows += 1
        rsi_w.close()

        # Ensure at least one event exists for log_stream
        if not lineage_summary and entries:
            for idx, ent in enumerate(entries):
                t_us = base_us + idx * 500_000
                client.send_msg("godel.events", ent, timestamp_us=t_us)

    return {
        "provenance": "elodin_db_observatory_built",
        "db_path": str(db_path.relative_to(REPO_ROOT)),
        "ghost_frames": n_ghost,
        "mc_pairs": mc_pairs,
        "uzh_frames": n_uzh,
        "lineage_points": len(lineage_summary),
        "total_rows_written": total_rows,
    }
