# Quality event details are stored with the event; agent entries keep their input

Date: 2026-12-03 · Status: DONE (merged `0f8c38c`, 2026-12-04; approved by the PO in chat, 2026-12-03)
Critique: round 1 done (Codex, 2026-12-03, `logs/critique/event-details/sc-event-details.md`:
2 marked blocking, 2 should fix, 1 minor; 4 accepted, 1 turned into Claude's choice C7; *Spec-time record*)

## Problem
A quality event is stored as an id and a free source word (`receive_event(actor, event_id,
source)`): what happened, to which product, which lot, and when it was received are kept nowhere.
The agents' tests and evals feed them prepared files, so nobody noticed. And an agent trail entry
keeps the agent's output but only the sha256 of what it read. So the CAPA file export (spec 3a)
would have no event to show and no agent input, and the UI (spec 3b) would have nowhere to keep a
new event typed by a user, nor anything to rebuild an agent's input from after a restart.

## Why now
- What this unblocks or solves now: spec 3 of *Persistence and minimal UI* (the open-work list), split
  by the PO into this spec, then 3a (CAPA file export: the event and every agent's input and
  output in the package, SOP §14.5) and 3b (the UI: a new event typed by a user, walked to
  closure).
- What happens if it is not done: the exported CAPA file has no originating event and no record
  of what each agent read; a new event entered in the UI is lost on restart; an inspector cannot
  see what the triage decision was made on.

## Decisions of the PO (chat, 2026-12-03)
- **D1 — a prior spec:** storing the event details comes before the export (3a) and the UI (3b),
  in its own spec, because it changes the state machine and the trail.
- **D2 — the fields:** source (one of five), received date, product, optional lot or serial,
  description (free text). Left out on purpose: complainant personal data (the project keeps no
  structured personal data), attachments, and the company (one fictitious company for the whole
  demo, not a field of the event).
- **D3 — one versioned block**, like a section's content: a later agent that needs a new field
  adds a new version in its own spec; an optional field can be added without breaking stored
  events, a required one means rebuilt demo data (as in spec 1, D2).
- **D4 — never edited after receipt.** An error found before triage: the QAM closes the event
  with `triage_no_action` (rationale "entry error, replaced by <new id>") and receives it again.
  An error found after a CAPA is opened: it is corrected in the CAPA's signed problem section.
  No new transition.
- **D5 — agent entries keep their full input**, in this spec (not in 3b), because it changes what
  the trail keeps, like D1.
- **D6 — stored agent inputs are for people only** (PO, side chat, 2026-12-03). The trail,
  including the `input` params of agent entries, is a record for people (QAM, section authors,
  HoQ, an inspector through the export, the PO for validation) and for the export; the program
  only stores it, re-checks it on load and exports it. It is never part of any agent's input: each
  agent gets only the input its own builder makes for its task (least privilege, `CONTEXT.md`).
  Why: near-identical texts from several runs could make an agent take another agent's draft for
  the signed version; an instruction injected in an event description would repeat across
  entries; and the cost grows. If a later agent needs something another agent produced, it gets
  that one item, reviewed and signed by a person, decided in that agent's spec.

Claude's choices, open at approval:
- **C1 — the triage signature binds the details.** The signed payload of an event gains the
  sha256 of its details, so the QAM's triage signature covers what was received, and a stored
  history whose details were changed after triage no longer loads (spec 1's replay re-checks every
  signature). Before triage no signature covers them: a consistent rewrite of an untriaged event
  loads (*Out of scope*, known limit, as spec 1's unsigned data).
- **C2 — dates:** `received_on` is a calendar date, not after the machine clock's UTC date at
  receipt; no lower bound.
- **C3 — limits:** product 200 characters, lot 100, description 4000 (the text limit of the CAPA
  file schema v1).
- **C4 — the event id rule is unchanged** (any non-empty string not used yet). The `QE-0000`
  form of the CAPA file schema belongs to the export (3a) and the UI (3b).
- **C5 — refusals keep the code `invalid_params`**, with the details' error code as the detail,
  so the UI can say which field is wrong.
- **C6 — the source list is `capa.rca.EVENT_SOURCES`**, imported, not copied (*Test strength* →
  *Single source of truth*). The CAPA file parser keeps its own inline copy (unchanged here); a
  key test checks the two agree.
- **C7 — the description is free text a person types, not screened** (Codex critique, finding 2).
  Personal data: the event has no personal-data field (D2), the demo uses one fictitious company
  and made-up events, and the store lives in the git-ignored `data/` folder, never versioned; the
  description is not screened for personal data (like DATA-4's free text), and spec 3b's form
  tells the user not to type any. Real complaints would need a screening rule first (backlog
  item, proposed at loop close). Instructions in the text: the description is data; no agent
  reads it in this spec. The spec whose builder first gives it to an agent (3b) frames it as data
  and adds an injection case, as DATA-7 and DATA-11 did for their agents.

## Requirements
| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| FDA-820.35 | Complaint record fields: date received, device (product), identifier (lot or serial), nature and details (description) kept with the event, unchanged after receipt; complainant contact, corrective action and reply not kept (D2) | 2, 3, 4 |
| CA-r | Records: every event keeps its details in its trail entry and record; every agent run that reached the backend keeps its exact input in its trail entry, next to its sha256 (SOP §14.1) | 2, 3, 5 |
| ISO-4.2.5 | Records identifiable and retrievable: the details and agent inputs are stored, rebuilt identically on load, never edited after receipt (D4) | 3, 5, 6 |
| FDA-11 | Signature linkage: the triage signature's payload covers the event details (C1); the agent input is covered by the entry hash | 3, 5, 6 |

Not covered: the complainant's contact, corrective action and reply (FDA-820.35; D2); attachments;
a check that a stored input still matches its `input_sha256` on load (*Out of scope*).

## Change
Names and signatures below are the public interface the key tests use; keep them exactly.

1. **`capa/event_details.py`** (new):
   - Imports `EVENT_SOURCES` from `capa.rca` (the same object:
     `capa.event_details.EVENT_SOURCES is capa.rca.EVENT_SOURCES`).
   - Constants: `EVENT_DETAILS_VERSION = "1"`; `EVENT_DETAILS_KEYS = frozenset({"schema_version",
     "source", "received_on", "product", "lot", "description"})`; `PRODUCT_MAX_CHARS = 200`;
     `LOT_MAX_CHARS = 100`; `DESCRIPTION_MAX_CHARS = 4000`.
   - `class EventDetailsError(ValueError)`: `__init__(self, code: str)` calls
     `super().__init__(code)` and sets `self.code = code`.
   - `check_event_details(value: object, today: datetime.date) -> str`. A *text field* of maximum
     `n` is a value whose type is exactly `str`, that is not empty after `str.strip()`, whose
     `len` is at most `n`, and that encodes to UTF-8 (`"strict"`). Checks, in this order; the
     first that fails raises `EventDetailsError(<code>)`:
     1. `type(value) is dict` and `set(value) == EVENT_DETAILS_KEYS`, else `bad_shape`;
     2. `value["schema_version"]` is exactly the `str` `"1"`, else `bad_version`;
     3. `value["source"]` is a value whose type is exactly `str` and that is in `EVENT_SOURCES`,
        else `bad_source`;
     4. `value["received_on"]` is a value whose type is exactly `str`, that fully matches
        `[0-9]{4}-[0-9]{2}-[0-9]{2}` (`re.fullmatch`) and that `datetime.date.fromisoformat`
        accepts, else `bad_date`;
     5. that date is not after `today`, else `future_date`;
     6. `value["product"]` is a text field of maximum `PRODUCT_MAX_CHARS`, else `bad_product`;
     7. `value["lot"]` is `None` or a text field of maximum `LOT_MAX_CHARS`, else `bad_lot`;
     8. `value["description"]` is a text field of maximum `DESCRIPTION_MAX_CHARS`, else
        `bad_description`.
     On success it returns `json.dumps(value, sort_keys=True, separators=(",", ":"),
     ensure_ascii=False)`. It never changes `value`, never reads the system clock, and derives
     nothing from the text of `product`, `lot` or `description` (free text is data, SOP §13.6).

2. **`capa/model.py`**: `QualityEventRecord` gets a last field `details: str = "{}"` (the
   canonical text of step 1). Nothing else changes.

3. **`capa/state_machine.py`**: `receive_event(self, actor, event_id: str, details:
   Mapping[str, object]) -> QualityEventRecord` (the third parameter replaces `source`). In this
   order: (a) the actor check (`agent_not_allowed`, `unknown_actor`) and the QAM role check
   (`wrong_role`), as today; (b) `event_id` not a non-empty `str`, or already used →
   `TransitionRejected("invalid_params")` with an empty detail; (c) `now = self._now()`;
   (d) `text = check_event_details(details, now.date())`; an `EventDetailsError` becomes
   `TransitionRejected("invalid_params", <its code>)`; (e) the record is
   `QualityEventRecord(event_id, details["source"], EventState.TRIAGE_REVIEW, None, None, text)`
   and the trail entry is as today except `params=(("details", text),)`. A refusal changes no
   record and writes no entry. Nothing else in the file changes.

4. **`capa/signatures.py`**: the data hashed by `signed_payload_hash` gains the key
   `"event_details_sha256"`: for an event, the sha256 hex digest of `record.details` encoded as
   UTF-8; for a CAPA, `None`. Nothing else changes.

5. **`capa/store.py`**: the replay of an `event_received` entry calls `receive_event` with
   `json.loads(params["details"])` instead of `params["source"]`. Nothing else changes.

6. **`capa/agent_runner.py`**: every agent trail entry written after the input was serialized
   keeps it, as the first param `("input", payload)` (`payload`: the exact text sent to the
   backend). The params become: `agent_run_failed` / `backend_error`:
   `(("input", payload), ("input_sha256", input_sha256))`; `agent_output_rejected`:
   `(("input", payload), ("input_sha256", input_sha256), ("raw_output", …))` (raw output as
   today); `agent_proposal`: `(("input", payload), ("input_sha256", input_sha256), ("output",
   …), ("output_sha256", …))`. `agent_run_failed` / `invalid_input` keeps `params=()`. Nothing
   else changes (`Proposal` unchanged).

7. **Key tests:** copy the twelve files of *Key tests* byte for byte to their targets (four are
   new; eight replace copies of earlier specs' key tests whose calls or expected params change).

8. **Existing tests:** from the repo root, `git apply specs/event-details/test_updates.patch`, and
   change nothing else in those six files. The patch adds to `tests/product/conftest.py`
   `event_details(source="audit_finding", **changes)` (valid details; keyword arguments replace
   fields), and in the other five files only replaces the third argument of each `receive_event`
   call by `event_details(...)` of the same source (`"audit"` → `audit_finding`), maps the source
   list of `test_state_machine_properties.py` to schema values, and adds the import. No case is
   removed and no assertion changes. If the patch does not apply, stop and report
   (*HARNESS.md* → *Spec loop* step 2).

9. No other file changes. No new dependency. Every other existing test passes unchanged.

## Agent card
none (no prompt, model, output schema or tool changes; the runner only records more)

## Risk class
- `capa/event_details.py` — High — it decides which event record is accepted and handles
  untrusted text; nothing later re-checks the details; test gaps: block in round 1 — it is the
  only check of the new record.
- `capa/state_machine.py` — High — `receive_event` creates the record and its trail entry; test
  gaps: backlog — one method changes; the rest was judged in specs 1 and 2.
- `capa/signatures.py` — High — the signed payload decides what a signature binds; one key added;
  test gaps: backlog — the key test oracle of the payload hash covers every key.
- `capa/store.py` — High — the replay rebuilds the record; one call changes; test gaps: backlog —
  the round-trip and tamper key tests replay every action.
- `capa/agent_runner.py` — High — the trail entry of an agent run; three params tuples change;
  test gaps: backlog — key tests check every tuple exactly.
- `capa/model.py` — High — a record field; a dataclass field with a default only; test gaps:
  backlog — no logic.
Spec class: High · `/review` round cap: 3

## Key tests
Written at spec time. Collected tests per file, in table order: 186, 28, 2, 18, 90, 13, 9, 199, 28, 106, 6, 5 (690 in all). On the
reference implementation's clone the twelve files pass and `scripts/check` gives `RESULT: PASS`
(`5379 passed`). `test_agent_input_kept.py` holds two cases on unchanged agent entry point rules
that the spec-time sweep found untested (a non-text backend answer; a configuration key other
than its agent name).

Twelve files (another number than 3–6: four new files hold this spec's rules; eight replace
earlier specs' key test copies, which the executor may not edit, and change only the
`receive_event` calls, the expected params and one oracle key, each listed below).

| File | Target in tests/ | Rule it guards (req. IDs) | Criterion # | sha256 |
|------|------------------|---------------------------|-------------|--------|
| `test_event_details.py` | `tests/product/test_event_details.py` | `check_event_details` called directly: every code alone, check order, both edges of every limit, every source, the date form and `today`, the canonical text, the imported source list (FDA-820.35, CA-r) | 2 | `f1af90c29e3825149093c75edfa8047c32fdf46d438a883f7f33ac7ba4d65c3c` |
| `test_event_receipt.py` | `tests/product/test_event_receipt.py` | through `receive_event`: the record and its trail entry, refusals with the detail code and nothing changed, the order against the actor, role and id checks, the clock's UTC date, the triage signature bound to the details, a store round trip (FDA-820.35, CA-r, ISO-4.2.5, FDA-11) | 3 | `de706a0c9aa93fdb30274287d537d211407602cf174df7a9c4df562393a11588` |
| `test_event_details_oracle.py` | `tests/product/test_event_details_oracle.py` | `check_event_details` against an oracle written from this spec alone (FDA-820.35) | 4 | `bd92f8c6df903c778a77c3bfa453a4ea6986a65afe7458a9de93ec6f0a816681` |
| `test_agent_input_kept.py` | `tests/product/test_agent_input_kept.py` | the input kept in every agent entry kind that reached the backend, byte for byte, with its sha256, none for `invalid_input`, hash-protected, kept by a store round trip (CA-r, ISO-4.2.5, FDA-11) | 5 | `bb2579f4955bbed6e09c3695bfafd84b531d470393237bb02d5d38d3771633f3` |
| `test_section_content.py` | same (replaces spec 2's copy) | spec 1's rules; `receive_event` calls; the event entry test now checks the details text | 6 | `8de07d96ae8cc655a98107b6584fdce5c85a58a7015a37031b5c46ac7612fe48` |
| `test_store_roundtrip.py` | same (replaces spec 2's copy) | spec 1's rules; the shared history receives events with details | 6 | `1ad269493f65ee99fd2cebf6dc62bbf981d74db912848ad07da94b29e4d563f4` |
| `test_store_oracles.py` | same (replaces spec 2's copy) | spec 1's oracles; the payload oracle gains `event_details_sha256` (step 4), and one case hashes non-ASCII details (C1, UTF-8) | 6 | `4024d4dd463c111c8b0602e1b388f8f6035825418f6e09f2d4da970383d86fc7` |
| `test_store_tamper.py` | same (replaces spec 1's copy) | spec 1's rules; the known-limit test on the event source becomes two: rewritten details of a triaged event refused (C1), of an untriaged event loaded (known limit) | 6 | `a8e0e6e5b9630e195d378065aa27cf67611bda11e2cb238c7bfc1761dc4d262a` |
| `test_machine_rules.py` | same (replaces spec 1's copy) | spec 1's rules; `receive_event` calls | 6 | `085f5b9c77445e386718543786d662dca8083cf40fbcecd00066f01a099d0dd7` |
| `test_investigation_guards.py` | same (replaces spec 2's copy) | spec 2's rules; one `receive_event` call | 6 | `ef802a998b466b94bd52d4f5ef120feb933aab1c9153ddc8d429ac28a61a00b5` |
| `test_agent_proposes_only.py` | same (replaces the agent entry point's copy) | its rules; `receive_event` calls | 6 | `110bde4dc0c83a7fbb6fde9566699b98216c84b8670b3385066703d9686f3586` |
| `test_agent_trail_entries.py` | same (replaces the agent entry point's copy) | its rules; the expected params gain `input` (step 6) | 6 | `01d55e720ccc1d09a9f260e2c9b1106c40707076bc29ddd40c283198dd906939` |

Checklist (HARNESS.md → *Test strength*), per rule; file names without `test_` / `.py`:
- **The details block** (`check_event_details`; `event_details`, `event_details_oracle`):
  (a) product 200 / 201, lot 100 / 101, description 4000 / 4001 characters, also with a
  two-byte character (`é` × max accepted by the oracle generator, × max + 1 refused); a received
  date equal to `today` accepted and one day after refused, with three `today` values (month and
  year ends); (b) not applicable to lists (the block has none); a later field refused after good
  earlier ones (description last, after a good product and lot); (c) the five sources each
  accepted, eleven near misses refused (case, spaces, old words `audit` / `trend`, empty,
  non-text, a `str` subclass); version `"1"` accepted, ten near misses refused; every date form
  break (one-digit parts, no dashes, impossible days, year 0, a time part, spaces, a newline,
  full-width digits, a `date` object); every key missing alone and four extra keys; a `dict`
  subclass, a list and `None` refused; lot `None` accepted, product and description `None`
  refused; (d) the eight codes each alone; every pair of breaks gives the earlier code; `bad_shape`
  wins over all; (e) each limit belongs to its own field (a 150-character product accepted and
  lot refused; a 101-character product accepted); the source list is the same object as
  `capa.rca.EVENT_SOURCES` and agrees with the CAPA file parser on five accepted and three
  refused values; the canonical text (sorted keys, no spaces, non-ASCII kept) and the input
  never changed.
- **Receipt through the state machine** (`receive_event`; `event_receipt`, `section_content`,
  `store_tamper`): (a) the clock at 00:00:00 and 23:59:59 UTC of a day, a received date on that
  day and the next, across a year end; (b) a second event keeps its own details and actor;
  (c) each source; (d) every code reaches the caller as `invalid_params` with that code as the
  detail, nothing changed; the id refusals (`""`, `None`, a number, a used id) give an empty detail
  even with bad details; the agent, an unknown actor and four non-QAM users are refused before
  the details are read; (e) the record keeps the canonical text, not the caller's dict (a later
  change to the dict is not seen), the source read from the details, the entry params exactly
  `(("details", text),)`, the clock read once.
- **The triage signature binds the details** (C1; `signed_payload_hash`, `fire`, the replay;
  `event_receipt`, `store_oracles`, `store_tamper`): (a) not applicable (no limit); (b) the
  shared history's first triaged event; (c) an event and a CAPA payload (the oracle gives `None`
  for a CAPA); (d) a signature over other details refused as `invalid_signature`, nothing
  changed; details rewritten after triage refused on load (`replay_failed`); an untriaged rewrite
  loads (known limit); (e) the digest is of the details, not of the source (the oracle and a
  signature over a block that differs only in the lot).
- **The agent input is kept** (`agent_runner`; `agent_input_kept`, `agent_trail_entries`):
  (a) not applicable; (b) two runs on an event and a CAPA keep their own inputs; (c) every entry
  kind: a proposal, four rejected outputs (not JSON, not an object, missing key, empty), a backend
  failure, an input that cannot be serialized (nothing kept); (d) not applicable (no new code);
  (e) the input is the exact text the backend received (not the data alone), first in the params
  tuple, its sha256 equal to `input_sha256`; altering it breaks the chain at that entry; a store
  round trip keeps every input.
Pre-review sweep (*Spec loop* step 2), recorded deviation approved by the PO (chat, 2026-12-03,
"sí, confirmo la excepción"): each mutation first runs the key tests; every survivor is rerun with
the whole suite, and only whole-suite survivors count (as in spec 2,
`logs/critique/investigation-guards/pre-review-17a5d62.md`). Same survivors as a whole-suite run,
since the key tests are part of the suite. The rule change itself is the backlog item *Mutation
sweep: fast first pass on the key tests*.

Mutation sweep (spec time), record `logs/critique/event-details/sweep-record.md`: reference
implementation `logs/critique/event-details/reference-implementation.patch` (sha256
`9b1eba0ee8c0e6d2f878b2fc3c0abade15122631271abf5449dca3e16a750b38`) on a temporary clone of
`main` `2476fc7`; files `capa/event_details.py`, `capa/state_machine.py`, `capa/signatures.py`,
`capa/store.py`, `capa/agent_runner.py`, `capa/model.py` (whole files). Run 1 on the twelve key
tests: kind 1 (guard removed) 119, 89 caught (1 by timeout), 30 survived; kind 2 (comparison) 566,
494 caught, 72 survived; kind 3 (integer ±1) 58, 53 caught, 5 survived; none survived in
`event_details.py`, `signatures.py`, `receive_event` or the `event_received` replay. Run 2, the 107
survivors on the whole suite: 54 survived. Two were gaps in `agent_runner.py` (unchanged rules),
closed by the two added cases in `test_agent_input_kept.py`; run 3 (survivors only, key tests):
52 survived, each judged in the record: 50 equivalent, 2 unspecified, 0 gaps (verdicts of the
same mutations in earlier records, all in functions this spec does not change). Kinds not covered:
every kind other than 1–3. Hand mutations (`hand_mutations.py`, `hand-mutations-1.json`): 20
(wrong limit read, check order, wrong clock and date, detail code dropped, source fixed, details
text not canonical, digest of the wrong field, input missing from one entry kind or placed last,
replay of the raw text, ASCII escaping, length in bytes, blank check, `dict` subclasses), 20 caught.
Oracle: `test_event_details_oracle.py`, one property test (`hypothesis`, `max_examples` 3000,
`derandomize=True`) against `oracle_check_event_details`, written by a read-only Codex run given only
this spec's *Change* step 1 (`logs/critique/event-details/oracle-from-codex.md`, prompt
`oracle-prompt.md`), copied without changing its logic. A first run read "is a `str`" (source,
date) as allowing `str` subclasses, unlike "type exactly `str`" for text fields: the spec now says
"type exactly `str`" for both, and the oracle was written again from the fixed text
(`oracle-from-codex-round1.md` kept). A second property test checks that the generator reaches all
nine results (success and the eight codes); its inputs include every limit, a near miss of each
closed value, `str` and `dict` subclasses, and dates around three `today` values.

## Spec-time record
Oracle notes (Codex, 2026-12-03): the first oracle read "is a `str`" (source, date) as allowing
`str` subclasses; accepted, the spec now says "type exactly `str`" and the oracle was written again
(*Key tests* → *Oracle*).

Codex critique, round 1 (`logs/critique/event-details/sc-event-details.md`; prompt
`sc-event-details-prompt.md`):
1. Marked blocking — no signature oracle hashes non-ASCII details, so hashing them as ASCII with
   escapes would pass: accepted. `test_store_oracles.py` gains
   `test_payload_hash_of_an_event_binds_its_details_as_utf8` (four descriptions, two non-ASCII);
   on the reference clone it passes and catches that mutant (2 failed).
2. Marked blocking — the description can hold personal data or an injected instruction, kept in
   the store and in agent inputs: real; no code change in this spec (no agent reads the
   description yet, the store is git-ignored and the demo data fictitious). Written down as
   Claude's choice C7, open at approval; the framing and the injection case go with spec 3b's
   builder.
3. Should fix — D6 says inputs are "re-checked on load", but loading does not check
   `input_sha256`: accepted as wording; *Out of scope* → *Known limits* says what the load checks
   and that the builder rule belongs to specs 3a and 3b.
4. Should fix — "never edited after receipt" reads as a protection, while a consistent rewrite of
   an untriaged event loads: accepted as wording; *Known limits* says it is a rule of the program.
5. Minor — criteria 7 and 10 pass on wrong code: as labelled (harness integrity only); no change.
Not found by the critique: a module with too low a risk class, a wrong survivor verdict, or a
weakening hunk in the patch or the replaced key tests.

## Files to read
- `CLAUDE.md` → *Product rules*; `sop/SOP-CAPA-001.md` §7.1, §13.6, §14; `DOMAIN_MODEL.md` §2
  (`QualityEvent`), §10.1 (CA-r), §10.3 (ISO-4.2.5), §10.4 (FDA-820.35, FDA-11)
- `capa/state_machine.py`, `capa/model.py`, `capa/signatures.py`, `capa/store.py`,
  `capa/agent_runner.py`, `capa/rca.py` (`EVENT_SOURCES`)
- `specs/2026-12-02-capa-store.md` (spec 1), `specs/2026-12-03-investigation-guards.md` (spec 2)
- `specs/event-details/key_tests/` (all twelve files), `specs/event-details/test_updates.patch`

## Files to change
- `capa/event_details.py` (new)
- `capa/model.py`, `capa/state_machine.py`, `capa/signatures.py`, `capa/store.py`,
  `capa/agent_runner.py`
- `tests/product/test_event_details.py`, `tests/product/test_event_receipt.py`,
  `tests/product/test_event_details_oracle.py`, `tests/product/test_agent_input_kept.py` (new,
  key test copies)
- `tests/product/test_section_content.py`, `tests/product/test_store_roundtrip.py`,
  `tests/product/test_store_oracles.py`, `tests/product/test_store_tamper.py`,
  `tests/product/test_machine_rules.py`, `tests/product/test_investigation_guards.py`,
  `tests/product/test_agent_proposes_only.py`, `tests/product/test_agent_trail_entries.py` (key
  test copies, replaced)
- `tests/product/conftest.py`, `tests/product/test_audit_trail.py`,
  `tests/product/test_signatures.py`, `tests/product/test_state_machine.py`,
  `tests/product/test_state_machine_properties.py`, `tests/product/test_store_review_extra.py`
  (by the patch only, step 8)
- Executor tests only as new files `tests/product/test_event_*_extra.py`, if it adds any.

## Outside git
none

## Acceptance criteria
`$BASE` = the merge base with `main`; `py` = `.venv/bin/python`. Commands that need a pipe are in
the blocks under the table. *On BASE*: every row run on a clean clone of `main` `2476fc7` on
2026-12-03. Every row also run on the reference implementation's clone (uncommitted, so rows 8 and 10 diff
the working tree against `2476fc7`): row 1 PASS (`5379 passed`); rows 2–5 `186`, `28`, `2`, `18`
passed; row 6 `456 passed`; row 7 all twelve equal; row 8 lists only the clone's `.venv` link
(not a repository file); row 9 as expected; row 10 `ok`.

| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE | harness | PASS (`5140 passed`, ruff 0 files, `RESULT: PASS`) |
| 2 | `py -m pytest -q -p no:cacheprovider tests/product/test_event_details.py` | all pass, 0 skipped | FDA-820.35, CA-r | FAIL (no file: exit 4) |
| 3 | `py -m pytest -q -p no:cacheprovider tests/product/test_event_receipt.py` | all pass, 0 skipped | FDA-820.35, CA-r, ISO-4.2.5, FDA-11 | FAIL (no file: exit 4) |
| 4 | `py -m pytest -q -p no:cacheprovider tests/product/test_event_details_oracle.py` | all pass, 0 skipped | FDA-820.35 | FAIL (no file: exit 4) |
| 5 | `py -m pytest -q -p no:cacheprovider tests/product/test_agent_input_kept.py` | all pass, 0 skipped | CA-r, ISO-4.2.5, FDA-11 | FAIL (no file: exit 4) |
| 6 | `py -m pytest -q -p no:cacheprovider tests/product/test_section_content.py tests/product/test_store_roundtrip.py tests/product/test_store_oracles.py tests/product/test_store_tamper.py tests/product/test_machine_rules.py tests/product/test_investigation_guards.py tests/product/test_agent_proposes_only.py tests/product/test_agent_trail_entries.py` | all pass, 0 skipped | CA-r, ISO-4.2.5, FDA-11 | PASS (as written, BASE's own copies: `451 passed`, 0 skipped; the new copies with the patch on BASE's code: `203 failed, 57 passed, 192 errors`) |
| 7 | For each file in *Key tests*: `shasum -a 256` of the target | equal to the digest in *Key tests* | harness (integrity of the key test copies only) | FAIL (four targets missing: `No such file`; eight differ) |
| 8 | Block 8 below | prints nothing, `exit 1` | harness | PASS (nothing listed, `exit 1`) |
| 9 | Block 9 below (sandboxed) | `ok invalid_params:future_date 2026-12-03 CAPA_OPENED` | FDA-820.35, FDA-11, ISO-4.2.5 | FAIL (`TransitionRejected: invalid_params`: BASE refuses the details block) |
| 10 | Block 10 below | prints `ok` | harness (the patch applied exactly) | FAIL (`differ`: no change) |

Block 8 (scope: every changed file is in *Files to change*):
```
git diff --name-only $BASE..HEAD | grep -v -x -E 'capa/(event_details|model|state_machine|signatures|store|agent_runner)\.py|tests/product/test_(event_details|event_receipt|event_details_oracle|agent_input_kept)\.py|tests/product/test_(section_content|store_roundtrip|store_oracles|store_tamper|machine_rules|investigation_guards|agent_proposes_only|agent_trail_entries)\.py|tests/product/(conftest|test_audit_trail|test_signatures|test_state_machine|test_state_machine_properties|test_store_review_extra)\.py|tests/product/test_event_[a-z_]+_extra\.py|specs/2026-12-03-event-details\.md|specs/event-details/.*'; echo "exit $?"
```

Block 9 (outside pytest: a future date refused with its code, the event received, triaged with a
signature, saved and loaded):
```
py - <<'EOF'
import json, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path
from capa.model import Meaning, RiskClass, Role, User
from capa.signatures import SimulatedIdentity, sign, signed_payload_hash
from capa.state_machine import StateMachine, TransitionRejected
from capa.store import CapaStore
users = {"qam": User("qam", "QAM", frozenset({Role.QAM})), "owner": User("owner", "Owner", frozenset())}
clock = lambda: datetime(2026, 12, 3, 23, 0, tzinfo=timezone.utc)
qam = SimulatedIdentity(users["qam"])
m = StateMachine(users, clock)
d = {"schema_version": "1", "source": "complaint", "received_on": "2026-12-04", "product": "Pump X200", "lot": None, "description": "Alarm silent."}
out = []
try:
    m.receive_event(qam, "QE-0001", d)
except TransitionRejected as error:
    out.append(f"{error.code}:{error.detail}")
d["received_on"] = "2026-12-03"
e = m.receive_event(qam, "QE-0001", d)
p = {"risk_class": RiskClass.LOW, "rationale": "r", "owner_id": "owner"}
m.fire("QE-0001", "triage_open_capa", qam, (sign(qam, Role.QAM, Meaning.APPROVED, signed_payload_hash(e, "triage_open_capa", p), clock),), **p)
path = Path(tempfile.mkdtemp()) / "s.sqlite3"
CapaStore(path).save(m)
loaded = CapaStore(path).load(users, clock)
out.append(json.loads(loaded.events["QE-0001"].details)["received_on"])
out.append(loaded.events["QE-0001"].state.value)
print("ok" if len(out) == 3 else "bad", *out)
EOF
```

Block 10 (the six existing test files are exactly `main` plus the patch):
```
git diff $BASE..HEAD -- tests/product/conftest.py tests/product/test_audit_trail.py tests/product/test_signatures.py tests/product/test_state_machine.py tests/product/test_state_machine_properties.py tests/product/test_store_review_extra.py > "$TMPDIR/c10.patch"; git diff --no-index --quiet specs/event-details/test_updates.patch "$TMPDIR/c10.patch" && echo ok || echo differ
```

## PO acceptance
none (no user-visible change; the UI is spec 3b)

## Out of scope
- **Known limits** (accepted for the prototype, as in spec 1): the details of an event not yet
  triaged are covered by no signature, so a consistent rewrite of the stored chain loads; agent
  entries are covered by no signature, so a rewritten input (with or without its `input_sha256`)
  loads, and loading does not check that a stored input matches its `input_sha256`. So D4's
  "never edited after receipt" is a rule of the program (no transition or call edits the
  details), not a protection of the stored file before triage; and D6's "re-checks it on load"
  means the replay and the hash chain, not each input against its `input_sha256`. D6's "no agent
  input builder reads the trail" is a rule for the builders of specs 3a and 3b (below); no builder
  exists yet.
- Complainant contact, corrective action and reply (FDA-820.35), attachments, UDI fields (D2).
- Correcting an event after receipt (D4); the `QE-0000` id form (C4: specs 3a, 3b).
- Building agent inputs from stored events (spec 3b); the CAPA file export (spec 3a). Both carry
  D6: the review agent's input is the CAPA file view (the sections), never the exported package or
  its trail; no agent input builder reads the trail.
- Migration of stores written before this spec: they no longer replay (spec 1, D2); demo data is
  rebuilt. Eval reports (git-ignored, under `logs/`) now hold each agent input in their trail.
- Level 2 updates at loop close (*Verified by* and status of FDA-820.35, CA-r, ISO-4.2.5, FDA-11
  in `DOMAIN_MODEL.md` §10; CA-r's "a failed call keeps only `input_sha256`" becomes "keeps its
  input and `input_sha256`"): Claude, with their own critique.
