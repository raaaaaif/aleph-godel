"""Canonical TCB paths, Elodin v0.22.0 toolchain bindings, and hard API budget guards."""

from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

# Aligned Elodin v0.22.0 binaries and Python venv (read-only external dependencies)
_HOME = Path.home()
ELODIN_V22_ROOT = Path(os.environ.get("ALEPH_GODEL_ELODIN_ROOT", str(_HOME / "Documents/MARGIN-Recovery-Window")))
ELODIN_BIN = Path(os.environ.get("ALEPH_GODEL_ELODIN_BIN", str(ELODIN_V22_ROOT / ".tools/bin/elodin")))
ELODIN_DB_BIN = Path(os.environ.get("ALEPH_GODEL_ELODIN_DB_BIN", str(ELODIN_V22_ROOT / ".tools/bin/elodin-db")))
ELODIN_PYTHON = Path(os.environ.get("ALEPH_GODEL_ELODIN_PYTHON", str(ELODIN_V22_ROOT / ".venv/bin/python")))

# Read-only upstream Elodin source (for assets, betaflight-sitl modules, and reference FSW)
UPSTREAM_ELODIN = Path(os.environ.get("ALEPH_GODEL_UPSTREAM_ELODIN", str(_HOME / "Documents/Elodin Foundry/upstream/elodin")))
UPSTREAM_ASSETS = UPSTREAM_ELODIN / "assets"
UPSTREAM_BF_SITL = UPSTREAM_ELODIN / "examples/betaflight-sitl"

# Read-only compiled Betaflight 2026.6.1 SITL binary and initial blackbox corpus cache
ALEPH_MARGIN_ROOT = Path(os.environ.get("ALEPH_GODEL_MARGIN_ROOT", str(REPO_ROOT.parent / "aleph-margin")))
BETAFLIGHT_SITL_ELF = Path(
    os.environ.get(
        "ALEPH_GODEL_BF_ELF",
        str(ALEPH_MARGIN_ROOT / "sitl/betaflight/obj/main/betaflight_SITL.elf"),
    )
)
ALEPH_MARGIN_BBL_DIR = ALEPH_MARGIN_ROOT / "blackbox_corpus"

# Foundry environment file (read in-memory only for OPENAI_API_KEY; never printed or written)
FOUNDRY_ENV_FILE = Path(os.environ.get("ALEPH_GODEL_ENV_FILE", str(_HOME / "Documents/Elodin Foundry/.env.elodin-eval")))

# Hard API spend ceiling across the entire automated RSI campaign
DEFAULT_MAX_USD_BUDGET = 6.00
DEFAULT_SMALL_MODEL = os.environ.get("ALEPH_GODEL_MODEL", "gpt-6-luna")

# Immutable TCB files whose combined SHA-256 is stamped into every lineage receipt
IMMUTABLE_TCB_FILES = [
    "crates/aleph-kernel/src/lib.rs",
    "crates/aleph-kernel/src/types.rs",
    "crates/aleph-kernel/src/clock.rs",
    "crates/aleph-kernel/src/baseline_gen0.rs",
    "tcb/sgm_gate.py",
    "tcb/silicon_gate.py",
    "tcb/bbl_gate.py",
    "tcb/mekf_gate.py",
    "tcb/sitl_gate.py",
    "tcb/evaluator.py",
    "tcb/harness_shift.py",
]

# Strictly bounded mutable genomes
MUTABLE_OBJECT_FILE = REPO_ROOT / "crates/aleph-kernel/src/evolved.rs"
MUTABLE_ADVERSARY_FILE = REPO_ROOT / "scenarios/adversary_spec.toml"
MUTABLE_META_FILES = [
    REPO_ROOT / "meta_improver/diagnose.py",
    REPO_ROOT / "meta_improver/select_and_breed.py",
    REPO_ROOT / "meta_improver/preflight_verifier.py",
    REPO_ROOT / "meta_improver/propose_patch.py",
]


def load_openai_api_key() -> str | None:
    """Resolve OPENAI_API_KEY from process env or Foundry's local .env without printing it."""
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if key:
        return key
    if FOUNDRY_ENV_FILE.is_file():
        for line in FOUNDRY_ENV_FILE.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if line.startswith("OPENAI_API_KEY="):
                val = line.split("=", 1)[1].strip().strip('"').strip("'")
                if val:
                    return val
    return None


def cargo_env() -> dict[str, str]:
    """Return subprocess env honoring proxy TLS CA and stripping host paths from binaries."""
    env = os.environ.copy()
    if "SSL_CERT_FILE" in env:
        env["CARGO_HTTP_CAINFO"] = env["SSL_CERT_FILE"]
    home = str(Path.home())
    remap = f"--remap-path-prefix={REPO_ROOT}=/aleph-godel --remap-path-prefix={home}=/build"
    prev = env.get("RUSTFLAGS", "").strip()
    env["RUSTFLAGS"] = f"{prev} {remap}".strip() if prev else remap
    return env


def rel_path_str(p: Path) -> str:
    """Return a clean repo-relative string so no host path ever enters public artifacts."""
    try:
        return str(p.resolve().relative_to(REPO_ROOT.resolve()))
    except ValueError:
        return p.name
