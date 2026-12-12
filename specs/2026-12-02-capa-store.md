# CAPA store: SQLite audit trail replayed on load, and signed section content

Date: 2026-12-02 · Status: DONE (merged `e1f6d72`, 2026-12-03; approved by the PO in chat, 2026-12-02; the CAPA file
export moves to spec 3, as *Decisions of the PO* proposes)
Critique: round 1 done (Codex, 2026-12-02, `logs/critique/sc-capa-store.md`: 3 blocking, 4 should fix, 1 minor, all accepted; *Spec-time record*); round 2 done (`logs/critique/sc-capa-store-r2.md`: nothing blocking, 5 should fix, 1 minor, 2 ambiguities; 7 accepted, 1 not, *Spec-time record*). No round 3 (stop rule agreed with the PO: none without a blocking finding)

## Problem
Everything the state machine records lives in memory and is lost when the process ends. A
section revision has a number, a status and signatures, but no content: a signature fixes "the
investigation, revision 2, was approved", not what the investigation said. So SOP §14.3 ("signed
sections are locked") has nothing to lock, and the `INVESTIGATION` guards and the UI that come
next have nothing to read.

## Why now
- What this unblocks or solves now: the next two specs of *Persistence and minimal UI*
  (the open-work list): the `INVESTIGATION` approval guards, which read the stored, signed
  investigation content, and the minimal Streamlit UI, which needs records that survive a
  restart. The MVP order puts this item next (*MVP order after Loop 10*).
- What happens if it is not done: no demo can keep a CAPA between two runs; a signature binds no
  text; the guards stay stubs.

## Decisions of the PO (chat, 2026-12-02)
- **D1 — three specs** (option B of *Harness proposal: shorter specs*, the open-work list): (1) this
  spec: storage, the trail check on load and section content locked by signatures; (2) the
  `INVESTIGATION` approval guards reading the stored, signed content; (3) the minimal Streamlit
  UI.
- **D2 — "repeat the history" on load** (option 1): the store keeps only the audit trail. Loading
  replays every stored step through the state machine under the current rules and signatures, and
  requires every rebuilt entry to equal the stored one. What this detects is a change to data that
  a signature or a rule covers; data none covers, and a whole history rebuilt with fresh simulated
  signatures, can be rewritten unseen (*Out of scope*, known limits). Accepted consequence: when a later spec
  changes a rule (spec 2's guards, for example), a store written before may no longer load; demo
  data is then rebuilt. The alternative not taken: a snapshot of each record bound by a hash in
  each entry (keeps old stores loadable, re-checks no rule or signature, two copies of the data).

Open for the PO at approval: the CAPA file export (SOP §14.5, in the backlog item) moves to
spec 3, where the UI offers it; this spec only makes the data it exports exist.

## Requirements
| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| CA-r | Records of the investigation and action are kept: each section revision keeps its content; every content save is a trail entry holding the full text and its reason (SOP §14.1: who, what, when, why); the event source is in the trail; the trail is stored and rebuilt identically (SOP §14.1) | 2, 3, 4, 5 |
| ISO-4.2.5 | Records retrievable and changes identifiable: the stored trail is append-only (database triggers, a save that refuses a diverging trail); a signed or returned revision is never edited, a new revision starts empty; loading refuses a store whose signed or rule-checked data was changed, and a save that fails part-way writes nothing (SOP §14.3) | 2, 3, 4, 5 |
| FDA-11 | Signature linkage to the record: the signed payload covers the content of every section's current revision, so a signature made before a content change is refused; loading re-checks every stored signature against the rebuilt record | 2, 4, 5 |

Not covered: retention (SOP §14.4), export (SOP §14.5, spec 3), access control and real identity
(`DOMAIN_MODEL.md` §5.1, still simulated), a tamper seal outside the database (see *Out of
scope*).

## Change
Names and signatures below are the public interface the key tests use; keep them exactly.

1. **`capa/model.py`**: `SectionRevision` gets a last field `content: str = "{}"`, the canonical
   JSON text (step 2) of the revision's content. Every revision the state machine opens (at CAPA
   creation, by `return_section`, by entering a section state again) starts with `"{}"`: content
   is never copied from an earlier revision.

2. **`capa/state_machine.py`**:
   - `CONTENT_MAX_BYTES = 65536`, `CONTENT_MAX_DEPTH = 8`.
   - `canonical_content(content: object) -> str` returns
     `json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)`, or raises
     `TransitionRejected("invalid_params")` when any of these fails: (a) `type(content) is dict`;
     (b) every value inside it, at any depth, has exactly one of the types `str`, `int`, `bool`,
     `NoneType`, `list`, `dict` (`type(v) is …`: subclasses such as `IntEnum`, `str` subclasses or
     `OrderedDict`, and `float`, `tuple`, `set`, `bytes` are refused); (c) every key of every dict
     has type exactly `str`; (d) nesting depth ≤ `CONTENT_MAX_DEPTH`, where the top-level dict is
     depth 1 and each `list` or `dict` inside adds 1; (e) the returned text encodes to UTF-8
     (strict; a lone surrogate in a key or value is refused) and is at most `CONTENT_MAX_BYTES`
     bytes; (f) `json.dumps` itself does not raise (an `int` with more digits than Python's
     conversion limit raises `ValueError`: refused). The order in which (a)–(f) are checked is
     free; all give the same code. A value inside a list counts as a value for (b); keys are
     checked by (c) only. Depth counts containers, empty ones included; scalars add nothing.
   - `receive_event` writes its trail entry with `params=(("source", source),)` (today `()`);
     nothing else changes in it.
   - New method `save_section_content(capa_id: str, actor: Identity | AgentActor,
     content: Mapping[str, object], reason: str) -> CapaRecord` (`reason` required, no default:
     SOP §14.1 asks why for every change). Checks, in this order, each raising
     `TransitionRejected(<code>)` and changing nothing:
     1. `capa_id` is not a `str`, or not a key of `self.capas` (an event id included) →
        `unknown_record`;
     2. the actor, exactly as `fire` checks it: an `AgentActor` → `agent_not_allowed`; an
        identity whose user is not registered or differs from the registered one →
        `unknown_actor`;
     3. the CAPA's state is not one of the six section states (`SECTION_STATES` values) →
        `forbidden_transition`;
     4. the actor is not the author of the state's section (the assigned section author, else the
        CAPA owner, as `fire` uses it) → `wrong_role`;
     5. the section's current revision (highest number) is not `open` → `revision_locked`;
     6. `canonical_content(content)` refuses it → `invalid_params`;
     7. `reason` is not of type exactly `str`, or `reason.strip()` is empty → `invalid_params`.
     Checks 6 and 7 give the same code, so their order between them is free.
     Then, with `now` from the clock: the current revision is replaced by a copy whose `content` is
     the canonical text (number, status, author, signatures and every other revision unchanged);
     the CAPA's state is unchanged; one trail entry is appended with `actor_id` = the user's id,
     `record_kind="capa"`, `record_id=capa_id`, `action="section_content_saved"`,
     `before_state = after_state` = the state's value, `reason=reason` (unchanged, not stripped),
     `params=(("content", <text>), ("revision", str(<number>)), ("section", <section value>))`,
     `signatures=()`, `revisions_opened=()`. It returns the updated record, also stored in
     `self.capas`. A save may repeat: each one replaces the open revision's content and adds an
     entry.

   - **Preserved rules** (existing behaviour of `fire`, `receive_event` and the clock, unchanged by
     this spec; the store's replay relies on them, so `test_machine_rules.py` fixes them): the clock
     must return an aware datetime (a naive one raises `ValueError`); only `cancel` accepts the
     param sets `{reason}` and `{reason, successor_id}`, every other transition its exact param
     set (`invalid_params`); `containment_needed` is exactly a `bool`; `trigger` is exactly
     `"window_elapsed"`; `target_section` is a `Section`; `signatures` is a `tuple`
     (`invalid_signature`); each expected signature matches only a signature with the same signer
     id, the same role and, for a rejection, the same comment (`invalid_signature`); a HoQ
     co-signer is any registered HoQ other than the actor, whatever the order of the ids;
     `cancel` with `reason="opened_in_error"` and an explicit `successor_id=None` is accepted and
     its entry records `("successor_id", None)`.

3. **`capa/signatures.py`**: in `signed_payload_hash`, each item of `current_revisions` gains the
   key `content_sha256`, the sha256 hex of the revision's `content` encoded as UTF-8. The whole
   payload is then, for a `CapaRecord` (an event keeps `owner_id: null`, `section_authors: []`,
   `current_revisions: []`): `{"record_kind", "record_id", "state", "risk_class", "owner_id",
   "section_authors", "current_revisions", "transition", "params"}`, with `current_revisions` one
   item per `Section` in enum order, for the highest-numbered revision of that section:
   `{"section": <value>, "number": <int>, "status": <value>, "content_sha256": <hex>}`; hashed as
   today (`canonical_json`, sha256 of its UTF-8). Nothing else changes in the file.

4. **`capa/store.py`** (new). Imports `canonical_json` from `capa/signatures.py` (it is the same
   object, `capa.store.canonical_json is capa.signatures.canonical_json`) and uses no other JSON
   serialization for entries.
   - `SCHEMA_VERSION = "1"`; `class StoreError(Exception)` with `code: str` (one of
     `schema_mismatch`, `trail_corrupt`, `replay_failed`, `diverged`, `write_failed`) and `detail: str` (free
     text, never tested).
   - **Row text** of an entry: `canonical_json(entry)`. **Schema** (exactly these statements):
     ```
     CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)
     CREATE TABLE trail (seq INTEGER PRIMARY KEY, hash TEXT NOT NULL, entry TEXT NOT NULL)
     CREATE TRIGGER trail_no_update BEFORE UPDATE ON trail BEGIN SELECT RAISE(ABORT, 'append-only'); END
     CREATE TRIGGER trail_no_delete BEFORE DELETE ON trail BEGIN SELECT RAISE(ABORT, 'append-only'); END
     ```
     `meta` holds exactly the keys `schema_version` (`"1"`), `head_seq` (the number of rows, as
     decimal text) and `head_hash` (the last row's hash, or 64 zeros when there is none).
   - `CapaStore(path: Path)` keeps the path and does no I/O.
   - **Schema check** (load and save): the objects of `sqlite_master` whose name does not start
     with `sqlite_` are exactly `table meta`, `table trail`, `trigger trail_no_update`,
     `trigger trail_no_delete`; the columns of `trail` are `seq, hash, entry` and of `meta` are
     `key, value`, in that order; `meta` has exactly the three keys and `schema_version` is `"1"`.
     Otherwise `schema_mismatch`. Column types, constraints and trigger bodies are not compared
     (a trigger rewritten under the same name passes; the replay still checks every row). Any `sqlite3.Error` while opening or reading (a file that is
     not a database included) is `schema_mismatch`.
   - **Row check** (load and save), on the rows ordered by `seq`, after the schema check: row `i`
     (from 1) has the integer `seq == i`; its `hash` and `entry` columns are text; `entry` parses
     with `json.loads` to an object whose keys are exactly the field names of `AuditTrailEntry`,
     whose `"seq"` is a JSON integer (not `true`, not `1.0`) equal to `i`, and whose `"hash"`
     equals the row's `hash` column; `head_seq` is exactly `str(<number of rows>)` and
     `head_hash` as defined above. Otherwise `trail_corrupt`. The row check does not look at
     `prev_hash`, at the hash value or at the canonical form: the replay does.
   - `load(users: Mapping[str, User], clock: Callable[[], datetime], guards: Mapping[str, Guard]
     | None = None) -> StateMachine`. A missing file, or a database with no object in
     `sqlite_master` (a zero-byte file included), gives `StateMachine(users, clock, guards)` and
     creates no file. Otherwise: schema check, row check, then **replay**: a new
     `StateMachine(users, <replay clock>, guards)` (its own `ValueError` for an unknown guard name
     propagates unchanged); walking the rows from the first, the row at the current position
     drives one call, by its `action`:
     - `event_received`: `receive_event(identity, record_id, <param source>)`;
     - `section_content_saved`: `save_section_content(record_id, identity,
       json.loads(<param content>), reason)`;
     - a transition name of `TRANSITIONS`: `fire(record_id, action, identity, signatures,
       **params)`;
     - one of `AGENT_ACTIONS`: `trail.append_agent(timestamp, agent=AgentActor(actor_id,
       model_id, prompt_version), prompt_sha256, record_kind, record_id, action,
       state=before_state, reason, params)` with `params` as stored (each pair a tuple);
     - anything else (`capa_created` included: it is only ever produced) → `replay_failed`.
     `identity` is `SimulatedIdentity(users[actor_id])`. Params are the stored pairs, with the
     values of `risk_class` turned into `RiskClass` and of `section` and `target_section` into
     `Section`. Signatures are rebuilt field by field (`role` → `Role`, `meaning` → `Meaning`,
     `timestamp` → `datetime.fromisoformat`). The replay clock returns
     `datetime.fromisoformat(<the driving row's timestamp>)` for the whole call. The entries that
     call appended must equal, by row text, the stored rows at the current position (a call that
     appends none, or more than remain, fails); the position then moves past them. Any exception
     while decoding a row or making the call (a `TransitionRejected`, a missing user or key, a bad
     enum value, an `AgentConfigError`), and any difference, → `replay_failed`. After the last row
     the machine's `clock` is set to `clock` and the machine is returned: its `events`, `capas`
     and `trail.entries` equal those of the machine that wrote the store.
   - `save(machine: StateMachine) -> int`, in one SQLite transaction (`BEGIN IMMEDIATE`), all or
     nothing: create the schema and the three `meta` rows when the database has no object; schema
     check; row check; the stored rows' texts must equal the row texts of the first entries of
     `machine.trail.entries`, and there must not be more stored rows than entries, otherwise
     `diverged`; insert the remaining entries as rows `(seq, hash, row text)`; set `head_seq` and
     `head_hash`; commit; return the number of rows inserted. Any `StoreError` rolls back and
     nothing is written. Every connection is opened with `sqlite3.connect`. Before
     `BEGIN IMMEDIATE`, `save` reads the objects of `sqlite_master` once. A `sqlite3.Error` while
     opening, reading or checking (that first read included: a file that is not a database) is
     `schema_mismatch`; one from `BEGIN IMMEDIATE` (a locked database, for example), or while
     creating the schema, inserting rows, updating `meta` or committing, is `write_failed`, rolled
     back when a transaction is open: no object, row or `meta` value changes, and a later save
     on the same file works. `save` checks no rule:
     the replay at the next `load` does.

5. **Key tests:** copy the five files of *Key tests* byte for byte to their targets.

6. No other file changes. No new dependency (`sqlite3` is in the standard library). Existing tests
   are not edited and must keep passing.

## Agent card
none

## Risk class
- `capa/store.py` — High — the only check of stored data: a load that accepts a changed trail
  shows a forged record or signature as genuine, and nothing later re-checks it; test gaps: block
  in round 1 — it guards the audit trail (FDA-11, ISO-4.2.5).
- `capa/state_machine.py` — High — `save_section_content` decides who may write a section and
  that a signed revision never changes; nothing later catches a wrong write; test gaps: block in
  round 1 — it guards signed records.
- `capa/signatures.py` — High — the signed payload decides what a signature binds; a payload
  without the content lets a signed text change unseen; test gaps: backlog — one key added to an
  existing payload, the rest unchanged and covered by the existing signature tests.
- `capa/model.py` — High — `SectionRevision.content` becomes stored, signed content: a wrong
  field or default gives a wrong signed record that nothing later detects; test gaps: block in
  round 1 (Codex critique, finding 2).
Spec class: High · `/review` round cap: 3

## Key tests
Written 2026-12-02, revised after both Codex rounds: 333 cases (counted by `pytest`: section
content 90, round trip 13, tamper 197, oracles 5 property tests, machine rules 28). Five files, in
`specs/capa-store/key_tests/`. On the reference implementation `scripts/check` gives
`RESULT: PASS` (5000 passed, ruff clean).

| File | Target in tests/ | Rule it guards (req. IDs) | Criterion # | sha256 |
|------|------------------|---------------------------|-------------|--------|
| `test_section_content.py` | `tests/product/test_section_content.py` | content form and limits; who may save, when, check order; the mandatory reason; locked revisions; new revisions start empty; the signature binds the content of every section; the event source in the trail; `canonical_json` unchanged (CA-r, ISO-4.2.5, FDA-11, CA-c) | 2 | `b2a9070de40b67371e1abf61f2c92cbc00fd10176115212b77fb7960a7c15f52` |
| `test_store_roundtrip.py` | `tests/product/test_store_roundtrip.py` | a history using every action saves and loads identically; save after each call appends only that call's entries; append-only (triggers, `diverged`); empty and missing files; guards passed through (CA-r, ISO-4.2.5, FDA-11) | 3 | `a6ae1b7d500f204b778a12e8975201799db83c951865c6900f03c10c197e463a` |
| `test_store_tamper.py` | `tests/product/test_store_tamper.py` | every code from an input that gives only it: each entry field changed in a first and three later rows; changes with a recomputed chain; deleted, swapped, forged and truncated rows; head, hash column, JSON form; every schema change; users and rules that no longer replay; every guard passed to `load` used; a write failure at each write step of a new and of an existing store changes nothing (`write_failed`); a blank reason refused by the replay; the known limits as documented behaviour (CA-r, ISO-4.2.5, FDA-11) | 4 | `ec7a27d5dfbe49761e3d80f65225ab7473a525a4d0130bd50b19f4be058434e8` |
| `test_store_oracles.py` | `tests/product/test_store_oracles.py` | one oracle per High module, written from this spec alone (CA-r, ISO-4.2.5, FDA-11) | 5 | `dc1b52585c30168556dc73125a79320f62793619387820285c5391ec304ac8cd` |
| `test_machine_rules.py` | `tests/product/test_machine_rules.py` | pre-existing state machine rules the store replays and the sweep showed untested: the clock, parameter types and sets, signature signer, role and comment, the HoQ co-signer, an explicit empty successor (CA-r, ISO-4.2.5, FDA-11, CA-f) | 10 | `d9470c5a4875816fe7f37cee932327d1aead5026973eb90f3f4f817f074a6118` |

Checklist (HARNESS.md → *Test strength*), per rule; file names without `test_` / `.py`:
- **Content form** (`canonical_content`, `section_content`): (a) 65536 / 65537 bytes with
  two-byte characters, a text under 65536 characters but over 65536 bytes; depth 8 / 9 ending in a
  scalar, a list and a dict; (b) a bad value or key as a later element of a list and a later key
  of a nested dict; (c) each of the six allowed types accepted, near misses (`float`, NaN,
  `tuple`, `set`, `bytes`, `str` subclass, `IntEnum`, `object`, non-`dict` top level,
  `OrderedDict`, non-`str` keys, lone surrogates in a key and a value, an over-long `int`)
  refused; (d) one code; (e) sorted keys and unescaped non-ASCII in the exact text.
- **Who saves, when, why** (`save_section_content`, `section_content`): (a) n/a (no numeric
  limit); (b) the second save replaces the first; a later section (each of the six) writes only its
  own revision; (c) every non-section state refused, every role that is not the author refused,
  assigned author and QAM-as-owner accepted, `signed` and `returned` refused; a reason that is
  empty, blank, not a `str`, a `str` subclass or missing refused, a reason with spaces and
  non-ASCII kept verbatim; (d) the codes, each alone, and their order on inputs that break two
  (every earlier code wins over a blank reason); (e) the entry's `revision` param differs from the
  section and the number (revision 2), every entry field checked, the reason in the entry.
- **Signature binding** (`signed_payload_hash`, `section_content`): the content of each of the six
  sections changes the hash, a non-current revision does not; a stale signature refused after a
  save in the same section and in another section; a fresh one accepted and kept on the signed
  revision with its content; `canonical_json` of a frozenset and of a non-`str` enum unchanged.
- **Store round trip and append-only** (`store_roundtrip`): (a) save returns 0 on a second call
  and each call's own count (1 or 2 entries); a shorter machine and a longer one with a changed
  entry are both `diverged`; (b) the stored rows and the loaded entries are compared in full, not
  only the first; (c) every action kind is in the history (checked by the test), every schema
  object created; (e) rows hold seq, hash and canonical text each from its own entry; the live
  clock, users and guards are those passed in.
- **Store load and save checks** (`store_tamper`): (a) head seq ± 1, head hash of the row before
  the last; truncation at an operation boundary (accepted, *Out of scope*) and one entry inside it
  (refused); a write failure (injected through an SQLite authorizer or a same-name trigger) at
  `BEGIN`, each schema step, the `meta` insert, the first and second row, the head update and
  `COMMIT`; each of the 24 guards overridden to fail; (b) each change in the first row and in three later rows (signed transition,
  agent entry, content save); deleted first, middle and last rows; (c) every field of
  `AuditTrailEntry`, every schema object, every `meta` key; a trigger body rewritten under its
  name loads and the next save appends; (d) `schema_mismatch`, `trail_corrupt`, `replay_failed` and `write_failed` each from
  inputs that give only it, `diverged` in the round trip file; (e) a changed signer, a dropped
  signature, a changed content and rationale after a recomputed chain are each refused by the
  replay, and so is an empty or blank content-save reason; after a failed write no object, row or
  `meta` value changed and a later save works; a rechained agent output, content-save reason and
  event source load (documented limits).
- **Replayed machine rules** (`machine_rules`): (a) `trigger` values sorting before and after
  `window_elapsed`, signer ids sorting before and after the expected one, comments sorting both
  ways; (c) a naive clock refused and an aware UTC one accepted; four non-bool
  `containment_needed`, four non-`Section` `target_section`; (d) one code per case; (e) the stored
  `successor_id` null replays.

Mutation sweep (spec time), record `logs/critique/capa-store/sweep-record.md`: reference
implementation `logs/critique/capa-store/reference-implementation.patch` (sha256
`79dd45d72ef0449191a5c2635a7b877795559ed9e37050095f839b82337329e7`) on a temporary clone of
`main` `010a61c`; files `capa/store.py`, `capa/state_machine.py`, `capa/signatures.py`,
`capa/model.py` (whole files); suite: the five key tests. Round 2, full sweep `sweep-r2-1`: kind 1
(guard removed) 95, caught 65, survived 30; kind 2 (comparison) 524, caught 454, survived 70; kind
3 (integer ±1) 70, caught 55, survived 15; no invalid. Kinds not covered: every kind other than
1–3. The 115 survivors on the whole suite (`sweep-r2-2-full`): 52 caught by existing tests, 63
survive; one gap among them (a schema-creation failure reported as `schema_mismatch`) fixed by a
key test case and caught in `sweep-r2-3-survivors`. Result, **62 survivors, every one judged**: 61
equivalent, 1 `unspecified` (the text of an error message), 0 gaps. Gaps found and closed on the
way: eight in new code in round 1, the schema-creation one in round 2, and fourteen in
pre-existing `state_machine.py` code (S02, S15/S16, S18, S19, S20, S22, S31–S34, S49/S50, S60 of
the record), each closed by a `test_machine_rules.py` case checked to fail on its mutant.
After round 2 of the critique `capa/store.py` changed (the read before `BEGIN`, `write_failed`
for `BEGIN`, rollback only in a transaction): `sweep-r3-store` (that file, key tests) 168 mutants,
154 caught, 14 survive; on the whole suite (`sweep-r3-store-full`) the same 14 survive: the 14
`store.py` survivors of round 2, at shifted lines, already judged equivalent.
Hand mutations (rerun on the final reference, `hand-mutations-r3.json`): 14 (a wrong field read, only the first entry compared, a rule across store and
machine, a copied content, a wrong revision written, an empty or blank reason, a wrong write code,
a wrong content default): 13 caught, H10 equivalent (agent entries have equal before and after
states). A `save` without its transaction is caught only by the write-failure cases.
Oracle: `test_store_oracles.py`, five property tests (`hypothesis`, `max_examples` 250 / 150 /
60, `derandomize=True`) against oracle functions written by a subagent given only this spec and
the existing type definitions, never the reference implementation
(`logs/critique/capa-store/oracles-from-subagent.py`), copied unchanged. Its notes found two
defects of the reference (a long `int`; `"seq": true`) and eight unclear sentences, all fixed
(*Spec-time record*). The generators favour the normal case so every code is reached (checked:
each of the seven save outcomes, both row-check codes and acceptance occur). The oracle predates
the mandatory reason: the property test passes a valid reason, and the reason rules are key test
cases in `section_content`.

## Spec-time record
Oracle notes (the subagent's list of ambiguities, 2026-12-02) and what was done with each:
- Accepted, text fixed: (1) an `int` too long for `json.dumps` is refused, rule (f) added (the
  reference implementation raised `ValueError` instead: a defect the oracle found, now a key test
  case); (4) a non-`str` `capa_id` is `unknown_record`; (9) the entry's `"seq"` must be a JSON
  integer (the reference accepted `true` for row 1: a defect, now a key test case), the row check
  leaves `prev_hash`, the hash value and the canonical form to the replay; (10) `head_seq` is
  exactly `str(<rows>)`; (2), (3) depth and value wording made explicit; (8) column types,
  constraints and trigger bodies are not compared (stated).
- No change: (5) an actor that is neither an `AgentActor` nor an identity fails as `fire` fails
  today; (6), (7) a CAPA always has a revision per section, and the saved revision keeps its
  position; (11) the "no object" path is modelled by the key tests, not the oracle; (12) agreed.

Codex critique, round 1 (`logs/critique/sc-capa-store.md`; prompt `sc-capa-store-prompt.md`),
every finding accepted:
1. Blocking — a content save recorded no reason (SOP §14.1 asks why): `reason` added to
   `save_section_content` and to its entry (check 7), replayed from the stored entry; key test
   cases.
2. Blocking — `capa/model.py` was Low: now High and in the sweep (H14 a hand mutation on it).
3. Blocking — 60 pre-existing survivors unjudged: each judged (record), fourteen gaps closed by
   `test_machine_rules.py`.
4. Should fix — a trigger body rewritten under the same name was not tested: key test case, loads.
5. Should fix — save atomicity untested and no code for a write error: `write_failed` specified;
   a failure injected at three points mid-save (and at schema creation, found by the sweep) writes
   nothing; a non-transactional `save` is caught.
6. Should fix — the `_primitive` survivors were gaps, not `unspecified`: two `canonical_json`
   regression cases.
7. Should fix — D2 and ISO-4.2.5 wording too absolute: narrowed to signed or rule-checked data; a
   rebuilt history with fresh simulated signatures and a rechained content-save reason load, as
   documented limits (key test cases).
8. Minor — criterion 6 labelled as a harness integrity check only.

Codex critique, round 2 (`logs/critique/sc-capa-store-r2.md`; prompt
`capa-store/sc-capa-store-r2-prompt.md`), nothing blocking:
1. Should fix — the replay could accept a blank reason unseen: accepted; rechained empty and
   blank reasons are refused (`replay_failed`), key test case.
2. Should fix — the same-name trigger was tested on load only: accepted; the case now saves after
   loading and checks that one row is appended.
3. Should fix — the schema-creation test depended on file permissions and could not see a
   half-made schema; no `COMMIT` case: accepted; replaced by failures injected with an SQLite
   authorizer at `BEGIN`, a schema table, a trigger, the `meta` insert and `COMMIT` (new store:
   no object left, a later save works) and at `BEGIN`, `COMMIT`, a row insert and the head update
   (existing store: nothing changed). The spec now says connections are opened with
   `sqlite3.connect`. A schema made outside the transaction is caught.
4. Should fix — the event-source limit and the guards passed to `load` were not fully exercised:
   accepted; a rechained event source loads (documented limit); each of the 24 guards, all
   reached by the history (checked by a test), overridden to fail gives `replay_failed`.
5. Should fix — survivor S01 (`sorted(unknown)[0]` → `[-1]`) called a gap: not accepted. The
   mutant is in `StateMachine.__init__`, so the store's error and the machine's change together:
   a comparison of the two cannot catch it. The message text is pre-existing behaviour this spec
   does not define; the propagation itself is a key test case (`test_store_roundtrip.py`).
6. Minor — the order of checks 6 and 7 is not observable: accepted; the spec now says their
   order is free.
7. Ambiguity — `test_machine_rules.py` fixes rules the *Change* did not state: accepted; *Change*
   step 2 lists them under *Preserved rules*.
8. Ambiguity — a failure of `BEGIN IMMEDIATE` was unclassified: accepted; it is `write_failed`.
   To keep a file that is not a database `schema_mismatch` (an existing key test), `save` reads
   `sqlite_master` once before `BEGIN`.

Done: the sweep, the hand mutations and their record; every row run on a clean clone of `main`
(*On BASE*); the key test digests; both critique rounds and their fixes. Ready for the PO's
approval.

## Files to read
- `CLAUDE.md` → *Product rules*; `DOMAIN_MODEL.md` §2, §5.1; `sop/SOP-CAPA-001.md` §7.2, §14
- `capa/model.py`, `capa/state_machine.py`, `capa/signatures.py`, `capa/audit_trail.py`,
  `capa/guards.py`, `capa/agent_config.py`
- `tests/product/conftest.py`, `tests/product/test_audit_trail.py`,
  `tests/product/test_signatures.py`
- `specs/capa-store/key_tests/` (all five files)

## Files to change
- `capa/model.py`
- `capa/state_machine.py`
- `capa/signatures.py`
- `capa/store.py` (new)
- `tests/product/test_section_content.py` (new, key test copy)
- `tests/product/test_store_roundtrip.py` (new, key test copy)
- `tests/product/test_store_tamper.py` (new, key test copy)
- `tests/product/test_store_oracles.py` (new, key test copy)
- `tests/product/test_machine_rules.py` (new, key test copy)
- Executor tests only as new files `tests/product/test_store_*_extra.py` or
  `tests/product/test_section_content_extra.py`, if it adds any.

## Outside git
none

## Acceptance criteria
`$BASE` = the merge base with `main`; `py` = `.venv/bin/python`. Commands that need a pipe are in
the blocks under the table, never inside it. *On BASE*: every row run on a clean clone of `main`
`010a61c` on 2026-12-02 (rows 2–5 and 10 `no tests ran`, exit 4). Block 9 also run on the reference
implementation's clone (not BASE; a check that the command works as written): `ok 2 6`.

| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE | harness | PASS (`4667 passed`, ruff 0 files, `RESULT: PASS`) |
| 2 | `py -m pytest -q -p no:cacheprovider tests/product/test_section_content.py` | all pass, 0 skipped | CA-r, ISO-4.2.5, FDA-11 | FAIL (no file: exit 4) |
| 3 | `py -m pytest -q -p no:cacheprovider tests/product/test_store_roundtrip.py` | all pass, 0 skipped | CA-r, ISO-4.2.5, FDA-11 | FAIL (no file: exit 4) |
| 4 | `py -m pytest -q -p no:cacheprovider tests/product/test_store_tamper.py` | all pass, 0 skipped | CA-r, ISO-4.2.5, FDA-11 | FAIL (no file: exit 4) |
| 5 | `py -m pytest -q -p no:cacheprovider tests/product/test_store_oracles.py` | all pass, 0 skipped | CA-r, ISO-4.2.5, FDA-11 | FAIL (no file: exit 4) |
| 6 | For each file in *Key tests*: `shasum -a 256` of the target | equal to the digest in *Key tests* | harness (integrity of the key test copies only; it is no evidence that the Change works) | FAIL (targets missing: `No such file`) |
| 7 | Block 7 below | prints nothing, `exit 1` | harness | PASS (nothing listed, `exit 1`) |
| 8 | `git diff --stat $BASE -- tests/product/conftest.py tests/product/test_audit_trail.py tests/product/test_signatures.py tests/product/test_state_machine.py tests/product/test_state_machine_properties.py tests/product/test_guards.py` | empty: no existing test changed | CA-r, FDA-11 | PASS (empty diff) |
| 9 | Block 9 below (sandboxed) | `ok 2 6` | CA-r, ISO-4.2.5 | FAIL (`No module named 'capa.store'`) |
| 10 | `py -m pytest -q -p no:cacheprovider tests/product/test_machine_rules.py` | all pass, 0 skipped | CA-r, ISO-4.2.5, FDA-11, CA-f | FAIL (no file: exit 4) |

Block 7 (scope: every changed file is in *Files to change*):
```
git diff --name-only $BASE..HEAD | grep -v -x -E 'capa/(model|state_machine|signatures|store)\.py|tests/product/test_(section_content|store_roundtrip|store_tamper|store_oracles|machine_rules)\.py|tests/product/test_(store_[a-z_]+|section_content)_extra\.py'; echo "exit $?"
```

Block 9 (a demo of the public interface outside pytest: one CAPA saved, reloaded in a new
process, its signed content read back):
```
rm -f "$TMPDIR/c9.sqlite3"; py - "$TMPDIR/c9.sqlite3" <<'EOF'
import sys
from datetime import datetime, timezone
from pathlib import Path
from capa.model import Meaning, RiskClass, Role, User
from capa.signatures import SimulatedIdentity, sign, signed_payload_hash
from capa.store import CapaStore
users = {"qam": User("qam", "QAM", frozenset({Role.QAM})), "owner": User("owner", "Owner", frozenset())}
clock = lambda: datetime(2026, 12, 2, tzinfo=timezone.utc)
ids = {k: SimulatedIdentity(v) for k, v in users.items()}
store = CapaStore(Path(sys.argv[1]))
m = store.load(users, clock)
e = m.receive_event(ids["qam"], "E-1", "audit")
p = {"risk_class": RiskClass.LOW, "rationale": "r", "owner_id": "owner"}
m.fire("E-1", "triage_open_capa", ids["qam"], (sign(ids["qam"], Role.QAM, Meaning.APPROVED, signed_payload_hash(e, "triage_open_capa", p), clock),), **p)
c = m.save_section_content("CAPA-0001", ids["owner"], {"problem": "leak"}, "first draft")
h = signed_payload_hash(c, "approve_problem_risk", {})
m.fire("CAPA-0001", "approve_problem_risk", ids["qam"], (sign(ids["owner"], Role.SECTION_AUTHOR, Meaning.AUTHORED, h, clock), sign(ids["qam"], Role.QAM, Meaning.APPROVED, h, clock)))
store.save(m)
EOF
py - "$TMPDIR/c9.sqlite3" <<'EOF'
import sys
from datetime import datetime, timezone
from pathlib import Path
from capa.model import Role, Section, User
from capa.store import CapaStore
users = {"qam": User("qam", "QAM", frozenset({Role.QAM})), "owner": User("owner", "Owner", frozenset())}
m = CapaStore(Path(sys.argv[1])).load(users, lambda: datetime(2026, 12, 3, tzinfo=timezone.utc))
r = [x for x in m.capas["CAPA-0001"].revisions if x.section == Section.PROBLEM_RISK][0]
print("ok" if r.content == '{"problem":"leak"}' and r.status.value == "signed" else "bad", len(r.signatures), len(m.capas["CAPA-0001"].revisions))
EOF
```

## PO acceptance
none (no user-visible change; the UI is spec 3)

## Out of scope
- **Known limits of the tamper check** (accepted for the prototype; identity is simulated,
  `DOMAIN_MODEL.md` §5.1): (1) a forger who rewrites the stored chain consistently (recomputing
  every hash, and every signature's `record_hash`, which is not cryptographic) is not detected;
  without recomputing the signatures, the replay refuses any change to signed or rule-checked data
  (*Key tests*). Data no signature or rule covers (agent entries, unsigned drafts, the event
  source, the reason of a content save) can be rewritten with the chain; and since signatures are
  simulated, a whole history rebuilt with fresh signatures loads (both are key test cases, kept as
  documented behaviour). (2) Rows removed from the end together with an updated
  head, at an operation boundary, are not detected. A seal outside the database (a signed head
  kept elsewhere, real signatures) is for phase 2.
- Investigation content schema and the `INVESTIGATION` guards (spec 2); the UI, the users list
  of the demo and where the database file lives, and the CAPA file export (spec 3).
- Migration of stores across rule or schema versions: a store that no longer replays is rebuilt
  (D2).
- Contributors' inputs (`DOMAIN_MODEL.md` §3.2: recorded, not signing) and section content written by agents:
  only the section author saves.
- Concurrency beyond refusing a diverged save; retention (SOP §14.4).
- Level 2 updates at loop close (*Verified by* and status of CA-r, ISO-4.2.5, FDA-11 in
  `DOMAIN_MODEL.md` §10): Claude, with their own critique.
