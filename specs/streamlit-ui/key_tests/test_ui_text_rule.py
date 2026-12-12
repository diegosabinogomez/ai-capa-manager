"""Key tests: the UI shows stored text as text, never as markup (DATA-13 (b); streamlit-ui spec, Change step 6).

Two checks: the source of every ui/ module, call by call (the text rule), and the running app
(streamlit.testing.v1.AppTest) with hostile text in an event and a section.
"""

from __future__ import annotations

import ast
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from capa.model import RiskClass
from ui.workflow import fire_signed, receive, save_draft

REPO = Path(__file__).resolve().parents[2]
UI = REPO / "ui"
APP = UI / "app.py"

# Calls whose data is shown as plain text: any argument, except the literal-only keywords.
PLAIN_DATA = {"text", "code", "json", "dataframe", "data_editor"}
# Input widgets: the label (first positional or label=) and help / placeholder are literal; value,
# options, format_func, data, key, file_name and the rest are free.
WIDGETS = {"text_input", "text_area", "selectbox", "number_input", "checkbox", "button", "form_submit_button",
           "download_button", "toggle", "date_input", "time_input", "slider", "file_uploader", "color_picker",
           "chat_input", "camera_input", "TextColumn", "SelectboxColumn", "NumberColumn", "CheckboxColumn",
           "DateColumn", "Column", "ListColumn"}
# Everything else that renders: every argument a literal (keyword `key` and callbacks excepted).
LITERAL_ONLY = {"markdown", "write", "title", "header", "subheader", "caption", "info", "warning", "error",
                "success", "toast", "table", "expander", "tabs", "metric", "radio", "multiselect", "select_slider",
                "form", "popover", "status", "exception", "latex", "badge", "write_stream", "help", "divider",
                "columns", "container", "empty", "set_page_config", "spinner", "link_button", "page_link", "pills",
                "segmented_control", "chat_message", "dialog", "feedback", "image", "audio", "video", "pyplot",
                "plotly_chart", "altair_chart", "vega_lite_chart", "line_chart", "bar_chart", "area_chart",
                "scatter_chart", "map", "graphviz_chart", "bokeh_chart", "pdf", "progress", "navigation", "Page"}
# Streamlit calls that render nothing.
NEUTRAL = {"rerun", "stop", "cache_data", "cache_resource", "fragment", "clear"}
# Streamlit names that may be read without being called (namespaces).
NAMESPACES = {"sidebar", "session_state", "column_config"}
ALLOWED_IMPORTS = {"__future__", "streamlit", "capa", "ui", "json", "os", "re", "math", "hashlib", "dataclasses",
                   "collections", "pathlib", "datetime", "types", "typing", "copy", "enum", "functools", "itertools"}
BANNED_NAMES = {"getattr", "__import__", "importlib", "eval", "exec", "compile", "globals", "vars"}
LITERAL_KEYWORDS = {"label", "help", "placeholder"}
FREE_KEYWORDS = {"key", "on_click", "on_change", "args", "kwargs", "use_container_width", "width", "border",
                 "expanded", "type", "disabled", "icon", "gap", "vertical_alignment", "anchor", "divider", "clear_on_submit",
                 "enter_to_submit", "height", "hide_index"}
BANNED_ATTRIBUTES = {"html", "components"}
HOSTILE = {
    "description": "HOSTILE-D <b>bold</b> **star** <script>alert(1)</script> [x](javascript:alert(1))",
    "product": "HOSTILE-P _under_ <i>tilt</i>",
    "statement": "HOSTILE-S <img src=x onerror=alert(1)> # heading `tick`",
    "rationale": "HOSTILE-R <a href='https://example.invalid'>link</a>",
}


def literal(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, (ast.Tuple, ast.List)):
        return all(literal(item) for item in node.elts)
    if isinstance(node, ast.UnaryOp) and isinstance(node.operand, ast.Constant):
        return True
    return False


def chain_root(node: ast.AST) -> str | None:
    while isinstance(node, ast.Attribute):
        node = node.value
    return node.id if isinstance(node, ast.Name) else None


def modules() -> list[Path]:
    return sorted(UI.glob("*.py"))


def trees() -> list[tuple[Path, ast.Module]]:
    return [(path, ast.parse(path.read_text(encoding="utf-8"), str(path))) for path in modules()]


def violations(tree: ast.Module) -> list[str]:
    found = []
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            found.append(f"line {node.lineno}: {node.id}")
        if isinstance(node, ast.Attribute) and chain_root(node) == "st":
            # An st name is either called (then it must be listed), or a namespace (sidebar,
            # session_state, column_config). Anything else (an alias, a value passed around) is refused.
            parent = parents.get(node)
            if isinstance(parent, ast.Call) and parent.func is node:
                if node.attr not in PLAIN_DATA | WIDGETS | LITERAL_ONLY | NEUTRAL:
                    found.append(f"line {node.lineno}: unlisted st...{node.attr}")
            elif node.attr not in NAMESPACES:
                found.append(f"line {node.lineno}: st...{node.attr} not called")
        if isinstance(node, ast.keyword) and node.arg == "unsafe_allow_html":
            found.append(f"line {node.value.lineno}: unsafe_allow_html")
        if isinstance(node, ast.Attribute) and node.attr in BANNED_ATTRIBUTES and chain_root(node) == "st":
            found.append(f"line {node.lineno}: st...{node.attr}")
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        name = node.func.attr
        where = f"line {node.lineno}: {name}"
        if name in PLAIN_DATA:
            bad = [k.arg for k in node.keywords if k.arg in LITERAL_KEYWORDS and not literal(k.value)]
            found.extend(f"{where} keyword {b}" for b in bad)
        elif name in WIDGETS:
            if node.args and not literal(node.args[0]):
                found.append(f"{where} label")
            bad = [k.arg for k in node.keywords if k.arg in LITERAL_KEYWORDS and not literal(k.value)]
            found.extend(f"{where} keyword {b}" for b in bad)
        elif name in LITERAL_ONLY:
            if any(not literal(arg) for arg in node.args):
                found.append(f"{where} argument")
            bad = [k.arg for k in node.keywords if k.arg not in FREE_KEYWORDS and not literal(k.value)]
            found.extend(f"{where} keyword {b}" for b in bad)
    return found


@pytest.mark.req("DATA-13")
def test_every_ui_module_follows_the_text_rule():
    assert APP in modules() and len(modules()) >= 5
    problems = {str(path.relative_to(REPO)): violations(tree) for path, tree in trees()}
    assert {path: found for path, found in problems.items() if found} == {}


@pytest.mark.req("DATA-13", "CA-a")
def test_no_ui_module_reaches_a_backend_or_raw_html():
    for path, tree in trees():
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            if isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module)
                imported.update(f"{node.module}.{alias.name}" for alias in node.names)
        assert {m.split(".")[0] for m in imported} <= ALLOWED_IMPORTS, (path, imported)
        assert not {m for m in imported if m.split(".")[0] in {"backends", "anthropic"}}, path
        assert not {m for m in imported if m.startswith("streamlit.components")}, path
        if path.name != "app.py":
            assert not {m for m in imported if m.split(".")[0] == "streamlit"}, path


@pytest.mark.req("DATA-13")
def test_the_rule_check_catches_markup_from_stored_text():
    # The checker itself: each of these must be refused, the safe forms accepted.
    refused = [
        "st.markdown(event.description)", "st.write(record)", "st.caption(f'Product {p}')",
        "st.error(error.detail)", "st.markdown('x', unsafe_allow_html=True)", "st.html('<b>x</b>')",
        "col.write(text)", "st.sidebar.info(story.notice)", "st.button(story.title)",
        "st.selectbox(label_text, options)", "st.radio('Pick', story_titles)", "st.expander(record.id)",
        "st.text_input('Lot', help=story.notice)", "st.table(rows)", "st.title('A' + name)",
        "st.components.v1.html(x)", "st.sidebar.html(x)",
        "render = st.markdown\nrender(story.notice)", "getattr(st, 'markdown')(text)", "st.progress(1, text=t)",
        "st.file_uploader(label_text)", "st.unknown_renderer(x)", "w = st.write", "__import__('backends')",
        "st.column_config.TextColumn(field_label)",
    ]
    accepted = [
        "st.text(event.description)", "st.code(error.detail)", "st.json(content)", "st.dataframe(rows)",
        "st.data_editor(rows, key='t')", "st.download_button('Download HTML', data=page, file_name=name)",
        "st.selectbox('Record', ids, key='record', format_func=label)", "st.text_input('Lot', value=lot)",
        "st.markdown('**Demo**')", "st.radio('Kind', ('a', 'b'), key='k')", "st.columns(2)",
        "st.button('Save draft', key=f'save-{section}')", "st.expander('Signatures', expanded=flag)",
        "st.download_button('Download HTML', data=exported.html, file_name=name)",
        "st.session_state['user'] = 'U01'", "st.column_config.TextColumn('Owner', help='Who acts')", "st.rerun()",
        "with st.sidebar:\n    st.text(notice)",
    ]
    for source in refused:
        assert violations(ast.parse(source)), source
    for source in accepted:
        assert not violations(ast.parse(source)), source


class Counter:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now


MARKUP_ELEMENTS = ("markdown", "title", "header", "subheader", "caption", "info", "warning", "error", "success",
                   "toast", "latex", "exception")
LABELLED = ("selectbox", "text_input", "text_area", "button", "radio", "checkbox", "number_input", "multiselect",
            "date_input", "toggle", "expander", "tabs", "download_button")


def rendered_markup(at: AppTest) -> list[str]:
    texts = []
    for kind in MARKUP_ELEMENTS:
        for element in at.get(kind):
            texts.append(str(getattr(element, "value", "")) + " " + str(element.proto))
    for kind in LABELLED:
        for element in at.get(kind):
            texts.append(str(getattr(element, "label", "")))
            if kind == "radio":
                texts.extend(str(option) for option in element.options)
    for element in at.get("table"):
        texts.append(str(element.proto))
    return texts


def shown_as_text(at: AppTest) -> str:
    parts = []
    for kind in ("text", "code", "json"):
        for element in at.get(kind):
            parts.append(str(element.proto))
    for kind in ("text_input", "text_area"):
        for element in at.get(kind):
            parts.append(str(element.value))
    for element in at.get("arrow_data_frame"):
        parts.append(str(element.proto))
    return "\n".join(parts)


@pytest.fixture
def hostile_store(tmp_path, monkeypatch):
    clock = Counter()
    db = tmp_path / "ui.sqlite3"
    details = {"schema_version": "1", "source": "complaint", "received_on": "2026-11-30",
               "product": HOSTILE["product"], "lot": None, "description": HOSTILE["description"]}
    event = receive(db, clock, "U01", details)
    opened = fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"],
                         {"risk_class": RiskClass.MEDIUM, "rationale": HOSTILE["rationale"], "owner_id": "U02"})
    save_draft(db, clock, opened.capa_id, "U02",
               {"statement": HOSTILE["statement"], "severity": 3, "occurrence": 2, "risk_change_reason": None}, "draft")
    monkeypatch.setenv("CAPA_UI_DB", str(db))
    return event.id, opened.capa_id


@pytest.mark.req("DATA-13")
def test_hostile_stored_text_never_reaches_markup_in_the_running_app(hostile_store):
    event_id, capa_id = hostile_store
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.run()
    assert not at.exception
    seen = []
    for page, record in (("Records", None), ("New event", None), ("Record", event_id), ("Record", capa_id)):
        at.selectbox(key="page").set_value(page).run()
        if record is not None:
            at.selectbox(key="record").set_value(record).run()
        assert not at.exception, (page, record)
        markup = rendered_markup(at)
        assert not [text for text in markup if "HOSTILE-" in text], (page, record)
        for user in ("U02", "U01"):
            at.selectbox(key="user").set_value(user).run()
            assert not at.exception
            assert not [text for text in rendered_markup(at) if "HOSTILE-" in text], (page, record, user)
            seen.append(shown_as_text(at))
    everything = "\n".join(seen)
    for value in (HOSTILE["description"], HOSTILE["statement"]):
        assert value.split(" ")[0] in everything
