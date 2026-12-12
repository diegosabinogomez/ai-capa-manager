"""Key test (spec 2026-11-30-recall-download): the recall downloader (DATA-9; harness).

The openFDA key read only from OPENFDA_API_KEY at each call, refused before any connection when
missing or malformed, sent only as the basic-auth header, never in a URL, an error or the output;
one plain GET per query of the approved list, in list order, through a no-redirect opener, with a
pause between requests; a size limit; transport errors as codes; writes only under DATA_ROOT,
never overwrites, leaves nothing behind on failure; the CLI's output and errors; the modules'
imports and the ingest/ network boundary.
Offline only: the HTTP opener and the fetch are faked, the network is blocked in all tests
(tests/conftest.py). Every key, firm and person here is fictitious.
Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import ast
import base64
import dataclasses
import http.client
import inspect
import json
import os
import pathlib
import socket
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import capa.recalls as recalls
import ingest.recall_download as downloader
from capa.recalls import API_URL, QUERY_LIST_PATH, SnapshotError, build_url, load_query_list, load_snapshot
from ingest.recall_download import (
    API_KEY_ENV,
    MAX_RESPONSE_BYTES,
    PAUSE_SECONDS,
    README_WARNING,
    USER_AGENT,
    DownloadError,
    NoRedirect,
    default_fetch,
    download_snapshot,
    main,
    utc_now,
)
from tests.product.test_recall_mapping_contract import raw
from tests.product.test_recall_snapshot import (
    IDS,
    LIST,
    SNAPSHOT_ID,
    answer_bytes,
    default_results,
    provenance_bytes,
    provenance_for,
)

KEY = "Abc123Def456Ghi789Jk"  # 20 characters, fictitious
KEY_64 = "Z" * 32 + "9" * 32
URL = build_url(LIST.queries[0])
START = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)
NETWORK_MODULES = {
    "aiohttp", "anthropic", "ftplib", "http", "httpx", "requests", "smtplib", "socket", "ssl",
    "urllib", "urllib3",
}
PROCESS_MODULES = {"multiprocessing", "subprocess"}
CAPA_MODULES = {
    "__future__", "collections.abc", "dataclasses", "datetime", "hashlib", "json", "os", "pathlib",
    "re", "stat", "tomllib", "types",
}
DOWNLOADER_MODULES = {
    "__future__", "argparse", "base64", "datetime", "hashlib", "http.client", "json", "os", "pathlib",
    "re", "shutil", "sys", "time", "urllib.request", "urllib.error", "capa.recalls",
}


# ---------------------------------------------------------------- fakes

class FakeResponse:
    def __init__(self, body=b"{}", read_error=None):
        self.body = body
        self.read_error = read_error
        self.read_sizes = []

    def read(self, size=-1):
        self.read_sizes.append(size)
        if self.read_error is not None:
            raise self.read_error
        return self.body if size is None or size < 0 else self.body[:size]


class FakeOpener:
    def __init__(self, response=None, open_error=None):
        self.response = response if response is not None else FakeResponse()
        self.open_error = open_error
        self.calls = []

    def open(self, request, timeout=None):
        self.calls.append((request, timeout))
        if self.open_error is not None:
            raise self.open_error
        return self.response


@pytest.fixture
def opener(monkeypatch):
    state = {"opener": FakeOpener(), "built": []}

    def build_opener(*handlers):
        state["built"].append(handlers)
        return state["opener"]

    monkeypatch.setattr(urllib.request, "build_opener", build_opener)
    monkeypatch.setenv(API_KEY_ENV, KEY)
    return state


class Clock:
    def __init__(self, *times):
        self.times = list(times) if times else [START] + [START + timedelta(seconds=2 * i) for i in range(13)]
        self.calls = 0

    def __call__(self):
        value = self.times[min(self.calls, len(self.times) - 1)]
        self.calls += 1
        return value


class Log:
    def __init__(self, bodies=None, fail_at=None, error=None):
        answers = default_results()
        self.bodies = bodies or {build_url(q): answer_bytes(answers[q.query_id]) for q in LIST.queries}
        self.fail_at = fail_at
        self.error = error
        self.events = []

    def fetch(self, url, timeout):
        self.events.append(("fetch", url, timeout))
        if self.fail_at is not None and url == build_url(LIST.queries[self.fail_at]):
            raise self.error
        return self.bodies[url]

    def sleep(self, seconds):
        self.events.append(("sleep", seconds))


@pytest.fixture
def root(tmp_path, monkeypatch):
    data_root = tmp_path / "repo" / "data" / "recalls"
    monkeypatch.setattr(downloader, "DATA_ROOT", data_root)
    return data_root


def entries(path):
    return sorted(p.name for p in path.iterdir()) if path.exists() else []


def other_list(tmp_path):
    path = tmp_path / "other-list.toml"
    path.write_bytes(b"# a caller's own list\n" + QUERY_LIST_PATH.read_bytes())
    return path, load_query_list(path)


def never(*args, **kwargs):
    raise AssertionError("must not be called")


# ---------------------------------------------------------------- default_fetch: URL and key

@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("url", [
    None, 5, b"https://api.fda.gov/device/recall.json?x",
    "http://api.fda.gov/device/recall.json?search=x",
    "https://api.fda.gov/device/event.json?search=x",
    "https://api.fda.gov/device/recall.json",
    "https://api.fda.gov/device/recall.jsonx?search=x",
    "https://api.fda.gov/device/recall.json.evil.example?x",
    "https://evil.example/?https://api.fda.gov/device/recall.json?",
    " https://api.fda.gov/device/recall.json?search=x",
    API_URL + "?search=x&api_key=" + KEY,
    API_URL + "?api_key=1",
], ids=repr)
def test_fetch_refuses_other_urls_before_anything(opener, url):
    with pytest.raises(ValueError) as error:
        default_fetch(url, 60.0)
    assert opener["built"] == [] and opener["opener"].calls == []
    assert str(error.value) == "invalid URL"


@pytest.mark.req("DATA-9")
def test_the_url_is_checked_before_the_key(opener, monkeypatch):
    monkeypatch.delenv(API_KEY_ENV)
    with pytest.raises(ValueError):
        default_fetch("https://api.fda.gov/device/event.json?x", 60.0)
    with pytest.raises(ValueError):
        default_fetch(API_URL + "?api_key=x", 60.0)


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("key, code", [
    (None, "missing_api_key"), ("", "missing_api_key"),
    ("A" * 19, "bad_api_key"), ("A" * 65, "bad_api_key"), (KEY[:-1] + "-", "bad_api_key"),
    (KEY + "\n", "bad_api_key"), ("\n" + KEY, "bad_api_key"), (KEY[:10] + " " + KEY[11:], "bad_api_key"),
    ("é" * 20, "bad_api_key"), ("Ａ" * 20, "bad_api_key"), ("٣" * 20, "bad_api_key"),
])
def test_missing_or_malformed_key_refused_before_any_connection(opener, monkeypatch, key, code):
    if key is None:
        monkeypatch.delenv(API_KEY_ENV)
    else:
        monkeypatch.setenv(API_KEY_ENV, key)
    with pytest.raises(DownloadError) as error:
        default_fetch(URL, 60.0)
    assert error.value.code == code and str(error.value) == code
    assert opener["built"] == [] and opener["opener"].calls == []


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("key", [KEY, KEY_64, "a" * 20, "0" * 64])
def test_key_lengths_20_and_64_accepted(opener, monkeypatch, key):
    monkeypatch.setenv(API_KEY_ENV, key)
    opener["opener"].response = FakeResponse(b"body")
    assert default_fetch(URL, 60.0) == b"body"
    request = opener["opener"].calls[0][0]
    assert request.get_header("Authorization") == "Basic " + base64.b64encode((key + ":").encode()).decode()


@pytest.mark.req("DATA-9")
def test_a_url_carrying_the_key_is_refused(opener):
    for url in (URL + "&k=" + KEY, URL + KEY, API_URL + "?" + KEY):
        with pytest.raises(ValueError) as error:
            default_fetch(url, 60.0)
        assert str(error.value) == "invalid URL"
    assert opener["built"] == [] and opener["opener"].calls == []


@pytest.mark.req("DATA-9")
def test_one_plain_get_with_exactly_two_headers(opener):
    opener["opener"].response = FakeResponse(b"answer")
    assert default_fetch(URL, 7.5) == b"answer"
    assert opener["built"] == [(NoRedirect,)]
    (request, timeout), = opener["opener"].calls
    assert timeout == 7.5
    assert request.full_url == URL and request.get_method() == "GET" and request.data is None
    assert dict(request.header_items()) == {
        "User-agent": USER_AGENT,
        "Authorization": "Basic " + base64.b64encode((KEY + ":").encode("ascii")).decode("ascii"),
    }
    assert USER_AGENT == "ai-capa-project-recall-download/1"
    assert opener["opener"].response.read_sizes == [MAX_RESPONSE_BYTES + 1]
    assert KEY not in request.full_url


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("case", ["sent", "http_error", "bad_key", "bad_url"])
def test_fetch_writes_nothing(opener, monkeypatch, capsys, case):
    def no_write(*args, **kwargs):
        raise AssertionError("default_fetch must not write")

    real_open = open

    def guarded_open(file, mode="r", *args, **kwargs):
        if any(flag in mode for flag in "wax+"):
            raise AssertionError("default_fetch must not open a file for writing")
        return real_open(file, mode, *args, **kwargs)

    if case == "http_error":
        opener["opener"].open_error = urllib.error.HTTPError(URL, 500, "x", {}, None)
    if case == "bad_key":
        monkeypatch.setenv(API_KEY_ENV, "short")
    url = "https://api.fda.gov/device/event.json?x" if case == "bad_url" else URL
    before = sorted(str(path) for path in Path.cwd().rglob("*") if ".venv" not in path.parts and ".git" not in path.parts)
    with monkeypatch.context() as blocked:
        blocked.setattr("builtins.open", guarded_open)
        blocked.setattr("io.open", guarded_open)
        for name in ("open", "mkdir", "makedirs", "rename", "replace", "remove", "unlink", "rmdir", "symlink", "link",
                     "truncate", "utime"):
            blocked.setattr(os, name, no_write)
        for name in ("write_bytes", "write_text", "mkdir", "touch", "rename", "replace", "unlink", "rmdir",
                     "symlink_to", "hardlink_to"):
            blocked.setattr(pathlib.Path, name, no_write)
        try:
            default_fetch(url, 1.0)
        except (DownloadError, ValueError):
            pass
    out, err = capsys.readouterr()
    assert out == "" and err == ""
    after = sorted(str(path) for path in Path.cwd().rglob("*") if ".venv" not in path.parts and ".git" not in path.parts)
    assert after == before


@pytest.mark.req("DATA-9")
def test_key_is_read_at_each_call_and_opener_built_each_time(opener, monkeypatch):
    default_fetch(URL, 1.0)
    monkeypatch.setenv(API_KEY_ENV, KEY_64)
    default_fetch(URL, 1.0)
    headers = [request.get_header("Authorization") for request, _ in opener["opener"].calls]
    assert headers == ["Basic " + base64.b64encode((k + ":").encode()).decode() for k in (KEY, KEY_64)]
    assert len(opener["built"]) == 2
    monkeypatch.delenv(API_KEY_ENV)
    with pytest.raises(DownloadError) as error:
        default_fetch(URL, 1.0)
    assert error.value.code == "missing_api_key"


@pytest.mark.req("DATA-9")
def test_fetch_signature_is_exactly_url_and_timeout():
    assert list(inspect.signature(default_fetch).parameters) == ["url", "timeout"]
    assert API_KEY_ENV == "OPENFDA_API_KEY"


@pytest.mark.req("DATA-9")
def test_size_limit(opener):
    assert MAX_RESPONSE_BYTES == 20_000_000
    opener["opener"].response = FakeResponse(b"x" * MAX_RESPONSE_BYTES)
    assert len(default_fetch(URL, 1.0)) == MAX_RESPONSE_BYTES
    opener["opener"].response = FakeResponse(b"x" * (MAX_RESPONSE_BYTES + 1))
    with pytest.raises(DownloadError) as error:
        default_fetch(URL, 1.0)
    assert error.value.code == "too_large"


TRANSPORT = [
    (urllib.error.HTTPError(URL, 403, "Forbidden " + KEY, {}, None), "http_error"),
    (urllib.error.URLError("no route " + URL), "network_error"),
    (OSError("disk " + KEY), "network_error"),
    (ConnectionResetError("reset"), "network_error"),
    (socket.timeout("timed out"), "network_error"),
    (http.client.IncompleteRead(b"partial"), "network_error"),
    (http.client.RemoteDisconnected("gone"), "network_error"),
    (http.client.HTTPException("bad " + URL), "network_error"),
]


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("where", ["open", "read"])
@pytest.mark.parametrize("error, code", TRANSPORT, ids=lambda v: type(v).__name__ if isinstance(v, BaseException) else v)
def test_transport_errors_become_codes_without_cause(opener, where, error, code):
    if where == "open":
        opener["opener"].open_error = error
    else:
        opener["opener"].response = FakeResponse(read_error=error)
    with pytest.raises(DownloadError) as raised:
        default_fetch(URL, 1.0)
    assert raised.value.code == code and str(raised.value) == code and raised.value.args == (code,)
    assert raised.value.__cause__ is None and raised.value.__suppress_context__ is True
    assert KEY not in repr(raised.value) and URL not in repr(raised.value)


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("where", ["open", "read"])
def test_a_download_error_passes_through_unchanged(opener, where):
    error = DownloadError("redirect")
    if where == "open":
        opener["opener"].open_error = error
    else:
        opener["opener"].response = FakeResponse(read_error=error)
    with pytest.raises(DownloadError) as raised:
        default_fetch(URL, 1.0)
    assert raised.value is error


@pytest.mark.req("DATA-9")
def test_no_redirect_is_followed():
    assert issubclass(NoRedirect, urllib.request.HTTPRedirectHandler)
    request = urllib.request.Request(URL)
    with pytest.raises(DownloadError) as error:
        NoRedirect().redirect_request(request, None, 302, "Found", {}, "https://elsewhere.example/")
    assert error.value.code == "redirect"
    assert not isinstance(DownloadError("x"), OSError) and DownloadError("x").code == "x"


# ---------------------------------------------------------------- download_snapshot

@pytest.mark.req("DATA-9")
def test_download_writes_the_snapshot_byte_for_byte(root):
    log = Log()
    target = download_snapshot(LIST, root, fetch=log.fetch, now=Clock(), sleep=log.sleep)
    assert target == root / SNAPSHOT_ID
    assert entries(root) == [SNAPSHOT_ID]
    bodies = {q.query_id: log.bodies[build_url(q)] for q in LIST.queries}
    assert (target / "provenance.json").read_bytes() == provenance_bytes(provenance_for(LIST, bodies))
    assert entries(target / "responses") == sorted(f"{i}.json" for i in IDS)
    for query_id, body in bodies.items():
        assert (target / "responses" / f"{query_id}.json").read_bytes() == body
    assert (target / "README.md").read_bytes() == (
        "Data provided by the U.S. Food and Drug Administration.\n\n"
        "Source: https://open.fda.gov (openFDA device/recall, https://api.fda.gov/device/recall.json)\n"
        f"Query list version: 1 (sha256 {LIST.sha256})\n"
        "Download started: 2026-12-01T10:00:00Z\n\n"
        f"{README_WARNING}\n"
    ).encode("utf-8")
    assert README_WARNING == (
        "These are raw openFDA recall answers. They hold contact names, phone numbers and addresses: "
        "never commit them. Only records produced by the recall mapping (DATA-10) and cleared by the "
        "DATA-4 review may reach a versioned file."
    )
    assert entries(target) == ["README.md", "provenance.json", "responses"]
    assert len(load_snapshot(target, LIST).records) == 14


@pytest.mark.req("DATA-9")
def test_one_get_per_query_in_list_order_with_a_pause_between(root):
    log = Log()
    download_snapshot(LIST, root, fetch=log.fetch, now=Clock(), sleep=log.sleep)
    expected = []
    for position, query in enumerate(LIST.queries):
        if position:
            expected.append(("sleep", PAUSE_SECONDS))
        expected.append(("fetch", build_url(query), 60.0))
    assert log.events == expected
    assert PAUSE_SECONDS == 2.0


@pytest.mark.req("DATA-9")
def test_each_query_gets_its_own_download_time(root):
    times = [START] + [START + timedelta(minutes=7 * i, seconds=i) for i in range(1, 14)]
    log = Log()
    target = download_snapshot(LIST, root, fetch=log.fetch, now=Clock(*times), sleep=log.sleep)
    prov = json.loads((target / "provenance.json").read_bytes())
    assert [entry["downloaded_at"] for entry in prov["queries"]] == [
        t.strftime("%Y-%m-%dT%H:%M:%SZ") for t in times[1:]]
    assert prov["snapshot_id"] == SNAPSHOT_ID


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("value", [None, "list", LIST.queries, dataclasses.asdict(LIST)])
def test_a_non_list_is_a_type_error_before_anything(root, value):
    with pytest.raises(TypeError):
        download_snapshot(value, root, fetch=never, now=never, sleep=never)
    assert not root.exists()


@pytest.mark.req("DATA-9")
def test_an_unapproved_list_is_refused_before_anything(root, tmp_path, monkeypatch):
    for query_list in (dataclasses.replace(LIST, sha256="0" * 64), other_list(tmp_path)[1]):
        with pytest.raises(DownloadError) as error:
            download_snapshot(query_list, root, fetch=never, now=never, sleep=never)
        assert error.value.code == "list_not_approved"
    assert not root.exists()
    other_path, other = other_list(tmp_path)
    one = LIST.queries[0]
    fabricated = recalls.QueryList("1", LIST.sha256, (dataclasses.replace(one, query_id="other-id"),))
    with pytest.raises(DownloadError) as error:
        download_snapshot(fabricated, root, fetch=never, now=never, sleep=never)
    assert error.value.code == "list_not_approved"
    monkeypatch.setattr(recalls, "QUERY_LIST_SHA256", other.sha256)
    with pytest.raises(DownloadError) as error:
        download_snapshot(other, root, fetch=never, now=never, sleep=never)
    assert error.value.code == "list_not_approved"
    assert not root.exists()
    monkeypatch.setattr(recalls, "QUERY_LIST_PATH", other_path)
    log = Log()
    target = download_snapshot(other, root, fetch=log.fetch, now=Clock(), sleep=log.sleep)
    assert json.loads((target / "provenance.json").read_bytes())["query_list_sha256"] == other.sha256


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("clock", [
    lambda: datetime(2026, 12, 1, 10, 0, 0),
    lambda: datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone(timedelta(hours=1))),
    lambda: datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone(timedelta(hours=-5))),
    lambda: datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone(timedelta(seconds=1))),
    lambda: "2026-12-01T10:00:00Z",
    lambda: START.timestamp(),
])
def test_a_non_utc_clock_is_refused_before_any_fetch(root, clock):
    with pytest.raises(ValueError):
        download_snapshot(LIST, root, fetch=never, now=clock, sleep=never)
    assert not root.exists()


@pytest.mark.req("DATA-9")
def test_a_non_utc_time_during_the_download_leaves_nothing(root):
    log = Log()
    clock = Clock(START, START, START.replace(tzinfo=None))
    with pytest.raises(ValueError):
        download_snapshot(LIST, root, fetch=log.fetch, now=clock, sleep=log.sleep)
    assert not root.exists()


@pytest.mark.req("DATA-9")
def test_data_root_default():
    assert downloader.DATA_ROOT == Path(downloader.__file__).resolve().parents[1] / "data" / "recalls"
    assert downloader.DATA_ROOT == Path("data/recalls").resolve()


@pytest.mark.req("DATA-9")
def test_utc_clock_and_defaults():
    value = utc_now()
    assert value.tzinfo is not None and value.utcoffset() == timedelta(0)
    assert abs((datetime.now(timezone.utc) - value).total_seconds()) < 60
    for function in (download_snapshot, main):
        params = inspect.signature(function).parameters
        assert params["fetch"].default is default_fetch
        assert params["now"].default is utc_now
        assert params["sleep"].default is time.sleep
        assert all(params[name].kind is inspect.Parameter.KEYWORD_ONLY for name in ("fetch", "now", "sleep"))


@pytest.mark.req("DATA-9")
def test_out_dir_outside_data_root_refused_before_anything(root, tmp_path):
    root.mkdir(parents=True)
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    sibling = root.parent / "recalls-other"
    link = root / "link-out"
    os.symlink(outside, link)
    for out in (outside, sibling, root / ".." / "maude", tmp_path, link, link / "deeper", root.parent):
        with pytest.raises(DownloadError) as error:
            download_snapshot(LIST, out, fetch=never, now=Clock(), sleep=never)
        assert error.value.code == "out_not_allowed"
    assert entries(outside) == [] and not sibling.exists() and entries(root) == ["link-out"]


@pytest.mark.req("DATA-9")
def test_out_dir_inside_data_root_accepted(root):
    nested = root / "nested" / "deeper"
    log = Log()
    target = download_snapshot(LIST, nested, fetch=log.fetch, now=Clock(), sleep=log.sleep)
    assert target == nested / SNAPSHOT_ID and target.is_dir()


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("name", [SNAPSHOT_ID, f".tmp-{SNAPSHOT_ID}"])
@pytest.mark.parametrize("kind", ["folder", "file", "dangling link"])
def test_an_existing_entry_is_never_overwritten(root, name, kind):
    root.mkdir(parents=True)
    path = root / name
    if kind == "folder":
        path.mkdir()
        (path / "keep.txt").write_text("keep")
    elif kind == "file":
        path.write_text("keep")
    else:
        os.symlink(root / "missing-target", path)
    with pytest.raises(FileExistsError):
        download_snapshot(LIST, root, fetch=never, now=Clock(), sleep=never)
    assert entries(root) == [name]
    if kind == "folder":
        assert (path / "keep.txt").read_text() == "keep"
    elif kind == "file":
        assert path.read_text() == "keep"
    else:
        assert path.is_symlink()


BAD_BODIES = [
    ("not bytes", "text body", "bad_response"),
    ("not utf-8", b"\xff\xfe", "bad_response"),
    ("not json", b"<html>", "bad_response"),
    ("list", b"[]", "bad_response"),
    ("api error", json.dumps({"error": {"code": "NOT_FOUND"}, "results": [raw()],
                              "meta": {"last_updated": "x", "results": {"total": 1}}}).encode(), "api_error"),
    ("no results", json.dumps({"meta": {"last_updated": "x", "results": {"total": 1}}}).encode(), "bad_response"),
    ("results object", json.dumps({"meta": {"last_updated": "x", "results": {"total": 1}}, "results": {}}).encode(), "bad_response"),
    ("no meta", json.dumps({"results": [raw()]}).encode(), "bad_response"),
    ("meta list", json.dumps({"meta": [], "results": [raw()]}).encode(), "bad_response"),
    ("last_updated int", json.dumps({"meta": {"last_updated": 1, "results": {"total": 1}}, "results": [raw()]}).encode(), "bad_response"),
    ("no meta results", json.dumps({"meta": {"last_updated": "x"}, "results": [raw()]}).encode(), "bad_response"),
    ("meta results list", json.dumps({"meta": {"last_updated": "x", "results": []}, "results": [raw()]}).encode(), "bad_response"),
    ("total text", json.dumps({"meta": {"last_updated": "x", "results": {"total": "1"}}, "results": [raw()]}).encode(), "bad_response"),
    ("total bool", json.dumps({"meta": {"last_updated": "x", "results": {"total": True}}, "results": [raw()]}).encode(), "bad_response"),
    ("empty results", json.dumps({"meta": {"last_updated": "x", "results": {"total": 0}}, "results": []}).encode(), "no_results"),
]


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("name, body, code", BAD_BODIES, ids=[item[0] for item in BAD_BODIES])
def test_a_bad_answer_stops_the_download_and_leaves_nothing(root, name, body, code):
    log = Log()
    log.bodies[build_url(LIST.queries[4])] = body
    with pytest.raises(DownloadError) as error:
        download_snapshot(LIST, root, fetch=log.fetch, now=Clock(), sleep=log.sleep)
    assert error.value.code == code
    assert [event for event in log.events if event[0] == "fetch"][-1][1] == build_url(LIST.queries[4])
    assert not root.exists()


@pytest.mark.req("DATA-9")
def test_a_fetch_error_propagates_and_leaves_nothing(root):
    error = DownloadError("http_error")
    log = Log(fail_at=3, error=error)
    with pytest.raises(DownloadError) as raised:
        download_snapshot(LIST, root, fetch=log.fetch, now=Clock(), sleep=log.sleep)
    assert raised.value is error and not root.exists()


@pytest.mark.req("DATA-9")
def test_a_failure_in_an_existing_out_dir_changes_nothing(root):
    root.mkdir(parents=True)
    (root / "keep.txt").write_text("keep")
    log = Log(fail_at=5, error=DownloadError("network_error"))
    with pytest.raises(DownloadError):
        download_snapshot(LIST, root, fetch=log.fetch, now=Clock(), sleep=log.sleep)
    assert entries(root) == ["keep.txt"] and (root / "keep.txt").read_text() == "keep"


@pytest.mark.req("DATA-9")
def test_a_write_failure_leaves_nothing(root, monkeypatch):
    def broken_rename(self, target):
        raise OSError("disk full")

    monkeypatch.setattr(pathlib.Path, "rename", broken_rename)
    log = Log()
    with pytest.raises(OSError):
        download_snapshot(LIST, root, fetch=log.fetch, now=Clock(), sleep=log.sleep)
    assert entries(root) == []


@pytest.mark.req("DATA-9")
def test_a_snapshot_that_does_not_load_is_removed(root):
    bodies = {build_url(q): answer_bytes([raw(product_res_number="bad", root_cause_description=q.root_cause)])
              for q in LIST.queries}
    log = Log(bodies=bodies)
    with pytest.raises(SnapshotError) as error:
        download_snapshot(LIST, root, fetch=log.fetch, now=Clock(), sleep=log.sleep)
    assert error.value.code == "no_records" and len(error.value.rejected) == 13
    assert entries(root) == []


@pytest.mark.req("DATA-9", "DATA-10")
def test_refused_records_keep_the_snapshot(root):
    answers = default_results()
    answers[IDS[2]].append(raw(product_res_number="Z-7777-2021", root_cause_description="Pending"))
    log = Log(bodies={build_url(q): answer_bytes(answers[q.query_id]) for q in LIST.queries})
    target = download_snapshot(LIST, root, fetch=log.fetch, now=Clock(), sleep=log.sleep)
    assert load_snapshot(target, LIST).rejected == ((IDS[2], "Z-7777-2021", "root_cause_mismatch"),)


# ---------------------------------------------------------------- main

def run(capsys, argv=(), **kwargs):
    code = main(list(argv), **kwargs)
    out, err = capsys.readouterr()
    return code, out, err


@pytest.mark.req("DATA-9")
def test_main_success_output(root, capsys):
    answers = default_results()
    answers[IDS[2]].append(raw(product_res_number="Z-7777-2021", root_cause_description="Pending"))
    answers[IDS[2]].append("not an object")
    log = Log(bodies={build_url(q): answer_bytes(answers[q.query_id]) for q in LIST.queries})
    code, out, err = run(capsys, fetch=log.fetch, now=Clock(), sleep=log.sleep)
    assert code == 0 and err == ""
    lines = [f"snapshot: {root / SNAPSHOT_ID}"]
    for query in LIST.queries:
        returned = len(answers[query.query_id])
        lines.append(f"{query.query_id}: {returned} of {returned + 7}")
    lines += ["records: 14", f"rejected {IDS[2]} Z-7777-2021: root_cause_mismatch",
              f"rejected {IDS[2]} #2: bad_type", "rejected total: 2"]
    assert out == "\n".join(lines) + "\n"


@pytest.mark.req("DATA-9")
def test_main_writes_to_data_root_by_default_and_accepts_out(root, capsys):
    log = Log()
    assert run(capsys, fetch=log.fetch, now=Clock(), sleep=log.sleep)[0] == 0
    assert entries(root) == [SNAPSHOT_ID]
    log = Log()
    code, out, _ = run(capsys, ["--out", str(root / "second")], fetch=log.fetch, now=Clock(), sleep=log.sleep)
    assert code == 0 and out.startswith(f"snapshot: {root / 'second' / SNAPSHOT_ID}\n")


@pytest.mark.req("DATA-9")
def test_main_errors(root, tmp_path, capsys, monkeypatch):
    log = Log()
    assert run(capsys, ["--out", str(tmp_path / "elsewhere")], fetch=log.fetch, now=Clock(), sleep=log.sleep) == (
        1, "", "error: out_not_allowed\n")
    assert run(capsys, fetch=log.fetch, now=Clock(), sleep=log.sleep)[0] == 0
    assert run(capsys, fetch=never, now=Clock(), sleep=never) == (1, "", "error: snapshot_exists\n")
    later = Clock(*[START + timedelta(hours=1)] * 14)
    assert run(capsys, fetch=Log(fail_at=0, error=DownloadError("network_error")).fetch, now=later, sleep=never) == (
        1, "", "error: network_error\n")
    assert run(capsys, fetch=never, now=lambda: datetime(2026, 12, 1), sleep=never) == (1, "", "error: invalid_input\n")
    monkeypatch.setattr(downloader, "QUERY_LIST_PATH", tmp_path / "absent.toml")
    assert run(capsys, fetch=never, now=Clock(), sleep=never) == (1, "", "error: missing_list\n")
    bad = tmp_path / "bad.toml"
    bad.write_text("list_version = 1\n")
    monkeypatch.setattr(downloader, "QUERY_LIST_PATH", bad)
    assert run(capsys, fetch=never, now=Clock(), sleep=never) == (1, "", "error: bad_list\n")
    monkeypatch.setattr(downloader, "QUERY_LIST_PATH", other_list(tmp_path)[0])
    assert run(capsys, fetch=never, now=Clock(), sleep=never) == (1, "", "error: list_not_approved\n")


@pytest.mark.req("DATA-9", "DATA-10")
def test_main_reports_every_refusal_before_no_records(root, capsys):
    bodies = {build_url(q): answer_bytes([raw(product_res_number=f"bad{i}", root_cause_description=q.root_cause)])
              for i, q in enumerate(LIST.queries)}
    code, out, err = run(capsys, fetch=Log(bodies=bodies).fetch, now=Clock(), sleep=lambda s: None)
    assert code == 1 and out == ""
    assert err == "".join(f"rejected {q} #0: bad_product_res_number\n" for q in IDS) + "error: no_records\n"
    assert entries(root) == []


@pytest.mark.req("DATA-9")
def test_main_on_another_snapshot_error(root, capsys, monkeypatch):
    def failing(directory, query_list):
        raise SnapshotError("hash_mismatch")

    monkeypatch.setattr(downloader, "load_snapshot", failing)
    log = Log()
    assert run(capsys, fetch=log.fetch, now=Clock(), sleep=log.sleep) == (1, "", "error: hash_mismatch\n")
    assert entries(root) == []


@pytest.mark.req("DATA-9")
def test_main_options(capsys):
    with pytest.raises(SystemExit) as exit_code:
        main(["--list", "x"], fetch=never, now=never, sleep=never)
    assert exit_code.value.code == 2
    with pytest.raises(SystemExit) as exit_code:
        main(["--help"], fetch=never, now=never, sleep=never)
    assert exit_code.value.code == 0
    help_text = capsys.readouterr().out
    assert "--out" in help_text
    options = {word.rstrip(",]").lstrip("[") for word in help_text.split() if word.lstrip("[").startswith("-")}
    assert options <= {"-h", "--help", "--out"}


# ---------------------------------------------------------------- code boundaries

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
def test_only_the_three_downloaders_may_use_the_network():
    paths = sorted(Path("ingest").rglob("*.py"))
    boundary = {
        Path("ingest/maude_download.py"): {"urllib.request", "urllib.error"},
        Path("ingest/warning_letters_download.py"): {"urllib.request", "urllib.error", "http.client"},
        Path("ingest/recall_download.py"): {"urllib.request", "urllib.error", "http.client"},
    }
    assert set(boundary) <= set(paths)
    for path in paths:
        roots = {name.split(".")[0] for name in imported_modules(path)}
        assert not roots & PROCESS_MODULES, f"{path}: {roots & PROCESS_MODULES}"
        network = {name for name in imported_modules(path) if name.split(".")[0] in NETWORK_MODULES}
        if path in boundary:
            assert network <= boundary[path], f"{path}: {network}"
        else:
            assert not network, f"{path}: {network}"


@pytest.mark.harness
def test_recall_modules_import_only_what_the_spec_names():
    assert imported_modules(Path("capa/recalls.py")) <= CAPA_MODULES
    assert imported_modules(Path("ingest/recall_download.py")) <= DOWNLOADER_MODULES


@pytest.mark.req("DATA-9")
def test_the_environment_is_read_only_inside_default_fetch():
    tree = ast.parse(Path("ingest/recall_download.py").read_text(encoding="utf-8"))
    readers = set()
    for function in ast.walk(tree):
        if isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for node in ast.walk(function):
                if isinstance(node, ast.Attribute) and node.attr in {"environ", "getenv", "environb"}:
                    readers.add(function.name)
    module_level = [node for node in tree.body if not isinstance(node, (ast.FunctionDef, ast.ClassDef))]
    for node in module_level:
        for inner in ast.walk(node):
            assert not (isinstance(inner, ast.Attribute) and inner.attr in {"environ", "getenv", "environb"})
    assert readers == {"default_fetch"}
    assert not any(isinstance(n, ast.Constant) and isinstance(n.value, str) and "Basic " in n.value and len(n.value) > 6
                   for n in ast.walk(tree))


# ---------------------------------------------------------------- oracle (HARNESS.md -> Test strength -> Oracle)
# Written by a subagent given only the spec's text (2026-11-30, logs/critique/recall-download/
# oracles-from-subagent.py); copied here without changing its logic. It never imports the code
# under test.

import re  # noqa: E402
import string  # noqa: E402

from hypothesis import HealthCheck, given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

def oracle_fetch_precheck(url, key):
    api_url = "https://api.fda.gov/device/recall.json"
    user_agent = "ai-capa-project-recall-download/1"

    # (1)
    if not isinstance(url, str) or not url.startswith(api_url + "?") or "api_key" in url:
        return ("value_error",)
    # (2)
    if key is None or key == "":
        return ("download_error", "missing_api_key")
    if re.fullmatch(r"[A-Za-z0-9]{20,64}", key) is None:
        return ("download_error", "bad_api_key")
    # (3)
    if key in url:
        return ("value_error",)
    # (4)
    headers = {
        "User-Agent": user_agent,
        "Authorization": "Basic " + base64.b64encode((key + ":").encode("ascii")).decode("ascii"),
    }
    return ("request", headers)


URL_FORMS = [URL] * 6 + [URL + "&x=1", API_URL + "?", API_URL, "https://api.fda.gov/device/event.json?x", "http" + URL[5:],
             API_URL + "?search=x&api_key=1", API_URL + "?API_KEY=1", None, 5, " " + URL]
KEY_ALPHABET = string.ascii_letters + string.digits + " -_\né"


@st.composite
def url_and_key(draw):
    key = draw(st.one_of(
        st.sampled_from([None, "", " " * 20, KEY, KEY_64, "A" * 19, "A" * 65, KEY + "\n", "é" * 20]),
        st.text(alphabet=string.ascii_letters + string.digits, min_size=17, max_size=67),
        st.text(alphabet=KEY_ALPHABET, min_size=0, max_size=70),
    ))
    url = draw(st.sampled_from(URL_FORMS))
    if isinstance(key, str) and key and isinstance(url, str) and draw(st.sampled_from([False] * 4 + [True])):
        url = url + draw(st.sampled_from(["", "&q=", "x"])) + key
    return url, key


@pytest.mark.req("DATA-9")
@settings(max_examples=3000, derandomize=True, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(url_and_key())
def test_fetch_prechecks_agree_with_the_oracle(pair):
    url, key = pair
    built = []
    sent = FakeOpener(FakeResponse(b"ok"))

    def build_opener(*handlers):
        built.append(handlers)
        return sent

    saved_env = os.environ.get(API_KEY_ENV)
    saved_build = urllib.request.build_opener
    try:
        if key is None:
            os.environ.pop(API_KEY_ENV, None)
        else:
            os.environ[API_KEY_ENV] = key
        urllib.request.build_opener = build_opener
        try:
            default_fetch(url, 3.0)
            (request, _), = sent.calls
            result = ("request", {name.lower(): value for name, value in request.header_items()})
        except ValueError:
            result = ("value_error",)
        except DownloadError as error:
            result = ("download_error", error.code)
    finally:
        urllib.request.build_opener = saved_build
        if saved_env is None:
            os.environ.pop(API_KEY_ENV, None)
        else:
            os.environ[API_KEY_ENV] = saved_env
    expected = oracle_fetch_precheck(url, key)
    if expected[0] == "request":
        expected = ("request", {name.lower(): value for name, value in expected[1].items()})
        assert built == [(NoRedirect,)]
    else:
        assert built == [] and sent.calls == []
    assert result == expected
