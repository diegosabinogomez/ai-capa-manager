"""Warning-letter list loading, extraction, and snapshot validation."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import stat
import tomllib
from types import MappingProxyType


EXTRACTION_VERSION = "1"
DOWNLOADER_VERSION = "1"
SOURCE = "fda_warning_letter"
CREDIT_LINE = "Data provided by the U.S. Food and Drug Administration."
URL_PREFIX = "https://www.fda.gov/inspections-compliance-enforcement-and-criminal-investigations/warning-letters/"
SLUG_PATTERN = r"[a-z0-9]+(?:-[a-z0-9]+)*-[0-9]{6}-[0-9]{8}"
FIRM_PLACEHOLDER = "[FIRM]"
STOP_PHRASES = (
    "Your firm should take prompt action", "Other federal agencies", "U.S. federal agencies",
    "Please notify this office", "Finally, you should know", "Sincerely",
    "Our inspection also revealed", "This inspection also revealed", "A follow up inspection",
    "A follow-up inspection", "Failure to address any violations",
)
LETTER_LIST_PATH = Path(__file__).resolve().parent / "warning_letter_list_v1.toml"


class LetterListError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class WarningLetterError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class SnapshotError(ValueError):
    def __init__(self, code: str, rejected: tuple[tuple[str, str], ...] = ()) -> None:
        super().__init__(code)
        self.code = code
        self.rejected = tuple(tuple(item) for item in rejected)


@dataclass(frozen=True)
class LetterEntry:
    slug: str
    cms: str
    issue_date: date
    firm_name: str
    firm_aliases: tuple[str, ...]
    item_numbers: tuple[int, ...]
    kept_positions: tuple[int, ...]

    @property
    def url(self) -> str:
        return URL_PREFIX + self.slug


@dataclass(frozen=True)
class LetterList:
    version: str
    sha256: str
    entries: tuple[LetterEntry, ...]


@dataclass(frozen=True)
class LetterItem:
    position: int
    number: int
    references: tuple[str, ...]
    text: str
    redaction_markers: tuple[str, ...]


@dataclass(frozen=True)
class ExtractedLetter:
    source: str
    extraction_version: str
    source_url: str
    cms: str
    issue_date: date
    issuing_office: str
    content_current_as_of: date
    items: tuple[LetterItem, ...]


@dataclass(frozen=True)
class SnapshotImport:
    snapshot_id: str
    provenance: Mapping[str, object]
    letters: tuple[ExtractedLetter, ...]
    rejected: tuple[tuple[str, str], ...]


def _normal(value: str) -> str:
    return " ".join(value.split())


def _slug_date(slug: str) -> tuple[str, date]:
    if not isinstance(slug, str) or re.fullmatch(SLUG_PATTERN, slug) is None:
        raise ValueError
    cms, written = slug.rsplit("-", 2)[1:]
    try:
        return cms, datetime.strptime(written, "%m%d%Y").date()
    except ValueError:
        raise ValueError from None


def load_letter_list(path: Path) -> LetterList:
    try:
        raw = Path(path).read_bytes()
    except (OSError, TypeError):
        raise LetterListError("missing_list") from None
    try:
        parsed = tomllib.loads(raw.decode("utf-8"))
        if set(parsed) != {"list_version", "letter"}:
            raise ValueError
        version = parsed["list_version"]
        values = parsed["letter"]
        if not isinstance(version, str) or re.fullmatch(r"[1-9][0-9]*", version) is None:
            raise ValueError
        if not isinstance(values, list) or not values:
            raise ValueError
        entries: list[LetterEntry] = []
        slugs: set[str] = set()
        cases: set[str] = set()
        wanted = {"slug", "cms", "issue_date", "firm_name", "firm_aliases", "item_numbers", "kept_positions"}
        for value in values:
            if not isinstance(value, dict) or set(value) != wanted:
                raise ValueError
            slug = value["slug"]
            cms, slug_day = _slug_date(slug)
            issue = value["issue_date"]
            if (not isinstance(value["cms"], str) or value["cms"] != cms
                    or not isinstance(issue, date) or isinstance(issue, datetime) or issue != slug_day):
                raise ValueError
            name = value["firm_name"]
            aliases = value["firm_aliases"]
            if not _valid_name(name) or not isinstance(aliases, list) or any(not _valid_name(item) for item in aliases):
                raise ValueError
            if len({name, *aliases}) != len(aliases) + 1:
                raise ValueError
            numbers = value["item_numbers"]
            kept = value["kept_positions"]
            if (not isinstance(numbers, list) or not numbers or any(not _valid_position(item, 99) for item in numbers)
                    or not isinstance(kept, list) or not kept
                    or any(not _valid_position(item, len(numbers)) for item in kept)
                    or kept != sorted(set(kept))):
                raise ValueError
            if slug in slugs or cms in cases:
                raise ValueError
            slugs.add(slug)
            cases.add(cms)
            entries.append(LetterEntry(slug, cms, issue, name, tuple(aliases), tuple(numbers), tuple(kept)))
        return LetterList(version, hashlib.sha256(raw).hexdigest(), tuple(entries))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, ValueError, TypeError):
        raise LetterListError("bad_list") from None


def _valid_name(value: object) -> bool:
    return (isinstance(value, str) and len(value) >= 3 and value == _normal(value)
            and "[" not in value and "]" not in value)


def _valid_position(value: object, maximum: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= maximum


@dataclass
class _Element:
    tag: str
    attrs: dict[str, str | None]
    children: list[object]
    parent: object = None


_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
_INLINE = {"a", "abbr", "b", "cite", "code", "em", "font", "i", "mark", "q", "s", "small", "span", "strong", "sub", "sup", "time", "u"}


class _Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _Element("", {}, [])
        self.stack = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        element = _Element(tag, dict(attrs), [], self.stack[-1])
        self.stack[-1].children.append(element)
        if tag not in _VOID:
            self.stack.append(element)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.stack[-1].children.append(_Element(tag, dict(attrs), [], self.stack[-1]))

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                return

    def handle_data(self, data: str) -> None:
        self.stack[-1].children.append(data)


def _descendants(element: _Element) -> list[_Element]:
    result: list[_Element] = []
    for child in element.children:
        if isinstance(child, _Element):
            result.append(child)
            result.extend(_descendants(child))
    return result


def _text(element: object, *, omit_span: bool = False) -> str:
    parts: list[str] = []

    def visit(node: object) -> None:
        if isinstance(node, str):
            parts.append(node)
            return
        if omit_span and node.tag == "span":
            return
        spaced = node.tag not in _INLINE or node.tag in _VOID
        if spaced:
            parts.append(" ")
        for child in node.children:
            visit(child)
        if spaced:
            parts.append(" ")

    visit(element)
    return _normal("".join(parts))


def _class_has(element: _Element, value: str) -> bool:
    return value in (element.attrs.get("class") or "").split()


def _page_parts(page: bytes) -> tuple[_Element, _Element, _Element]:
    if not isinstance(page, bytes):
        raise WarningLetterError("bad_page")
    try:
        parser = _Tree()
        parser.feed(page.decode("utf-8"))
        parser.close()
    except (UnicodeDecodeError, ValueError):
        raise WarningLetterError("bad_page") from None
    all_elements = _descendants(parser.root)
    articles = [item for item in all_elements if item.tag == "article" and item.attrs.get("id") == "main-content"]
    if len(articles) != 1:
        raise WarningLetterError("bad_page")
    article = articles[0]
    inside = _descendants(article)
    headings = [item for item in inside if item.tag == "h1" and _class_has(item, "content-title")]
    bodies = [item for item in inside if item.tag == "div" and item.attrs.get("class") == "col-md-8"]
    if len(headings) != 1 or len(bodies) != 1:
        raise WarningLetterError("bad_page")
    return article, headings[0], bodies[0]


def _date(value: object, pattern: str, code: str) -> date:
    if not isinstance(value, str) or re.fullmatch(pattern, value) is None:
        raise WarningLetterError(code)
    try:
        return date.fromisoformat(value) if "-" in value else datetime.strptime(value, "%m/%d/%Y").date()
    except ValueError:
        raise WarningLetterError(code) from None


def _metadata(article: _Element, heading: _Element, entry: LetterEntry) -> tuple[str, date]:
    if _text(heading, omit_span=True) != entry.firm_name:
        raise WarningLetterError("heading_mismatch")
    heading_text = _text(heading)
    if re.findall(r"MARCS-CMS (\d+)", heading_text) != [entry.cms]:
        raise WarningLetterError("cms_mismatch")
    times = [item for item in _descendants(heading) if item.tag == "time"]
    if len(times) != 1:
        raise WarningLetterError("date_mismatch")
    value = times[0].attrs.get("datetime")
    if not isinstance(value, str) or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T00:00:00Z", value) is None:
        raise WarningLetterError("date_mismatch")
    try:
        if date.fromisoformat(value[:10]) != entry.issue_date:
            raise WarningLetterError("date_mismatch")
    except ValueError:
        raise WarningLetterError("date_mismatch") from None
    labels = [item for item in _descendants(article) if item.tag == "dt" and _text(item) == "Issuing Office:"]
    if len(labels) != 1:
        raise WarningLetterError("missing_issuing_office")
    siblings = labels[0].parent.children
    index = siblings.index(labels[0])
    for sibling in siblings[index + 1:]:
        if isinstance(sibling, str):
            if not _normal(sibling):
                continue
            raise WarningLetterError("missing_issuing_office")
        if sibling.tag != "dd":
            raise WarningLetterError("missing_issuing_office")
        office = _text(sibling)
        if not office:
            raise WarningLetterError("missing_issuing_office")
        return office, _current_date(article)
    raise WarningLetterError("missing_issuing_office")


def _current_date(article: _Element) -> date:
    current = [item for item in _descendants(article) if item.tag == "li" and _class_has(item, "node-current-date")]
    if len(current) != 1:
        raise WarningLetterError("missing_current_date")
    times = [item for item in _descendants(current[0]) if item.tag == "time"]
    if len(times) != 1:
        raise WarningLetterError("missing_current_date")
    return _date(_text(times[0]), r"[0-9]{2}/[0-9]{2}/[0-9]{4}", "missing_current_date")


def content_current_as_of(page: bytes) -> date:
    article, _, _ = _page_parts(page)
    return _current_date(article)


def _heading_paragraph(element: _Element) -> bool:
    if element.tag != "p" or not _text(element):
        return False
    def text_is_emphasized(node: object, inherited: bool = False) -> bool:
        if isinstance(node, str):
            return not node.strip() or inherited
        return all(text_is_emphasized(child, inherited or node.tag in {"strong", "b", "u"}) for child in node.children)
    return text_is_emphasized(element)


def _items(body: _Element) -> list[tuple[int, list[object]]]:
    found: list[tuple[int, list[object]]] = []
    current: tuple[int, list[object]] | None = None
    for block in body.children:
        plain = _text(block) if isinstance(block, _Element) else _normal(block)
        start = re.match(r"([0-9]{1,2})\.\s+Failure to\b", plain) if isinstance(block, _Element) and block.tag == "p" else None
        if start:
            if current is not None:
                found.append(current)
            current = (int(start.group(1)), [block])
            continue
        if current is None:
            continue
        if isinstance(block, _Element) and block.tag == "hr":
            found.append(current)
            current = None
            continue
        if not plain:
            continue
        if (isinstance(block, _Element) and (_heading_paragraph(block)
                                              or (block.tag == "p" and plain.startswith(STOP_PHRASES)))):
            found.append(current)
            current = None
            continue
        current[1].append(block)
    if current is not None:
        found.append(current)
    return found


_CFR = re.compile(r"21 ?CFR (?:§ ?)?(?:Part )?((?>[0-9]{3,4}(?:\.[0-9]{1,3}(?:\([a-z0-9]{1,4}\))*)?))(?![0-9])")
_ISO = re.compile(r"ISO 13485: ?2016[,:]? +Clause +((?>[0-9]+(?:\.[0-9]+){0,3}))(?!\.?[0-9])")
_NEAR = re.compile(r"C\.?F\.?R\.? ?(?:§ ?)?(?:Part )?[0-9]|\b21 (?:§ ?)?[0-9]{3,4}\.[0-9]|ISO ?13485|Clause +[0-9]")
_MARKERS = re.compile(r"(?<![0-9A-Za-z)])\([bB]\)\((4|6|7\)\([cC])\)")


def _references(first: object) -> tuple[str, ...]:
    text = _text(first)
    matched: list[tuple[int, int, str]] = []
    for match in _CFR.finditer(text):
        matched.append((match.start(), match.end(), "21 CFR " + match.group(1)))
    for match in _ISO.finditer(text):
        matched.append((match.start(), match.end(), "ISO 13485:2016 clause " + match.group(1)))
    matched.sort()
    blanked = list(text)
    for start, end, _ in matched:
        blanked[start:end] = " " * (end - start)
    if _NEAR.search("".join(blanked)):
        raise WarningLetterError("unknown_reference")
    if not matched:
        raise WarningLetterError("no_reference")
    return tuple(dict.fromkeys(value for _, _, value in matched))


def _capa(refs: tuple[str, ...]) -> bool:
    return any(ref == "21 CFR 820.100" or ref.startswith("21 CFR 820.100(")
               or ref == "ISO 13485:2016 clause 8.5.2" or ref.startswith("ISO 13485:2016 clause 8.5.2.")
               for ref in refs)


def _render(blocks: list[object]) -> str:
    result: list[str] = []
    for block in blocks:
        if not isinstance(block, _Element):
            if _normal(block):
                raise WarningLetterError("unsupported_block")
            continue
        text = _text(block)
        if not text:
            continue
        if block.tag == "p":
            result.append(text)
        elif block.tag in {"ul", "ol"}:
            lines: list[str] = []
            for child in block.children:
                if isinstance(child, str):
                    if _normal(child):
                        raise WarningLetterError("unsupported_block")
                    continue
                child_text = _text(child)
                if child.tag != "li" and child_text:
                    raise WarningLetterError("unsupported_block")
                if child.tag == "li" and child_text:
                    lines.append("- " + child_text)
            if lines:
                result.append("\n".join(lines))
        else:
            raise WarningLetterError("unsupported_block")
    return "\n\n".join(result)


def _replace(text: str, entry: LetterEntry) -> str:
    if FIRM_PLACEHOLDER in text:
        raise WarningLetterError("placeholder_in_text")
    names = sorted((entry.firm_name, *entry.firm_aliases), key=lambda item: (-len(item), item))
    replaced = re.sub("|".join(re.escape(item) for item in names), FIRM_PLACEHOLDER, text)
    remaining = replaced.replace(FIRM_PLACEHOLDER, "")
    if any(item.casefold() in remaining.casefold() for item in names):
        raise WarningLetterError("firm_name_variant")
    return replaced


def _markers(text: str) -> tuple[str, ...]:
    values: set[str] = set()
    for match in _MARKERS.finditer(text):
        values.add("(b)(" + match.group(1).upper() + ")")
    return tuple(sorted(values))


def extract_letter(page: bytes, entry: LetterEntry) -> ExtractedLetter:
    article, heading, body = _page_parts(page)
    office, current = _metadata(article, heading, entry)
    items = _items(body)
    if tuple(number for number, _ in items) != entry.item_numbers:
        raise WarningLetterError("item_sequence_mismatch")
    references = [_references(blocks[0]) for _, blocks in items]
    capa_positions = {index for index, refs in enumerate(references, 1) if _capa(refs)}
    kept = set(entry.kept_positions)
    if any(position not in capa_positions for position in entry.kept_positions):
        raise WarningLetterError("kept_item_not_capa")
    if any(position not in kept for position in capa_positions):
        raise WarningLetterError("capa_item_not_kept")
    output: list[LetterItem] = []
    for position in entry.kept_positions:
        number, blocks = items[position - 1]
        rendered = _replace(_render(blocks), entry)
        output.append(LetterItem(position, number, references[position - 1], rendered, _markers(rendered)))
    return ExtractedLetter(SOURCE, EXTRACTION_VERSION, entry.url, entry.cms, entry.issue_date, office, current, tuple(output))


def _regular(path: Path, directory: bool) -> None:
    try:
        mode = os.lstat(path).st_mode
    except FileNotFoundError:
        raise SnapshotError("missing_file") from None
    if stat.S_ISLNK(mode) or (not stat.S_ISDIR(mode) if directory else not stat.S_ISREG(mode)):
        raise SnapshotError("not_regular")


def _readonly(value: object) -> object:
    if isinstance(value, dict):
        return MappingProxyType({key: _readonly(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_readonly(item) for item in value)
    return value


def _timestamp(value: object) -> bool:
    if not isinstance(value, str) or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value) is None:
        return False
    try:
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
        return True
    except ValueError:
        return False


def _snapshot_day(value: object) -> bool:
    if not isinstance(value, str) or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None:
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def _snapshot_id(value: object) -> bool:
    if not isinstance(value, str) or re.fullmatch(r"wl-[0-9]{8}t[0-9]{6}z", value) is None:
        return False
    try:
        datetime.strptime(value, "wl-%Y%m%dt%H%M%Sz")
        return True
    except ValueError:
        return False


def load_snapshot(directory: Path, letter_list: LetterList) -> SnapshotImport:
    directory = Path(directory)
    provenance_path = directory / "provenance.json"
    _regular(provenance_path, False)
    try:
        provenance = json.loads(provenance_path.read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise SnapshotError("bad_provenance") from None
    top = {"snapshot_id", "letter_list_version", "letter_list_sha256", "credit", "downloader_version", "letters"}
    if not isinstance(provenance, dict) or set(provenance) != top:
        raise SnapshotError("bad_provenance")
    snapshot_id = provenance["snapshot_id"]
    letters = provenance["letters"]
    record_keys = {"slug", "source_url", "downloaded_at", "page_sha256", "page_bytes", "content_current_as_of"}
    if (not _snapshot_id(snapshot_id) or snapshot_id != directory.name
            or not isinstance(provenance["letter_list_version"], str)
            or not isinstance(provenance["letter_list_sha256"], str) or re.fullmatch(r"[0-9a-f]{64}", provenance["letter_list_sha256"]) is None
            or provenance["credit"] != CREDIT_LINE or provenance["downloader_version"] != DOWNLOADER_VERSION
            or not isinstance(letters, list) or not letters):
        raise SnapshotError("bad_provenance")
    slugs: list[str] = []
    for record in letters:
        if not isinstance(record, dict) or set(record) != record_keys:
            raise SnapshotError("bad_provenance")
        slug = record["slug"]
        try:
            _slug_date(slug)
        except ValueError:
            raise SnapshotError("bad_provenance") from None
        if (record["source_url"] != URL_PREFIX + slug or not _timestamp(record["downloaded_at"])
                or not isinstance(record["page_sha256"], str) or re.fullmatch(r"[0-9a-f]{64}", record["page_sha256"]) is None
                or not isinstance(record["page_bytes"], int) or isinstance(record["page_bytes"], bool) or record["page_bytes"] < 0
                or not _snapshot_day(record["content_current_as_of"])):
            raise SnapshotError("bad_provenance")
        slugs.append(slug)
    if len(set(slugs)) != len(slugs):
        raise SnapshotError("bad_provenance")
    entries = {entry.slug: entry for entry in letter_list.entries}
    if any(slug not in entries for slug in slugs):
        raise SnapshotError("not_on_list")
    if (provenance["letter_list_version"] != letter_list.version or provenance["letter_list_sha256"] != letter_list.sha256
            or slugs != [entry.slug for entry in letter_list.entries]):
        raise SnapshotError("list_mismatch")
    pages = directory / "pages"
    _regular(pages, True)
    expected = {slug + ".html" for slug in slugs}
    try:
        names = {path.name for path in pages.iterdir()}
    except OSError:
        raise SnapshotError("not_regular") from None
    raw_pages: dict[str, bytes] = {}
    for slug in sorted(slugs):
        path = pages / f"{slug}.html"
        _regular(path, False)
        raw_pages[slug] = path.read_bytes()
    if names != expected:
        raise SnapshotError("unexpected_file")
    records = {record["slug"]: record for record in letters}
    for slug in slugs:
        body = raw_pages[slug]
        record = records[slug]
        if len(body) != record["page_bytes"] or hashlib.sha256(body).hexdigest() != record["page_sha256"]:
            raise SnapshotError("hash_mismatch")
    for slug in slugs:
        try:
            current = content_current_as_of(raw_pages[slug])
        except WarningLetterError:
            raise SnapshotError("meta_mismatch") from None
        if current.isoformat() != records[slug]["content_current_as_of"]:
            raise SnapshotError("meta_mismatch")
    extracted: list[ExtractedLetter] = []
    rejected: list[tuple[str, str]] = []
    for entry in letter_list.entries:
        try:
            extracted.append(extract_letter(raw_pages[entry.slug], entry))
        except WarningLetterError as error:
            rejected.append((entry.slug, error.code))
    if not extracted:
        raise SnapshotError("no_letters", rejected)
    return SnapshotImport(snapshot_id, _readonly(provenance), tuple(extracted), tuple(rejected))
