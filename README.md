# aleph-godel

Hardware-grounded Physical Recursive Self-Improvement (L0 through L5) for Elodin v0.22.0 and Aleph flight software.

## What This Project Does

When an autonomous drone's onboard AI computer freezes for half a second during a crosswind gust, two things break at once: the attitude filter stops reading queued gyroscope frames and drifts off truth while falsely claiming high confidence, and the flight controller keeps executing stale commands straight into a wall. Instead of hand-tuning fixes for one scenario, I built `aleph-godel`, a closed-loop system where an agent rewrites real embedded Rust flight code (`#![no_std]`, zero `unsafe`, zero heap allocation) AND rewrites its own Python self-improvement harness (`meta_improver/`), while an immutable verification boundary blocks every unsafe or statistically unproven edit. Every promoted flight kernel must pass bare-metal STM32H747 ARM Cortex-M7 machine-code emulation in Unicorn QEMU-TCG with bit-exact parity against native `arm64`, four Z3 5.5.0 SMT formal proofs, unmodified Betaflight 2026.6.1 8 kHz lockstep simulation, real physical quadcopter blackbox logs, external Swiss UZH-FPV Leica laser-tracker ground truth, and an anytime-valid Statistical Godel Machine (SGM) betting e-process gate.

![Native Metal Elodin 3D Ghost Fleet Observatory](docs/media/elodin_metal_ghost_fleet.png)

## Headline Measured Results

All numbers below come directly from SHA-256-signed receipts under one identical immutable TCB hash (`749c2d9b0c664d25`, total API spend `$0.2541` across 51 `gpt-6-luna` calls). No sealed split telemetry was ever inspected during evolution.

### 1. Dual SGM CTHS Certification (`alpha <= 0.05` Global FWER) and L0-L5 Progression

Following the L0-L5 Physical RSI taxonomy (Zhou et al., arXiv:2610.18842), `Meta v1` through `Meta v6` were each synthesized from raw Dev archive failure traces, pruned dead scaffold rule `legacy_line_length_advisory`, reset `evolved.rs` back to frozen `gen_000`, and evolved under the exact same 4-step matched budget (`evidence/rsi_campaign_summary.json`, `evidence/sgm_ledger.json`).

Under a single unified global FWER `alpha = 0.05` SGM CTHS ledger (`alpha_spent = 0.0380 <= 0.05`, `alpha_remaining = 0.0120`), `Meta v6` (`l4v6_001`) formally certifies BOTH comparisons simultaneously with zero regressions across all 25 real physical Dev trials (`min_diff = 0.0`):
- Confirmation 1 (`c=1`, threshold `32.90`): `Meta v6` (`l4v6_001`) vs. `Meta v0` (`l3_004`) CERTIFIED at `E = 35.41 >= 32.90` (`mean_diff = +0.2238`).
- Confirmation 2 (`c=2`, threshold `131.59`): `Meta v6` (`l4v6_001`) vs. `L0` (`gen_000`) CERTIFIED at `E = 1,127.14 >= 131.59` (`mean_diff = +0.4721`).

| Stage | Meta Harness | Dev Composite (25 Trials) | Real `.bbl` | UZH Leica MEKF | Betaflight SITL | SGM CTHS Gate (`alpha <= 0.05`) |
| --- | --- | --- | --- | --- | --- | --- |
| L0 Baseline | `gen_000` | `0.5445` | `0.714` | `0.251` (`16.54 deg`) | `0.655` | Frozen reference |
| L3 Fixed Harness | `meta_v0` (`l3_004`) | `0.7263` | `0.936` | `0.639` (`8.95 deg`) | `0.655` | Certified `E=41.01 >= 32.90` |
| L4 Round 1 | `meta_v1` | `0.5445` | `0.714` | `0.251` | `0.655` | Rejected honestly (TCB scanner caught comment `unsafe`, `#![no_std]`, `mag_ut`) |
| L4 Round 2 | `meta_v2` | `0.5445` | `0.571` | `0.667` | `0.682` | Rejected honestly (4/4 M7 Unicorn+Z3 passed; rejected for `6.1%` nominal FPR) |
| L4 Round 3 | `meta_v3` | `0.5445` | `0.702` | `0.849` (`1.88 deg`) | `0.675` | Rejected honestly (1.88 deg MEKF breakthrough; missed SGM `E=18.2 < 32.9`) |
| L4 Round 4 | `meta_v4` (`l4v4_002`) | `0.8443` | `0.857` (`0.0%` FPR) | `0.949` (`1.25 deg`, NEES `0.95`) | `0.796` | Object certified `E=433.76`; missed direct `vs Meta v0` (`E=9.67`) on `#13819` |
| L4 Round 5 | `meta_v5` (`l4v5_001`) | `0.8570` | `0.852` | `0.997` (`1.26 deg`, NEES `2.79`) | `0.796` | Calibrated MEKF NEES `2.79` (`0.997`); caught BBL latch bug (`E=14.03` vs `v0`) |
| L4 Round 6 | `meta_v6` (`l4v6_001`) | `0.9025` | `1.000` (`7/7`, `0.0%` FPR) | `0.997` (`1.26 deg`, NEES `2.79`) | `0.798` (`5/6` pass) | Dual-certified: `E=35.41` vs `Meta v0` AND `E=1,127.14` vs `gen_000`; HARNESS-SHIFT `ok` |

### 2. L5 Zero-Shot Out-of-Distribution Transfer (`K=2` Matched Budget)

Starting cold from frozen `gen_000` with no further meta-edits on an unseen compound transfer disturbance (`-1.85 N` crosswind shear, `-0.55 N` headwind, `+0.25 m` gate offset, `1.22x` mass, `0.91x` thrust, `evidence/l5_transfer_eval.json`):

| Improver | SGM Certifications | Compile/Silicon Fails | Certified Composite | Pareto Hypervolume | Unseen Transfer Utility |
| --- | --- | --- | --- | --- | --- |
| Cold `Meta v0` (fixed scalar) | `0 / 2` | `1` | `0.5240` | `0.0810` | `0.2376` |
| Frozen `Meta v6` (dual-certified RSI) | `1 / 2` (step 1, `E=1,631.38`) | `0` | `0.8996` (`+0.3756`) | `0.5838` (`7.2x`) | `0.7496` (`+0.5120`) |

### 3. Blind Sealed Evaluation (Zero Sealed Feedback During Evolution)

Evaluated across 6 unseen real physical `.bbl`/`.bfl` quadcopter logs (up to 1,831 deg/s), 6 unseen stall regimes on the University of Zurich `uzh_indoor_45_2` 45-degree racing flight vs. Leica laser tracker, live `elodin-db v0.22.0` TCP round-trip, and 4 unseen Betaflight 2026.6.1 8 kHz lockstep scenarios (`evidence/sealed_final_eval.json`). Prior `l4v4_002` is preserved alongside `l4v6_001` for full audit transparency.

| Checkpoint | Unicorn M7 Hash (Bit-Exact) | Sealed Composite | Unseen Leica RMSE | Unseen Leica NEES | Sealed `.bbl` FPR | Sealed SITL |
| --- | --- | --- | --- | --- | --- | --- |
| `gen_000` (L0 Baseline) | `0x9d96782973f1706b` | `0.5119` | `23.10 deg` | `328.87` | `0.0000%` | `0.508` |
| `l3_004` (L3 Fixed `Meta v0`) | `0xa65853a16f4ec7c3` | `0.5966` | `10.93 deg` | `148.59` | `0.0003%` (regressed `#10792`) | `0.508` |
| `l4v4_002` (L4 `Meta v4` Prior) | `0x7356855c5207e223` | `0.7697` | `1.99 deg` | `2.39` | `0.0003%` | `0.568` |
| `l4v6_001` (L4 `Meta v6` Champ) | `0x356b22ea45b7fda8` | `0.7597` | `2.00 deg` | `7.05` | `0.0034%` | `0.563` |

Key physical bounds observed and reported transparently:
- On unseen 45-degree racing flight `uzh_indoor_45_2`, `l4v6_001` cuts attitude RMSE 11.5x (`23.10 deg` down to `2.00 deg`, `0.962` utility) and brings filter consistency from `328.87` NEES into `[1, 10]` (`7.05`).
- On `bf_double_burst_compound`, trace inspection (`evidence/sitl_dev_champion_gold/bf_double_burst_compound.json`) confirms the evolved recovery law immediately commands saturated `-5.62 m/s^2` (100% legal bang-bang authority) on the exact tick the 520 ms stall ends (`t = 10.720 s`); the remaining wall breach under `1.85 N` crosswind reflects the Newtonian stopping bound under unmodified Betaflight angle-mode tilt limits (`~18.8 deg`).
- On sealed `bf_issue15816_fc_freeze_01` (an abrupt armed mid-flight lockup that truncates at EOF without prior timing jitter), no in-loop causal detector can trigger after the MCU stops ticking; that log stays in the suite to represent the real external-watchdog observability boundary.

### 4. Bare-Metal STM32H747 Cortex-M7 Silicon, Unicorn Emulation, Z3 SMT, and UMA WCET

Every promoted candidate is verified directly on real ARM Cortex-M7 machine code (`crates/aleph-m7-elf`, `tcb/silicon_gate.py`, `evidence/repro_silicon_gate.json`):

- Bare-metal `thumbv7em-none-eabihf` ELF (`rust-lld --gc-sections`): `16,852 B` Flash (`1.607%` of 1 MiB), `601 B` DTCM (`0.459%` of 128 KiB), `256 B` hot stack frame, `1,320` FPv5-D16 VFP instructions, `0` reachable panic or unwind symbols via `llvm-nm`.
- Live Unicorn QEMU-TCG ARM Cortex-M7 execution (`UC_CPU_ARM_CORTEX_M7`): `8,772,345` Cortex-M7 instructions executed over 2,000 ticks (`4,386.17` instructions/tick), returning hash `0x356b22ea45b7fda8`, bit-exact against native `arm64` host (`0x356b22ea45b7fda8`).
- Z3 5.5.0 SMT formal proofs: `4/4 UNSAT` (`recovery_tilt_bound`, `mekf_cov_spd_cholesky`, `sgm_betting_supermartingale`, `mekf_q_dt_monotone`).
- Memory safety and latency: `#![no_std]`, `#![forbid(unsafe_code)]`, `0` heap allocations verified via thread-local `CountingAlloc`, `10,000` adversarial `proptest` fuzzing cases passed, ARM64 4x64 MiB contended UMA WCET `p50 = 0.125 microseconds`, `p99.9 = 0.167 microseconds`, `max = 2.625 microseconds` (47x inside the 125-microsecond 8 kHz loop budget), and clean `aarch64-unknown-linux-gnu` Orin NX cross-compile.

## Native Metal Elodin v0.22.0 3D Observatory

`observatory/schematic.py` and `observatory/stream_evolution.py` populate a portable `elodin-db v0.22.0` archive (`saved_dbs/aleph_godel_observatory_db`, `1,653` real measured rows) rendered natively in Metal/Bevy `elodin editor` with Cranelift-JITted `@ui.kernel` Cholesky covariance ellipsoids, custom PBR glTF 2.0 quadrotor meshes, `ui.horizon_gauge`, `ui.vector_arrow`, `ui.log_stream`, `ui.query_table`, and `ui.action_pane`.

| Tab 2: Monte Carlo Failure Cone | Tab 3: UZH-FPV Leica and MEKF |
| --- | --- |
| ![Monte Carlo Failure Cone](docs/media/elodin_metal_mc_cone.png) | ![UZH-FPV Leica and MEKF](docs/media/elodin_metal_uzh_mekf.png) |

![Tab 4: SGM CTHS Lineage Audit in Native Elodin](docs/media/elodin_metal_sgm_lineage.png)

Open the interactive 4-tab native Elodin 3D Observatory with one command:

```bash
python3 observatory/replay.py
```

## Live Recorded Elodin Foundry (`VERIFIED PASS 4/4`) and Multimodal MCP Audit

Both live operator workflows were executed and recorded end-to-end with 2x Retina frames and JSON-RPC logs:

- Elodin Foundry live 3D validation (`evidence/foundry_live_session.json`, `mcp_captures/foundry_live/frames/`, 28 Retina frames): isolated workspace `aleph_godel_foundry_pass` ran a 3-entity 3D Elodin simulation (`wind_corridor_repair_81c22a`, `sha256:d1ded7db7fe4`, `$0.0802`) achieving `VERIFIED PASS (4/4)` across finiteness (`30` components, `401` rows), `min_ticks >= 400`, `live_stall.y_pos` range `[0.0, 0.383 m]` inside `[-1.25, 1.25]` while unrecovered `baseline_stall` breaches to `+6.393 m`, and `nominal_cruise.y_pos` range `[0.0, 0.0]` inside `[-1e-6, 1e-6]`.
- Live multimodal Streamable HTTP MCP 2025-03-26 session (`evidence/mcp_live_audit.json`, `mcp_bridge/server.py`): live model calls across all 6 MCP tools over recorded JSON-RPC, including a live Betaflight 8 kHz SITL `run_adversary_probe` and multimodal visual inspection of `elodin_metal_ghost_fleet.png` returned via `capture_elodin_3d_view`.

| Elodin Foundry `VERIFIED PASS (4/4)` | Elodin Foundry Live 3D Viewport and Recovery Curve |
| --- | --- |
| ![Elodin Foundry Live Validation](docs/media/foundry_live_validation.png) | ![Elodin Foundry 3D Viewport](docs/media/foundry_live_3d_viewport.png) |

![Live Recorded Multimodal Streamable HTTP MCP Audit](docs/media/chatgpt_mcp_live_audit.png)

To start a recorded Streamable HTTP MCP server with an ephemeral HTTPS tunnel for external ChatGPT Web or desktop clients:

```bash
python3 mcp_bridge/record_mcp_session.py --tunnel
```

## Repository Structure

- `crates/aleph-kernel/`: `#![no_std]` `#![forbid(unsafe_code)]` Rust flight kernel (`lib.rs`, `types.rs`, `clock.rs`, `baseline_gen0.rs` immutable TCB; `evolved.rs` mutable object genome).
- `crates/aleph-m7-elf/`: bare-metal STM32H747 Cortex-M7 linker script (`stm32h747.ld`) and ELF harness executed in Unicorn QEMU-TCG.
- `crates/aleph-ffi/` and `crates/aleph-bbl/`: C-ABI library, ARM64 UMA WCET benchmark, and pure-Rust Betaflight `.bbl`/`.bfl` decoder.
- `tcb/`: immutable verification gates (`silicon_gate.py`, `sgm_gate.py`, `bbl_gate.py`, `mekf_gate.py`, `sitl_gate.py`, `sitl_runner.py`, `harness_shift.py`, `evaluator.py`).
- `meta_improver/`: mutable Python self-improvement harness (`diagnose.py`, `select_and_breed.py`, `preflight_verifier.py`, `propose_patch.py`), currently holding dual-certified `Meta v6` (with `archive/meta_v0` through `archive/meta_v6` preserved).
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
