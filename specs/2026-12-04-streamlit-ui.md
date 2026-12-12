# Streamlit UI, part 1: guided CAPA walk, prepared stories with recorded agent answers

Date: 2026-12-04 · Status: DONE (merged 5ea595a, 2026-12-05)
Critique: round 1 done (Codex, 2026-12-05, `logs/critique/streamlit-ui/sc-streamlit-ui.md`: 4 marked
blocking, 4 should fix, 1 minor; see *Spec-time record*)

## Problem
Every rule of the CAPA process is in code (state machine, store, signatures, export, three agents),
but only tests and scripts can reach it. A person cannot receive an event, write and sign a
section, see what an agent proposed, or download the CAPA file. The weekend demo (PO,
2026-12-04) needs a screen where a person walks a CAPA from the event to closure.

## Why now
- What this unblocks or solves now: spec 3b of *Persistence and minimal UI* (the open-work list), split
  by the PO into 3b-1 (this spec) and 3b-2 (agents on any event); the demo of 2026-12-05/06; the
  *User manual* item, which describes real screens.
- What happens if it is not done: no demo; the work so far is visible only as tests, eval
  reports and an exported page.

## Decisions of the PO (chat, 2026-12-04)
- **D1 — prepared stories and the PO's own events.** The demo carries prepared stories, and a
  person can also type a new event and walk it to closure.
- **D2 — trail parameter names on the export page** (backlog item *CAPA export page: show each
  trail parameter's name*) are part of this spec.
- **D3 — recorded answers are real.** Each prepared story's agent answers come from one real call
  per agent, made once by Claude with the PO's OK before approval (≈ 0.60 USD by the eval runs'
  cost per call; *Spec-time record*), not written by hand.
- **D4 — split 3b.** The agents read only the input they were evaluated on (triage: a MAUDE
  snapshot record; RCA: an investigation view; review: a CAPA file). No code turns a stored CAPA
  into those inputs, and a new input form needs its own eval rerun. So in this spec the agents
  appear only in the prepared stories, through their recorded answers; an event typed by a person
  is walked without agents. Builders of agent inputs from stored records, a live agent switch and
  real calls from the UI are spec 3b-2 (new backlog item at close).

Claude's choices, open at approval:
- **C1 — the UI makes no agent call at all.** It imports no backend; the recorded answers are
  read from files. So this spec has no spending path (CLAUDE.md → Hard limits → Spending). A key
  test checks that no module under `ui/` imports `backends` or `anthropic`.
- **C2 — a recorded answer is shown, not replayed into the trail.** A recorded answer is the
  model's answer to the story's prepared input, not to what the person has typed or signed since.
  Writing it into the audit trail as an `agent_proposal` of the live record would claim the model
  saw an input it never saw. So the UI shows it in a panel with its provenance (agent, model id,
  prompt version, recording date, the input it answered) and writes no trail entry; the person
  uses it or not when writing the section. An agent entry in the trail from the live record is
  3b-2's.
- **C3 — fictitious stories in MAUDE form.** Real MAUDE reports name real manufacturers; a
  prepared CAPA with invented causes must not be about a real company's product. The two stories
  are fictitious (company *Calder Infusion Systems*, product *Calder VX-20 infusion pump*), the
  triage input written in the MAUDE snapshot form the triage agent was evaluated on, and every
  screen of a story says it is fictitious. S1: a high-risk free-flow event that opens a CAPA and
  is walked to closure (triage, RCA and review answers). S2: a low-risk display fault, correction
  only (triage answer only). Cost by the eval runs: triage 0.041, RCA 0.142, review 0.119 USD per
  call → S1 ≈ 0.30, S2 ≈ 0.04 USD.
- **C4 — the store is the truth on every screen.** Each action loads the machine from the SQLite
  store, acts once through the state machine, and saves; a refused action saves nothing. The UI
  never decides who may act or which signatures are needed: it asks the state machine
  (`StateMachine._expected_signatures`, read, never copied) and lets `fire` judge.
- **C5 — signing with the simulated identity** (`DOMAIN_MODEL.md` §5.1): each signature slot of a
  transition shows the role and meaning it needs and a list of demo users to sign as; the person
  picks the signer and presses *Sign*. Real login and re-authentication stay deferred (FDA-11).
- **D6 — closure with stub guards, shown as pending** (PO, chat, 2026-12-05, option A, after the
  Codex critique's finding 3): the demo walks to `CLOSED` while the 21 stub guards of
  `capa/guards.py` still pass (closure: review report, blocking gaps, communication record, risk
  file update; SOP §7.9). Each step whose guard is a stub shows "Automatic check pending" with
  the guard's name, so the person checks it by hand. Not chosen: hiding the closure steps (B), or
  building the closure guards now (C, a High state-machine change). The guards come next, in
  backlog *Remaining gate guards in code*.
- **D5 — real forms** (PO, chat, 2026-12-05, option B over JSON text): each section is a form
  with one input per field and an editable table per list, not a JSON text box.

- **C6 — how the forms work.** One field table (`ui/forms.py` → `FIELDS`, *Change* step 3)
  says, for every field of every section of the CAPA file schema v1, its kind (text, nullable
  text, date, integer 1–5, yes/no, choice, person, list of texts, table, nested object); the
  screen and the conversion both read it. A pure function pair turns content into form values
  and back, and the section's own schema check (`capa/capa_file.py`, imported, not copied) runs
  before every save, so what is stored is CAPA file schema v1. In a story, *Use the prepared
  draft* fills the form with the story's draft.
- **C7 — a small fixed list of demo users** (`capa/demo_users.py`, ids `U01`–`U05`, the id form of
  the CAPA file schema). `U01` is the QAM who receives events and approves; `U02` is the CAPA owner
  and default section author; `U03` is the head of quality, who co-signs high-risk steps.
- **C8 — scope of the walk:** receive; the four triage decisions and the correction check; the six
  sections (save draft, return with a comment, approve with signatures); effectiveness start;
  closure review, submit and approve, return from closure. Not in this spec: cancel, author
  reassignment, extensions (*Out of scope*).

## Requirements
| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| DATA-13 | Part (b): the UI shows stored text only through plain-text components; no `unsafe_allow_html`, no stored text in Markdown or a label (checked in the source and in the running app) | 4, 10 |
| FDA-11 | Signatures from the UI: each slot's role and meaning from the state machine, signed over the record's payload hash, separation of duties enforced by the state machine (simulated identity, §5.1) | 2, 10 |
| CA-r | Every UI action is one state-machine call, made only on a click, recorded in the trail and saved; a refused action or a page shown leaves the store unchanged | 2, 7, 10 |
| ISO-4.2.5 | The CAPA file downloadable from a CAPA's page; the export page names each trail parameter; section content kept field for field by the forms | 5, 6, 7, 10 |
| CA-a, RCA-1, REV-1 | Agents propose, humans decide: recorded proposals checked against the pinned agent and its validator, shown with provenance only in their agent's state, and never firing, signing or saving anything (C2) | 3, 7, 10 |
| CA-b | A failing `INVESTIGATION` guard is refused through the UI with its name | 2 |

## Change
Names and signatures below are the public interface the key tests use; keep them exactly.

1. **Dependency:** `"streamlit==1.68.0"` in `pyproject.toml` `[project] dependencies`, with its
   `uv.lock` (Claude adds both in the worktree before the run, *Outside git*; the executor commits
   both files unchanged).

2. **`capa/demo_users.py`** (new): `DEMO_USERS: Mapping[str, User]`, a read-only mapping
   (`types.MappingProxyType`) in this order: `U01` "Ana Ruiz" {QAM}; `U02` "Ben Okafor"
   {SECTION_AUTHOR}; `U03` "Carmen Vidal" {HOQ}; `U04` "David Chen" {SECTION_AUTHOR}; `U05` "Elena
   Rossi" {VIEWER}.

3. **`ui/forms.py`** (new, no Streamlit import):
   - **Kinds** (the strings below, exactly): `"text"` (required text; form value `str`);
     `"ntext"` (nullable text; `None` ↔ `""`); `"date"` (nullable `YYYY-MM-DD` text; `None` ↔
     `""`); `"int15"` (nullable integer 1–5; form value `int` or `None`); `"yesno"` (nullable
     bool; form value `True`, `False` or `None`); `("choice", values)` (form value one of the
     values, or `None` where the schema allows it); `"person"` (nullable user id; form value a
     `DEMO_USERS` id or `None`); `"texts"` (list of texts; form value one `str`, the texts joined
     by `"\n"`, `[]` ↔ `""`); `("table", fields)` (list of objects; form value a list of row
     dicts, one per item, each converted by `fields`); `("object", fields, nullable)` (nested
     object; its fields become form keys `"<name>.<field>"` in the same row or form, and a
     nullable object is `None` exactly when all those form values are empty: `""`, `None`).
   - **`FIELDS: Mapping[str, Mapping[str, kind]]`**, by section value, field order as listed:
     - `problem_risk`: `statement` text, `severity` int15, `occurrence` int15,
       `risk_change_reason` ntext.
     - `containment`: `actions` table {`id` text, `description` text, `owner` person, `done_on`
       date, `result` ntext}; `none_needed_reason` ntext; `evidence` texts.
     - `investigation`: `method` choice (`5_whys`, `ishikawa`, `both`, or `None`); `hypotheses`
       table {`id` text, `text` text, `verification` ntext, `outcome` choice (`confirmed`,
       `ruled_out`, `open`, or `None`), `evidence` texts}; `root_causes` table {`id` text, `text`
       text, `evidence` texts}; `potential_causes` table {same}; `scope_extension` table {`item`
       text, `affected` yesno, `evidence` texts}; `root_cause_not_found` object, nullable {`steps`
       text, `probable_cause_ids` texts, `approved_by` person}.
     - `action_plan`: `actions` table {`id` text, `type` choice (`correction`, `corrective`,
       `preventive`), `description` text, `owner` person, `due_on` date, `cause_ids` texts,
       `impact` object, nullable {`adverse` yesno, `reason` ntext, `evidence` texts},
       `change_type` choice (`none`, `design`, `process`, `labeling`, `document`, or `None`),
       `change_request` object, nullable {`ref` text, `status` choice (`submitted`, `approved`,
       `rejected`, or `None`), `vv_result` ntext}, `field_action` object, nullable {`ref` text,
       `part806_decision` ntext}, `check_ids` texts}; `cause_dispositions` table {`cause_id`
       text, `disposition` choice (`addressed`, `no_action`), `reason` ntext}; `risk_file_update`
       object, not nullable {`needed` yesno, `reason` ntext, `record` ntext}.
     - `implementation`: `actions` table {`action_id` text, `status` choice (`done`, `open`,
       `replaced`), `completed_on` date, `evidence` texts}.
     - `effectiveness`: `checks` table {`id` text, `action_ids` texts, `metric` ntext, `baseline`
       ntext, `target` ntext, `data_source` ntext, `window_start` date, `window_end` date,
       `result` choice (`pass`, `fail`, `inconclusive`, or `None`), `data` ntext, `decided_on`
       date}.
   - `content_to_form(section: Section, content: Mapping) -> dict` and `form_to_content(section:
     Section, form: Mapping) -> dict`, by `FIELDS`. Back from the form: a `"texts"` value split on
     `"\n"`, each line stripped, empty lines dropped; for `"text"`, `"ntext"`, `"date"`,
     `"texts"` a `None` form value is read as `""`; a float NaN (an empty cell of
     `st.data_editor`) is read as `None` (as `""` for those four kinds); an `"int15"` given as a
     whole float (`3.0`) is read as `int`. Nothing else is converted.
   - **Round trip:** `form_to_content(s, content_to_form(s, c)) == c` for every content `c` that
     the section's schema check accepts, where no text in a `"texts"` list is empty, has a line
     break or starts or ends with a space, and no nullable nested object is present with every
     field empty.
   - `empty_content(section: Section) -> dict`: `form_to_content(section, <every form value
     empty>)`: tables `[]`, `"texts"` `[]`, required text `""`, everything else `None`; the action
     plan's `risk_file_update` `{"needed": None, "reason": None, "record": None}`.
   - `SECTION_CHECKS: Mapping[str, Callable]`: the schema checks of `capa/capa_file.py` for each
     section (`_problem`, `_containment`, `parse_investigation`, `_action_plan`,
     `_implementation`, `_effectiveness`, the same objects, imported). `check_content(section:
     Section, content: Mapping, people: set[str]) -> None` calls the section's check (with
     `people` where it takes one) and turns a `CapaFileError` into `FormError("invalid_content",
     <its code>)`.
   - `class FormError(ValueError)`: `__init__(self, code: str, detail: str = "")`, attributes
     `code`, `detail`; codes: `"invalid_content"`, `"bad_form"` (a form value of the wrong type
     for its kind, e.g. a list where a text is expected; `detail` = the form key).

4. **`ui/workflow.py`** (new, no Streamlit import):
   - `DEFAULT_DB = Path("data/ui-demo.sqlite3")`; `db_path() -> Path`: the env var `CAPA_UI_DB` if
     set, else `DEFAULT_DB`. `utc_now() -> datetime` (aware UTC).
   - `class UiError(Exception)`: `__init__(self, code: str, detail: str = "")`, attributes `code`,
     `detail`.
   - `load(path: Path, clock) -> StateMachine`: `CapaStore(path).load(DEMO_USERS, clock)`.
   - `next_event_id(machine) -> str`: `"QE-%04d"` of one more than the highest number among event
     ids matching `QE-[0-9]{4}`; `"QE-0001"` when there is none.
   - `receive(path, clock, user_id: str, details: Mapping) -> QualityEventRecord`
   - `save_draft(path, clock, capa_id: str, user_id: str, content: Mapping, reason: str) -> CapaRecord`
   - `@dataclass(frozen=True) class SignatureSlot`: `role: Role`, `meaning: Meaning`,
     `signer_id: str | None` (`None` = the person picks a signer: the HoQ co-signer),
     `comment_required: bool`.
   - `signature_slots(path, clock, record_id: str, transition: str, actor_id: str, params: Mapping)
     -> tuple[SignatureSlot, ...]`: from `machine._expected_signatures(record, transition, actor,
     (), dict(params))`, in its order; signer `"__missing_hoq__"` → `None`; `comment_required` is
     `True` when the expected comment is not `None`. A transition with no required signatures →
     `()`.
   - `fire_signed(path, clock, record_id: str, transition: str, actor_id: str, signer_ids:
     Sequence[str], params: Mapping, comment: str = "") -> QualityEventRecord | CapaRecord`: one
     signer per slot (else `UiError("signers_mismatch")`); a slot with a fixed `signer_id` needs that
     signer (else `UiError("signers_mismatch")`); each signature is `sign(SimulatedIdentity(
     DEMO_USERS[signer]), slot.role, slot.meaning, signed_payload_hash(record, transition,
     params), clock, comment if slot.comment_required else "")`; then `machine.fire(...)`.
   - `available_transitions(machine, record_id: str, user_id: str) -> tuple[str, ...]`: in
     `TRANSITIONS` order, the transitions from the record's state that the user may fire
     (`machine._may_fire`), without `cancel` and `assign_section_author` (C8).
   - Every function that acts (`receive`, `save_draft`, `fire_signed`) loads the machine from
     `path`, acts once, and saves with `CapaStore(path).save`; an actor or signer id not in
     `DEMO_USERS` → `UiError("unknown_user")` before anything else; `TransitionRejected(code, detail)` → `UiError(code, detail)` and nothing is
     saved; a `receive` with a new id is the only way an event enters.

5. **`ui/stories.py`** (new, no Streamlit import):
   - `STORIES_DIR = <repo>/demo/stories`.
   - `@dataclass(frozen=True) class RecordedAnswer`: `agent`, `model_id`, `prompt_version`,
     `prompt_sha256`, `recorded_at`, `input` (the exact payload text sent), `input_sha256`,
     `output` (mapping), `output_sha256`.
   - `@dataclass(frozen=True) class Story`: `id`, `title`, `notice`, `event_details` (dict),
     `drafts` (mapping `Section` → content), `answers` (mapping agent name → `RecordedAnswer`).
   - `class StoryError(ValueError)` with `code`: `"bad_shape"`, `"hash_mismatch"` (an
     `input_sha256` or `output_sha256` that is not the sha256 of the stored input text or of
     `canonical_json(output)`), `"invalid_output"` (the agent's own output validator refuses it),
     `"stale_answer"` (model id, prompt version or prompt sha256 not the agent's pinned config).
   - **Story file:** a JSON object with exactly the keys `schema_version` (`"1"`), `id`, `title`,
     `notice` (texts), `event_details`, `drafts` (section value → content), `agent_inputs` (the
     prepared inputs, kept for people: never read by the UI), `answers` (agent name → answer);
     an answer has exactly the nine fields of `RecordedAnswer`, `agent` equal to its key and one
     of `triage`, `rca`, `review`, `output` an object and every other field a text.
   - `load_story(path: Path) -> Story` checks, in this order: shape (anything above, or a file
     that cannot be read as JSON → `bad_shape`), hashes, pinned config, output validator; the
     first failing check gives its code. `load_stories(directory=STORIES_DIR) ->
     tuple[tuple[Story, ...], tuple[tuple[str, str], ...]]`: the stories that pass, by id, and
     `(file name, code)` for each that does not.
   - `story_for(machine, record_id, stories) -> Story | None`: for an event, the story whose
     `event_details` canonical text equals the event's `details`; for a CAPA, the story of its
     first event.
   - Reading a story or an answer writes nothing (C2).

6. **`ui/app.py`** (new, Streamlit; run with `streamlit run ui/app.py`):
   - The store is `ui.workflow.db_path()`; the clock `ui.workflow.utc_now`.
   - Sidebar: `st.sidebar.selectbox("Demo user", <DEMO_USERS ids>, key="user")` showing each
     id with its name and roles (`format_func`), default `U01`; `st.sidebar.selectbox("Page",
     ("Records", "New event", "Record"), key="page")`; the notice "Demo: simulated identity,
     fictitious data, no agent calls."
   - *Records*: events and CAPAs with id, state and risk class (`st.dataframe`).
   - *Record*: `st.selectbox("Record", <every event id, then every CAPA id>, key="record")`,
     then the record view below.
   - *New event*: a form (source, received on, product, lot, description) → `receive`; and, per
     loaded story, its title and notice (`st.text`) and `st.button("Start this story",
     key="start-<story id>")` → `receive` with its `event_details`; stories that failed to load are
     listed with their file name and code (`st.code`).
   - **Only a click acts.** `receive`, `save_draft` and `fire_signed` are called only inside the
     branch of a pressed button (`st.button` / `st.form_submit_button` returning `True`); showing
     any page, for any user, changes neither the store nor the trail. A refused action shows
     `st.error("Refused")` and `st.code("<code> <detail>")`, and saves nothing. The app opens no
     network connection.
   - A section whose current revision holds `{}` (a just-opened CAPA) shows the form of
     `empty_content(section)`.
   - *Record view*: details; for a CAPA, every section with its revisions (current marked) and
     signatures; the current section's form (C6) for its author: one widget per `FIELDS` entry
     (text and nullable text: `st.text_input` / `st.text_area`; date: `st.text_input`; int15,
     yesno, choice, person: `st.selectbox` with `None` shown as "—"; texts: `st.text_area`, one
     per line; table: `st.data_editor` with one column per field, nested object fields as
     `"<name>.<field>"` columns), with *Use the prepared draft* in a story; *Save draft* (reason
     required) runs `form_to_content`, `check_content` (people = `DEMO_USERS` ids) and
     `save_draft`, and shows a `FormError` with its code and detail; each available transition
     with its params, its signature slots (C5) and *Sign and submit*; a refusal shown with its
     code and detail; next to each transition, the line "Automatic check pending" for each of its
     guards that is still a stub (`capa/guards.py`, `_make_stub`).
   - *Recorded agent answer* panel, on a record whose `story_for` is a story holding that
     agent's answer, and only in its state: triage at `TRIAGE_REVIEW` (an event), RCA at
     `INVESTIGATION`, review at `CLOSURE_REVIEW`; `st.caption("Recorded answer to this story's
     prepared input. A proposal: a person decides (SOP-CAPA-001 §13.3).")`; one `st.text` line
     with the agent name, model id, prompt version and `recorded_at`; the output with
     `st.json(dict(answer.output))`. The panel has no button and changes nothing (C2).
   - *History*: the record's trail entries (`st.dataframe`).
   - *Export*, on a CAPA only: `st.download_button("Download JSON", data=<json_text>,
     key="download-json", …)` and `st.download_button("Download HTML", data=<html>,
     key="download-html", …)` from `export_capa(machine, capa_id)`.
   - **Text rule (DATA-13 (b)):** a value read from the store, a story or a form is passed to
     Streamlit only as the data of `st.text`, `st.code`, `st.json`, `st.dataframe`,
     `st.data_editor`, `st.download_button` (`data=`), or the `value=` / `options=` of an input
     widget, or inside `format_func` of a `st.selectbox` / `st.radio`. Every other Streamlit call
     (`st.markdown`, `st.write`, `st.title`, `st.header`, `st.subheader`, `st.caption`,
     `st.info`, `st.warning`, `st.error`, `st.success`, labels, help texts, `st.table`) gets only
     string literals. No `unsafe_allow_html` anywhere, no `st.html`, no `components`. A Streamlit
     function is only ever called directly (`st.x(...)`, `st.sidebar.x(...)`, `col.x(...)`), never
     kept in a variable or reached with `getattr`; only the calls listed in the key test
     `test_ui_text_rule.py` are used. `ui/` modules import only `__future__`, `streamlit` (in
     `app.py` only), `capa`, `ui` and the standard modules `json os re math hashlib dataclasses
     collections pathlib datetime types typing copy enum functools itertools`.

7. **`capa/export.py`:** each trail parameter row becomes `<tr><th class="param-name">{key}</th>
   <td><pre class="param" data-key="{key}">{value}</pre></td></tr>` (both escaped as today). No
   other change to the page or the package.

8. **`demo/stories/S1.json`, `demo/stories/S2.json`:** copy byte for byte from
   `specs/streamlit-ui/stories/` (*Key tests*, story rows).

9. **Key tests:** copy the files of *Key tests* byte for byte to their targets.

10. No other file changes. Every existing test passes unchanged.

## Agent card
none — no agent, prompt, model id, schema or tool changes; recorded answers are data (C1, C2).

## Risk class
- `ui/workflow.py` — Medium — it builds signatures and calls the state machine, which checks
  role, signer, hash, separation of duties and guards; a wrong call is refused there, and the
  store replays every save. No decision is taken here.
- `ui/forms.py` — Medium — it turns form values into section content; a wrong content is visible
  in the form and the export, and the investigation guards re-read it at approval.
- `ui/stories.py` — Medium — it reads files and runs the existing, tested output validators; a
  bad story is refused, and nothing it reads reaches the trail (C2).
- `ui/app.py` — Medium — the screens; the text rule (DATA-13 (b)) is the risk: stored and
  external text reaching Markdown. Checked by an AST key test over every call and by a rendered
  key test with hostile text.
- `capa/export.py` — Medium — as in spec 3a; one more escaped cell per parameter.
- `capa/demo_users.py` — Low — a constant.
- **D7 — Medium kept** (PO, chat, 2026-12-05, after the Codex critique's finding 5, which asked
  High for `ui/workflow.py` and `ui/app.py`: the state machine cannot tell that a person pressed
  the button; the screen is where external text meets the browser): each concern has its own key
  test (click-only and no change on render, `test_ui_app.py`; the text rule in source and in the
  running app, `test_ui_text_rule.py`; field-for-field forms, `test_ui_forms.py`), and every
  signature and decision is checked again by the High state machine. Before real data the UI
  goes to High with an oracle and a mutation sweep: proposed backlog item at close (*UI: raise to
  High before real data*).
Spec class: Medium · `/review` round cap: 2

## Key tests
Written at spec time; six files, 36 test functions (8, 6, 4, 10, 2, 6 in table order; parametrised
cases make 221 collected tests). Not required for Medium, done to check the tests: a throw-away
reference implementation in a temporary clone of `main` `09c7e8a` (`logs/critique/streamlit-ui/`),
on which all six pass with the whole suite (5640 passed before the critique changes), and 30 hand
mutations, all caught (*Spec-time record*). The two story files are copied byte for byte like key
tests; their digests are fixed after the recording (D3).

| File | Target | Rule it guards (req. IDs) | Criterion # | sha256 |
|------|--------|---------------------------|-------------|--------|
| `key_tests/test_ui_workflow.py` | `tests/product/test_ui_workflow.py` | S1 walked to `CLOSED` (one return with a comment, the QAM starting the effectiveness review, HoQ co-signing closure) and S2 to `EVENT_CLOSED` only through `ui.workflow`, the store reloaded between steps; slots for each kind of transition; refusals (unknown actor or signer, wrong role, future date, blank reason, too few / too many / wrong fixed signers, author firing an approval, wrong state, HoQ co-signer without the role or equal to the QAM, a failing guard with its name) give their code and leave the store byte-identical; available transitions; event ids; the store location; the demo users (FDA-11, CA-r, CA-a, CA-b) | 2 | `9c0bb2e14275ced1b2020091d8af1cf3421960ec15e2434b10c4a7f1e900f9cd` |
| `key_tests/test_ui_stories.py` | `tests/product/test_ui_stories.py` | both stories load with their answers, equal to the files and to the pinned configs; 16 single faults, each with its own code; unreadable files; `load_stories` keeps the good and names the bad; `story_for` by details and through a CAPA; reading writes nothing (CA-a, RCA-1, REV-1, CA-r) | 3 | `35fc1d7314b61aa95fd05f265cbd4d24c22515b9a61a235907ef5fb1e7485d62` |
| `key_tests/test_ui_text_rule.py` | `tests/product/test_ui_text_rule.py` | AST of every `ui/` module: the text rule call by call, only listed Streamlit calls, no Streamlit function kept in a variable, no `getattr` / `__import__` / `eval`, no `unsafe_allow_html`, no `st.html` or components, imports only from the allowed list, Streamlit only in `app.py`; the checker refuses 25 unsafe forms and accepts 18 safe ones; the running app (`AppTest`, every page, two users) with hostile text in an event, its product, a rationale and a section: never in a Markdown element or a label, and shown as text (DATA-13, CA-a) | 4 | `e40f3c2c7b425e03d55262e56ba6282f45332daccc0bf05f73380496bfc0bbd2` |
| `key_tests/test_ui_forms.py` | `tests/product/test_ui_forms.py` | round trip on all 162 sections (26 review-dataset CAPA files and the S1 drafts) and on empty choices and people; every kind seen filled and empty; `FIELDS` equal to the schema keys; form values by kind; editor cells (NaN, whole floats, padded lines); `empty_content` of each section; nine `bad_form` cases with their key; `SECTION_CHECKS` the same objects as `capa/capa_file.py`'s; nine `invalid_content` cases with the schema's code (ISO-4.2.5, CA-r, CA-b) | 5 | `b68577346e389b1f11393f2a060bab7abaa0d17bec45353a1ec811f748cf7cfc` |
| `key_tests/test_capa_export_param_names.py` | `tests/product/test_capa_export_param_names.py` | every param row of every trail entry is a `th.param-name` with its key, then a `td` with the `pre.param` value; a hostile rationale that fakes a row adds none (ISO-4.2.5, DATA-13) | 6 | `900b5e38bcfcf69c87ec07da05a8d5ad2974e3fd40b91f4df859aabbb66340f8` |
| `key_tests/test_ui_app.py` | `tests/product/test_ui_app.py` | the running app with every network connection refused: one click on *Start this story* adds only that event; a refused click shows its code and saves nothing; every page shown for every user, on events, a closed-review CAPA and a CAPA with an open form, changes the store by not one byte; the recorded answer panel with its line, provenance and output appears for triage, RCA and review in their state only, and on S2, never on a plain event or in another state; the two downloads on a CAPA only (CA-a, RCA-1, REV-1, CA-r, ISO-4.2.5) | 7 | `942ffe915b55a8c77f657e35aaff6dfa7548561aee644092242dc142f17c5550` |
| `stories/S1.json` | `demo/stories/S1.json` | story S1 with its three recorded answers (D3, C3) | 8 | `c8d38d1229b9a5dee778c9c83f186c880786696a06ac671965f6f9aa129d2a28` |
| `stories/S2.json` | `demo/stories/S2.json` | story S2 with its recorded triage answer (D3, C3) | 8 | `75ead309c190e12b7e45450b9fd6165f05cc5fab0e1699385fb1e9e32cd0c9fa` |

`test_capa_export_param_names.py` imports the parser of `tests/product/test_capa_export_html.py`
(on `main`). The workflow, stories, forms and app tests read `demo/stories/`.

Checklist (HARNESS.md → *Test strength*), per rule:
- **Every UI action is one state-machine call, saved** (`workflow`, `app`): (a) the first event id
  and the next after `QE-0009` beside `QE-12345` and `X-0042`; a blank reason; a future date; one
  signer too few and one too many; (b) every section after the first, a later revision (the
  return), the second of two signatures; (c) every kind of slot (author, QAM approval, QAM
  rejection with comment, HoQ co-signer, no signature), both triage paths of the stories, every
  section approval; every page for every user; (d) `unknown_user`, `wrong_role`, `invalid_params`
  (with `future_date`), `signers_mismatch`, `forbidden_transition`, `invalid_signature`,
  `guard_failed` (with the guard name), each from its own input; (e) the fixed signer of each
  slot checked by id; actor and signer each checked; the store file compared byte for byte.
- **Recorded answers are the pinned agent's, untouched and inert** (`stories`, `app`): (a) one
  character changed at the end of an input; (b) faults in the second and third answers, not only
  the first; (c) every code, each agent, every field of an answer; the panel in each of its three
  states and outside them; (d) all four codes and `bad_shape` from eight shapes; (e) each field
  compared with the file; the input hash, the output hash, model id, prompt version and prompt
  hash each changed alone; the provenance line read for its own answer.
- **Stored text is shown as text** (`text_rule`): (a) not applicable (no limit); (b) every call in
  every module, every page, two users; (c) each group of calls (plain data, widgets, literal-only,
  neutral, namespaces) with a refused and an accepted form; aliases, `getattr`, `st.html`,
  components, `unsafe_allow_html`, imports outside the list; (d) not applicable; (e) the hostile
  values each carry their own marker.
- **Forms keep every field** (`forms`): (a) whole float vs. 2.5, empty vs. filled of each kind,
  padded and empty lines; (b) later rows of every table; (c) every kind, every section; (d) both
  codes, with the form key or the schema's code; (e) each field's own value, nested keys by name.
- **Param names** (`export_param_names`): (b) every entry, every param; (c) both `th` and `td`;
  (e) key and value from the package, in stored order.
Mutation sweep (spec time): none — no High module.
Oracle: none — no High module.

## Spec-time record
- Reference implementation and hand mutations: `logs/critique/streamlit-ui/` (git-ignored). 30 hand
  mutations, each applied alone, all caught. Before the critique (20): export without the name
  cell; no save after a fire; the return comment never passed; the HoQ placeholder kept as
  signer; the fixed signer not checked; `cancel` offered; any `QE-` id counted; signers not
  checked as users; no stale check; no output validation; output hash not checked; `story_for`
  ignoring CAPAs; lines of a texts field not stripped; a nullable object always kept; whole floats
  not turned into integers; an empty nullable text kept as `""`; the people of the check
  replaced; event details shown with `st.markdown` and section content in `st.caption` (each
  caught by the running-app test alone); a story notice in `st.info` (AST). After the critique
  (10): the recorded triage answer opening the CAPA by itself (the critique's example); a draft
  saved when the page is shown (first a survivor: the render test had no CAPA with an open form;
  one added); the panel in every state; provenance without the model id; a refused start shown
  silently; downloads on events; a network connection on render; `st.markdown` through an alias;
  `st.progress(text=…)` with stored text; a `urllib.request` import.
- The stories' prepared inputs pass `check_event_details`, `build_triage_input`,
  `parse_rca_view` + `build_rca_input`, `parse_capa_file` + `build_review_input`, and the three
  `INVESTIGATION` guards with basis `root_cause`.
- Found while writing the tests: a just-opened CAPA stores `{}` as section content; *Change*
  step 6 now starts its form from `empty_content`.
- Answers recorded (D3) on 2026-12-04, 23:50–23:52 UTC, with the PO's OK, by
  `specs/streamlit-ui/capture_answers.py` run in the PO's terminal: four real calls
  (`claude-opus-5-5`, prompt v1), all through `AgentRunner` with output and context validators;
  cost 0.41 USD, trail chain verified. A first run lost one paid call (about 0.04 USD): it crashed
  after the S1 triage call because the trail timestamp is already a string; fixed, checked with
  the fake backend on a copy, then rerun. With the recorded stories, all 221 key tests pass on the
  reference implementation. What the answers propose: S1 triage high risk, open a CAPA, contain;
  S1 RCA seven hypotheses; S1 review not ready (two critical and two major gaps); S2 triage low
  risk, correction only.
- Names screened with a web search: no real company "Calder Infusion Systems", no "St. Rowan
  Hospital", no "Lindenfield Clinic" found (closest: an unrelated "Rowan Medicine").

Codex critique, round 1 (`logs/critique/streamlit-ui/sc-streamlit-ui.md`; prompt
`sc-streamlit-ui-prompt.md`):
1. Blocking — the stories hold no answers and the executor cannot record them: accepted, as
   planned (D3): Claude records them before approval with the PO's OK and fixes their digests;
   the capture script now records only missing answers and writes after each one, so a rerun
   never pays twice.
2. Blocking — the walk lets the CAPA owner start the effectiveness review; SOP §7.8.6 gives it to
   the QAM only: accepted in part. The key tests now have the QAM start it. The state machine
   still lets the owner do it: a known gap, already listed in `DOMAIN_MODEL.md` §10 (CA-f, "not
   implemented yet") and outside this spec (a High state-machine change); proposed backlog item
   at close.
3. Blocking — closing a CAPA while 21 guards are stubs contradicts SOP §7.9: decided by the PO
   (*Decisions*).
4. Blocking — no test that a recorded answer is inert in the app (example: the app opening the
   CAPA when the triage answer is shown): accepted; new key test `test_ui_app.py` (the example is
   caught), *Change* step 6 "Only a click acts".
5. Should fix — `ui/workflow.py` and `ui/app.py` should be High: decided by the PO (*Risk class*).
6. Should fix — the requirements matrix claims more than the tests exercise: accepted; the app
   test covers the download, the panel, its state and provenance and the click-only rule; the
   matrix is rewritten. FDA-11's "hash as shown" was wrong wording: the signature is over the
   record's payload hash, which the state machine checks.
7. Should fix — the AST checker misses aliases, `getattr`, unlisted calls (`st.progress(text=…)`,
   `st.file_uploader`): accepted; the checker now refuses any Streamlit function not called
   directly, every unlisted Streamlit call, `getattr` / `__import__` / `eval`, and imports outside
   a list; eight more refused forms.
8. Should fix — C1 (no spending) is checked only by imports: accepted; the import list (no
   `urllib`, `requests`, `subprocess`, `socket`) and every app test refusing network connections.
9. Minor — S2 has no prepared correction detail; names not screened against real ones: rejected
   for the first part (the state machine's correction step takes only a rationale, which the
   person types); the second part is checked by Claude with a web search before approval
   (*Spec-time record*): done, none found.

## Files to read
- `CLAUDE.md` → *Product rules*; `DOMAIN_MODEL.md` §5.1, §10 (DATA-13, FDA-11, CA-r)
- `capa/state_machine.py`, `capa/store.py`, `capa/signatures.py`, `capa/model.py`,
  `capa/capa_file.py`, `capa/export.py`, `capa/triage.py`, `capa/rca.py`, `capa/review.py`,
  `capa/agent_config.py`
- `specs/streamlit-ui/key_tests/`, `specs/streamlit-ui/stories/`

## Files to change
- `pyproject.toml`, `uv.lock`
- `capa/demo_users.py` (new), `capa/export.py`
- `ui/__init__.py`, `ui/forms.py`, `ui/workflow.py`, `ui/stories.py`, `ui/app.py` (new)
- `demo/stories/S1.json`, `demo/stories/S2.json` (new, copies)
- the key test targets above (new, copies)
- `specs/streamlit-ui/` is this spec's own folder (key tests, stories, capture script): never
  edited by the executor
- Executor tests only as new files `tests/product/test_ui_*_extra.py`, if it adds any.

## Outside git
- `uv add 'streamlit==1.68.0'` in the worktree (writes `pyproject.toml`, `uv.lock` and the
  worktree's `.venv`) · Claude, network on, before the executor run (the executor has no network)
  · undo: drop the branch; after the merge, `uv sync` in the main checkout (Claude, with the PO's
  OK) so `streamlit run` works there.
- `data/ui-demo.sqlite3`, the demo store · created by the app on first use · undo: delete the
  file.

## Acceptance criteria
`$BASE` = the merge base with `main`; `py` = `.venv/bin/python`.

| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE | harness | PASS |
| 2 | `py -m pytest -q -p no:cacheprovider tests/product/test_ui_workflow.py` | all pass, 0 skipped | FDA-11, CA-r, CA-a, CA-b | FAIL (no file) |
| 3 | `py -m pytest -q -p no:cacheprovider tests/product/test_ui_stories.py` | all pass, 0 skipped | CA-a, RCA-1, REV-1 | FAIL (no file) |
| 4 | `py -m pytest -q -p no:cacheprovider tests/product/test_ui_text_rule.py` | all pass, 0 skipped | DATA-13 | FAIL (no file) |
| 5 | `py -m pytest -q -p no:cacheprovider tests/product/test_ui_forms.py` | all pass, 0 skipped | ISO-4.2.5, CA-r | FAIL (no file) |
| 6 | `py -m pytest -q -p no:cacheprovider tests/product/test_capa_export_param_names.py` | all pass, 0 skipped | ISO-4.2.5, DATA-13 | FAIL (no file) |
| 7 | `py -m pytest -q -p no:cacheprovider tests/product/test_ui_app.py` | all pass, 0 skipped | CA-a, RCA-1, REV-1, CA-r, ISO-4.2.5 | FAIL (no file) |
| 8 | For each row of *Key tests*: `shasum -a 256` of the target | equal to the digest in *Key tests* | harness | FAIL (targets missing) |
| 9 | Block 9 below | prints nothing, `exit 1` | harness | PASS |
| 10 | (PO) *PO acceptance* below, on the branch, `streamlit run ui/app.py` with `CAPA_UI_DB` set to a new file | every box ticked | DATA-13, FDA-11, CA-r, ISO-4.2.5 | n/a — PO check |

Block 9 (scope: every changed file is in *Files to change*, or is this spec and its files):
```
git diff --name-only $BASE..HEAD | grep -v -x -E 'pyproject\.toml|uv\.lock|capa/(demo_users|export)\.py|ui/(__init__|forms|workflow|stories|app)\.py|demo/stories/S[12]\.json|tests/product/test_ui_(workflow|stories|text_rule|forms|app)\.py|tests/product/test_capa_export_param_names\.py|tests/product/test_ui_[a-z_]+_extra\.py|specs/2026-12-04-streamlit-ui\.md|specs/streamlit-ui/(key_tests/test_[a-z_]+\.py|stories/S[12]\.json|capture_answers\.py)'; echo "exit $?"
```

## PO acceptance
- [ ] `streamlit run ui/app.py` → the app opens; the sidebar names the demo user and the notice.
- [ ] Start story S1 → triage shows the recorded triage answer with its provenance; open the CAPA
  as `U01`; walk every section with the prepared drafts, one section returned once with a comment;
  the RCA answer at investigation, the review answer at closure review; close the CAPA (HoQ
  co-signs) → state `CLOSED`.
- [ ] Start story S2 → correction only → correction verified → `EVENT_CLOSED`.
- [ ] Type a new event whose description holds `<b>bold</b> <script>x</script>` → shown as typed,
  never bold, no pop-up; walk it without agents to closure.
- [ ] Download the CAPA file of S1 (JSON and HTML) → each trail parameter shows its name.

## Out of scope
- Agents on events typed by a person, input builders from stored records, a live agent switch,
  real calls from the UI (spec 3b-2, D4).
- Cancel, author reassignment, extensions, overdue escalation (C8); access control; real login.
- A recorded answer written into the trail (C2).
- The 21 empty guard stubs (backlog *Remaining gate guards in code*): the UI says "automatic check
  pending" for them; the state machine still lets those steps pass.
- *Demo data only*: the store holds fictitious data and what the demo user types.
