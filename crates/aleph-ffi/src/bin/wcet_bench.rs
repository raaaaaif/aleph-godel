//! ARM64 UMA memory-contention WCET microbenchmark for `TcbWrappedKernel`.

use aleph_kernel::types::{GuardSample, KernelConfig, MekfSample, RecoveryInput};
use aleph_kernel::{TcbWrappedKernel, run_canonical_selftest_hash};
use serde::Serialize;
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::thread;
use std::time::Instant;

#[derive(Serialize)]
struct WcetStats {
    p50_us: f64,
    p99_us: f64,
    p999_us: f64,
    max_us: f64,
}

#[derive(Serialize)]
struct WcetReport {
    provenance: &'static str,
    genome_tag: &'static str,
    struct_bytes: usize,
    cache_lines_64b: usize,
    selftest_hash_hex: String,
    iterations: usize,
    idle: WcetStats,
    contended_4x64mib: WcetStats,
    within_8khz_125us_budget: bool,
    within_50us_tcb_gate: bool,
}

fn measure(iters: usize) -> WcetStats {
    let mut k = TcbWrappedKernel::new(KernelConfig::default());
    let mut samples_ns = Vec::with_capacity(iters);
    // Warmup
    for i in 0..500u64 {
        let _ = k.step_guard(GuardSample {
            time_us: i * 1250,
            capture_time_us: Some(i * 1250),
            gyro_rad_s: [0.1, -0.1, 0.05],
            setpoint_rad_s: [0.1, -0.1, 0.05],
            motors_norm: [0.42, 0.42, 0.42, 0.42],
            applied_pid_sum: None,
            outer_cmd_xy: Some([0.0, 0.5]),
            outer_ideal_xy: Some([0.0, -0.5]),
            emc_mhz: Some(2133.0),
            heartbeat_gap_ms: 1.25,
        });
    }
    for i in 0..iters as u64 {
        let t0 = Instant::now();
        let v = k.step_guard(GuardSample {
            time_us: (i + 500) * 1250,
            capture_time_us: Some((i + 500) * 1250),
            gyro_rad_s: [0.2, -0.15, 0.05],
            setpoint_rad_s: [0.18, -0.14, 0.04],
            motors_norm: [0.45, 0.43, 0.44, 0.42],
            applied_pid_sum: None,
            outer_cmd_xy: Some([0.1, 0.8]),
            outer_ideal_xy: Some([0.1, -0.4]),
            emc_mhz: Some(1200.0),
            heartbeat_gap_ms: 1.25,
        });
        let _m = k.step_mekf(MekfSample {
            capture_us: (i + 500) * 1250,
            rx_us: (i + 500) * 1250,
            gyro_rad_s: [0.2, -0.15, 0.05],
            accel_mps2: [0.0, 0.0, 9.81],
            mag_body: Some([0.4, 0.0, -0.9]),
            is_skipped_preint: false,
        });
        let _r = k.step_recovery(RecoveryInput {
            engage: v.alarm,
            root_cause: v.root_cause,
            aoi_ms: v.aoi_ms,
            sr_wealth: v.sr_wealth,
            plant_score: v.plant_score,
            pos_err_xy: [0.0, 0.6],
            vel_xy: [1.0, 0.7],
            nominal_accel_xy: [0.2, 0.9],
            corridor_half_width_m: 1.25,
            gravity_mps2: 9.81,
            max_tilt_rad: 0.52,
        });
        samples_ns.push(t0.elapsed().as_nanos() as u64);
    }
    samples_ns.sort_unstable();
    let pct = |p: f64| -> f64 {
        let idx = ((samples_ns.len() as f64 - 1.0) * p) as usize;
        samples_ns[idx] as f64 / 1000.0
    };
    WcetStats {
        p50_us: (pct(0.50) * 1000.0).round() / 1000.0,
        p99_us: (pct(0.99) * 1000.0).round() / 1000.0,
        p999_us: (pct(0.999) * 1000.0).round() / 1000.0,
        max_us: (*samples_ns.last().unwrap_or(&0) as f64 / 1000.0 * 1000.0).round() / 1000.0,
    }
}

fn main() {
    let iters = 20_000usize;
    let idle = measure(iters);

    let stop = Arc::new(AtomicBool::new(false));
    let mut handles = Vec::new();
    for tid in 0..4usize {
        let s = Arc::clone(&stop);
        handles.push(thread::spawn(move || {
            let mut buf = vec![tid as u8; 64 * 1024 * 1024];
            let mut i = 0usize;
            while !s.load(Ordering::Relaxed) {
                buf[i] = buf[i].wrapping_add(1);
                i = (i + 64) & (buf.len() - 1);
            }
            std::hint::black_box(buf[0]);
        }));
    }
    thread::sleep(std::time::Duration::from_millis(50));
    let contended = measure(iters);
    stop.store(true, Ordering::Relaxed);
    for h in handles {
        let _ = h.join();
    }

    let bytes = TcbWrappedKernel::struct_bytes();
    let report = WcetReport {
        provenance: "host_arm64_uma_measured",
        genome_tag: TcbWrappedKernel::genome_tag(),
        struct_bytes: bytes,
        cache_lines_64b: bytes.div_ceil(64),
        selftest_hash_hex: format!("0x{:016x}", run_canonical_selftest_hash()),
        iterations: iters,
        within_8khz_125us_budget: contended.max_us < 125.0,
        within_50us_tcb_gate: contended.p999_us < 50.0,
        idle,
        contended_4x64mib: contended,
    };
    println!("{}", serde_json::to_string_pretty(&report).unwrap_or_default());
}
