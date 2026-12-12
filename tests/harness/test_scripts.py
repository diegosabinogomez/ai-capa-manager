"""Smoke tests for the harness scripts. Harness: generic."""

from __future__ import annotations

import tomllib

import pytest

from scripts import check, precommit, secret_scan

pytestmark = pytest.mark.harness


def test_secret_scan_finds_anthropic_key() -> None:
    fake = b'key = "sk-ant-' + b"a" * 30 + b'"\n'
    findings = secret_scan.scan_content("x.py", fake)
    assert {f.pattern for f in findings} >= {"Anthropic key"}
    assert all(f.masked.endswith("…") for f in findings)


def test_secret_scan_allow_comment_and_binary_are_skipped() -> None:
    allowed = b'key = "sk-ant-' + b"a" * 30 + b'"  # secret-scan: allow\n'
    assert secret_scan.scan_content("x.py", allowed) == []
    assert secret_scan.scan_content("x.bin", b"\0sk-ant-" + b"a" * 30) == []


@pytest.mark.parametrize(
    ("path", "blocked"),
    [(".env", True), ("sub/.env.local", True), (".env.example", False), ("db.sqlite3", True), ("a.py", False)],
)
def test_precommit_blocked_names(path: str, blocked: bool) -> None:
    assert (precommit.blocked_name_reason(path) is not None) is blocked


def test_parse_pytest_output_counts_and_items() -> None:
    output = (
        "=========================== short test summary info ============================\n"
        "FAILED tests/test_a.py::test_x - AssertionError\n"
        "==================== 1 failed, 3 passed in 0.10s ====================\n"
    )
    result = check.parse_pytest_output(output)
    assert result is not None
    assert result.counts["failed"] == 1 and result.counts["passed"] == 3
    assert result.items["failed"][0].node == "tests/test_a.py::test_x"


@pytest.mark.parametrize("pin", ["3.12", "3.12\n"])
def test_interpreter_problem_accepts_pinned_minor(pin: str) -> None:
    assert check.interpreter_problem((3, 12, 13), pin) is None


@pytest.mark.parametrize("version", [(3, 11, 9), (3, 13, 0), (3, 14, 6)])
def test_interpreter_problem_rejects_other_minor(version: tuple[int, int, int]) -> None:
    problem = check.interpreter_problem(version, "3.12\n")
    assert problem is not None
    assert f"{version[0]}.{version[1]}" in problem
    assert "3.12" in problem


@pytest.mark.parametrize("pin", [None, "", "3", "3.12.1", "py312", "3.12\n3.13", "3.12\n\n", " 3.12"])
def test_interpreter_problem_rejects_bad_pin(pin: str | None) -> None:
    assert check.interpreter_problem((3, 12, 13), pin) is not None


@pytest.mark.parametrize(("contents", "expected"), [("3.12\n", "3.12\n"), (None, None)])
def test_read_python_pin_reads_given_root(tmp_path, contents: str | None, expected: str | None) -> None:
    if contents is not None:
        (tmp_path / ".python-version").write_text(contents)
    assert check.read_python_pin(tmp_path) == expected


def test_check_main_stops_on_wrong_interpreter(monkeypatch, capsys) -> None:
    monkeypatch.setattr(check, "running_version", lambda: (3, 14, 6))

    def should_not_run(*args, **kwargs):
        raise AssertionError("check.run must not be called")

    monkeypatch.setattr(check, "run", should_not_run)
    assert check.main(["--base", "HEAD"]) == 1
    output = capsys.readouterr().out
    assert any(line.startswith("interpreter ... FAIL") for line in output.splitlines())
    assert "RESULT: FAIL" in output
    assert not any(line.startswith("pytest ........") for line in output.splitlines())


def test_check_main_reads_python_pin_from_repo_root_not_cwd(tmp_path, monkeypatch) -> None:
    class _ReachedPytest(Exception):
        pass

    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.email", "t@example.invalid")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / ".python-version").write_text("3.99\n")
    _git(tmp_path, "add", ".python-version")
    _git(tmp_path, "commit", "-q", "-m", "base")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(check, "running_version", lambda: (3, 12, 13))

    def reached_pytest(*args, **kwargs):
        raise _ReachedPytest

    monkeypatch.setattr(check, "run", reached_pytest)
    with pytest.raises(_ReachedPytest):
        check.main(["--base", "HEAD"])


def test_python_pins_agree() -> None:
    assert (check.REPO_ROOT / ".python-version").read_bytes() == b"3.12\n"
    pyproject = tomllib.loads((check.REPO_ROOT / "pyproject.toml").read_text())
    lock = tomllib.loads((check.REPO_ROOT / "uv.lock").read_text())
    assert pyproject["project"]["requires-python"] == ">=3.12,<3.13"
    assert pyproject["tool"]["ruff"]["target-version"] == "py312"
    assert lock["requires-python"] == "==3.12.*"


def test_running_interpreter_matches_python_pin() -> None:
    assert check.interpreter_problem(check.running_version(), check.read_python_pin(check.REPO_ROOT)) is None


def test_parse_name_status_handles_renames_and_deletes() -> None:
    parsed = check.parse_name_status("M\ta.py\nR100\told.py\tnew.py\nD\tgone.py")
    assert parsed == [("M", None, "a.py"), ("R", "old.py", "new.py"), ("D", None, "gone.py")]
    assert check.baseline_mapping("D", None, "gone.py") == (None, False)
    assert check.baseline_mapping("R", "old.py", "new.py") == ("old.py", True)
    assert check.baseline_mapping("A", None, "a.py") == (None, True)


def _git(cwd, *args: str) -> None:
    import subprocess

    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def test_ruff_violations_swapped_violation_is_not_hidden(tmp_path, monkeypatch) -> None:
    """Removing one F401 and adding another must still report the new one (Codex critique 2026-11-16)."""
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.email", "t@example.invalid")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "m.py").write_text("import os\n")
    _git(tmp_path, "add", "m.py")
    _git(tmp_path, "commit", "-q", "-m", "base")
    (tmp_path / "m.py").write_text("import sys\n")
    monkeypatch.chdir(tmp_path)
    findings, checked = check.ruff_violations("HEAD")
    assert checked == 1
    assert [str(v["code"]) for _, v in findings] == ["F401"]
    assert "sys" in str(findings[0][1]["message"])
