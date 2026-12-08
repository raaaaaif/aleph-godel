"""Archive-backed, physics-grounded diagnostics for the meta-improver."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

META_DIAGNOSE_VERSION = "meta_v2_archive_trace_forensics"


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
                if isinstance(value, dict):
                    receipts.append(value)
                elif isinstance(value, list):
                    receipts.extend(item for item in value if isinstance(item, dict))
            except json.JSONDecodeError:
                continue
        else:
            for line in text.splitlines():
                if not line.strip():
                    continue
                try:
                    value = json.loads(line)
                    if isinstance(value, dict):
                        receipts.append(value)
                except json.JSONDecodeError:
                    continue
    return receipts


def _values(sources: list[dict[str, Any]], aliases: set[str]) -> list[Any]:
    found = []
    for source in sources:
        for key, value, _ in _walk(source):
            if key.lower() in aliases and value is not None:
                found.append(value)
    return found


def _show(value: Any) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


def _field(record: dict[str, Any], *aliases: str) -> Any:
    fields = {str(key).lower(): value for key, value in record.items()}
    for alias in aliases:
        value = fields.get(alias.lower())
        if value is not None:
            return value
    return None


def _records(sources: list[dict[str, Any]], domain: str) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for source in sources:
        for _, value, path in _walk(source):
            if not isinstance(value, dict) or value.get("id") is None:
                continue
            keys = {str(key).lower() for key in value}
            if domain == "bbl":
                relevant = (
                    "bbl" in path
                    or "blackbox" in path
                    or bool(keys & {
                        "expected", "expected_kind", "abrupt_eof",
                        "abrupt_armed_eof", "max_sr", "max_sr_wealth",
                    })
                )
            else:
                relevant = (
                    "sitl" in path
                    or "corridor" in path
                    or bool(keys & {
                        "max_abs_y_m", "wall_breach", "max_plant",
                        "max_plant_score", "corridor_margin_m",
                    })
                )
            if not relevant:
                continue
            failed = _field(value, "failed", "passed", "success")
            if failed is False or failed is None and (
                _field(value, "passed") is True or _field(value, "success") is True
            ):
                continue
            identity = str(value["id"])
            merged.setdefault(identity, {}).update(
                {key: item for key, item in value.items()
                 if item is not None and key not in merged.get(identity, {})}
            )
    return list(merged.values())


def _metric(sources: list[dict[str, Any]], *aliases: str) -> Any:
    values = _values(sources, {alias.lower() for alias in aliases})
    return values[0] if values else None


def _worst_numeric(values: list[Any], *, highest: bool) -> Any:
    numbers = []
    for value in values:
        try:
            numbers.append(float(value))
        except (TypeError, ValueError):
            pass
    if not numbers:
        return None
    return max(numbers) if highest else min(numbers)


def build_diagnostic_brief(
    parent_receipt: dict[str, Any],
    archive_dir: Path,
    recent_failures: list[dict[str, Any]],
) -> str:
    """Report archived failure evidence and actionable domain-specific fixes."""
    sources = [parent_receipt, *_peer_receipts(archive_dir)]
    lines = [f"Diagnostic version: {META_DIAGNOSE_VERSION}", "BBL failed flights:"]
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
        "  Fix: heartbeat_gap_ms >= 100.0 must trigger a silence watchdog and "
        "RootCause::HeartbeatSilence. For bf_issue13819 and bf_motor0_loss45, "
        "speed WARP warmup and require sustained motor-saturation/asymmetry "
        "plant residual; keep nominal FPR == 0.0%."
    )

    rmse = _metric(sources, "mean_rmse_deg", "mekf_mean_rmse_deg")
    nees = _metric(sources, "mean_nees", "mekf_mean_nees")
    post_stall = _worst_numeric(
        _values(sources, {"post_stall_rmse_deg", "worst_post_stall_rmse_deg"}),
        highest=True,
    )
    lines.append(
        "MEKF (UZH-FPV Leica): "
        f"mean_rmse_deg={_show(rmse)}, mean_nees={_show(nees)}, "
        f"worst_post_stall_rmse_deg={_show(post_stall)}"
    )
    lines.append(
        "  Fix: on is_skipped_preint, perform true SO(3) gyro pre-integration "
        "using actual capture_us delta dt; scale Q(dt) process noise "
        "proportionally to dt. Adaptively inflate accelerometer R_acc when "
        "|anorm - 9.81| is large: high-G racing acceleration corrupts gravity "
        "direction. Apply gentle gyro-bias b_hat correction with calibrated "
        "covariance; target RMSE < 4 deg and NEES 1..10."
    )

    sitl = _records(sources, "sitl")
    corridor = _metric(sources, "worst_corridor_margin_m")
    if corridor is None:
        corridor = _worst_numeric(
            [_field(record, "corridor_margin_m") for record in sitl],
            highest=False,
        )
    lines.append(f"SITL: worst_corridor_margin_m={_show(corridor)}")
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
        "  Fix: use wall-distance CBF lateral restoring feedback from "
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
