"""Key test (spec 2026-11-24-warning-letters-download): the PO-approved letter list (DATA-5, DATA-6).

The shipped list v1 is pinned by its sha256; a list that does not follow the fixed format is
refused, never repaired. Every firm in the hand-written lists here is fictitious.
Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import dataclasses
import hashlib
from datetime import date
from pathlib import Path

import pytest

import capa.warning_letters as letters
from capa.warning_letters import (
    LETTER_LIST_PATH,
    SLUG_PATTERN,
    URL_PREFIX,
    LetterEntry,
    LetterList,
    LetterListError,
    load_letter_list,
)

SHIPPED_SHA256 = "bdc064508b77adf67701a2ad356f8cd264d06d33d5f420249639bef0590de2ca"
SHIPPED = [
    ("fresenius-kabi-ag-671249-01042024", (1,)),
    ("exactech-inc-669904-01192024", (1,)),
    ("beckman-coulter-inc-678042-03152024", (2,)),
    ("bioptimal-international-678281-04032024", (2,)),
    ("pinnacle-labs-tennessee-llc-dba-pinnacle-biolabs-676367-04172024", (2,)),
    ("jiangsu-caina-medical-co-ltd-687033-07182024", (1,)),
    ("optikem-international-inc-683606-08132024", (4,)),
    ("micro-x-ltd-692084-09102024", (3,)),
    ("phillips-precision-inc-697119-12092024", (4,)),
    ("epicare-acquisitions-llc-702493-03212025", (3,)),
    ("sedecal-sa-707156-05052025", (1,)),
    ("reset-technology-corporation-704828-06092025", (6,)),
    ("onkos-surgical-inc-712573-07212025", (2,)),
    ("royal-philips-709948-09092025", (4, 5)),
    ("envoy-medical-inc-718762-11112025", (2,)),
    ("linemaster-switch-corporation-730215-05272026", (3,)),
    ("nipro-renal-solutions-usa-corporation-732874-07242026", (2,)),
    ("olympus-medical-systems-corporation-729208-10072026", (6, 7, 8)),
]
VALID = """# A fictitious list.
list_version = "1"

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
firm_aliases = []
item_numbers = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
kept_positions = [6, 7, 8]
"""


def write(tmp_path: Path, text: str | bytes) -> Path:
    path = tmp_path / "letter-list.toml"
    path.write_bytes(text.encode("utf-8") if isinstance(text, str) else text)
    return path


def refused(path: Path) -> str:
    with pytest.raises(LetterListError) as error:
        load_letter_list(path)
    assert str(error.value) == error.value.code
    return error.value.code


@pytest.mark.req("DATA-5")
def test_a_valid_list_loads_exactly(tmp_path):
    path = write(tmp_path, VALID)
    loaded = load_letter_list(path)
    assert [field.name for field in dataclasses.fields(LetterEntry)] == [
        "slug", "cms", "issue_date", "firm_name", "firm_aliases", "item_numbers", "kept_positions",
    ]
    assert [field.name for field in dataclasses.fields(LetterList)] == ["version", "sha256", "entries"]
    assert loaded == LetterList(
        "1",
        hashlib.sha256(VALID.encode("utf-8")).hexdigest(),
        (
            LetterEntry(
                "example-devices-corp-123456-02032025", "123456", date(2025, 2, 3), "Example Devices Corp.",
                ("Example Devices", "ExampleScope"), (1, 2, 1), (2,),
            ),
            LetterEntry(
                "sample-medical-llc-654321-11302024", "654321", date(2024, 11, 30), "Sample Medical, LLC",
                (), tuple(range(1, 13)), (6, 7, 8),
            ),
        ),
    )
    assert loaded.entries[0].url == URL_PREFIX + "example-devices-corp-123456-02032025"
    with pytest.raises(dataclasses.FrozenInstanceError):
        loaded.entries[0].slug = "other"
    assert SLUG_PATTERN == r"[a-z0-9]+(?:-[a-z0-9]+)*-[0-9]{6}-[0-9]{8}"


@pytest.mark.req("DATA-5", "DATA-6")
def test_the_shipped_list_is_version_1_as_approved():
    assert LETTER_LIST_PATH == Path(letters.__file__).resolve().parent / "warning_letter_list_v1.toml"
    assert hashlib.sha256(LETTER_LIST_PATH.read_bytes()).hexdigest() == SHIPPED_SHA256
    shipped = load_letter_list(LETTER_LIST_PATH)
    assert shipped.version == "1" and shipped.sha256 == SHIPPED_SHA256
    assert [(entry.slug, entry.kept_positions) for entry in shipped.entries] == SHIPPED
    assert sum(len(entry.kept_positions) for entry in shipped.entries) == 21
    for entry in shipped.entries:
        assert entry.url == URL_PREFIX + entry.slug
        assert entry.firm_name not in entry.firm_aliases


@pytest.mark.req("DATA-5")
@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('list_version = "1"', "list_version = 1"),
        ('list_version = "1"', 'list_version = "0"'),
        ('list_version = "1"', 'list_version = "v1"'),
        ('list_version = "1"', 'list_version = "01"'),
        ('list_version = "1"', 'list_version = "1"\nextra = 1'),
        ('list_version = "1"', ""),
        ('"example-devices-corp-123456-02032025"', '"Example-devices-corp-123456-02032025"'),
        ('"example-devices-corp-123456-02032025"', '"example-devices-corp-123456"'),
        ('"example-devices-corp-123456-02032025"', '"example-devices-corp-1234567-02032025"'),
        ('"example-devices-corp-123456-02032025"', '"example-devices-corp-123456-13032025"'),
        ('"example-devices-corp-123456-02032025"', '"example-devices-corp-123456-02032025\\n"'),
        ('"example-devices-corp-123456-02032025"', '"example--devices-corp-123456-02032025"'),
        ('"example-devices-corp-123456-02032025"', '"example_devices-corp-123456-02032025"'),
        ('"example-devices-corp-123456-02032025"', '"example-devices-corp-123456-02042025"'),
        ('cms = "123456"', 'cms = "123457"'),
        ('cms = "123456"', "cms = 123456"),
        ("issue_date = 2025-02-03", 'issue_date = "2025-02-03"'),
        ("issue_date = 2025-02-03", "issue_date = 2025-03-02"),
        ("issue_date = 2025-02-03", "issue_date = 2025-02-03T00:00:00"),
        ('firm_name = "Example Devices Corp."', 'firm_name = ""'),
        ('firm_name = "Example Devices Corp."', 'firm_name = " Example Devices Corp."'),
        ('firm_name = "Example Devices Corp."', 'firm_name = "Example  Devices Corp."'),
        ('firm_name = "Example Devices Corp."', 'firm_name = "Example [Devices] Corp."'),
        ('firm_name = "Example Devices Corp."', "firm_name = 7"),
        ('firm_name = "Example Devices Corp."', 'firm_name = "Example Devices Corp."\nbasis = "QSR"'),
        ('["Example Devices", "ExampleScope"]', '["Example Devices", "Ex"]'),
        ('["Example Devices", "ExampleScope"]', '["Example Devices", "Example Devices"]'),
        ('["Example Devices", "ExampleScope"]', '["Example Devices Corp."]'),
        ('["Example Devices", "ExampleScope"]', '["Example Devices", 7]'),
        ('["Example Devices", "ExampleScope"]', '"Example Devices"'),
        ('["Example Devices", "ExampleScope"]', '["Example Devices]"]'),
        ('["Example Devices", "ExampleScope"]', '["Example Devices "]'),
        ('["Example Devices", "ExampleScope"]', '["Example\\tDevices"]'),
        ("item_numbers = [1, 2, 1]", "item_numbers = []"),
        ("item_numbers = [1, 2, 1]", "item_numbers = [0, 2, 1]"),
        ("item_numbers = [1, 2, 1]", "item_numbers = [1, 100, 1]"),
        ("item_numbers = [1, 2, 1]", "item_numbers = [true, 2, 1]"),
        ("item_numbers = [1, 2, 1]", 'item_numbers = ["1", 2, 1]'),
        ("item_numbers = [1, 2, 1]", "item_numbers = [1.0, 2, 1]"),
        ("item_numbers = [1, 2, 1]", "item_numbers = 3"),
        ("kept_positions = [2]", "kept_positions = []"),
        ("kept_positions = [2]", "kept_positions = [0]"),
        ("kept_positions = [2]", "kept_positions = [4]"),
        ("kept_positions = [2]", "kept_positions = [3, 2]"),
        ("kept_positions = [2]", "kept_positions = [2, 2]"),
        ("kept_positions = [2]", "kept_positions = [true]"),
        ("kept_positions = [2]\n", ""),
        ('"sample-medical-llc-654321-11302024"\ncms = "654321"\nissue_date = 2024-11-30',
         '"example-devices-corp-123456-02032025"\ncms = "123456"\nissue_date = 2025-02-03'),
    ],
)
def test_a_list_outside_the_format_is_refused(tmp_path, old, new):
    assert VALID.count(old) == 1
    assert refused(write(tmp_path, VALID.replace(old, new))) == "bad_list"


@pytest.mark.req("DATA-5")
def test_two_letters_with_one_case_number_are_refused(tmp_path):
    text = VALID.replace('"sample-medical-llc-654321-11302024"', '"sample-medical-llc-123456-11302024"')
    assert refused(write(tmp_path, text.replace('cms = "654321"', 'cms = "123456"'))) == "bad_list"


@pytest.mark.req("DATA-5")
@pytest.mark.parametrize(
    "content",
    [
        'list_version = "1"\nletter = []\n',
        'list_version = "1"\nletter = "x"\n',
        'list_version = "1"\nletter = [1, 2]\n',
        'list_version = "1"\n',
        "list_version = \n",
        b"\xff\xfe" + VALID.encode("utf-8"),
        "",
    ],
)
def test_an_unreadable_or_empty_list_is_refused(tmp_path, content):
    assert refused(write(tmp_path, content)) == "bad_list"


@pytest.mark.req("DATA-5")
def test_a_missing_list_is_refused(tmp_path):
    assert refused(tmp_path / "absent.toml") == "missing_list"
    assert refused(tmp_path) == "missing_list"


@pytest.mark.req("DATA-5")
def test_the_sha256_is_of_the_exact_bytes(tmp_path):
    first = load_letter_list(write(tmp_path, VALID)).sha256
    second = load_letter_list(write(tmp_path, VALID + "\n# comment\n")).sha256
    assert first != second
    assert second == hashlib.sha256((VALID + "\n# comment\n").encode("utf-8")).hexdigest()
