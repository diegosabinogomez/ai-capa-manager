"""Key test (spec 2026-11-20-maude-download): the downloader talks only to openFDA, writes only to data/maude.

Amendment #1: the openFDA key comes only from OPENFDA_API_KEY, travels only in the Authorization
header, and never reaches the URL, the output or a stored file. Every key here is fake.
Offline only: the HTTP opener is faked, the network is blocked in all tests (tests/conftest.py).
Changed by spec 2026-11-24-warning-letters-download (this copy replaces the one of
2026-11-20-maude-download): the ingest/ network check also allows
ingest/warning_letters_download.py, with the same two urllib modules plus http.client (its
amendment #1). Nothing else changed.
Changed by spec 2026-11-30-recall-download (this copy replaces the one of
2026-11-24-warning-letters-download): the ingest/ network check also allows
ingest/recall_download.py, with urllib.request, urllib.error and http.client. Nothing else changed.
Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import ast
import base64
import inspect
import json
import pathlib
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

import ingest.maude_download as downloader
from capa.maude import MaudeQuery
from ingest.maude_download import (
    API_KEY_ENV,
    DownloadError,
    NoRedirect,
    default_fetch,
    download_snapshot,
    main,
)

TEST_KEY = "TestKey0123456789abcdefABCDEF0123456789"  # fake, 39 characters
OTHER_KEY = "OtherKey9876543210zyxwvuZYXWVU"  # fake, 30 characters


def basic(key: str) -> str:
    return "Basic " + base64.b64encode((key + ":").encode("ascii")).decode("ascii")


AUTH = basic(TEST_KEY)
URL = (
    "https://api.fda.gov/device/event.json?search=device.device_report_product_code:FRN"
    "+AND+date_received:[20250101+TO+20250331]&sort=date_received:asc&limit=1000"
)
NOW = datetime(2026, 11, 20, 10, 15, 0, tzinfo=timezone.utc)
SNAPSHOT_ID = "frn-20261120t101500z"
ARGS = ["--product-code", "FRN", "--received-from", "2025-01-01", "--received-to", "2025-03-31", "--limit", "1000"]
META = {
    "terms": "https://open.fda.gov/terms/",
    "license": "https://open.fda.gov/license/",
    "last_updated": "2026-11-14",
    "results": {"skip": 0, "limit": 1000, "total": 4321},
}
NETWORK_MODULES = {
    "aiohttp", "anthropic", "ftplib", "http", "httpx", "requests", "smtplib", "socket", "ssl",
    "urllib", "urllib3",
}
PROCESS_MODULES = {"multiprocessing", "subprocess"}


def report(key: str, **extra) -> dict:
    return {
        "mdr_report_key": key,
        "date_received": "20250102",
        "event_type": "Malfunction",
        "mdr_text": [{"text_type_code": "Description of Event or Problem", "text": f"REPORT {key}."}],
        **extra,
    }


BODY = json.dumps(
    {"meta": META, "results": [report("1001"), report("1002", event_type="Bad"), report("1001")]}
).encode("utf-8")


class FakeFetch:
    def __init__(self, answer=BODY):
        self.answer = answer
        self.calls = []

    def __call__(self, url, timeout):
        self.calls.append((url, timeout))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeOpener:
    def __init__(self, outcome):
        self.outcome = outcome
        self.opened = []

    def open(self, request, timeout=None):
        self.opened.append((request, timeout))
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return FakeResponse(self.outcome)


@pytest.fixture
def opener(monkeypatch):
    built = {"handlers": None, "opener": None}

    def install(outcome):
        fake = FakeOpener(outcome)

        def build_opener(*handlers):
            built["handlers"] = handlers
            built["opener"] = fake
            return fake

        monkeypatch.setattr(urllib.request, "build_opener", build_opener)
        return fake

    install.built = built
    return install


@pytest.fixture
def key(monkeypatch):
    assert API_KEY_ENV == "OPENFDA_API_KEY"
    monkeypatch.setenv(API_KEY_ENV, TEST_KEY)
    return TEST_KEY


@pytest.mark.req("DATA-1")
def test_default_fetch_sends_one_get_with_the_key_only_in_the_auth_header(opener, key):
    fake = opener(b'{"ok": true}')
    assert default_fetch(URL, 7.0) == b'{"ok": true}'
    handlers = opener.built["handlers"]
    assert len(handlers) == 1
    assert handlers[0] is NoRedirect or isinstance(handlers[0], NoRedirect)
    assert len(fake.opened) == 1
    request, timeout = fake.opened[0]
    assert timeout == 7.0
    assert request.full_url == URL
    assert key not in request.full_url
    assert request.get_method() == "GET"
    assert request.data is None
    assert sorted(request.header_items()) == [
        ("Authorization", AUTH),
        ("User-agent", "ai-capa-project-maude-download/1"),
    ]


@pytest.mark.req("DATA-1")
def test_default_fetch_takes_no_key_argument():
    assert list(inspect.signature(default_fetch).parameters) == ["url", "timeout"]


@pytest.mark.req("DATA-1")
def test_the_key_is_read_again_at_each_call(opener, monkeypatch, key):
    fake = opener(b'{"ok": true}')
    default_fetch(URL, 7.0)
    monkeypatch.setenv(API_KEY_ENV, OTHER_KEY)
    default_fetch(URL, 7.0)
    monkeypatch.delenv(API_KEY_ENV)
    with pytest.raises(DownloadError) as raised:
        default_fetch(URL, 7.0)
    assert raised.value.code == "missing_api_key"
    sent = [dict(request.header_items())["Authorization"] for request, _ in fake.opened]
    assert sent == [AUTH, basic(OTHER_KEY)]


@pytest.mark.req("DATA-1")
@pytest.mark.parametrize(
    ("value", "code"),
    [
        (None, "missing_api_key"),
        ("", "missing_api_key"),
        ("short1234", "bad_api_key"),
        ("a" * 19, "bad_api_key"),
        ("x" * 65, "bad_api_key"),
        (TEST_KEY + "\r\nX-Evil: 1", "bad_api_key"),
        (TEST_KEY[:20] + " " + TEST_KEY[20:], "bad_api_key"),
        (TEST_KEY + ":", "bad_api_key"),
        ("ñ" * 40, "bad_api_key"),
    ],
)
def test_default_fetch_refuses_a_missing_or_malformed_key_before_connecting(
    opener, monkeypatch, capsys, value, code
):
    fake = opener(b'{"ok": true}')
    if value is None:
        monkeypatch.delenv(API_KEY_ENV, raising=False)
    else:
        monkeypatch.setenv(API_KEY_ENV, value)
    with pytest.raises(DownloadError) as raised:
        default_fetch(URL, 7.0)
    assert raised.value.code == code
    assert str(raised.value) == code
    assert opener.built["handlers"] is None
    assert fake.opened == []
    out = capsys.readouterr()
    assert not value or value not in out.out + out.err


@pytest.mark.req("DATA-1")
@pytest.mark.parametrize("valid", ["A1" * 10, "z9" * 32])
def test_keys_of_20_and_64_characters_are_accepted(opener, monkeypatch, valid):
    fake = opener(b'{"ok": true}')
    monkeypatch.setenv(API_KEY_ENV, valid)
    assert default_fetch(URL, 7.0) == b'{"ok": true}'
    assert dict(fake.opened[0][0].header_items())["Authorization"] == basic(valid)


@pytest.mark.req("DATA-1")
@pytest.mark.parametrize("with_key", [True, False])
def test_a_url_with_api_key_is_refused_first_whether_or_not_the_key_is_set(
    opener, monkeypatch, with_key
):
    fake = opener(b'{"ok": true}')
    if with_key:
        monkeypatch.setenv(API_KEY_ENV, TEST_KEY)
    else:
        monkeypatch.delenv(API_KEY_ENV, raising=False)
    with pytest.raises(ValueError) as raised:
        default_fetch(URL + "&api_key=" + OTHER_KEY, 7.0)
    assert opener.built["handlers"] is None
    assert fake.opened == []
    assert OTHER_KEY not in str(raised.value) and URL not in str(raised.value)


@pytest.mark.req("DATA-1")
def test_a_url_carrying_the_key_under_any_name_is_refused(opener, key):
    fake = opener(b'{"ok": true}')
    with pytest.raises(ValueError) as raised:
        default_fetch(URL + "&token=" + key, 7.0)
    assert opener.built["handlers"] is None
    assert fake.opened == []
    assert key not in str(raised.value) and URL not in str(raised.value)


@pytest.mark.req("DATA-1", "DATA-2")
def test_the_key_never_reaches_the_output_or_the_snapshot_files(opener, key, data_root, capsys):
    opener(BODY)
    assert main(ARGS, now=lambda: NOW) == 0
    out = capsys.readouterr()
    for secret in (key, AUTH, AUTH.split()[1]):
        assert secret not in out.out + out.err
        for path in data_root.rglob("*"):
            if path.is_file():
                assert secret.encode("utf-8") not in path.read_bytes(), path


@pytest.mark.req("DATA-1")
def test_main_reports_a_missing_key_and_writes_nothing(opener, monkeypatch, data_root, capsys):
    fake = opener(BODY)
    monkeypatch.delenv(API_KEY_ENV, raising=False)
    assert main(ARGS, now=lambda: NOW) == 1
    assert fake.opened == []
    assert "error: missing_api_key" in capsys.readouterr().err
    assert not data_root.exists() or list(data_root.iterdir()) == []


@pytest.mark.req("DATA-1")
def test_main_never_echoes_a_malformed_key(opener, monkeypatch, data_root, capsys):
    fake = opener(BODY)
    secret = TEST_KEY + "-secret"
    monkeypatch.setenv(API_KEY_ENV, secret)
    assert main(ARGS, now=lambda: NOW) == 1
    assert fake.opened == []
    out = capsys.readouterr()
    assert out.out == ""
    assert out.err == "error: bad_api_key\n"
    assert not data_root.exists() or list(data_root.iterdir()) == []


@pytest.mark.req("DATA-1")
@pytest.mark.parametrize("reason", ["Forbidden", "API_KEY_INVALID " + TEST_KEY])
def test_the_server_error_text_is_never_echoed(opener, key, data_root, capsys, reason):
    opener(urllib.error.HTTPError(URL, 403, reason, {}, None))
    assert main(ARGS, now=lambda: NOW) == 1
    out = capsys.readouterr()
    assert out.out == ""
    assert out.err == "error: http_error\n"
    assert not data_root.exists() or list(data_root.iterdir()) == []


@pytest.mark.req("DATA-1")
@pytest.mark.parametrize(
    ("error", "code"),
    [
        (urllib.error.HTTPError(URL, 500, "Server Error", {}, None), "http_error"),
        (urllib.error.HTTPError(URL, 404, "Not Found", {}, None), "http_error"),
        (urllib.error.URLError("no route"), "network_error"),
        (TimeoutError("slow"), "network_error"),
        (ConnectionResetError("reset"), "network_error"),
    ],
)
def test_default_fetch_turns_transport_errors_into_codes(opener, key, error, code):
    opener(error)
    with pytest.raises(DownloadError) as raised:
        default_fetch(URL, 7.0)
    assert raised.value.code == code
    assert str(raised.value) == code


@pytest.mark.req("DATA-1")
@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_redirects_are_refused(status):
    request = urllib.request.Request(URL)
    with pytest.raises(DownloadError) as raised:
        NoRedirect().redirect_request(request, None, status, "Moved", {}, "https://example.com/elsewhere")
    assert raised.value.code == "redirect"
    assert issubclass(NoRedirect, urllib.request.HTTPRedirectHandler)


@pytest.mark.req("DATA-1")
def test_redirect_raised_inside_the_opener_is_not_hidden(opener, key):
    opener(DownloadError("redirect"))
    with pytest.raises(DownloadError) as raised:
        default_fetch(URL, 7.0)
    assert raised.value.code == "redirect"


@pytest.mark.req("DATA-1")
def test_write_failure_leaves_nothing(tmp_path, monkeypatch):
    def failing_rename(self, target):
        raise OSError("disk full")

    monkeypatch.setattr(downloader, "DATA_ROOT", tmp_path)
    monkeypatch.setattr(pathlib.Path, "rename", failing_rename)
    with pytest.raises(OSError):
        download_snapshot(
            MaudeQuery("FRN", date(2025, 1, 1), date(2025, 3, 31), 1000), tmp_path,
            fetch=FakeFetch(), now=lambda: NOW,
        )
    assert list(tmp_path.iterdir()) == []


@pytest.fixture
def data_root(tmp_path, monkeypatch):
    assert downloader.DATA_ROOT == Path(downloader.__file__).resolve().parents[1] / "data" / "maude"
    root = tmp_path / "repo" / "data" / "maude"
    monkeypatch.setattr(downloader, "DATA_ROOT", root)
    return root


@pytest.mark.req("DATA-1", "DATA-2")
def test_main_writes_under_data_root_and_prints_every_rejection(data_root, capsys):
    fetch = FakeFetch()
    assert main(ARGS, fetch=fetch, now=lambda: NOW) == 0
    assert fetch.calls == [(URL, 60.0)]
    assert sorted(p.name for p in data_root.iterdir()) == [SNAPSHOT_ID]
    lines = capsys.readouterr().out.splitlines()
    assert lines == [
        f"snapshot: {data_root / SNAPSHOT_ID}",
        "results: 3 of 4321",
        "events: 1",
        "rejected 1002: unknown_event_type",
        "rejected 1001: duplicate_report_key",
        "rejected total: 2",
    ]


@pytest.mark.req("DATA-1")
def test_main_accepts_a_folder_inside_data_root(data_root):
    assert main(ARGS + ["--out", str(data_root / "frn")], fetch=FakeFetch(), now=lambda: NOW) == 0
    assert (data_root / "frn" / SNAPSHOT_ID / "provenance.json").is_file()


@pytest.mark.req("DATA-1", "DATA-2")
@pytest.mark.parametrize("where", ["outside", "dotdot", "symlink", "root_parent"])
def test_main_refuses_any_folder_outside_data_root(data_root, tmp_path, capsys, where):
    outside = tmp_path / "outside"
    outside.mkdir()
    if where == "outside":
        out = outside
    elif where == "dotdot":
        out = data_root / ".." / "elsewhere"
    elif where == "root_parent":
        out = data_root.parent
    else:
        data_root.mkdir(parents=True)
        (data_root / "link").symlink_to(outside, target_is_directory=True)
        out = data_root / "link"
    fetch = FakeFetch()
    assert main(ARGS + ["--out", str(out)], fetch=fetch, now=lambda: NOW) == 1
    assert fetch.calls == []
    assert list(outside.iterdir()) == []
    assert "error: out_not_allowed" in capsys.readouterr().err


@pytest.mark.req("DATA-1")
@pytest.mark.parametrize(
    ("args", "fetch_answer", "code"),
    [
        (["--limit", "0"], BODY, "invalid_query"),
        (["--product-code", "frn"], BODY, "invalid_query"),
        ([], DownloadError("network_error"), "network_error"),
        ([], b'{"error": {"code": "NOT_FOUND"}}', "api_error"),
        ([], json.dumps({"meta": META, "results": [{"mdr_report_key": "1"}]}).encode("utf-8"), "no_events"),
    ],
)
def test_main_reports_failures_with_their_code(data_root, capsys, args, fetch_answer, code):
    argv = list(ARGS)
    for flag, value in zip(args[::2], args[1::2]):
        argv[argv.index(flag) + 1] = value
    assert main(argv, fetch=FakeFetch(fetch_answer), now=lambda: NOW) == 1
    assert f"error: {code}" in capsys.readouterr().err
    assert not data_root.exists() or list(data_root.iterdir()) == []


@pytest.mark.req("DATA-1")
def test_main_never_overwrites(data_root, capsys):
    assert main(ARGS, fetch=FakeFetch(), now=lambda: NOW) == 0
    capsys.readouterr()
    second = FakeFetch()
    assert main(ARGS, fetch=second, now=lambda: NOW) == 1
    assert second.calls == []
    assert "error: snapshot_exists" in capsys.readouterr().err


def imported_modules(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module or "")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in {"__import__", "exec", "eval"}, f"{path}: {node.func.id}()"
        elif isinstance(node, ast.Attribute) and node.attr in {"import_module", "system", "popen"}:
            raise AssertionError(f"{path}: {node.attr}")
    return names


@pytest.mark.harness
def test_only_the_downloader_may_use_the_network():
    paths = sorted(Path("ingest").rglob("*.py"))
    assert Path("ingest/maude_download.py") in paths
    for path in paths:
        roots = {name.split(".")[0] for name in imported_modules(path)}
        assert not roots & PROCESS_MODULES, f"{path}: {roots & PROCESS_MODULES}"
        network = {name for name in imported_modules(path) if name.split(".")[0] in NETWORK_MODULES}
        if path == Path("ingest/maude_download.py"):
            assert network <= {"urllib.request", "urllib.error"}, f"{path}: {network}"
        elif path == Path("ingest/warning_letters_download.py"):
            assert network <= {"urllib.request", "urllib.error", "http.client"}, f"{path}: {network}"
        elif path == Path("ingest/recall_download.py"):
            assert network <= {"urllib.request", "urllib.error", "http.client"}, f"{path}: {network}"
        else:
            assert not network, f"{path}: {network}"
