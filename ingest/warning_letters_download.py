"""The sole network boundary for warning-letter snapshot downloads."""

from __future__ import annotations

import argparse
import datetime
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time
import urllib.request
import urllib.error

from capa.warning_letters import (
    CREDIT_LINE,
    DOWNLOADER_VERSION,
    LETTER_LIST_PATH,
    SLUG_PATTERN,
    URL_PREFIX,
    LetterList,
    LetterListError,
    SnapshotError,
    content_current_as_of,
    load_letter_list,
    load_snapshot,
)


DATA_ROOT = Path(__file__).resolve().parents[1] / "data" / "warning_letters"
USER_AGENT = "ai-capa-project-warning-letters-download/1"
PAUSE_SECONDS = 2.0
MAX_PAGE_BYTES = 2_000_000
README_WARNING = "These are raw FDA warning-letter pages. They hold personal data (names, titles, addresses, e-mail addresses): never commit them or copy any part of them into a versioned file."


class DownloadError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise DownloadError("redirect")


def utc_now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def default_fetch(url: str, timeout: float) -> bytes:
    if not isinstance(url, str) or not url.startswith(URL_PREFIX) or re.fullmatch(SLUG_PATTERN, url[len(URL_PREFIX):]) is None:
        raise ValueError("invalid URL")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="GET")
    try:
        opener = urllib.request.build_opener(NoRedirect)
        body = opener.open(request, timeout=timeout).read(MAX_PAGE_BYTES + 1)
        if len(body) > MAX_PAGE_BYTES:
            raise DownloadError("too_large")
        return body
    except DownloadError:
        raise
    except urllib.error.HTTPError:
        raise DownloadError("http_error") from None
    except (urllib.error.URLError, OSError, http.client.HTTPException):
        raise DownloadError("network_error") from None


def _utc(value: object) -> datetime.datetime:
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() != datetime.timedelta(0):
        raise ValueError("clock must be UTC")
    return value


def _inside_data_root(out_dir: Path) -> Path:
    output = Path(out_dir).resolve()
    root = DATA_ROOT.resolve()
    if output != root and root not in output.parents:
        raise DownloadError("out_not_allowed")
    return output


def _timestamp(value: datetime.datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def download_snapshot(
    letter_list: LetterList, out_dir: Path, *, fetch=default_fetch, now=utc_now, sleep=time.sleep
) -> Path:
    if not isinstance(letter_list, LetterList):
        raise TypeError("letter_list")
    start = _utc(now())
    output = _inside_data_root(Path(out_dir))
    snapshot_id = f"wl-{start:%Y%m%dt%H%M%Sz}"
    target = output / snapshot_id
    temporary = output / f".tmp-{snapshot_id}"
    if os.path.lexists(target) or os.path.lexists(temporary):
        raise FileExistsError(snapshot_id)
    pages: list[tuple[object, bytes, datetime.datetime, object]] = []
    for position, entry in enumerate(letter_list.entries):
        if position:
            sleep(PAUSE_SECONDS)
        body = fetch(entry.url, 60.0)
        downloaded_at = _utc(now())
        if not isinstance(body, bytes):
            raise DownloadError("bad_page")
        try:
            current = content_current_as_of(body)
        except ValueError:
            raise DownloadError("bad_page") from None
        pages.append((entry, body, downloaded_at, current))
    try:
        output.mkdir(parents=True, exist_ok=True)
        temporary.mkdir()
        page_dir = temporary / "pages"
        page_dir.mkdir()
        records: list[dict[str, object]] = []
        for entry, body, downloaded_at, current in pages:
            (page_dir / f"{entry.slug}.html").write_bytes(body)
            records.append({
                "slug": entry.slug,
                "source_url": entry.url,
                "downloaded_at": _timestamp(downloaded_at),
                "page_sha256": hashlib.sha256(body).hexdigest(),
                "page_bytes": len(body),
                "content_current_as_of": current.isoformat(),
            })
        provenance = {
            "snapshot_id": snapshot_id,
            "letter_list_version": letter_list.version,
            "letter_list_sha256": letter_list.sha256,
            "credit": CREDIT_LINE,
            "downloader_version": DOWNLOADER_VERSION,
            "letters": records,
        }
        (temporary / "provenance.json").write_bytes(
            (json.dumps(provenance, indent=2, sort_keys=True) + "\n").encode("utf-8")
        )
        readme = (
            f"{CREDIT_LINE}\n\n"
            f"Source: FDA warning-letter pages under {URL_PREFIX}\n"
            f"Letter list version: {letter_list.version} (sha256 {letter_list.sha256})\n"
            f"Download started: {_timestamp(start)}\n\n{README_WARNING}\n"
        )
        (temporary / "README.md").write_text(readme, encoding="utf-8")
        temporary.rename(target)
    except Exception:
        if temporary.exists():
            shutil.rmtree(temporary)
        raise
    try:
        load_snapshot(target, letter_list)
    except SnapshotError:
        shutil.rmtree(target)
        raise
    return target


def main(argv: list[str] | None = None, *, fetch=default_fetch, now=utc_now, sleep=time.sleep) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=DATA_ROOT)
    args = parser.parse_args(argv)
    try:
        letter_list = load_letter_list(LETTER_LIST_PATH)
        path = download_snapshot(letter_list, args.out, fetch=fetch, now=now, sleep=sleep)
        imported = load_snapshot(path, letter_list)
    except SnapshotError as error:
        for slug, code in error.rejected:
            print(f"rejected {slug}: {code}", file=sys.stderr)
        print(f"error: {error.code}", file=sys.stderr)
        return 1
    except (LetterListError, DownloadError) as error:
        print(f"error: {error.code}", file=sys.stderr)
        return 1
    except FileExistsError:
        print("error: snapshot_exists", file=sys.stderr)
        return 1
    except ValueError:
        print("error: invalid_input", file=sys.stderr)
        return 1
    print(f"snapshot: {path}")
    print(f"letters: {len(imported.letters)} of {len(letter_list.entries)}")
    print(f"items: {sum(len(letter.items) for letter in imported.letters)}")
    for slug, code in imported.rejected:
        print(f"rejected {slug}: {code}")
    print(f"rejected total: {len(imported.rejected)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
