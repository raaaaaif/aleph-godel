#!/usr/bin/env python3
"""Immutable TCB Aleph `fsw/mekf` Stall & External UZH-FPV Leica Ground-Truth Gate.

Runs compiled Rust `libaleph_ffi.dylib` (`step_mekf` + `step_guard`) across:
1. Live unmodified `elodin-db v0.22.0` TCP Impeller2 stream (770 Hz IMU + Orin stall + writeback).
2. Independent external University of Zurich UZH-FPV Drone Racing Dataset (500 Hz Snapdragon IMU
   vs Leica laser-tracker 6-DoF quaternion ground truth under realistic Orin companion stalls):
     - dev split:    `uzh_indoor_forward_5` (19.3 s overlap, up to 40+ km/h indoor racing)
     - sealed split: `uzh_indoor_45_2` (49.4 s overlap, unseen 45-deg pitch trajectory)

Exposes the exact upstream `fsw/roci/adcs/src/mekf.rs` bug: dropping skipped frames with fixed `dt`
and static `yqy` causes large attitude lag AND falsely tiny (overconfident) covariance ellipsoids.
"""

from __future__ import annotations

import json
import math
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tcb.config import ELODIN_PYTHON
from tcb.ffi_client import RustAlephKernel


def _qmul(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    ax, ay, az, aw = float(a[0]), float(a[1]), float(a[2]), float(a[3])
    bx, by, bz, bw = float(b[0]), float(b[1]), float(b[2]), float(b[3])
    return np.array(
        [
            aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz,
        ],
        dtype=np.float64,
    )


def _qinv(q: np.ndarray) -> np.ndarray:
    return np.array([-q[0], -q[1], -q[2], q[3]], dtype=np.float64)


def _qnorm(q: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(q))
    return q / n if n > 1e-9 else np.array([0.0, 0.0, 0.0, 1.0], dtype=np.float64)


def _qerr_vec_rad(q_est: np.ndarray, q_true: np.ndarray) -> np.ndarray:
    """Small-angle 3D body rotation error vector (rad) between q_est and q_true."""
    dq = _qmul(_qinv(q_true), q_est)
    if dq[3] < 0.0:
        dq = -dq
    sin_half = float(np.linalg.norm(dq[:3]))
    if sin_half < 1e-9:
        return 2.0 * dq[:3]
    angle = 2.0 * math.atan2(sin_half, float(dq[3]))
    return (angle / sin_half) * dq[:3]


def _cov6_to_mat3(c: list[float]) -> np.ndarray:
    return np.array(
        [
            [c[0], c[1], c[2]],
            [c[1], c[3], c[4]],
            [c[2], c[4], c[5]],
        ],
        dtype=np.float64,
    )


def eval_uzh_fpv_sequence(
    seq_id: str,
    stall_specs: list[tuple[float, float]],
    *,
    max_duration_s: float = 16.0,
    record_trace: bool = False,
) -> dict[str, Any]:
    """Replay real UZH-FPV IMU through compiled Rust `step_mekf` under injected Orin stalls."""
    seq_dir = REPO_ROOT / "uzh_fpv" / seq_id
    imu = np.loadtxt(seq_dir / "imu.txt", comments="#")
    gt = np.loadtxt(seq_dir / "groundtruth.txt", comments="#")

    t_start = max(float(imu[0, 1]), float(gt[0, 0]))
    t_end = min(float(imu[-1, 1]), float(gt[-1, 0]), t_start + max_duration_s)
    im = imu[(imu[:, 1] >= t_start) & (imu[:, 1] <= t_end)]
    if len(im) < 500:
        raise RuntimeError(f"Insufficient UZH-FPV overlap samples for {seq_id}")

    # Median IMU dt (~0.002 s = 500 Hz Snapdragon IMU)
    dts = np.diff(im[:, 1])
    nom_dt = float(np.median(dts[(dts > 1e-4) & (dts < 0.05)]))

    # Align initial Leica quaternion to MEKF frame: q_align = q_gt(t0) * inv(q_mekf(t0))
    gi0 = int(np.searchsorted(gt[:, 0], im[0, 1]))
    q_gt0 = _qnorm(gt[min(gi0, len(gt) - 1), 4:8])

    kernel = RustAlephKernel(sample_hz=1.0 / nom_dt, arl_b=150.0, mekf_dt_s=nom_dt)
    q_align: np.ndarray | None = None
    buffered: list[tuple[int, np.ndarray, np.ndarray]] = []
    err_degs: list[float] = []
    stall_err_degs: list[float] = []
    nees_vals: list[float] = []
    trace: list[dict[str, Any]] = []
    max_aoi_ms = 0.0
    total_preint = 0

    def is_stalled(rel_t: float) -> bool:
        return any(s0 <= rel_t < s0 + dur_ms * 1e-3 for s0, dur_ms in stall_specs)

    try:
        for k in range(len(im)):
            t_abs = float(im[k, 1])
            rel_t = t_abs - t_start
            cap_us = int(rel_t * 1e6)
            gyro = im[k, 2:5]
            accel = im[k, 5:8]

            if is_stalled(rel_t):
                buffered.append((cap_us, gyro, accel))
                continue

            rx_us = cap_us
            # On wake: feed all buffered frames as skipped pre-integration frames, then live frame
            if buffered:
                for b_cap, b_g, b_a in buffered:
                    m_sk = kernel.step_mekf(
                        capture_us=b_cap,
                        rx_us=rx_us,
                        gyro=(float(b_g[0]), float(b_g[1]), float(b_g[2])),
                        accel=(float(b_a[0]), float(b_a[1]), float(b_a[2])),
                        mag=None,
                        is_skipped=True,
                    )
                    if m_sk.aoi_ms > max_aoi_ms:
                        max_aoi_ms = float(m_sk.aoi_ms)
                    total_preint = max(total_preint, int(m_sk.preint_count))
                buffered.clear()

            m_out = kernel.step_mekf(
                capture_us=cap_us,
                rx_us=rx_us,
                gyro=(float(gyro[0]), float(gyro[1]), float(gyro[2])),
                accel=(float(accel[0]), float(accel[1]), float(accel[2])),
                mag=None,
                is_skipped=False,
            )
            q_est_local = _qnorm(np.array([m_out.q_hat[i] for i in range(4)], dtype=np.float64))
            if q_align is None:
                q_align = _qmul(q_gt0, _qinv(q_est_local))
            q_est_world = _qnorm(_qmul(q_align, q_est_local))

            if m_out.aoi_ms > max_aoi_ms:
                max_aoi_ms = float(m_out.aoi_ms)

            if k % 5 == 0:
                gi = min(len(gt) - 1, int(np.searchsorted(gt[:, 0], t_abs)))
                q_gt = _qnorm(gt[gi, 4:8])
                e_vec = _qerr_vec_rad(q_est_world, q_gt)
                e_deg = math.degrees(float(np.linalg.norm(e_vec)))
                err_degs.append(e_deg)

                # Track post-stall window accuracy (within 1.5 s after any stall wake)
                in_post_stall = any(s0 <= rel_t <= s0 + dur_ms * 1e-3 + 1.5 for s0, dur_ms in stall_specs)
                if in_post_stall:
                    stall_err_degs.append(e_deg)

                cov6 = [float(m_out.cov_packed6[i]) for i in range(6)]
                p_mat = _cov6_to_mat3(cov6)
                try:
                    p_inv = np.linalg.inv(p_mat)
                    nees = float(e_vec @ p_inv @ e_vec)
                    if math.isfinite(nees):
                        nees_vals.append(min(500.0, max(0.0, nees)))
                except np.linalg.LinAlgError:
                    nees_vals.append(500.0)

                if record_trace and len(trace) < 800 and k % 10 == 0:
                    gt_pos = gt[gi, 1:4]
                    trace.append(
                        {
                            "t_s": round(rel_t, 4),
                            "gt_pos": [round(float(gt_pos[i]), 4) for i in range(3)],
                            "gt_quat": [round(float(q_gt[i]), 5) for i in range(4)],
                            "est_quat": [round(float(q_est_world[i]), 5) for i in range(4)],
                            "att_err_deg": round(e_deg, 3),
                            "cov6": [round(x, 6) for x in cov6],
                            "aoi_ms": round(float(m_out.aoi_ms), 3),
                        }
                    )
    finally:
        kernel.close()

    rmse_deg = float(np.sqrt(np.mean(np.square(err_degs)))) if err_degs else 180.0
    max_err_deg = float(np.max(err_degs)) if err_degs else 180.0
    post_stall_rmse = float(np.sqrt(np.mean(np.square(stall_err_degs)))) if stall_err_degs else rmse_deg
    mean_nees = float(np.mean(nees_vals)) if nees_vals else 500.0

    # Bounded utility u in [0, 1]: low RMSE + well-calibrated covariance (NEES near 3.0, penalize overconfidence)
    acc_score = max(0.0, min(1.0, (25.0 - rmse_deg) / 22.0))
    stall_score = max(0.0, min(1.0, (30.0 - post_stall_rmse) / 27.0))
    # Log-distance from ideal NEES=3.0
    nees_err = abs(math.log(max(0.1, mean_nees) / 3.0))
    cal_score = max(0.0, min(1.0, 1.0 - nees_err / 4.5))
    utility = 0.45 * acc_score + 0.35 * stall_score + 0.20 * cal_score

    out: dict[str, Any] = {
        "provenance": "uzh_fpv_leica_ground_truth_measured",
        "seq_id": seq_id,
        "stalls": [{"start_s": s, "duration_ms": d} for s, d in stall_specs],
        "samples_replayed": int(len(im)),
        "rmse_deg": round(rmse_deg, 3),
        "post_stall_rmse_deg": round(post_stall_rmse, 3),
        "max_err_deg": round(max_err_deg, 3),
        "mean_nees": round(mean_nees, 3),
        "max_aoi_ms": round(max_aoi_ms, 2),
        "passed": rmse_deg < 8.0 and post_stall_rmse < 10.0 and mean_nees < 25.0,
        "utility": round(utility, 6),
    }
    if record_trace:
        out["trace"] = trace
    return out


def verify_live_elodin_db_roundtrip() -> dict[str, Any]:
    """Run live unmodified `elodin-db v0.22.0` Server + Client TCP round-trip writing evolved MEKF telemetry."""
    helper = r'''
import json, math, socket, tempfile, time
from pathlib import Path
import numpy as np
import elodin.db as edb
import sys
sys.path.insert(0, str(Path.cwd()))
from tcb.ffi_client import RustAlephKernel

with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]

with tempfile.TemporaryDirectory() as tmp:
    db_path = Path(tmp) / "mekf_live_db"
    with edb.Server.start(db_path, addr=f"127.0.0.1:{port}"):
        client = edb.Client.connect(f"127.0.0.1:{port}")
        w = client.table_writer(
            {
                "aleph.q_hat": edb.f64[4].labeled("qx", "qy", "qz", "qw"),
                "aleph.cov6": edb.f64[6].labeled("p00", "p10", "p20", "p11", "p21", "p22"),
                "aleph.aoi_ms": edb.f64,
            }
        )
        k = RustAlephKernel(sample_hz=770.0, arl_b=120.0, mekf_dt_s=1.0/770.0)
        rows = 0
        base_us = 1_700_000_000_000_000
        for tick in range(500):
            cap_us = tick * 1298
            is_skip = 150 <= tick < 320
            rx_us = (320 * 1298) if is_skip else cap_us
            m = k.step_mekf(
                capture_us=cap_us, rx_us=rx_us,
                gyro=(0.8 * math.sin(tick * 0.01), 0.5 * math.cos(tick * 0.01), 0.3),
                accel=(0.0, 0.0, 9.81), mag=None, is_skipped=is_skip,
            )
            if not is_skip:
                w.write(
                    timestamp_us=base_us + int(rx_us),
                    values={
                        "aleph.q_hat": [float(m.q_hat[i]) for i in range(4)],
                        "aleph.cov6": [float(m.cov_packed6[i]) for i in range(6)],
                        "aleph.aoi_ms": float(m.aoi_ms),
                    },
                )
                rows += 1
        k.close()
        w.close()
        ts, _ = client.time_series("aleph.aoi_ms", base_us, base_us + 5_000_000)
        print(json.dumps({
            "elodin_db_tcp_verified": True,
            "rows_written": rows,
            "rows_read_back": int(len(ts)),
            "port": port,
        }))
'''
    res = subprocess.run([str(ELODIN_PYTHON), "-c", helper], cwd=REPO_ROOT, text=True, capture_output=True, timeout=30)
    if res.returncode != 0:
        return {"elodin_db_tcp_verified": False, "error": res.stderr[-400:]}
    return json.loads(res.stdout.strip().splitlines()[-1])


def evaluate_mekf_split(split: str = "dev", *, record_trace: bool = False) -> dict[str, Any]:
    """Evaluate compiled Rust MEKF across UZH-FPV stall regimes + live elodin-db roundtrip."""
    if split == "dev":
        cases = [
            ("uzh_fwd5_stall_200ms_early", "uzh_indoor_forward_5", [(2.2, 200.0), (7.5, 220.0)]),
            ("uzh_fwd5_stall_250ms", "uzh_indoor_forward_5", [(4.0, 250.0), (9.0, 250.0)]),
            ("uzh_fwd5_stall_350ms_turn", "uzh_indoor_forward_5", [(5.2, 350.0), (11.2, 300.0)]),
            ("uzh_fwd5_stall_450ms", "uzh_indoor_forward_5", [(3.5, 450.0), (8.5, 400.0)]),
            ("uzh_fwd5_stall_520ms_peak", "uzh_indoor_forward_5", [(6.0, 520.0), (12.0, 320.0)]),
            ("uzh_fwd5_triple_burst", "uzh_indoor_forward_5", [(3.0, 300.0), (6.0, 300.0), (10.0, 350.0)]),
            ("uzh_fwd5_quad_jitter", "uzh_indoor_forward_5", [(2.5, 180.0), (5.5, 220.0), (8.8, 240.0), (12.5, 260.0)]),
            ("uzh_fwd5_back_to_back", "uzh_indoor_forward_5", [(4.2, 380.0), (5.4, 340.0), (10.5, 280.0)]),
            ("uzh_fwd5_late_heavy", "uzh_indoor_forward_5", [(7.8, 480.0), (13.0, 420.0)]),
            ("uzh_fwd5_high_g_sweep", "uzh_indoor_forward_5", [(3.2, 280.0), (7.0, 380.0), (11.8, 300.0)]),
            ("uzh_fwd5_double_500ms", "uzh_indoor_forward_5", [(3.8, 500.0), (9.8, 460.0)]),
            ("uzh_fwd5_dense_micro", "uzh_indoor_forward_5", [(2.0, 150.0), (4.5, 180.0), (7.2, 200.0), (9.6, 220.0), (12.8, 250.0)]),
        ]
    elif split == "sealed":
        cases = [
            ("uzh_45_2_stall_250ms", "uzh_indoor_45_2", [(3.0, 250.0), (9.0, 250.0)]),
            ("uzh_45_2_stall_300ms", "uzh_indoor_45_2", [(5.0, 300.0), (11.0, 300.0)]),
            ("uzh_45_2_stall_450ms", "uzh_indoor_45_2", [(4.0, 450.0), (10.0, 400.0)]),
            ("uzh_45_2_stall_520ms", "uzh_indoor_45_2", [(6.0, 520.0), (12.2, 380.0)]),
            ("uzh_45_2_triple_burst", "uzh_indoor_45_2", [(2.8, 280.0), (6.5, 320.0), (11.5, 340.0)]),
            ("uzh_45_2_back_to_back", "uzh_indoor_45_2", [(4.5, 360.0), (5.8, 320.0), (10.8, 300.0)]),
        ]
    else:
        raise ValueError(f"Unknown split {split!r}")

    results: list[dict[str, Any]] = []
    traces: dict[str, Any] = {}
    for cid, seq_id, stalls in cases:
        r = eval_uzh_fpv_sequence(seq_id, stalls, record_trace=record_trace)
        r["case_id"] = cid
        if record_trace:
            traces[cid] = r.pop("trace", [])
        results.append(r)

    db_rt = verify_live_elodin_db_roundtrip()
    mean_u = sum(float(r["utility"]) for r in results) / max(1, len(results))
    mean_rmse = sum(float(r["rmse_deg"]) for r in results) / max(1, len(results))
    mean_nees = sum(float(r["mean_nees"]) for r in results) / max(1, len(results))
    out: dict[str, Any] = {
        "provenance": f"uzh_fpv_leica_{split}_and_elodin_db_measured",
        "split": split,
        "cases_evaluated": len(results),
        "mean_rmse_deg": round(mean_rmse, 3),
        "mean_nees": round(mean_nees, 3),
        "mean_utility": round(mean_u, 6),
        "per_case_utilities": {r["case_id"]: r["utility"] for r in results},
        "elodin_db_roundtrip": db_rt,
        "cases": results,
    }
    if record_trace:
        out["traces"] = traces
    return out


if __name__ == "__main__":
    sp = sys.argv[1] if len(sys.argv) > 1 else "dev"
    res = evaluate_mekf_split(sp)
    print(json.dumps(res, indent=2))
