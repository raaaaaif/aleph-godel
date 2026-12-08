"""Archive-backed failure diagnostics for the meta-improver."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

META_DIAGNOSE_VERSION = "v1_archive_trace_forensics"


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
    receipts = []
    try:
        files = sorted(archive_dir.rglob("*.json")) + sorted(
            archive_dir.rglob("*.jsonl")
        )
    except OSError:
        return receipts
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
            values = [json.loads(line) for line in text.splitlines() if line.strip()]
            for value in values:
                if isinstance(value, dict):
                    receipts.append(value)
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
    return receipts


def _values(sources: list[dict[str, Any]], aliases: set[str]) -> list[Any]:
    found = []
    for source in sources:
        for key, value, _ in _walk(source):
            if key.lower() in aliases and value is not None:
                found.append(value)
    return found


def _first(sources: list[dict[str, Any]], *aliases: str) -> Any:
    values = _values(sources, {alias.lower() for alias in aliases})
    return values[0] if values else None


def _show(value: Any) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


def _records(sources: list[dict[str, Any]], domain: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for source in sources:
        for _, value, path in _walk(source):
            if not isinstance(value, dict) or value.get("id") is None:
                continue
            keys = {str(key).lower() for key in value}
            is_bbl = (
                "bbl" in path or "blackbox" in path
                or bool(keys & {"expected", "expected_kind", "abrupt_eof",
                                "abrupt_armed_eof", "max_sr", "max_sr_wealth"})
            )
            is_sitl = (
                "sitl" in path or "corridor" in path
                or bool(keys & {"max_abs_y_m", "wall_breach", "max_plant",
                                "max_plant_score", "corridor_margin_m"})
            )
            if (domain == "bbl" and not is_bbl) or (domain == "sitl" and not is_sitl):
                continue
            identity = (domain, str(value["id"]))
            if identity in seen:
                continue
            seen.add(identity)
            records.append(value)
    return records


def _field(record: dict[str, Any], *aliases: str) -> Any:
    for alias in aliases:
        if alias in record and record[alias] is not None:
            return record[alias]
    return None


def _metric(sources: list[dict[str, Any]], *aliases: str) -> str:
    return _show(_first(sources, *aliases))


def build_diagnostic_brief(
    parent_receipt: dict[str, Any],
    archive_dir: Path,
    recent_failures: list[dict[str, Any]],
) -> str:
    """Report raw failure evidence and actionable, domain-specific fixes."""
    sources = [parent_receipt, *_peer_receipts(archive_dir)]
    lines = [f"Diagnostic version: {META_DIAGNOSE_VERSION}"]

    lines.append("BBL failed flights:")
    bbl = _records(sources, "bbl")
    if not bbl:
        lines.append("  none found in parent or peer receipts")
    for record in bbl:
        lines.append(
            "  "
            f"id={_show(_field(record, 'id'))}, "
            f"expected_kind={_show(_field(record, 'expected_kind', 'expected'))}, "
            f"dominant_cause={_show(_field(record, 'dominant_cause', 'cause'))}, "
            f"abrupt_armed_eof={_show(_field(record, 'abrupt_armed_eof', 'abrupt_eof'))}, "
            f"max_sr_wealth={_show(_field(record, 'max_sr_wealth', 'max_sr'))}, "
            f"mean_nominal_fpr_pct={_show(_field(record, 'mean_nominal_fpr_pct'))}"
        )
    lines.append(
        "  Fix: heartbeat silence watchdog at heartbeat_gap_ms >= 100.0 must "
        "raise RootCause::HeartbeatSilence. For bf_issue13819 and "
        "bf_motor0_loss45, detect motor saturation/asymmetry and fast WARP "
        "plant evidence; preserve 0.0% nominal FPR."
    )

    lines.append(
        "MEKF (UZH-FPV Leica): "
        f"mean_rmse_deg={_metric(sources, 'mean_rmse_deg', 'mekf_mean_rmse_deg')}, "
        f"mean_nees={_metric(sources, 'mean_nees', 'mekf_mean_nees')}"
    )
    post_stall = _values(
        sources, {"post_stall_rmse_deg", "worst_post_stall_rmse_deg"}
    )
    numeric_stall = []
    for value in post_stall:
        try:
            numeric_stall.append(float(value))
        except (TypeError, ValueError):
            pass
    worst_stall = max(numeric_stall) if numeric_stall else (
        post_stall[0] if post_stall else None
    )
    lines.append(f"  worst_post_stall_rmse_deg={_show(worst_stall)}")
    lines.append(
        "  Fix: on is_skipped_preint, perform true SO(3) gyro pre-integration "
        "using the actual capture_us delta dt; scale Q(dt) process noise "
        "proportionally to dt. Adaptively inflate accelerometer R_acc when "
        "|anorm - 9.81| is large because high-G racing acceleration corrupts "
        "gravity direction. Apply gentle gyro-bias b_hat correction with "
        "calibrated covariance; target RMSE < 4 deg and NEES 1..10."
    )

    lines.append(
        "SITL: worst_corridor_margin_m="
        f"{_metric(sources, 'worst_corridor_margin_m', 'corridor_margin_m')}"
    )
    sitl = _records(sources, "sitl")
    lines.append("  Exact failing runs:")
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
        "  Fix: add wall-distance CBF lateral restoring feedback from "
        "inp.pos_err_xy[1] and inp.corridor_half_width_m, stronger velocity "
        "damping plus stall-age lead, and forward braking near walls. ALWAYS "
        "return unmodified inp.nominal_accel_xy when !inp.engage."
    )

    if recent_failures:
        last = recent_failures[-1]
        lines.append(
            "Recent rejected attempt: "
            f"{_show(last.get('candidate_id'))} — "
            f"{_show(last.get('reason', 'rejected'))}"
        )
    return "\n".join(lines)
