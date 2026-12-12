"""Offline Streamlit demonstration for the CAPA state machine."""

from __future__ import annotations

import hashlib
import json

import streamlit as st

from capa.demo_users import DEMO_USERS
from capa.export import export_capa
from capa.model import CapaRecord, RevisionStatus, RiskClass, Section
from capa.state_machine import TRANSITIONS
from capa.triage import counted_severity, risk_class_v2
from capa.triage_decision import SCORE_VALUES
from ui.forms import FIELDS, FormError, check_content, content_to_form, empty_content, form_to_content
from ui.labels import ACTION_NAMES, PARAM_NAMES, SECTION_NAMES, STATE_NAMES, TRANSITION_NAMES, answer_report, field_label, plain_value, refusal_words
from ui.stories import load_stories, story_for
from ui.workflow import UiError, available_transitions, db_path, fire_signed, load, receive, save_draft, signature_slots, utc_now, waiting_for, who_may_act
from ui import live_calls


def _user_label(user_id: str) -> str:
    user = DEMO_USERS[user_id]
    return f"{user.id} — {user.name} ({', '.join(sorted(role.value for role in user.roles))})"


def _refused(error: UiError | FormError) -> None:
    st.error("Refused")
    st.text(refusal_words(error.code, error.detail))
    st.code(f"{error.code} {error.detail}")


def _show_flash() -> None:
    if "flash" not in st.session_state:
        return
    flash = st.session_state["flash"]
    del st.session_state["flash"]
    kind, detail = flash
    if kind == "draft":
        st.success("Draft saved.")
    elif kind == "action":
        st.success("Signed and recorded.")
    else:
        st.success("Event received.")
    st.text(detail)


def _details(record) -> None:
    st.subheader("Details")
    st.json(json.loads(record.details))


def _form_value(kind, value, key: str):
    if isinstance(kind, str):
        if kind in {"text", "ntext", "texts"}:
            return st.text_area("Value", value=value, key=key, label_visibility="collapsed")
        if kind == "date":
            return st.text_input("Value", value=value, key=key, label_visibility="collapsed")
        if kind == "int15":
            values = (None, 1, 2, 3, 4, 5)
            return st.selectbox("Value", values, index=values.index(value), key=key, label_visibility="collapsed", format_func=lambda item: "—" if item is None else str(item))
        if kind == "yesno":
            values = (None, True, False)
            return st.selectbox("Value", values, index=values.index(value), key=key, label_visibility="collapsed", format_func=lambda item: "—" if item is None else str(item))
        if kind == "person":
            values = (None,) + tuple(DEMO_USERS)
            return st.selectbox("Value", values, index=values.index(value), key=key, label_visibility="collapsed", format_func=lambda item: "—" if item is None else _user_label(item))
    if kind[0] == "choice":
        values = (None,) + tuple(kind[1])
        return st.selectbox("Value", values, index=values.index(value), key=key, label_visibility="collapsed", format_func=lambda item: "—" if item is None else item)
    raise AssertionError("leaf widget expected")


def _column_fields(fields):
    columns = []
    for name, kind in fields.items():
        if isinstance(kind, tuple) and kind[0] == "object":
            columns.extend((f"{name}.{child}", child_kind) for child, child_kind in kind[1].items())
        else:
            columns.append((name, kind))
    return columns


def _columns(fields):
    return [name for name, _ in _column_fields(fields)]


def _empty_cell(kind):
    return "" if isinstance(kind, str) and kind in {"text", "ntext", "date", "texts"} else None


def _column_config(fields):
    config = {}
    for name, kind in _column_fields(fields):
        if kind == "yesno":
            config[name] = st.column_config.CheckboxColumn()
        elif kind == "int15":
            config[name] = st.column_config.NumberColumn(min_value=1, max_value=5, step=1)
        elif isinstance(kind, tuple) and kind[0] == "choice":
            config[name] = st.column_config.SelectboxColumn(options=kind[1])
        elif kind == "person":
            config[name] = st.column_config.SelectboxColumn(options=tuple(DEMO_USERS))
    return config


def _table_data(fields, rows):
    columns = _column_fields(fields)
    if not rows:
        rows = [{name: _empty_cell(kind) for name, kind in columns}]
    return {name: [row.get(name) for row in rows] for name, _ in columns}


def _table_rows(value, fields):
    if not isinstance(value, dict):
        return value
    columns = _columns(fields)
    count = len(next(iter(value.values()), []))
    rows = [{column: value[column][number] for column in columns} for number in range(count)]
    return [row for row in rows if any(item not in (None, "", []) for item in row.values())]


def _section_form(machine, capa: CapaRecord, user_id: str, story) -> None:
    section = next((item for item in Section if item.state == capa.state), None)
    if section is None or user_id != dict(capa.section_authors).get(section, capa.owner_id):
        return
    current = max((item for item in capa.revisions if item.section == section), key=lambda item: item.number)
    content = json.loads(current.content)
    copied_from = None
    starting_content = content
    if content == {}:
        copied_from = max(
            (item for item in capa.revisions
             if item.section == section and item.number < current.number
             and item.status in {RevisionStatus.SIGNED, RevisionStatus.RETURNED}),
            key=lambda item: item.number,
            default=None,
        )
        if copied_from is not None:
            starting_content = json.loads(copied_from.content)
    stored_form = content_to_form(section, empty_content(section) if starting_content == {} else starting_content)
    triage = machine.triage_scores.get(capa.event_ids[0])
    if section is Section.PROBLEM_RISK and triage is not None and triage.rules == "0.14":
        if starting_content.get("severity") is None:
            stored_form["severity"] = triage.counted_severity
        if starting_content.get("occurrence") is None:
            stored_form["occurrence"] = triage.occurrence
    stored_digest = hashlib.sha256(current.content.encode("utf-8")).hexdigest()[:12]
    form_key = f"{capa.id}-{section.value}-{current.number}-{stored_digest}"
    draft_key = f"draft-content-{form_key}"
    st.subheader("Current section")
    if section is Section.PROBLEM_RISK and triage is not None and triage.rules == "0.14":
        st.text(f"From the signed triage: S {triage.counted_severity}, O {triage.occurrence}. Change them only with a reason.")
    if story is not None and section in story.drafts and st.button("Use the prepared draft", key=f"draft-{form_key}"):
        st.session_state[draft_key] = content_to_form(section, story.drafts[section])
    form = st.session_state[draft_key] if draft_key in st.session_state else stored_form
    if copied_from is not None and draft_key not in st.session_state:
        st.text(f"Filled in from revision {copied_from.number} ({copied_from.status.value}). Not saved until you press Save draft.")
    active_digest = hashlib.sha256(json.dumps(form, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    values = {}
    for name, kind in FIELDS[section.value].items():
        if isinstance(kind, tuple) and kind[0] == "table":
            st.text(field_label(name))
            values[name] = _table_rows(st.data_editor(
                _table_data(kind[1], form[name]), key=f"field-{form_key}-{active_digest}-{name}", num_rows="dynamic",
                column_order=_columns(kind[1]), column_config=_column_config(kind[1]),
            ), kind[1])
        elif isinstance(kind, tuple) and kind[0] == "object":
            for child, child_kind in kind[1].items():
                field = f"{name}.{child}"
                st.text(field_label(field))
                values[field] = _form_value(child_kind, form[field], f"field-{form_key}-{active_digest}-{field}")
        else:
            st.text(field_label(name))
            values[name] = _form_value(kind, form[name], f"field-{form_key}-{active_digest}-{name}")
    reason = st.text_input("Reason", value="", key=f"reason-{form_key}-{active_digest}")
    if st.button("Save draft", key=f"save-{form_key}"):
        if not reason.strip():
            _refused(UiError("missing_input", "reason"))
            return
        try:
            saved = form_to_content(section, values)
            check_content(section, saved, set(DEMO_USERS))
            result = save_draft(db_path(), utc_now, capa.id, user_id, saved, reason)
            revision = max((item for item in result.revisions if item.section == section), key=lambda item: item.number)
            st.session_state["flash"] = ("draft", f"{capa.id}: {SECTION_NAMES[section]}, revision {revision.number}")
            st.rerun()
        except FormError as error:
            _refused(error)
        except UiError as error:
            _refused(error)


def _transition_params(transition: str):
    return next(spec.params for spec in TRANSITIONS if spec.name == transition)


def _transition_param(record, transition: str, name: str, machine):
    key = f"param-{record.id}-{transition}-{name}"
    st.text(PARAM_NAMES[name])
    if name == "risk_class":
        values = (None,) + tuple(RiskClass)
        return st.selectbox("Value", values, key=key, label_visibility="collapsed", format_func=lambda item: "—" if item is None else item.value)
    if name == "owner_id":
        values = (None,) + tuple(DEMO_USERS)
        return st.selectbox("Value", values, key=key, label_visibility="collapsed", format_func=lambda item: "—" if item is None else _user_label(item))
    if name == "duplicate_of":
        values = (None,) + tuple(machine.capas)
        return st.selectbox("Value", values, key=key, label_visibility="collapsed", format_func=lambda item: "—" if item is None else item)
    if name == "containment_needed":
        return st.selectbox("Value", (None, True, False), key=key, label_visibility="collapsed", format_func=lambda item: "—" if item is None else str(item))
    if name == "cause_basis":
        return st.selectbox("Value", (None, "root_cause", "probable_cause", "potential_cause"), key=key, label_visibility="collapsed", format_func=lambda item: "—" if item is None else item)
    if name == "trigger":
        return st.selectbox("Value", (None, "window_elapsed"), key=key, label_visibility="collapsed", format_func=lambda item: "—" if item is None else item)
    if name == "result":
        return st.selectbox("Value", (None, "fail", "inconclusive"), key=key, label_visibility="collapsed", format_func=lambda item: "—" if item is None else item)
    if name == "target_section":
        values = (None,) + tuple(Section)
        return st.selectbox("Value", values, key=key, label_visibility="collapsed", format_func=lambda item: "—" if item is None else SECTION_NAMES[item])
    if name in {"rationale", "reason", "comment"}:
        return st.text_input("Value", value="", key=key, label_visibility="collapsed")
    raise AssertionError("unknown transition parameter")


def _triage_params(record, transition: str, machine):
    prefix = f"param-{record.id}-{transition}"
    st.text(PARAM_NAMES["potential_severity"])
    potential = st.selectbox("Value", (None,) + SCORE_VALUES, key=f"{prefix}-potential_severity", label_visibility="collapsed", format_func=lambda item: "—" if item is None else item)
    if record.source in {"complaint", "maude_report"}:
        st.text(PARAM_NAMES["exposure"])
        st.text("released")
        exposure = "released"
    else:
        st.text(PARAM_NAMES["exposure"])
        exposure = st.selectbox("Value", (None, "released", "contained", "unclear"), key=f"{prefix}-exposure", label_visibility="collapsed", format_func=lambda item: "—" if item is None else item)
    st.text(PARAM_NAMES["occurrence"])
    occurrence = st.selectbox("Value", (None,) + SCORE_VALUES, key=f"{prefix}-occurrence", label_visibility="collapsed", format_func=lambda item: "—" if item is None else item)
    if record.source == "audit_finding":
        st.text(PARAM_NAMES["direct_process"])
        direct_process = st.selectbox("Value", (None, True, False), key=f"{prefix}-direct_process", label_visibility="collapsed", format_func=lambda item: "—" if item is None else str(item))
        st.text(PARAM_NAMES["repeat_finding"])
        repeat_finding = st.selectbox("Value", (None, True, False), key=f"{prefix}-repeat_finding", label_visibility="collapsed", format_func=lambda item: "—" if item is None else str(item))
    else:
        direct_process = False
        repeat_finding = False
    params = {
        "potential_severity": potential,
        "exposure": exposure,
        "occurrence": occurrence,
        "direct_process": direct_process,
        "repeat_finding": repeat_finding,
    }
    if not _missing_values(params):
        counted = counted_severity(int(potential), exposure)
        risk_class = risk_class_v2(counted, int(occurrence), direct_process, exposure == "contained" and int(potential) >= 4)
        st.text(f"Counted severity: {counted}; risk class: {risk_class.value} (from your scores)")
        params["risk_class"] = risk_class
    else:
        params["risk_class"] = None
    for name in _transition_params(transition):
        if name != "risk_class":
            params[name] = _transition_param(record, transition, name, machine)
    return params


def _submit_button(transition: str, key: str) -> bool:
    if transition in {"approve_problem_risk", "approve_containment", "approve_investigation", "approve_action_plan", "approve_implementation", "approve_effectiveness_pass"}:
        return st.button("Approve section", key=key)
    if transition in {"return_section", "return_from_closure"}:
        return st.button("Return with comment", key=key)
    if transition == "approve_closure":
        return st.button("Approve closure", key=key)
    if transition == "approve_effectiveness_fail":
        return st.button("Record as not effective", key=key)
    if transition == "start_effectiveness_review":
        return st.button("Start effectiveness review", key=key)
    if transition == "submit_for_closure_approval":
        return st.button("Submit for closure approval", key=key)
    if transition == "correction_verified":
        return st.button("Sign: correction verified", key=key)
    return st.button("Sign triage decision", key=key)


def _missing_values(params) -> tuple[str, ...]:
    return tuple(name for name, value in params.items() if value is None or isinstance(value, str) and not value.strip())


def _transition_controls(machine, record, user_id: str) -> None:
    available = available_transitions(machine, record.id, user_id)
    if not available:
        return
    st.subheader("Decide")
    action = st.selectbox("What do you want to do?", (None,) + available, key=f"action-{record.id}-{record.state.value}", format_func=lambda item: "— choose one —" if item is None else TRANSITION_NAMES[item])
    if action is None:
        return
    params = _triage_params(record, action, machine) if action.startswith("triage_") else {
        name: _transition_param(record, action, name, machine) for name in _transition_params(action)
    }
    slots = signature_slots(db_path(), utc_now, record.id, action, user_id, params)
    signers = []
    if slots:
        st.markdown("**Signatures needed**")
    for number, slot in enumerate(slots, start=1):
        if slot.signer_id is None:
            st.text(f"{number}. {slot.role.value} ({slot.meaning.value}): pick the signer")
            signer = st.selectbox("Signer", (None,) + tuple(DEMO_USERS), key=f"signer-{record.id}-{action}-{number - 1}", format_func=lambda item: "—" if item is None else _user_label(item))
            signers.append(signer)
            st.caption("Co-signature simulated in the demo: here the co-signer is picked from a list; in real use each person signs from their own screen.")
        else:
            st.text(f"{number}. {slot.role.value} ({slot.meaning.value}): {_user_label(slot.signer_id)}")
            signers.append(slot.signer_id)
    guards = next(spec.guards for spec in TRANSITIONS if spec.name == action)
    stubs = [guard for guard in guards if (machine.guards[guard].__doc__ or "").startswith("Placeholder")]
    if stubs:
        with st.expander("Checks not yet automated: check them by hand"):
            st.text(f"{len(stubs)} check(s) pending")
            for guard in stubs:
                st.text(guard)
    if _submit_button(action, f"submit-{record.id}-{action}"):
        missing = _missing_values(params)
        if action.startswith("triage_"):
            missing = tuple(name for name in missing if name != "risk_class")
        if missing:
            _refused(UiError("missing_input", ",".join(missing)))
            return
        if any(signer is None for signer in signers):
            _refused(UiError("missing_signer"))
            return
        try:
            result = fire_signed(db_path(), utc_now, record.id, action, user_id, signers, params, params.get("comment", ""))
            st.session_state["flash"] = ("action", f"{record.id}: {TRANSITION_NAMES[action]}. Now: {STATE_NAMES[result.state.value]}")
            st.rerun()
        except UiError as error:
            _refused(error)


def _answer(machine, record, stories) -> None:
    story = story_for(machine, record.id, stories)
    names = {"TRIAGE_REVIEW": "triage", "INVESTIGATION": "rca", "CLOSURE_REVIEW": "review"}
    name = names.get(record.state.value)
    if story is None or name not in story.answers:
        return
    answer = story.answers[name]
    st.subheader("Recorded agent answer")
    st.caption("Recorded answer to this story's prepared input. A proposal: a person decides (SOP-CAPA-001 §13.3).")
    st.text(f"{answer.agent} {answer.model_id} {answer.prompt_version} {answer.recorded_at}")
    for kind, block in answer_report(answer.output):
        if kind == "line":
            st.text(block)
        else:
            label, rows = block
            st.text(label)
            st.dataframe(rows)
    with st.expander("Full answer (JSON)"):
        st.json(dict(answer.output))


def _live_proposal_entry(machine, record):
    agent = next((name for name, state in live_calls.AGENT_STATES.items() if state == record.state.value), None)
    if agent is None or agent == "triage" and record.source == "trend_signal":
        return None
    return next((entry for entry in reversed(machine.trail.entries)
                 if entry.action == "agent_proposal" and entry.actor_id == agent
                 and entry.record_id == record.id and entry.before_state == record.state.value), None)


def _proposal_view(entry) -> None:
    params = dict(entry.params)
    st.caption("Agent proposal: a person decides (SOP-CAPA-001 §13.3).")
    st.text(f"{entry.actor_id} {entry.model_id} {entry.prompt_version} {entry.timestamp}")
    st.text(f"Asked at: {STATE_NAMES[entry.before_state]}")
    for kind, block in answer_report(json.loads(params["output"])):
        if kind == "line":
            st.text(block)
        else:
            label, rows = block
            st.text(label)
            st.dataframe(rows)
    with st.expander("What the agent received"):
        st.code(params["input"])


def _live_proposal(machine, record) -> None:
    agent = next((name for name, state in live_calls.AGENT_STATES.items() if state == record.state.value), None)
    if agent is None:
        return
    st.subheader("Live agent proposal")
    if agent == "triage" and record.source == "trend_signal":
        st.text("The triage agent does not assess trend signals.")
        return
    if isinstance(record, CapaRecord):
        opening = machine.events[record.event_ids[0]]
        if opening.source == "maude_report":
            st.text("This agent was not evaluated on CAPAs opened from a MAUDE report.")
        if agent == "review":
            st.text("The CAPA file sent to the agent has no complaint, MDR or NC record numbers: the system does not store them yet.")
    if not live_calls.key_present():
        st.text("Live agents not available: no API key")
    else:
        session_key = f"live-confirmation-{record.id}-{agent}"
        if agent == "triage":
            asked = st.button("Ask the triage agent", key=f"ask-{record.id}-{agent}")
        elif agent == "rca":
            asked = st.button("Ask the RCA agent", key=f"ask-{record.id}-{agent}")
        else:
            asked = st.button("Ask the review agent", key=f"ask-{record.id}-{agent}")
        if asked:
            try:
                st.session_state[session_key] = live_calls.prepare(machine, agent, record.id)
            except live_calls.LiveCallError as error:
                _refused(error)
        if session_key in st.session_state:
            confirmation = st.session_state[session_key]
            st.text(f"Input: {confirmation.input_chars} characters. Estimated cost of one call: about {live_calls.COST_ESTIMATE_USD[agent]} USD.")
            if agent == "rca":
                try:
                    count = len(live_calls.agent_inputs.draft_causes(machine, record.id))
                    if count > 10:
                        st.text(f"10 of {count} causes were sent to the agent")
                except live_calls.agent_inputs.AgentInputError:
                    pass
            if st.button("Confirm: make one real call", key=f"confirm-{record.id}-{agent}"):
                del st.session_state[session_key]
                try:
                    live_calls.call(db_path(), utc_now, confirmation)
                    st.rerun()
                except live_calls.LiveCallError as error:
                    _refused(error)
            if st.button("Cancel", key=f"cancel-{record.id}-{agent}"):
                del st.session_state[session_key]
                st.rerun()
    proposal = _live_proposal_entry(machine, record)
    if proposal is None:
        return
    _proposal_view(proposal)


def _earlier_proposals(machine, record) -> None:
    live = _live_proposal_entry(machine, record)
    proposals = [entry for entry in reversed(machine.trail.entries)
                 if entry.action == "agent_proposal" and entry.record_id == record.id and entry != live]
    if not proposals:
        return
    with st.expander("Earlier agent proposals", expanded=False):
        for entry in proposals:
            _proposal_view(entry)


def _section_status(capa: CapaRecord, section: Section) -> str:
    current = next((item for item in Section if item.state == capa.state), None)
    if section == current:
        return "now"
    revision = max((item for item in capa.revisions if item.section == section), key=lambda item: item.number)
    if revision.status.value == "signed":
        return "approved"
    if json.loads(revision.content) != {}:
        return "started"
    return "not reached"


def _section_label(capa: CapaRecord, section: Section | None) -> str:
    if section is None:
        return "Current step"
    return f"{list(Section).index(section) + 1} of 6 {SECTION_NAMES[section]} ({_section_status(capa, section)})"


def _view_section(capa: CapaRecord, section: Section) -> None:
    revision = max((item for item in capa.revisions if item.section == section), key=lambda item: item.number)
    st.subheader("Viewing a section (read only)")
    st.text(f"Revision {revision.number}: {revision.status.value}")
    st.text("Signers: " + "; ".join(signature.signer_id for signature in revision.signatures))
    content = json.loads(revision.content)
    st.dataframe([{"Field": field_label(name), "Value": plain_value(value)} for name, value in content.items()])


def _where_you_are(machine, record, user_id: str) -> None:
    st.subheader("Where you are")
    if isinstance(record, CapaRecord):
        st.text(f"{record.id} — CAPA, {record.risk_class.value} risk")
    else:
        st.text(f"{record.id} — quality event")
    st.text(STATE_NAMES[record.state.value])
    actions = who_may_act(machine, record.id)
    own = [ACTION_NAMES[action] for user, action in actions if user == user_id]
    if own:
        st.text(f"You may: {'; '.join(own)}")
    elif actions:
        waiting = "; ".join(f"{_user_label(user)}: {ACTION_NAMES[action]}" for user, action in actions)
        st.text(f"Nothing for you to do here. Waiting for: {waiting}")
    else:
        st.text("Nothing left to do on this record.")


def _record_view(machine, record_id: str, user_id: str, stories) -> None:
    record = machine.events.get(record_id) or machine.capas.get(record_id)
    if record is None:
        return
    _where_you_are(machine, record, user_id)
    if isinstance(record, CapaRecord):
        current = next((item for item in Section if item.state == record.state), None)
        view = st.sidebar.selectbox("Section to view", (None,) + tuple(Section), key=f"view-{record.id}", format_func=lambda item: _section_label(record, item))
        if view is not None and view != current:
            _view_section(record, view)
            return
        st.subheader("Record")
        st.json({"id": record.id, "state": record.state.value, "risk_class": record.risk_class.value})
    else:
        st.subheader("Record")
        st.json({"id": record.id, "state": record.state.value})
        _details(record)
        triage = machine.triage_scores.get(record.id)
        if triage is not None:
            if triage.rules == "0.13":
                st.text("Triaged under rev 0.13, no scores.")
            else:
                st.text(f"Triaged under rev 0.14: potential severity {triage.potential_severity}, exposure {triage.exposure}, counted severity {triage.counted_severity}, occurrence {triage.occurrence}, direct process {triage.direct_process}, repeat finding {triage.repeat_finding}.")
    _answer(machine, record, stories)
    _live_proposal(machine, record)
    _earlier_proposals(machine, record)
    if isinstance(record, CapaRecord):
        st.dataframe([{"section": revision.section.value, "revision": revision.number, "current": revision.number == max(item.number for item in record.revisions if item.section == revision.section), "status": revision.status.value, "signatures": [signature.signer_id for signature in revision.signatures]} for revision in record.revisions])
        _section_form(machine, record, user_id, story_for(machine, record.id, stories))
        exported = export_capa(machine, record.id)
        st.download_button("Download JSON", data=exported.json_text, key="download-json", file_name=f"{record.id}.json")
        st.download_button("Download HTML", data=exported.html, key="download-html", file_name=f"{record.id}.html")
    _transition_controls(machine, record, user_id)
    st.subheader("History")
    st.dataframe([{"seq": entry.seq, "action": entry.action, "state": entry.after_state, "reason": entry.reason} for entry in machine.trail.entries if entry.record_id == record.id])


def _new_event(machine, user_id: str, stories, failed) -> None:
    st.subheader("New event")
    with st.form("event-form"):
        source = st.selectbox("Source", ("complaint", "ncr", "audit_finding", "maude_report", "trend_signal"))
        received_on = st.text_input("Received on", value="")
        product = st.text_input("Product", value="")
        lot = st.text_input("Lot", value="")
        description = st.text_area("Description", value="")
        submitted = st.form_submit_button("Receive event")
    if submitted:
        try:
            event = receive(db_path(), utc_now, user_id, {"schema_version": "1", "source": source, "received_on": received_on, "product": product, "lot": lot or None, "description": description})
            st.session_state["flash"] = ("event", event.id)
            st.rerun()
        except UiError as error:
            _refused(error)
    for story in stories:
        st.text(story.title)
        st.text(story.notice)
        started = [event.id for event in machine.events.values() if story_for(machine, event.id, stories) == story]
        again = False
        if started:
            st.warning("This story has already been started.")
            st.text(f"Started as: {', '.join(started)}")
            again = st.checkbox("Start it again anyway", key=f"again-{story.id}")
        if st.button("Start this story", key=f"start-{story.id}"):
            if started and not again:
                st.warning("Tick Start it again anyway before starting this story again.")
            else:
                try:
                    event = receive(db_path(), utc_now, user_id, story.event_details)
                    st.session_state["flash"] = ("event", event.id)
                    st.rerun()
                except UiError as error:
                    _refused(error)
    for name, code in failed:
        st.code(f"{name} {code}")


def _record_label(machine, record_id: str) -> str:
    event = machine.events.get(record_id)
    if event is not None:
        return f"{event.id} — event — {event.state.value}"
    capa = machine.capas[record_id]
    return f"{capa.id} — CAPA — {capa.state.value}"


def main() -> None:
    user_id = st.sidebar.selectbox("Demo user", tuple(DEMO_USERS), index=0, key="user", format_func=_user_label)
    page = st.sidebar.selectbox("Page", ("Records", "New event", "Record"), key="page", format_func=lambda item: "Dashboard" if item == "Records" else item)
    st.sidebar.text("Demo: simulated identity, fictitious data.")
    if live_calls.key_present():
        st.sidebar.text("Agent calls cost money: each one asks for confirmation.")
    else:
        st.sidebar.text("Live agents not available: no API key")
    _show_flash()
    stories, failed = load_stories()
    machine = load(db_path(), utc_now)
    if page == "Records":
        st.subheader("Dashboard")
        st.subheader("Waiting for you")
        waiting = waiting_for(machine, user_id)
        if not waiting:
            st.text("Nothing is waiting for you.")
        for record_id, actions in waiting:
            record = machine.events.get(record_id) or machine.capas.get(record_id)
            kind = "CAPA" if isinstance(record, CapaRecord) else "event"
            names = "; ".join(ACTION_NAMES[action] for action in actions)
            st.text(f"{record_id} — {kind} — {STATE_NAMES[record.state.value]} — you may: {names}")
        st.subheader("All records")
        rows = ([{"Kind": "Event", "Id": event.id, "State": event.state.value, "Risk class": event.risk_class.value if event.risk_class is not None else "—"} for event in machine.events.values()]
                + [{"Kind": "CAPA", "Id": capa.id, "State": capa.state.value, "Risk class": capa.risk_class.value} for capa in machine.capas.values()])
        st.dataframe(rows or {"Kind": [], "Id": [], "State": [], "Risk class": []}, column_order=["Kind", "Id", "State", "Risk class"])
    elif page == "New event":
        _new_event(machine, user_id, stories, failed)
    else:
        ids = tuple(machine.events) + tuple(machine.capas)
        if ids:
            record_id = st.selectbox("Record", ids, key="record", format_func=lambda item: _record_label(machine, item))
            _record_view(machine, record_id, user_id, stories)
        else:
            st.text("No records")


main()
