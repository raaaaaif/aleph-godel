# aleph-godel

Hardware-grounded Physical Recursive Self-Improvement (L0 through L5) for Elodin v0.22.0 and Aleph flight software.

## What This Project Does

When an autonomous drone's onboard AI computer freezes for half a second during a crosswind gust, two things break at once: the attitude filter stops reading queued gyroscope frames and drifts off truth while falsely claiming high confidence, and the flight controller keeps executing stale commands straight into a wall. Instead of hand-tuning fixes for one scenario, I built `aleph-godel`, a closed-loop system where an agent rewrites real embedded Rust flight code (`#![no_std]`, zero `unsafe`, zero heap allocation) AND rewrites its own Python self-improvement harness (`meta_improver/`), while an immutable verification boundary blocks every unsafe or statistically unproven edit. Every promoted flight kernel must pass bare-metal STM32H747 ARM Cortex-M7 machine-code emulation in Unicorn QEMU-TCG with bit-exact parity against native `arm64`, four Z3 5.5.0 SMT formal proofs, unmodified Betaflight 2026.6.1 8 kHz lockstep simulation, real physical quadcopter blackbox logs, external Swiss UZH-FPV Leica laser-tracker ground truth, and an anytime-valid Statistical Godel Machine (SGM) betting e-process gate.

![Native Metal Elodin 3D Ghost Fleet Observatory](docs/media/elodin_metal_ghost_fleet.png)

## Headline Measured Results

All numbers below come directly from SHA-256-signed receipts under one identical immutable TCB hash (`749c2d9b0c664d25`, total API spend `$0.1785` across 36 `gpt-6-luna` calls). No sealed split was touched during evolution.

### 1. One-Shot Sealed Blind Evaluation (Never Touched During Evolution)

Evaluated strictly once across 6 unseen real physical `.bbl`/`.bfl` quadcopter logs (up to 1,831 deg/s), 6 unseen stall regimes on the University of Zurich `uzh_indoor_45_2` 45-degree racing flight vs. Leica laser tracker, live `elodin-db v0.22.0` TCP round-trip, and 4 unseen Betaflight 2026.6.1 8 kHz lockstep scenarios (`evidence/sealed_final_eval.json`).

| Checkpoint | Unicorn M7 Hash (Bit-Exact) | Sealed Composite | Unseen Leica RMSE | Unseen Leica NEES | Sealed `.bbl` FPR | Sealed SITL |
| --- | --- | --- | --- | --- | --- | --- |
| `gen_000` (L0 Baseline) | `0x9d96782973f1706b` | `0.5119` | `23.10 deg` | `328.87` | `0.0000%` | `0.508` |
| `l3_004` (L3 Fixed `Meta v0`) | `0xa65853a16f4ec7c3` | `0.5966` | `10.93 deg` | `148.59` | `0.0003%` (regressed BBL) | `0.508` |
| `l4v4_002` (L4 `Meta v4` Champ) | `0x7356855c5207e223` | `0.7697` | `1.99 deg` | `2.39` | `0.0003%` | `0.568` |

Key sealed findings:
- On unseen 45-degree racing flight `uzh_indoor_45_2`, `l4v4_002` cut attitude RMSE by 11.6x (`23.10 deg` down to `1.99 deg`, utility `0.990`) and fixed filter overconfidence from `328.87` NEES down to `2.39` (right at the optimal 3-DoF chi-square expectation of `3.0`).
- On unseen `blackbox_sealed`, fixed `Meta v0` (`l3_004`) regressed real fault `bf_issue10792_roll_sp_jump` (`1.00` down to `0.55`), while `l4v4_002` preserved `1.00` and held `0.0003%` nominal FPR at 1,831 deg/s.
- On unseen `unseen_l5` Betaflight 8 kHz SITL, `l4v4_002` nearly doubled `l5_double_burst_motor_loss` utility (`0.176` to `0.340`), improved `l5_heavy_battery_sag_550ms` (`0.757` to `0.800`), and preserved `1.000` with zero nominal perturbation on `l5_unseen_nominal_agile`.

### 2. L0 through L5 Physical RSI Progression and Honest Rejections

Following the L0-L5 Physical RSI taxonomy (Zhou et al., arXiv:2610.18842), `Meta v1` through `Meta v4` were each synthesized from raw archive failure traces, pruned dead rule `legacy_line_length_advisory`, reset `evolved.rs` back to frozen `gen_000`, and ran under the exact same 4-step budget (`evidence/rsi_campaign_summary.json`, `evidence/sgm_ledger.json`).

| Stage | Meta Harness | Dev Composite (25 Trials) | BBL | UZH Leica MEKF | Betaflight SITL | SGM CTHS Gate (`alpha <= 0.05`) |
| --- | --- | --- | --- | --- | --- | --- |
| L0 Baseline | `gen_000` | `0.5445` | `0.714` | `0.251` (`16.54 deg`) | `0.655` | Frozen reference |
| L3 Fixed Harness | `meta_v0` (`l3_004`) | `0.7263` | `0.936` | `0.639` (`8.95 deg`) | `0.655` | Certified `E=41.01 >= 32.90` |
| L4 Round 1 | `meta_v1` | `0.5445` | `0.714` | `0.251` | `0.655` | Rejected honestly (TCB static scanner caught comment `unsafe`, submodule `#![no_std]`, `mag_ut` typo) |
| L4 Round 2 | `meta_v2` | `0.5445` | `0.571` | `0.667` | `0.682` | Rejected honestly (passed 4/4 M7 Unicorn+Z3; rejected for `6.1%` nominal `.bbl` FPR > `3.0%`) |
| L4 Round 3 | `meta_v3` | `0.5445` | `0.702` | `0.849` (`1.88 deg`) | `0.675` | Rejected honestly (1.88 deg MEKF breakthrough; missed SGM `E=18.2 < 32.9` on NEES/FPR) |
| L4 Round 4 | `meta_v4` (`l4v4_002`) | `0.8443` | `0.857` (`0.0%` FPR) | `0.949` (`1.25 deg`, NEES `0.95`) | `0.796` (`bf_motor0_loss45 = 1.0`) | Certified `E=433.76 >= 32.90`; HARNESS-SHIFT `preservation_ok=true` |

Direct meta-vs-meta SGM audit (`meta_v4` vs. `meta_v0` across 25 Dev pairs) yielded `+0.1604` mean paired gain and `E=9.67` against the stricter `c=2` CTHS threshold `131.59`, so I report `meta_v4`'s Dev win over `meta_v0` transparently alongside its decisive zero-shot L5 transfer win below.

### 3. L5 Zero-Shot Out-of-Distribution Transfer (`K=2` Matched Budget)

Starting cold from frozen `gen_000` with no further meta-edits on an unseen compound transfer disturbance (`-1.85 N` crosswind shear, `-0.55 N` headwind, `+0.25 m` gate offset, `1.22x` mass, `0.91x` thrust, `evidence/l5_transfer_eval.json`):

| Improver | SGM Certifications | Compile/Silicon Fails | Certified Composite | Pareto Hypervolume | Unseen Transfer Scenario Utility |
| --- | --- | --- | --- | --- | --- |
| Cold `Meta v0` (fixed scalar) | `0 / 2` | `1` | `0.5240` | `0.0810` | `0.2376` |
| Frozen `Meta v4` (self-repaired) | `1 / 2` (step 1, `E=595.27`) | `0` | `0.8389` (`+0.3149`) | `0.4715` (`5.8x`) | `0.7452` (`+0.5075`) |

### 4. Bare-Metal STM32H747 Cortex-M7 Silicon, Unicorn Emulation, Z3 SMT, and UMA WCET

Every promoted candidate is verified directly on real ARM Cortex-M7 machine code (`crates/aleph-m7-elf`, `tcb/silicon_gate.py`, `evidence/eval_champion_gold_dev.json`):

- Bare-metal `thumbv7em-none-eabihf` ELF (`rust-lld --gc-sections`): `17,084 B` Flash (`1.629%` of 1 MiB), `625 B` DTCM (`0.477%` of 128 KiB), `256 B` hot stack frame, `1,339` FPv5-D16 VFP instructions, `0` reachable panic or unwind symbols via `llvm-nm`.
- Live Unicorn QEMU-TCG ARM Cortex-M7 execution (`UC_CPU_ARM_CORTEX_M7`): `9,410,254` Cortex-M7 instructions executed over 2,000 ticks (`4,705.13` instructions/tick), returning hash `0x7356855c5207e223`, bit-exact against native `arm64` host (`0x7356855c5207e223`).
- Z3 5.5.0 SMT formal proofs: `4/4 UNSAT` (`recovery_tilt_bound`, `mekf_cov_spd_cholesky`, `sgm_betting_supermartingale`, `mekf_q_dt_monotone`).
- Memory safety and latency: `#![no_std]`, `#![forbid(unsafe_code)]`, `0` heap allocations verified via thread-local `CountingAlloc`, `10,000` adversarial `proptest` fuzzing cases passed, ARM64 4x64 MiB contended UMA WCET `p50 = 0.125 microseconds`, `p99.9 = 0.250 microseconds`, `max = 13.917 microseconds` (500x inside the 125-microsecond 8 kHz loop budget), and clean `aarch64-unknown-linux-gnu` Orin NX cross-compile.

## Native Metal Elodin v0.22.0 3D Observatory

`observatory/schematic.py` and `observatory/stream_evolution.py` populate a portable `elodin-db v0.22.0` archive (`saved_dbs/aleph_godel_observatory_db`, `1,661` real measured rows) rendered natively in Metal/Bevy `elodin editor` with Cranelift-JITted `@ui.kernel` Cholesky covariance ellipsoids, custom PBR glTF 2.0 quadrotor meshes, `ui.horizon_gauge`, `ui.vector_arrow`, `ui.log_stream`, `ui.query_table`, and `ui.action_pane`.

| Tab 2: Monte Carlo Failure Cone | Tab 3: UZH-FPV Leica and MEKF |
| --- | --- |
| ![Monte Carlo Failure Cone](docs/media/elodin_metal_mc_cone.png) | ![UZH-FPV Leica and MEKF](docs/media/elodin_metal_uzh_mekf.png) |

![Tab 4: SGM CTHS Lineage Audit in Native Elodin](docs/media/elodin_metal_sgm_lineage.png)

Open the interactive 4-tab native Elodin 3D Observatory with one command:

```bash
python3 observatory/replay.py
```

## Live Recorded Elodin Foundry and Multimodal MCP Sessions

Both live operator workflows were executed and recorded with full artifacts and JSON-RPC logs:

- Elodin Foundry live session (`evidence/foundry_live_session.json`, `mcp_captures/foundry_live/frames/`): isolated workspace `aleph_godel_live_foundry` ran a live Elodin verification (`repair-run_97d43b`, `sha256:4add34348449`, `$0.0232`), showing Foundry's independent physics checker (`live.y_pos <= 0.432 m` PASS vs. baseline `13.488 m` FAIL) and honest self-audit flagging modeling gaps.
- Live multimodal Streamable HTTP MCP 2025-03-26 session (`evidence/mcp_live_audit.json`, `mcp_bridge/server.py`): `gpt-6-luna` called all 6 MCP tools over recorded JSON-RPC (`9` server events, `31.69 s`), including a live `17.6 s` Betaflight 8 kHz SITL `run_adversary_probe` (`passed=true`, `margin=0.4836 m`, `max_y=0.7664 m`) and multimodal visual inspection of `elodin_metal_ghost_fleet.png` returned via `capture_elodin_3d_view`.

| Live Recorded Elodin Foundry Verification | Live Recorded Multimodal MCP Audit |
| --- | --- |
| ![Elodin Foundry Live Validation](docs/media/foundry_live_validation.png) | ![Multimodal MCP Live Audit](docs/media/chatgpt_mcp_live_audit.png) |

To start a recorded Streamable HTTP MCP server with an ephemeral HTTPS tunnel for external clients:

```bash
python3 mcp_bridge/record_mcp_session.py --tunnel
```

## Repository Structure

- `crates/aleph-kernel/`: `#![no_std]` `#![forbid(unsafe_code)]` Rust flight kernel (`lib.rs`, `types.rs`, `clock.rs`, `baseline_gen0.rs` immutable TCB; `evolved.rs` mutable object genome).
- `crates/aleph-m7-elf/`: bare-metal STM32H747 Cortex-M7 linker script (`stm32h747.ld`) and ELF harness executed in Unicorn QEMU-TCG.
- `crates/aleph-ffi/` and `crates/aleph-bbl/`: C-ABI library, ARM64 UMA WCET benchmark, and pure-Rust Betaflight `.bbl`/`.bfl` decoder.
- `tcb/`: immutable verification gates (`silicon_gate.py`, `sgm_gate.py`, `bbl_gate.py`, `mekf_gate.py`, `sitl_gate.py`, `sitl_runner.py`, `harness_shift.py`, `evaluator.py`).
- `meta_improver/`: mutable Python self-improvement harness (`diagnose.py`, `select_and_breed.py`, `preflight_verifier.py`, `propose_patch.py`), currently holding certified `Meta v4` (with `archive/meta_v0` through `archive/meta_v4` preserved).
- `scenarios/` and `witnesses/`: Loop 2 bounded Monte Carlo adversary (`adversary_search.py`, `adversary_spec.toml`) and frozen counterexample witnesses.
- `observatory/`: 4-tab `elodin.ui` schematic, PBR `.glb` generator, DB builder, one-command replay (`replay.py`), and static inspection dashboard (`observatory/dashboard/index.html`).
- `aleph/modules/godel-guard.nix` and `flake.nix`: NixOS integration module following `aleph/template` conventions.
- `DESIGN.md`: detailed mathematical, TCB, and architectural specification.

## Reproducing Every Verification Gate

Run the complete 9-stage independent verification suite (Rust Clippy `-D warnings`, 10,000-case `proptest` + zero-heap proof, STM32H747 Cortex-M7 ELF + live Unicorn M7 parity + Z3 5.5.0 SMT + UMA WCET, Dev + Sealed `.bbl` logs, Dev + Sealed Swiss UZH-FPV Leica + live `elodin-db v0.22.0` TCP round-trip, Betaflight 8 kHz SITL repeat determinism, `observatory/schematic.py` KDL compile, `ruff`, `deslop_lint.py --strict-solo`, host-path leak scan, and cryptographic `RELEASE_MANIFEST.json` signing):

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
