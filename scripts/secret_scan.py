"""Small, deterministic secret scanner for tracked or staged Git content.

Harness: generic (copied from the earlier harness 2026-11-16, unchanged)."""

from __future__ import annotations

import argparse
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path


PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("OpenAI key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{32,}")),
    ("Anthropic key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36}\b")),
    ("GitHub PAT", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{22,}")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    (
        "generic secret assignment",
        re.compile(
            r"\b(?:[A-Za-z0-9_]*?(?:api_key|apikey|secret|token|password)[A-Za-z0-9_]*)"
            r"\s*(?:=|:)\s*['\"][A-Za-z0-9_\-/+=.]{16,}['\"]",
            re.IGNORECASE,
        ),
    ),
)


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    pattern: str
    match: str

    @property
    def masked(self) -> str:
        return f"{self.match[:4]}…"


def _git(*args: str, input_bytes: bytes | None = None) -> bytes:
    return subprocess.run(
        ["git", *args], input=input_bytes, check=True, stdout=subprocess.PIPE
    ).stdout


def _paths_for_staged() -> list[str]:
    output = _git("diff", "--cached", "--name-status", "-M").decode()
    paths: list[str] = []
    for line in output.splitlines():
        fields = line.split("\t")
        status = fields[0]
        if status[:1] not in {"A", "C", "M", "R"}:
            continue
        paths.append(fields[-1])
    return paths


def _paths_for_all() -> list[str]:
    return _git("ls-files").decode().splitlines()


def _content(path: str, staged: bool) -> bytes:
    if staged:
        return _git("show", f":{path}")
    return Path(path).read_bytes()


def scan_content(path: str, content: bytes) -> list[Finding]:
    if b"\0" in content[:8192]:
        return []
    findings: list[Finding] = []
    for number, line in enumerate(content.decode("utf-8", errors="replace").splitlines(), 1):
        if "secret-scan: allow" in line:
            continue
        for pattern_name, pattern in PATTERNS:
            for match in pattern.finditer(line):
                findings.append(Finding(path, number, pattern_name, match.group(0)))
    return findings


def scan(*, staged: bool) -> list[Finding]:
    findings: list[Finding] = []
    for path in _paths_for_staged() if staged else _paths_for_all():
        try:
            findings.extend(scan_content(path, _content(path, staged)))
        except FileNotFoundError:
            if not staged:
                continue
            raise
        except (OSError, subprocess.CalledProcessError) as exc:
            raise RuntimeError(f"could not scan {path}: {exc}") from exc
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--all", action="store_true")
    mode.add_argument("--staged", action="store_true")
    args = parser.parse_args(argv)
    findings = scan(staged=args.staged)
    for finding in findings:
        print(f"{finding.path}:{finding.line}  {finding.pattern}  {finding.masked}")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
