# aleph-godel Design Architecture

This document records the architecture, mathematical contracts, verification boundaries, and research grounding behind `aleph-godel`, a Physical Recursive Self-Improvement (Physical RSI) research platform built on Elodin v0.22.0, Aleph flight-software patterns, Betaflight 2026.6.1 8 kHz lockstep SITL, bare-metal STM32H747 Cortex-M7 verification, and external physical drone datasets.

## 1. Problem Formulation and Dual-Audience Intuition

In a modern autonomous quadcopter such as Elodin Aleph (STM32H747 Cortex-M7 inner flight controller paired with an NVIDIA Jetson Orin NX companion computer running `elodin-db` and state estimation), three failure classes compound in the real world:

1. Companion stall and stale estimation: when the Orin stalls for 250 to 550 milliseconds under GPU or memory contention, a fixed-step Multiplicative Extended Kalman Filter (MEKF) that drops skipped IMU frames and keeps constant process noise `Q(dt)` falls behind true vehicle attitude and shrinks its covariance ellipsoid far below real error (severe overconfidence).
2. Unobserved inner-loop or flight-controller faults: real physical quadcopter logs exhibit SD logging stalls, abrupt armed mid-air flight-controller freezes (`heartbeat` silence), and motor saturation or actuator loss events that occur too fast or asymmetrically for static threshold monitors.
3. Coupled recovery corridor breaches: when a double-burst stall coincides with a crosswind gust or partial motor loss inside a 1.25 m corridor, an open-loop or purely velocity-damped recovery law without wall-distance Control Barrier Function (CBF) restoring feedback breaches the corridor wall.

From first principles, the goal of `aleph-godel` is not to tune three scalar parameters offline. The goal is to build a hardware-grounded self-improving system across the Physical RSI taxonomy (`L0` through `L5`, Zhou et al., arXiv:2610.18842):

- Level 0 (Baseline): frozen `gen_000` combining `aleph-margin`'s detector/recovery baseline with upstream fixed-`dt` `fsw/mekf`.
- Level 3 (Object-Level RSI): an automated loop with a fixed meta-improver (`Meta v0`) that rewrites the `#![no_std]` Rust flight kernel `crates/aleph-kernel/src/evolved.rs`.
- Level 4 (Metacognitive RSI): a meta-agent inspects raw filesystem failure traces from Stage 1 and rewrites the actual executable Python code of its own improvement harness (`meta_improver/diagnose.py`, `select_and_breed.py`, `preflight_verifier.py`, `propose_patch.py`), prunes dead scaffolding, resets `evolved.rs` to frozen `gen_000`, and re-evolves under the exact same LLM call budget.
- Loop 2 (Co-Evolutionary Adversary): a bounded Monte Carlo falsifier (`scenarios/adversary_search.py`) searches for physically plausible compound disturbances that break or narrow the current champion's corridor margin, permanently freezing discovered counterexamples into `witnesses/` for co-evolutionary defense.
- Level 5 (Out-of-Distribution Transfer): frozen `Meta v*` and `Meta v0` run head-to-head with no further meta-edits on an unseen crosswind-shear plus gate-offset transfer regime, followed by a single blind evaluation on never-touched sealed physical corpora (`blackbox_sealed`, Swiss `uzh_indoor_45_2`, and `unseen_l5` Betaflight 8 kHz lockstep scenarios).

## 2. Strictly Bounded Mutable Genomes vs. Immutable TCB

Recursive self-improvement is meaningless if the evolving agent can edit its own evaluator, relax safety limits, or memorize test labels. `aleph-godel` enforces a strict cryptographic boundary between the Immutable Trusted Computing Base (TCB) and the mutable genomes.

### Immutable TCB (Cryptographically Hashed into Every Receipt)

Every candidate receipt stamps `tcb_sha256` computed over:

- `crates/aleph-kernel/src/lib.rs`, `types.rs`, `clock.rs`, `baseline_gen0.rs`: enforces `#![no_std]`, `#![forbid(unsafe_code)]` (in non-test builds), `#![deny(clippy::unwrap_used, clippy::expect_used, clippy::panic)]`, static DTCM size cap `core::mem::size_of::<EvolvedKernel>() <= 6144`, `TcbWrappedKernel` output sanitization (unit-norm quaternions, Sylvester-positive-definite packed-6 covariance, hard tilt-cone clamping, exact zero-perturbation passthrough when `!inp.engage`), thread-local zero-heap allocation proof (`CountingAlloc == 0`), and 10,000-case adversarial `proptest` fuzzing.
- `tcb/silicon_gate.py`: compiles the `thumbv7em-none-eabihf` bare-metal STM32H747 ELF via `rust-lld`, verifies 0 reachable panic/unwind symbols via `llvm-nm`, verifies Flash <= 32 KiB, DTCM <= 8 KiB, and hot stack frame <= 1 KiB via `llvm-size` and `llvm-objdump`, executes 2,000 ticks of actual compiled ARM Cortex-M7 machine code inside Unicorn QEMU-TCG (`UC_CPU_ARM_CORTEX_M7`) asserting bit-exact 64-bit FNV-1a parity against native `arm64`, discharges four Z3 5.5.0 SMT safety proofs (`UNSAT`), measures ARM64 4x64 MiB UMA contention WCET, and checks Orin NX `aarch64-unknown-linux-gnu` compilation.
- `tcb/sgm_gate.py`: implements the Statistical Godel Machine (Wu et al., arXiv:2510.10232) predictable 3-scale Kelly betting e-process and Confirm-Triggered Harmonic Spending (CTHS).
- `tcb/bbl_gate.py`, `tcb/mekf_gate.py`, `tcb/sitl_gate.py`, `tcb/evaluator.py`, `tcb/harness_shift.py`: immutable physical verification pipelines and HARNESS-SHIFT regression analyzer (arXiv:2612.06385).

### Mutable Genomes

1. Object Genome (`crates/aleph-kernel/src/evolved.rs`): implements `step_guard`, `step_mekf`, and `step_recovery`.
2. Meta-Genome (`meta_improver/{diagnose.py, select_and_breed.py, preflight_verifier.py, propose_patch.py}`): executable Python self-improvement harness, sandbox-validated for AST syntax, API contract, dead-rule pruning, and zero TCB or sealed-split access.
3. Co-Evolutionary Adversary Bounds (`scenarios/adversary_spec.toml`): physically bounded disturbance search space for Loop 2 falsification.

## 3. Unified Anytime-Valid Statistical Theory

A single sequential hypothesis-testing primitive governs both online flight-fault detection inside the STM32H747 kernel and offline recursive self-modification promotion inside `tcb/sgm_gate.py`:

### Online Flight Detection (Shiryaev-Roberts E-Detector)

Following Ramdas et al. (arXiv:2608.12660), `step_guard` accumulates a multi-scale mixture e-process over 25 ms residual blocks:

$$
R_t = e_t \cdot (1 + R_{t-1}), \qquad e_t = \frac{1}{3} \sum_{j=1}^{3} \exp\left(\lambda_j z_t - \frac{1}{2}\lambda_j^2\right)
$$

Under nominal flight ($H_0$), $\mathbb{E}_{H_0}[e_t \mid \mathcal{F}_{t-1}] \le 1$, which controls the average run length to false alarm ($\text{ARL}_0 \ge B$) without fragile fixed-sample window tuning.

### Offline RSI Promotion (SGM Betting E-Process + CTHS)

Following Statistical Godel Machine (Wu et al., arXiv:2510.10232), candidate revision $C'$ vs. parent $C$ produces bounded paired physical utility differences $D_i = u(C', x_i) - u(C, x_i) \in [-1, 1]$ ordered in a deterministic $\mathcal{F}_0$-measurable cross-domain interleaved sequence (`mekf`, `sitl`, `bbl`). The 3-scale predictable Kelly betting e-process computes:

$$
E_n = \frac{1}{3} \sum_{m=1}^{3} \prod_{i=1}^{n} \left(1 + \lambda_{i,m} D_i\right), \qquad \lambda_{i,m} \in [0, 0.95] \text{ strictly } \mathcal{F}_{i-1}\text{-measurable}
$$

Under the null hypothesis $H_0: \mathbb{E}[D_i \mid \mathcal{F}_{i-1}] \le 0$, $\{E_n\}$ is a nonnegative supermartingale with $\mathbb{E}_{H_0}[E_n] \le 1$. Z3 5.5.0 formally verifies both positivity ($1 + \lambda D > 0$) and the null drift inequality ($1 + \lambda \mu_D \le 1$).

Confirm-Triggered Harmonic Spending (CTHS) indexes significance spending by actual confirmation events $c = 1, 2, \dots$ rather than rejected proposals:

$$
\alpha_c = \frac{6 \alpha_{\text{global}}}{\pi^2 c^2}, \qquad \sum_{c=1}^{\infty} \alpha_c = \alpha_{\text{global}} = 0.05
$$

By Ville's inequality, familywise Type-I error across all recursive promotion rounds remains bounded by $\alpha_{\text{global}} \le 0.05$, while rejected edits cost zero alpha budget.

## 4. External Independent Oracles

No single self-written test suffices to validate Physical RSI. Every certified champion must simultaneously satisfy five external independent oracles:

1. Unicorn QEMU-TCG ARM Cortex-M7 Emulator (`UC_CPU_ARM_CORTEX_M7`, FPv5-D16 enabled): executes the linked bare-metal `thumbv7em-none-eabihf` ELF binary instruction-by-instruction and verifies bit-exact 64-bit FNV-1a parity against native `arm64`.
2. Z3 5.5.0 SMT Solver: proves recovery tilt-cone enforcement, packed-6 covariance positive-definiteness via Sylvester principal minors, SGM supermartingale nonnegativity/drift, and MEKF process-noise monotonicity (`UNSAT` counterexample search).
3. Unmodified Betaflight 2026.6.1 SITL + Elodin v0.22.0 `TruthCourseReferee`: 8 kHz lockstep aerodynamics and real PID flight firmware over UDP lockstep.
4. University of Zurich UZH-FPV Drone Racing Dataset: 500 Hz Qualcomm Snapdragon IMU streams evaluated against millimeter-accurate Leica laser-tracker 6-DoF quaternion ground truth (`uzh_indoor_forward_5` dev vs. `uzh_indoor_45_2` sealed unseen), paired with live unmodified `elodin-db v0.22.0` TCP round-trip telemetry.
5. Real Physical Betaflight `.bbl`/`.bfl` Logs: 13 SHA-256-pinned real quadcopter flight logs (0 synthetic logs) split strictly into 7 Dev flights (`blackbox_dev/MANIFEST.json`) and 6 never-touched Sealed held-out flights (`blackbox_sealed/MANIFEST.json`).

## 5. Native Elodin v0.22.0 3D Observatory Architecture

`observatory/schematic.py` and `observatory/stream_evolution.py` populate a portable `elodin-db v0.22.0` archive (`saved_dbs/aleph_godel_observatory_db`) viewed directly in native Metal/Bevy `elodin editor` across four coordinated tabs:

1. Ghost Fleet 3-Gate Arena: synchronized `gen_000` (crimson PBR quadrotor) vs. RSI Champion (cyan PBR quadrotor), live Cranelift-JITted `@ui.kernel` 3D Cholesky covariance ellipsoids, crosswind and recovery `ui.vector_arrow` overlays, corridor drift telemetry, and structured `ui.log_stream` (`godel.events`).
2. Monte Carlo Failure Cone: 6 paired 8 kHz Betaflight trajectories showing `gen_000` dispersion collapsing into the certified champion envelope, plus the worst Loop 2 co-evolutionary adversary trace in amber.
3. UZH-FPV Leica and MEKF: Leica ground-truth vehicle (ivory PBR quadrotor) alongside `gen_000` fixed-`dt` MEKF vs. RSI pre-integrated MEKF, synchronized attitude `ui.horizon_gauge` instruments, and `@ui.kernel` covariance volume traces.
4. SGM Lineage Audit: generation-by-generation composite score, Pareto hypervolume, SGM betting e-value vs. CTHS threshold, remaining global FWER alpha wealth, STM32H747 Flash KiB, `.bbl` nominal FPR, live `ui.query_table` SQL inspection, and `ui.action_pane`.

## 6. Research References and arXiv Attribution

This repository builds directly on publicly posted arXiv preprints accessed in accordance with arXiv Terms of Use (`https://info.arxiv.org/help/api/index.html`):

- Zhou et al. (2026), Physical Recursive Self-Improvement (L0-L5 Taxonomy): https://arxiv.org/abs/2610.18842
- Wu et al. (2025), Statistical Godel Machine (Anytime-Valid E-Processes and CTHS): https://arxiv.org/abs/2510.10232
- Ramdas et al. (2026), Anytime-Valid Sequential Change Detection via E-Detectors: https://arxiv.org/abs/2608.12660
- Hyperagents (2026), Metacognitive Self-Modifying Agents: https://arxiv.org/abs/2603.19461
- Meta-Harness (2026), Trace-Level Filesystem Harness Evolution: https://arxiv.org/abs/2603.28052
- Mendel Godel Machine (2026), Comparative Evolutionary Inheritance: https://arxiv.org/abs/2608.07645
- Anydev-Auto (2026), Autonomous Self-Improving Engineering Harnesses: https://arxiv.org/abs/2612.10445
- HARNESS-SHIFT (2026), Disagreement Acquisition and Regression Preservation: https://arxiv.org/abs/2612.06385
- RSI4S-Bench (2026), Scientific Benchmarks for Recursive Self-Improvement: https://arxiv.org/abs/2612.10785
- Darwin Godel Machine (2025), Open-Ended Archive Evolution: https://arxiv.org/abs/2505.22954
- AlphaEvolve (2025), Evolutionary Coding Agent for Scientific Discovery: https://arxiv.org/abs/2506.13131
- Evolutionary Safety (2026), Heritable Invariants Under Self-Modification: https://arxiv.org/abs/2609.31186
- Evolutionary AI Control (2026), Co-Evolutionary Falsification Protocols: https://arxiv.org/abs/2611.31312
- Safin-1.5 (2026), Embedded Safe Control Synthesis: https://arxiv.org/abs/2610.40751
- Delmerico et al. (2019), UZH-FPV Drone Racing Dataset (ICRA 2019): https://rpg.ifi.uzh.ch/uzh-fpv.html
