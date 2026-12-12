"""Key test: random text in every stored text field is shown as text (capa-export spec, DATA-13 (a)).

Property-based: `hypothesis` draws a text for every place where stored text reaches the page
(ids included), mixing ordinary characters, the five HTML special characters and fragments of
markup. For each draw the history is built, exported and parsed; the page must have the same
elements and attributes as the plain page, and every cell, parameter and content block must read
back as the package value shown by the spec's rule. The JSON must equal the records.
Control characters other than tab and line feed are left out on purpose: DATA-13 (a) leaves what
HTML does with them to the browser.
"""

from __future__ import annotations

import json

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from capa.export import export_capa
from tests.product.test_capa_export_html import Node, fields, parse, shown, signature_rows
from tests.product.test_capa_export_package import EXPORTED_AT, PLAIN, build_history, expected_package

FRAGMENTS = ["<script>", "</script>", "<b>", "</td>", "</tr>", "</table>", "</section>", "</pre>",
             "</style>", "<!--", "-->", "<![CDATA[", "]]>", "<?x ?>", "&amp;", "&lt;", "&#60;", "&copy",
             "\"", "'", "=", " onload=", " data-current=\"true\"", "<section class=\"revision\">"]
CHARACTERS = st.characters(blacklist_categories=("Cs", "Cc")) | st.sampled_from(list("<>&\"'\t\n"))
PIECE = st.text(CHARACTERS, min_size=1, max_size=6) | st.sampled_from(FRAGMENTS)


def _text(max_chars: int):
    return st.lists(PIECE, min_size=1, max_size=6).map("".join).filter(
        lambda s: s.strip() != "" and len(s) <= max_chars)


RESERVED_EVENTS = {"QE-0002", "QE-0003", "QE-0009"}
RESERVED_USERS = {"qam", "hoq", "owner", "viewer"}

TEXTS = st.fixed_dictionaries({
    "event_id": _text(60).filter(lambda s: s not in RESERVED_EVENTS),
    "product": _text(200),
    "lot": _text(100),
    "description": _text(4000),
    "rationale": _text(200),
    "content": _text(200),
    "content_key": _text(60).filter(lambda s: s != "statement"),
    "comment": _text(200),
    "closure_comment": _text(200),
    "hypothesis": _text(200),
    "agent_data": _text(200),
    "agent_out": _text(200),
    "raw_output": _text(200).map(lambda s: "x" + s),
    "review_out": _text(200),
    "user_name": _text(60),
    "user_id": _text(40).filter(lambda s: s not in RESERVED_USERS),
})


def _check_page_against_package(tree, package):
    """Every value of the package reads back from its own place in the page."""
    capa = package["capa"]
    summary = fields(tree.root.one("table", **{"class": "summary"}))
    assert summary == [
        ("export_version", "1"), ("exported_at", package["exported_at"]), ("capa_id", capa["id"]),
        ("state", capa["state"]), ("risk_class", capa["risk_class"]), ("qam_id", capa["qam_id"]),
        ("owner_id", capa["owner_id"]), ("event_ids", shown(capa["event_ids"])),
        ("section_authors", shown(capa["section_authors"])), ("closure_rework", shown(capa["closure_rework"])),
        ("trail_head_seq", shown(package["trail_head"]["seq"])), ("trail_head_hash", package["trail_head"]["hash"]),
    ]
    people = tree.root.one("table", **{"class": "people"}).direct("tr", **{"class": "person"})
    assert [(row.attrs["data-person"], fields(row)) for row in people] == [
        (p["id"], [("id", p["id"]), ("name", p["name"]), ("roles", ", ".join(p["roles"]))]) for p in package["people"]]
    events = tree.root.all("section", **{"class": "event"})
    detail_keys = ("schema_version", "source", "received_on", "product", "lot", "description")
    assert [(b.attrs["data-event"], b.direct("h2")[0].text(), fields(b)) for b in events] == [
        (e["id"], f"Quality event {e['id']}",
         [(k, shown(e[k])) for k in ("id", "state", "risk_class", "capa_id")]
         + [(k, shown(e["details"][k])) for k in detail_keys]) for e in package["events"]]
    blocks = tree.root.all("section", **{"class": "capa-section"})
    assert [b.attrs["data-section"] for b in blocks] == [item["section"] for item in package["sections"]]
    for block, item in zip(blocks, package["sections"]):
        revisions = block.direct("section", **{"class": "revision"})
        want = sorted(item["revisions"], key=lambda r: r["number"], reverse=True)
        assert len(revisions) == len(want)
        for node, revision in zip(revisions, want):
            assert node.attrs["data-revision"] == str(revision["number"])
            assert node.attrs["data-current"] == ("true" if revision["current"] else "false")
            assert fields(node) == [("status", revision["status"]), ("supersedes", shown(revision["supersedes"])),
                                    ("author_id", shown(revision["author_id"]))]
            assert [dict(row) for row in signature_rows(node)] == [
                {k: shown(s[k]) for k in ("signer_id", "role", "meaning", "timestamp", "comment", "record_hash")}
                for s in revision["signatures"]]
            (content,) = node.direct("pre", **{"class": "content"})
            assert content.text() == json.dumps(revision["content"], ensure_ascii=False, sort_keys=True, indent=2)
    entries = tree.root.one("section", **{"class": "trail"}).direct("section", **{"class": "trail-entry"})
    order = ("seq", "timestamp", "actor_id", "actor_kind", "record_kind", "record_id", "action", "before_state",
             "after_state", "reason", "revisions_opened", "model_id", "prompt_version", "prompt_sha256",
             "prev_hash", "hash")
    assert len(entries) == len(package["trail"])
    for block, entry in zip(entries, package["trail"]):
        assert block.attrs["data-seq"] == str(entry["seq"])
        assert block.direct("h3")[0].text() == f"#{entry['seq']} {entry['action']}"
        assert fields(block) == [(k, shown(entry[k])) for k in order]
        assert [(p.attrs["data-key"], p.text()) for p in block.all("pre", **{"class": "param"})] == [
            (k, shown(v)) for k, v in entry["params"]]
        assert [dict(row) for row in signature_rows(block)] == [
            {k: shown(s[k]) for k in ("signer_id", "role", "meaning", "timestamp", "comment", "record_hash")}
            for s in entry["signatures"]]


@pytest.fixture(scope="module")
def plain_tree():
    machine, _, _ = build_history(PLAIN)
    machine.clock = lambda: EXPORTED_AT
    return parse(export_capa(machine, "CAPA-0001").html)


@pytest.mark.req("DATA-13", "ISO-4.2.5")
@settings(max_examples=150, derandomize=True, deadline=None,
          suppress_health_check=[HealthCheck.too_slow, HealthCheck.filter_too_much,
                                 HealthCheck.function_scoped_fixture])
@given(texts=TEXTS)
def test_random_text_in_every_field_is_shown_as_text(plain_tree, texts):
    machine, _, _ = build_history(texts)
    machine.clock = lambda: EXPORTED_AT
    result = export_capa(machine, "CAPA-0001")
    package = expected_package(machine, "CAPA-0001")
    assert json.loads(result.json_text) == package
    tree = parse(result.html)  # allowed tags and attributes only, no comment, every element closed
    assert tree.tags == plain_tree.tags
    assert sorted(tree.attribute_names) == sorted(plain_tree.attribute_names)
    assert isinstance(tree.root, Node)
    _check_page_against_package(tree, package)
    # The drawn texts are really in the history (the generator reaches every place).
    assert package["events"][0]["id"] == texts["event_id"]
    assert package["events"][0]["details"]["description"] == texts["description"]
    assert {p["id"]: p["name"] for p in package["people"]}[texts["user_id"]] == texts["user_name"]
    assert package["capa"]["section_authors"] == {"investigation": texts["user_id"]}


@pytest.mark.req("DATA-13")
def test_the_generator_reaches_every_special_character():
    # Health of the generator: the draws of the same settings, taken together, hold every
    # special character and every fragment.
    seen = set()

    @settings(max_examples=150, derandomize=True, deadline=None, database=None,
              suppress_health_check=[HealthCheck.filter_too_much])
    @given(texts=TEXTS)
    def collect(texts):
        joined = "".join(texts.values())
        seen.update(c for c in "<>&\"'\t\n" if c in joined)
        seen.update(f for f in FRAGMENTS if f in joined)

    collect()
    assert set("<>&\"'\t\n") | set(FRAGMENTS) <= seen, sorted(set("<>&\"'\t\n") | set(FRAGMENTS) - seen)
