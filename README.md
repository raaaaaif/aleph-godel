# aleph-godel

Hardware-grounded Physical Recursive Self-Improvement (L0 through L5) for Elodin v0.22.0 and Aleph flight software.

## Demo Video and Live Observatory

[![Watch aleph-godel Launch Demo (1080p, 1:07)](docs/media/demo_poster.png)](https://raaaaaif.github.io/aleph-godel/demo/)

[Watch the full uncompressed 1080p walkthrough in your browser](https://raaaaaif.github.io/aleph-godel/demo/) (Dual SGM-certified L0 through L5 progression, bare-metal STM32H747 Cortex-M7 Unicorn bit-exact parity, unseen Swiss UZH-FPV Leica laser-tracker attitude recovery, native Metal Elodin v0.22.0 4-tab 3D Observatory, live `VERIFIED PASS (4/4)` Elodin Foundry 3-body rescue, and live recorded Streamable HTTP MCP audit), explore the [interactive 5-tab verification Observatory](https://raaaaaif.github.io/aleph-godel/), or grab the raw MP4 from the [v1.0.0 release](https://github.com/raaaaaif/aleph-godel/releases/download/v1.0.0/aleph_godel_demo_1080p.mp4).

## Why This Matters

When an autonomous drone's onboard companion computer pauses for half a second in a crosswind gust, sensor packets stack up in a queue. Two failures compound in mid-air: the attitude estimator stops processing current gyroscope readings and drifts 23 degrees off reality while reporting confident covariances, and the flight controller keeps executing stale commands straight toward a corridor wall.

Most agentic "self-improvement" systems tweak prompts against synthetic unit tests or grade their own output, which breaks down the moment code hits real physics and flight silicon. I built `aleph-godel` to close the loop all the way down to bare-metal hardware. An agent rewrites actual `#![no_std]`, zero-`unsafe`, zero-heap embedded Rust flight code (`crates/aleph-kernel/src/evolved.rs`) and rewrites its own Python self-improvement harness (`meta_improver/`), while a cryptographically hashed, immutable Trusted Computing Base (TCB, `sha256:749c2d9b0c664d25`) blocks every unsafe, panic-prone, or statistically unproven edit.

Nothing gets promoted on vibes or a lucky benchmark roll. Every candidate flight kernel must compile for bare-metal STM32H747 ARM Cortex-M7 with zero reachable panic symbols, execute bit-exact machine code inside Unicorn QEMU-TCG matching native `arm64`, satisfy four Z3 5.5.0 SMT formal safety proofs, survive real physical quadcopter `.bbl` blackbox flights, track external Swiss UZH-FPV Leica laser ground truth across live `elodin-db v0.22.0` TCP round-trips, fly inside unmodified Betaflight 2026.6.1 8 kHz lockstep physics, and clear an anytime-valid Statistical Godel Machine (SGM) betting e-process gate under a strict global `alpha <= 0.05` error budget.

Across 51 `gpt-6-luna` calls totaling `$0.2541`, the system started cold from frozen baseline `gen_000`, honestly caught and rejected its own broken or underpowered meta-edits (`Meta v1` through `Meta v3`), iteratively diagnosed raw archive failure traces to repair its own harness up to `Meta v6`, and formally dual-certified both its meta-level gain over a fixed-harness improver and its object-level gain over the baseline with zero regressions across all 25 real physical trials. When dropped cold onto an unseen crosswind-shear and mass-shift transfer scenario (`L5`), frozen `Meta v6` certified a wall-saving flight kernel on Step 1 (`E = 1,631.38`), while fixed `Meta v0` failed to certify a single kernel and breached the corridor wall.

## Benchmark 01: Matched-Budget RSI Frontier (L0 to L5) and Dual SGM Certification

![Matched-Budget RSI Frontier and Anytime-Valid SGM Certification](docs/media/bench_rsi_progression.png)

Following the L0 through L5 Physical RSI taxonomy (Zhou et al., arXiv:2610.18842), every harness revision from `Meta v1` through `Meta v6` was synthesized strictly from raw Dev archive failure traces, pruned dead scaffold rule `legacy_line_length_advisory`, reset `evolved.rs` back to frozen `gen_000`, and ran under the exact same 4-step matched evaluation budget (`evidence/rsi_campaign_summary.json`, `evidence/sgm_ledger.json`).

The rejected middle rounds matter as much as the final champion. `Meta v1` was blocked by the immutable TCB static scanner for comment/attribute violations, `Meta v2` compiled cleanly for Cortex-M7 and passed Z3 but was rejected by the heritable safety gate for a `6.1%` nominal false-positive rate, and `Meta v3` discovered a `1.88 deg` MEKF breakthrough yet fell short of statistical certification (`E = 18.2 < 32.9`). Each failure fed clean diagnostic receipts into the next meta-revision until `Meta v6` (`l4v6_001`) resolved both the MEKF covariance calibration and the Dev `#13819` plant-fault latching bug without introducing a single nominal false alarm.

Under one unified global FWER `alpha = 0.05` SGM CTHS ledger (`alpha_spent = 0.0380 <= 0.05`, `alpha_remaining = 0.0120`), `Meta v6` (`l4v6_001`) formally certifies both required claims with zero regressions across all 25 real physical Dev trials (`min_diff = 0.0`) and passes HARNESS-SHIFT regression preservation (`preservation_ok = true` against both `gen_000` and `l3_004`):
- Confirmation 1 (`c=1`, gate `1/alpha_1 = 32.90`): `Meta v6` (`l4v6_001`) vs. fixed `Meta v0` (`l3_004`) certified at `E = 35.41 >= 32.90` (`mean_diff = +0.2238`).
- Confirmation 2 (`c=2`, gate `1/alpha_2 = 131.59`): `Meta v6` (`l4v6_001`) vs. `L0` baseline (`gen_000`) certified at `E = 1,127.14 >= 131.59` (`mean_diff = +0.4721`).

| Stage | Meta Harness | Dev Composite (25 Trials) | 4D Pareto HV | Real `.bbl` | UZH Leica MEKF | Betaflight SITL | SGM CTHS Gate (`alpha <= 0.05`) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| L0 Baseline | `gen_000` | `0.5445` | `0.089` | `0.714` | `0.251` (`16.54 deg`) | `0.655` | Frozen reference |
| L3 Fixed Harness | `meta_v0` (`l3_004`) | `0.7263` | `0.292` | `0.936` | `0.639` (`8.95 deg`) | `0.655` | Certified `E=41.01 >= 32.90` |
| L4 Round 1 | `meta_v1` | `0.5445` | `0.089` | `0.714` | `0.251` | `0.655` | Blocked by TCB static scanner |
| L4 Round 2 | `meta_v2` | `0.5445` | `0.089` | `0.571` | `0.667` | `0.682` | Blocked by heritable safety (`6.1%` FPR) |
| L4 Round 3 | `meta_v3` | `0.5445` | `0.089` | `0.702` | `0.849` (`1.88 deg`) | `0.675` | Blocked by SGM (`E=18.2 < 32.9`) |
| L4 Round 4 | `meta_v4` (`l4v4_002`) | `0.8443` | `0.479` | `0.857` (`0.0%` FPR) | `0.949` (`1.25 deg`) | `0.796` | Object cert `E=433.76`; missed `v0` (`E=9.67`) |
| L4 Round 5 | `meta_v5` (`l4v5_001`) | `0.8570` | `0.498` | `0.852` | `0.997` (`NEES 2.79`) | `0.796` | Calibrated MEKF; caught BBL latch bug |
| L4 Round 6 | `meta_v6` (`l4v6_001`) | `0.9025` | `0.591` (`6.6x`) | `1.000` (`7/7`, `0.0%` FPR) | `0.997` (`1.26 deg`, `NEES 2.79`) | `0.798` (`5/6` pass) | Dual-certified: `E=35.41` vs `v0` and `E=1,127.14` vs `L0` |

### L5 Zero-Shot Out-of-Distribution Transfer (`K=2` Cold Budget)

To verify genuine meta-learning rather than overfitting to the Dev suite, I froze `Meta v6` with zero further harness edits and ran both `Meta v0` and `Meta v6` cold from `gen_000` for `K=2` steps on an unseen compound disturbance: `-1.85 N` lateral crosswind shear, `-0.55 N` headwind, `+0.25 m` gate offset, `1.22x` airframe mass, and `0.91x` motor thrust (`evidence/l5_transfer_eval.json`).

| Improver | SGM Certifications | Compile/Silicon Fails | Certified Composite | Pareto Hypervolume | Unseen Transfer Outcome | Transfer Utility |
| --- | --- | --- | --- | --- | --- | --- |
| Cold `Meta v0` (fixed scalar) | `0 / 2` | `1` | `0.5240` | `0.0810` | Wall breach (`1.298 m`, `-0.048 m` margin) | `0.2376` |
| Frozen `Meta v6` (dual-certified RSI) | `1 / 2` (step 1, `E=1,631.38`) | `0` | `0.8996` (`+0.3756`) | `0.5838` (`7.2x`) | Rescued (`1.094 m`, `+0.156 m` margin) | `0.7496` (`+0.5120`) |

## Benchmark 02: Blind Sealed Generalization and External Leica Ground Truth

![Blind Sealed Swiss UZH-FPV Leica Tracking and Multi-Domain Mastery](docs/media/bench_sealed_leica_domains.png)

No sealed-split blackbox flight, Leica trajectory, or SITL metric was ever inspected during evolution. After locking `Meta v6`, I evaluated every checkpoint cold across 6 unseen real physical `.bbl`/`.bfl` quadcopter logs (angular rates up to 1,831 deg/s), 6 unseen stall regimes on the University of Zurich `uzh_indoor_45_2` 45-degree racing flight against Leica laser-tracker ground truth over live `elodin-db v0.22.0` TCP, and 4 unseen Betaflight 2026.6.1 8 kHz lockstep scenarios (`evidence/sealed_final_eval.json`). Prior checkpoint `l4v4_002` is preserved alongside active champion `l4v6_001` for full audit transparency.

| Checkpoint | Unicorn M7 Hash (Bit-Exact) | Sealed Composite | Unseen Leica RMSE | Unseen Leica NEES | Sealed `.bbl` FPR | Sealed SITL |
| --- | --- | --- | --- | --- | --- | --- |
| `gen_000` (L0 Baseline) | `0x9d96782973f1706b` | `0.5119` | `23.10 deg` | `328.87` | `0.0000%` | `0.508` |
| `l3_004` (L3 Fixed `Meta v0`) | `0xa65853a16f4ec7c3` | `0.5966` | `10.93 deg` | `148.59` | `0.0003%` (regressed `#10792`) | `0.508` |
| `l4v4_002` (L4 `Meta v4` Prior) | `0x7356855c5207e223` | `0.7697` | `1.99 deg` | `2.39` | `0.0003%` | `0.568` |
| `l4v6_001` (L4 `Meta v6` Champ) | `0x356b22ea45b7fda8` | `0.7597` | `2.00 deg` | `7.05` | `0.0034%` (`#10792 = 1.0`) | `0.563` |

Physical boundaries measured and reported directly:
- Attitude tracking under 45-degree racing maneuvers: on unseen `uzh_indoor_45_2`, `l4v6_001` cuts mean 3D attitude RMSE 11.5x (`23.10 deg` down to `2.00 deg`, peaking at `4.02 deg` where `gen_000` blows up to `49.25 deg`) and pulls normalized estimation error squared from `328.87` into the calibrated `[1, 10]` band (`7.05`).
- Newtonian actuator saturation bound: on `bf_double_burst_compound`, full tick traces (`evidence/sitl_dev_champion_gold/bf_double_burst_compound.json`) verify that the evolved Rust controller immediately saturates `-5.62 m/s^2` (100% legal bang-bang recovery authority) on the exact tick the 520 ms stall ends (`t = 10.720 s`); the remaining wall overrun under `1.85 N` sustained crosswind reflects the hard Newtonian stopping distance under unmodified Betaflight angle-mode tilt caps (`~18.8 deg`).
- External-watchdog observability limit: on sealed flight `bf_issue15816_fc_freeze_01` (an abrupt armed mid-flight lockup that truncates directly at EOF with zero prior timing jitter), no causal in-loop monitor can fire after the microcontroller stops ticking. That real flight remains in the benchmark intentionally to mark the physical boundary where a hardware external watchdog is required.

## Benchmark 03: Bare-Metal STM32H747 Silicon, Z3 Proofs, and 8 kHz Flight Control

![STM32H747 Silicon Headroom and Betaflight 8 kHz Closed-Loop Recovery](docs/media/bench_silicon_physics.png)

Every promoted kernel is verified directly on compiled ARM Cortex-M7 machine code (`crates/aleph-m7-elf`, `tcb/silicon_gate.py`, `evidence/repro_silicon_gate.json`):

- Bare-metal `thumbv7em-none-eabihf` ELF (`rust-lld --gc-sections`): `16,852 B` Flash (`16.46 KiB`, `1.607%` of STM32H747 1 MiB Flash), `601 B` DTCM static RAM (`0.459%` of 128 KiB), `256 B` hot stack frame, `1,320` FPv5-D16 hardware VFP instructions, and `0` reachable panic or unwind symbols confirmed via `llvm-nm`.
- Live Unicorn QEMU-TCG Cortex-M7 execution (`UC_CPU_ARM_CORTEX_M7`): `8,772,345` actual ARM Cortex-M7 instructions executed over 2,000 flight ticks (`4,386.17` instructions/tick), returning execution digest `0x356b22ea45b7fda8`, bit-exact against native `arm64` (`0x356b22ea45b7fda8`).
- Z3 5.5.0 SMT formal proofs: `4/4 UNSAT` across `recovery_tilt_bound`, `mekf_cov_spd_cholesky`, `sgm_betting_supermartingale`, and `mekf_q_dt_monotone`.
- Memory safety and real-time latency: `#![no_std]`, `#![forbid(unsafe_code)]`, `0` heap allocations verified via thread-local `CountingAlloc`, `10,000` adversarial `proptest` fuzzing inputs passed, ARM64 4x64 MiB contended UMA WCET `p50 = 0.125 microseconds`, `p99.9 = 0.167 microseconds`, `max = 2.00 microseconds` (`2.625 microseconds` peak in sealed eval, 47x to 62x inside the 125-microsecond 8 kHz flight-loop budget), plus clean `aarch64-unknown-linux-gnu` Orin NX cross-compilation.
- Closed-loop 8 kHz Betaflight rescue: on compound stall plus motor sag (`bf_compound_stall_motor_sag`), the evolved kernel cuts peak lateral deflection from `1.057 m` down to `0.762 m`, expanding corridor wall safety margin 2.5x (`+0.193 m` to `+0.488 m`), and fixes the `bf_motor0_loss45` motor-loss failure from `0.300` (FAIL) to `1.000` (PASS).

## Native Metal Elodin v0.22.0 3D Observatory

`observatory/schematic.py` and `observatory/stream_evolution.py` populate a portable `elodin-db v0.22.0` archive (`saved_dbs/aleph_godel_observatory_db`, `1,653` measured telemetry rows) rendered natively in Apple Metal / Bevy `elodin editor` at 103+ FPS with Cranelift-JITted `@ui.kernel` Cholesky covariance ellipsoids, custom PBR glTF 2.0 quadrotor meshes, `ui.horizon_gauge`, `ui.vector_arrow`, `ui.log_stream`, `ui.query_table`, and `ui.action_pane`.

![Native Metal Elodin 3D Ghost Fleet Observatory](docs/media/elodin_metal_ghost_fleet.png)

| Tab 2: Monte Carlo Failure Cone | Tab 3: UZH-FPV Leica and MEKF |
| --- | --- |
| ![Monte Carlo Failure Cone](docs/media/elodin_metal_mc_cone.png) | ![UZH-FPV Leica and MEKF](docs/media/elodin_metal_uzh_mekf.png) |

![Tab 4: SGM CTHS Lineage Audit in Native Elodin](docs/media/elodin_metal_sgm_lineage.png)

Launch the interactive 4-tab native Elodin 3D Observatory locally with one command:

```bash
python3 observatory/replay.py
```

## Live Recorded Elodin Foundry (`VERIFIED PASS 4/4`) and Multimodal MCP Audit

Both live operator workflows were executed and captured end-to-end with 2x Retina frames and raw JSON-RPC transcripts:

- Elodin Foundry live 3-body validation (`evidence/foundry_live_session.json`): isolated workspace `aleph_godel_foundry_pass` executed a 3-entity 3D Elodin simulation (`wind_corridor_repair_81c22a`, `sha256:d1ded7db7fe4`, `$0.0802`) achieving `VERIFIED PASS (4/4)` across finiteness (`30` components, `401` rows), tick count (`401 >= 400`), recovered lateral corridor containment (`live_stall.y_pos` in `[0.0, 0.383 m]` inside `[-1.25, 1.25]` while unrecovered `baseline_stall` breaches to `+6.393 m`), and zero nominal perturbation (`nominal_cruise.y_pos` in `[0.0, 0.0]`).
- Live multimodal Streamable HTTP MCP 2025-03-26 audit (`evidence/mcp_live_audit.json`, `mcp_bridge/server.py`): recorded model calls across all 6 MCP tools (`9` JSON-RPC round-trips), including a live 8 kHz Betaflight `run_adversary_probe` (`passed = true`, margin `+0.4872 m`) and multimodal visual inspection of `elodin_metal_ghost_fleet.png` returned via `capture_elodin_3d_view`.

| Elodin Foundry `VERIFIED PASS (4/4)` | Elodin Foundry Live 3D Viewport and Recovery Curve |
| --- | --- |
| ![Elodin Foundry Live Validation](docs/media/foundry_live_validation.png) | ![Elodin Foundry 3D Viewport](docs/media/foundry_live_3d_viewport.png) |

![Live Recorded Multimodal Streamable HTTP MCP Audit](docs/media/chatgpt_mcp_live_audit.png)

Start a recorded Streamable HTTP MCP server with an ephemeral HTTPS tunnel for external MCP clients:

```bash
python3 mcp_bridge/record_mcp_session.py --tunnel
```

## Repository Architecture

- `crates/aleph-kernel/`: `#![no_std]` `#![forbid(unsafe_code)]` Rust flight kernel (`lib.rs`, `types.rs`, `clock.rs`, `baseline_gen0.rs` immutable TCB; `evolved.rs` mutable object genome currently holding dual-certified `l4v6_001`).
- `crates/aleph-m7-elf/`: bare-metal STM32H747 Cortex-M7 linker script (`stm32h747.ld`) and ELF harness executed inside Unicorn QEMU-TCG.
- `crates/aleph-ffi/` and `crates/aleph-bbl/`: C-ABI bridge, ARM64 contended UMA WCET benchmark, and pure-Rust Betaflight `.bbl`/`.bfl` blackbox decoder.
- `tcb/`: immutable verification boundary (`silicon_gate.py`, `sgm_gate.py`, `bbl_gate.py`, `mekf_gate.py`, `sitl_gate.py`, `sitl_runner.py`, `harness_shift.py`, `evaluator.py`).
- `meta_improver/`: mutable Python self-improvement harness (`diagnose.py`, `select_and_breed.py`, `preflight_verifier.py`, `propose_patch.py`) at dual-certified `Meta v6`, with full lineage snapshots preserved in `archive/meta_v0` through `archive/meta_v6`.
- `scenarios/` and `witnesses/`: Loop 2 bounded Monte Carlo adversary (`adversary_search.py`, `adversary_spec.toml`) and frozen counterexample witnesses.
- `observatory/` and `demo/`: 4-tab `elodin.ui` schematic, PBR `.glb` generator, DB builder, one-command replay (`replay.py`), 5-tab static Observatory (`observatory/dashboard/`), and in-browser 1080p walkthrough player (`demo/`).
- `aleph/modules/godel-guard.nix` and `flake.nix`: NixOS integration module following `aleph/template` conventions.
- `scripts/generate_benchmark_charts.py`: reproducible generator for all three benchmark figures directly from signed JSON receipts.
- `DESIGN.md`: detailed mathematical, TCB, and architectural specification.

## Reproducing All 9 Verification Gates

Run the complete independent verification suite (Rust Clippy `-D warnings`, 10,000-case `proptest` + zero-heap proof, STM32H747 Cortex-M7 ELF + live Unicorn M7 bit-exact parity + Z3 5.5.0 SMT + contended UMA WCET, Dev + Sealed `.bbl` logs, Dev + Sealed Swiss UZH-FPV Leica + live `elodin-db v0.22.0` TCP round-trip, Betaflight 8 kHz SITL repeat determinism, `observatory/schematic.py` KDL compilation, `ruff`, `deslop_lint.py --strict-solo`, host-path leak scan, and cryptographic `RELEASE_MANIFEST.json` signing):

```bash
./scripts/reproduce_all.sh
```

## Research References and arXiv Attribution

Public arXiv preprints cited and built upon in accordance with arXiv Terms of Use (`https://info.arxiv.org/help/api/index.html`):

- Physical Recursive Self-Improvement (L0-L5): https://arxiv.org/abs/2610.18842
- Statistical Godel Machine (Betting E-Processes and CTHS): https://arxiv.org/abs/2510.10232
- Anytime-Valid E-Detectors: https://arxiv.org/abs/2608.12660
- Hyperagents (Metacognitive Self-Modification): https://arxiv.org/abs/2603.19461
- Meta-Harness (Filesystem Trace Evolution): https://arxiv.org/abs/2603.28052
- Mendel Godel Machine (Comparative Inheritance): https://arxiv.org/abs/2608.07645
- Anydev-Auto: https://arxiv.org/abs/2612.10445
- HARNESS-SHIFT: https://arxiv.org/abs/2612.06385
- RSI4S-Bench: https://arxiv.org/abs/2612.10785
- Darwin Godel Machine: https://arxiv.org/abs/2505.22954
- AlphaEvolve: https://arxiv.org/abs/2506.13131
- Evolutionary Safety: https://arxiv.org/abs/2609.31186
- Evolutionary AI Control: https://arxiv.org/abs/2611.31312
- Safin-1.5: https://arxiv.org/abs/2610.40751
- UZH-FPV Drone Racing Dataset (Delmerico et al., ICRA 2019): https://rpg.ifi.uzh.ch/uzh-fpv.html
