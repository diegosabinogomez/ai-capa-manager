"""Fast staged-content checks used by the versioned pre-commit hook.

Harness: generic (copied from the earlier harness 2026-11-16; calls check.ruff_violations).
"""

from __future__ import annotations

from pathlib import PurePosixPath

from scripts import check, secret_scan


MAX_STAGED_BLOB_BYTES = 5_242_880


def blocked_name_reason(path: str) -> str | None:
    name = PurePosixPath(path).name
    if name.startswith(".env") and name != ".env.example":
        return "blocked environment file"
    if ".sqlite3" in name:
        return "blocked SQLite file"
    return None


def staged_paths() -> list[str]:
    return [
        path
        for status, _, path in check.parse_name_status(check.staged_name_status())
        if status in {"A", "C", "M", "R"}
    ]


def main() -> int:
    problems: list[tuple[str, str]] = []
    paths = staged_paths()
    for path in paths:
        reason = blocked_name_reason(path)
        if reason:
            problems.append((path, reason))
            continue
        size = len(check.git_blob(f":{path}"))
        if size > MAX_STAGED_BLOB_BYTES:
            problems.append((path, f"staged blob exceeds {MAX_STAGED_BLOB_BYTES} bytes"))
    for finding in secret_scan.scan(staged=True):
        problems.append((finding.path, f"{finding.pattern} {finding.masked}"))
    ruff_findings, _ = check.ruff_violations("HEAD", staged=True)
    for path, violation in ruff_findings:
        location = violation["location"]
        assert isinstance(location, dict)
        problems.append(
            (path, f"ruff {violation['code']}:{location['row']}:{location['column']} {violation['message']}")
        )
    for path, reason in problems:
        print(f"{path}: {reason}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
