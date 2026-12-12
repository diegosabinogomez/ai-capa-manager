"""The sole network boundary for MAUDE snapshot downloads."""

from __future__ import annotations

import argparse
import base64
from datetime import date, datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import urllib.error
import urllib.request

from capa.maude import (
    API_URL,
    CREDIT_LINE,
    DOWNLOADER_VERSION,
    MaudeQuery,
    SnapshotError,
    build_url,
    load_snapshot,
)


DATA_ROOT = Path(__file__).resolve().parents[1] / "data" / "maude"
API_KEY_ENV = "OPENFDA_API_KEY"


class DownloadError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise DownloadError("redirect")


def default_fetch(url: str, timeout: float) -> bytes:
    if not url.startswith(API_URL + "?") or "api_key" in url:
        raise ValueError("invalid URL")
    key = os.environ.get(API_KEY_ENV)
    if not key:
        raise DownloadError("missing_api_key")
    if not re.fullmatch(r"[A-Za-z0-9]{20,64}", key):
        raise DownloadError("bad_api_key")
    if key in url:
        raise ValueError("invalid URL")
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "ai-capa-project-maude-download/1",
            "Authorization": "Basic " + base64.b64encode((key + ":").encode("ascii")).decode("ascii"),
        },
        method="GET",
    )
    try:
        opener = urllib.request.build_opener(NoRedirect)
        return opener.open(request, timeout=timeout).read()
    except DownloadError:
        raise
    except urllib.error.HTTPError:
        raise DownloadError("http_error") from None
    except (urllib.error.URLError, OSError):
        raise DownloadError("network_error") from None


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _inside_data_root(out_dir: Path) -> bool:
    out_path = out_dir.resolve()
    root = DATA_ROOT.resolve()
    return out_path == root or root in out_path.parents


def _parse_response(body: bytes) -> tuple[dict, list, dict]:
    try:
        response = json.loads(body.decode("utf-8"))
    except (AttributeError, UnicodeDecodeError, json.JSONDecodeError):
        raise DownloadError("bad_response") from None
    if not isinstance(response, dict):
        raise DownloadError("bad_response")
    if "error" in response:
        raise DownloadError("api_error")
    results = response.get("results")
    meta = response.get("meta")
    if (not isinstance(results, list) or not isinstance(meta, dict)
            or not isinstance(meta.get("last_updated"), str) or not isinstance(meta.get("results"), dict)
            or not isinstance(meta["results"].get("total"), int)
            or isinstance(meta["results"].get("total"), bool)):
        raise DownloadError("bad_response")
    if not results:
        raise DownloadError("no_results")
    return response, results, meta


def download_snapshot(
    query: MaudeQuery, out_dir: Path, *, fetch=default_fetch, now=_utc_now
) -> Path:
    url = build_url(query)
    current = now()
    if (not isinstance(current, datetime) or current.tzinfo is None
            or current.utcoffset() != timezone.utc.utcoffset(current)):
        raise ValueError("clock must be UTC")
    out_dir = Path(out_dir)
    if not _inside_data_root(out_dir):
        raise DownloadError("out_not_allowed")
    snapshot_id = f"{query.product_code.lower()}-{current:%Y%m%dt%H%M%Sz}"
    target = out_dir / snapshot_id
    temporary = out_dir / f".tmp-{snapshot_id}"
    if os.path.lexists(target) or os.path.lexists(temporary):
        raise FileExistsError(snapshot_id)
    body = fetch(url, 60.0)
    _, results, meta = _parse_response(body)
    provenance = {
        "snapshot_id": snapshot_id,
        "source_url": url,
        "query": {
            "product_code": query.product_code,
            "received_from": query.received_from.isoformat(),
            "received_to": query.received_to.isoformat(),
            "limit": query.limit,
        },
        "downloaded_at": current.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "response_sha256": hashlib.sha256(body).hexdigest(),
        "response_bytes": len(body),
        "openfda_last_updated": meta["last_updated"],
        "results_total": meta["results"]["total"],
        "results_returned": len(results),
        "terms": meta.get("terms", ""),
        "license": meta.get("license", ""),
        "credit": CREDIT_LINE,
        "downloader_version": DOWNLOADER_VERSION,
    }
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        temporary.mkdir()
        (temporary / "response.json").write_bytes(body)
        (temporary / "provenance.json").write_bytes(
            (json.dumps(provenance, indent=2, sort_keys=True) + "\n").encode("utf-8")
        )
        readme = (
            f"{CREDIT_LINE}\n\nSource URL: {url}\nDownload time: {provenance['downloaded_at']}\n"
            f"Terms: {provenance['terms']}\n\n"
            "MAUDE reports are passive, unverified reports: no event rates or causation can be derived from them.\n"
        )
        (temporary / "README.md").write_text(readme, encoding="utf-8")
        temporary.rename(target)
    except Exception:
        if temporary.exists():
            shutil.rmtree(temporary)
        raise
    try:
        load_snapshot(target)
    except SnapshotError:
        shutil.rmtree(target)
        raise
    return target


def _iso_date(value: str) -> date:
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise argparse.ArgumentTypeError("expected ISO date")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError("expected ISO date") from None


def main(argv: list[str] | None = None, *, fetch=default_fetch, now=_utc_now) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--product-code", required=True)
    parser.add_argument("--received-from", required=True, type=_iso_date)
    parser.add_argument("--received-to", required=True, type=_iso_date)
    parser.add_argument("--limit", required=True, type=int)
    parser.add_argument("--out", type=Path, default=DATA_ROOT)
    args = parser.parse_args(argv)
    query = MaudeQuery(args.product_code, args.received_from, args.received_to, args.limit)
    try:
        path = download_snapshot(query, args.out, fetch=fetch, now=now)
    except (DownloadError, SnapshotError) as error:
        print(f"error: {error.code}", file=sys.stderr)
        return 1
    except ValueError:
        print("error: invalid_query", file=sys.stderr)
        return 1
    except FileExistsError:
        print("error: snapshot_exists", file=sys.stderr)
        return 1
    snapshot = load_snapshot(path)
    print(f"snapshot: {path}")
    print(f"results: {snapshot.provenance['results_returned']} of {snapshot.provenance['results_total']}")
    print(f"events: {len(snapshot.events)}")
    for ref, code in snapshot.rejected:
        print(f"rejected {ref}: {code}")
    print(f"rejected total: {len(snapshot.rejected)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
