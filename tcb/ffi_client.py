"""Python ctypes client wrapping compiled Rust `target/release/libaleph_ffi.dylib`."""

from __future__ import annotations

import ctypes
import hashlib
import shutil
from pathlib import Path

from tcb.config import REPO_ROOT

_LOADED_LIBS: dict[str, ctypes.CDLL] = {}


class FfiGuardOut(ctypes.Structure):
    _fields_ = [
        ("aoi_ms", ctypes.c_float),
        ("sr_wealth", ctypes.c_float),
        ("timing_score", ctypes.c_float),
        ("phase_score", ctypes.c_float),
        ("plant_score", ctypes.c_float),
        ("combined_score", ctypes.c_float),
        ("clock_skew_ppm", ctypes.c_float),
        ("root_cause", ctypes.c_uint8),
        ("alarm", ctypes.c_uint8),
    ]


class FfiMekfOut(ctypes.Structure):
    _fields_ = [
        ("q_hat", ctypes.c_float * 4),
        ("b_hat", ctypes.c_float * 3),
        ("cov_packed6", ctypes.c_float * 6),
        ("aoi_ms", ctypes.c_float),
        ("preint_count", ctypes.c_uint32),
    ]


class FfiRecoveryOut(ctypes.Structure):
    _fields_ = [
        ("engaged", ctypes.c_uint8),
        ("ax", ctypes.c_float),
        ("ay", ctypes.c_float),
        ("lift_margin", ctypes.c_float),
        ("barrier_value", ctypes.c_float),
    ]


def _load_lib() -> ctypes.CDLL:
    dylib = REPO_ROOT / "target/release/libaleph_ffi.dylib"
    if not dylib.exists():
        dylib = REPO_ROOT / "target/release/libaleph_ffi.so"
    if not dylib.exists():
        raise FileNotFoundError(f"Missing compiled Rust FFI library at {dylib}")
    digest = hashlib.sha256(dylib.read_bytes()).hexdigest()[:16]
    if digest in _LOADED_LIBS:
        return _LOADED_LIBS[digest]
    cache_dir = REPO_ROOT / "target/release/.ffi_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    unique_path = cache_dir / f"libaleph_ffi_{digest}{dylib.suffix}"
    if not unique_path.exists():
        shutil.copy2(dylib, unique_path)
    lib = ctypes.CDLL(str(unique_path))
    lib.aleph_kernel_new.argtypes = [ctypes.c_float, ctypes.c_float, ctypes.c_float]
    lib.aleph_kernel_new.restype = ctypes.c_void_p
    lib.aleph_kernel_free.argtypes = [ctypes.c_void_p]
    lib.aleph_kernel_free.restype = None

    lib.aleph_kernel_step_guard.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint64,
        ctypes.c_uint8,
        ctypes.c_uint64,
        ctypes.c_float, ctypes.c_float, ctypes.c_float,
        ctypes.c_float, ctypes.c_float, ctypes.c_float,
        ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float,
        ctypes.c_uint8,
        ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float,
        ctypes.c_float, ctypes.c_float,
        ctypes.POINTER(FfiGuardOut),
    ]
    lib.aleph_kernel_step_guard.restype = None

    lib.aleph_kernel_step_mekf.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint64, ctypes.c_uint64,
        ctypes.c_float, ctypes.c_float, ctypes.c_float,
        ctypes.c_float, ctypes.c_float, ctypes.c_float,
        ctypes.c_uint8,
        ctypes.c_float, ctypes.c_float, ctypes.c_float,
        ctypes.c_uint8,
        ctypes.POINTER(FfiMekfOut),
    ]
    lib.aleph_kernel_step_mekf.restype = None

    lib.aleph_kernel_step_recovery.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint8, ctypes.c_uint8,
        ctypes.c_float, ctypes.c_float, ctypes.c_float,
        ctypes.c_float, ctypes.c_float,
        ctypes.c_float, ctypes.c_float,
        ctypes.c_float, ctypes.c_float,
        ctypes.c_float, ctypes.c_float, ctypes.c_float,
        ctypes.POINTER(FfiRecoveryOut),
    ]
    lib.aleph_kernel_step_recovery.restype = None

    lib.aleph_kernel_selftest_hash.restype = ctypes.c_uint64
    lib.aleph_kernel_struct_bytes.restype = ctypes.c_uint32
    _LOADED_LIBS[digest] = lib
    return lib


class RustAlephKernel:
    """Managed handle to compiled `#![no_std]` Rust `TcbWrappedKernel`."""

    def __init__(self, *, sample_hz: float = 100.0, arl_b: float = 120.0, mekf_dt_s: float = 1.0 / 770.0) -> None:
        self._lib = _load_lib()
        self._ptr = self._lib.aleph_kernel_new(float(sample_hz), float(arl_b), float(mekf_dt_s))
        if not self._ptr:
            raise RuntimeError("aleph_kernel_new returned null pointer")

    def close(self) -> None:
        if getattr(self, "_ptr", None):
            self._lib.aleph_kernel_free(self._ptr)
            self._ptr = None

    def __del__(self) -> None:
        self.close()

    def step_guard(
        self,
        *,
        time_us: int,
        capture_us: int | None,
        gyro: tuple[float, float, float],
        setpoint: tuple[float, float, float],
        motors: tuple[float, float, float, float],
        outer_cmd: tuple[float, float] | None = None,
        outer_ideal: tuple[float, float] | None = None,
        emc_mhz: float = -1.0,
        heartbeat_gap_ms: float = 10.0,
    ) -> FfiGuardOut:
        out = FfiGuardOut()
        has_cap = 1 if capture_us is not None else 0
        cap = int(capture_us) if capture_us is not None else 0
        has_outer = 1 if (outer_cmd is not None and outer_ideal is not None) else 0
        oc = outer_cmd if outer_cmd is not None else (0.0, 0.0)
        oi = outer_ideal if outer_ideal is not None else (0.0, 0.0)
        self._lib.aleph_kernel_step_guard(
            self._ptr,
            int(time_us), has_cap, cap,
            float(gyro[0]), float(gyro[1]), float(gyro[2]),
            float(setpoint[0]), float(setpoint[1]), float(setpoint[2]),
            float(motors[0]), float(motors[1]), float(motors[2]), float(motors[3]),
            has_outer, float(oc[0]), float(oc[1]), float(oi[0]), float(oi[1]),
            float(emc_mhz), float(heartbeat_gap_ms),
            ctypes.byref(out),
        )
        return out

    def step_mekf(
        self,
        *,
        capture_us: int,
        rx_us: int,
        gyro: tuple[float, float, float],
        accel: tuple[float, float, float],
        mag: tuple[float, float, float] | None = None,
        is_skipped: bool = False,
    ) -> FfiMekfOut:
        out = FfiMekfOut()
        has_mag = 1 if mag is not None else 0
        mv = mag if mag is not None else (0.0, 0.0, 0.0)
        self._lib.aleph_kernel_step_mekf(
            self._ptr,
            int(capture_us), int(rx_us),
            float(gyro[0]), float(gyro[1]), float(gyro[2]),
            float(accel[0]), float(accel[1]), float(accel[2]),
            has_mag, float(mv[0]), float(mv[1]), float(mv[2]),
            1 if is_skipped else 0,
            ctypes.byref(out),
        )
        return out

    def step_recovery(
        self,
        *,
        engage: bool,
        root_cause: int,
        aoi_ms: float,
        sr_wealth: float,
        plant_score: float,
        pos_err_xy: tuple[float, float],
        vel_xy: tuple[float, float],
        nominal_accel_xy: tuple[float, float],
        corridor_half_m: float = 1.25,
        gravity_mps2: float = 9.81,
        max_tilt_rad: float = 0.52,
    ) -> FfiRecoveryOut:
        out = FfiRecoveryOut()
        self._lib.aleph_kernel_step_recovery(
            self._ptr,
            1 if engage else 0,
            int(root_cause),
            float(aoi_ms),
            float(sr_wealth),
            float(plant_score),
            float(pos_err_xy[0]), float(pos_err_xy[1]),
            float(vel_xy[0]), float(vel_xy[1]),
            float(nominal_accel_xy[0]), float(nominal_accel_xy[1]),
            float(corridor_half_m),
            float(gravity_mps2),
            float(max_tilt_rad),
            ctypes.byref(out),
        )
        return out
