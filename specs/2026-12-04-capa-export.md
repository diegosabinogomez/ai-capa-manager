# CAPA file export: one JSON package and a readable HTML page

Date: 2026-12-04 · Status: DONE (merged `17d1cff`, 2026-12-04; approved by the PO in chat, 2026-12-04)
Critique: round 1 done (Codex, 2026-12-04, `logs/critique/capa-export/sc-capa-export.md`: 3 marked
blocking, 5 should fix, 1 minor; 7 accepted, 1 rejected, 1 decided by the PO; *Spec-time record*)

## Problem
SOP-CAPA-001 §14.5 says the complete CAPA file (sections, evidence, signatures, agent outputs,
linked records and its audit trail) can be retrieved and exported as one package, for example for
an inspection. Today the records live only in the SQLite store and in memory: nothing produces that
package, and nothing gives a person a page to read it. The demo (spec 3b) needs an "export the CAPA
file" button that hands over a faithful file.

## Why now
- What this unblocks or solves now: spec 3a of *Persistence and minimal UI* (the open-work list, split
  by the PO on 2026-12-03); the export button of the UI (spec 3b); the weekend demo of
  2026-12-05/06 (PO, chat, 2026-12-04). It builds on spec 3-pre (`specs/2026-12-03-event-details.md`):
  the event details and every agent's input are now stored, so the package can show what each
  decision was made on.
- What happens if it is not done: SOP §14.5 and the export part of ISO-4.2.5 stay unmet; the demo
  cannot hand an inspector the file; a reader would have to open the SQLite store.

## Decisions of the PO (chat, 2026-12-03 and 2026-12-04)
- **D1 — one package, two forms:** the full data as JSON, plus a readable HTML page the browser
  can print to PDF. A PDF made by the program is a backlog item (*CAPA file export as PDF*).
- **D2 — rigor is not cut for the deadline** (PO, 2026-12-04): the key tests cover (i)
  completeness and fidelity (every section, every revision, every signature and the audit trail
  are in the export; an old revision is never shown as current) and (ii) HTML escaping of
  untrusted text (complaint, MAUDE and warning-letter text).
- **D3 — risk class Medium, plus a random-text key test** (PO, chat, 2026-12-04: first "Keep
  Medium"; after the critique's finding 4, "sí, añádelo y mantenemos Medium"). No mutation sweep
  and no oracle; instead a property-based key test (`test_capa_export_random_text.py`) draws
  random text, markup fragments included, for every place stored text reaches the page, ids
  included, and checks the page against the package (*Risk class*).
- **D4 — stored agent inputs are for people only** (spec 3-pre, D6): the export is a record for
  people; the package and its page are never part of any agent's input.

Claude's choices, open at approval:
- **C1 — what belongs to a CAPA's file.** The CAPA record; its linked events, that is every event
  whose `capa_id` is this CAPA (the event that opened it and every event triaged as its
  duplicate), in receipt order; every revision of every section; and every trail entry whose
  record is the CAPA (`record_kind` `"capa"`, same id) or one of those events (`record_kind`
  `"event"`, an id in that set), human and agent entries alike, in `seq` order. Not included: other
  CAPAs, other events, their entries. Evidence is part of the section content (CAPA file schema
  v1), so it comes with every revision.
- **C2 — people:** every registered user (`machine.users`, the demo list of `DOMAIN_MODEL.md`
  §5.1) with id, name and roles, so a reader can resolve every id in the file.
- **C3 — the trail head:** the package names the `seq` and `hash` of the last entry of the whole
  trail (not only of the exported entries), so a reader can check the export against the store.
  The export does not re-check the chain: a loaded machine was replayed and checked by
  `CapaStore.load`, and an in-memory machine was built only by appends.
- **C4 — the export is read-only and writes no trail entry.** SOP §14.1 records changes; an
  export changes nothing. Who exported what and when is not recorded (*Out of scope*).
- **C5 — the export time is the machine's clock, read once**, so tests and replays are
  deterministic.
- **C6 — the page shows values, not a designed layout:** section content and agent inputs and
  outputs are shown as text in `<pre>` blocks (section content as indented JSON; agent texts
  exactly as stored), the other values in tables. A field-by-field layout of each section is not
  in this spec (*Out of scope*). The PO judges whether it is readable enough (*PO acceptance*).
- **C7 — no file writing, no command line:** `export_capa` returns the two texts and opens no
  file or database (a key test refuses every open during the call); spec 3b's UI
  offers them as downloads. Criterion 7 writes one page to `$TMPDIR` for the PO's check.
- **C8 — one display rule and one escaping rule** for the whole page (*Change* step 2): every
  stored value goes through `shown` and then `html.escape(…, quote=True)`, in element text and in
  attribute values alike; the only text written unescaped is the page's fixed template (tags,
  labels, the `HTML_STYLE` constant). The page holds no script and links to nothing.

## Requirements
| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| ISO-4.2.5 | Records retrievable (partial: complete for the records modelled today; links to complaint, MDR and NC records outside the trail are not modelled yet): the CAPA file of a stored CAPA exported as one package, identical after a store round trip; changes identifiable: every revision kept, the current one marked, old ones never shown as current | 2, 3, 4, 7, 9 |
| CA-r | Records of investigation and action: every section revision with its content, every signature, every trail entry of the CAPA and its events, agent inputs and outputs included | 2, 3 |
| FDA-11 | Signature linkage and meaning shown: each signature with signer, role, meaning, time, comment and the hash of what it signs; agent entries told apart from human ones (SOP §13.3 note) | 2, 3 |
| FDA-insp | The CAPA file, with the review agent's reports in its trail, exportable for inspection (partial, as ISO-4.2.5) | 2 |
| FDA-820.35 | The complaint record fields of each linked event shown in the export | 3 |
| DATA-13 (new) | Part (a), the export's static page: every stored value escaped in text and attributes, no script, nothing loaded from outside, every value read back unchanged. Part (b), the UI, is spec 3b's | 3, 4, 7, 9 |

DATA-13 is a new row of `DOMAIN_MODEL.md` §10.6, added with this draft (a requirement change: it
goes through the rule and requirement critique, `HARNESS.md` → *Who changes what*, with this
spec's critique).

Not covered: the export of a CAPA's links to other records outside the trail (complaint, MDR, NC
records: no entity exists yet); identity controls (FDA-11, deferred); a record of who exported
(C4).

## Change
Names and signatures below are the public interface the key tests use; keep them exactly.

1. **`capa/export.py`** (new):
   - `EXPORT_VERSION = "1"`.
   - `class ExportError(ValueError)`: `__init__(self, code: str)` calls `super().__init__(code)`
     and sets `self.code = code`.
   - `@dataclass(frozen=True) class CapaExport`: fields `capa_id: str`, `json_text: str`,
     `html: str`, in that order.
   - `export_capa(machine: StateMachine, capa_id: str) -> CapaExport`. If `type(capa_id) is not
     str` or `capa_id not in machine.capas` → `ExportError("unknown_record")` (an event id, a
     list, `None` included). Otherwise it reads `machine.clock()` once, builds the package below,
     and returns `CapaExport(capa_id, json.dumps(package, ensure_ascii=False, sort_keys=True,
     indent=2), <the page of step 2>)`. It changes no record and writes no trail entry.
   - **The package** (a `dict`; every value JSON; enum values as their `.value`; datetimes of
     signatures as `.isoformat()`). Keys:
     - `"export_version"`: `EXPORT_VERSION`.
     - `"exported_at"`: the clock's value, `.isoformat()`.
     - `"capa"`: `{"id", "state", "risk_class", "qam_id", "owner_id", "event_ids": list(capa.event_ids),
       "section_authors": {section value: user id}, "closure_rework": section value or None}`.
     - `"people"`: for every user of `machine.users`, sorted by id: `{"id", "name", "roles":
       sorted role values}`.
     - `"events"`: for every event of `machine.events` (receipt order) whose `capa_id` equals
       `capa_id`: `{"id", "state", "risk_class": value or None, "capa_id", "details":
       json.loads(event.details)}`.
     - `"sections"`: for every `Section`, in enum order: `{"section": value, "current_revision":
       the highest revision number, "revisions": [...]}`, the revisions in ascending number, each
       `{"number", "supersedes", "status", "author_id", "current": number == current_revision,
       "content": json.loads(revision.content), "signatures": [...]}`.
     - `"trail"`: every trail entry of C1, in `seq` order, each with all eighteen fields of
       `AuditTrailEntry` under their own names; `params` as a list of `[key, value]` pairs in
       stored order; `signatures` as a list; `revisions_opened` as a list of `[section value,
       number]`.
     - `"trail_head"`: `{"seq", "hash"}` of the last entry of `machine.trail.entries`.
     - A signature, wherever it appears: `{"signer_id", "role", "meaning", "timestamp",
       "comment", "record_hash"}`.

2. **The page** (`CapaExport.html`), built from the package only:
   - *Display rule* `shown(value)`: a `str` as itself; `None` as `"—"` (em dash); any other
     value as `json.dumps(value, ensure_ascii=False, sort_keys=True)`.
   - *Escaping rule:* every value from the package is written as `html.escape(shown(value),
     quote=True)`, in element text and in attribute values (attributes always in double quotes).
     Section content is written as `html.escape(json.dumps(content, ensure_ascii=False,
     sort_keys=True, indent=2), quote=True)`. Nothing else is written unescaped except the fixed
     template and the constant `HTML_STYLE` (CSS with no `url(` and no `@import`).
   - *Allowed markup* (the whole page): tags `html head meta title style body h1 h2 h3 p table tr
     th td section pre`; attributes `lang charset class data-field data-event data-section
     data-revision data-current data-seq data-key data-person`; every element closed in order
     (`meta` is the only void element; no self-closing syntax); no comment; no script, no link,
     no `src` or `href`.
   - *Structure*, in this order:
     - `<!doctype html>`; `<html lang="en">`; `<head>` with exactly `<meta charset="utf-8">`,
       `<title>CAPA file {id}</title>`, `<style>{HTML_STYLE}</style>`.
     - `<body>`, whose direct children are, in this order and nothing else (no text but
       whitespace): `<h1>CAPA file {id}</h1>`; `<p class="notice">This page is a copy of the stored
       CAPA record, for reading. The record of truth is the store and its audit trail.</p>`; the
       summary table; `<h2>People</h2>`; the people table; the event blocks; the six section
       blocks; the trail block (each below).
     - `<table class="summary">`: one row per field, a `<th>` label and a `<td data-field="…">`,
       in this order: `export_version`, `exported_at`, `capa_id`, `state`, `risk_class`, `qam_id`,
       `owner_id`, `event_ids`, `section_authors`, `closure_rework`, `trail_head_seq`,
       `trail_head_hash`.
     - `<h2>People</h2>` and `<table class="people">`: per person `<tr class="person"
       data-person="{id}">` with `<td data-field="id">`, `"name"`, `"roles"` (role values joined by
       `", "`).
     - Per event: `<section class="event" data-event="{id}">`, a direct `<h2>Quality event
       {id}</h2>`, and a table of `<td data-field>` cells in this order: `id`, `state`,
       `risk_class`, `capa_id`, then the details `schema_version`, `source`, `received_on`,
       `product`, `lot`, `description`.
     - Per section, in enum order: `<section class="capa-section" data-section="{value}">`, a
       direct `<h2>` with its title (`Problem and risk`, `Containment`, `Investigation`, `Action
       plan`, `Implementation`, `Effectiveness`), then its revisions as direct children **newest
       first**: `<section class="revision" data-revision="{n}" data-current="true|false">` with a
       direct `<h3>`: exactly `Revision {n} (current)` for the current revision, exactly `Revision
       {n} (superseded; current: revision {c})` for every other; a table of `<td data-field>`
       `status`, `supersedes`, `author_id`; a direct `<table class="signatures">`; a direct `<pre
       class="content">`.
     - `<section class="trail">` with `<h2>Audit trail</h2>` and, per entry as direct children,
       `<section class="trail-entry" data-seq="{seq}">`: a direct `<h3>#{seq} {action}</h3>`; for
       an agent entry only, `<p class="agent-note">Agent output: a proposal, not a decision
       (SOP-CAPA-001 §13.3).</p>`; a table of `<td data-field>` cells in this order: `seq`,
       `timestamp`, `actor_id`, `actor_kind`, `record_kind`, `record_id`, `action`,
       `before_state`, `after_state`, `reason`, `revisions_opened`, `model_id`, `prompt_version`,
       `prompt_sha256`, `prev_hash`, `hash`; a table with one `<pre class="param" data-key="{key}">`
       per param, in stored order (inside a `<td>` without `data-field`); a direct `<table
       class="signatures">`.
     - Every `<table class="signatures">` (also when empty): a header row of six `<th>`, exactly
       `Signer`, `Role`, `Meaning`, `Time`, `Comment`, `Signed record hash`, then per
       signature `<tr class="signature">` with six `<td data-field>`: `signer_id`, `role`,
       `meaning`, `timestamp`, `comment`, `record_hash`.
     - No other `<td data-field>` inside an event, a revision or a trail entry block.

3. **Key tests:** copy the four files of *Key tests* byte for byte to their targets.

4. No other file changes. No new dependency. Every existing test passes unchanged.

## Agent card
none (no agent changes; D4: the package is never an agent input)

## Risk class
- `capa/export.py` — Medium — it reads stored records and writes two texts; it changes no
  record, decision or signature, and the store, which stays the record of truth, is unchanged
  whatever the export holds: a wrong export can be fixed and re-exported. `HARNESS.md` lists "the
  handling of untrusted input" as a High example, and no later step checks an export before a
  person reads it; the escaping decides only what a reader's browser shows, not what is
  recorded, decided or signed, and the key tests check it on every place stored text reaches the
  page. The critique (finding 4) asked for High; the PO kept Medium and added a random-text key
  test (D3), because the risk that matters here is a field left unescaped, which the High
  sweep's mutation kinds (guards, comparisons, integers) do not produce, and a random-text test
  over every field does catch (*Spec-time record*).
Spec class: Medium · `/review` round cap: 2

## Key tests
Written at spec time. Four files, 46 collected tests (18, 6, 20, 2, in table order). On a
throw-away reference implementation (`logs/critique/capa-export/reference-export.py`, on a
temporary clone of `spec/event-details` `0f8c38c`) the four files pass (46 passed) and the whole product
suite passes (*Spec-time record*). Not required for Medium, done to check the tests: 26 hand
mutations of the reference implementation (`logs/critique/capa-export/hand_mutations.py`),
25 caught, 1 equivalent (params shown sorted by key: every stored params tuple is already in
that order).

| File | Target in tests/ | Rule it guards (req. IDs) | Criterion # | sha256 |
|------|------------------|---------------------------|-------------|--------|
| `test_capa_export_package.py` | `tests/product/test_capa_export_package.py` | the package equals the records, rebuilt field by field by the test: every section, revision, signature, linked event, trail entry (agent inputs and outputs included) and nothing of other records; only the latest revision current; read-only, no file opened; same export after a store round trip; the clock read once; `unknown_record` (ISO-4.2.5, CA-r, FDA-11, FDA-insp) | 2 | `d5872252502669bc3440d7989bde8e00900244017abd49d746f420c2fbe284b8` |
| `test_capa_export_html.py` | `tests/product/test_capa_export_html.py` | the page shows the package through the hooks of *Change* step 2: summary, people, events and details, every revision newest first with the current one alone marked current, every trail entry with its params, signatures and the agent note; allowed markup only (ISO-4.2.5, CA-r, FDA-11, FDA-820.35, DATA-13) | 3 | `2ae23ba4fec9968e9689812c8763c9bad4249b7f51a5ec1e691f0867a8d18b79` |
| `test_capa_export_random_text.py` | `tests/product/test_capa_export_random_text.py` | property-based (`hypothesis`, `max_examples` 150, `derandomize=True`): random text with the five special characters and markup fragments in every stored text field, ids included; same markup as the plain page; every summary, person, event, revision, signature, trail cell, param and content block reads back as the package value; the JSON equals the records; a second test checks the generator draws every special character and fragment (DATA-13, ISO-4.2.5) | 9 | `eeaa37251083656f2667a1dcf4f6cccfac159e92a3ff8b6b9e0ca496e29bf682` |
| `test_capa_export_escaping.py` | `tests/product/test_capa_export_escaping.py` | hostile text in every place stored text reaches the page (event id and details, section content value and key, a later list entry, comments, a rationale, a user name and a user id, agent input, output and raw answer): same markup as the plain page, never raw in the page, every value read back unchanged; the JSON keeps it unchanged (DATA-13, ISO-4.2.5) | 4 | `f984f1e59ffd89b417768d85ddae163b7b9dfdaa5a517e53c19b1e3a75c4aa1a` |

`test_capa_export_html.py`, `test_capa_export_escaping.py` and `test_capa_export_random_text.py`
import the shared history and the expected package from `test_capa_export_package.py`, and the
parser from `test_capa_export_html.py`; all four are copied together.

Checklist (HARNESS.md → *Test strength*), per rule; file names without `test_capa_export_` / `.py`:
- **The package is complete and faithful** (`package`): (a) a just-opened CAPA (one open
  revision per section, empty content, no signature, no section author, no closure rework) and a
  closed one with three revisions of one section; a lot `None` and a lot text; the trail head
  after the last exported entry; the export time at 23:59:59 UTC; (b) a second linked event (a
  duplicate) after the first; revisions 2 and 3 after revision 1; a later list entry (the second
  hypothesis); entries after the first in every part; the second of two CAPAs exported;
  (c) every section; every revision status (`open`, `signed`, `returned`); every signature meaning
  (`authored`, `approved`, `rejected`); both actor kinds; the three agent entry kinds that keep
  params (proposal, rejected output, backend failure) on an event and on a CAPA; linked events in
  `CAPA_OPENED` and `LINKED_TO_CAPA`, unlinked ones in `EVENT_CLOSED` and opening another CAPA;
  (d) the one code `unknown_record` from eight inputs (an unknown id, an event id, wrong case, a
  trailing space, empty, `None`, an `int`, a list), nothing changed; (e) each field compared
  alone with an independent rebuild; record kind and id each needed (an event whose id is the
  other CAPA's id); non-ASCII text kept as itself; the head of the whole trail, not of the
  exported entries; every signature of revisions and entries in order; no file or database
  opened during the export.
- **The page shows the package** (`html`): (a) `None` shown as the em dash (a lot, a
  `supersedes`); an empty signature table; (b) every person, event, revision and entry, not only
  the first; (c) every section title; both revision headings; the agent note on agent entries
  only; every field of an entry, in order; the notice text, the order of the body's parts and the
  six signature headers; (d) not applicable (no error code); (e) each cell
  found by its own `data-field` and compared with its own value; revision numbers differ from
  their positions (newest first); every signature hash shown once.
- **Stored text is shown as text** (DATA-13; `escaping`, `random_text`, `html`): (a) entity text already
  escaped (`&lt;b&gt;`, `&amp;`, `&#60;`) and an entity without its semicolon (`&copy`) read back
  literally; (b) hostile text in the second hypothesis after a plain first one; (c) each
  character `<`, `>`, `&`, `"`, `'`, in element text and in attribute values (the event id in
  `data-event`, a user id in `data-person`, also as section author, revision author and signer); every place stored text reaches the page (above); every pattern: script, event
  handler in single and double quotes, closing tags of the page's own elements (`</td></tr></table>`,
  `</pre>`, `</section>` followed by a fake current revision), comment and CDATA openers, a
  processing instruction, `style`, `meta` refresh, `iframe`, `svg`, a link; (d) not applicable;
  (e) each hostile value read back from its own field (event id, product, lot, description,
  content key and value, signature comment, rationale in params and in `reason`, closure comment,
  user name and id, agent input data, output and raw answer); `random_text` draws every field at
  once, 150 histories, and compares every cell of the page, not only the drawn fields.
Mutation sweep (spec time): none — no High module.
Oracle: none — no High module.

## Spec-time record
- Reference implementation: Claude, in a temporary clone of `spec/event-details` `0f8c38c` (the
  event-details code, about to merge), file `logs/critique/capa-export/reference-export.py`
  (git-ignored; sha256 `d8dfd7865a5524344f850636fc70e059a0934ab30cdbc390d09907ca7a3a4531`). Key tests after the critique: 44 passed.
  Whole product suite on that clone, before the critique changes: `5392 passed` (`tests/product`,
  record `suite-run.txt`); criterion 7's block printed `ok unknown_record 2 3`.
- First run: one test of mine was wrong (it looked for hostile text inside an agent's JSON
  output without decoding the JSON); fixed in the test.
- Hand mutations (`hand_mutations.py` and its output in the same folder), each applied alone:
  no escaping; escaping without quotes; escaping of `<` `>` `"` only (not `&`); section content
  not escaped; the first revision taken as current; trail filtered by id without kind; only the
  opening event; agent entries left out; a returned revision's signatures dropped; revisions
  oldest first; the agent note on every entry; a superseded heading saying "current"; non-text
  shown with `str`; the head of the exported entries; signature comments dropped; only the last
  signature of an entry; JSON with ASCII escapes; no type check of the id; only referenced users;
  `None` shown empty; the product cell reading another field; after the critique, `data-person`
  and the person id cell not escaped, the notice text changed, the signature headers as raw keys —
  all caught; params shown sorted by
  key — equivalent (every params tuple the state machine and the agent runner store is already
  sorted that way). Two were first survivors and became test cases: JSON with ASCII escapes (the
  history had no non-ASCII text: a description and a user name now have some) and no type check of
  the id (a list as id now raises `TypeError` without the check).

Codex critique, round 1 (`logs/critique/capa-export/sc-capa-export.md`; prompt
`sc-capa-export-prompt.md`; told not to run tests, as a mutation sweep of another spec was
running):
1. Minor — criteria 5 and 6 pass on wrong code: as labelled (harness integrity and scope only);
   no change.
2. Marked blocking — `data-person` left unescaped passes every key test (no hostile user id):
   accepted. The escaping history gains a hostile user id (also section author, revision author,
   signer and trail actor); the mutation is caught, as is an unescaped person id cell.
3. Should fix — no test that the export writes no file; D4 has no product check: first part
   accepted (`test_exporting_writes_no_file` refuses every file and database open during the
   call); D4 stays a rule for the agent input builders of spec 3b (*Out of scope*), as spec 3-pre
   wrote it.
4. Marked blocking — Medium is too low: the escaping is the only check between external text and
   a reader's browser; a failure could hide a returned revision or mislead an inspector. Decided by
   the PO: Medium kept, plus the random-text key test (D3). Checked on the reference copy: that
   file alone catches 10 of 11 fields left unescaped one at a time (`random_text_mutations.py`,
   `.txt`; run without the shrink phase, to save time); the survivor, a param key not escaped, is
   equivalent: param keys are fixed names in the code, never stored text.
5. Should fix — the notice text, the body's parts and the signature headers are not fixed:
   accepted; *Change* step 2 fixes all three and `test_capa_export_html.py` checks them.
6. Marked blocking — DATA-13 forbids scripts on every page, but the UI is Streamlit; and
   "unchanged" cannot hold for carriage returns and control characters: accepted. DATA-13 now has
   part (a), the static export page, and part (b), the UI (text components only, no
   `unsafe_allow_html`), and names what HTML does with line ends and control characters; *Out of
   scope* says so.
7. Should fix — CA-r and FDA-11 still say a failed call keeps only `input_sha256`: rejected for
   this spec; it is a Level 2 update at spec 3-pre's close (its *Out of scope*), done before this
   spec is approved.
8. Should fix — "complete CAPA file" overstates: links to complaint, MDR and NC records are not
   modelled: accepted; ISO-4.2.5 and FDA-insp are marked partial, *Out of scope* says what is
   missing.
9. Should fix — the export carries every user's name and unscreened free text, with no access
   control: accepted as wording; *Out of scope* → *Demo data only*.
Not found by the critique: a wrong implementation of the package (filter, current revision,
signatures) that passes the key tests.

## Files to read
- `CLAUDE.md` → *Product rules*; `sop/SOP-CAPA-001.md` §13.3, §13.6, §14; `DOMAIN_MODEL.md` §5.1,
  §10.1 (CA-r), §10.3 (ISO-4.2.5), §10.4 (FDA-insp, FDA-11, FDA-820.35), §10.6 (DATA-13)
- `capa/model.py`, `capa/audit_trail.py`, `capa/signatures.py`, `capa/state_machine.py`,
  `capa/event_details.py`, `capa/store.py`, `capa/agent_runner.py`
- `specs/2026-12-03-event-details.md` (spec 3-pre)
- `specs/capa-export/key_tests/` (all four files)

## Files to change
- `capa/export.py` (new)
- `tests/product/test_capa_export_package.py`, `tests/product/test_capa_export_html.py`,
  `tests/product/test_capa_export_escaping.py`, `tests/product/test_capa_export_random_text.py`
  (new, key test copies)
- Executor tests only as new files `tests/product/test_capa_export_*_extra.py`, if it adds any.

## Outside git
none

## Acceptance criteria
`$BASE` = the merge base with `main`; `py` = `.venv/bin/python`. *On BASE*: every row run on a
clean clone of `main` `cac772e` (spec 3-pre merged and closed) on 2026-12-04.

| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE | harness | PASS (`5379 passed`, ruff 0 files, secrets OK, `RESULT: PASS`) |
| 2 | `py -m pytest -q -p no:cacheprovider tests/product/test_capa_export_package.py` | all pass, 0 skipped | ISO-4.2.5, CA-r, FDA-11, FDA-insp | FAIL (no file: exit 4) |
| 3 | `py -m pytest -q -p no:cacheprovider tests/product/test_capa_export_html.py` | all pass, 0 skipped | ISO-4.2.5, CA-r, FDA-11, FDA-820.35, DATA-13 | FAIL (no file: exit 4) |
| 4 | `py -m pytest -q -p no:cacheprovider tests/product/test_capa_export_escaping.py` | all pass, 0 skipped | DATA-13, ISO-4.2.5 | FAIL (no file: exit 4) |
| 5 | For each file in *Key tests*: `shasum -a 256` of the target | equal to the digest in *Key tests* | harness (integrity of the key test copies only) | FAIL (four targets missing: `No such file`) |
| 6 | Block 6 below | prints nothing, `exit 1` | harness | PASS (nothing listed, `exit 1`) |
| 7 | Block 7 below (sandboxed) | `ok unknown_record 2 3` and the file `$TMPDIR/capa-export-demo.html` | ISO-4.2.5, DATA-13 | FAIL (`ModuleNotFoundError: capa.export`) |
| 8 | (PO) Open `$TMPDIR/capa-export-demo.html` (written by row 7) in a browser | *PO acceptance* below | ISO-4.2.5, DATA-13 | n/a — PO check |
| 9 | `py -m pytest -q -p no:cacheprovider tests/product/test_capa_export_random_text.py` | all pass, 0 skipped | DATA-13, ISO-4.2.5 | FAIL (no file: exit 4) |

Block 6 (scope: every changed file is in *Files to change*, or is this spec and its key tests):
```
git diff --name-only $BASE..HEAD | grep -v -x -E 'capa/export\.py|tests/product/test_capa_export_(package|html|escaping|random_text)\.py|tests/product/test_capa_export_[a-z_]+_extra\.py|specs/2026-12-04-capa-export\.md|specs/capa-export/key_tests/test_capa_export_(package|html|escaping|random_text)\.py'; echo "exit $?"
```

Block 7 (outside pytest: a CAPA opened from a complaint whose description holds markup, its
problem section returned once and signed, exported; an unknown id refused; the page written for
the PO):
```
py - <<'EOF'
import json, os
from datetime import datetime, timezone
from pathlib import Path
from capa.export import ExportError, export_capa
from capa.model import Meaning, RiskClass, Role, User
from capa.signatures import SimulatedIdentity, sign, signed_payload_hash
from capa.state_machine import StateMachine
users = {"qam": User("qam", "QA Manager", frozenset({Role.QAM})), "owner": User("owner", "CAPA Owner", frozenset())}
clock = lambda: datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
qam, owner = SimulatedIdentity(users["qam"]), SimulatedIdentity(users["owner"])
m = StateMachine(users, clock)
text = "Alarm silent <script>alert(1)</script> & \"quoted\""
e = m.receive_event(qam, "QE-0001", {"schema_version": "1", "source": "complaint", "received_on": "2026-12-04", "product": "Pump X200", "lot": None, "description": text})
p = {"risk_class": RiskClass.LOW, "rationale": "Alarm failure.", "owner_id": "owner"}
m.fire("QE-0001", "triage_open_capa", qam, (sign(qam, Role.QAM, Meaning.APPROVED, signed_payload_hash(e, "triage_open_capa", p), clock),), **p)
c = m.save_section_content("CAPA-0001", owner, {"statement": "first <b>draft</b>"}, "draft")
r = {"comment": "Name the lot."}
c = m.fire("CAPA-0001", "return_section", qam, (sign(qam, Role.QAM, Meaning.REJECTED, signed_payload_hash(c, "return_section", r), clock, r["comment"]),), **r)
c = m.save_section_content("CAPA-0001", owner, {"statement": "second draft, lot unknown"}, "draft")
h = signed_payload_hash(c, "approve_problem_risk", {})
m.fire("CAPA-0001", "approve_problem_risk", qam, (sign(owner, Role.SECTION_AUTHOR, Meaning.AUTHORED, h, clock), sign(qam, Role.QAM, Meaning.APPROVED, h, clock)))
out = []
try:
    export_capa(m, "QE-0001")
except ExportError as error:
    out.append(error.code)
x = export_capa(m, "CAPA-0001")
package = json.loads(x.json_text)
assert package["events"][0]["details"]["description"] == text and "<script>" not in x.html
problem = package["sections"][0]
out.append(str(len(problem["revisions"])))
out.append(str(sum(len(r["signatures"]) for r in problem["revisions"])))
Path(os.environ["TMPDIR"], "capa-export-demo.html").write_text(x.html, encoding="utf-8")
print("ok" if len(out) == 3 else "bad", *out)
EOF
```

## PO acceptance
- [x] Open `$TMPDIR/capa-export-demo.html` (criterion 7) in a browser → a readable page: the
  summary, the people, the event with its description shown as typed (the `<script>` text visible
  as text, no pop-up), the problem section with revision 2 marked "(current)" on top and revision 1
  marked "(superseded; current: revision 2)" with the return comment, and the audit trail.
- [x] Print the page to PDF from the browser → every part of the page is in the PDF.
- [x] The layout of C6 (content as indented text) is readable enough for the demo; if not, say
  what to change (a later spec, or 3b).

## Out of scope
- A field-by-field layout of each section (C6); a PDF made by the program (backlog *CAPA file
  export as PDF*); a dashboard.
- Writing files, a command line, the UI's download button (spec 3b, C7).
- A trail entry or log of each export (C4); access control on who may export.
- A check of the trail chain inside the export (C3); a check that each stored agent input matches
  its `input_sha256` (spec 3-pre, *Known limits*).
- Links to complaint, MDR and NC records outside the trail (no entity yet): the export is
  complete for the records modelled today, not yet for SOP §14.5's linked records.
- **Demo data only** (Codex critique, finding 9): the export carries every user's name and the
  free text of events, sections and agent inputs, unscreened (spec 3-pre, C7). It is for the demo's
  fictitious data; before real data it needs access control on who may export and a decision on
  screening or redacting external text and names.
- What HTML itself does with line ends and control characters in shown text (DATA-13 (a)): a
  carriage return is shown as a line break, other control characters as the browser shows them;
  the JSON keeps them exactly.
- D4: no agent input is built from the package or its page.
- Level 2 updates at loop close (*Verified by* and status of ISO-4.2.5, CA-r, FDA-11, FDA-insp,
  FDA-820.35, DATA-13 in `DOMAIN_MODEL.md` §10): Claude, with their own critique.
