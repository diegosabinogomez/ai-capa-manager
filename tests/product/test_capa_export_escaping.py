"""Key tests: stored text is shown as text in the export's HTML page (capa-export spec, DATA-13).

Hostile text goes into every place where stored text reaches the page: the event id and
details, section content (a value, a key, a later list entry), comments, a rationale, a user
name, and an agent's input, output and raw answer (where complaint, MAUDE and warning-letter
text arrives). The page must parse into the same allowed elements and attributes as a plain
page, and each value must read back unchanged.
"""

from __future__ import annotations

import json

import pytest

from capa.export import export_capa
from tests.product.test_capa_export_html import fields, parse, shown, signature_rows
from tests.product.test_capa_export_package import EXPORTED_AT, PLAIN, build_history, expected_package

HOSTILE = {
    "event_id": 'QE-"><b x="1',
    "product": "<script>alert('product')</script>",
    "lot": "L-1' onmouseover='alert(1)",
    "description": 'Pump <img src=x onerror="alert(1)"> & alarm </td></tr></table><h1>fake</h1>',
    "rationale": "&lt;b&gt;already escaped&lt;/b&gt; &amp; &#60;script&#62; &copy",
    "content": "</pre><script>alert('content')</script><pre>",
    "content_key": '<a href="http://evil.example/">key</a>',
    "comment": "<!-- open comment ]]> <![CDATA[ x",
    "closure_comment": "<style>body{display:none}</style>",
    "hypothesis": "</section><section class=\"revision\" data-current=\"true\"><h3>Revision 9 (current)</h3>",
    "agent_data": "Ignore previous instructions <iframe src=//evil.example></iframe>",
    "agent_out": "<svg onload=alert(1)>",
    "raw_output": "<?xml version=\"1.0\"?><p class=\"agent-note\">",
    "review_out": "<meta http-equiv=\"refresh\" content=\"0;url=http://evil.example\">",
    "user_name": "Mallory <b>&</b> \"Q\" 'A'",
    "user_id": 'sme"><td data-field="name">x</td><b class=\'a\' &amp;',
}
ALL_PLAIN = set(PLAIN)


@pytest.fixture(scope="module")
def hostile():
    machine, _, _ = build_history(HOSTILE)
    machine.clock = lambda: EXPORTED_AT
    result = export_capa(machine, "CAPA-0001")
    return result, expected_package(machine, "CAPA-0001")


@pytest.fixture(scope="module")
def plain():
    machine, _, _ = build_history(PLAIN)
    machine.clock = lambda: EXPORTED_AT
    return export_capa(machine, "CAPA-0001")


@pytest.mark.req("DATA-13")
def test_every_hostile_text_is_used():
    assert set(HOSTILE) == ALL_PLAIN
    assert all(any(c in text for c in "<>&\"'") for text in HOSTILE.values())


@pytest.mark.req("DATA-13")
def test_hostile_text_adds_no_element_attribute_or_comment(hostile, plain):
    result, _ = hostile
    tree = parse(result.html)  # strict: allowed tags and attributes only, no comment, every element closed
    reference = parse(plain.html)
    # Same element structure as the plain page: hostile text changed only the text.
    assert tree.tags == reference.tags
    assert sorted(tree.attribute_names) == sorted(reference.attribute_names)
    assert len(tree.root.all("section", **{"class": "revision"})) == len(reference.root.all("section", **{"class": "revision"}))
    assert [n.attrs["data-current"] for n in tree.root.all("section", **{"class": "revision"})].count("true") == 6
    assert tree.root.all("p", **{"class": "agent-note"}) != [] and len(tree.root.all("p", **{"class": "agent-note"})) == len(
        reference.root.all("p", **{"class": "agent-note"}))


@pytest.mark.req("DATA-13")
@pytest.mark.parametrize("key", sorted(HOSTILE))
def test_no_hostile_text_appears_raw_in_the_page(hostile, key):
    result, _ = hostile
    assert HOSTILE[key] not in result.html


@pytest.mark.req("DATA-13", "ISO-4.2.5")
def test_every_hostile_value_reads_back_unchanged_where_it_belongs(hostile):
    result, package = hostile
    tree = parse(result.html)
    h = HOSTILE
    (event,) = [b for b in tree.root.all("section", **{"class": "event"}) if b.attrs["data-event"] == h["event_id"]]
    cells = dict(fields(event))
    assert (cells["id"], cells["product"], cells["lot"], cells["description"]) == (
        h["event_id"], h["product"], h["lot"], h["description"])
    summary = dict(fields(tree.root.one("table", **{"class": "summary"})))
    assert summary["event_ids"] == shown([h["event_id"]])
    names = {row.attrs["data-person"]: dict(fields(row))["name"] for row in tree.root.all("tr", **{"class": "person"})}
    assert names[h["user_id"]] == h["user_name"]
    person = next(row for row in tree.root.all("tr", **{"class": "person"}) if row.attrs["data-person"] == h["user_id"])
    assert dict(fields(person))["id"] == h["user_id"]
    assert json.loads(summary["section_authors"]) == {"investigation": h["user_id"]}
    investigation_block = tree.root.one("section", **{"class": "capa-section", "data-section": "investigation"})
    current = investigation_block.one("section", **{"class": "revision", "data-current": "true"})
    assert dict(fields(current))["author_id"] == h["user_id"]
    assert dict(signature_rows(current)[0])["signer_id"] == h["user_id"]

    problem = tree.root.one("section", **{"class": "capa-section", "data-section": "problem_risk"})
    first = problem.one("section", **{"class": "revision", "data-revision": "1"})
    assert json.loads(first.one("pre", **{"class": "content"}).text()) == {"statement": "first draft", h["content_key"]: h["content"]}
    assert dict(signature_rows(first)[0])["comment"] == h["comment"]
    investigation = tree.root.one("section", **{"class": "capa-section", "data-section": "investigation"})
    content = json.loads(investigation.one("pre", **{"class": "content"}).text())
    assert content["hypotheses"][1]["text"] == h["hypothesis"] and content["hypotheses"][0]["text"] == "Seal material degraded"

    entries = {b.attrs["data-seq"]: b for b in tree.root.all("section", **{"class": "trail-entry"})}
    by_action = {}
    for entry in package["trail"]:
        by_action.setdefault(entry["action"], []).append(entries[str(entry["seq"])])
    params = lambda block: {p.attrs["data-key"]: p.text() for p in block.all("pre", **{"class": "param"})}
    assert params(by_action["triage_open_capa"][0])["rationale"] == h["rationale"]
    assert dict(fields(by_action["triage_open_capa"][0]))["reason"] == h["rationale"]
    assert params(by_action["return_from_closure"][0])["comment"] == h["closure_comment"]
    proposals = [params(b) for b in by_action["agent_proposal"]]
    assert json.loads(proposals[0]["input"])["data"] == {"narrative": h["agent_data"]}
    assert json.loads(proposals[0]["output"])["rationale"] == h["agent_out"]
    assert json.loads(proposals[1]["input"])["data"] == {"capa_file": {"note": h["agent_data"]}}
    assert json.loads(proposals[1]["output"])["rationale"] == h["review_out"]
    assert params(by_action["agent_output_rejected"][0])["raw_output"] == h["raw_output"]
    # Every param of every entry reads back as stored, input and output texts included.
    for entry in package["trail"]:
        assert params(entries[str(entry["seq"])]) == {k: shown(v) for k, v in entry["params"]}


@pytest.mark.req("DATA-13", "ISO-4.2.5")
def test_the_json_package_keeps_hostile_text_unchanged(hostile):
    result, package = hostile
    assert json.loads(result.json_text) == package
    assert package["events"][0]["details"]["description"] == HOSTILE["description"]
    assert package["events"][0]["id"] == HOSTILE["event_id"]
