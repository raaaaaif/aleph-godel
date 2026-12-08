#![allow(clippy::too_many_arguments, clippy::missing_safety_doc)]

//! C-ABI FFI bridge exposing compiled Rust `TcbWrappedKernel` directly to Python Elodin SITL,
//! `elodin-db` MEKF replay, UZH-FPV Leica evaluation, and cross-silicon parity checks.

use aleph_kernel::types::{
    GuardSample, KernelConfig, MekfSample, RecoveryInput, RootCause,
};
use aleph_kernel::{TcbWrappedKernel, run_canonical_selftest_hash};

#[repr(C)]
pub struct FfiGuardOut {
    pub aoi_ms: f32,
    pub sr_wealth: f32,
    pub timing_score: f32,
    pub phase_score: f32,
    pub plant_score: f32,
    pub combined_score: f32,
    pub clock_skew_ppm: f32,
    pub root_cause: u8,
    pub alarm: u8,
}

#[repr(C)]
pub struct FfiMekfOut {
    pub q_hat: [f32; 4],
    pub b_hat: [f32; 3],
    pub cov_packed6: [f32; 6],
    pub aoi_ms: f32,
    pub preint_count: u32,
}

#[repr(C)]
pub struct FfiRecoveryOut {
    pub engaged: u8,
    pub ax: f32,
    pub ay: f32,
    pub lift_margin: f32,
    pub barrier_value: f32,
}

#[unsafe(no_mangle)]
pub extern "C" fn aleph_kernel_new(sample_hz: f32, arl_b: f32, mekf_dt_s: f32) -> *mut TcbWrappedKernel {
    let mut cfg = KernelConfig::default();
    if sample_hz > 10.0 {
        cfg.sample_hz = sample_hz;
    }
    if arl_b >= 5.0 {
        cfg.arl_threshold_b = arl_b;
    }
    if mekf_dt_s > 1e-5 && mekf_dt_s < 0.1 {
        cfg.mekf_dt_s = mekf_dt_s;
    }
    Box::into_raw(Box::new(TcbWrappedKernel::new(cfg)))
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn aleph_kernel_free(ptr: *mut TcbWrappedKernel) {
    if !ptr.is_null() {
        unsafe {
            drop(Box::from_raw(ptr));
        }
    }
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn aleph_kernel_step_guard(
    ptr: *mut TcbWrappedKernel,
    time_us: u64,
    has_cap: u8,
    capture_us: u64,
    gx: f32,
    gy: f32,
    gz: f32,
    sx: f32,
    sy: f32,
    sz: f32,
    m0: f32,
    m1: f32,
    m2: f32,
    m3: f32,
    has_outer: u8,
    cmd_x: f32,
    cmd_y: f32,
    ideal_x: f32,
    ideal_y: f32,
    emc_mhz: f32,
    heartbeat_gap_ms: f32,
    out: *mut FfiGuardOut,
) {
    if ptr.is_null() || out.is_null() {
        return;
    }
    let k = unsafe { &mut *ptr };
    let v = k.step_guard(GuardSample {
        time_us,
        capture_time_us: if has_cap != 0 { Some(capture_us) } else { None },
        gyro_rad_s: [gx, gy, gz],
        setpoint_rad_s: [sx, sy, sz],
        motors_norm: [m0, m1, m2, m3],
        applied_pid_sum: None,
        outer_cmd_xy: if has_outer != 0 { Some([cmd_x, cmd_y]) } else { None },
        outer_ideal_xy: if has_outer != 0 { Some([ideal_x, ideal_y]) } else { None },
        emc_mhz: if emc_mhz > 0.0 { Some(emc_mhz) } else { None },
        heartbeat_gap_ms,
    });
    unsafe {
        *out = FfiGuardOut {
            aoi_ms: v.aoi_ms,
            sr_wealth: v.sr_wealth,
            timing_score: v.timing_score,
            phase_score: v.phase_score,
            plant_score: v.plant_score,
            combined_score: v.combined_score,
            clock_skew_ppm: v.clock_skew_ppm,
            root_cause: v.root_cause as u8,
            alarm: if v.alarm { 1 } else { 0 },
        };
    }
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn aleph_kernel_step_mekf(
    ptr: *mut TcbWrappedKernel,
    capture_us: u64,
    rx_us: u64,
    gx: f32,
    gy: f32,
    gz: f32,
    ax: f32,
    ay: f32,
    az: f32,
    has_mag: u8,
    mx: f32,
    my: f32,
    mz: f32,
    is_skipped: u8,
    out: *mut FfiMekfOut,
) {
    if ptr.is_null() || out.is_null() {
        return;
    }
    let k = unsafe { &mut *ptr };
    let m = k.step_mekf(MekfSample {
        capture_us,
        rx_us,
        gyro_rad_s: [gx, gy, gz],
        accel_mps2: [ax, ay, az],
        mag_body: if has_mag != 0 { Some([mx, my, mz]) } else { None },
        is_skipped_preint: is_skipped != 0,
    });
    unsafe {
        *out = FfiMekfOut {
            q_hat: m.q_hat,
            b_hat: m.b_hat,
            cov_packed6: m.cov_packed6,
            aoi_ms: m.aoi_ms,
            preint_count: m.preint_count,
        };
    }
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn aleph_kernel_step_recovery(
    ptr: *const TcbWrappedKernel,
    engage: u8,
    root_cause: u8,
    aoi_ms: f32,
    sr_wealth: f32,
    plant_score: f32,
    err_x: f32,
    err_y: f32,
    vx: f32,
    vy: f32,
    nom_ax: f32,
    nom_ay: f32,
    corridor_half_m: f32,
    gravity_mps2: f32,
    max_tilt_rad: f32,
    out: *mut FfiRecoveryOut,
) {
    if ptr.is_null() || out.is_null() {
        return;
    }
    let k = unsafe { &*ptr };
    let rc = match root_cause {
        0 => RootCause::Nominal,
        1 => RootCause::NominalDynamic,
        2 => RootCause::TimingStaleDrift,
        3 => RootCause::ActuatorPlantFault,
        4 => RootCause::CompoundFault,
        5 => RootCause::HeartbeatSilence,
        _ => RootCause::InvalidInput,
    };
    let r = k.step_recovery(RecoveryInput {
        engage: engage != 0,
        root_cause: rc,
        aoi_ms,
        sr_wealth,
        plant_score,
        pos_err_xy: [err_x, err_y],
        vel_xy: [vx, vy],
        nominal_accel_xy: [nom_ax, nom_ay],
        corridor_half_width_m: corridor_half_m,
        gravity_mps2,
        max_tilt_rad,
    });
    unsafe {
        *out = FfiRecoveryOut {
            engaged: if r.engaged { 1 } else { 0 },
            ax: r.accel_xy[0],
            ay: r.accel_xy[1],
            lift_margin: r.lift_margin,
            barrier_value: r.barrier_value,
        };
    }
}

#[unsafe(no_mangle)]
pub extern "C" fn aleph_kernel_selftest_hash() -> u64 {
    run_canonical_selftest_hash()
}

#[unsafe(no_mangle)]
pub extern "C" fn aleph_kernel_struct_bytes() -> u32 {
    TcbWrappedKernel::struct_bytes() as u32
}
