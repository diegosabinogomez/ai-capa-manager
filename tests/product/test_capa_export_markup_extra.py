"""Regression tests for valid CAPA export markup."""

from __future__ import annotations

import json
from html.parser import HTMLParser

import pytest

from capa.export import HTML_STYLE, export_capa
from tests.product.test_capa_export_package import EXPORTED_AT, build_history


class PeopleTableParser(HTMLParser):
    """Record direct People cells while rejecting nested table rows."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, dict[str, str | None]]] = []
        self.tr_depth = 0
        self.maximum_tr_depth = 0
        self.people: list[dict[str, object]] = []
        self.cell: dict[str, object] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "tr":
            self.tr_depth += 1
            self.maximum_tr_depth = max(self.maximum_tr_depth, self.tr_depth)
        if tag == "tr" and attributes.get("class") == "person":
            self.people.append({"id": attributes["data-person"], "cells": []})
        elif tag == "td" and self.stack and self.stack[-1][0] == "tr" and self.stack[-1][1].get("class") == "person":
            self.cell = {"field": attributes.get("data-field"), "text": []}
        self.stack.append((tag, attributes))

    def handle_data(self, data: str) -> None:
        if self.cell is not None:
            text = self.cell["text"]
            assert isinstance(text, list)
            text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "td" and self.cell is not None:
            text = self.cell["text"]
            assert isinstance(text, list)
            assert self.people
            cells = self.people[-1]["cells"]
            assert isinstance(cells, list)
            cells.append((self.cell["field"], "".join(text)))
            self.cell = None
        if tag == "tr":
            self.tr_depth -= 1
        self.stack.pop()


@pytest.mark.req("DATA-13", "ISO-4.2.5")
def test_people_rows_have_direct_cells_without_nested_rows():
    machine, _, _ = build_history()
    machine.clock = lambda: EXPORTED_AT
    result = export_capa(machine, "CAPA-0001")
    parser = PeopleTableParser()
    parser.feed(result.html)
    parser.close()

    package = json.loads(result.json_text)
    assert parser.maximum_tr_depth == 1
    assert parser.people == [
        {"id": person["id"], "cells": [
            ("id", person["id"]),
            ("name", person["name"]),
            ("roles", ", ".join(person["roles"])),
        ]}
        for person in package["people"]
    ]


@pytest.mark.req("DATA-13", "ISO-4.2.5")
def test_html_style_is_plain_css_with_all_five_rules():
    rules = {
        "body": "font-family: sans-serif; margin: 2rem;",
        "table": "border-collapse: collapse; margin: 1rem 0; width: 100%;",
        "th, td": "border: 1px solid #999; padding: 0.35rem; text-align: left; vertical-align: top;",
        "pre": "white-space: pre-wrap;",
        ".notice": "font-style: italic;",
    }

    assert not any(character in HTML_STYLE for character in "\"'\\")
    assert "url(" not in HTML_STYLE.lower()
    assert "@import" not in HTML_STYLE.lower()
    for selector, declarations in rules.items():
        assert f"{selector} {{ {declarations} }}" in HTML_STYLE
