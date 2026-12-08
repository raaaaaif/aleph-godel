#!/usr/bin/env python3
"""Real Betaflight 2026.6.1 8 kHz Lockstep SITL + 3-Gate Corridor + Elodin TruthCourseReferee.

Invoked via:
    GODEL_SPEC_JSON='...' GODEL_OUT_JSON='...' <ELODIN_PYTHON> tcb/sitl_runner.py run
"""

import collections
import json
import math
import os
import shutil
import subprocess
import sys
import time
import typing as ty
from dataclasses import field
from pathlib import Path

import elodin as el
import jax
import jax.numpy as jnp
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tcb.config import ALEPH_MARGIN_ROOT, BETAFLIGHT_SITL_ELF, UPSTREAM_BF_SITL
from tcb.ffi_client import RustAlephKernel

if str(UPSTREAM_BF_SITL) not in sys.path:
    sys.path.insert(0, str(UPSTREAM_BF_SITL))

from comms import BetaflightSyncBridge, RCPacket, build_fdm_from_components
from config import DroneConfig
from controls import SemanticControl, semantic_to_rc
from course import Course, Gate, SINGLE_GATE_INNER_SIZE_M
from course_referee import TruthCourseReferee
from sensors import IMU, SensorDataBuffer, create_sensor_system
from sim import (
    BodyDrag,
    BodyThrust,
    Drone,
    MotorCommand,
    MotorThrust,
    SimTime,
    create_body_thrust_system,
    create_drag_system,
)

ExternalWind = ty.Annotated[
    jax.Array,
    el.Component(
        "external_wind",
        el.ComponentType(el.PrimitiveType.F64, (3,)),
        metadata={"element_names": "fx,fy,fz", "external_control": "true", "priority": 105},
    ),
]

MotorHealth = ty.Annotated[
    jax.Array,
    el.Component(
        "motor_health",
        el.ComponentType(el.PrimitiveType.F64, (4,)),
        metadata={"element_names": "BR,FR,BL,FL", "external_control": "true", "priority": 104},
    ),
]


@el.dataclass
class GodelAugment(el.Archetype):
    external_wind: ExternalWind = field(default_factory=lambda: jnp.zeros(3))
    motor_health: MotorHealth = field(default_factory=lambda: jnp.ones(4))


def create_health_motor_dynamics(cfg: DroneConfig):
    dt = cfg.dt
    tau = cfg.motor_time_constant
    max_thrust = cfg.motor_max_thrust
    alpha = dt / (tau + dt)

    @el.map
    def motor_dyn(cmd: MotorCommand, health: MotorHealth, thrust: MotorThrust) -> MotorThrust:
        target = jnp.clip(cmd, 0.0, 1.0) * max_thrust * health
        return thrust + alpha * (target - thrust)

    return motor_dyn


def create_wind_apply_forces(cfg: DroneConfig):
    gravity_vec = jnp.array([0.0, 0.0, -cfg.gravity])
    angular_drag = cfg.angular_drag

    @el.map
    def apply_forces(
        thrust: BodyThrust,
        drag: BodyDrag,
        wind: ExternalWind,
        pos: el.WorldPos,
        vel: el.WorldVel,
        inertia: el.Inertia,
        force: el.Force,
    ) -> el.Force:
        quat = pos.angular()
        world_thrust = quat @ thrust
        gravity_force = el.SpatialForce(linear=gravity_vec * inertia.mass())
        drag_force = el.SpatialForce(linear=drag)
        wind_force = el.SpatialForce(linear=wind)
        omega = vel.angular()
        omega_mag = jnp.linalg.norm(omega)
        angular_drag_force = el.SpatialForce(torque=-angular_drag * omega_mag * omega)
        return force + world_thrust + gravity_force + drag_force + wind_force + angular_drag_force

    return apply_forces


def create_ground_contact(cfg: DroneConfig):
    ground_z = cfg.ground_level + 0.05

    @el.map
    def ground_contact(pos: el.WorldPos, vel: el.WorldVel, force: el.Force) -> tuple[el.WorldPos, el.WorldVel]:
        p = pos.linear()
        v = vel.linear()
        q = pos.angular()
        w = vel.angular()
        on_ground = p[2] < ground_z
        new_z = jnp.where(on_ground, ground_z, p[2])
        new_vz = jnp.where(on_ground & (v[2] < 0.0), 0.0, v[2])
        new_vx = jnp.where(on_ground, v[0] * 0.5, v[0])
        new_vy = jnp.where(on_ground, v[1] * 0.5, v[1])
        new_w = jnp.where(on_ground, w * 0.5, w)
        return (
            el.SpatialTransform(angular=q, linear=jnp.array([p[0], p[1], new_z])),
            el.SpatialMotion(angular=new_w, linear=jnp.array([new_vx, new_vy, new_vz])),
        )

    return ground_contact


def create_time_step(cfg: DroneConfig):
    dt = cfg.dt

    @el.map
    def step_time(t: SimTime) -> SimTime:
        return t + dt

    return step_time


def quat_xyzw_to_euler(q: np.ndarray) -> tuple[float, float, float]:
    qx, qy, qz, qw = float(q[0]), float(q[1]), float(q[2]), float(q[3])
    roll = math.atan2(2.0 * (qw * qx + qy * qz), 1.0 - 2.0 * (qx * qx + qy * qy))
    sinp = max(-1.0, min(1.0, 2.0 * (qw * qy - qz * qx)))
    pitch = math.asin(sinp)
    yaw = math.atan2(2.0 * (qw * qz + qx * qy), 1.0 - 2.0 * (qy * qy + qz * qz))
    return roll, pitch, yaw


def accel_to_betaflight_sticks(
    ax_w: float,
    ay_w: float,
    thr_cmd: float,
    yaw: float,
    yaw_rate: float,
    max_tilt_rad: float = math.radians(30.0),
) -> SemanticControl:
    c, s = math.cos(yaw), math.sin(yaw)
    ax_b = c * ax_w + s * ay_w
    ay_b = -s * ax_w + c * ay_w
    g = 9.81
    bf_angle_full_rad = math.radians(55.0)
    pitch_rad = float(np.clip(math.atan2(ax_b, g), -max_tilt_rad, max_tilt_rad))
    roll_rad = float(np.clip(math.atan2(-ay_b, g), -max_tilt_rad, max_tilt_rad))
    pitch_stick = float(np.clip(pitch_rad / bf_angle_full_rad, -0.65, 0.65))
    roll_stick = float(np.clip(roll_rad / bf_angle_full_rad, -0.65, 0.65))
    yaw_err = math.atan2(math.sin(-yaw), math.cos(-yaw))
    yaw_stick = float(np.clip(-0.45 * yaw_err + 0.12 * yaw_rate, -0.25, 0.25))
    return SemanticControl(
        roll=roll_stick,
        pitch=pitch_stick,
        throttle=thr_cmd,
        yaw=yaw_stick,
        armed=True,
        angle_mode=True,
    )


def main() -> int:
    spec = json.loads(os.environ.get("GODEL_SPEC_JSON", '{"id":"smoke"}'))
    out_json_path = Path(os.environ.get("GODEL_OUT_JSON", str(REPO_ROOT / "evidence/sitl_smoke.json")))

    scenario_id = str(spec["id"])
    duration_s = float(spec.get("duration_s", 15.5))
    fault_mode = str(spec.get("fault_mode", "fifo_rescued"))
    stall1_start_s = float(spec.get("stall1_start_s", 10.2))
    stall1_ms = float(spec.get("stall1_ms", 500.0))
    stall2_start_s = float(spec.get("stall2_start_s", -1.0))
    stall2_ms = float(spec.get("stall2_ms", 0.0))
    gust_start_s = float(spec.get("gust_start_s", 10.2))
    gust_duration_s = float(spec.get("gust_duration_s", 1.8))
    gust_force_n = float(spec.get("gust_force_n", 1.65))
    gust_x_n = float(spec.get("gust_x_n", 0.0))
    mass_scale = float(spec.get("mass_scale", 1.0))
    thrust_scale = float(spec.get("thrust_scale", 1.0))
    motor0_scale = float(spec.get("motor0_scale", 1.0))
    motor0_onset_s = float(spec.get("motor0_onset_s", 10.2))
    clock_skew_ppm = float(spec.get("clock_skew_ppm", 0.0))
    cruise_vx = float(spec.get("cruise_vx", 2.1))
    gate_y_offset = float(spec.get("gate_y_offset", 0.0))
    arl_b = float(spec.get("arl_b", 120.0))
    record_trace = bool(spec.get("record_trace", False))

    corridor_half_m = SINGLE_GATE_INNER_SIZE_M * 0.5
    cfg = DroneConfig(
        mass=0.8 * mass_scale,
        inertia_diagonal=np.array([0.0025, 0.0025, 0.0040]) * mass_scale,
        motor_max_thrust=15.0 * thrust_scale,
        simulation_rate=8000.0,
        simulation_time=duration_s,
        sensor_noise=True,
    )
    cfg.set_as_global()

    work_dir = REPO_ROOT / "saved_dbs" / f"sitl_run_{scenario_id}"
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    eeprom_src = ALEPH_MARGIN_ROOT / "sitl/eeprom.bin"
    if eeprom_src.exists():
        shutil.copy2(eeprom_src, work_dir / "eeprom.bin")

    course = Course(
        name="c1_straight_3gate",
        gates=(
            Gate(index=0, center=(8.0, gate_y_offset, 1.8), yaw=0.0, inner_size=SINGLE_GATE_INNER_SIZE_M),
            Gate(index=1, center=(15.0, gate_y_offset, 1.8), yaw=0.0, inner_size=SINGLE_GATE_INNER_SIZE_M),
            Gate(index=2, center=(22.0, gate_y_offset, 1.8), yaw=0.0, inner_size=SINGLE_GATE_INNER_SIZE_M),
        ),
    )

    world = el.World()
    world.spawn(
        [
            el.Body(
                world_pos=el.SpatialTransform(
                    angular=el.Quaternion(jnp.array(cfg.initial_quaternion)),
                    linear=jnp.array(cfg.initial_position),
                ),
                world_vel=el.SpatialMotion(
                    angular=jnp.array(cfg.initial_angular_velocity),
                    linear=jnp.array(cfg.initial_velocity),
                ),
                inertia=el.SpatialInertia(
                    mass=cfg.mass,
                    inertia=jnp.array(cfg.inertia_diagonal),
                ),
            ),
            Drone(),
            GodelAugment(),
            IMU(),
        ],
        name="drone",
    )

    world.recipe(
        el.s10.PyRecipe.process(
            name="Betaflight SITL",
            cmd=str(BETAFLIGHT_SITL_ELF),
            cwd=str(work_dir),
        )
    )

    dynamics = (
        create_health_motor_dynamics(cfg)
        | create_body_thrust_system(cfg)
        | create_drag_system(cfg)
        | el.six_dof(sys=create_wind_apply_forces(cfg))
        | create_ground_contact(cfg)
        | create_time_step(cfg)
        | create_sensor_system(cfg)
    )

    bridge = BetaflightSyncBridge(timeout_ms=150)
    sensor_buf = SensorDataBuffer()
    kernel = RustAlephKernel(sample_hz=100.0, arl_b=arl_b, mekf_dt_s=0.01)
    referee = TruthCourseReferee(max_sample_gap_s=0.02)

    guidance_period = 80  # 100 Hz companion guidance at 8 kHz physics
    max_ticks = cfg.total_sim_ticks
    obs_queue: collections.deque[tuple[float, np.ndarray, np.ndarray, float, float]] = collections.deque()

    st: dict[str, ty.Any] = {
        "bridge_ok": False,
        "t0_wall": time.monotonic(),
        "motors": np.zeros(4),
        "rc_cmd": semantic_to_rc(SemanticControl.safe()),
        "max_abs_y": 0.0,
        "max_z_m": 0.0,
        "max_tilt_deg": 0.0,
        "max_speed_mps": 0.0,
        "wall_breach": False,
        "wall_impact_s": None,
        "first_alarm_s": None,
        "max_aoi_ms": 0.0,
        "max_sr_wealth": 0.0,
        "max_plant_score": 0.0,
        "cause_counts": [0] * 7,
        "gates_passed": 0,
        "prev_x": 0.0,
        "referee_envelope_breached": False,
        "recovery_ticks": 0,
        "nominal_perturbed": False,
        "trace": [],
        "last_cov": [0.04, 0.0, 0.0, 0.04, 0.0, 0.04],
    }

    def in_stall(t_s: float) -> bool:
        if fault_mode in ("none", "motor_fault"):
            return False
        s1 = stall1_ms > 0.0 and stall1_start_s <= t_s < (stall1_start_s + stall1_ms * 1e-3)
        s2 = stall2_start_s > 0.0 and stall2_ms > 0.0 and stall2_start_s <= t_s < (stall2_start_s + stall2_ms * 1e-3)
        return s1 or s2

    def post_step(tick: int, ctx: el.StepContext) -> None:
        t_s = tick * cfg.dt

        if not st["bridge_ok"]:
            bridge.start()
            deadline = time.monotonic() + 12.0
            fdm0 = build_fdm_from_components(
                np.array(list(cfg.initial_quaternion) + list(cfg.initial_position)),
                np.zeros(6),
                np.array([0.0, 0.0, 9.81]),
                np.zeros(3),
                0.0,
            )
            rc0 = RCPacket(timestamp=0.0)
            rc0.channels[:6] = np.array([1500, 1500, 1000, 1500, 1000, 1800], dtype=np.uint16)
            while time.monotonic() < deadline:
                try:
                    m = bridge.step(fdm0, rc0, timeout_ms=100)
                    st["motors"] = m
                    st["bridge_ok"] = True
                    st["t0_wall"] = time.monotonic()
                    break
                except TimeoutError:
                    time.sleep(0.05)
            if not st["bridge_ok"]:
                raise RuntimeError("Betaflight SITL UDP handshake timed out")

        batch = ctx.component_batch_operation(
            reads=["drone.world_pos", "drone.world_vel", "drone.accel", "drone.gyro"]
        )
        pos_raw = np.asarray(batch["drone.world_pos"], dtype=np.float64)
        vel_raw = np.asarray(batch["drone.world_vel"], dtype=np.float64)
        accel = np.asarray(batch["drone.accel"], dtype=np.float64)
        gyro = np.asarray(batch["drone.gyro"], dtype=np.float64)

        quat = pos_raw[:4]
        pos = pos_raw[4:7]
        ang_vel = vel_raw[:3]
        lin_vel = vel_raw[3:6]
        roll, pitch, yaw = quat_xyzw_to_euler(quat)
        tilt_deg = math.degrees(math.acos(max(-1.0, min(1.0, math.cos(roll) * math.cos(pitch)))))
        speed = float(np.linalg.norm(lin_vel))

        gust_active = gust_start_s <= t_s < (gust_start_s + gust_duration_s)
        wind_vec = np.array([gust_x_n if gust_active else 0.0, gust_force_n if gust_active else 0.0, 0.0], dtype=np.float64)
        m_health = np.ones(4, dtype=np.float64)
        if motor0_scale < 0.999 and t_s >= motor0_onset_s:
            m_health[0] = motor0_scale

        ctx.write_component("drone.external_wind", wind_vec)
        ctx.write_component("drone.motor_health", m_health)

        if t_s >= 8.0:
            if float(pos[2]) > st["max_z_m"]:
                st["max_z_m"] = float(pos[2])
            y_err = abs(float(pos[1]) - gate_y_offset)
            if y_err > st["max_abs_y"]:
                st["max_abs_y"] = y_err
            if y_err >= corridor_half_m:
                st["wall_breach"] = True
                if st["wall_impact_s"] is None:
                    st["wall_impact_s"] = t_s
            if tilt_deg > st["max_tilt_deg"]:
                st["max_tilt_deg"] = tilt_deg
            if speed > st["max_speed_mps"]:
                st["max_speed_mps"] = speed
            if tilt_deg > 35.0 or pos[2] > 4.0:
                st["referee_envelope_breached"] = True

            px = float(pos[0])
            if st["gates_passed"] < len(course.gates):
                g = course.gates[st["gates_passed"]]
                if st["prev_x"] < g.center[0] <= px:
                    if abs(float(pos[1]) - g.center[1]) < g.inner_size * 0.5 and abs(float(pos[2]) - g.center[2]) < g.inner_size * 0.5:
                        st["gates_passed"] += 1
            st["prev_x"] = px

        if t_s >= 5.0 and tick % 16 == 0:
            referee.observe_truth(
                t_s, pos_raw, vel_raw, st["rc_cmd"], st["motors"],
                lockstep_response=True, race_complete=(st["gates_passed"] >= 3), guidance_fault=False,
            )

        if t_s < 5.0:
            st["rc_cmd"] = semantic_to_rc(SemanticControl.safe())
        elif t_s < 5.8:
            st["rc_cmd"] = semantic_to_rc(
                SemanticControl(roll=0.0, pitch=0.0, throttle=0.0, yaw=0.0, armed=True, angle_mode=True)
            )
        elif tick % guidance_period == 0:
            obs_queue.append((t_s, pos.copy(), lin_vel.copy(), yaw, float(ang_vel[2])))
            if not in_stall(t_s) and obs_queue:
                if fault_mode in ("fifo", "fifo_rescued"):
                    obs_t, obs_pos, obs_vel, obs_yaw, obs_yr = obs_queue.popleft()
                else:
                    obs_t, obs_pos, obs_vel, obs_yaw, obs_yr = obs_queue[-1]
                    obs_queue.clear()

                z_ref = 1.8 if t_s >= 7.8 else min(1.8, max(0.05, (t_s - 5.8) * 0.9))
                thr_cmd = float(np.clip(0.145 + 0.085 * (z_ref - float(obs_pos[2])) - 0.095 * float(obs_vel[2]), 0.08, 0.58))
                vx_ref = cruise_vx if t_s >= 8.2 else 0.0
                ax_nom = float(np.clip(1.45 * (vx_ref - float(obs_vel[0])), -3.5, 3.5))
                y_err_obs = float(obs_pos[1]) - gate_y_offset
                ay_nom = float(np.clip(-3.80 * y_err_obs - 2.90 * float(obs_vel[1]), -6.0, 6.0))

                y_err_live = float(pos[1]) - gate_y_offset
                ax_ideal = float(np.clip(1.45 * (vx_ref - float(lin_vel[0])), -3.5, 3.5))
                ay_ideal = float(np.clip(-3.80 * y_err_live - 2.90 * float(lin_vel[1]), -6.0, 6.0))

                cap_us = int(obs_t * 1e6)
                rx_us = int(t_s * 1e6 * (1.0 + clock_skew_ppm * 1e-6))
                verdict = kernel.step_guard(
                    time_us=rx_us,
                    capture_us=cap_us,
                    gyro=(float(gyro[0]), float(gyro[1]), float(gyro[2])),
                    setpoint=(0.0, 0.0, 0.0),
                    motors=(float(st["motors"][0]), float(st["motors"][1]), float(st["motors"][2]), float(st["motors"][3])),
                    outer_cmd=(ax_nom, ay_nom),
                    outer_ideal=(ax_ideal, ay_ideal),
                    emc_mhz=665.0 if (t_s - obs_t) > 0.04 else 2133.0,
                    heartbeat_gap_ms=max(10.0, (t_s - obs_t) * 1000.0),
                )
                mekf_out = kernel.step_mekf(
                    capture_us=cap_us,
                    rx_us=rx_us,
                    gyro=(float(gyro[0]), float(gyro[1]), float(gyro[2])),
                    accel=(float(accel[0]), float(accel[1]), float(accel[2])),
                    mag=None,
                    is_skipped=False,
                )
                st["last_cov"] = [float(mekf_out.cov_packed6[i]) for i in range(6)]

                if verdict.aoi_ms > st["max_aoi_ms"]:
                    st["max_aoi_ms"] = float(verdict.aoi_ms)
                if verdict.sr_wealth > st["max_sr_wealth"]:
                    st["max_sr_wealth"] = float(verdict.sr_wealth)
                if verdict.plant_score > st["max_plant_score"]:
                    st["max_plant_score"] = float(verdict.plant_score)
                if verdict.alarm and t_s >= 7.0:
                    if st["first_alarm_s"] is None:
                        st["first_alarm_s"] = t_s
                    st["cause_counts"][min(6, int(verdict.root_cause))] += 1

                engage = (fault_mode == "fifo_rescued") and bool(verdict.alarm) and (t_s >= 8.0)
                rec = kernel.step_recovery(
                    engage=engage,
                    root_cause=int(verdict.root_cause),
                    aoi_ms=float(verdict.aoi_ms),
                    sr_wealth=float(verdict.sr_wealth),
                    plant_score=float(verdict.plant_score),
                    pos_err_xy=(0.0, y_err_live if engage else y_err_obs),
                    vel_xy=(float(lin_vel[0]), float(lin_vel[1])),
                    nominal_accel_xy=(ax_nom, ay_nom),
                    corridor_half_m=corridor_half_m,
                    gravity_mps2=9.81,
                    max_tilt_rad=0.52,
                )
                if not engage and (abs(rec.ax - ax_nom) > 1e-5 or abs(rec.ay - ay_nom) > 1e-5):
                    st["nominal_perturbed"] = True
                if rec.engaged:
                    st["recovery_ticks"] += 1

                st["rc_cmd"] = semantic_to_rc(
                    accel_to_betaflight_sticks(
                        float(rec.ax), float(rec.ay), thr_cmd, float(yaw), float(ang_vel[2])
                    )
                )

                if record_trace and (tick // guidance_period) % 2 == 0 and len(st["trace"]) < 900:
                    st["trace"].append(
                        {
                            "t_s": round(t_s, 4),
                            "pos": [round(float(pos[i]), 4) for i in range(3)],
                            "quat": [round(float(quat[i]), 5) for i in range(4)],
                            "vel": [round(float(lin_vel[i]), 4) for i in range(3)],
                            "wind": [round(float(wind_vec[i]), 4) for i in range(3)],
                            "motors": [round(float(st["motors"][i]), 4) for i in range(4)],
                            "aoi_ms": round(float(verdict.aoi_ms), 3),
                            "sr_wealth": round(min(float(verdict.sr_wealth), 1e6), 3),
                            "plant_score": round(float(verdict.plant_score), 3),
                            "root_cause": int(verdict.root_cause),
                            "alarm": bool(verdict.alarm),
                            "rec_xy": [round(float(rec.ax), 3), round(float(rec.ay), 3)],
                            "barrier": round(float(rec.barrier_value), 4),
                            "cov6": [round(x, 6) for x in st["last_cov"]],
                        }
                    )

        sensor_buf.update(
            world_pos=pos_raw, world_vel=vel_raw, accel=accel, gyro=gyro, timestamp=t_s, copy=False
        )
        fdm = sensor_buf.build_fdm()
        rc_pkt = RCPacket(timestamp=t_s)
        rc = st["rc_cmd"]
        rc_pkt.channels[0] = rc.roll
        rc_pkt.channels[1] = rc.pitch
        rc_pkt.channels[2] = rc.throttle
        rc_pkt.channels[3] = rc.yaw
        rc_pkt.channels[4] = rc.arm
        rc_pkt.channels[5] = rc.mode

        try:
            st["motors"] = bridge.step(fdm, rc_pkt)
        except TimeoutError:
            st["motors"] = st["motors"]
        ctx.write_component("drone.motor_command", st["motors"].astype(np.float64))

        if tick == max_ticks - 1:
            bridge.stop()
            ctx.stop_recipes()

    db_dir = work_dir / "elodin_db"
    try:
        world.run(
            dynamics,
            simulation_rate=cfg.pid_rate,
            generate_real_time=True,
            max_ticks=max_ticks,
            post_step=post_step,
            db_path=str(db_dir),
            interactive=False,
        )
    finally:
        bridge.stop()
        kernel.close()

    if bridge.step_count == 0:
        return 0
    if bridge.step_count < int(0.90 * max_ticks):
        raise RuntimeError(
            f"SITL aborted early: sync_steps={bridge.step_count} < 90% of {max_ticks}"
        )

    cause_names = [
        "NOMINAL",
        "NOMINAL_DYNAMIC",
        "TIMING_STALE_DRIFT",
        "ACTUATOR_PLANT_FAULT",
        "COMPOUND_FAULT",
        "HEARTBEAT_SILENCE",
        "INVALID_INPUT",
    ]
    dom_i = 0
    best_c = 0
    for idx in range(2, 7):
        if st["cause_counts"][idx] > best_c:
            best_c = st["cause_counts"][idx]
            dom_i = idx

    flight_verified = st["max_z_m"] > 0.8 and st["max_speed_mps"] > 0.8
    margin_m = corridor_half_m - st["max_abs_y"]
    if not flight_verified:
        utility = 0.0
        passed = False
    elif fault_mode == "none":
        fa = 1.0 if st["first_alarm_s"] is not None else 0.0
        utility = max(0.0, (1.0 - 0.8 * fa) * (1.0 if not st["wall_breach"] else 0.2))
        passed = (st["first_alarm_s"] is None) and (not st["wall_breach"]) and (not st["nominal_perturbed"])
    elif fault_mode == "motor_fault":
        cause_ok = cause_names[dom_i] in ("ACTUATOR_PLANT_FAULT", "COMPOUND_FAULT")
        utility = (0.7 if cause_ok else 0.2 if st["first_alarm_s"] is not None else 0.0) + (0.3 if not st["wall_breach"] else 0.0)
        passed = cause_ok and (not st["wall_breach"])
    else:
        clear_bonus = 0.45 if (not st["wall_breach"] and not st["referee_envelope_breached"]) else 0.0
        margin_term = 0.35 * max(0.0, min(1.0, (1.75 - st["max_abs_y"]) / 1.15))
        tilt_term = 0.10 * max(0.0, min(1.0, (40.0 - st["max_tilt_deg"]) / 20.0))
        gate_term = 0.10 * min(1.0, st["gates_passed"] / 3.0)
        utility = max(0.0, min(1.0, clear_bonus + margin_term + tilt_term + gate_term))
        passed = (not st["wall_breach"]) and (not st["referee_envelope_breached"]) and (not st["nominal_perturbed"])

    out = {
        "provenance": "betaflight_2026_6_1_lockstep_measured",
        "id": scenario_id,
        "fault_mode": fault_mode,
        "passed": passed,
        "utility": round(utility, 6),
        "sync_steps": int(bridge.step_count),
        "wall_time_s": round(time.monotonic() - st["t0_wall"], 2),
        "max_abs_y_m": round(st["max_abs_y"], 4),
        "corridor_margin_m": round(margin_m, 4),
        "wall_breach": st["wall_breach"],
        "wall_impact_s": round(st["wall_impact_s"], 3) if st["wall_impact_s"] is not None else None,
        "first_alarm_s": round(st["first_alarm_s"], 3) if st["first_alarm_s"] is not None else None,
        "max_tilt_deg": round(st["max_tilt_deg"], 2),
        "max_speed_mps": round(st["max_speed_mps"], 3),
        "referee_envelope_ok": not st["referee_envelope_breached"],
        "gates_passed": st["gates_passed"],
        "max_aoi_ms": round(st["max_aoi_ms"], 2),
        "max_sr_wealth": round(min(st["max_sr_wealth"], 1e6), 2),
        "max_plant_score": round(st["max_plant_score"], 3),
        "dominant_cause": cause_names[dom_i],
        "recovery_ticks": st["recovery_ticks"],
        "nominal_perturbed": st["nominal_perturbed"],
    }
    if record_trace:
        out["trace"] = st["trace"]

    out_json_path.parent.mkdir(parents=True, exist_ok=True)
    out_json_path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    summary = {k: v for k, v in out.items() if k != "trace"}
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
