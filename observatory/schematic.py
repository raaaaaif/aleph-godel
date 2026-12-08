"""4-Tab Interactive Native Elodin 3D Observatory for `aleph-godel`.

Authored with `elodin.ui` + Cranelift-JITted `@ui.kernel` display kernels.
Watch / hot-reload live against a running Elodin Editor:
    elodin ui watch observatory/schematic.py --db 127.0.0.1:2240
"""

from __future__ import annotations

import math

import jax.numpy as jnp

import elodin.ui as ui
from elodin.ui import Expr, Schema


def _packed_spd_cholesky(cov):
    """3x3 Cholesky of packed SPD 6-vector [p00, p10, p20, p11, p21, p22] (Cranelift-safe)."""
    p00 = jnp.maximum(cov[0], 1e-6)
    p10, p20 = cov[1], cov[2]
    p11 = jnp.maximum(cov[3], 1e-6)
    p21 = cov[4]
    p22 = jnp.maximum(cov[5], 1e-6)
    l00 = jnp.sqrt(p00)
    l10 = p10 / l00
    l20 = p20 / l00
    l11 = jnp.sqrt(jnp.maximum(p11 - l10 * l10, 1e-6))
    l21 = (p21 - l20 * l10) / l11
    l22 = jnp.sqrt(jnp.maximum(p22 - l20 * l20 - l21 * l21, 1e-6))
    z = jnp.float64(0.0)
    return jnp.array([[l00, z, z], [l10, l11, z], [l20, l21, l22]])


@ui.kernel
def safety_ellipsoid_cholesky(cov):
    return 0.50 * _packed_spd_cholesky(cov)


@ui.kernel
def covariance_trace_det(cov):
    p00, p10, p20 = cov[0], cov[1], cov[2]
    p11, p21, p22 = cov[3], cov[4], cov[5]
    det = (
        p00 * (p11 * p22 - p21 * p21)
        - p10 * (p10 * p22 - p20 * p21)
        + p20 * (p10 * p21 - p11 * p20)
    )
    return jnp.array([jnp.maximum(det, 0.0), p00 + p11 + p22])


def _gate_bars(gate_xs: tuple[float, ...] = (8.0, 15.0, 22.0), inner: float = 2.5, z_center: float = 1.8) -> list[ui.Object3D]:
    """Static orange 3-gate racing course geometry matching Elodin betaflight-sitl."""
    t = 0.20
    half = inner * 0.5
    outer = inner + 2.0 * t
    orange = ui.color(249, 115, 22, 235)
    objs: list[ui.Object3D] = []
    for gx in gate_xs:
        # Left & right vertical pillars
        for sy in (-half - t * 0.5, half + t * 0.5):
            objs.append(
                ui.object_3d(
                    f"(0,0,0,1, {gx:.2f},{sy:.2f},{z_center:.2f})",
                    mesh=ui.box(x=t, y=t, z=outer, color=orange),
                )
            )
        # Top & bottom crossbars
        for sz in (z_center - half - t * 0.5, z_center + half + t * 0.5):
            objs.append(
                ui.object_3d(
                    f"(0,0,0,1, {gx:.2f},0.0,{sz:.2f})",
                    mesh=ui.box(x=t, y=outer, z=t, color=orange),
                )
            )
    return objs


def build(mc_pairs: int = 6) -> ui.Schematic:
    schema = Schema.from_json(
        {
            "components": {
                "champ.cov6": {"shape": [6], "prim_type": "f64"},
                "gen0.cov6": {"shape": [6], "prim_type": "f64"},
                "mekf_champ.cov6": {"shape": [6], "prim_type": "f64"},
                "mekf_gen0.cov6": {"shape": [6], "prim_type": "f64"},
            }
        }
    )
    champ_chol = safety_ellipsoid_cholesky(schema["champ.cov6"])
    gen0_chol = safety_ellipsoid_cholesky(schema["gen0.cov6"])
    mekf_champ_chol = safety_ellipsoid_cholesky(schema["mekf_champ.cov6"])
    mekf_gen0_chol = safety_ellipsoid_cholesky(schema["mekf_gen0.cov6"])
    cov_stats = covariance_trace_det(schema["mekf_champ.cov6"])

    champ_pos = Expr("champ.world_pos")
    gen0_pos = Expr("gen0.world_pos")

    action_lua = (
        'print("aleph-godel: inspect Tab 1 (Ghost Fleet), Tab 2 (MC Cone), '
        'Tab 3 (UZH-FPV Leica MEKF), Tab 4 (SGM Lineage SQL)")'
    )

    # 3D Scene objects shared across viewports
    scene_objs: list[ui.Object3D | ui.Line3d | ui.VectorArrow] = [
        # Matte ground plane
        ui.object_3d(
            "(0,0,0,1, 14,0,0)",
            mesh=ui.plane(width=48.0, depth=24.0, color=ui.color(26, 28, 27, 255)),
        ),
        # Corridor wall markers (y = +-1.25 m)
        ui.object_3d(
            "(0,0,0,1, 14,1.25,0.03)",
            mesh=ui.box(x=34.0, y=0.05, z=0.05, color=ui.color(239, 68, 68, 180)),
        ),
        ui.object_3d(
            "(0,0,0,1, 14,-1.25,0.03)",
            mesh=ui.box(x=34.0, y=0.05, z=0.05, color=ui.color(239, 68, 68, 180)),
        ),
        # 3-Gate course
        *_gate_bars(),
        # Champion RSI Quadrotor (Cyan) + Safety Ellipsoid
        ui.object_3d(
            champ_pos,
            mesh=ui.glb("quad_champ_cyan.glb", scale=4.2),
        ),
        ui.object_3d(
            champ_pos,
            mesh=ui.ellipsoid(
                error_covariance_cholesky=champ_chol,
                color=ui.color(34, 211, 238, 42),
                error_confidence_interval=90.0,
                show_grid=True,
                grid_color=ui.color(34, 211, 238, 170),
            ),
            orientation="relative",
        ),
        ui.line_3d(champ_pos, line_width=3.0, color=ui.color(34, 211, 238, 255), perspective=True),
        # Baseline Gen 0 Quadrotor (Crimson) + Ellipsoid
        ui.object_3d(
            gen0_pos,
            mesh=ui.glb("quad_gen0_crimson.glb", scale=4.2),
        ),
        ui.object_3d(
            gen0_pos,
            mesh=ui.ellipsoid(
                error_covariance_cholesky=gen0_chol,
                color=ui.color(239, 68, 68, 36),
                error_confidence_interval=90.0,
                show_grid=True,
                grid_color=ui.color(239, 68, 68, 145),
            ),
            orientation="relative",
        ),
        ui.line_3d(gen0_pos, line_width=2.5, color=ui.color(239, 68, 68, 220), perspective=True),
        # Live Wind Gust & Evolved Recovery Thrust 3D Arrows
        ui.vector_arrow(
            "champ.wind",
            origin="champ.world_pos",
            name="Crosswind Gust (N)",
            color=ui.color(249, 115, 22, 230),
            scale=0.65,
            body_frame=False,
            show_name=False,
            thickness=0.04,
        ),
        ui.vector_arrow(
            "champ.recovery_vec",
            origin="champ.world_pos",
            name="RSI Recovery Accel",
            color=ui.color(16, 185, 129, 240),
            scale=0.35,
            body_frame=False,
            show_name=False,
            thickness=0.04,
        ),
        # UZH-FPV Leica Ground Truth vs Gen0 vs Champion MEKF (offset at y = -8 m so worlds never overlap)
        ui.object_3d(
            "leica.world_pos",
            mesh=ui.glb("quad_leica_ivory.glb", scale=3.2),
        ),
        ui.line_3d("leica.world_pos", line_width=2.5, color=ui.color(244, 243, 239, 230), perspective=True),
        ui.object_3d(
            "mekf_champ.world_pos",
            mesh=ui.ellipsoid(
                error_covariance_cholesky=mekf_champ_chol,
                color=ui.color(34, 211, 238, 40),
                error_confidence_interval=90.0,
                show_grid=True,
                grid_color=ui.color(34, 211, 238, 170),
            ),
            orientation="relative",
        ),
        ui.object_3d(
            "mekf_gen0.world_pos",
            mesh=ui.ellipsoid(
                error_covariance_cholesky=mekf_gen0_chol,
                color=ui.color(239, 68, 68, 45),
                error_confidence_interval=90.0,
                show_grid=True,
                grid_color=ui.color(239, 68, 68, 170),
            ),
            orientation="relative",
        ),
    ]

    # Monte Carlo Dispersion Cone (offset at y = +8 m for crystal-clear separation)
    for i in range(mc_pairs):
        scene_objs.append(
            ui.line_3d(
                f"mc_gen0_{i}.world_pos",
                line_width=1.8,
                color=ui.color(239, 68, 68, 165),
                perspective=True,
            )
        )
        scene_objs.append(
            ui.line_3d(
                f"mc_champ_{i}.world_pos",
                line_width=2.2,
                color=ui.color(34, 211, 238, 225),
                perspective=True,
            )
        )
    scene_objs.append(
        ui.line_3d(
            "mc_adversary.world_pos",
            line_width=3.2,
            color=ui.color(249, 115, 22, 255),
            perspective=True,
        )
    )

    tabs = ui.tabs(
        # TAB 1: Ghost Fleet 3-Gate Arena
        ui.hsplit(
            ui.viewport(
                name="Ghost Fleet 3-Gate Arena (Gen 0 Crimson vs RSI Champ Cyan)",
                pos="champ.world_pos + (0,0,0,0, -5.2,-3.4,2.6)",
                look_at="champ.world_pos",
                fov=48.0,
                show_grid=True,
                show_arrows=True,
                show_view_cube=True,
                active=True,
                share=0.64,
            ),
            ui.vsplit(
                ui.graph("champ.corridor_y, gen0.corridor_y", name="Corridor Lateral Drift y (m) vs +-1.25 m Wall"),
                ui.graph("champ.aoi_ms, champ.sr_wealth_log", name="AoI (ms) & Log10 E-Detector Wealth"),
                ui.log_stream("godel.events", name="SGM & RSI Live Audit Stream"),
                share=0.36,
            ),
            name="1 Ghost Fleet",
        ),
        # TAB 2: Monte Carlo Failure Cone Collapse
        ui.hsplit(
            ui.viewport(
                name="Monte Carlo Failure Cone (Gen 0 Crimson Cloud -> RSI Cyan Tube)",
                pos="(0,0,0,1, 2.5,1.5,6.8)",
                look_at="(14.0,8.0,1.8)",
                fov=48.0,
                show_grid=True,
                show_view_cube=True,
                active=False,
                share=0.64,
            ),
            ui.vsplit(
                ui.graph("rsi.worst_margin_m, rsi.composite_score", name="Adversary Margin (m) & Composite Utility"),
                ui.graph("rsi.pareto_hv", name="4D Pareto Hypervolume Across Generations"),
                ui.action_pane("Observatory Notes", lua=action_lua),
                share=0.36,
            ),
            name="2 MC Failure Cone",
        ),
        # TAB 3: External UZH-FPV Leica & Aleph MEKF Cockpit
        ui.hsplit(
            ui.viewport(
                name="UZH-FPV Leica Truth (White) vs Gen0/Champ MEKF Ellipsoids",
                pos="leica.world_pos + (0,0,0,0, -3.5,-3.0,2.2)",
                look_at="leica.world_pos",
                fov=46.0,
                show_grid=True,
                show_view_cube=True,
                active=False,
                share=0.54,
            ),
            ui.vsplit(
                ui.hsplit(
                    ui.horizon_gauge("mekf_gen0.world_pos", name="Gen0 Fixed-dt MEKF Attitude"),
                    ui.horizon_gauge("mekf_champ.world_pos", name="RSI Evolved MEKF Attitude"),
                ),
                ui.graph("mekf_gen0.att_err_deg, mekf_champ.att_err_deg", name="UZH-FPV Leica Attitude Error (deg)"),
                ui.graph(cov_stats, name="@ui.kernel Covariance [det(P), trace(P)]"),
                share=0.46,
            ),
            name="3 UZH-FPV MEKF",
        ),
        # TAB 4: SGM E-Process & L3/L4/L5 Lineage SQL Cockpit
        ui.vsplit(
            ui.hsplit(
                ui.graph("rsi.sgm_e_log, rsi.sgm_thresh_log", name="SGM Betting E-Process log10(E_n) vs log10(1/alpha_c)"),
                ui.graph("rsi.alpha_remaining", name="Global FWER Alpha Budget Remaining (<= 0.05)"),
            ),
            ui.hsplit(
                ui.graph("rsi.m7_flash_kb, rsi.bbl_fpr_pct", name="STM32H747 Flash (KB) & Real .bbl Nominal FPR (%)"),
                ui.query_table("rsi.composite_score", name="Live RSI Lineage Telemetry (EQL)", query_type="eql"),
            ),
            name="4 SGM Lineage",
        ),
    )

    return ui.schematic(
        tabs,
        *scene_objs,
        coordinate=ui.coordinate(frame="ENU"),
    )


if __name__ == "__main__":
    print(build().emit_kdl())
