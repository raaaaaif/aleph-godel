"""Archive-backed, physics-grounded diagnostics for the meta-improver."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

META_DIAGNOSE_VERSION = "meta_v6_archive_trace_forensics"


def _walk(value: Any, path: str = ""):
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}".lower()
            yield key, child, child_path
            yield from _walk(child, child_path)
    elif isinstance(value, list):
        for child in value:
            yield from _walk(child, path)


def _peer_receipts(archive_dir: Path) -> list[dict[str, Any]]:
    receipts: list[dict[str, Any]] = []
    try:
        files = sorted(archive_dir.rglob("*.json")) + sorted(
            archive_dir.rglob("*.jsonl")
        )
    except OSError:
        return receipts

    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        if path.suffix == ".json":
            try:
                value = json.loads(text)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                receipts.append(value)
            elif isinstance(value, list):
                receipts.extend(item for item in value if isinstance(item, dict))
        else:
            for line in text.splitlines():
                if not line.strip():
                    continue
                try:
                    value = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(value, dict):
                    receipts.append(value)
    return receipts


def _field(record: dict[str, Any], *aliases: str) -> Any:
    fields = {str(key).lower(): value for key, value in record.items()}
    for alias in aliases:
        value = fields.get(alias.lower())
        if value is not None:
            return value
    return None


def _records(sources: list[dict[str, Any]], domain: str) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    bbl_keys = {
        "expected", "expected_kind", "abrupt_eof", "abrupt_armed_eof",
        "max_sr", "max_sr_wealth", "mean_nominal_fpr_pct", "max_plant_score",
    }
    sitl_keys = {
        "max_abs_y_m", "wall_breach", "max_plant", "max_plant_score",
        "corridor_margin_m", "worst_corridor_margin_m",
    }
    for source in sources:
        for _, value, path in _walk(source):
            if not isinstance(value, dict) or _field(value, "id") is None:
                continue
            keys = {str(key).lower() for key in value}
            if domain == "bbl":
                relevant = "bbl" in path or bool(keys & bbl_keys)
            else:
                relevant = "sitl" in path or "corridor" in path or bool(keys & sitl_keys)
            if not relevant:
                continue
            if (
                _field(value, "failed") is False
                or _field(value, "passed") is True
                or _field(value, "success") is True
            ):
                continue
            identity = str(_field(value, "id"))
            target = merged.setdefault(identity, {})
            for key, item in value.items():
                if item is not None:
                    target.setdefault(key, item)
    return list(merged.values())


def _values(sources: list[dict[str, Any]], aliases: set[str]) -> list[Any]:
    return [
        value
        for source in sources
        for key, value, _ in _walk(source)
        if str(key).lower() in aliases and value is not None
    ]


def _metric(sources: list[dict[str, Any]], *aliases: str) -> Any:
    values = _values(sources, {alias.lower() for alias in aliases})
    return values[0] if values else None


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _worst(values: list[Any], highest: bool) -> Any:
    numbers = [number for value in values if (number := _number(value)) is not None]
    if not numbers:
        return None
    return max(numbers) if highest else min(numbers)


def _show(value: Any) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


def build_diagnostic_brief(
    parent_receipt: dict[str, Any],
    archive_dir: Path,
    recent_failures: list[dict[str, Any]],
) -> str:
    """Report archived evidence and precise, actionable physics diagnostics."""
    sources = [parent_receipt, *_peer_receipts(archive_dir), *recent_failures]
    lines = [f"Diagnostic version: {META_DIAGNOSE_VERSION}", "BBL trace evidence:"]
    bbl = _records(sources, "bbl")
    if not bbl:
        lines.append("  none found in parent or peer receipts")
    for record in bbl:
        fpr = _field(record, "mean_nominal_fpr_pct")
        if fpr is None:
            fpr = _metric(sources, "mean_nominal_fpr_pct")
        lines.append(
            "  "
            f"id={_show(_field(record, 'id'))}, "
            f"expected_kind={_show(_field(record, 'expected_kind', 'expected'))}, "
            f"dominant_cause={_show(_field(record, 'dominant_cause', 'cause'))}, "
            f"abrupt_armed_eof={_show(_field(record, 'abrupt_armed_eof', 'abrupt_eof'))}, "
            f"max_sr_wealth={_show(_field(record, 'max_sr_wealth', 'max_sr'))}, "
            f"max_plant_score={_show(_field(record, 'max_plant_score', 'max_plant'))}, "
            f"mean_nominal_fpr_pct={_show(fpr)}"
        )
    lines.append(
        "  Fix: preserve gen_000 timing_score, phase_score, Shiryaev-Roberts "
        "behavior, and WARP gates m_avg > 0.16 and warp_active_n < 600 exactly. "
        "Do not add an extreme_motors branch. After WARP warmup, use the raw "
        "warp_plant_trip = self.warp_active_n >= 600 && plant_score >= 2.85. "
        "Keep hover asymmetry: m_avg > 0.10, m_max > 1.42*m_avg, "
        "m_max-m_min > 0.09, excit < 1.2, sustained on the same peak_idx for "
        "at least 450_000 us. Add plant_latched: bool, initialized false; set "
        "it and alarm_active when warp_plant_trip or asym_trip fires. Compute "
        "combined = timing_score + phase_score + raw plant_score before any "
        "synthetic boost, and feed only that raw combined score to SR. A "
        "plant verdict may report plant_score.max(3.5), but never feed synthetic "
        "3.5 into SR. Clear plant_latched only when the alarm clears after "
        "clean_streak >= 20. While alarmed, attribute heartbeat_silence first "
        "(s.capture_time_us.is_none() && s.heartbeat_gap_ms >= 180.0) as "
        "HeartbeatSilence; next, a plant latch is CompoundFault when "
        "timing_score >= 0.75 || aoi_ms >= 25.0 || phase_score >= 0.75, "
        "otherwise ActuatorPlantFault; then use standard SR attribution. "
        "This targets 0.0% nominal FPR with clean ActuatorPlantFault attribution."
    )

    rmse = _metric(sources, "mean_rmse_deg", "mekf_mean_rmse_deg")
    nees = _metric(sources, "mean_nees", "mekf_mean_nees")
    post_stall = _worst(
        _values(sources, {"post_stall_rmse_deg", "worst_post_stall_rmse_deg"}),
        highest=True,
    )
    lines.append(
        "MEKF: "
        f"mean_rmse_deg={_show(rmse)}, mean_nees={_show(nees)}, "
        f"worst_post_stall_rmse_deg={_show(post_stall)}"
    )
    lines.append(
        "  Fix: propagate every live and skipped frame on SO(3) with "
        "capture-time dt=clamp_f32((capture_us-prev_capture_us)*1e-6, "
        "1e-4, 0.05). Keep p_diag=[0.00012; 3] and propagate each axis by "
        "(0.0026*0.0026)*dt, clamped to [1e-6, 0.5]. On non-skipped frames use "
        "r_acc=8.0+80.0*(anorm-9.81)^2+20.0*gyro_norm^2; ignore mag_body. "
        "Retain this calibration, targeting the established 1.264 deg RMSE "
        "and NEES 2.791."
    )

    sitl = _records(sources, "sitl")
    corridor = _metric(sources, "worst_corridor_margin_m")
    if corridor is None:
        corridor = _worst(
            [_field(record, "corridor_margin_m") for record in sitl],
            highest=False,
        )
    lines.append(f"SITL: worst_corridor_margin_m={_show(corridor)}")
    lines.append("  Archived runs:")
    if not sitl:
        lines.append("    none found in parent or peer receipts")
    for record in sitl:
        lines.append(
            "    "
            f"id={_show(_field(record, 'id'))}, "
            f"max_abs_y_m={_show(_field(record, 'max_abs_y_m'))}, "
            f"wall_breach={_show(_field(record, 'wall_breach'))}, "
            f"max_plant_score={_show(_field(record, 'max_plant_score', 'max_plant'))}, "
            f"dominant_cause={_show(_field(record, 'dominant_cause', 'cause'))}"
        )
    lines.append(
        "  Fix: preserve engaged wall-CBF recovery. If !inp.engage, return "
        "the exact nominal_accel_xy. When engaged, discard stale "
        "nominal_accel_xy[1] and center from live y=inp.pos_err_xy[1] and "
        "vy=inp.vel_xy[1]. Activate the wall boost at 0.45*wall_width using "
        "the live wall direction and bounded CBF response; compute "
        "ay=-11.0*y-6.5*vy-wall_boost. Near walls use "
        "ax=-3.0*vx.max(0.0), with commands bounded by the tilt limit."
    )
    if recent_failures:
        last = recent_failures[-1]
        lines.append(
            "Recent rejected attempt: "
            f"{_show(last.get('candidate_id'))} — "
            f"{_show(last.get('reason', 'rejected'))}"
        )
    return "\n".join(lines)
