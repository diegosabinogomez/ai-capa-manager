"""Run the deterministic, non-mutating repository quality checks, including the pinned interpreter check.

Harness: generic. Adapted 2026-11-16 from the earlier harness scripts/check.py: same pytest and
secret checks; ruff is zero-tolerance on changed files (see ruff_violations); no --skip-pytest;
the checkout_guard and schema-only probes, which protect the earlier harness's shared DB, are not
included. Bytecode writes are disabled by scripts/check (PYTHONDONTWRITEBYTECODE).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from scripts import secret_scan

REPO_ROOT = Path(__file__).resolve().parents[1]
PYTHON_PIN_FILE = ".python-version"
RUFF_EXCLUDED_PREFIXES: tuple[str, ...] = ()
PYTEST_KINDS = ("passed", "failed", "skipped", "xfailed", "xpassed", "errors")
SUMMARY_COUNT_RE = re.compile(r"(?P<count>\d+)\s+(?P<kind>passed|failed|skipped|xfailed|xpassed|errors?)\b")
SHORT_SUMMARY_RE = re.compile(
    r"^(?P<kind>FAILED|ERROR|XFAIL|XPASS|SKIPPED)\s+(?P<node>.+?)(?:\s+-\s+(?P<reason>.*))?$"
)


@dataclass(frozen=True)
class PytestItem:
    node: str
    reason: str | None


@dataclass(frozen=True)
class PytestResult:
    counts: dict[str, int]
    items: dict[str, list[PytestItem]]


def run(command: list[str], *, input_bytes: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(command, input=input_bytes, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def running_version() -> tuple[int, int, int]:
    return sys.version_info[:3]


def read_python_pin(root: Path) -> str | None:
    pin_path = root / PYTHON_PIN_FILE
    return pin_path.read_text() if pin_path.exists() else None


def interpreter_problem(version: tuple[int, int, int], pin_text: str | None) -> str | None:
    running = f"{version[0]}.{version[1]}"
    if pin_text is None:
        return f"Python {running} has no {PYTHON_PIN_FILE} pin"
    if re.fullmatch(r"3\.\d+\n?", pin_text) is None:
        return f"Python {running} has malformed {PYTHON_PIN_FILE} pin {pin_text!r}"
    pin = pin_text.rstrip("\n")
    if pin != running:
        return f"Python {running} does not match {PYTHON_PIN_FILE} pin {pin}"
    return None


def git_output(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, stdout=subprocess.PIPE).stdout.decode()


def git_blob(spec: str) -> bytes:
    return subprocess.run(["git", "show", spec], check=True, stdout=subprocess.PIPE).stdout


def has_head() -> bool:
    return subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", "HEAD"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode == 0


def staged_name_status() -> str:
    args = ["diff", "--cached", "--name-status", "-M"]
    if has_head():
        args.append("HEAD")
    return git_output(*args)


def parse_pytest_output(output: str) -> PytestResult | None:
    summary_line = next(
        (line for line in reversed(output.splitlines()) if SUMMARY_COUNT_RE.search(line)), None
    )
    if summary_line is None:
        return None
    counts = {kind: 0 for kind in PYTEST_KINDS}
    for match in SUMMARY_COUNT_RE.finditer(summary_line):
        kind = match.group("kind")
        counts["errors" if kind in {"error", "errors"} else kind] = int(match.group("count"))
    items: dict[str, list[PytestItem]] = {kind: [] for kind in ("failed", "error", "xfail", "xpass", "skipped")}
    in_short_summary = False
    for line in output.splitlines():
        if "short test summary info" in line:
            in_short_summary = True
            continue
        if not in_short_summary:
            continue
        match = SHORT_SUMMARY_RE.match(line)
        if match is None:
            continue
        items[match.group("kind").lower()].append(PytestItem(match.group("node"), match.group("reason") or None))
    return PytestResult(counts, items)


def format_counts(counts: dict[str, int]) -> str:
    return ", ".join(f"{counts[kind]} {kind}" for kind in PYTEST_KINDS if counts[kind]) or "0 passed"


def is_ruff_path(path: str) -> bool:
    return path.endswith(".py") and not path.startswith(RUFF_EXCLUDED_PREFIXES)


def parse_name_status(output: str) -> list[tuple[str, str | None, str]]:
    mapped: list[tuple[str, str | None, str]] = []
    for line in output.splitlines():
        fields = line.split("\t")
        kind = fields[0][:1]
        if kind in {"R", "C"}:
            mapped.append((kind, fields[1], fields[2]))
        else:
            mapped.append((kind, None, fields[1]))
    return mapped


def baseline_mapping(name_status: str, old_path: str | None, path: str) -> tuple[str | None, bool]:
    """Return base path and whether a file should be checked."""
    if name_status == "D":
        return None, False
    if name_status in {"M", "R"}:
        return old_path or path, True
    return None, True


def ruff_json(path: str, content: bytes | None = None) -> list[dict[str, object]]:
    command = [sys.executable, "-m", "ruff", "check", "--no-cache", "--output-format", "json"]
    if content is None:
        command.append(path)
    else:
        command.extend(["--stdin-filename", path, "-"])
    completed = run(command, input_bytes=content)
    try:
        return json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"ruff returned invalid JSON for {path}: {completed.stdout.decode()}") from exc


def ruff_violations(base: str, *, staged: bool = False) -> tuple[list[tuple[str, dict[str, object]]], int]:
    """Return every ruff violation in Python files changed vs. base (or staged), and the file count.

    Zero tolerance: a changed or new file must have no violation at all. (the earlier harness
    compares counts per code against the base, which can hide a new violation when another of the
    same code is removed; this repo has no legacy violations, so the stricter rule is used.)
    """
    output = staged_name_status() if staged else git_output("diff", "--name-status", "-M", base)
    findings: list[tuple[str, dict[str, object]]] = []
    checked_files = 0
    for status, old_path, path in parse_name_status(output):
        if not is_ruff_path(path):
            continue
        _, check = baseline_mapping(status, old_path, path)
        if not check:
            continue
        checked_files += 1
        content = git_blob(f":{path}") if staged else None
        findings.extend((path, violation) for violation in ruff_json(path, content))
    if not staged:
        for path in git_output("ls-files", "--others", "--exclude-standard").splitlines():
            if not is_ruff_path(path):
                continue
            checked_files += 1
            findings.extend((path, violation) for violation in ruff_json(path))
    return findings, checked_files


def print_ruff_finding(path: str, violation: dict[str, object]) -> None:
    location = violation["location"]
    assert isinstance(location, dict)
    print(f"{path}:{location['row']}:{location['column']} {violation['code']} {violation['message']}")


def current_base(arg_base: str | None) -> str:
    if arg_base is not None:
        try:
            git_output("rev-parse", "--verify", f"{arg_base}^{{commit}}")
        except subprocess.CalledProcessError as exc:
            raise ValueError(f"invalid --base: {arg_base}") from exc
        return arg_base
    return git_output("merge-base", "HEAD", "main").strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base")
    args = parser.parse_args(argv)
    try:
        git_output("rev-parse", "--show-toplevel")
        base = current_base(args.base)
    except (subprocess.CalledProcessError, ValueError) as exc:
        print(f"usage error: {exc}", file=sys.stderr)
        return 2

    version = running_version()
    problem = interpreter_problem(version, read_python_pin(REPO_ROOT))
    if problem is not None:
        print(f"interpreter ... FAIL  ({problem}; running {sys.executable})")
        print("RESULT: FAIL")
        return 1

    pytest = run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rfExXs"])
    pytest_output = pytest.stdout.decode(errors="replace")
    pytest_result = parse_pytest_output(pytest_output)
    pytest_ok = pytest.returncode == 0 and pytest_result is not None and pytest_result.counts["xpassed"] == 0
    if pytest_result is None:
        print("could not parse pytest output")
    if not pytest_ok:
        print(pytest_output, end="" if pytest_output.endswith("\n") else "\n")

    ruff_findings, ruff_checked_files = ruff_violations(base)
    ruff_ok = not ruff_findings
    for path, finding in ruff_findings:
        print_ruff_finding(path, finding)

    secret_findings = secret_scan.scan(staged=False)
    secrets_ok = not secret_findings
    for finding in secret_findings:
        print(f"{finding.path}:{finding.line}  {finding.pattern}  {finding.masked}")

    print(f"interpreter ... OK    (Python {version[0]}.{version[1]}.{version[2]})")
    if pytest_result is not None:
        print(f"pytest ........ {'OK' if pytest_ok else 'FAIL'}  ({format_counts(pytest_result.counts)})")
    else:
        print("pytest ........ FAIL  (could not parse pytest output)")
    print(f"ruff .......... {'OK' if ruff_ok else 'FAIL'}    ({ruff_checked_files} files vs {base})")
    print(f"secrets ....... {'OK' if secrets_ok else 'FAIL'}    ({len(git_output('ls-files').splitlines())} files)")
    if pytest_result is not None:
        for label, key in (("failed", "failed"), ("xpassed", "xpass")):
            for item in pytest_result.items[key]:
                print(f"{label}: {item.node}" + (f" — {item.reason}" if item.reason else ""))
        xfails = pytest_result.items["xfail"]
        if xfails:
            print(f"xfail (known issues, {len(xfails)}):")
            for item in xfails:
                print(f"  {item.node}" + (f" — {item.reason}" if item.reason else ""))
    passed = pytest_ok and ruff_ok and secrets_ok
    print("RESULT: PASS" if passed else "RESULT: FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
