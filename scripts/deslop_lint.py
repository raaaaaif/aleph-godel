#!/usr/bin/env python3
"""Deterministic anti-slop linter for prose, docs, Python/Rust code, CSS, and evidence JSON."""

from __future__ import annotations

import re
import sys
from pathlib import Path

BANNED_PROSE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("em_dash", re.compile(r"\u2014")),
    ("spaced_en_dash", re.compile(r"\s\u2013\s")),
    (
        "ai_buzzword",
        re.compile(
            r"\b(delve|tapestry|supercharge|testament|cutting[- ]edge|revolutionize|"
            r"game[- ]changer|holistic|seamless(?:ly)?|unlock(?:ing|s)?|"
            r"plain[- ]english|natural[- ]english|paradigm[- ]shift|synergy|elevate)\b",
            re.IGNORECASE,
        ),
    ),
    ("not_just_but", re.compile(r"\bnot\s+just\b[^.\n]{1,90}\bbut\s+(?:also\s+)?\b", re.IGNORECASE)),
    ("in_todays", re.compile(r"\bin\s+today'?s\b", re.IGNORECASE)),
    ("first_person_plural", re.compile(r"\b(we|our|ours|us)\b", re.IGNORECASE)),
    ("host_path_leak", re.compile(r"/Users/[a-zA-Z0-9._-]+")),
]

BANNED_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001F9FF"
    "\U00002600-\U000027BF"
    "\U0001FA70-\U0001FAFF"
    "]+"
)

BANNED_CSS_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("glassmorphism_blur", re.compile(r"backdrop-filter\s*:\s*blur", re.IGNORECASE)),
    ("purple_hex", re.compile(r"#(?:7c3aed|8b5cf6|a855f7|9333ea|6366f1|ec4899|d946ef)", re.IGNORECASE)),
    ("neon_glow_gradient", re.compile(r"linear-gradient\([^)]*(?:purple|violet|magenta|fuchsia|pink)", re.IGNORECASE)),
]

BANNED_PY_CODE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("silent_except_pass", re.compile(r"except\s+Exception\s*:\s*pass\b")),
    ("placeholder_stub", re.compile(r"#\s*(?:TODO:\s*implement|FIXME:\s*mock|placeholder\s+stub)", re.IGNORECASE)),
]

TEXT_EXTS = {".md", ".txt", ".html"}
CSS_EXTS = {".css"}
PY_EXTS = {".py"}
JSON_EXTS = {".json"}
SKIP_DIRS = {
    ".git",
    "target",
    "node_modules",
    ".venv",
    "blackbox_dev",
    "blackbox_sealed",
    "uzh_fpv",
    "saved_dbs",
    "media",
    "mcp_captures",
    "__pycache__",
}
SKIP_FILES = {"deslop_lint.py", "config.py"}


def strip_code_fences(text: str) -> str:
    return re.sub(r"```.*?```", "", text, flags=re.DOTALL)


def check_readme_random_bold(raw: str, path: Path) -> list[str]:
    issues: list[str] = []
    in_fence = False
    for idx, line in enumerate(raw.splitlines(), 1):
        s = line.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence or not s or s.startswith("#") or s.startswith("|---"):
            continue
        if "**" in s:
            issues.append(f"{path}:{idx}: [readme_inline_bold] {s[:100]}")
    return issues


def lint_file(path: Path, strict_solo: bool = False) -> list[str]:
    issues: list[str] = []
    raw = path.read_text(encoding="utf-8", errors="ignore")

    if path.suffix in JSON_EXTS:
        if "/Users/" in raw:
            issues.append(f"{path}: [host_path_leak] contains /Users/ path")
        return issues

    if path.suffix in CSS_EXTS:
        for idx, line in enumerate(raw.splitlines(), 1):
            for name, pat in BANNED_CSS_PATTERNS:
                if pat.search(line):
                    issues.append(f"{path}:{idx}: [{name}] {line.strip()[:100]}")
        return issues

    if path.suffix in PY_EXTS:
        for idx, line in enumerate(raw.splitlines(), 1):
            for name, pat in BANNED_PY_CODE_PATTERNS:
                if pat.search(line):
                    issues.append(f"{path}:{idx}: [{name}] {line.strip()[:100]}")
        return issues

    cleaned = strip_code_fences(raw) if path.suffix == ".md" else raw
    if path.name == "README.md":
        issues.extend(check_readme_random_bold(raw, path))

    for idx, line in enumerate(cleaned.splitlines(), 1):
        if BANNED_EMOJI_RE.search(line):
            issues.append(f"{path}:{idx}: [emoji] {line.strip()[:100]}")
        if line.lstrip().startswith(">"):
            continue
        # Remove inline code spans when checking prose tokens like 'us'
        prose_line = re.sub(r"`[^`]*`", "", line)
        prose_line = re.sub(r"https?://\S+", "", prose_line)
        for name, pat in BANNED_PROSE_PATTERNS:
            if name == "first_person_plural" and not strict_solo:
                continue
            if pat.search(prose_line):
                issues.append(f"{path}:{idx}: [{name}] {line.strip()[:100]}")
    return issues


def main(argv: list[str]) -> int:
    positional = [a for a in argv[1:] if not a.startswith("--")]
    root = Path(positional[0]).resolve() if positional else Path(__file__).resolve().parent.parent
    strict_solo = "--strict-solo" in argv
    all_issues: list[str] = []

    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.name in SKIP_FILES:
            continue
        if path.suffix in TEXT_EXTS | CSS_EXTS | PY_EXTS | JSON_EXTS:
            solo = strict_solo or path.name == "README.md"
            all_issues.extend(lint_file(path, strict_solo=solo))

    if all_issues:
        print(f"DESLOP LINT FAILED ({len(all_issues)} issue(s)):")
        for issue in all_issues[:60]:
            print(" ", issue)
        return 1
    print(f"DESLOP LINT PASSED: 0 violations under {root.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
