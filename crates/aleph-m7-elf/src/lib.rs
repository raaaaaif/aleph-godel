//! Bare-metal ARM Cortex-M7 (`thumbv7em-none-eabihf`, STM32H747) ELF wrapper.
//! Provides both static Flash/DTCM/zero-panic verification AND a live Unicorn QEMU-TCG
//! Cortex-M7 executable entrypoint (`aleph_m7_selftest_hash`) that computes the exact
//! 64-bit FNV-1a cross-silicon digest on emulated Thumb-2 + FPv5-D16 machine code.

#![no_std]
#![deny(clippy::unwrap_used)]
#![deny(clippy::expect_used)]

use aleph_kernel::types::{GuardSample, KernelConfig, MekfSample, RecoveryInput};
use aleph_kernel::{TcbWrappedKernel, run_canonical_selftest_hash};
use core::mem::MaybeUninit;
use core::panic::PanicInfo;

#[panic_handler]
fn m7_panic_halt(_info: &PanicInfo) -> ! {
    loop {
        core::hint::spin_loop();
    }
}

static mut KERNEL_SLOT: MaybeUninit<TcbWrappedKernel> = MaybeUninit::uninit();
static mut KERNEL_READY: bool = false;

#[inline(never)]
#[unsafe(no_mangle)]
pub extern "C" fn aleph_m7_init(sample_hz: f32, arl_b: f32) {
    let mut cfg = KernelConfig::default();
    cfg.sample_hz = sample_hz;
    cfg.arl_threshold_b = arl_b;
    unsafe {
        (*core::ptr::addr_of_mut!(KERNEL_SLOT)).write(TcbWrappedKernel::new(cfg));
        *core::ptr::addr_of_mut!(KERNEL_READY) = true;
    }
}

#[inline(never)]
#[unsafe(no_mangle)]
pub extern "C" fn aleph_m7_step_guard(
    time_us: u64,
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
    out_sr: *mut f32,
    out_aoi: *mut f32,
) -> u8 {
    unsafe {
        if !*core::ptr::addr_of!(KERNEL_READY) {
            aleph_m7_init(800.0, 120.0);
        }
        let k = (*core::ptr::addr_of_mut!(KERNEL_SLOT)).assume_init_mut();
        let v = k.step_guard(GuardSample {
            time_us,
            capture_time_us: Some(capture_us),
            gyro_rad_s: [gx, gy, gz],
            setpoint_rad_s: [sx, sy, sz],
            motors_norm: [m0, m1, m2, m3],
            applied_pid_sum: None,
            outer_cmd_xy: None,
            outer_ideal_xy: None,
            emc_mhz: None,
            heartbeat_gap_ms: 1.25,
        });
        if !out_sr.is_null() {
            *out_sr = v.sr_wealth;
        }
        if !out_aoi.is_null() {
            *out_aoi = v.aoi_ms;
        }
        v.root_cause as u8
    }
}

#[inline(never)]
#[unsafe(no_mangle)]
pub extern "C" fn aleph_m7_step_mekf_and_recovery(
    cap_us: u64,
    rx_us: u64,
    gx: f32,
    gy: f32,
    gz: f32,
    ax: f32,
    ay: f32,
    az: f32,
    skipped: u8,
    engage: u8,
    out_q_w: *mut f32,
) -> f32 {
    unsafe {
        if !*core::ptr::addr_of!(KERNEL_READY) {
            aleph_m7_init(800.0, 120.0);
        }
        let k = (*core::ptr::addr_of_mut!(KERNEL_SLOT)).assume_init_mut();
        let m = k.step_mekf(MekfSample {
            capture_us: cap_us,
            rx_us,
            gyro_rad_s: [gx, gy, gz],
            accel_mps2: [ax, ay, az],
            mag_body: None,
            is_skipped_preint: skipped != 0,
        });
        let r = k.step_recovery(RecoveryInput {
            engage: engage != 0,
            root_cause: aleph_kernel::types::RootCause::TimingStaleDrift,
            aoi_ms: m.aoi_ms,
            sr_wealth: 200.0,
            plant_score: 0.0,
            pos_err_xy: [0.0, 0.5],
            vel_xy: [1.0, 0.8],
            nominal_accel_xy: [0.0, 1.0],
            corridor_half_width_m: 1.25,
            gravity_mps2: 9.81,
            max_tilt_rad: 0.52,
        });
        if !out_q_w.is_null() {
            *out_q_w = m.q_hat[3];
        }
        r.accel_xy[1]
    }
}

/// Live executable Cortex-M7 entrypoint invoked under Unicorn QEMU-TCG ARMv7E-M emulation.
/// Returns the exact 64-bit FNV-1a digest (in r0:r1) over the 2,000-tick canonical vector.
#[inline(never)]
#[unsafe(no_mangle)]
pub extern "C" fn aleph_m7_selftest_hash() -> u64 {
    run_canonical_selftest_hash()
}

#[inline(never)]
#[unsafe(no_mangle)]
pub extern "C" fn aleph_m7_struct_bytes() -> u32 {
    TcbWrappedKernel::struct_bytes() as u32
}
