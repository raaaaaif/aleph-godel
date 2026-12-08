//! Mutable evolved flight-software kernel.

use crate::baseline_gen0::{
    cross3, quat_integrate_body, quat_normalize, quat_propagate, quat_rotate_inv,
};
use crate::clock::ClockSkewFilter;
use crate::types::{
    GuardSample, GuardVerdict, KernelConfig, MekfOutput, MekfSample, RecoveryCmd, RecoveryInput,
    RootCause,
};
use libm::{expf, fabsf, sqrtf, tanf};

const WH_K: usize = 32;

#[derive(Debug, Clone, Copy)]
pub struct EvolvedKernel {
    cfg: KernelConfig,
    nominal_dt_us: f32,
    last_time_us: Option<u64>,
    skew: ClockSkewFilter,
    wh_ring: [u8; WH_K],
    wh_idx: usize,
    wh_sum: u8,
    single_clock_lag_ms: f32,
    prev_gyro: [f32; 3],
    prev_sp: [f32; 3],
    d_gyro_lpf: [f32; 3],
    d_sp_lpf: [f32; 3],
    has_prev_phase: bool,
    outer_rev_ema: f32,
    motor_filt: [f32; 4],
    warp_prev_gyro: [f32; 3],
    warp_has_prev: bool,
    warp_active_n: u32,
    warp_base_mean: f32,
    warp_base_m2: f32,
    asym_elapsed_us: u64,
    asym_peak_idx: Option<usize>,
    extreme_elapsed_us: u64,
    block_elapsed_us: u64,
    block_score_sum: f32,
    block_excit_sum: f32,
    block_samples: u32,
    calib_n: u32,
    calib_mean: f32,
    calib_m2: f32,
    sr_wealth: f32,
    clean_streak: u16,
    alarm_active: bool,
    q_hat: [f32; 4],
    b_hat: [f32; 3],
    p_diag: [f32; 3],
    b_diag: [f32; 3],
    mekf_skew: ClockSkewFilter,
    mekf_preint_count: u32,
    mekf_prev_capture_us: Option<u64>,
}

impl EvolvedKernel {
    pub const GENOME_TAG: &'static str = "l4v5_003";

    pub fn new(cfg: KernelConfig) -> Self {
        let hz = if cfg.sample_hz > 10.0 {
            cfg.sample_hz
        } else {
            1000.0
        };
        Self {
            cfg,
            nominal_dt_us: 1_000_000.0 / hz,
            last_time_us: None,
            skew: ClockSkewFilter::new(200),
            wh_ring: [0; WH_K],
            wh_idx: 0,
            wh_sum: 0,
            single_clock_lag_ms: 0.0,
            prev_gyro: [0.0; 3],
            prev_sp: [0.0; 3],
            d_gyro_lpf: [0.0; 3],
            d_sp_lpf: [0.0; 3],
            has_prev_phase: false,
            outer_rev_ema: 0.0,
            motor_filt: [0.0; 4],
            warp_prev_gyro: [0.0; 3],
            warp_has_prev: false,
            warp_active_n: 0,
            warp_base_mean: 0.0,
            warp_base_m2: 0.0,
            asym_elapsed_us: 0,
            asym_peak_idx: None,
            extreme_elapsed_us: 0,
            block_elapsed_us: 0,
            block_score_sum: 0.0,
            block_excit_sum: 0.0,
            block_samples: 0,
            calib_n: 0,
            calib_mean: 0.15,
            calib_m2: 0.0,
            sr_wealth: 0.0,
            clean_streak: 0,
            alarm_active: false,
            q_hat: [0.0, 0.0, 0.0, 1.0],
            b_hat: [0.0; 3],
            p_diag: [0.00012; 3],
            b_diag: [0.002; 3],
            mekf_skew: ClockSkewFilter::new(200),
            mekf_preint_count: 0,
            mekf_prev_capture_us: None,
        }
    }

    pub fn step_guard(&mut self, s: GuardSample) -> GuardVerdict {
        let valid = s.gyro_rad_s.iter().all(|v| v.is_finite())
            && s.setpoint_rad_s.iter().all(|v| v.is_finite())
            && s.motors_norm.iter().all(|v| v.is_finite());
        if !valid {
            return GuardVerdict {
                time_us: s.time_us,
                aoi_ms: 0.0,
                sr_wealth: self.sr_wealth,
                timing_score: 0.0,
                phase_score: 0.0,
                plant_score: 0.0,
                combined_score: 0.0,
                clock_skew_ppm: 0.0,
                root_cause: RootCause::InvalidInput,
                alarm: true,
            };
        }

        let dt_us = match self.last_time_us {
            None => {
                self.last_time_us = Some(s.time_us);
                self.nominal_dt_us
            }
            Some(prev) => {
                self.last_time_us = Some(s.time_us);
                if s.time_us > prev {
                    ((s.time_us - prev) as f32).min(2_000_000.0)
                } else {
                    self.nominal_dt_us
                }
            }
        };
        let dt_ratio = dt_us / self.nominal_dt_us;
        let overrun = if dt_ratio > 1.35 { 1u8 } else { 0u8 };
        let idx = self.wh_idx & (WH_K - 1);
        self.wh_sum = self.wh_sum
            .saturating_sub(self.wh_ring[idx])
            .saturating_add(overrun);
        self.wh_ring[idx] = overrun;
        self.wh_idx = (idx + 1) & (WH_K - 1);

        let (aoi_ms, skew_ppm) = if let Some(cap) = s.capture_time_us {
            let est = self.skew.update(cap, s.time_us);
            (est.true_aoi_ms, est.skew_ppm)
        } else {
            let excess = (dt_us - self.nominal_dt_us).max(0.0) * 1e-3;
            self.single_clock_lag_ms = (self.single_clock_lag_ms * 0.96 + excess).min(2000.0);
            (self.single_clock_lag_ms, 0.0)
        };
        let excess_aoi = (aoi_ms - self.cfg.nominal_aoi_ms).max(0.0);
        let emc_p = match s.emc_mhz {
            Some(e) if e.is_finite() && e > 0.0 => {
                crate::types::clamp_f32((1600.0 - e) / 1600.0, 0.0, 1.0)
            }
            _ => 0.0,
        };
        let timing_score = (dt_ratio - 1.0).max(0.0)
            + (self.wh_sum as f32) / 6.0
            + excess_aoi / 25.0
            + 0.5 * emc_p;

        let dt_s = crate::types::clamp_f32(dt_us * 1e-6, 1e-4, 0.05);
        let mut excit = 0.0_f32;
        for (&gyro, &setpoint) in s.gyro_rad_s.iter().zip(s.setpoint_rad_s.iter()) {
            excit += gyro * gyro + setpoint * setpoint;
        }
        excit = sqrtf(excit);

        let mut phase_score = 0.0_f32;
        if self.has_prev_phase {
            for (i, (d_gyro, d_sp)) in self
                .d_gyro_lpf
                .iter_mut()
                .zip(self.d_sp_lpf.iter_mut())
                .enumerate()
            {
                let dg = (s.gyro_rad_s[i] - self.prev_gyro[i]) / dt_s;
                let ds = (s.setpoint_rad_s[i] - self.prev_sp[i]) / dt_s;
                *d_gyro = 0.85 * *d_gyro + 0.15 * dg;
                *d_sp = 0.85 * *d_sp + 0.15 * ds;
            }
            if let Some(pid_sum) = s.applied_pid_sum {
                let mut dot = 0.0_f32;
                let mut nf = 0.0_f32;
                let mut na = 0.0_f32;
                for (i, &ps) in pid_sum.iter().enumerate() {
                    let fresh = self.cfg.pid_kp[i] * (s.setpoint_rad_s[i] - s.gyro_rad_s[i])
                        - self.cfg.pid_kd[i] * self.d_gyro_lpf[i]
                        + self.cfg.pid_kf[i] * self.d_sp_lpf[i];
                    dot += fresh * ps;
                    nf += fresh * fresh;
                    na += ps * ps;
                }
                if nf > 1e-6 && na > 1e-6 && excit > 1.0 {
                    let cos_sim = dot / sqrtf(nf * na);
                    if cos_sim < 0.0 {
                        phase_score += (-cos_sim) * 1.4;
                    }
                }
            }
        }
        self.prev_gyro = s.gyro_rad_s;
        self.prev_sp = s.setpoint_rad_s;
        self.has_prev_phase = true;

        if let (Some(cmd), Some(ideal)) = (s.outer_cmd_xy, s.outer_ideal_xy) {
            let nc = sqrtf(cmd[0] * cmd[0] + cmd[1] * cmd[1]);
            let ni = sqrtf(ideal[0] * ideal[0] + ideal[1] * ideal[1]);
            if nc > 0.25 && ni > 0.25 {
                let cos_o = (cmd[0] * ideal[0] + cmd[1] * ideal[1]) / (nc * ni);
                let rev = if cos_o < 0.0 { -cos_o } else { 0.0 };
                self.outer_rev_ema = 0.90 * self.outer_rev_ema + 0.10 * rev;
                phase_score += 2.2 * self.outer_rev_ema;
            }
        }

        let alpha_m = crate::types::clamp_f32(dt_s / (0.020 + dt_s), 0.01, 0.95);
        let mut m_sum = 0.0_f32;
        let mut m_min = f32::MAX;
        let mut m_max = f32::MIN;
        let mut peak_idx = 0usize;
        for (i, motor) in self.motor_filt.iter_mut().enumerate() {
            let command = crate::types::clamp_f32(s.motors_norm[i], 0.0, 1.0);
            *motor += alpha_m * (command - *motor);
            m_sum += *motor;
            if *motor < m_min {
                m_min = *motor;
            }
            if *motor > m_max {
                m_max = *motor;
                peak_idx = i;
            }
        }
        let m_avg = 0.25 * m_sum;
        let mut plant_score = 0.0_f32;
        if self.warp_has_prev && m_avg > 0.16 {
            let t_br = self.motor_filt[0] * self.cfg.motor_max_thrust_n;
            let t_fr = self.motor_filt[1] * self.cfg.motor_max_thrust_n;
            let t_bl = self.motor_filt[2] * self.cfg.motor_max_thrust_n;
            let t_fl = self.motor_filt[3] * self.cfg.motor_max_thrust_n;
            let tau_x = self.cfg.lever_m * ((t_bl + t_fl) - (t_br + t_fr));
            let tau_y = self.cfg.lever_m * ((t_br + t_bl) - (t_fr + t_fl));
            let tau_z = 0.012 * ((t_br + t_fl) - (t_fr + t_bl));
            let ax = (s.gyro_rad_s[0] - self.warp_prev_gyro[0]) / dt_s;
            let ay = (s.gyro_rad_s[1] - self.warp_prev_gyro[1]) / dt_s;
            let az = (s.gyro_rad_s[2] - self.warp_prev_gyro[2]) / dt_s;
            let r0 = self.cfg.inertia_diag[0] * ax - tau_x;
            let r1 = self.cfg.inertia_diag[1] * ay - tau_y;
            let r2 = self.cfg.inertia_diag[2] * az - tau_z;
            let res_mag = sqrtf(r0 * r0 + r1 * r1 + r2 * r2) / (0.15 + 0.08 * excit);
            if self.warp_active_n < 600 {
                self.warp_active_n += 1;
                let delta = res_mag - self.warp_base_mean;
                self.warp_base_mean += delta / (self.warp_active_n as f32);
                let delta2 = res_mag - self.warp_base_mean;
                self.warp_base_m2 += delta * delta2;
            } else {
                let var = (self.warp_base_m2 / 599.0).max(0.04);
                let z = (res_mag - self.warp_base_mean) / sqrtf(var);
                if z > 2.2 {
                    plant_score = crate::types::clamp_f32((z - 2.2) / 3.0, 0.0, 8.0);
                }
            }
        }
        self.warp_prev_gyro = s.gyro_rad_s;
        self.warp_has_prev = true;

        let asymmetry = m_avg > 0.10
            && m_max > 1.42 * m_avg
            && (m_max - m_min) > 0.09
            && excit < 1.2;
        if asymmetry && self.asym_peak_idx == Some(peak_idx) {
            self.asym_elapsed_us = self.asym_elapsed_us.saturating_add(dt_us as u64);
        } else if asymmetry {
            self.asym_peak_idx = Some(peak_idx);
            self.asym_elapsed_us = dt_us as u64;
        } else {
            self.asym_peak_idx = None;
            self.asym_elapsed_us = 0;
        }
        let asym_trip = self.asym_elapsed_us >= 450_000;

        let extreme_motors = m_max > 0.55 && m_min < 0.02;
        if extreme_motors {
            self.extreme_elapsed_us = self.extreme_elapsed_us.saturating_add(dt_us as u64);
        } else {
            self.extreme_elapsed_us = 0;
        }
        let plant_trip = (self.warp_active_n >= 600 && plant_score >= 2.85)
            || self.extreme_elapsed_us >= 25_000;
        if plant_trip {
            plant_score = plant_score.max(3.5);
        }

        let combined = timing_score + phase_score + plant_score;
        self.block_elapsed_us = self.block_elapsed_us.saturating_add(dt_us as u64);
        self.block_score_sum += combined.min(50.0);
        self.block_excit_sum += excit.min(40.0);
        self.block_samples = self.block_samples.saturating_add(1);

        if self.block_elapsed_us >= 25_000 && self.block_samples > 0 {
            let b_mean = self.block_score_sum / (self.block_samples as f32);
            let b_ex = self.block_excit_sum / (self.block_samples as f32);
            self.block_elapsed_us = 0;
            self.block_score_sum = 0.0;
            self.block_excit_sum = 0.0;
            self.block_samples = 0;

            if self.calib_n < 20 {
                self.calib_n += 1;
                if b_mean < 2.5 {
                    let delta = b_mean - self.calib_mean;
                    self.calib_mean += delta / (self.calib_n as f32);
                    let delta2 = b_mean - self.calib_mean;
                    self.calib_m2 += delta * delta2;
                }
            } else {
                let var = (self.calib_m2 / 19.0).max(0.09);
                let sigma = sqrtf(var) * (1.0 + 0.08 * b_ex);
                let mu0 = self.calib_mean.max(0.32) + 0.04 * b_ex;
                let z = crate::types::clamp_f32((b_mean - mu0) / sigma, -3.0, 8.0);
                let e1 = expf(0.35 * z - 0.5 * 0.35 * 0.35);
                let e2 = expf(0.75 * z - 0.5 * 0.75 * 0.75);
                let e3 = expf(1.35 * z - 0.5 * 1.35 * 1.35);
                let e_val = crate::types::clamp_f32((e1 + e2 + e3) / 3.0, 0.05, 500.0);
                self.sr_wealth = (e_val * (1.0 + self.sr_wealth)).min(1.0e9);
                if e_val < 0.75 {
                    self.clean_streak = self.clean_streak.saturating_add(1);
                    if self.clean_streak >= 20 {
                        self.sr_wealth *= 0.25;
                    }
                } else {
                    self.clean_streak = 0;
                }
                if self.sr_wealth >= self.cfg.arl_threshold_b {
                    self.alarm_active = true;
                } else if self.clean_streak >= 20
                    && self.sr_wealth < 0.25 * self.cfg.arl_threshold_b
                {
                    self.alarm_active = false;
                }
            }
        }

        let heartbeat_silence =
            s.capture_time_us.is_none() && s.heartbeat_gap_ms >= 180.0;
        if plant_trip || asym_trip || heartbeat_silence {
            self.alarm_active = true;
        }
        let root_cause = if heartbeat_silence {
            RootCause::HeartbeatSilence
        } else if asym_trip || plant_trip {
            RootCause::ActuatorPlantFault
        } else if !self.alarm_active {
            if excit > 3.5 {
                RootCause::NominalDynamic
            } else {
                RootCause::Nominal
            }
        } else {
            let t_act = timing_score >= 0.75 || aoi_ms >= 25.0 || phase_score >= 0.75;
            let p_act = plant_score >= 0.90;
            match (t_act, p_act) {
                (true, true) => RootCause::CompoundFault,
                (true, false) => RootCause::TimingStaleDrift,
                (false, true) => RootCause::ActuatorPlantFault,
                (false, false) => {
                    if plant_score > timing_score {
                        RootCause::ActuatorPlantFault
                    } else {
                        RootCause::TimingStaleDrift
                    }
                }
            }
        };

        GuardVerdict {
            time_us: s.time_us,
            aoi_ms,
            sr_wealth: self.sr_wealth,
            timing_score,
            phase_score,
            plant_score,
            combined_score: combined,
            clock_skew_ppm: skew_ppm,
            root_cause,
            alarm: self.alarm_active,
        }
    }

    pub fn step_mekf(&mut self, s: MekfSample) -> MekfOutput {
        let clk = self.mekf_skew.update(s.capture_us, s.rx_us);
        let dt = match self.mekf_prev_capture_us {
            Some(prev) => crate::types::clamp_f32(
                (s.capture_us.saturating_sub(prev) as f32) * 1e-6,
                1e-4,
                0.05,
            ),
            None => crate::types::clamp_f32(self.cfg.mekf_dt_s, 1e-4, 0.05),
        };
        self.mekf_prev_capture_us = Some(s.capture_us);

        let omega = [
            s.gyro_rad_s[0] - self.b_hat[0],
            s.gyro_rad_s[1] - self.b_hat[1],
            s.gyro_rad_s[2] - self.b_hat[2],
        ];
        self.q_hat = quat_normalize(quat_propagate(self.q_hat, omega, dt));
        let q_bias = self.cfg.mekf_bias_sigma * self.cfg.mekf_bias_sigma * dt;
        for (p, b) in self.p_diag.iter_mut().zip(self.b_diag.iter_mut()) {
            *p = crate::types::clamp_f32(*p + (0.0026 * 0.0026) * dt, 1e-6, 0.5);
            *b = crate::types::clamp_f32(*b + q_bias, 1e-7, 1.0);
        }

        if s.is_skipped_preint {
            self.mekf_preint_count = self.mekf_preint_count.saturating_add(1);
            return MekfOutput {
                q_hat: self.q_hat,
                b_hat: self.b_hat,
                cov_packed6: [
                    self.p_diag[0],
                    0.0,
                    0.0,
                    self.p_diag[1],
                    0.0,
                    self.p_diag[2],
                ],
                aoi_ms: clk.true_aoi_ms,
                preint_count: self.mekf_preint_count,
            };
        }

        let anorm = sqrtf(
            s.accel_mps2[0] * s.accel_mps2[0]
                + s.accel_mps2[1] * s.accel_mps2[1]
                + s.accel_mps2[2] * s.accel_mps2[2],
        );
        let gyro_norm = sqrtf(
            s.gyro_rad_s[0] * s.gyro_rad_s[0]
                + s.gyro_rad_s[1] * s.gyro_rad_s[1]
                + s.gyro_rad_s[2] * s.gyro_rad_s[2],
        );
        if anorm > 1e-3 && anorm.is_finite() && gyro_norm.is_finite() {
            let a_meas = [
                s.accel_mps2[0] / anorm,
                s.accel_mps2[1] / anorm,
                s.accel_mps2[2] / anorm,
            ];
            let g_pred = quat_rotate_inv(self.q_hat, [0.0, 0.0, 1.0]);
            let err = cross3(a_meas, g_pred);
            let r_acc = 8.0 + 80.0 * (anorm - 9.81) * (anorm - 9.81)
                + 20.0 * gyro_norm * gyro_norm;
            for (i, p) in self.p_diag.iter_mut().enumerate() {
                let k = *p / (*p + r_acc);
                let dtheta = k * err[i];
                *p = ((1.0 - k) * *p).max(1e-6);
                self.q_hat = quat_integrate_body(
                    self.q_hat,
                    if i == 0 {
                        [dtheta, 0.0, 0.0]
                    } else if i == 1 {
                        [0.0, dtheta, 0.0]
                    } else {
                        [0.0, 0.0, dtheta]
                    },
                );
            }
        }

        if let Some(mag) = s.mag_body {
            let mag_norm = sqrtf(mag[0] * mag[0] + mag[1] * mag[1] + mag[2] * mag[2]);
            if mag_norm > 1e-6 && mag_norm.is_finite() {
                let mag_meas = [mag[0] / mag_norm, mag[1] / mag_norm, mag[2] / mag_norm];
                let mag_pred = quat_rotate_inv(self.q_hat, [1.0, 0.0, 0.0]);
                let mag_err = cross3(mag_meas, mag_pred);
                let mut dtheta = [0.0_f32; 3];
                for (i, p) in self.p_diag.iter_mut().enumerate() {
                    let k = *p / (*p + 0.08);
                    dtheta[i] = k * mag_err[i];
                    *p = ((1.0 - k) * *p).max(1e-6);
                }
                self.q_hat = quat_integrate_body(self.q_hat, dtheta);
            }
        }

        self.mekf_preint_count = 0;
        MekfOutput {
            q_hat: quat_normalize(self.q_hat),
            b_hat: self.b_hat,
            cov_packed6: [
                self.p_diag[0],
                0.0,
                0.0,
                self.p_diag[1],
                0.0,
                self.p_diag[2],
            ],
            aoi_ms: clk.true_aoi_ms,
            preint_count: 0,
        }
    }

    pub fn step_recovery(&self, inp: RecoveryInput) -> RecoveryCmd {
        if !inp.engage {
            return RecoveryCmd {
                engaged: false,
                accel_xy: inp.nominal_accel_xy,
                lift_margin: 1.0,
                barrier_value: inp.corridor_half_width_m - inp.pos_err_xy[1].abs(),
            };
        }

        let finite_or_zero = |x: f32| if x.is_finite() { x } else { 0.0 };
        let gravity = if inp.gravity_mps2.is_finite() {
            crate::types::clamp_f32(inp.gravity_mps2, 1.0, 100.0)
        } else {
            9.81
        };
        let tilt = if inp.max_tilt_rad.is_finite() {
            crate::types::clamp_f32(inp.max_tilt_rad, 0.1, 0.58)
        } else {
            0.1
        };
        let a_max = gravity * tanf(tilt);
        let age_s = crate::types::clamp_f32(finite_or_zero(inp.aoi_ms) * 1e-3, 0.0, 2.0);
        let y = crate::types::clamp_f32(finite_or_zero(inp.pos_err_xy[1]), -1.0e6, 1.0e6);
        let vy = crate::types::clamp_f32(finite_or_zero(inp.vel_xy[1]), -1.0e6, 1.0e6);
        let half_width =
            crate::types::clamp_f32(finite_or_zero(inp.corridor_half_width_m), 0.0, 1.0e6);
        let wall_width = (2.0 * half_width).max(1e-4);
        let predicted_y = y + vy * age_s;
        let wall_fraction = crate::types::clamp_f32(
            (fabsf(predicted_y) - 0.45 * wall_width) / (0.55 * wall_width),
            0.0,
            1.0,
        );
        let wall_sign = if predicted_y >= 0.0 { 1.0 } else { -1.0 };
        let wall_boost = wall_sign * 9.5 * wall_fraction;
        let mut ay = -11.0 * y - 6.5 * vy - wall_boost;
        let mut ax = crate::types::clamp_f32(finite_or_zero(inp.nominal_accel_xy[0]), -1.0e6, 1.0e6);
        if wall_fraction > 0.0 {
            let vx = crate::types::clamp_f32(finite_or_zero(inp.vel_xy[0]), -1.0e6, 1.0e6);
            ax = -3.0 * vx.max(0.0);
        }

        ay = crate::types::clamp_f32(ay, -a_max, a_max);
        let ax_rem = sqrtf((a_max * a_max - ay * ay).max(0.0));
        ax = crate::types::clamp_f32(ax, -ax_rem, ax_rem);
        let mag = sqrtf(ax * ax + ay * ay);
        let barrier_value = half_width - fabsf(y);
        RecoveryCmd {
            engaged: true,
            accel_xy: [ax, ay],
            lift_margin: gravity / sqrtf(gravity * gravity + mag * mag),
            barrier_value,
        }
    }
}
