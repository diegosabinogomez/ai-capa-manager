"""Key test (spec 2026-11-24-warning-letters-download): the downloader opens only listed fda.gov pages (DATA-5).

One plain GET per list entry through a no-redirect opener, a pause between requests, writes
only under DATA_ROOT, never overwrites, leaves nothing behind on failure; the CLI reports every
refused letter.
Amendment #1: a connection cut while the page is read (http.client.HTTPException, e.g.
IncompleteRead) becomes network_error; a snapshot with no extracted letter reports every refused
letter on stderr before its error code.
Offline only: the HTTP opener and the fetch are faked, the network is blocked in
all tests (tests/conftest.py). Every firm here is fictitious.
Changed by spec 2026-11-30-recall-download (this copy replaces the one of
2026-11-24-warning-letters-download): the ingest/ network check also allows
ingest/recall_download.py, with urllib.request, urllib.error and http.client. Nothing else changed.
Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import ast
import http.client
import inspect
import os
import pathlib
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import ingest.warning_letters_download as downloader
from capa.warning_letters import LETTER_LIST_PATH, URL_PREFIX, SnapshotError, load_letter_list
from ingest.warning_letters_download import (
    MAX_PAGE_BYTES,
    PAUSE_SECONDS,
    README_WARNING,
    USER_AGENT,
    DownloadError,
    NoRedirect,
    default_fetch,
    download_snapshot,
    main,
)
from tests.product.test_warning_letter_snapshot import LIST_TEXT, PAGE_A, PAGE_B, SLUG_A, SLUG_B, START

URL_A = URL_PREFIX + SLUG_A
URL_B = URL_PREFIX + SLUG_B
NETWORK_MODULES = {
    "aiohttp", "anthropic", "ftplib", "http", "httpx", "requests", "smtplib", "socket", "ssl",
    "urllib", "urllib3",
}
PROCESS_MODULES = {"multiprocessing", "subprocess"}
CAPA_MODULES = {
    "__future__", "collections.abc", "dataclasses", "datetime", "hashlib", "html.parser", "json",
    "os", "pathlib", "re", "stat", "tomllib", "types",
}
DOWNLOADER_MODULES = {
    "__future__", "argparse", "datetime", "hashlib", "json", "os", "pathlib", "re", "shutil", "sys",
    "time", "urllib.request", "urllib.error", "http.client", "capa.warning_letters",
}


class Log:
    def __init__(self, pages=None, *, fail_on=None):
        self.pages = {URL_A: PAGE_A, URL_B: PAGE_B} if pages is None else pages
        self.fail_on = fail_on
        self.calls: list[tuple] = []

    def fetch(self, url, timeout):
        self.calls.append(("fetch", url, timeout))
        if url == self.fail_on:
            raise DownloadError("network_error")
        return self.pages[url]

    def sleep(self, seconds):
        self.calls.append(("sleep", seconds))


class Clock:
    def __init__(self, *values):
        self.values = list(values) if values else [START + timedelta(seconds=n) for n in range(10)]

    def __call__(self):
        return self.values.pop(0)


@pytest.fixture
def root(tmp_path, monkeypatch):
    path = tmp_path / "data" / "warning_letters"
    monkeypatch.setattr(downloader, "DATA_ROOT", path)
    return path


@pytest.fixture
def letter_list(tmp_path):
    path = tmp_path / "list.toml"
    path.write_text(LIST_TEXT, encoding="utf-8")
    return load_letter_list(path)


@pytest.fixture
def list_path(tmp_path, monkeypatch):
    path = tmp_path / "cli-list.toml"
    path.write_text(LIST_TEXT, encoding="utf-8")
    monkeypatch.setattr(downloader, "LETTER_LIST_PATH", path)
    return path


def entries(path: Path) -> set[str]:
    return set(os.listdir(path)) if path.exists() else set()


class FakeResponse:
    def __init__(self, body):
        self.body = body
        self.reads = []
        self.error = None

    def read(self, size=-1):
        self.reads.append(size)
        if self.error is not None:
            raise self.error
        return self.body if size is None or size < 0 else self.body[:size]


class FakeOpener:
    def __init__(self, body=b"<html></html>", error=None):
        self.response = FakeResponse(body)
        self.error = error
        self.requests = []

    def open(self, request, timeout=None):
        self.requests.append((request, timeout))
        if self.error is not None:
            raise self.error
        return self.response


@pytest.fixture
def opener(monkeypatch):
    built = []
    fake = FakeOpener()

    def build_opener(*handlers):
        built.append(handlers)
        return fake

    monkeypatch.setattr(urllib.request, "build_opener", build_opener)
    fake.built = built
    return fake


@pytest.mark.req("DATA-5")
def test_constants():
    assert USER_AGENT == "ai-capa-project-warning-letters-download/1"
    assert PAUSE_SECONDS == 2.0 and MAX_PAGE_BYTES == 2_000_000
    assert downloader.DATA_ROOT == Path(downloader.__file__).resolve().parents[1] / "data" / "warning_letters"
    assert README_WARNING == (
        "These are raw FDA warning-letter pages. They hold personal data (names, titles, addresses, "
        "e-mail addresses): never commit them or copy any part of them into a versioned file."
    )
    assert list(inspect.signature(default_fetch).parameters) == ["url", "timeout"]
    for function in (download_snapshot, main):
        parameters = inspect.signature(function).parameters
        assert parameters["now"].default is downloader.utc_now and parameters["sleep"].default is time.sleep
        assert parameters["fetch"].default is default_fetch
    current = downloader.utc_now()
    assert current.tzinfo is not None and current.utcoffset() == timedelta(0)


@pytest.mark.req("DATA-6")
def test_no_listed_firm_name_is_written_into_the_code():
    shipped = load_letter_list(LETTER_LIST_PATH)
    names = {name for entry in shipped.entries for name in (entry.firm_name, *entry.firm_aliases)}
    slugs = {entry.slug for entry in shipped.entries}
    for path in (Path("capa/warning_letters.py"), Path("ingest/warning_letters_download.py")):
        source = path.read_text(encoding="utf-8")
        assert not [value for value in names | slugs if value in source], path


@pytest.mark.req("DATA-5")
def test_one_plain_get_through_a_no_redirect_opener(opener):
    opener.response.body = PAGE_A
    assert default_fetch(URL_A, 60.0) == PAGE_A
    assert default_fetch(URL_B, 5.0) == PAGE_A
    assert opener.built == [(NoRedirect,), (NoRedirect,)]
    (request, timeout), (second, second_timeout) = opener.requests
    assert (request.full_url, request.get_method(), request.data, timeout) == (URL_A, "GET", None, 60.0)
    assert request.header_items() == [("User-agent", USER_AGENT)]
    assert (second.full_url, second_timeout) == (URL_B, 5.0)
    assert opener.response.reads == [MAX_PAGE_BYTES + 1, MAX_PAGE_BYTES + 1]


@pytest.mark.req("DATA-5")
def test_a_page_over_the_size_limit_is_refused(opener):
    opener.response.body = b"x" * MAX_PAGE_BYTES
    assert len(default_fetch(URL_A, 60.0)) == MAX_PAGE_BYTES
    opener.response.body = b"x" * (MAX_PAGE_BYTES + 1)
    with pytest.raises(DownloadError) as error:
        default_fetch(URL_A, 60.0)
    assert error.value.code == "too_large"


@pytest.mark.req("DATA-5")
@pytest.mark.parametrize(
    "url",
    [
        "http://www.fda.gov/inspections-compliance-enforcement-and-criminal-investigations/warning-letters/" + SLUG_A,
        "https://www.fda.gov.example.test/inspections-compliance-enforcement-and-criminal-investigations/warning-letters/" + SLUG_A,
        "https://www.fda.gov/inspections-compliance-enforcement-and-criminal-investigations/other/" + SLUG_A,
        URL_PREFIX,
        URL_PREFIX + "Example-devices-corp-123456-02032025",
        URL_PREFIX + SLUG_A + "?x=1",
        URL_PREFIX + SLUG_A + "/",
        URL_PREFIX + SLUG_A + "#top",
        URL_PREFIX + SLUG_A + "\n",
        URL_PREFIX + "../" + SLUG_A,
        URL_PREFIX + "example-devices-corp-12345-02032025",
        (URL_PREFIX + SLUG_A).encode("ascii"),
    ],
)
def test_only_list_shaped_fda_urls_are_fetched(opener, url):
    with pytest.raises(ValueError):
        default_fetch(url, 60.0)
    assert opener.built == [] and opener.requests == []


@pytest.mark.req("DATA-5")
def test_redirects_are_never_followed():
    assert issubclass(NoRedirect, urllib.request.HTTPRedirectHandler)
    with pytest.raises(DownloadError) as error:
        NoRedirect().redirect_request(None, None, 301, "Moved", {}, "https://example.test/")
    assert error.value.code == "redirect"
    assert not issubclass(DownloadError, OSError)


@pytest.mark.req("DATA-5")
@pytest.mark.parametrize(
    ("error", "code"),
    [
        (urllib.error.HTTPError(URL_A, 404, "Not Found " + URL_A, {}, None), "http_error"),
        (urllib.error.URLError("no route to " + URL_A), "network_error"),
        (TimeoutError("timed out"), "network_error"),
        (ConnectionResetError("reset"), "network_error"),
        (http.client.BadStatusLine("garbled " + URL_A), "network_error"),
        (http.client.RemoteDisconnected("closed"), "network_error"),
        (http.client.HTTPException("server said " + URL_A), "network_error"),
        (DownloadError("redirect"), "redirect"),
    ],
)
def test_transport_errors_become_codes(opener, error, code):
    opener.error = error
    with pytest.raises(DownloadError) as raised:
        default_fetch(URL_A, 60.0)
    assert raised.value.code == code and str(raised.value) == code
    assert raised.value.__cause__ is None
    assert raised.value.__suppress_context__ or raised.value is error


@pytest.mark.req("DATA-5")
@pytest.mark.parametrize(
    "error",
    [
        http.client.IncompleteRead(b"<html>partial " + URL_A.encode("ascii")),
        http.client.IncompleteRead(b"", 5),
        http.client.HTTPException("chunk " + URL_A),
        ConnectionResetError("reset while reading"),
        TimeoutError("read timed out"),
    ],
)
def test_a_connection_cut_while_reading_becomes_network_error(opener, error):
    opener.response.error = error
    with pytest.raises(DownloadError) as raised:
        default_fetch(URL_A, 60.0)
    assert raised.value.code == "network_error" and str(raised.value) == "network_error"
    assert raised.value.__cause__ is None and raised.value.__suppress_context__


@pytest.mark.req("DATA-5")
def test_the_cli_turns_a_cut_connection_into_network_error(root, list_path, opener, capsys):
    opener.response.error = http.client.IncompleteRead(b"partial")
    assert main([], now=Clock(), sleep=lambda s: None) == 1
    out = capsys.readouterr()
    assert (out.out, out.err) == ("", "error: network_error\n")
    assert entries(root) == set()


@pytest.mark.req("DATA-5")
def test_download_order_pause_and_timeout(root, letter_list):
    log = Log()
    target = download_snapshot(letter_list, root, fetch=log.fetch, now=Clock(), sleep=log.sleep)
    assert log.calls == [("fetch", URL_A, 60.0), ("sleep", PAUSE_SECONDS), ("fetch", URL_B, 60.0)]
    assert target == root / "wl-20261124t100000z" and entries(root) == {"wl-20261124t100000z"}


@pytest.mark.req("DATA-5")
@pytest.mark.parametrize(
    "clock",
    [
        Clock(datetime(2026, 11, 24, 10, 0, 0)),
        Clock(datetime(2026, 11, 24, 10, 0, 0, tzinfo=timezone(timedelta(hours=1)))),
        Clock("2026-11-24T10:00:00Z"),
        Clock(START, datetime(2026, 11, 24, 10, 0, 1)),
        Clock(START, START, START.astimezone(timezone(timedelta(hours=-5)))),
    ],
)
def test_a_clock_that_is_not_utc_is_refused(root, letter_list, clock):
    with pytest.raises(ValueError):
        download_snapshot(letter_list, root, fetch=Log().fetch, now=clock, sleep=lambda s: None)
    assert entries(root) == set()


@pytest.mark.req("DATA-5")
def test_a_non_utc_start_is_refused_before_any_fetch(root, letter_list):
    log = Log()
    with pytest.raises(ValueError):
        download_snapshot(letter_list, root, fetch=log.fetch, now=Clock(datetime(2026, 11, 24)), sleep=log.sleep)
    assert log.calls == []


@pytest.mark.req("DATA-5")
def test_only_a_letter_list_is_accepted(root, letter_list):
    log = Log()
    with pytest.raises(TypeError):
        download_snapshot(list(letter_list.entries), root, fetch=log.fetch, now=Clock(), sleep=log.sleep)
    assert log.calls == []


@pytest.mark.req("DATA-5")
def test_writes_only_inside_data_root(root, letter_list, tmp_path):
    root.mkdir(parents=True)
    (tmp_path / "outside").mkdir()
    (root / "link-out").symlink_to(tmp_path / "outside", target_is_directory=True)
    for out in (
        tmp_path / "data" / "warning_letters-other",
        tmp_path / "data" / "warning_lettersx",
        tmp_path / "data",
        root / ".." / "elsewhere",
        root / "link-out",
        tmp_path / "outside",
    ):
        log = Log()
        with pytest.raises(DownloadError) as error:
            download_snapshot(letter_list, out, fetch=log.fetch, now=Clock(), sleep=log.sleep)
        assert error.value.code == "out_not_allowed" and log.calls == []
    assert entries(tmp_path / "outside") == set()
    nested = download_snapshot(letter_list, root / "nested", fetch=Log().fetch, now=Clock(), sleep=lambda s: None)
    assert nested.parent == root / "nested"


@pytest.mark.req("DATA-5")
@pytest.mark.parametrize("name", ["wl-20261124t100000z", ".tmp-wl-20261124t100000z"])
@pytest.mark.parametrize("kind", ["folder", "file", "dangling symlink"])
def test_an_existing_entry_is_never_overwritten(root, letter_list, tmp_path, name, kind):
    root.mkdir(parents=True)
    path = root / name
    if kind == "folder":
        path.mkdir()
        (path / "keep.txt").write_text("earlier", encoding="utf-8")
    elif kind == "file":
        path.write_text("earlier", encoding="utf-8")
    else:
        path.symlink_to(tmp_path / "missing-target")
    log = Log()
    with pytest.raises(FileExistsError):
        download_snapshot(letter_list, root, fetch=log.fetch, now=Clock(), sleep=log.sleep)
    assert log.calls == [] and entries(root) == {name}
    if kind == "folder":
        assert (path / "keep.txt").read_text(encoding="utf-8") == "earlier"
    elif kind == "file":
        assert path.read_text(encoding="utf-8") == "earlier"
    else:
        assert path.is_symlink() and not path.exists()


@pytest.mark.req("DATA-5")
def test_a_failed_fetch_leaves_nothing(root, letter_list):
    log = Log(fail_on=URL_B)
    with pytest.raises(DownloadError) as error:
        download_snapshot(letter_list, root, fetch=log.fetch, now=Clock(), sleep=log.sleep)
    assert error.value.code == "network_error"
    assert entries(root) == set()


@pytest.mark.req("DATA-5")
@pytest.mark.parametrize("bad", [PAGE_B.replace(b"12/01/2024", b"December 1, 2024"), b"\xff\xfe", "text, not bytes"])
def test_a_page_without_its_content_date_leaves_nothing(root, letter_list, bad):
    log = Log({URL_A: PAGE_A, URL_B: bad})
    with pytest.raises(DownloadError) as error:
        download_snapshot(letter_list, root, fetch=log.fetch, now=Clock(), sleep=log.sleep)
    assert error.value.code == "bad_page"
    assert entries(root) == set()


@pytest.mark.req("DATA-5")
def test_a_write_failure_leaves_nothing(root, letter_list, monkeypatch):
    def failing(self, *args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(pathlib.Path, "write_text", failing)
    with pytest.raises(OSError):
        download_snapshot(letter_list, root, fetch=Log().fetch, now=Clock(), sleep=lambda s: None)
    assert entries(root) == set()


@pytest.mark.req("DATA-5")
def test_a_snapshot_that_does_not_load_is_removed(root, letter_list):
    pages = {URL_A: PAGE_A.replace(b"820.100(a)", b"820.30(a)"), URL_B: PAGE_B.replace(b"Clause 8.5.2.", b"Clause 7.1.")}
    with pytest.raises(SnapshotError) as error:
        download_snapshot(letter_list, root, fetch=Log(pages).fetch, now=Clock(), sleep=lambda s: None)
    assert error.value.code == "no_letters"
    assert error.value.rejected == ((SLUG_A, "kept_item_not_capa"), (SLUG_B, "kept_item_not_capa"))
    assert entries(root) == set()


@pytest.mark.req("DATA-5")
def test_cli_reports_refusals_in_list_order_not_slug_order(root, list_path, capsys):
    head, first, second = LIST_TEXT.split("[[letter]]")
    list_path.write_text(head + "[[letter]]" + second.rstrip("\n") + "\n\n[[letter]]" + first.rstrip("\n") + "\n", encoding="utf-8")
    assert [entry.slug for entry in load_letter_list(list_path).entries] == [SLUG_B, SLUG_A]
    pages = {URL_A: PAGE_A.replace(b"Example Devices Corp.\n<span", b"Example Devices Inc.\n<span"),
             URL_B: PAGE_B.replace(b"Clause 8.5.2.", b"Clause 7.1.")}
    assert main([], fetch=Log(pages).fetch, now=Clock(), sleep=lambda s: None) == 1
    assert capsys.readouterr().err == (
        f"rejected {SLUG_B}: kept_item_not_capa\n"
        f"rejected {SLUG_A}: heading_mismatch\n"
        "error: no_letters\n"
    )


@pytest.mark.req("DATA-5")
def test_cli_prints_only_the_code_for_another_snapshot_error(root, list_path, monkeypatch, capsys):
    def broken(directory, letter_list):
        raise SnapshotError("hash_mismatch")

    monkeypatch.setattr(downloader, "load_snapshot", broken)
    assert main([], fetch=Log().fetch, now=Clock(), sleep=lambda s: None) == 1
    out = capsys.readouterr()
    assert (out.out, out.err) == ("", "error: hash_mismatch\n")
    assert entries(root) == set()


@pytest.mark.req("DATA-5")
def test_cli_reports_every_refusal_when_no_letter_is_extracted(root, list_path, capsys):
    pages = {URL_A: PAGE_A.replace(b"Example Devices Corp.\n<span", b"Example Devices Inc.\n<span"),
             URL_B: PAGE_B.replace(b"Clause 8.5.2.", b"Clause 7.1.")}
    assert main([], fetch=Log(pages).fetch, now=Clock(), sleep=lambda s: None) == 1
    out = capsys.readouterr()
    assert out.out == ""
    assert out.err == (
        f"rejected {SLUG_A}: heading_mismatch\n"
        f"rejected {SLUG_B}: kept_item_not_capa\n"
        "error: no_letters\n"
    )
    assert entries(root) == set()


@pytest.mark.req("DATA-5")
def test_cli_downloads_the_shipped_list_and_reports(root, list_path, capsys):
    pages = {URL_A: PAGE_A.replace(b"Example Devices Corp.\n<span", b"Example Devices Inc.\n<span"), URL_B: PAGE_B}
    log = Log(pages)
    assert main([], fetch=log.fetch, now=Clock(), sleep=log.sleep) == 0
    out = capsys.readouterr()
    assert out.out == (
        f"snapshot: {root / 'wl-20261124t100000z'}\n"
        "letters: 1 of 2\n"
        "items: 1\n"
        f"rejected {SLUG_A}: heading_mismatch\n"
        "rejected total: 1\n"
    )
    assert out.err == ""
    assert [call[0] for call in log.calls] == ["fetch", "sleep", "fetch"]


@pytest.mark.req("DATA-5")
def test_cli_success_without_rejections(root, list_path, capsys):
    assert main([], fetch=Log().fetch, now=Clock(), sleep=lambda s: None) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ["letters: 2 of 2", "items: 2", "rejected total: 0"]


@pytest.mark.req("DATA-5")
def test_cli_reads_the_list_path_at_each_call(root, list_path, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(downloader, "LETTER_LIST_PATH", tmp_path / "absent.toml")
    log = Log()
    assert main([], fetch=log.fetch, now=Clock(), sleep=log.sleep) == 1
    assert capsys.readouterr().err == "error: missing_list\n" and log.calls == []
    bad = tmp_path / "bad.toml"
    bad.write_text('list_version = "1"\n', encoding="utf-8")
    monkeypatch.setattr(downloader, "LETTER_LIST_PATH", bad)
    assert main([], fetch=log.fetch, now=Clock(), sleep=log.sleep) == 1
    assert capsys.readouterr().err == "error: bad_list\n" and log.calls == []


@pytest.mark.req("DATA-5")
def test_cli_errors(root, list_path, tmp_path, capsys):
    log = Log()
    assert main(["--out", str(tmp_path / "elsewhere")], fetch=log.fetch, now=Clock(), sleep=log.sleep) == 1
    out = capsys.readouterr()
    assert (out.out, out.err, log.calls) == ("", "error: out_not_allowed\n", [])
    assert main(["--out", str(root / "inside")], fetch=Log().fetch, now=Clock(), sleep=lambda s: None) == 0
    capsys.readouterr()
    assert main([], fetch=Log().fetch, now=Clock(), sleep=lambda s: None) == 0
    capsys.readouterr()
    second = Log()
    assert main([], fetch=second.fetch, now=Clock(), sleep=second.sleep) == 1
    assert capsys.readouterr().err == "error: snapshot_exists\n" and second.calls == []
    failing = Log(fail_on=URL_A)
    assert main([], fetch=failing.fetch, now=Clock(START + timedelta(hours=1), START), sleep=failing.sleep) == 1
    assert capsys.readouterr().err == "error: network_error\n"
    assert main([], fetch=Log().fetch, now=Clock(datetime(2026, 11, 24)), sleep=lambda s: None) == 1
    assert capsys.readouterr().err == "error: invalid_input\n"
    with pytest.raises(SystemExit) as exit_code:
        main(["--list", str(list_path)], fetch=Log().fetch, now=Clock(), sleep=lambda s: None)
    assert exit_code.value.code == 2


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
def test_only_the_two_downloaders_may_use_the_network():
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
def test_warning_letter_modules_import_only_what_the_spec_names():
    assert imported_modules(Path("capa/warning_letters.py")) <= CAPA_MODULES
    assert imported_modules(Path("ingest/warning_letters_download.py")) <= DOWNLOADER_MODULES
