"""The sole network boundary for FDA device-recall snapshot downloads."""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timedelta, timezone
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

import capa.recalls
from capa.recalls import (
    API_URL, CREDIT_LINE, DOWNLOADER_VERSION, QUERY_LIST_PATH, QueryList, QueryListError,
    SnapshotError, build_url, load_query_list, load_snapshot,
)


DATA_ROOT = Path(__file__).resolve().parents[1] / "data" / "recalls"
API_KEY_ENV = "OPENFDA_API_KEY"
USER_AGENT = "ai-capa-project-recall-download/1"
PAUSE_SECONDS = 2.0
MAX_RESPONSE_BYTES = 20_000_000
README_WARNING = "These are raw openFDA recall answers. They hold contact names, phone numbers and addresses: never commit them. Only records produced by the recall mapping (DATA-10) and cleared by the DATA-4 review may reach a versioned file."


class DownloadError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise DownloadError("redirect")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def default_fetch(url: str, timeout: float) -> bytes:
    if not isinstance(url, str) or not url.startswith(API_URL + "?") or "api_key" in url:
        raise ValueError("invalid URL")
    key = os.environ.get(API_KEY_ENV)
    if key is None or key == "":
        raise DownloadError("missing_api_key")
    if re.fullmatch(r"[A-Za-z0-9]{20,64}", key) is None:
        raise DownloadError("bad_api_key")
    if key in url:
        raise ValueError("invalid URL")
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Authorization": "Basic " + base64.b64encode((key + ":").encode("ascii")).decode("ascii"),
        },
        method="GET",
    )
    try:
        opener = urllib.request.build_opener(NoRedirect)
        body = opener.open(request, timeout=timeout).read(MAX_RESPONSE_BYTES + 1)
        if len(body) > MAX_RESPONSE_BYTES:
            raise DownloadError("too_large")
        return body
    except DownloadError:
        raise
    except urllib.error.HTTPError:
        raise DownloadError("http_error") from None
    except (urllib.error.URLError, OSError, http.client.HTTPException):
        raise DownloadError("network_error") from None


def _utc(value: object) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise ValueError("clock must be UTC")
    return value


def _inside_data_root(out_dir: Path) -> Path:
    output = Path(out_dir).resolve()
    root = DATA_ROOT.resolve()
    if output != root and root not in output.parents:
        raise DownloadError("out_not_allowed")
    return output


def _timestamp(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def _answer(body: object) -> dict:
    if not isinstance(body, bytes):
        raise DownloadError("bad_response")
    try:
        answer = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise DownloadError("bad_response") from None
    if "error" in answer if isinstance(answer, dict) else False:
        raise DownloadError("api_error")
    if (not isinstance(answer, dict) or not isinstance(answer.get("results"), list)
            or not isinstance(answer.get("meta"), dict) or not isinstance(answer["meta"].get("last_updated"), str)
            or not isinstance(answer["meta"].get("results"), dict)
            or not isinstance(answer["meta"]["results"].get("total"), int)
            or isinstance(answer["meta"]["results"].get("total"), bool)):
        raise DownloadError("bad_response")
    if not answer["results"]:
        raise DownloadError("no_results")
    return answer


def download_snapshot(query_list: QueryList, out_dir: Path, *, fetch=default_fetch, now=utc_now, sleep=time.sleep) -> Path:
    if not isinstance(query_list, QueryList):
        raise TypeError("query_list")
    if not capa.recalls.is_approved_list(query_list):
        raise DownloadError("list_not_approved")
    start = _utc(now())
    output = _inside_data_root(Path(out_dir))
    snapshot_id = f"rec-{start:%Y%m%dt%H%M%Sz}"
    target = output / snapshot_id
    temporary = output / f".tmp-{snapshot_id}"
    if os.path.lexists(target) or os.path.lexists(temporary):
        raise FileExistsError(snapshot_id)
    answers: list[tuple[object, bytes, datetime, dict]] = []
    for position, query in enumerate(query_list.queries):
        if position:
            sleep(PAUSE_SECONDS)
        body = fetch(build_url(query), 60.0)
        downloaded_at = _utc(now())
        answers.append((query, body, downloaded_at, _answer(body)))
    try:
        output.mkdir(parents=True, exist_ok=True)
        temporary.mkdir()
        responses = temporary / "responses"
        responses.mkdir()
        query_rows: list[dict[str, object]] = []
        for query, body, downloaded_at, answer in answers:
            (responses / f"{query.query_id}.json").write_bytes(body)
            meta = answer["meta"]
            query_rows.append({
                "query_id": query.query_id,
                "source_url": build_url(query),
                "downloaded_at": _timestamp(downloaded_at),
                "response_sha256": hashlib.sha256(body).hexdigest(),
                "response_bytes": len(body),
                "openfda_last_updated": meta["last_updated"],
                "results_total": meta["results"]["total"],
                "results_returned": len(answer["results"]),
                "terms": meta.get("terms", ""),
                "license": meta.get("license", ""),
            })
        provenance = {
            "snapshot_id": snapshot_id,
            "query_list_version": query_list.version,
            "query_list_sha256": query_list.sha256,
            "credit": CREDIT_LINE,
            "downloader_version": DOWNLOADER_VERSION,
            "queries": query_rows,
        }
        (temporary / "provenance.json").write_bytes(
            (json.dumps(provenance, indent=2, sort_keys=True) + "\n").encode("utf-8")
        )
        readme = (
            f"{CREDIT_LINE}\n\n"
            f"Source: https://open.fda.gov (openFDA device/recall, {API_URL})\n"
            f"Query list version: {query_list.version} (sha256 {query_list.sha256})\n"
            f"Download started: {_timestamp(start)}\n\n{README_WARNING}\n"
        )
        (temporary / "README.md").write_text(readme, encoding="utf-8")
        temporary.rename(target)
    except Exception:
        if temporary.exists():
            shutil.rmtree(temporary)
        raise
    try:
        load_snapshot(target, query_list)
    except SnapshotError:
        shutil.rmtree(target)
        raise
    return target


def main(argv: list[str] | None = None, *, fetch=default_fetch, now=utc_now, sleep=time.sleep) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=DATA_ROOT)
    args = parser.parse_args(argv)
    try:
        query_list = load_query_list(QUERY_LIST_PATH)
        path = download_snapshot(query_list, args.out, fetch=fetch, now=now, sleep=sleep)
        imported = load_snapshot(path, query_list)
    except SnapshotError as error:
        for query_id, ref, code in error.rejected:
            print(f"rejected {query_id} {ref}: {code}", file=sys.stderr)
        print(f"error: {error.code}", file=sys.stderr)
        return 1
    except (QueryListError, DownloadError) as error:
        print(f"error: {error.code}", file=sys.stderr)
        return 1
    except FileExistsError:
        print("error: snapshot_exists", file=sys.stderr)
        return 1
    except ValueError:
        print("error: invalid_input", file=sys.stderr)
        return 1
    print(f"snapshot: {path}")
    for row in imported.provenance["queries"]:
        print(f"{row['query_id']}: {row['results_returned']} of {row['results_total']}")
    print(f"records: {len(imported.records)}")
    for query_id, ref, code in imported.rejected:
        print(f"rejected {query_id} {ref}: {code}")
    print(f"rejected total: {len(imported.rejected)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
