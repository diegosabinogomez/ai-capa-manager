"""Key test: stored hostile text never reaches markup in the screens the ui-screen-fixes spec adds (the action
chooser and the section navigator). The text rule itself is test_ui_text_rule.py (spec 3b-1), unchanged."""

from __future__ import annotations

import pytest
from streamlit.testing.v1 import AppTest

from capa.model import Section
from tests.product.test_ui_text_rule import APP, HOSTILE, hostile_store, rendered_markup, shown_as_text  # noqa: F401


@pytest.mark.req("DATA-13")
def test_hostile_text_never_reaches_markup_in_chosen_actions_or_viewed_sections(hostile_store):  # noqa: F811 (pytest fixture)
    event_id, capa_id = hostile_store
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.run()
    at.selectbox(key="page").set_value("Record").run()
    at.selectbox(key="record").set_value(event_id).run()
    assert not at.exception
    assert not [text for text in rendered_markup(at) if "HOSTILE-" in text]
    at.selectbox(key="record").set_value(capa_id).run()
    chosen = 0
    for user in ("U01", "U02", "U03"):
        at.selectbox(key="user").set_value(user).run()
        assert not at.exception
        assert not [text for text in rendered_markup(at) if "HOSTILE-" in text], user
        chooser = [element for element in at.get("selectbox") if element.key == f"action-{capa_id}-PROBLEM_RISK"]
        for option in (chooser[0].options[1:] if chooser else []):
            at.selectbox(key=f"action-{capa_id}-PROBLEM_RISK").select(option).run()
            assert not at.exception, (user, option)
            assert not [text for text in rendered_markup(at) if "HOSTILE-" in text], (user, option)
            chosen += 1
    assert chosen == 2  # U01 approves or returns the hostile CAPA's problem section
    at.selectbox(key="user").set_value("U02").run()
    for section in (Section.CONTAINMENT, Section.INVESTIGATION, None):
        at.sidebar.selectbox(key=f"view-{capa_id}").set_value(section).run()
        assert not at.exception, section
        assert not [text for text in rendered_markup(at) if "HOSTILE-" in text], section
    assert HOSTILE["statement"].split(" ")[0] in shown_as_text(at)
