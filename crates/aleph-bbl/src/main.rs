//! Pure-Rust Betaflight `.bbl`/`.bfl` evaluator running `aleph-kernel` (`TcbWrappedKernel`)
//! on real physical quadcopter flight logs with exact SHA-256 provenance and trace export.

use aleph_kernel::TcbWrappedKernel;
use aleph_kernel::types::{GuardSample, KernelConfig, RootCause};
use blackbox_log::event::Event;
use blackbox_log::frame::{Frame, MainValue};
use blackbox_log::prelude::*;
use blackbox_log::units::si::angular_velocity::radian_per_second;
use serde::Serialize;
use sha2::{Digest, Sha256};
use std::env;
use std::fs;
use std::path::Path;

const DEG_TO_RAD: f32 = core::f32::consts::PI / 180.0;

struct FieldMap {
    gyro: [Option<usize>; 3],
    setpoint: [Option<usize>; 3],
    rc_cmd: [Option<usize>; 3],
    motor: [Option<usize>; 4],
    axis_p: [Option<usize>; 3],
    axis_d: [Option<usize>; 3],
    axis_f: [Option<usize>; 3],
}

impl FieldMap {
    fn from_headers(headers: &blackbox_log::Headers<'_>) -> Self {
        let mut m = Self {
            gyro: [None; 3],
            setpoint: [None; 3],
            rc_cmd: [None; 3],
            motor: [None; 4],
            axis_p: [None; 3],
            axis_d: [None; 3],
            axis_f: [None; 3],
        };
        for (idx, def) in headers.main_frame_def().iter().enumerate() {
            match def.name {
                "gyroADC[0]" => m.gyro[0] = Some(idx),
                "gyroADC[1]" => m.gyro[1] = Some(idx),
                "gyroADC[2]" => m.gyro[2] = Some(idx),
                "setpoint[0]" => m.setpoint[0] = Some(idx),
                "setpoint[1]" => m.setpoint[1] = Some(idx),
                "setpoint[2]" => m.setpoint[2] = Some(idx),
                "rcCommand[0]" => m.rc_cmd[0] = Some(idx),
                "rcCommand[1]" => m.rc_cmd[1] = Some(idx),
                "rcCommand[2]" => m.rc_cmd[2] = Some(idx),
                "motor[0]" => m.motor[0] = Some(idx),
                "motor[1]" => m.motor[1] = Some(idx),
                "motor[2]" => m.motor[2] = Some(idx),
                "motor[3]" => m.motor[3] = Some(idx),
                "axisP[0]" => m.axis_p[0] = Some(idx),
                "axisP[1]" => m.axis_p[1] = Some(idx),
                "axisP[2]" => m.axis_p[2] = Some(idx),
                "axisD[0]" => m.axis_d[0] = Some(idx),
                "axisD[1]" => m.axis_d[1] = Some(idx),
                "axisD[2]" => m.axis_d[2] = Some(idx),
                "axisF[0]" => m.axis_f[0] = Some(idx),
                "axisF[1]" => m.axis_f[1] = Some(idx),
                "axisF[2]" => m.axis_f[2] = Some(idx),
                _ => {}
            }
        }
        m
    }
}

fn val_as_f32(v: MainValue) -> f32 {
    match v {
        MainValue::Rotation(r) => r.get::<radian_per_second>() as f32,
        MainValue::Signed(s) => s as f32,
        MainValue::Unsigned(u) => u as f32,
        _ => 0.0,
    }
}

fn parse_pid_triplet(raw: Option<&&str>, defaults: [f32; 3]) -> [f32; 3] {
    let Some(s) = raw else { return defaults };
    let mut out = defaults;
    for (i, tok) in s.split(',').take(3).enumerate() {
        if let Ok(v) = tok.trim().parse::<f32>() {
            out[i] = v;
        }
    }
    out
}

fn parse_motor_bounds(headers: &blackbox_log::Headers<'_>) -> (f32, f32) {
    if let Some(s) = headers.unknown().get("motorOutput") {
        let mut it = s.split(',');
        if let (Some(a), Some(b)) = (it.next(), it.next())
            && let (Ok(lo), Ok(hi)) = (a.trim().parse::<f32>(), b.trim().parse::<f32>())
            && hi > lo + 10.0
        {
            return (lo, hi);
        }
    }
    let lo = headers
        .unknown()
        .get("minthrottle")
        .and_then(|s| s.trim().parse::<f32>().ok())
        .unwrap_or(1070.0);
    let hi = headers
        .unknown()
        .get("maxthrottle")
        .and_then(|s| s.trim().parse::<f32>().ok())
        .unwrap_or(2000.0);
    if hi > lo + 10.0 { (lo, hi) } else { (0.0, 2047.0) }
}

fn extract_original_header(bytes: &[u8], prefix: &[u8]) -> Option<String> {
    let pos = bytes.windows(prefix.len()).position(|w| w == prefix)?;
    let rest = &bytes[pos + prefix.len()..];
    let end = rest.iter().position(|&b| b == b'\n' || b == b'\r').unwrap_or(rest.len().min(96));
    Some(String::from_utf8_lossy(&rest[..end]).trim().to_string())
}

fn normalize_headers_for_compat(raw: &[u8]) -> Vec<u8> {
    let mut out = Vec::with_capacity(raw.len() + 64);
    let mut i = 0usize;
    while i < raw.len() {
        if raw[i..].starts_with(b"H Firmware type:") {
            let nl = raw[i..].iter().position(|&b| b == b'\n').map(|p| i + p + 1).unwrap_or(raw.len());
            out.extend_from_slice(b"H Firmware type:Cleanflight\n");
            i = nl;
        } else if raw[i..].starts_with(b"H Firmware revision:") {
            let nl = raw[i..].iter().position(|&b| b == b'\n').map(|p| i + p + 1).unwrap_or(raw.len());
            let line = &raw[i..nl];
            let s = String::from_utf8_lossy(line);
            if s.contains("Betaflight")
                && !(s.contains(" 4.2.") || s.contains(" 4.3.") || s.contains(" 4.4.") || s.contains(" 4.5."))
            {
                out.extend_from_slice(b"H Firmware revision:Betaflight 4.5.0 (compat)\n");
            } else {
                out.extend_from_slice(line);
            }
            i = nl;
        } else if raw[i..].starts_with(b"H debug_mode:") {
            let nl = raw[i..].iter().position(|&b| b == b'\n').map(|p| i + p + 1).unwrap_or(raw.len());
            let line = &raw[i..nl];
            let val_s = String::from_utf8_lossy(&line[b"H debug_mode:".len()..]).trim().to_string();
            let parsed = val_s.parse::<u32>().unwrap_or(0);
            if parsed > 65 {
                out.extend_from_slice(b"H debug_mode:0\n");
            } else {
                out.extend_from_slice(line);
            }
            i = nl;
        } else {
            out.push(raw[i]);
            i += 1;
        }
    }
    out
}

struct DecodedFrame {
    time_us: u64,
    gyro_rad_s: [f32; 3],
    sp_rad_s: [f32; 3],
    motors_norm: [f32; 4],
    applied_pid: Option<[f32; 3]>,
}

#[derive(Serialize)]
struct TracePoint {
    t_s: f32,
    gyro_rad_s: [f32; 3],
    motors_norm: [f32; 4],
    aoi_ms: f32,
    sr_wealth: f32,
    plant_score: f32,
    timing_score: f32,
    alarm: bool,
    root_cause: String,
}

#[derive(Serialize)]
struct FlightEvalReport {
    file_name: String,
    sha256: String,
    genome_tag: &'static str,
    firmware_revision: String,
    frames_decoded: usize,
    duration_s: f32,
    sample_hz: f32,
    max_gyro_dps: f32,
    clean_end_event: bool,
    abrupt_armed_eof: bool,
    alarmed: bool,
    first_alarm_s: Option<f32>,
    alarm_frame_pct: f32,
    dominant_cause: String,
    max_sr_wealth: f32,
    max_aoi_ms: f32,
    max_plant_score: f32,
    trace_hash_hex: String,
    trace: Vec<TracePoint>,
}

struct BestSession {
    frames: Vec<DecodedFrame>,
    kp: [f32; 3],
    kd: [f32; 3],
    kf: [f32; 3],
    clean_end: bool,
}

fn evaluate_file(path: &Path, arl_b: f32, max_trace: usize) -> Result<FlightEvalReport, String> {
    let bytes = fs::read(path).map_err(|e| format!("read error: {e}"))?;
    let mut hasher = Sha256::new();
    hasher.update(&bytes);
    let sha256 = format!("{:x}", hasher.finalize());
    let orig_fw = extract_original_header(&bytes, b"H Firmware revision:")
        .unwrap_or_else(|| "unknown".to_string());
    let compat = normalize_headers_for_compat(&bytes);

    let file = blackbox_log::File::new(&compat);
    let mut best: Option<BestSession> = None;

    for hdr_res in file.iter() {
        let Ok(headers) = hdr_res else { continue };
        let fmap = FieldMap::from_headers(&headers);
        let (mot_min, mot_max) = parse_motor_bounds(&headers);
        let mot_span = (mot_max - mot_min).max(1.0);
        let has_pid = fmap.axis_p[0].is_some() && fmap.axis_p[1].is_some();

        let r = parse_pid_triplet(headers.unknown().get("rollPID"), [45.0, 80.0, 30.0]);
        let p = parse_pid_triplet(headers.unknown().get("pitchPID"), [47.0, 84.0, 34.0]);
        let y = parse_pid_triplet(headers.unknown().get("yawPID"), [45.0, 80.0, 0.0]);
        let ff = parse_pid_triplet(headers.unknown().get("ff_weight"), [120.0, 125.0, 90.0]);
        let kp = [r[0] * 1.0e-4, p[0] * 1.0e-4, y[0] * 1.0e-4];
        let kd = [r[2] * 6.0e-6, p[2] * 6.0e-6, y[2] * 6.0e-6];
        let kf = [ff[0] * 3.0e-6, ff[1] * 3.0e-6, ff[2] * 2.5e-6];

        let mut parser = headers.data_parser();
        let mut frames = Vec::with_capacity(8192);
        let mut prev_raw_t: Option<u64> = None;
        let mut wrap_off: u64 = 0;
        let mut clean_end = false;

        while let Some(ev) = parser.next() {
            match ev {
                ParserEvent::Event(Event::End { .. }) => {
                    clean_end = true;
                }
                ParserEvent::Main(main) => {
                    let raw_t = main.time_raw();
                    if let Some(prev) = prev_raw_t
                        && raw_t + 1_000_000 < prev
                        && prev > (1u64 << 31)
                    {
                        wrap_off = wrap_off.saturating_add(1u64 << 32);
                    }
                    prev_raw_t = Some(raw_t);
                    let time_us = raw_t.saturating_add(wrap_off);

                    let mut gyro = [0.0_f32; 3];
                    for (i, slot) in gyro.iter_mut().enumerate() {
                        if let Some(fi) = fmap.gyro[i]
                            && let Some(v) = main.get(fi)
                        {
                            *slot = val_as_f32(v);
                        }
                    }
                    let mut sp = [0.0_f32; 3];
                    for (i, slot) in sp.iter_mut().enumerate() {
                        if let Some(fi) = fmap.setpoint[i] {
                            if let Some(v) = main.get(fi) {
                                *slot = match v {
                                    MainValue::Rotation(rot) => rot.get::<radian_per_second>() as f32,
                                    _ => val_as_f32(v) * DEG_TO_RAD,
                                };
                            }
                        } else if let Some(fi) = fmap.rc_cmd[i]
                            && let Some(v) = main.get(fi)
                        {
                            *slot = (val_as_f32(v) / 500.0) * 6.0;
                        }
                    }
                    let mut motors = [0.0_f32; 4];
                    for (i, slot) in motors.iter_mut().enumerate() {
                        if let Some(fi) = fmap.motor[i]
                            && let Some(v) = main.get(fi)
                        {
                            *slot = ((val_as_f32(v) - mot_min) / mot_span).clamp(0.0, 1.0);
                        }
                    }
                    let applied_pid = if has_pid {
                        let mut tau = [0.0_f32; 3];
                        for (i, slot) in tau.iter_mut().enumerate() {
                            let pv = fmap.axis_p[i].and_then(|fi| main.get(fi)).map(val_as_f32).unwrap_or(0.0);
                            let dv = fmap.axis_d[i].and_then(|fi| main.get(fi)).map(val_as_f32).unwrap_or(0.0);
                            let fv = fmap.axis_f[i].and_then(|fi| main.get(fi)).map(val_as_f32).unwrap_or(0.0);
                            *slot = (pv + dv + fv) * 1.0e-3;
                        }
                        Some(tau)
                    } else {
                        None
                    };
                    frames.push(DecodedFrame {
                        time_us,
                        gyro_rad_s: gyro,
                        sp_rad_s: sp,
                        motors_norm: motors,
                        applied_pid,
                    });
                    if frames.len() >= 1_500_000 {
                        break;
                    }
                }
                _ => {}
            }
        }
        if best.as_ref().is_none_or(|b| frames.len() > b.frames.len()) {
            best = Some(BestSession {
                frames,
                kp,
                kd,
                kf,
                clean_end,
            });
        }
    }

    let Some(BestSession {
        frames,
        kp,
        kd,
        kf,
        clean_end,
    }) = best
    else {
        return Err("no valid blackbox session decoded".to_string());
    };
    if frames.len() < 32 {
        return Err(format!("too few frames decoded: {}", frames.len()));
    }

    // Robust median dt for sample rate estimation
    let mut dts: Vec<u64> = frames
        .windows(2)
        .take(4000)
        .filter_map(|w| w[1].time_us.checked_sub(w[0].time_us))
        .filter(|&d| d > 20 && d < 50_000)
        .collect();
    dts.sort_unstable();
    let nom_dt_us = if dts.is_empty() { 1000.0 } else { dts[dts.len() / 2] as f32 };
    let sample_hz = (1_000_000.0 / nom_dt_us).clamp(100.0, 10_000.0);
    let t0 = frames[0].time_us;
    let duration_s = (frames[frames.len() - 1].time_us.saturating_sub(t0)) as f32 * 1e-6;

    // Detect abrupt mid-air EOF lockup (no LOG_END marker + motors still active in final frames)
    let tail_slice = &frames[frames.len().saturating_sub(32)..];
    let tail_motor_avg: f32 = tail_slice
        .iter()
        .map(|f| 0.25 * (f.motors_norm[0] + f.motors_norm[1] + f.motors_norm[2] + f.motors_norm[3]))
        .sum::<f32>()
        / (tail_slice.len().max(1) as f32);
    let abrupt_armed_eof = !clean_end && tail_motor_avg > 0.14;

    let cfg = KernelConfig {
        sample_hz,
        arl_threshold_b: arl_b,
        pid_kp: kp,
        pid_kd: kd,
        pid_kf: kf,
        ..KernelConfig::default()
    };
    let mut kernel = TcbWrappedKernel::new(cfg);

    let mut alarm_frames = 0usize;
    let mut first_alarm_s: Option<f32> = None;
    let mut max_sr = 0.0_f32;
    let mut max_aoi = 0.0_f32;
    let mut max_plant = 0.0_f32;
    let mut max_gyro_dps = 0.0_f32;
    let mut cause_counts = [0usize; 7];
    let stride = frames
        .len()
        .checked_div(max_trace)
        .map_or(usize::MAX, |q| q.max(1));
    let mut trace = Vec::new();

    for (idx, f) in frames.iter().enumerate() {
        let gmag = (f.gyro_rad_s[0] * f.gyro_rad_s[0]
            + f.gyro_rad_s[1] * f.gyro_rad_s[1]
            + f.gyro_rad_s[2] * f.gyro_rad_s[2])
            .sqrt()
            / DEG_TO_RAD;
        if gmag > max_gyro_dps {
            max_gyro_dps = gmag;
        }
        let dt_prev_ms = if idx > 0 {
            f.time_us.saturating_sub(frames[idx - 1].time_us) as f32 * 1e-3
        } else {
            nom_dt_us * 1e-3
        };
        let v = kernel.step_guard(GuardSample {
            time_us: f.time_us,
            capture_time_us: None,
            gyro_rad_s: f.gyro_rad_s,
            setpoint_rad_s: f.sp_rad_s,
            motors_norm: f.motors_norm,
            applied_pid_sum: f.applied_pid,
            outer_cmd_xy: None,
            outer_ideal_xy: None,
            emc_mhz: None,
            heartbeat_gap_ms: dt_prev_ms,
        });
        if v.sr_wealth > max_sr {
            max_sr = v.sr_wealth;
        }
        if v.aoi_ms > max_aoi {
            max_aoi = v.aoi_ms;
        }
        if v.plant_score > max_plant {
            max_plant = v.plant_score;
        }
        if v.alarm {
            alarm_frames += 1;
            if first_alarm_s.is_none() {
                first_alarm_s = Some((f.time_us.saturating_sub(t0)) as f32 * 1e-6);
            }
            cause_counts[(v.root_cause as usize).min(6)] += 1;
        }
        if idx % stride == 0 && trace.len() < max_trace {
            trace.push(TracePoint {
                t_s: (f.time_us.saturating_sub(t0)) as f32 * 1e-6,
                gyro_rad_s: f.gyro_rad_s,
                motors_norm: f.motors_norm,
                aoi_ms: v.aoi_ms,
                sr_wealth: v.sr_wealth,
                plant_score: v.plant_score,
                timing_score: v.timing_score,
                alarm: v.alarm,
                root_cause: v.root_cause.as_str().to_string(),
            });
        }
    }

    // External Orin heartbeat watchdog tick if the FC locked up abruptly mid-air without LOG_END
    if abrupt_armed_eof {
        let last = &frames[frames.len() - 1];
        let v = kernel.step_guard(GuardSample {
            time_us: last.time_us.saturating_add(250_000),
            capture_time_us: None,
            gyro_rad_s: last.gyro_rad_s,
            setpoint_rad_s: last.sp_rad_s,
            motors_norm: last.motors_norm,
            applied_pid_sum: last.applied_pid,
            outer_cmd_xy: None,
            outer_ideal_xy: None,
            emc_mhz: None,
            heartbeat_gap_ms: 250.0,
        });
        if v.alarm {
            alarm_frames += 1;
            if first_alarm_s.is_none() {
                first_alarm_s = Some(duration_s + 0.25);
            }
            cause_counts[(v.root_cause as usize).min(6)] += 1;
        }
    }

    let dominant_idx = cause_counts
        .iter()
        .enumerate()
        .skip(2)
        .max_by_key(|(_, c)| *c)
        .filter(|(_, c)| **c > 0)
        .map(|(i, _)| i)
        .unwrap_or(0);
    let dominant = match dominant_idx {
        2 => RootCause::TimingStaleDrift,
        3 => RootCause::ActuatorPlantFault,
        4 => RootCause::CompoundFault,
        5 => RootCause::HeartbeatSilence,
        6 => RootCause::InvalidInput,
        _ => RootCause::Nominal,
    };

    Ok(FlightEvalReport {
        file_name: path.file_name().and_then(|s| s.to_str()).unwrap_or("unknown").to_string(),
        sha256,
        genome_tag: TcbWrappedKernel::genome_tag(),
        firmware_revision: orig_fw,
        frames_decoded: frames.len(),
        duration_s,
        sample_hz,
        max_gyro_dps,
        clean_end_event: clean_end,
        abrupt_armed_eof,
        alarmed: alarm_frames > 0,
        first_alarm_s,
        alarm_frame_pct: 100.0 * (alarm_frames as f32) / (frames.len() as f32),
        dominant_cause: dominant.as_str().to_string(),
        max_sr_wealth: max_sr,
        max_aoi_ms: max_aoi,
        max_plant_score: max_plant,
        trace_hash_hex: format!("0x{:016x}", kernel.trace_hash()),
        trace,
    })
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 2 {
        eprintln!("Usage: aleph-bbl <file.bbl> [--arl B] [--trace N]");
        std::process::exit(2);
    }
    let path = Path::new(&args[1]);
    let mut arl_b = 250.0_f32;
    let mut max_trace = 0usize;
    let mut i = 2usize;
    while i < args.len() {
        if args[i] == "--arl" && i + 1 < args.len() {
            arl_b = args[i + 1].parse().unwrap_or(250.0);
            i += 2;
        } else if args[i] == "--trace" && i + 1 < args.len() {
            max_trace = args[i + 1].parse().unwrap_or(0);
            i += 2;
        } else {
            i += 1;
        }
    }
    match evaluate_file(path, arl_b, max_trace) {
        Ok(rep) => {
            println!("{}", serde_json::to_string_pretty(&rep).unwrap_or_default());
        }
        Err(e) => {
            eprintln!("ERROR: {e}");
            std::process::exit(1);
        }
    }
}
