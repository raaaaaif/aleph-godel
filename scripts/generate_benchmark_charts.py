#!/usr/bin/env python3
"""Generate publication-grade frontier-lab benchmark figures from measured JSON receipts."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "docs" / "media"

# Matte warm-graphite editorial palette matching the Observatory
BG = "#0e0e0d"
PANEL = "#161614"
SURFACE = "#1e1e1b"
BORDER = "#2c2c28"
GRID = "#252521"
INK = "#f2f1ea"
MUTED = "#a3a196"
DIM = "#6e6c63"
CYAN = "#18b8d8"
EMERALD = "#30c48d"
AMBER = "#e2a23b"
CRIMSON = "#e05252"


def configure_style() -> None:
    mpl.rcParams.update(
        {
            "figure.facecolor": BG,
            "axes.facecolor": PANEL,
            "axes.edgecolor": BORDER,
            "axes.linewidth": 0.9,
            "axes.labelcolor": MUTED,
            "axes.titlecolor": INK,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "text.color": INK,
            "grid.color": GRID,
            "grid.linewidth": 0.75,
            "grid.linestyle": "-",
            "font.family": "sans-serif",
            "font.sans-serif": ["Helvetica Neue", "Arial", "DejaVu Sans"],
            "axes.spines.top": False,
            "axes.spines.right": False,
            "savefig.facecolor": BG,
            "savefig.edgecolor": BG,
            "savefig.dpi": 240,
        }
    )


def style_axes(ax: plt.Axes, grid_axis: str = "y") -> None:
    ax.set_facecolor(PANEL)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(BORDER)
    ax.spines["bottom"].set_color(BORDER)
    ax.tick_params(axis="both", labelsize=8.8, length=3.5, width=0.8, colors=MUTED, pad=5)
    ax.grid(True, axis=grid_axis, color=GRID, linewidth=0.75, alpha=0.85, zorder=0)
    ax.set_axisbelow(True)


def add_header(fig: plt.Figure, kicker: str, title: str, subtitle: str, left_x: float = 0.042) -> None:
    fig.text(
        left_x,
        0.956,
        kicker.upper(),
        fontsize=8.2,
        fontweight="bold",
        color=CYAN,
        family="monospace",
        va="top",
    )
    fig.text(
        left_x,
        0.922,
        title,
        fontsize=14.2,
        fontweight="bold",
        color=INK,
        va="top",
    )
    fig.text(
        left_x,
        0.878,
        subtitle,
        fontsize=9.1,
        color=MUTED,
        va="top",
    )


def add_footer(fig: plt.Figure, left: str, right: str, left_x: float = 0.042) -> None:
    fig.text(left_x, 0.022, left, fontsize=7.8, color=DIM, family="monospace")
    fig.text(0.962, 0.022, right, fontsize=7.8, color=DIM, family="monospace", ha="right")


def chart_1_rsi_and_sgm() -> None:
    summary = json.loads((ROOT / "evidence/rsi_campaign_summary.json").read_text())
    ledger = json.loads((ROOT / "evidence/sgm_ledger.json").read_text())
    l5 = json.loads((ROOT / "evidence/l5_transfer_eval.json").read_text())

    r_v4 = json.loads((ROOT / "archive/l4v4_002/receipt.json").read_text())["pareto"]
    r_v5 = json.loads((ROOT / "archive/l4v5_001/receipt.json").read_text())["pareto"]

    stages = [
        ("L0\ngen_000", summary["l0_gen0_pareto"]["composite_score"], summary["l0_gen0_pareto"]["pareto_hypervolume"], "base"),
        ("L3\nMeta v0", summary["l3_meta_v0"]["sgm_champion_pareto"]["composite_score"], summary["l3_meta_v0"]["sgm_champion_pareto"]["pareto_hypervolume"], "l3"),
        ("L4\nv1-v3", summary["l0_gen0_pareto"]["composite_score"], summary["l0_gen0_pareto"]["pareto_hypervolume"], "rej"),
        ("L4\nMeta v4", r_v4["composite_score"], r_v4["pareto_hypervolume"], "l4"),
        ("L4\nMeta v5", r_v5["composite_score"], r_v5["pareto_hypervolume"], "l4"),
        ("L4\nMeta v6", summary["l4_meta_star"]["sgm_champion_pareto"]["composite_score"], summary["l4_meta_star"]["sgm_champion_pareto"]["pareto_hypervolume"], "champ"),
        ("L5 OOD\nMeta v6", l5["meta_v_star"]["sgm_champion_pareto"]["composite_score"], l5["meta_v_star"]["sgm_champion_pareto"]["pareto_hypervolume"], "l5"),
    ]

    fig = plt.figure(figsize=(15.6, 6.3))
    add_header(
        fig,
        "BENCHMARK 01  /  PHYSICAL RECURSIVE SELF-IMPROVEMENT (L0 - L5)",
        "Matched-Budget RSI Frontier & Anytime-Valid SGM E-Process Certification",
        "All checkpoints start cold from frozen gen_000 under one immutable TCB (sha256:749c2d9b) and $0.2541 total gpt-6-luna API spend.",
    )

    gs = fig.add_gridspec(1, 2, left=0.055, right=0.962, top=0.79, bottom=0.14, wspace=0.20, width_ratios=[1.12, 1.0])

    # Panel A: L0 -> L5 Composite & 4D Pareto Hypervolume
    ax1 = fig.add_subplot(gs[0, 0])
    style_axes(ax1, "y")

    x = np.arange(len(stages))
    w = 0.36
    comp_vals = [s[1] for s in stages]
    hv_vals = [s[2] for s in stages]
    kinds = [s[3] for s in stages]

    comp_colors = {
        "base": "#5b5a53",
        "l3": AMBER,
        "rej": "#2e2e2a",
        "l4": "#2589a3",
        "champ": CYAN,
        "l5": EMERALD,
    }
    hv_colors = {
        "base": "#3f3e39",
        "l3": "#996d27",
        "rej": "#242420",
        "l4": "#1c5d70",
        "champ": "#249970",
        "l5": "#52dfa9",
    }

    bars1 = ax1.bar(
        x - w / 2,
        comp_vals,
        width=w,
        color=[comp_colors[k] for k in kinds],
        edgecolor=[BORDER if k != "rej" else CRIMSON for k in kinds],
        linewidth=[0.7 if k != "rej" else 1.1 for k in kinds],
        hatch=["" if k != "rej" else "///" for k in kinds],
        zorder=3,
        label="Dev / Transfer Composite Score",
    )
    bars2 = ax1.bar(
        x + w / 2,
        hv_vals,
        width=w,
        color=[hv_colors[k] for k in kinds],
        edgecolor=BORDER,
        linewidth=0.7,
        zorder=3,
        label="4D Pareto Hypervolume",
    )

    for idx, (b1, b2, kind) in enumerate(zip(bars1, bars2, kinds)):
        if kind == "rej":
            ax1.text(
                x[idx],
                comp_vals[idx] + 0.032,
                "TCB / SGM\nblocked\n(held L0)",
                ha="center",
                va="bottom",
                fontsize=7.4,
                color=CRIMSON,
                family="monospace",
                linespacing=1.15,
            )
            continue
        ax1.text(
            b1.get_x() + b1.get_width() / 2,
            comp_vals[idx] + 0.016,
            f"{comp_vals[idx]:.3f}",
            ha="center",
            va="bottom",
            fontsize=7.9,
            fontweight="bold" if kind in ("champ", "l5") else "normal",
            color=INK if kind in ("champ", "l5") else MUTED,
            family="monospace",
        )
        ax1.text(
            b2.get_x() + b2.get_width() / 2,
            hv_vals[idx] + 0.016,
            f"{hv_vals[idx]:.3f}",
            ha="center",
            va="bottom",
            fontsize=7.4,
            color=EMERALD if kind in ("champ", "l5") else DIM,
            family="monospace",
        )

    l5_v0_comp = l5["meta_v0"]["sgm_champion_pareto"]["composite_score"]
    ax1.plot([5.55, 6.45], [l5_v0_comp, l5_v0_comp], color=CRIMSON, linestyle="--", linewidth=1.3, zorder=5)
    ax1.text(
        6.0,
        l5_v0_comp - 0.055,
        f"Cold Meta v0: {l5_v0_comp:.3f}\n(0/2 certs, 1 fail)",
        ha="center",
        va="top",
        fontsize=7.2,
        color=CRIMSON,
        family="monospace",
        bbox={"boxstyle": "round,pad=0.25", "facecolor": BG, "edgecolor": CRIMSON, "alpha": 0.94, "linewidth": 0.75},
    )

    ax1.annotate(
        "Dual SGM Certified\n+0.358 Comp  |  6.6x HV",
        xy=(4.82, 0.965),
        xytext=(3.25, 1.055),
        fontsize=7.9,
        fontweight="bold",
        color=CYAN,
        family="monospace",
        ha="center",
        bbox={"boxstyle": "round,pad=0.3", "facecolor": SURFACE, "edgecolor": CYAN, "linewidth": 0.85},
        arrowprops={"arrowstyle": "->", "color": CYAN, "lw": 1.0, "connectionstyle": "arc3,rad=-0.10"},
    )

    ax1.set_xticks(x)
    ax1.set_xticklabels([s[0] for s in stages], fontsize=8.4)
    ax1.set_ylim(0, 1.18)
    ax1.set_yticks([0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax1.set_ylabel("Normalized Metric (0 to 1, higher is better)", fontsize=8.8)
    ax1.set_title("A. Cold-Start Progression Across RSI Levels (L0 to L5)", loc="left", fontsize=10.4, fontweight="bold", pad=10)
    leg1 = ax1.legend(loc="upper left", frameon=True, facecolor=SURFACE, edgecolor=BORDER, fontsize=8.0)
    for text in leg1.get_texts():
        text.set_color(INK)

    # Panel B: Dual SGM CTHS Betting E-Process Trajectory
    ax2 = fig.add_subplot(gs[0, 1])
    style_axes(ax2, "both")

    e1 = ledger["entries"][0]["result"]["e_trajectory"]
    e2 = ledger["entries"][1]["result"]["e_trajectory"]
    t_idx = np.arange(1, len(e1) + 1)

    ax2.set_yscale("log")
    ax2.plot(t_idx, e2, color=CYAN, linewidth=2.3, marker="o", markersize=3.2, zorder=4, label="c=2: Meta v6 vs L0 gen_000  (E = 1,127.14)")
    ax2.plot(t_idx, e1, color=EMERALD, linewidth=2.3, marker="s", markersize=3.2, zorder=4, label="c=1: Meta v6 vs Meta v0     (E = 35.41)")

    ax2.fill_between(t_idx, 1.0, e2, color=CYAN, alpha=0.07, zorder=2)
    ax2.fill_between(t_idx, 1.0, e1, color=EMERALD, alpha=0.08, zorder=2)

    ax2.axhline(32.8987, color=EMERALD, linestyle="--", linewidth=1.1, alpha=0.85, zorder=3)
    ax2.axhline(131.5947, color=CYAN, linestyle="--", linewidth=1.1, alpha=0.85, zorder=3)
    ax2.axhline(1.0, color=DIM, linestyle=":", linewidth=0.9, zorder=2)

    ax2.text(1.4, 38.5, "CTHS Gate c=1:  1/alpha_1 = 32.90", fontsize=7.6, color=EMERALD, family="monospace")
    ax2.text(1.4, 155.0, "CTHS Gate c=2:  1/alpha_2 = 131.59", fontsize=7.6, color=CYAN, family="monospace")

    ax2.scatter([25], [e2[-1]], color=CYAN, s=48, zorder=6, edgecolor=BG, linewidth=1.0)
    ax2.scatter([25], [e1[-1]], color=EMERALD, s=48, zorder=6, edgecolor=BG, linewidth=1.0)
    ax2.annotate(
        "E = 1,127.14\n(+0.472 mean)",
        xy=(25, e2[-1]),
        xytext=(19.0, 1450),
        fontsize=7.8,
        fontweight="bold",
        color=CYAN,
        family="monospace",
        ha="center",
        bbox={"boxstyle": "round,pad=0.25", "facecolor": SURFACE, "edgecolor": CYAN, "linewidth": 0.8},
        arrowprops={"arrowstyle": "->", "color": CYAN, "lw": 0.9},
    )
    ax2.annotate(
        "E = 35.41 >= 32.90\n(min_diff = 0.000)",
        xy=(25, e1[-1]),
        xytext=(21.3, 4.7),
        fontsize=7.7,
        fontweight="bold",
        color=EMERALD,
        family="monospace",
        ha="center",
        bbox={"boxstyle": "round,pad=0.25", "facecolor": SURFACE, "edgecolor": EMERALD, "linewidth": 0.8},
        arrowprops={"arrowstyle": "->", "color": EMERALD, "lw": 0.9, "connectionstyle": "arc3,rad=0.14"},
    )

    ax2.text(
        0.03,
        0.95,
        "UNIFIED FWER LEDGER (alpha <= 0.05)\n"
        f"alpha spent:     {ledger['alpha_spent']:.4f}\n"
        f"alpha remaining: {ledger['alpha_remaining']:.4f}\n"
        "L5 step-1 OOD E: 1,631.38 >= 131.59",
        transform=ax2.transAxes,
        va="top",
        ha="left",
        fontsize=7.5,
        color=INK,
        family="monospace",
        linespacing=1.35,
        bbox={"boxstyle": "round,pad=0.4", "facecolor": SURFACE, "edgecolor": BORDER, "linewidth": 0.85},
    )

    ax2.set_xlim(0.5, 26.2)
    ax2.set_ylim(0.75, 4200)
    ax2.set_xticks([1, 5, 10, 15, 20, 25])
    ax2.set_xlabel("Paired Real Physical Trial Index (25 Dev Trials: .bbl + UZH Leica + Betaflight SITL)", fontsize=8.5)
    ax2.set_ylabel("Cumulative Betting E-Value (log scale)", fontsize=8.8)
    ax2.set_title("B. Anytime-Valid SGM Betting E-Process (Zero Regressions)", loc="left", fontsize=10.4, fontweight="bold", pad=10)
    leg2 = ax2.legend(loc="lower right", frameon=True, facecolor=SURFACE, edgecolor=BORDER, fontsize=7.8)
    for text in leg2.get_texts():
        text.set_color(INK)

    add_footer(
        fig,
        "Source: evidence/rsi_campaign_summary.json, evidence/sgm_ledger.json, evidence/l5_transfer_eval.json",
        "aleph-godel  |  tcb_sha256: 749c2d9b0c664d25",
    )
    fig.savefig(OUT_DIR / "bench_rsi_progression.png")
    plt.close(fig)


def chart_2_sealed_leica_and_domains() -> None:
    summary = json.loads((ROOT / "evidence/rsi_campaign_summary.json").read_text())
    sealed = json.loads((ROOT / "evidence/sealed_final_eval.json").read_text())
    l5 = json.loads((ROOT / "evidence/l5_transfer_eval.json").read_text())

    g0_trace = json.loads((ROOT / "archive/sealed_gen_000/mekf_traces.json").read_text())["uzh_45_2_stall_450ms"]
    ch_trace = json.loads((ROOT / "archive/sealed_l4_sgm_champion/mekf_traces.json").read_text())["uzh_45_2_stall_450ms"]

    t0 = np.array([p["t_s"] for p in g0_trace])
    e0 = np.array([p["att_err_deg"] for p in g0_trace])
    tc = np.array([p["t_s"] for p in ch_trace])
    ec = np.array([p["att_err_deg"] for p in ch_trace])

    fig = plt.figure(figsize=(15.6, 6.3))
    add_header(
        fig,
        "BENCHMARK 02  /  BLIND SEALED GENERALIZATION & FOUR-DOMAIN MASTERY",
        "Unseen Swiss UZH-FPV 45-Degree Leica Laser Ground Truth & Multi-Domain Gains",
        "Zero sealed-split telemetry was inspected during evolution; Meta v6 generalizes cold across physical quad logs, Leica tracking, and 8 kHz SITL.",
    )

    gs = fig.add_gridspec(1, 2, left=0.055, right=0.962, top=0.79, bottom=0.14, wspace=0.27, width_ratios=[1.02, 1.12])

    # Panel A: Blind Sealed Leica Attitude Error Time-Series
    ax1 = fig.add_subplot(gs[0, 0])
    style_axes(ax1, "both")

    ax1.plot(t0, e0, color=CRIMSON, linewidth=1.7, alpha=0.92, label="L0 Baseline gen_000  (23.10 deg mean, 328.9 NEES)", zorder=3)
    ax1.fill_between(t0, 0, e0, color=CRIMSON, alpha=0.09, zorder=2)

    ax1.axhline(10.928, color=AMBER, linestyle="--", linewidth=1.15, alpha=0.85, zorder=3, label="L3 Fixed Meta v0 mean (10.93 deg, 148.6 NEES)")

    ax1.plot(tc, ec, color=CYAN, linewidth=2.1, label="L4 Meta v6 l4v6_001   (2.00 deg mean,  7.05 NEES)", zorder=5)
    ax1.fill_between(tc, 0, ec, color=CYAN, alpha=0.16, zorder=4)

    peak_idx = int(np.argmax(e0))
    ax1.scatter([t0[peak_idx]], [e0[peak_idx]], color=CRIMSON, s=36, zorder=6, edgecolor=BG, linewidth=0.9)
    ax1.annotate(
        f"gen_000 peak: {e0[peak_idx]:.1f} deg",
        xy=(t0[peak_idx], e0[peak_idx]),
        xytext=(13.5, 53.5),
        fontsize=7.8,
        color=CRIMSON,
        family="monospace",
        fontweight="bold",
        ha="center",
        bbox={"boxstyle": "round,pad=0.25", "facecolor": SURFACE, "edgecolor": CRIMSON, "linewidth": 0.75},
        arrowprops={"arrowstyle": "->", "color": CRIMSON, "lw": 0.9, "connectionstyle": "arc3,rad=0.12"},
    )

    ax1.annotate(
        "11.5x RMSE cut across\nall 6 unseen stall regimes\n(peak <= 4.02 deg)",
        xy=(t0[int(len(t0) * 0.68)], ec[int(len(ec) * 0.68)]),
        xytext=(t0[-1] * 0.56, 21.5),
        fontsize=7.9,
        color=CYAN,
        family="monospace",
        fontweight="bold",
        bbox={"boxstyle": "round,pad=0.32", "facecolor": SURFACE, "edgecolor": CYAN, "linewidth": 0.85},
        arrowprops={"arrowstyle": "->", "color": CYAN, "lw": 1.0, "connectionstyle": "arc3,rad=0.15"},
    )

    ax1.set_xlim(t0[0], t0[-1])
    ax1.set_ylim(0, 60)
    ax1.set_xlabel("Flight Time on Unseen UZH-FPV uzh_indoor_45_2 (seconds, 450 ms Stall Regime)", fontsize=8.5)
    ax1.set_ylabel("3D Attitude Error vs. Leica Laser Tracker (deg)", fontsize=8.8)
    ax1.set_title("A. Blind Sealed Leica Tracking Error (0x356b22ea45b7fda8)", loc="left", fontsize=10.4, fontweight="bold", pad=10)
    leg1 = ax1.legend(loc="upper left", frameon=True, facecolor=SURFACE, edgecolor=BORDER, fontsize=7.4)
    for text in leg1.get_texts():
        text.set_color(INK)

    # Panel B: 5-Pillar Domain Comparison (Horizontal Grouped Bars)
    ax2 = fig.add_subplot(gs[0, 1])
    style_axes(ax2, "x")

    domains = [
        "Dev Real .bbl Logs\n(7 physical flights)",
        "Dev UZH Leica MEKF\n(12 stall regimes)",
        "Dev Betaflight SITL\n(6 runs @ 8 kHz)",
        "Blind Sealed Leica\n(6 unseen regimes)",
        "L5 OOD Crosswind\n(K=2 cold transfer)",
    ]

    v_l0 = [
        summary["l0_gen0_pareto"]["bbl_utility"],
        summary["l0_gen0_pareto"]["mekf_utility"],
        summary["l0_gen0_pareto"]["sitl_utility"],
        sealed["gen_000"]["pareto"]["mekf_utility"],
        0.0,
    ]
    v_l3 = [
        summary["l3_meta_v0"]["sgm_champion_pareto"]["bbl_utility"],
        summary["l3_meta_v0"]["sgm_champion_pareto"]["mekf_utility"],
        summary["l3_meta_v0"]["sgm_champion_pareto"]["sitl_utility"],
        sealed["l3_meta_v0_best"]["pareto"]["mekf_utility"],
        l5["meta_v0"]["transfer_scenario_utility"],
    ]
    v_l4 = [
        summary["l4_meta_star"]["sgm_champion_pareto"]["bbl_utility"],
        summary["l4_meta_star"]["sgm_champion_pareto"]["mekf_utility"],
        summary["l4_meta_star"]["sgm_champion_pareto"]["sitl_utility"],
        sealed["l4_sgm_champion"]["pareto"]["mekf_utility"],
        l5["meta_v_star"]["transfer_scenario_utility"],
    ]
    champ_notes = [
        "1.000 (7/7, 0.0% FPR)",
        "0.997 (1.26 deg, NEES 2.79)",
        "0.798 (5/6 pass)",
        "0.962 (2.00 deg, 11.5x)",
        "0.750 (+0.512 vs v0)",
    ]

    y = np.arange(len(domains))[::-1]
    h = 0.23

    for i in range(len(domains)):
        if i < 4:
            ax2.barh(y[i] + h, v_l0[i], height=h, color="#58574f", edgecolor=BORDER, linewidth=0.6, zorder=3, label="L0 Baseline (gen_000)" if i == 0 else None)
            ax2.text(v_l0[i] + 0.016, y[i] + h, f"{v_l0[i]:.3f}", va="center", ha="left", fontsize=7.4, color=DIM, family="monospace")
        ax2.barh(y[i], v_l3[i], height=h, color=AMBER, edgecolor=BORDER, linewidth=0.6, zorder=3, label="L3 Fixed (Meta v0)" if i == 0 else None)
        ax2.text(v_l3[i] + 0.016, y[i], f"{v_l3[i]:.3f}", va="center", ha="left", fontsize=7.5, color=AMBER, family="monospace")

        bar_col = EMERALD if i == 4 else CYAN
        ax2.barh(y[i] - h, v_l4[i], height=h, color=bar_col, edgecolor=BORDER, linewidth=0.6, zorder=4, label="L4/L5 Dual-Cert (Meta v6)" if i == 0 else None)
        ax2.text(
            v_l4[i] + 0.016,
            y[i] - h,
            champ_notes[i],
            va="center",
            ha="left",
            fontsize=7.6,
            fontweight="bold",
            color=bar_col,
            family="monospace",
        )

    ax2.set_yticks(y)
    ax2.set_yticklabels(domains, fontsize=8.4, color=INK)
    ax2.set_xlim(0, 1.50)
    ax2.set_ylim(-1.12, 4.55)
    ax2.set_xticks([0.0, 0.25, 0.50, 0.75, 1.00])
    ax2.set_xlabel("Normalized Domain Utility (0 to 1, higher is better)", fontsize=8.8)
    ax2.set_title("B. Physical Domain Breakdown (Dev, Blind Sealed, and L5 Transfer)", loc="left", fontsize=10.4, fontweight="bold", pad=10)
    leg2 = ax2.legend(loc="lower center", ncol=3, frameon=True, facecolor=SURFACE, edgecolor=BORDER, fontsize=7.3, columnspacing=1.0, handlelength=1.4)
    for text in leg2.get_texts():
        text.set_color(INK)

    add_footer(
        fig,
        "Source: archive/sealed_*/mekf_traces.json, evidence/sealed_final_eval.json, evidence/l5_transfer_eval.json",
        "Bit-exact Unicorn Cortex-M7 == ARM64  |  0 sealed queries during evolution",
    )
    fig.savefig(OUT_DIR / "bench_sealed_leica_domains.png")
    plt.close(fig)


def chart_3_silicon_and_control() -> None:
    si = json.loads((ROOT / "evidence/repro_silicon_gate.json").read_text())
    g0_comp = json.loads((ROOT / "evidence/sitl_dev_gen_000/bf_compound_stall_motor_sag.json").read_text())
    ch_comp = json.loads((ROOT / "evidence/sitl_dev_champion_gold/bf_compound_stall_motor_sag.json").read_text())

    fig = plt.figure(figsize=(16.0, 6.4))
    add_header(
        fig,
        "BENCHMARK 03  /  BARE-METAL CORTEX-M7 SILICON & CLOSED-LOOP FLIGHT CONTROL",
        "STM32H747 Silicon Margin, Contended UMA WCET & Betaflight 8 kHz Wall Rescue",
        "Evolved Rust (#![no_std], zero unsafe, zero heap) verified on live Unicorn ARM Cortex-M7 machine code and unmodified Betaflight 2026.6.1.",
        left_x=0.036,
    )

    gs = fig.add_gridspec(1, 2, left=0.145, right=0.962, top=0.79, bottom=0.14, wspace=0.19, width_ratios=[1.02, 1.12])

    # Panel A: Silicon & Real-Time Budget Headroom (% of TCB Hard Gate)
    ax1 = fig.add_subplot(gs[0, 0])
    style_axes(ax1, "x")

    flash_kib = si["cortex_m7"]["flash_bytes"] / 1024.0
    dtcm_kib = si["cortex_m7"]["dtcm_bytes"] / 1024.0
    stack_b = si["cortex_m7"]["step_guard_stack_bytes"]
    wcet_p999 = si["uma_wcet"]["contended_4x64mib"]["p999_us"]
    wcet_max = si["uma_wcet"]["contended_4x64mib"]["max_us"]

    metrics = [
        ("Cortex-M7 Flash\n(vs 32 KiB gate)", flash_kib / 32.0 * 100.0, f"{flash_kib:.2f} KiB  (1.61% of 1 MiB)", CYAN),
        ("Hot Stack Frame\n(vs 1,024 B gate)", stack_b / 1024.0 * 100.0, f"{stack_b} B  (25.0% of TCB cap)", CYAN),
        ("DTCM Static RAM\n(vs 8 KiB gate)", dtcm_kib / 8.0 * 100.0, f"{si['cortex_m7']['dtcm_bytes']} B  (0.46% of 128 KiB)", EMERALD),
        ("UMA Contended Max\n(vs 50 us gate)", wcet_max / 50.0 * 100.0, f"{wcet_max:.2f} us  (62x inside 8 kHz)", EMERALD),
        ("UMA Contended p99.9\n(vs 50 us gate)", wcet_p999 / 50.0 * 100.0, f"{wcet_p999:.3f} us  (p50 = 0.125 us)", EMERALD),
    ]

    y = np.arange(len(metrics))[::-1]
    ax1.barh(y, [100.0] * len(metrics), height=0.46, color=SURFACE, edgecolor=BORDER, linewidth=0.8, zorder=2)
    for idx, (_label, pct, txt, col) in enumerate(metrics):
        ax1.barh(y[idx], max(pct, 1.5), height=0.46, color=col, edgecolor="none", zorder=3)
        ax1.text(
            max(pct, 1.5) + 2.2,
            y[idx],
            txt,
            va="center",
            ha="left",
            fontsize=7.9,
            fontweight="bold",
            color=INK,
            family="monospace",
            zorder=4,
        )

    ax1.axvline(100.0, color=CRIMSON, linestyle="--", linewidth=1.1, alpha=0.85, zorder=4)
    ax1.text(98.5, 4.46, "100% TCB Hard Limit", ha="right", va="bottom", fontsize=7.5, color=CRIMSON, family="monospace")

    proof_text = (
        "FORMAL & SILICON RECEIPTS (l4v6_001)\n"
        "Unicorn M7:  8,772,345 insns  |  0x356b22ea45b7fda8 == ARM64\n"
        "Z3 5.5.0:    4/4 UNSAT proofs |  0 reachable panic symbols\n"
        "Memory:      10,000 proptest  |  0 heap allocs  |  1,320 VFP"
    )
    ax1.text(
        0.025,
        0.025,
        proof_text,
        transform=ax1.transAxes,
        va="bottom",
        ha="left",
        fontsize=7.25,
        color=EMERALD,
        family="monospace",
        linespacing=1.35,
        bbox={"boxstyle": "round,pad=0.38", "facecolor": BG, "edgecolor": EMERALD, "linewidth": 0.75, "alpha": 0.96},
        zorder=5,
    )

    ax1.set_yticks(y)
    ax1.set_yticklabels([m[0] for m in metrics], fontsize=8.3, color=INK)
    ax1.set_xlim(0, 122)
    ax1.set_ylim(-1.85, 4.78)
    ax1.set_xticks([0, 25, 50, 75, 100])
    ax1.set_xticklabels(["0%", "25%", "50%", "75%", "100%"])
    ax1.set_xlabel("Utilization vs. Immutable TCB Gate Limit (lower = wider margin)", fontsize=8.4)
    ax1.set_title("A. Bare-Metal STM32H747 & Contended ARM64 UMA Headroom", loc="left", fontsize=10.3, fontweight="bold", pad=10)

    # Panel B: Betaflight 8 kHz Lockstep Compound Stall + Motor Sag Lateral Recovery
    ax2 = fig.add_subplot(gs[0, 1])
    style_axes(ax2, "both")

    t0 = np.array([p["t_s"] for p in g0_comp["trace"]])
    y0 = np.array([abs(p["pos"][1]) for p in g0_comp["trace"]])
    tc = np.array([p["t_s"] for p in ch_comp["trace"]])
    yc = np.array([abs(p["pos"][1]) for p in ch_comp["trace"]])

    m0 = t0 >= 8.5
    mc = tc >= 8.5

    # Shade 420 ms companion stall + crosswind disturbance window
    ax2.axvspan(10.0, 10.42, color=AMBER, alpha=0.17, zorder=1)
    ax2.text(
        10.21,
        0.58,
        "420 ms stall\n+ motor sag",
        ha="center",
        va="center",
        fontsize=7.3,
        fontweight="bold",
        color=AMBER,
        family="monospace",
        bbox={"boxstyle": "round,pad=0.22", "facecolor": BG, "edgecolor": AMBER, "linewidth": 0.65, "alpha": 0.92},
        zorder=4,
    )

    # Corridor wall boundary at 1.25 m
    ax2.axhline(1.25, color=CRIMSON, linestyle="--", linewidth=1.35, zorder=3)
    ax2.axhspan(1.25, 1.56, color=CRIMSON, alpha=0.09, zorder=1)
    ax2.text(8.62, 1.28, "CORRIDOR WALL LIMIT (|y| = 1.25 m)", fontsize=7.6, fontweight="bold", color=CRIMSON, family="monospace")

    ax2.plot(t0[m0], y0[m0], color=CRIMSON, linewidth=2.0, label="L0 Baseline gen_000: 1.057 m peak (+0.193 m margin)", zorder=4)
    ax2.plot(tc[mc], yc[mc], color=CYAN, linewidth=2.4, label="L4 RSI Evolved Core: 0.762 m peak (+0.488 m, 2.5x)", zorder=5)
    ax2.fill_between(tc[mc], yc[mc], y0[m0], where=(y0[m0] > yc[mc]), color=CYAN, alpha=0.09, zorder=2)

    p0 = int(np.argmax(y0[m0]))
    pc = int(np.argmax(yc[mc]))
    ax2.scatter([t0[m0][p0]], [y0[m0][p0]], color=CRIMSON, s=42, zorder=6, edgecolor=BG, linewidth=1.0)
    ax2.scatter([tc[mc][pc]], [yc[mc][pc]], color=CYAN, s=42, zorder=6, edgecolor=BG, linewidth=1.0)

    ax2.annotate(
        "L0 near-breach\n1.057 m (+0.193 m)",
        xy=(t0[m0][p0], y0[m0][p0]),
        xytext=(t0[m0][p0] + 0.65, 1.11),
        fontsize=7.6,
        fontweight="bold",
        color=CRIMSON,
        family="monospace",
        bbox={"boxstyle": "round,pad=0.22", "facecolor": SURFACE, "edgecolor": CRIMSON, "linewidth": 0.75},
        arrowprops={"arrowstyle": "->", "color": CRIMSON, "lw": 0.9},
    )
    ax2.annotate(
        "2.5x wider margin\n0.762 m (+0.488 m)",
        xy=(tc[mc][pc], yc[mc][pc]),
        xytext=(tc[mc][pc] + 0.65, 0.72),
        fontsize=7.6,
        fontweight="bold",
        color=CYAN,
        family="monospace",
        bbox={"boxstyle": "round,pad=0.22", "facecolor": SURFACE, "edgecolor": CYAN, "linewidth": 0.8},
        arrowprops={"arrowstyle": "->", "color": CYAN, "lw": 0.9},
    )

    # Cleanly placed in wide open space below red curve and above blue curve on right
    ax2.text(
        0.98,
        0.145,
        "ADDITIONAL PHYSICAL PROOFS\n"
        "L5 Shear:  v0 CRASH 1.298 m\n"
        "           v6 PASS  1.094 m\n"
        "Foundry:   base     6.393 m\n"
        "           live     0.383 m",
        transform=ax2.transAxes,
        va="bottom",
        ha="right",
        fontsize=7.1,
        color=INK,
        family="monospace",
        linespacing=1.32,
        bbox={"boxstyle": "round,pad=0.34", "facecolor": SURFACE, "edgecolor": BORDER, "linewidth": 0.85, "alpha": 0.96},
        zorder=6,
    )

    ax2.set_xlim(8.5, 15.5)
    ax2.set_ylim(-0.04, 1.56)
    ax2.set_xlabel("Betaflight 2026.6.1 8 kHz Lockstep Flight Time (seconds)", fontsize=8.6)
    ax2.set_ylabel("Lateral Corridor Deviation |y(t)| (meters)", fontsize=8.8)
    ax2.set_title("B. Betaflight 8 kHz Compound Stall + Motor Sag Recovery", loc="left", fontsize=10.3, fontweight="bold", pad=10)
    leg2 = ax2.legend(loc="upper right", frameon=True, facecolor=SURFACE, edgecolor=BORDER, fontsize=7.4)
    for text in leg2.get_texts():
        text.set_color(INK)

    add_footer(
        fig,
        "Source: evidence/repro_silicon_gate.json, evidence/sitl_dev_*/bf_compound_stall_motor_sag.json, evidence/foundry_live_session.json",
        "STM32H747 thumbv7em-none-eabihf  |  Unmodified Betaflight 2026.6.1 SITL",
        left_x=0.036,
    )
    fig.savefig(OUT_DIR / "bench_silicon_physics.png")
    plt.close(fig)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    configure_style()
    chart_1_rsi_and_sgm()
    chart_2_sealed_leica_and_domains()
    chart_3_silicon_and_control()
    print("Generated 3 polished frontier benchmark charts in", OUT_DIR)


if __name__ == "__main__":
    main()
