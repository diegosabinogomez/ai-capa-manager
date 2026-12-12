"""Key test (spec 2026-11-24-warning-letters-download): snapshot provenance is written exactly and checked (DATA-5).

The snapshot keeps each raw page with its URL, time, sha256, size and "Content current as of"
date, plus the list's sha256 and the credit line; load_snapshot refuses missing, inconsistent or
mismatched provenance and letters not on the list.
Amendment #1: a snapshot with no extracted letter is refused with every refusal kept on the error.
Offline only: the fetch is faked. Every firm
and person here is fictitious.
Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import ingest.warning_letters_download as downloader
from capa.warning_letters import (
    CREDIT_LINE,
    DOWNLOADER_VERSION,
    URL_PREFIX,
    SnapshotError,
    extract_letter,
    load_letter_list,
    load_snapshot,
)
from tests.product.test_warning_letter_extraction import BODY, page

LIST_TEXT = """list_version = "1"

[[letter]]
slug = "example-devices-corp-123456-02032025"
cms = "123456"
issue_date = 2025-02-03
firm_name = "Example Devices Corp."
firm_aliases = ["Example Devices", "ExampleScope"]
item_numbers = [1, 2, 1]
kept_positions = [2]

[[letter]]
slug = "sample-medical-llc-654321-11302024"
cms = "654321"
issue_date = 2024-11-30
firm_name = "Sample Medical, LLC"
firm_aliases = ["Sample Medical"]
item_numbers = [1]
kept_positions = [1]
"""
SLUG_A = "example-devices-corp-123456-02032025"
SLUG_B = "sample-medical-llc-654321-11302024"
PAGE_A = page()
PAGE_B = page(
    "<p>Dear Mx. Fictional:</p><p>1. Failure to establish CAPA procedures, as required by ISO 13485:2016, "
    "Clause 8.5.2. Sample Medical did not trend (b)(6) data.</p><p>Sincerely, /S/ Pat Signer</p>",
    firm="Sample Medical, LLC",
    heading_tail='MARCS-CMS 654321 — <time datetime="2024-11-30T00:00:00Z">November 30, 2024</time>',
    current='<li class="node-current-date"><time datetime="2024-12-01T00:00:00Z">12/01/2024</time></li>',
)
PAGES = {URL_PREFIX + SLUG_A: PAGE_A, URL_PREFIX + SLUG_B: PAGE_B}
START = datetime(2026, 11, 24, 10, 0, 0, tzinfo=timezone.utc)
SNAPSHOT_ID = "wl-20261124t100000z"


class Clock:
    def __init__(self, *seconds: int):
        self.times = [START + timedelta(seconds=value) for value in seconds]

    def __call__(self):
        return self.times.pop(0)


def fetch(url: str, timeout: float) -> bytes:
    return PAGES[url]


@pytest.fixture
def letter_list(tmp_path):
    path = tmp_path / "list.toml"
    path.write_text(LIST_TEXT, encoding="utf-8")
    return load_letter_list(path)


@pytest.fixture
def snapshot(tmp_path, monkeypatch, letter_list):
    root = tmp_path / "data" / "warning_letters"
    monkeypatch.setattr(downloader, "DATA_ROOT", root)
    return downloader.download_snapshot(
        letter_list, root, fetch=fetch, now=Clock(0, 1, 3), sleep=lambda seconds: None
    )


def provenance(directory: Path) -> dict:
    return json.loads((directory / "provenance.json").read_text(encoding="utf-8"))


def rewrite(directory: Path, data: object) -> None:
    (directory / "provenance.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def set_page(directory: Path, slug: str, body: bytes) -> None:
    (directory / "pages" / f"{slug}.html").write_bytes(body)
    data = provenance(directory)
    for letter in data["letters"]:
        if letter["slug"] == slug:
            letter["page_sha256"] = hashlib.sha256(body).hexdigest()
            letter["page_bytes"] = len(body)
    rewrite(directory, data)


def refused(directory: Path, letter_list) -> str:
    with pytest.raises(SnapshotError) as error:
        load_snapshot(directory, letter_list)
    assert str(error.value) == error.value.code
    return error.value.code


@pytest.mark.req("DATA-5")
def test_provenance_is_written_exactly(snapshot, letter_list):
    assert snapshot.name == SNAPSHOT_ID
    expected = {
        "snapshot_id": SNAPSHOT_ID,
        "letter_list_version": "1",
        "letter_list_sha256": hashlib.sha256(LIST_TEXT.encode("utf-8")).hexdigest(),
        "credit": "Data provided by the U.S. Food and Drug Administration.",
        "downloader_version": "1",
        "letters": [
            {
                "slug": SLUG_A,
                "source_url": URL_PREFIX + SLUG_A,
                "downloaded_at": "2026-11-24T10:00:01Z",
                "page_sha256": hashlib.sha256(PAGE_A).hexdigest(),
                "page_bytes": len(PAGE_A),
                "content_current_as_of": "2025-03-04",
            },
            {
                "slug": SLUG_B,
                "source_url": URL_PREFIX + SLUG_B,
                "downloaded_at": "2026-11-24T10:00:03Z",
                "page_sha256": hashlib.sha256(PAGE_B).hexdigest(),
                "page_bytes": len(PAGE_B),
                "content_current_as_of": "2024-12-01",
            },
        ],
    }
    assert (snapshot / "provenance.json").read_bytes() == (
        json.dumps(expected, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    assert (CREDIT_LINE, DOWNLOADER_VERSION) == (expected["credit"], "1")


@pytest.mark.req("DATA-5")
def test_pages_and_readme_are_stored_exactly(snapshot, letter_list):
    assert sorted(path.name for path in snapshot.iterdir()) == ["README.md", "pages", "provenance.json"]
    assert sorted(path.name for path in (snapshot / "pages").iterdir()) == [f"{SLUG_A}.html", f"{SLUG_B}.html"]
    assert (snapshot / "pages" / f"{SLUG_A}.html").read_bytes() == PAGE_A
    assert (snapshot / "pages" / f"{SLUG_B}.html").read_bytes() == PAGE_B
    assert (snapshot / "README.md").read_text(encoding="utf-8") == (
        "Data provided by the U.S. Food and Drug Administration.\n\n"
        f"Source: FDA warning-letter pages under {URL_PREFIX}\n"
        f"Letter list version: 1 (sha256 {letter_list.sha256})\n"
        "Download started: 2026-11-24T10:00:00Z\n\n"
        "These are raw FDA warning-letter pages. They hold personal data (names, titles, addresses, "
        "e-mail addresses): never commit them or copy any part of them into a versioned file.\n"
    )
    assert list(snapshot.parent.iterdir()) == [snapshot]


@pytest.mark.req("DATA-5", "DATA-6")
def test_load_extracts_every_listed_letter(snapshot, letter_list):
    imported = load_snapshot(snapshot, letter_list)
    assert imported.snapshot_id == SNAPSHOT_ID
    assert imported.rejected == ()
    assert imported.letters == (
        extract_letter(PAGE_A, letter_list.entries[0]),
        extract_letter(PAGE_B, letter_list.entries[1]),
    )
    assert imported.letters[1].items[0].text == (
        "1. Failure to establish CAPA procedures, as required by ISO 13485:2016, Clause 8.5.2. "
        "[FIRM] did not trend (b)(6) data."
    )
    assert imported.letters[1].items[0].redaction_markers == ("(b)(6)",)


@pytest.mark.req("DATA-5")
def test_provenance_is_read_only(snapshot, letter_list):
    imported = load_snapshot(snapshot, letter_list)
    assert isinstance(imported.provenance, Mapping)
    with pytest.raises(TypeError):
        imported.provenance["credit"] = "x"
    assert isinstance(imported.provenance["letters"], tuple)
    with pytest.raises(TypeError):
        imported.provenance["letters"][0]["slug"] = "x"
    assert imported.provenance["letters"][1]["downloaded_at"] == "2026-11-24T10:00:03Z"


def drop(key):
    def change(data):
        del data[key]
    return change


def drop_letter_key(key):
    def change(data):
        del data["letters"][0][key]
    return change


def set_value(key, value):
    def change(data):
        data[key] = value
    return change


def set_letter(key, value, index=0):
    def change(data):
        data["letters"][index][key] = value
    return change


@pytest.mark.req("DATA-5")
@pytest.mark.parametrize(
    "change",
    [drop(key) for key in ("snapshot_id", "letter_list_version", "letter_list_sha256", "credit", "downloader_version", "letters")]
    + [drop_letter_key(key) for key in ("slug", "source_url", "downloaded_at", "page_sha256", "page_bytes", "content_current_as_of")]
    + [
        set_value("extra", 1),
        set_value("snapshot_id", "wl-20261124t100001z"),
        set_value("snapshot_id", None),
        set_value("letter_list_version", 1),
        set_value("letter_list_sha256", "A" * 64),
        set_value("letter_list_sha256", "a" * 63),
        set_value("letter_list_sha256", None),
        set_value("credit", "Data provided by the FDA."),
        set_value("downloader_version", "2"),
        set_value("downloader_version", 1),
        set_value("letters", []),
        set_value("letters", {}),
        set_value("letters", ["x"]),
        set_letter("extra", 1),
        set_letter("slug", "Example-devices-corp-123456-02032025"),
        set_letter("source_url", "http://www.fda.gov/inspections-compliance-enforcement-and-criminal-investigations/warning-letters/" + SLUG_A),
        set_letter("source_url", URL_PREFIX + SLUG_B),
        set_letter("source_url", URL_PREFIX + SLUG_A + "?x=1"),
        set_letter("downloaded_at", "2026-11-24T10:00:01"),
        set_letter("downloaded_at", "2026-11-24 10:00:01Z"),
        set_letter("downloaded_at", "2026-11-24T24:00:00Z"),
        set_letter("downloaded_at", "2026-11-24T10:00:60Z"),
        set_letter("downloaded_at", "2026-02-30T10:00:00Z"),
        set_letter("downloaded_at", "2026-11-24T10:00:01+00:00"),
        set_letter("downloaded_at", "2026-11-24T10:00:01.5Z"),
        set_letter("downloaded_at", "0000-11-24T10:00:01Z"),
        set_letter("page_sha256", "A" * 64),
        set_letter("page_sha256", 7),
        set_letter("page_bytes", -1),
        set_letter("page_bytes", True),
        set_letter("page_bytes", 1.0),
        set_letter("page_bytes", "100"),
        set_letter("content_current_as_of", "03/04/2025"),
        set_letter("content_current_as_of", "2025-02-30"),
        set_letter("content_current_as_of", None),
    ],
)
def test_bad_provenance_is_refused(snapshot, letter_list, change):
    data = provenance(snapshot)
    change(data)
    rewrite(snapshot, data)
    assert refused(snapshot, letter_list) == "bad_provenance"


@pytest.mark.req("DATA-5")
def test_a_duplicate_letter_is_refused(snapshot, letter_list):
    data = provenance(snapshot)
    data["letters"].append(dict(data["letters"][0]))
    rewrite(snapshot, data)
    assert refused(snapshot, letter_list) == "bad_provenance"


@pytest.mark.req("DATA-5")
@pytest.mark.parametrize("name", ["wl-20261124t250000z", "wl-20260230t100000z", "wl-2026112t4100000z", "WL-20261124t100000z"])
def test_a_snapshot_id_that_is_no_real_time_is_refused(snapshot, letter_list, name):
    moved = snapshot.rename(snapshot.parent / name)
    data = provenance(moved)
    data["snapshot_id"] = name
    rewrite(moved, data)
    assert refused(moved, letter_list) == "bad_provenance"


@pytest.mark.req("DATA-5")
@pytest.mark.parametrize("content", [b"{", b"\xff\xfe{}", b"[]", b"null"])
def test_unreadable_provenance_is_refused(snapshot, letter_list, content):
    (snapshot / "provenance.json").write_bytes(content)
    assert refused(snapshot, letter_list) == "bad_provenance"


@pytest.mark.req("DATA-5")
def test_missing_files_are_refused(snapshot, letter_list, tmp_path):
    copy = tmp_path / "copies"
    for case in ("provenance", "pages", "page"):
        target = copy / case / SNAPSHOT_ID
        shutil.copytree(snapshot, target)
        if case == "provenance":
            (target / "provenance.json").unlink()
        elif case == "pages":
            shutil.rmtree(target / "pages")
        else:
            (target / "pages" / f"{SLUG_B}.html").unlink()
        assert refused(target, letter_list) == "missing_file"


@pytest.mark.req("DATA-5")
@pytest.mark.parametrize("case", ["provenance link", "provenance folder", "pages link", "pages file", "page link", "page folder"])
def test_only_real_files_inside_the_snapshot_are_read(snapshot, letter_list, tmp_path, case):
    outside = tmp_path / "outside"
    outside.mkdir()
    if case.startswith("provenance"):
        target = snapshot / "provenance.json"
        moved = outside / "provenance.json"
    elif case.startswith("pages"):
        target = snapshot / "pages"
        moved = outside / "pages"
    else:
        target = snapshot / "pages" / f"{SLUG_A}.html"
        moved = outside / f"{SLUG_A}.html"
    shutil.move(str(target), str(moved))
    if case.endswith("link"):
        target.symlink_to(moved, target_is_directory=moved.is_dir())
    elif case.endswith("folder"):
        target.mkdir()
    else:
        target.write_bytes(b"x")
    assert refused(snapshot, letter_list) == "not_regular"


@pytest.mark.req("DATA-5")
@pytest.mark.parametrize("extra", ["other.html", f"{SLUG_A}.htm", ".hidden"])
def test_an_unexpected_page_file_is_refused(snapshot, letter_list, extra):
    (snapshot / "pages" / extra).write_bytes(b"x")
    assert refused(snapshot, letter_list) == "unexpected_file"


@pytest.mark.req("DATA-5")
def test_an_unexpected_page_folder_is_refused(snapshot, letter_list):
    (snapshot / "pages" / "nested").mkdir()
    assert refused(snapshot, letter_list) == "unexpected_file"


@pytest.mark.req("DATA-5")
def test_changed_page_bytes_are_refused(snapshot, letter_list):
    path = snapshot / "pages" / f"{SLUG_A}.html"
    original = path.read_bytes()
    path.write_bytes(original.replace(b"CAPA-0042", b"CAPA-0043"))
    assert refused(snapshot, letter_list) == "hash_mismatch"
    path.write_bytes(original + b" ")
    assert refused(snapshot, letter_list) == "hash_mismatch"
    path.write_bytes(original)
    data = provenance(snapshot)
    data["letters"][0]["page_bytes"] += 1
    rewrite(snapshot, data)
    assert refused(snapshot, letter_list) == "hash_mismatch"


@pytest.mark.req("DATA-5")
def test_a_letter_not_on_the_list_is_refused(snapshot, letter_list):
    other = "other-firm-inc-111111-01012025"
    (snapshot / "pages" / f"{SLUG_B}.html").rename(snapshot / "pages" / f"{other}.html")
    data = provenance(snapshot)
    data["letters"][1]["slug"] = other
    data["letters"][1]["source_url"] = URL_PREFIX + other
    data["letter_list_sha256"] = "0" * 64
    rewrite(snapshot, data)
    assert refused(snapshot, letter_list) == "not_on_list"


@pytest.mark.req("DATA-5")
def test_a_snapshot_from_another_list_is_refused(snapshot, letter_list, tmp_path):
    for change in (set_value("letter_list_sha256", "0" * 64), set_value("letter_list_version", "2")):
        target = tmp_path / str(id(change)) / SNAPSHOT_ID
        shutil.copytree(snapshot, target)
        data = provenance(target)
        change(data)
        rewrite(target, data)
        assert refused(target, letter_list) == "list_mismatch"
    other_path = tmp_path / "other.toml"
    other_path.write_text(LIST_TEXT + "\n# changed\n", encoding="utf-8")
    assert refused(snapshot, load_letter_list(other_path)) == "list_mismatch"


@pytest.mark.req("DATA-5")
def test_letters_must_be_the_list_in_its_order(snapshot, letter_list):
    data = provenance(snapshot)
    data["letters"].reverse()
    rewrite(snapshot, data)
    assert refused(snapshot, letter_list) == "list_mismatch"
    data["letters"] = data["letters"][1:]
    rewrite(snapshot, data)
    (snapshot / "pages" / f"{SLUG_B}.html").unlink()
    assert refused(snapshot, letter_list) == "list_mismatch"


@pytest.mark.req("DATA-5")
def test_a_wrong_content_date_is_refused(snapshot, letter_list):
    data = provenance(snapshot)
    data["letters"][0]["content_current_as_of"] = "2025-03-05"
    rewrite(snapshot, data)
    assert refused(snapshot, letter_list) == "meta_mismatch"


@pytest.mark.req("DATA-5")
def test_a_page_without_a_readable_content_date_is_refused(snapshot, letter_list):
    set_page(snapshot, SLUG_B, PAGE_B.replace(b"12/01/2024", b"2024-12-01"))
    assert refused(snapshot, letter_list) == "meta_mismatch"


@pytest.mark.req("DATA-5", "DATA-6")
def test_a_letter_that_does_not_fit_is_listed_not_guessed(snapshot, letter_list):
    set_page(snapshot, SLUG_A, page(BODY, firm="Example Devices Corporation"))
    imported = load_snapshot(snapshot, letter_list)
    assert imported.rejected == ((SLUG_A, "heading_mismatch"),)
    assert [letter.source_url for letter in imported.letters] == [URL_PREFIX + SLUG_B]
    set_page(snapshot, SLUG_B, PAGE_B.replace(b"Clause 8.5.2.", b"Clause 8.5.1."))
    assert refused(snapshot, letter_list) == "no_letters"
    with pytest.raises(SnapshotError) as error:
        load_snapshot(snapshot, letter_list)
    assert error.value.rejected == ((SLUG_A, "heading_mismatch"), (SLUG_B, "kept_item_not_capa"))
    assert type(error.value.rejected) is tuple and all(type(pair) is tuple for pair in error.value.rejected)
    assert SnapshotError("bad_provenance").rejected == ()
    given = [("x-123456-01012025", "bad_page")]
    built = SnapshotError("no_letters", given)
    assert type(built.rejected) is tuple and built.rejected == (("x-123456-01012025", "bad_page"),)


@pytest.mark.req("DATA-5")
def test_other_snapshot_errors_carry_no_refusals(snapshot, letter_list):
    set_page(snapshot, SLUG_A, page(BODY, firm="Example Devices Corporation"))
    (snapshot / "pages" / f"{SLUG_B}.html").write_bytes(b"tampered")
    with pytest.raises(SnapshotError) as error:
        load_snapshot(snapshot, letter_list)
    assert (error.value.code, error.value.rejected) == ("hash_mismatch", ())


@pytest.mark.req("DATA-5")
def test_refusal_order(snapshot, letter_list):
    (snapshot / "pages" / "extra.html").write_bytes(b"x")
    data = provenance(snapshot)
    data["letters"][0]["content_current_as_of"] = "2025-03-05"
    rewrite(snapshot, data)
    assert refused(snapshot, letter_list) == "unexpected_file"
    data["letter_list_sha256"] = "0" * 64
    rewrite(snapshot, data)
    assert refused(snapshot, letter_list) == "list_mismatch"
    data["credit"] = "x"
    rewrite(snapshot, data)
    assert refused(snapshot, letter_list) == "bad_provenance"
