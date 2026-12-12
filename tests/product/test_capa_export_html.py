"""Key tests: the readable HTML page of the CAPA file export (capa-export spec, Change step 2).

The page is parsed with the standard library and every value is looked up through the hooks
the spec fixes (classes and data attributes); its text must be the stored value, shown by the
spec's rule `shown`.
"""

from __future__ import annotations

import json
from html.parser import HTMLParser

import pytest

from capa.export import export_capa
from capa.model import Section
from tests.product.test_capa_export_package import EXPORTED_AT, build_history, expected_package

ALLOWED_TAGS = {"html", "head", "meta", "title", "style", "body", "h1", "h2", "h3", "p", "table", "tr",
                "th", "td", "section", "pre"}
ALLOWED_ATTRIBUTES = {"lang", "charset", "class", "data-field", "data-event", "data-section", "data-revision",
                      "data-current", "data-seq", "data-key", "data-person"}
VOID = {"meta"}
SECTION_TITLES = {
    "problem_risk": "Problem and risk", "containment": "Containment", "investigation": "Investigation",
    "action_plan": "Action plan", "implementation": "Implementation", "effectiveness": "Effectiveness",
}
AGENT_NOTE = "Agent output: a proposal, not a decision (SOP-CAPA-001 §13.3)."
NOTICE = "This page is a copy of the stored CAPA record, for reading. The record of truth is the store and its audit trail."
SIGNATURE_HEADERS = ["Signer", "Role", "Meaning", "Time", "Comment", "Signed record hash"]


class Node:
    def __init__(self, tag, attrs):
        self.tag, self.attrs, self.children = tag, attrs, []

    def text(self):
        return "".join(c if isinstance(c, str) else c.text() for c in self.children)

    def all(self, tag=None, **attrs):
        found = []
        for child in self.children:
            if isinstance(child, Node):
                if (tag is None or child.tag == tag) and all(child.attrs.get(k.replace("_", "-")) == v for k, v in attrs.items()):
                    found.append(child)
                found.extend(child.all(tag, **attrs))
        return found

    def one(self, tag=None, **attrs):
        found = self.all(tag, **attrs)
        assert len(found) == 1, (tag, attrs, len(found))
        return found[0]

    def direct(self, tag, **attrs):
        return [c for c in self.children if isinstance(c, Node) and c.tag == tag
                and all(c.attrs.get(k.replace("_", "-")) == v for k, v in attrs.items())]


class Tree(HTMLParser):
    """A strict tree: every element closed in order, no comment, no processing instruction."""

    def __init__(self, page):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {})
        self.stack = [self.root]
        self.declarations, self.errors, self.tags, self.attribute_names = [], [], [], []
        self.feed(page)
        self.close()
        if len(self.stack) != 1:
            self.errors.append(("unclosed", [n.tag for n in self.stack[1:]]))

    def handle_decl(self, decl):
        self.declarations.append(decl)

    def handle_starttag(self, tag, attrs):
        names = [name for name, _ in attrs]
        if len(names) != len(set(names)):
            self.errors.append(("duplicate attribute", tag, names))
        self.tags.append(tag)
        self.attribute_names.extend(names)
        node = Node(tag, dict(attrs))
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.errors.append(("self-closing", tag))

    def handle_endtag(self, tag):
        if tag in VOID or self.stack[-1].tag != tag:
            self.errors.append(("end tag out of order", tag, self.stack[-1].tag))
        else:
            self.stack.pop()

    def handle_data(self, data):
        self.stack[-1].children.append(data)

    def handle_comment(self, data):
        self.errors.append(("comment", data))

    def handle_pi(self, data):
        self.errors.append(("processing instruction", data))

    def unknown_decl(self, data):
        self.errors.append(("unknown declaration", data))


def shown(value):
    """The spec's display rule: a str as itself, None as an em dash, anything else as JSON."""
    if isinstance(value, str):
        return value
    if value is None:
        return "—"
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def parse(page):
    tree = Tree(page)
    assert tree.errors == []
    assert [d.lower() for d in tree.declarations] == ["doctype html"]
    assert page.lower().startswith("<!doctype html>")
    assert set(tree.tags) <= ALLOWED_TAGS, set(tree.tags) - ALLOWED_TAGS
    assert set(tree.attribute_names) <= ALLOWED_ATTRIBUTES, set(tree.attribute_names) - ALLOWED_ATTRIBUTES
    return tree


def fields(node):
    """The data-field cells directly in this block (not in nested blocks), in document order."""
    cells = []

    def walk(item):
        for child in item.children:
            if isinstance(child, Node):
                if child.tag == "section" or (child.tag == "tr" and child.attrs.get("class") == "signature"):
                    continue
                if child.tag == "td" and "data-field" in child.attrs:
                    cells.append((child.attrs["data-field"], child.text()))
                walk(child)

    walk(node)
    return cells


def signature_rows(node):
    table = [t for t in node.children if isinstance(t, Node) and t.tag == "table" and t.attrs.get("class") == "signatures"]
    assert len(table) == 1
    rows = table[0].direct("tr")
    assert [th.text() for th in rows[0].direct("th")] == SIGNATURE_HEADERS and rows[0].direct("td") == []
    assert all(row.attrs.get("class") == "signature" for row in rows[1:])
    return [[(td.attrs["data-field"], td.text()) for td in row.direct("td")]
            for row in table[0].direct("tr", **{"class": "signature"})]


def expected_signature_rows(signatures):
    keys = ("signer_id", "role", "meaning", "timestamp", "comment", "record_hash")
    return [[(key, shown(s[key])) for key in keys] for s in signatures]


@pytest.fixture(scope="module")
def page_and_package():
    machine, _, _ = build_history()
    machine.clock = lambda: EXPORTED_AT
    result = export_capa(machine, "CAPA-0001")
    return result.html, expected_package(machine, "CAPA-0001"), parse(result.html)


# ---- the page ------------------------------------------------------------------------------------

@pytest.mark.req("ISO-4.2.5", "DATA-13")
def test_the_page_is_one_closed_document_without_script_or_outside_links(page_and_package):
    page, _, tree = page_and_package
    html = tree.root.one("html")
    assert html.attrs == {"lang": "en"}
    head = html.one("head")
    assert [c.tag for c in head.children if isinstance(c, Node)] == ["meta", "title", "style"]
    assert head.one("meta").attrs == {"charset": "utf-8"}
    assert head.one("title").text() == "CAPA file CAPA-0001"
    assert html.one("h1").text() == "CAPA file CAPA-0001"
    body = html.one("body")
    children = [(c.tag, c.attrs.get("class")) for c in body.children if isinstance(c, Node)]
    events = len([c for c in children if c == ("section", "event")])
    assert children == [("h1", None), ("p", "notice"), ("table", "summary"), ("h2", None), ("table", "people")] + [
        ("section", "event")] * events + [("section", "capa-section")] * 6 + [("section", "trail")]
    assert events == 2
    assert body.one("p", **{"class": "notice"}).text() == NOTICE
    assert [c for c in body.children if isinstance(c, Node)][3].text() == "People"
    assert all(not isinstance(c, str) or not c.strip() for c in body.children)
    for word in ("<script", "javascript:", "http:", "https:", "src=", "href=", "url(", "@import"):
        assert word not in page.lower()


@pytest.mark.req("ISO-4.2.5", "CA-r")
def test_the_summary_and_people_are_the_package_values(page_and_package):
    _, package, tree = page_and_package
    capa = package["capa"]
    summary = tree.root.one("table", **{"class": "summary"})
    assert fields(summary) == [
        ("export_version", "1"), ("exported_at", package["exported_at"]), ("capa_id", capa["id"]),
        ("state", capa["state"]), ("risk_class", capa["risk_class"]), ("qam_id", capa["qam_id"]),
        ("owner_id", capa["owner_id"]), ("event_ids", shown(capa["event_ids"])),
        ("section_authors", shown(capa["section_authors"])), ("closure_rework", shown(capa["closure_rework"])),
        ("trail_head_seq", shown(package["trail_head"]["seq"])), ("trail_head_hash", package["trail_head"]["hash"]),
    ]
    people = tree.root.one("table", **{"class": "people"}).direct("tr", **{"class": "person"})
    assert [row.attrs["data-person"] for row in people] == [p["id"] for p in package["people"]]
    assert [fields(row) for row in people] == [
        [("id", p["id"]), ("name", p["name"]), ("roles", ", ".join(p["roles"]))] for p in package["people"]]


@pytest.mark.req("ISO-4.2.5", "CA-r", "FDA-820.35")
def test_every_linked_event_and_its_details_are_shown(page_and_package):
    _, package, tree = page_and_package
    blocks = tree.root.all("section", **{"class": "event"})
    assert [b.attrs["data-event"] for b in blocks] == [e["id"] for e in package["events"]] == ["QE-0001", "QE-0002"]
    for block, event in zip(blocks, package["events"]):
        assert block.direct("h2")[0].text() == f"Quality event {event['id']}"
        detail_keys = ("schema_version", "source", "received_on", "product", "lot", "description")
        assert fields(block) == [(k, shown(event[k])) for k in ("id", "state", "risk_class", "capa_id")] + [
            (k, shown(event["details"][k])) for k in detail_keys]
    assert dict(fields(blocks[1]))["lot"] == "—"


@pytest.mark.req("ISO-4.2.5", "CA-r", "FDA-11")
def test_every_revision_is_shown_newest_first_and_only_the_latest_as_current(page_and_package):
    _, package, tree = page_and_package
    blocks = tree.root.all("section", **{"class": "capa-section"})
    assert [b.attrs["data-section"] for b in blocks] == [s.value for s in Section]
    for block, item in zip(blocks, package["sections"]):
        assert block.direct("h2")[0].text() == SECTION_TITLES[item["section"]]
        revisions = block.direct("section", **{"class": "revision"})
        want = sorted(item["revisions"], key=lambda r: r["number"], reverse=True)
        assert [r.attrs["data-revision"] for r in revisions] == [str(r["number"]) for r in want]
        current = item["current_revision"]
        for node, revision in zip(revisions, want):
            is_current = revision["number"] == current
            assert node.attrs["data-current"] == ("true" if is_current else "false")
            heading = node.direct("h3")[0].text()
            if is_current:
                assert heading == f"Revision {revision['number']} (current)"
            else:
                assert heading == f"Revision {revision['number']} (superseded; current: revision {current})"
                assert "(current)" not in node.text()
            assert fields(node) == [("status", revision["status"]), ("supersedes", shown(revision["supersedes"])),
                                    ("author_id", shown(revision["author_id"]))]
            assert signature_rows(node) == expected_signature_rows(revision["signatures"])
            (content,) = node.direct("pre", **{"class": "content"})
            assert content.text() == json.dumps(revision["content"], ensure_ascii=False, sort_keys=True, indent=2)
    problem = blocks[0].direct("section", **{"class": "revision"})
    assert [(r.attrs["data-revision"], r.attrs["data-current"]) for r in problem] == [
        ("3", "true"), ("2", "false"), ("1", "false")]


@pytest.mark.req("CA-r", "FDA-11", "ISO-4.2.5")
def test_every_trail_entry_is_shown_with_its_params_and_signatures(page_and_package):
    _, package, tree = page_and_package
    trail = tree.root.one("section", **{"class": "trail"})
    blocks = trail.direct("section", **{"class": "trail-entry"})
    assert [b.attrs["data-seq"] for b in blocks] == [str(e["seq"]) for e in package["trail"]]
    order = ("seq", "timestamp", "actor_id", "actor_kind", "record_kind", "record_id", "action", "before_state",
             "after_state", "reason", "revisions_opened", "model_id", "prompt_version", "prompt_sha256",
             "prev_hash", "hash")
    for block, entry in zip(blocks, package["trail"]):
        assert block.direct("h3")[0].text() == f"#{entry['seq']} {entry['action']}"
        assert fields(block) == [(k, shown(entry[k])) for k in order]
        params = block.all("pre", **{"class": "param"})
        assert [(p.attrs["data-key"], p.text()) for p in params] == [(k, shown(v)) for k, v in entry["params"]]
        assert signature_rows(block) == expected_signature_rows(entry["signatures"])
        notes = block.all("p", **{"class": "agent-note"})
        if entry["actor_kind"] == "agent":
            assert [n.text() for n in notes] == [AGENT_NOTE]
        else:
            assert notes == []
    kinds = {e["actor_kind"] for e in package["trail"]}
    assert kinds == {"human", "agent"}
    rejected = next(b for b, e in zip(blocks, package["trail"]) if e["action"] == "agent_output_rejected")
    assert [p.text() for p in rejected.all("pre", **{"class": "param"})][-1] == "not json at all"
    failed = next(b for b, e in zip(blocks, package["trail"]) if e["action"] == "agent_run_failed")
    assert [p.attrs["data-key"] for p in failed.all("pre", **{"class": "param"})] == ["input", "input_sha256"]


@pytest.mark.req("CA-r", "FDA-11")
def test_the_page_holds_every_signature_once(page_and_package):
    _, package, tree = page_and_package
    rows = tree.root.all("tr", **{"class": "signature"})
    in_package = [s for item in package["sections"] for r in item["revisions"] for s in r["signatures"]] + [
        s for entry in package["trail"] for s in entry["signatures"]]
    assert len(rows) == len(in_package) > 10
    shown_hashes = sorted(dict((td.attrs["data-field"], td.text()) for td in row.direct("td"))["record_hash"] for row in rows)
    assert shown_hashes == sorted(s["record_hash"] for s in in_package)
