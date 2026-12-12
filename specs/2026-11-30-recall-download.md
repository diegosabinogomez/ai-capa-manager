# FDA device recalls download and the recall mapping contract

Date: 2026-11-30 · Status: DONE (merged `522c330`, 2026-11-30; approved 2026-11-30) — P1–P5 decided by the PO (all
option (a), chat, 2026-11-30); key tests, sweep, oracles and spec critique (two passes) done
Amendment #1 (2026-11-30, pre-review sweep of `ca65602`): approved by the PO in chat
(*Amendments*). Amendment #2 (2026-11-30, the snapshot id of criterion 12a recorded): approved
by the PO in chat.
Critique: spec critique, read-only Codex, 2026-11-30: pass 1, 7 findings (5 accepted, 2 partly);
pass 2, pass-1 findings 1–4 and 6 confirmed fixed, 5 and 7 partly (as decided), 5 new (4
accepted, 1 rejected). Reports `logs/critique/sc-recall-download{,-p2}.md` (git-ignored). Oracle subagent: 10 ambiguities, all
answered in the text (*Critique dispositions*). Rule and requirement critique of the proposed
`DOMAIN_MODEL.md` rows: read-only Codex, 2026-11-30. Pass 1: 8 findings (7 accepted, 1 accepted with a change). Pass 2: 7 confirmed fixed,
1 partly (the rest is the RCA spec's text), 4 new, all accepted. Reports
`logs/critique/rc-recall-download{,-p2}.md` (git-ignored); dispositions in *Critique dispositions*.
Each Codex launch only with the PO's OK in chat.

## Problem
The RCA agent eval (`specs/2026-11-30-rca-agent.md` → D2, PO 2026-11-30) must be built on real
FDA device recall records: the firm's reason for recall and FDA's root-cause category, including
"Employee error"-type categories that are the symptoms SOP §7.5.4 refuses as root causes. No
recall record has entered the project. Without a fixed download and mapping, the RCA spec would
read raw openFDA JSON its own way, contact data and addresses could reach versioned files, and an
eval case could not be traced to the exact download it came from.

## Why now
- What this unblocks or solves now: the RCA agent spec (item 3 of the PO's MVP order,
  the open-work list → *MVP order after Loop 10*); its draft waits for this download (*Spec-time steps
  still to do* step 1 there).
- What happens if it is not done: the RCA spec cannot fix how a recall record becomes a case, and
  its eval would fall back to fully synthetic cases, which the PO did not take (D2).

## Research (2026-11-30)
Read, nothing downloaded from the API: `https://open.fda.gov/fields/devicerecall.yaml` (the
machine-readable field definitions, fetched with `curl` into a temporary directory), the endpoint
pages under `https://open.fda.gov/apis/device/recall/` (overview, how to use, example queries),
`https://open.fda.gov/terms/`, `https://open.fda.gov/license/`,
`https://open.fda.gov/apis/authentication/`, `https://open.fda.gov/apis/query-parameters/`, and
the FDA Medical Device Recalls database search form
`https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfRES/res.cfm` (its "Root Cause" list read
from the page's HTML, "Page Last Updated: 11/27/2026").

### Licence (re-check of `DOMAIN_MODEL.md` §7)
- openFDA terms, unchanged since 2026-11-12: content and data are public domain under CC0 1.0
  "unless otherwise noted"; credit is requested, not required. The terms page's example credit now
  reads "Data provided by the U.S. Food and Drug Administration (https://open.fda.gov)"; this spec
  keeps the project's `CREDIT_LINE` (the same sentence without the link) for all openFDA sources,
  and the snapshot README adds the source URL.
- Exceptions: data marked in its documentation as not public domain (none is marked for
  `device/recall`), and GMDN content. **`device/recall` has no GMDN field** (field definitions,
  2026-11-30); the allowlist drops any unnamed field anyway.

### Endpoint
- `https://api.fda.gov/device/recall.json`; records from 2002 on; updated weekly. The overview
  page says the data must not be used to alert the public or to track a recall's life cycle, and
  that FDA does not update a recall's status after classification. The field definitions add:
  root-cause determinations "are subject to modification up to the point of termination".
- An API key is required for every call (authentication page; the how-to page still says it is
  not, the MAUDE run of 2026-11-20 got HTTP 403 without one): free, sent as `api_key` or as the
  basic-auth user name. With a key: 240 requests / minute, 120,000 / day. `limit` ≤ 1000,
  `skip` ≤ 25000.
- **No recall class (I / II / III) field** in `device/recall` (the class is in the separate
  `device/enforcement` endpoint and in the cfRES database). Not needed for the RCA eval.
- Record unit not documented: each record carries a recall event number (`res_event_number`) and
  a product number (`product_res_number`), so one event with several products is several records
  (to confirm, P5).

### Fields (from `devicerecall.yaml`)
| Field | What it holds | Proposed |
|---|---|---|
| `product_res_number` | product recall number | keep (record id) |
| `res_event_number` | five-digit recall event number | keep |
| `cfres_id` | cfRES internal id | keep (traceability to the FDA database page) |
| `recall_status` | current status (values not documented) | keep, verbatim |
| `event_date_initiated` | firm began notifying | keep |
| `event_date_posted` | FDA classified the recall | keep (query window) |
| `event_date_terminated` | FDA terminated the recall | keep (optional) |
| `event_date_created` | record created | drop (not needed) |
| `product_code` | three-letter device product code | keep |
| `openfda.device_class` | device class 1 / 2 / 3 / U / N / F | keep, through the documented value table |
| `product_description` | free text | keep, verbatim (DATA-11) |
| `reason_for_recall` | free text: how the product is defective | **keep, verbatim** (the eval seed) |
| `root_cause_description` | FDA's root-cause category | **keep**, only through the closed value table below |
| `action` | free text: action taken | keep, verbatim |
| `product_quantity` | free text | keep, verbatim |
| `recalling_firm` | firm name, sometimes with its full address | P2 |
| `openfda.device_name` | trade name | P2 |
| `k_numbers[]`, `pma_numbers[]`, `openfda.k_number[]`, `other_submission_description` | premarket numbers (identify the firm) | P2 |
| `additional_info_contact` | **contact data: a person's name, phone, e-mail** | **drop** |
| `address_1`, `address_2`, `city`, `state`, `postal_code`, `country` | firm address | **drop** |
| `firm_fei_number`, `openfda.fei_number[]`, `openfda.registration_number[]` | facility identifiers | drop |
| `code_info` | lot / serial / product numbers, often very long | drop (not needed by the RCA eval) |
| `distribution_pattern` | where the product went | drop (not needed) |
| `openfda.regulation_number[]`, `openfda.medical_specialty_description` | classification data | drop (not needed) |
| any field not named above | — | drop |

Not documented, so checked by the research probe (*Probe results* below): the date format, the
form of `product_res_number`, the values of `recall_status`, whether `root_cause_description`
uses exactly the cfRES spellings below, and whether `sort=event_date_posted:asc` is accepted.

### Probe results (P5 (a), 2026-11-30)
Run by the PO with the PO's OK in chat, in a Terminal tab of the app, typing the openFDA key at a
hidden prompt; script `logs/critique/recall-download/probe_recalls.py` (git-ignored; prints only
counts, field names and the formats of identifier, date and code fields, never contact, address
or firm fields or free text; keeps nothing on disk). A first try with the system `python3` failed
before any request (no CA certificates in that Python); the second, with `.venv/bin/python`,
exit 0. openFDA `last_updated`: 2026-11-26.
- **Root-cause counts**, `event_date_posted` 2021-01-01 – 2024-12-31
  (`count=root_cause_description.exact`): 39 distinct values, **every one spelled exactly as in
  the 43-value list**; the four with no record in the window: Counterfeit, Finished device change
  control, Manufacturing material removal, PMA. Counts: Under Investigation by firm 2154 · Process
  control 1126 · Device Design 781 · Nonconforming Material/Component 719 · No Marketing
  Application 322 · Software design 302 · Process change control 148 · Process design 143 ·
  Component design/selection 138 · Storage 138 · Packaging process control 130 · Component change
  control 106 · Other 105 · Equipment maintenance 102 · Labeling design 102 · Labeling Change
  Control 95 · Environmental control 87 · Unknown/Undetermined by firm 82 · Employee error 77 ·
  Error in labeling 77 · Vendor change control 60 · Packaging change control 55 · Radiation Control
  for Health and Safety Act 52 · Pending 51 · Use error 47 · Software Design Change 43 ·
  Material/Component Contamination 35 · Incorrect or no expiration date 22 · Labeling mix-ups 22 ·
  Software Manufacturing/Software Deployment 22 · Package design/selection 21 · Reprocessing
  Controls 21 · Mixed-up of materials/components 20 · Packaging 16 · Software change control 15 ·
  Software design (manufacturing process) 15 · Labeling False and Misleading 8 · Release of
  Material/Component prior to receiving test results 7 · Software in the Use Environment 1.
- **`count=recall_status.exact`: HTTP 404 `NOT_FOUND`** (the field cannot be counted that way).
  The three sample records all have `Terminated`. P3 (a) keeps the field verbatim, so its values
  need no table.
- **The query form of *Change* step 3 works as written:** `root_cause_description.exact:%22…%22`
  with `/` as `%2F`, `+AND+`, the window in `YYYYMMDD` (`[20210101+TO+20241231]`),
  `sort=event_date_posted:asc`, `limit=3` → `total` 719, three records, oldest first.
- **`meta`:** keys `disclaimer`, `last_updated`, `license`, `results` (`skip`, `limit`, `total`),
  `terms`; `terms` = `https://open.fda.gov/terms/`, `license` = `https://open.fda.gov/license/`.
- **Record formats** (three records): `product_res_number` `Z-1132-2021` (`Z-` 4 digits `-` 4
  digits); `res_event_number` 5 digits; `cfres_id` 6 digits; **dates `YYYY-MM-DD`** (not MAUDE's
  `YYYYMMDD`), also `event_date_terminated`; `product_code` 3 capitals; `openfda.device_class`
  `N` and `2`. Top-level keys seen: those of the field definitions except `address_2`,
  `country`, `event_date_created`, `pma_numbers`, `other_submission_description` (absent in
  these three); `k_numbers` in two of three. Free text: `reason_for_recall` 106–209 characters,
  `product_description` 44–371, `action` 468–**2000** (exactly 2000 in one record: FDA may cut
  this field; the mapping copies it as it comes), `product_quantity` 8–56; no `(b)(` marker.

### Root-cause values (cfRES "Root Cause" list, 2026-11-30, 43 values, exact spelling)
Component change control · Component design/selection · Counterfeit · Device Design · Employee
error · Environmental control · Equipment maintenance · Error in labeling · Finished device change
control · Incorrect or no expiration date · Labeling Change Control · Labeling False and
Misleading · Labeling design · Labeling mix-ups · Manufacturing material removal ·
Material/Component Contamination · Mixed-up of materials/components · No Marketing Application ·
Nonconforming Material/Component · Other · PMA · Package design/selection · Packaging · Packaging
change control · Packaging process control · Pending · Process change control · Process control ·
Process design · Radiation Control for Health and Safety Act · Release of Material/Component prior
to receiving test results · Reprocessing Controls · Software Design Change · Software
Manufacturing/Software Deployment · Software change control · Software design · Software design
(manufacturing process) · Software in the Use Environment · Storage · Under Investigation by firm
· Unknown/Undetermined by firm · Use error · Vendor change control.

There is **no "Training" category**: the RCA eval's `training` symptoms are written around a
record, not taken from one (RCA spec's business). openFDA's own example uses
`root_cause_description.exact:"Device Design"`, one of the values above.

How the categories meet SOP §7.5.4 (input to P1; the labels themselves are the RCA spec's):
- human error / operator error: Employee error, Use error;
- supplier issue: Nonconforming Material/Component, Vendor change control,
  Material/Component Contamination;
- "unknown" without the steps taken: Under Investigation by firm, Unknown/Undetermined by firm;
- genuine, specific causes (controls for the false-flag count): Process control, Process design,
  Device Design, Software design, Labeling mix-ups, Equipment maintenance.

## Decisions for the PO
**Decided (PO, chat, 2026-11-30): option (a) for each of P1–P5.** The options not taken stay
below as the record of what was weighed. The bracketed P2 (a) parts of *Requirement changes* and
*Mapping contract* apply.

- **P1 — query scope.** What the downloader asks openFDA for.
  - (a) *Recommended:* a fixed, versioned **query list** (as the warning letters' letter list),
    one query per chosen root-cause category, all with the same window of `event_date_posted`
    and the same limit. Proposal: the 13 categories of the mapping above, window
    2021-01-01 – 2024-12-31 (old enough that most recalls are terminated and their cause final,
    recent enough to be QSR-era practice), limit 50 per query: at most 650 records, 13 requests,
    about 30 seconds (with the probe's counts: 604 records; Labeling mix-ups 22,
    Material/Component Contamination 35, Use error 47, every other category 50). The RCA eval needs about 30 draft causes, so 50 per category leaves room to
    choose cases with a clear reason text.
  - (b) one query over all categories in the window, `limit=1000`: simpler, but the sample is set
    by date order, and rare categories (e.g. "Under Investigation by firm") may not appear.
  - (c) one product code (e.g. `FRN`, infusion pumps, as MAUDE): coherent with the triage data,
    but few records and few "Employee error" cases.
  The downloader always takes its queries from the approved list; a later category or window is
  a new list version (a PO decision), not a code change.
- **P2 — real firm names.**
  - (a) *Recommended:* **not kept.** The mapping drops `recalling_firm`, the trade name and every
    premarket number (each identifies the firm); a record is traced by `product_res_number`,
    `res_event_number` and `cfres_id`. Firm and brand names inside the kept free text are left to
    the DATA-4 review, which runs only on the records the RCA spec writes into its dataset (about
    15–30 records, about 15 minutes). Reason: the RCA eval writes invented internal causes
    ("Employee error" plus why chains) around each record; next to a real firm's name that would
    read as a claim about that firm. The warning letters chose the same (DATA-6).
  - (b) kept, as MAUDE (public domain, CC0): simpler, but the eval cases would then need their own
    renaming step, and every versioned file would carry real names next to invented causes.
- **P3 — record status.**
  - (a) *Recommended:* download every status, keep `recall_status` verbatim; the RCA spec prefers
    terminated recalls (cause final) when it picks cases.
  - (b) add `recall_status` to the query: fewer records, but its values are not documented, so a
    wrong spelling would return nothing.
- **P4 — the two existing network-boundary key tests.** `tests/product/test_maude_download.py`
  and `tests/product/test_warning_letters_download.py` refuse any third module in `ingest/` that
  imports a network module (run on BASE, 2026-11-30: 47 and 61 passed).
  - (a) *Recommended:* this spec replaces both copies with key tests that also allow
    `ingest/recall_download.py` with exactly `urllib.request`, `urllib.error` and `http.client`
    (a check that accepts more, named here, `HARNESS.md` → *Stop, never weaken silently*), as the
    warning-letters spec did for the MAUDE copy. Seven key-test files, one over the 3–6 range
    (reason: two copies must change, and a key-test copy changes only by a key test).
  - (b) first a small harness spec that turns the allowlist into one shared table; then this spec
    adds one line. Cleaner later, one more loop now.
- **P5 — a research probe before approval** (needs the PO's OK and the PO's openFDA key, typed at
  the hidden prompt as for MAUDE; free):
  - (a) *Recommended:* three requests, results kept only in a temporary directory, deleted after:
    `count=root_cause_description.exact` and `count=recall_status.exact` (counts per value only,
    no personal data), and one search of the P1 window with `limit=3` (holds contact data: only
    field formats are read and written down). It fixes the undocumented formats and spellings
    before the key tests are written, so the real download does not need amendments as MAUDE's did
    (four).
  - (b) no probe: the key tests assume the formats above, and the first real download
    (criterion 12a) finds any difference, fixed by an amendment.

Fixed by earlier PO decisions (not open): the API key is read only from `OPENFDA_API_KEY`, typed by
the PO at a hidden prompt, sent only as the basic-auth header, never stored or shown (MAUDE
amendment #1); one GET per query, no redirect, no retry; raw answers only in git-ignored `data/`;
every run of the downloader needs the PO's OK in chat.

## Requirements
New IDs proposed below (*Requirement changes*); they enter `DOMAIN_MODEL.md` §10.6 with this
spec's commit, after the rule and requirement critique.

| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| DATA-9 | Query list v1 (pinned by sha256); snapshot with per-query provenance (exact URL, UTC time, sha256 and size, openFDA `last_updated`, total, returned, terms, licence), list version and sha256, credit line; the import refuses missing, inconsistent or mismatched provenance and queries not on the list; no overwrite; no redirect; writes only under `data/recalls/` | 2, 3, 6, 7, 9, 12, 13, 14 |
| DATA-10 | Mapping version 1: only the allowlisted fields survive; contact, address, facility and firm fields and every unknown field are dropped and never influence the record; the recall identifiers kept for traceability; a record that does not fit is refused with a code and listed; duplicates refused. Not here: identifiers never reaching an agent (RCA spec, *Out of scope*) | 2, 4, 6, 9, 12, 13, 15 |
| DATA-11 | Free text (recall status included) verbatim; `root_cause` only through the closed table of 43 values, `device_class` through its documented table; nothing derived from text or identifiers except the two redaction markers and the record id. Not here: the agent-side framing of that text (RCA spec, *Out of scope*) | 2, 5, 9 |

`DATA-4` is **not** covered: this spec writes no versioned record. The PO's review of the records
the RCA spec puts into its dataset (personal data, and with P2 (a) firm and brand traces) belongs
to that spec; this spec only extends DATA-4's scope to recall records (*Requirement changes* 4).

## Requirement changes (`DOMAIN_MODEL.md`, in this spec's commit)
Reviewed by the rule and requirement critique (`HARNESS.md` → *Who changes what*; pass 1,
2026-11-30, *Critique dispositions*). Each item is the full text that goes into `DOMAIN_MODEL.md`.

1. **DATA-9 (new row).** Source: "§7 (openFDA terms, repo rules)". Requirement: "Every FDA device
   recall snapshot the system downloads is taken only from a versioned query list approved by the
   PO; each entry is one fixed openFDA `device/recall` query. Each query's answer is stored with
   its exact source URL, the download time (UTC), the sha256 and size of the stored bytes,
   openFDA's `last_updated`, total and returned counts, terms and licence, the sha256 of the query
   list and the openFDA credit line. An import refuses an answer whose provenance is missing,
   inconsistent or does not match its bytes, or whose query is not on the list. A new download
   never overwrites an earlier one; the downloader follows no redirect." Covered by: "Recall
   snapshot and its provenance (`specs/2026-11-30-recall-download.md`)". Status: `designed`.
2. **DATA-10 (new row).** Source: "§7; `CONTEXT.md` → *Environment*". Requirement: "A recall
   record reaches a product record or a versioned file only through a versioned field allowlist
   (the recall mapping). Dropped: contact data (`additional_info_contact`), the firm's address,
   facility identifiers, the recalling firm's name, the trade name, premarket numbers, and every
   field the allowlist does not name: never copied and never influencing the mapped record. The
   record keeps FDA's recall identifiers (product recall number, recall event number, cfRES id) for
   traceability, although they lead to the public FDA record that names the firm (§7's documented
   exception, as for warning letters); they are traceability metadata only and never reach an
   agent's input, a prompt, an eval CAPA file or any output shown to an agent. A record that does
   not fit the mapping is refused and listed with a reason, never guessed or silently dropped. The
   raw answer stays only in the git-ignored `data/` folder, never committed." Covered by: "Recall
   mapping version 1 (same spec) · agent side (the identifiers never reach an agent): the RCA agent
   spec (`specs/2026-11-30-rca-agent.md`), not designed yet". Status: `partial` (the mapping rules
   designed; the agent side not designed).
3. **DATA-11 (new row).** Source: "SOP §13.6". Requirement: "In the recall mapping, text is data:
   the kept free-text fields (reason for recall, product description, action, product quantity,
   recall status) and the kept identifiers are copied verbatim, and no field is derived from their
   contents except (a) the list of the redaction markers `(b)(4)` and `(b)(6)` they contain (no
   other marker is read) and (b) the record id, the fixed prefix `RECALL-` followed by the product
   recall number unchanged. FDA's root-cause category is kept only if it is one of the values of
   the mapping's closed table, and the device class only through its documented value table.
   (Keeping that text from acting as an instruction to an agent comes with the RCA agent spec.)"
   Covered by: "Recall mapping version 1 (same spec) · agent side: the RCA agent spec, not designed
   yet". Status: `partial` (the mapping rules designed; the agent side not designed).
4. **DATA-4 (row changed).** Requirement, full new text (changes: the first parenthesis and the
   sentence on recall records): "Free text a mapping or extraction keeps (MAUDE narratives and
   problem terms; warning-letter violation items; recall reasons, product descriptions, actions,
   product quantities and recall status) is not screened for personal data. Before a mapped or
   extracted external record is written to a versioned file (e.g. an eval dataset), a human
   reviews it for personal data and records a decision with the record: `clear` (write it), or
   personal data found (the record is dropped, or its text is redacted and the redaction
   re-reviewed; the record lists each redaction and its reason, never the removed text). For a
   warning letter the review covers every versioned field, not only the text, and also looks for
   anything else that identifies the real firm (DATA-6), handled the same way. For a recall record
   the review likewise covers every versioned field and looks for anything else that identifies
   the real firm (firm, brand and product names in the text), handled the same way; the recall
   identifiers DATA-10 keeps for traceability are not such a trace. The review record names the
   reviewer by a fixed role value (e.g. `PO`), never a person's name, gives its reasons only as
   fixed codes (no free text, so no source text can be copied into it), and is bound to what was
   reviewed by a sha256 of the reviewed fields; the spec that writes the file fixes those fields,
   their canonical serialization and the codes. The loader of the versioned file refuses any
   record without a recorded `clear`, or that breaks these rules, or whose reviewed fields no
   longer match that sha256, and runs in `scripts/check`. Transition: triage eval dataset v1 keeps
   the review format it was built and evaluated with (`decision`, `by`, `date`, free `note`; no
   sha256); every new or rebuilt dataset (its v2 included) follows this row in full." Covered by:
   the current text, plus " · recalls: `specs/2026-11-30-rca-agent.md` (not designed yet: that
   spec fixes the reviewed fields, their serialization, the codes and the loader for the records
   its dataset uses)". Status: stays `partial`.
5. **§10.6 intro, the two scope lines**, full new text: "Scope today: the MAUDE adverse-event
   download (openFDA `device/event`): DATA-1 … DATA-3; FDA warning letters: DATA-5 … DATA-7; FDA
   device recalls (openFDA `device/recall`): DATA-9 … DATA-11; every external record written to a
   versioned file: DATA-4; review agent eval cases built from warning letters: DATA-8. Other
   endpoints and sources (483s) get their own rows, or an extended scope, when they are first
   downloaded."
6. **§7, the "FDA recalls database (candidate)" bullet** is replaced by: "**FDA device recalls**
   (openFDA `device/recall`) → seeds for the RCA agent eval: the firm's reason for recall
   (`reason_for_recall`) and FDA's root-cause category (`root_cause_description`, a closed list of
   43 values on the FDA recalls database, checked 2026-11-30; no 'Training' value). Field list
   checked on 2026-11-30 against `open.fda.gov/fields/devicerecall.yaml` and a three-request probe:
   no GMDN field, no recall class field (that is `device/enforcement`), dates `YYYY-MM-DD`.
   Scope decisions (PO, 2026-11-30): a fixed, versioned query list (one query per chosen
   root-cause category, recalls posted 2021–2024, at most 50 each); the real firm's name, trade
   name and premarket numbers are **not** kept, contact and address fields are dropped (DATA-10);
   FDA's recall identifiers are kept for traceability as a documented exception, as for warning
   letters, and never reach an agent. The mapping is a contract fixed in
   `specs/2026-11-30-recall-download.md`; a later change is a PO decision with an eval rerun." The
   *Licences* bullet "Recalls: openFDA `device/recall` has an FDA-assigned root-cause category
   plus a free-text reason (field names to confirm in the openFDA docs)." becomes: "Recalls:
   re-checked 2026-11-30 on open.fda.gov/terms and /license: CC0 1.0, credit requested; no
   exception marked for `device/recall`."

## Mapping contract (version 1)
This section and *Change* steps 2–4 are the contract; the RCA spec reuses it unchanged. A change
after the merge raises `MAPPING_VERSION`, is a PO decision and reruns every eval built on it.
P2 (a) decided: the firm fields are in *Dropped*.

| openFDA field | `RecallRecord` field | Rule |
|---|---|---|
| — | `record_id` | `"RECALL-" + product_res_number` |
| — | `source` | always `"fda_device_recall"` |
| — | `mapping_version` | always `"1"` |
| `product_res_number` | `product_res_number` | required; `^Z-[0-9]{4}-[0-9]{4}$` (probe) |
| `res_event_number` | `res_event_number` | required; exactly 5 ASCII digits (field definitions: "a five digit, numerical designation"; probe: 5) |
| `cfres_id` | `cfres_id` | optional; 1–10 ASCII digits (probe: 6) |
| `recall_status` | `recall_status` | optional text, verbatim (untrusted text, DATA-11; no value table: openFDA cannot count its values) |
| `event_date_initiated` | `initiated_on` | optional; `YYYY-MM-DD` forming a real date → `date` (probe) |
| `event_date_posted` | `posted_on` | required; as above |
| `event_date_terminated` | `terminated_on` | optional; as above |
| `product_code` | `product_code` | required; `^[A-Z]{3}$` |
| `openfda.device_class` | `device_class` | optional; one of `1 2 3 U N F`, exact |
| `root_cause_description` | `root_cause` | required; one of the 43 values of *Research*, exact spelling, no trimming or case folding (`unknown_root_cause` otherwise) |
| `reason_for_recall` | `reason_for_recall` | required, non-empty text, verbatim |
| `product_description` | `product_description` | optional text, verbatim |
| `action` | `action` | optional text, verbatim |
| `product_quantity` | `product_quantity` | optional text, verbatim |
| (kept text) | `redaction_markers` | the markers `(b)(4)`, `(b)(6)` (in that order) found in the lower-cased (`str.lower`) kept values of `recall_status`, `reason_for_recall`, `product_description`, `action`, `product_quantity` (as MAUDE; only these two markers are read, DATA-11; the probe found none; no other kept field can hold one) |

**Dropped** (never copied, never influencing the record, whatever their value or type):
`additional_info_contact`; `address_1`, `address_2`, `city`, `state`, `postal_code`, `country`;
`firm_fei_number`; `openfda.fei_number`, `openfda.registration_number`,
`openfda.regulation_number`, `openfda.medical_specialty_description`; `code_info`;
`distribution_pattern`; `event_date_created`; with P2 (a) also `recalling_firm`,
`openfda.device_name`, `k_numbers`, `pma_numbers`, `openfda.k_number`,
`other_submission_description`; any field not named in the table.

Refusal codes and their order: *Change* step 2 (record level) and step 4 (snapshot level:
`root_cause_mismatch`, a record whose `root_cause` is not its query's category; then
`duplicate_record`, a `product_res_number` already mapped from any earlier query or record of
the snapshot). A refused record is listed as `(<query id>, <ref>, <code>)`, where `<ref>` is its
`product_res_number` only when that is a string matching the pattern, else `#<0-based index in
its answer>`; a malformed id, which could hold anything, is never echoed (MAUDE rule).

## Change
Names and signatures below are the public interface the key tests use; keep them exactly. "Empty"
means `None`, a missing key, or a string with no non-whitespace character (Python `str.strip()`);
it applies to every field `map_record` reads, dates included (an empty optional date is `None`).
"A `dict`", "a `str`" and the like are `isinstance` checks (critique of the oracle subagent,
*Key tests*).

1. **`capa/recalls.py`** (new; standard library only: `__future__`, `collections.abc`,
   `dataclasses`, `datetime`, `hashlib`, `json`, `os` (only `os.lstat`), `pathlib`, `re`, `stat`,
   `tomllib`, `types`; no network, no process launch):
   - Constants: `MAPPING_VERSION = "1"`, `SOURCE = "fda_device_recall"`, `DOWNLOADER_VERSION =
     "1"`, `CREDIT_LINE = "Data provided by the U.S. Food and Drug Administration."`, `API_URL =
     "https://api.fda.gov/device/recall.json"`, `ROOT_CAUSES` (the tuple of the 43 values of
     *Research*, in that order, exact spelling), `DEVICE_CLASSES = ("1", "2", "3", "U", "N",
     "F")`, `MARKERS = ("(b)(4)", "(b)(6)")`, `PRODUCT_RES_PATTERN = r"Z-[0-9]{4}-[0-9]{4}"`,
     `EVENT_PATTERN = r"[0-9]{5}"`, `CFRES_PATTERN = r"[0-9]{1,10}"`, `QUERY_ID_PATTERN =
     r"[a-z0-9]+(?:-[a-z0-9]+)*"` (every pattern always used with `re.fullmatch`),
     `QUERY_LIST_PATH = Path(__file__).resolve().parent / "recall_query_list_v1.toml"`,
     `QUERY_LIST_SHA256` = the sha256 of `specs/recall-download/query-list-v1.toml` (*Spec-time
     steps* 3), written as a string literal. `QUERY_LIST_PATH` and `QUERY_LIST_SHA256` are read
     at each call (module globals), so a test can replace them.
   - **`is_approved_list(query_list: object) -> bool`** (spec critique, finding 3): `True` only
     when `query_list` is a `QueryList`, `load_query_list(QUERY_LIST_PATH)` succeeds, the loaded
     list's `sha256` equals `QUERY_LIST_SHA256`, and `query_list` equals the loaded list (dataclass
     equality: version, sha256 and every query); `False` in every other case (a `QueryListError`
     while loading included). A list that only carries the approved sha256 string is not approved.
   - `class QueryListError(ValueError)`, `class RecallMappingError(ValueError)`, each built with
     one `code: str`, kept as `.code` and as the message; `class SnapshotError(ValueError)` built
     as `SnapshotError(code: str, rejected: tuple[tuple[str, str, str], ...] = ())`, `.code` and
     message = `code`, `.rejected` always a tuple of 3-tuples (an iterable given is converted).
   - Frozen dataclasses, fields in exactly this order:
     `RecallQuery(query_id: str, root_cause: str, posted_from: date, posted_to: date, limit:
     int)`; `QueryList(version: str, sha256: str, queries: tuple[RecallQuery, ...])`;
     `RecallRecord(record_id: str, source: str, mapping_version: str, product_res_number: str,
     res_event_number: str, cfres_id: str | None, recall_status: str | None, initiated_on: date |
     None, posted_on: date, terminated_on: date | None, product_code: str, device_class: str |
     None, root_cause: str, reason_for_recall: str, product_description: str | None, action: str
     | None, product_quantity: str | None, redaction_markers: tuple[str, ...])`;
     `SnapshotImport(snapshot_id: str, provenance: Mapping[str, object], records:
     tuple[RecallRecord, ...], record_queries: tuple[str, ...], rejected: tuple[tuple[str, str,
     str], ...])` (`record_queries[i]` is the query id of `records[i]`).
2. **`map_record(raw: object) -> RecallRecord`** applies *Mapping contract*. It never changes
   `raw`; its result and its errors depend only on the fields the table names (every other key,
   at the top level or in `openfda`, is ignored whatever its value or type). Checks in this order,
   each raising `RecallMappingError(code)`:
   (a) `raw` not a `dict` → `bad_type`; a read field present, not `None` and not a `str` →
   `bad_type` (read fields: `product_res_number`, `res_event_number`, `cfres_id`,
   `recall_status`, `event_date_initiated`, `event_date_posted`, `event_date_terminated`,
   `product_code`, `root_cause_description`, `reason_for_recall`, `product_description`,
   `action`, `product_quantity`); `openfda` present, not `None` and not a `dict` → `bad_type`;
   `openfda.device_class` present, not `None` and not a `str` → `bad_type`;
   (b) `product_res_number` empty → `missing_product_res_number`; not matching
   `PRODUCT_RES_PATTERN` → `bad_product_res_number`;
   (c) `res_event_number` empty → `missing_event_number`; not matching `EVENT_PATTERN` →
   `bad_event_number`;
   (d) `cfres_id` not empty and not matching `CFRES_PATTERN` → `bad_cfres_id`;
   (e) `event_date_posted` empty → `missing_date_posted`; then `event_date_posted`, a non-empty
   `event_date_initiated` and a non-empty `event_date_terminated`, in that order, each must match
   `[0-9]{4}-[0-9]{2}-[0-9]{2}` and form a real date (`date.fromisoformat`), else `bad_date`;
   (f) `product_code` empty → `missing_product_code`; not matching `[A-Z]{3}` →
   `bad_product_code`;
   (g) `openfda.device_class` not empty and not one of `DEVICE_CLASSES` (exact) →
   `unknown_device_class`;
   (h) `root_cause_description` empty → `missing_root_cause`; not one of `ROOT_CAUSES` (exact:
   no trimming, no case folding) → `unknown_root_cause`;
   (i) `reason_for_recall` empty → `missing_reason`.
   Result: `record_id = "RECALL-" + product_res_number`; `source = SOURCE`; `mapping_version =
   MAPPING_VERSION`; `product_res_number`, `res_event_number`, `product_code` and `root_cause` as
   given; dates as `date`;
   optional text (`recall_status`, `product_description`, `action`, `product_quantity`, and
   `cfres_id`, `device_class`): empty → `None`, else the string verbatim (no trim, no case change);
   `reason_for_recall` verbatim. `redaction_markers`: the entries of `MARKERS`, in that order,
   that occur as a substring of the lower-cased form of any of `recall_status`,
   `reason_for_recall`, `product_description`, `action`, `product_quantity` (kept values only).
   **`record_to_dict(record: RecallRecord) -> dict[str, object]`**: keys in `RecallRecord` field
   order; dates as ISO `YYYY-MM-DD`; the tuple as a list. JSON-serialisable.
3. **`load_query_list(path: Path) -> QueryList`.** The file cannot be read (missing, a folder) →
   `QueryListError("missing_list")`. Everything else wrong → `"bad_list"`: bytes not UTF-8 or not
   TOML; top-level keys not exactly `list_version` and `query`; `list_version` not a string
   matching `[1-9][0-9]*`; `query` not a non-empty array of tables; an entry whose keys are not
   exactly `query_id`, `root_cause`, `posted_from`, `posted_to`, `limit`; `query_id` not a string
   matching `QUERY_ID_PATTERN` or longer than 60 characters; `root_cause` not one of
   `ROOT_CAUSES`; `posted_from` or `posted_to` not a TOML local date (a `date`, not a `datetime`
   or a string); `posted_from` after `posted_to`; `limit` not an `int` (not `bool`) in 1–1000;
   two entries with the same `query_id` or the same `root_cause`. `sha256` = the lowercase hex
   sha256 of the file's exact bytes; queries in file order. It does not check approval (step 4).
   **`build_url(query: RecallQuery) -> str`** raises `ValueError` unless `query` is a
   `RecallQuery` whose `root_cause` is one of `ROOT_CAUSES`, whose dates are `date` and not
   `datetime` with `posted_from` ≤ `posted_to`, and whose `limit` is an `int` (not `bool`) in
   1–1000; returns exactly
   `f"{API_URL}?search=root_cause_description.exact:%22{encode_term(q.root_cause)}%22+AND+event_date_posted:[{q.posted_from:%Y%m%d}+TO+{q.posted_to:%Y%m%d}]&sort=event_date_posted:asc&limit={q.limit}"`.
   **`encode_term(text: str) -> str`**: each character in `[A-Za-z0-9]` kept, a space → `+`, every
   other character → `%XX` per byte of its UTF-8 form (upper-case hex). No API key in a URL, ever.
4. **Snapshot** (`<snapshot dir>/provenance.json`, `<snapshot dir>/responses/<query_id>.json`,
   `<snapshot dir>/README.md`, informative only, not read at import).
   **`load_snapshot(directory: Path, query_list: QueryList) -> SnapshotImport`**, checks in this
   order: (0) `query_list` not a `QueryList` → `TypeError`; not `is_approved_list(query_list)` →
   `SnapshotError("list_not_approved")`; then, raising `SnapshotError(code)`:
   (a) no directory entry at `provenance.json` → `missing_file`; a symlink or not a regular file →
   `not_regular` (checked with `os.lstat`, never following symlinks; the same rule for
   `responses/`, a regular directory, and each answer in (f));
   (b) `provenance.json` not UTF-8 JSON or not an object; keys not exactly `snapshot_id`,
   `query_list_version`, `query_list_sha256`, `credit`, `downloader_version`, `queries`;
   `snapshot_id` not `rec-YYYYMMDDtHHMMSSz` forming a real UTC time or ≠ the directory name;
   `query_list_version` not a string; `query_list_sha256` not 64 lowercase hex; `credit` ≠
   `CREDIT_LINE`; `downloader_version` ≠ `DOWNLOADER_VERSION`; `queries` not a non-empty list of
   objects each with exactly `query_id`, `source_url`, `downloaded_at`, `response_sha256`,
   `response_bytes`, `openfda_last_updated`, `results_total`, `results_returned`, `terms`,
   `license`; a `query_id` not a string matching `QUERY_ID_PATTERN`; `source_url`,
   `openfda_last_updated`, `terms`, `license` not strings; `downloaded_at` not
   `YYYY-MM-DDTHH:MM:SSZ` forming a real time (every field zero-padded; proleptic Gregorian years
   0001–9999 with the Gregorian leap rule; hours 00–23, minutes and seconds 00–59);
   `response_sha256` not 64 lowercase hex; `response_bytes`, `results_total`,
   `results_returned` not non-negative `int` (not `bool`); two queries with one `query_id` →
   `bad_provenance`;
   (c) a `query_id` not among the list's → `not_on_list`;
   (d) `query_list_version` ≠ `query_list.version`, `query_list_sha256` ≠ `query_list.sha256`, or
   the query ids not exactly the list's in list order → `list_mismatch`;
   (e) a `source_url` ≠ `build_url` of its list query → `url_mismatch`;
   (f) `responses/`, then each `responses/<query_id>.json` in sorted name order, by the rule of
   (a): absent → `missing_file`, a symlink or of the wrong kind → `not_regular`, a `responses/` that
   cannot be listed → `not_regular`; any other entry in `responses/` → `unexpected_file`;
   (g) in list order, an answer's size or sha256 ≠ its provenance → `hash_mismatch`;
   (h) in list order, an answer not UTF-8 JSON or not an object, `results` not a list or its
   length ≠ `results_returned`, `meta` not an object, `meta.last_updated` not a string,
   `meta.results` not an object, or `meta.results.total` not an `int` (not `bool`) →
   `bad_response`;
   (i) in list order, `meta.last_updated` ≠ `openfda_last_updated`, `meta.results.total` ≠
   `results_total`, or `meta.terms` / `meta.license` (each `""` when missing) ≠ `terms` /
   `license` → `meta_mismatch`;
   (j) for each query in list order, each result in order: `map_record`; a refusal goes to
   `rejected` as `(query_id, ref, code)`; a mapped record whose `root_cause` ≠ the query's
   `root_cause` → `(query_id, product_res_number, "root_cause_mismatch")`; else one whose
   `product_res_number` equals an earlier kept record's → `(query_id, product_res_number,
   "duplicate_record")`; else kept, with its query id;
   (k) no record kept → `SnapshotError("no_records", <rejected>)`.
   `provenance` is read-only, nested objects and lists included (mappings become read-only
   mappings, lists tuples).
   **`snapshot_record(snapshot: SnapshotImport, record: RecallRecord) -> dict[str, object]`**:
   raises `ValueError` unless `record` equals one of `snapshot.records`; for the first equal one
   at index `i`, with `q = snapshot.record_queries[i]` and `p` its provenance entry, returns, keys
   in this order, `{"snapshot_id": snapshot.snapshot_id, "query_id": q, "source_url":
   p["source_url"], "response_sha256": p["response_sha256"], "record": record_to_dict(record)}`.
   This is the record the RCA spec stores per eval case (traceability; its identifiers never
   reach the agent, *Out of scope*).
5. **`ingest/recall_download.py`** (new; with the two existing downloaders the only module in
   `ingest/` allowed network imports; its imports: `__future__`, `argparse`, `base64`,
   `datetime`, `hashlib`, `http.client` (only for `HTTPException`), `json`, `os`, `pathlib`, `re`,
   `shutil`, `sys`, `time`, `urllib.request`, `urllib.error`, `capa.recalls`):
   - Constants: `DATA_ROOT = Path(__file__).resolve().parents[1] / "data" / "recalls"` (read at
     each call, so tests can replace it); `API_KEY_ENV = "OPENFDA_API_KEY"`; `USER_AGENT =
     "ai-capa-project-recall-download/1"`; `PAUSE_SECONDS = 2.0`; `MAX_RESPONSE_BYTES =
     20_000_000`; `README_WARNING = "These are raw openFDA recall answers. They hold contact
     names, phone numbers and addresses: never commit them. Only records produced by the recall
     mapping (DATA-10) and cleared by the DATA-4 review may reach a versioned file."` (one line);
     `QUERY_LIST_PATH` imported from `capa.recalls` and read at each `main` call.
   - `utc_now() -> datetime`: `datetime.now(timezone.utc)`; the default clock.
   - `class DownloadError(Exception)` built with one `code: str` (`.code`, message = code); not an
     `OSError`. `class NoRedirect(urllib.request.HTTPRedirectHandler)` whose
     `redirect_request(...)` raises `DownloadError("redirect")`.
   - `default_fetch(url: str, timeout: float) -> bytes`, exactly these parameters, in this order,
     all before `build_opener` is called: (1) `url` not a `str`, not starting with `API_URL + "?"`,
     or containing `api_key` (a case-sensitive substring test) → `ValueError("invalid URL")`; (2)
     `key = os.environ.get(API_KEY_ENV)`, read at each call: missing or exactly `""` →
     `DownloadError("missing_api_key")`; not matching `[A-Za-z0-9]{20,64}` (whole string; so a
     whitespace-only key is `bad_api_key`) → `DownloadError("bad_api_key")`; (3) `url` contains
     the key (a case-sensitive substring test) → `ValueError("invalid URL")`;
     (4) `urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Authorization": "Basic "
     + base64.b64encode((key + ":").encode("ascii")).decode("ascii")}, method="GET")` (the
     `Request` is built with exactly these two headers and no body; the transport headers urllib
     itself adds when sending are not this module's); `urllib.request.build_opener(NoRedirect)` at each call (looked up on the
     module); `opener.open(request, timeout=timeout).read(MAX_RESPONSE_BYTES + 1)`; more than
     `MAX_RESPONSE_BYTES` bytes → `DownloadError("too_large")`; `urllib.error.HTTPError` →
     `"http_error"`; any other `urllib.error.URLError`, `OSError` or `http.client.HTTPException`,
     raised by `open` or by `read` → `"network_error"`; every mapped error raised `from None`; a
     `DownloadError` passes through unchanged (the same object). No error message carries the
     key, the header, the URL or the server's text, and `default_fetch` writes nothing: no
     output to stdout or stderr, no file (spec critique, finding 4).
   - `download_snapshot(query_list: QueryList, out_dir: Path, *, fetch=default_fetch,
     now=utc_now, sleep=time.sleep) -> Path`, in this order: (i) `query_list` not a `QueryList`
     → `TypeError`; (ii) not `capa.recalls.is_approved_list(query_list)` (looked up on that
     module at the call) → `DownloadError("list_not_approved")`; (iii) `start = now()` must be an aware
     `datetime` with UTC offset 0, else `ValueError`; (iv) `out_dir` and `DATA_ROOT` resolved
     (symlinks followed); unless `out_dir` is `DATA_ROOT` or inside it →
     `DownloadError("out_not_allowed")`; (v) `snapshot_id = f"rec-{start:%Y%m%dt%H%M%Sz}"`,
     target `out_dir / snapshot_id`; any directory entry (a dangling symlink included, checked with
     `os.path.lexists`) at the target or at `out_dir / f".tmp-{snapshot_id}"` → `FileExistsError`;
     (vi) for each query in list order: before every fetch but the first, `sleep(PAUSE_SECONDS)`;
     `body = fetch(build_url(query), 60.0)` (exceptions propagate); `now()` again, UTC as in
     (iii), its time is that query's `downloaded_at`; then the body: not `bytes`, not UTF-8 JSON or
     not an object → `DownloadError("bad_response")`; key `error` present → `"api_error"`;
     `results` not a list, `meta` not an object, `meta.last_updated` not a string, `meta.results`
     not an object or `meta.results.total` not an `int` (not `bool`) → `"bad_response"`;
     `results` empty → `"no_results"`; (vii) create `out_dir` (parents too), write into
     `out_dir / f".tmp-{snapshot_id}"`: `responses/<query_id>.json` (each body unchanged),
     `provenance.json` (the keys of step 4 (b): list version and sha256 from `query_list`; per
     query in list order `query_id`, `source_url` = `build_url(query)`, `downloaded_at`, sha256
     and size of the body, `openfda_last_updated` = `meta.last_updated`, `results_total` =
     `meta.results.total`, `results_returned` = `len(results)`, `terms` and `license` from `meta`,
     `""` when missing; bytes exactly `json.dumps(provenance, indent=2, sort_keys=True) + "\n"` in
     UTF-8) and `README.md` (UTF-8, exactly these lines, each ending in `"\n"`: `CREDIT_LINE`, a
     blank line, `Source: https://open.fda.gov (openFDA device/recall, <API_URL>)`, `Query list
     version: <version> (sha256 <sha256>)`, `Download started: <start as YYYY-MM-DDTHH:MM:SSZ>`, a
     blank line, `README_WARNING`), then move it to the target with `Path.rename`; on any error
     after the temporary folder exists it is removed and the error re-raised; (viii)
     `load_snapshot(target, query_list)`; on `SnapshotError` remove the target and re-raise;
     (ix) return the target. Every check of (i)–(v) happens before any fetch; on every failure
     nothing new is left in `out_dir`.
   - `main(argv: list[str] | None = None, *, fetch=default_fetch, now=utc_now,
     sleep=time.sleep) -> int`, run as `.venv/bin/python -m ingest.recall_download [--out <dir>]`
     (no other option; argparse usage errors keep exit code 2): `out` = `--out`, default
     `DATA_ROOT`; `load_query_list(QUERY_LIST_PATH)`, then `download_snapshot(…)`, then
     `load_snapshot(…)` (looked up on the module at each call). A `SnapshotError` prints one
     `rejected <query_id> <ref>: <code>` line per entry of its `.rejected`, in order, then `error:
     <code>`; a `QueryListError` or `DownloadError` prints `error: <code>`; a `FileExistsError`
     `error: snapshot_exists`; any other `ValueError` `error: invalid_input`; each to stderr,
     nothing to stdout, and returns 1. On success it prints exactly: `snapshot: <path>`, one
     `<query_id>: <results_returned> of <results_total>` per query in list order, `records: <kept
     records>`, one `rejected <query_id> <ref>: <code>` per rejection in order, `rejected total:
     <n>`, and returns 0.
6. **`capa/recall_query_list_v1.toml`** (new): a byte-for-byte copy of
   `specs/recall-download/query-list-v1.toml`.
7. **`tests/product/test_maude_download.py`** and **`tests/product/test_warning_letters_download.py`**
   (changed, P4 (a)): replaced by byte-for-byte copies of this spec's key tests of the same names.
   The only change in each: the `ingest/` network check also allows `ingest/recall_download.py`
   with `urllib.request`, `urllib.error`, `http.client`.

## Critique dispositions
Rule and requirement critique, pass 1 (read-only Codex, 2026-11-30), 8 findings:
1. Accepted: DATA-4's list of kept free text left out the product quantity; the full DATA-4 text
   now names it (*Requirement changes* 4).
2. Accepted: `recall_status` was kept verbatim but classed nowhere. openFDA cannot count its
   values (probe: HTTP 404), so no closed table can be fixed; it is now untrusted text under
   DATA-11 and in the DATA-4 list, and the RCA spec's framing covers it (*Out of scope*).
3. Accepted: DATA-11 forbade any derived field, while `record_id` is derived from the product
   recall number; DATA-11 now names that one exception, with no normalisation.
4. Accepted: the kept recall identifiers lead to the public FDA record that names the firm, so
   P2 (a) needed the same documented exception as the warning letters (DATA-6): DATA-10 now keeps
   them as traceability metadata only, never reaching an agent; DATA-4 says they are not a firm
   trace for the review; §7 records it. The rule at the agent is a handover to the RCA spec.
5. Accepted with a change: the field definitions call `res_event_number` "a five digit,
   numerical designation" and the probe saw 5 digits, so the contract now requires exactly 5
   (`bad_event_number` otherwise; a refused record is listed, and criterion 12a stops at more than
   5 % refused). `cfres_id` stays 1–10 digits: no documented length.
6. Accepted: DATA-4 for recalls is now written as not designed yet, assigned to the RCA spec
   (reviewed fields, serialization, codes, loader), status `partial`; *Out of scope* lists the
   handover. The RCA spec's D2 wording ("…DATA-4 personal-data review…" as part of the download)
   is that spec's text: noted for the session that owns it, not changed here.
7. Accepted: DATA-11 now says only `(b)(4)` and `(b)(6)` are read (the MAUDE pattern; the probe
   found no marker in recall text).
8. Accepted: every changed row and line is now given in full (*Requirement changes* 1–6).

Pass 2 (report `logs/critique/rc-recall-download-p2.md`): findings 1–5, 7, 8 confirmed fixed;
6 partly: this spec's side is confirmed, but the RCA spec's D2 still says the download includes
the DATA-4 review, and that spec does not yet design the review record or its loader. Both are the
RCA spec's text and its spec-time work (*Out of scope* → handover); reported to the session that
owns it, not changed here. New, all accepted:
9. Accepted: DATA-9 asks for a UTC time per query's answer; *Change* step 4 now requires each
   query's own `downloaded_at` in the provenance, checked at import.
10. Accepted: "`DATA_ROOT` resolved" did not say what is refused; *Change* step 5 now gives the
   MAUDE rule in full (`out_not_allowed` before anything is created or requested, for direct calls
   too); the key tests cover direct calls, `--out`, a sibling folder and a symlink.
11. Accepted: the README said no part of an answer may reach a versioned file, which contradicts
   the mapped, DATA-4-cleared records the RCA dataset writes; it now forbids the raw answers and
   allows only mapped and cleared records.
12. Accepted: a hash proves consistency, not approval; a caller could build its own list and a
   matching snapshot. The approved list's sha256 is now written in `capa/recalls.py`
   (`QUERY_LIST_SHA256`), and `load_snapshot` and the downloader refuse any other list
   (`list_not_approved`), with a key test using a consistent but different list. (The warning
   letters rely only on the shipped file and its pinning test; this is stricter.)

Spec critique, pass 1 (read-only Codex, 2026-11-30, report `logs/critique/sc-recall-download.md`,
git-ignored; it found no risk class too low), 7 findings:
1. Accepted: the size `!=` → `>` survivor was judged equivalent, wrongly: a declared size larger
   than the stored bytes, with the right sha256, passes the mutant. Verdict changed to `gap`;
   cases added (declared size +1, −1, +1000); the mutant is now caught (criterion 9's M21).
2. Accepted: `__name__ == "__main__"` → `<=` is equivalent (true when run as a module, false when
   imported), not "covered — criterion 14"; `<` and the removed guard stay covered.
3. Accepted: approval compared only the sha256 string the caller's list carries, so a list built
   with the approved string and other queries passed. New public `is_approved_list`: the list
   must equal the one loaded from `QUERY_LIST_PATH`, whose sha256 must be `QUERY_LIST_SHA256`;
   `load_snapshot` and `download_snapshot` use it. Seven fabricated lists (other queries, one
   query, a query dropped, reordered, a limit or a window changed, the version changed), each
   refused; replacing only the pinned sha256 or only the path no longer approves (M20, M14).
4. Accepted: no test checked that `default_fetch` writes nothing; the spec now says it (no stdout,
   stderr or file), and a test runs it sent, failed, with a bad key and a bad URL with writes
   blocked and the output captured (M22).
5. Partly: the agent-side halves of DATA-10 (identifiers never reach an agent) and DATA-11 (text
   framed as data at the agent) cannot be tested before the agent exists. Both rows now say so
   and are `partial`, their agent side assigned to the RCA spec (*Out of scope* → handover), as
   DATA-6 and DATA-7 did for the warning letters. DATA-4's recall part was already marked not
   designed.
6. Accepted: the fixed message is now written: `ValueError("invalid URL")`, checked in every URL
   case (M23).
7. Partly: row 15 stays as a process check of a precondition (raw answers are git-ignored),
   labelled so, PASS on BASE by design; the write boundary itself is row 7.

Spec critique, pass 2 (report `logs/critique/sc-recall-download-p2.md`): pass-1 findings 1–4
and 6 confirmed fixed; 5 partly (the agent side is marked `partial` and handed to the RCA spec,
as decided); 7 partly (see 12 below). New:
8. Accepted: the `is_approved_list` type-guard survivor was judged equivalent, wrongly: an object
   whose `__eq__` always returns `True` passes the mutant. Verdict changed to `gap`; such an
   object is now refused in the key test (M24).
9. Accepted: the "writes nothing" test blocked only `open` and two `Path` writers; it now blocks
   every file and folder primitive of `os` and `pathlib` during the call and checks that the
   working tree is unchanged (M25 creates an empty file, M26 a folder; both caught).
10. Accepted: a failure before the write step must not even create `out_dir`; the failure tests
   now check that it does not exist, and a new test checks that an existing `out_dir` is left as
   it was (M27: `out_dir` created before the fetches; caught).
11. Accepted: a category with no record left makes the run end in `no_results`; criterion 12a now
   says so and that it means stop (amendment or list v2, the PO's decision).
12. Rejected (finding 7 again): row 15 stays a labelled process check. The template allows
   non-regression rows that PASS on BASE, and the warning-letter spec keeps the same row.
13. Accepted: criterion 10 now gives the list's full sha256.

Oracle subagent (2026-11-30; it read only this spec and wrote the two oracles), 10 ambiguities
reported, each answered in the text; none changes the reference implementation's behaviour:
1. "not a `dict`" / "not a `str`": the *Change* preamble now says these are `isinstance` checks.
2. Markers: the table said "any kept string", step 2 named five fields; the table now names the
   same five (no other kept field can hold a marker).
3. Lower-casing: now `str.lower` in the table, as in step 2.
4. "Empty" applies to dates too (an empty optional date is `None`): now said in the preamble.
5. A whitespace-only key: now said to be `bad_api_key` (missing means absent or exactly `""`).
6. The `api_key` and key-in-URL tests: now said to be case-sensitive substring tests.
7. "No other header": now said of the `Request` the module builds, not of the transport headers
   urllib adds.
8. `openfda.device_class` as a list would be `bad_type`: kept; the probe saw strings in all three
   records, and criterion 12a stops at more than 5 % refused records.
9. Order inside step 2 (a): irrelevant, every case gives `bad_type`; not changed.
10. `device_class` named both "as given" and "optional": now only "optional" (empty → `None`, else
   verbatim).

## Amendments
**#1 — an unlistable `responses/` was not tested on the executor's code** (2026-11-30, approved by
the PO in chat).
- *What happened:* the pre-review sweep of `ca65602` (record
  `logs/critique/recall-download/pre-review-ca65602.md`) found one survivor that is a gap: in
  `load_snapshot`, the `except OSError` that turns a failed listing of `responses/` into
  `not_regular` can be replaced by `pass` and every key test still passes. The executor checks
  each answer with `lstat` before listing the folder, so the key test's mode-000 folder is
  refused earlier, at the first `lstat`; a folder that can be traversed but not listed never
  reached the listing. The current code is right (*Change* step 4 (f)). `capa/recalls.py` is
  "test gaps: block in round 1", so the gap is fixed before `/review`.
- *Change:* one case in `test_recall_snapshot.py`: `responses/` at mode 311 (traverse, no read) →
  `not_regular`. Its sha256 in *Key tests* changes; counts: that file 201, `$KT` 1768, suite
  4010. M28 in criterion 9. No rule, interface or code changes.
- *Checked by Claude before the PO's approval,* in a temporary clone of `ca65602`: the amended
  file passes (201) and, with the mutant, fails exactly the new case.
- *Not changed:* the other key tests, the query list, *Change*. The sweep's other survivors are
  judged in the record (one `unspecified`: a regular answer file that cannot be read; a backlog
  item at loop close).

**#2 — the snapshot id of criterion 12a recorded** (2026-11-30, approved by the PO in chat).
- *What happened:* the real download (criterion 12a) ran at `8bb9009` and succeeded; criterion
  12 asks Claude to record the snapshot id before `/review`. It is recorded by this amendment, the
  one kind of Claude commit `HARNESS.md` step 4 allows on the branch (the warning-letter loop's
  record commit stopped `/review`, the open-work list → *Spec-branch records that `/review` accepts*).
- *Change:* *Outside git* records the id, the run's output and that it ran in the branch's
  worktree; criterion 12b's expected result is now the exact line. No rule, interface, code or
  key test changes; no executor run is needed.
- *Checked by Claude:* criterion 12b at `8bb9009` prints exactly that line; the grep prints `1`.

## Agent card
none. No agent is built; the RCA agent spec builds its cases from `snapshot_record` output after
the DATA-4 review.

## Risk class
- `capa/recalls.py` — High — it removes contact and address data and refuses records outside the
  contract; a wrong output would put personal data or a wrong root-cause category into the RCA
  eval dataset, and only the DATA-4 human review comes later (it reads text, not dropped fields);
  test gaps: block in round 1 — the module feeds an eval dataset (`HARNESS.md`: code that builds
  eval datasets is always High).
- `ingest/recall_download.py` — High — it holds the API key and the write boundary; a key in the
  URL, the output or a file, or a raw answer written outside `data/`, would not be caught by any
  later step; test gaps: backlog — its rules are the MAUDE downloader's, already tested there, and
  the real run (criterion 12) exercises it.
Spec class: High · `/review` round cap: 3

## Key tests
Seven files (1768 cases, counted by `pytest`; 1660 new, plus the 108 of the two replaced copies).
Each guards one rule; the snapshot file holds the synthetic snapshot builder the downloader file
imports, and the mapping file the base record the others import. Seven, one over the 3–6 range,
because two existing key-test copies must change with this spec and a key-test copy changes only
by a key test (P4 (a)); the five new files are one per rule, as in the MAUDE and warning-letter
specs.

| File | Target in tests/ | Rule it guards (req. IDs) | Criterion # | sha256 |
|------|------------------|---------------------------|-------------|--------|
| `specs/recall-download/key_tests/test_recall_query_list.py` | `tests/product/test_recall_query_list.py` | The list format and every refusal; the shipped list v1 pinned by sha256 and entry by entry; `QUERY_LIST_SHA256`; `build_url` and `encode_term` exact for every shipped query and every root cause (DATA-9) | 3 | `6a7bd11e3e1f062757fd2386d6c38090022efe4495772ee1f752c8a5a2ddbc8e` |
| `specs/recall-download/key_tests/test_recall_mapping_contract.py` | `tests/product/test_recall_mapping_contract.py` | Mapping v1: a golden record, field order, every dropped field (contact, address, facility, firm, trade name, premarket numbers, unknown) never copied and never influencing, empty handling, every refusal code alone and every pair in order; the `map_record` oracle (DATA-10) | 4 | `0af4096be6feaab1e849447290cfd6b3222078cbd1ded5439b655fc6cde73da1` |
| `specs/recall-download/key_tests/test_recall_untrusted_text.py` | `tests/product/test_recall_untrusted_text.py` | Text verbatim and driving nothing else; the 43 root causes each accepted and their near misses refused; the device-class table; the two markers from kept text only; the record id (DATA-11) | 5 | `e973c2de7677a5aea18f80d3ce6091710d53344bf870bd1cb628a4e51a2edf3e` |
| `specs/recall-download/key_tests/test_recall_snapshot.py` | `tests/product/test_recall_snapshot.py` | Only the approved list (`is_approved_list`: equal to the shipped one, whose sha256 is pinned; fabricated lists refused); provenance per query checked against the list, the bytes and `meta`; every tampering refused with its code and in order; regular files only; refused, mismatched and duplicate records listed; read-only provenance; `snapshot_record` (DATA-9, DATA-10) | 6 | `48cb8cd0abcd0740b5c767de670de9088ee00eec48ab64b8c7a3f39caf419926` |
| `specs/recall-download/key_tests/test_recall_download.py` | `tests/product/test_recall_download.py` | The key (environment only, per call, refused before any connection, basic-auth header only); nothing written by `default_fetch`; one GET per listed query in order, pause between, no redirect, size limit, transport errors as codes without cause; approval, UTC clock, `DATA_ROOT` boundary, no overwrite, nothing left on failure; README and provenance byte for byte; CLI output and errors; imports and the `ingest/` network boundary; the `default_fetch` oracle (DATA-9; harness) | 7 | `10a332116f0bbb1540053bc4b8ae2b5af86a0f31105c3e6de4640ead594d870d` |
| `specs/recall-download/key_tests/test_maude_download.py` | `tests/product/test_maude_download.py` (replaces the existing copy) | The MAUDE downloader rules, unchanged; the `ingest/` network check also allows `ingest/recall_download.py` (DATA-1; harness) | 8 | `dadd3f1b85c70ec5646f1983f84d959bdec76ece831398b83389b0199e61feb2` |
| `specs/recall-download/key_tests/test_warning_letters_download.py` | `tests/product/test_warning_letters_download.py` (replaces the existing copy) | The warning-letter downloader rules, unchanged; the same allowance (DATA-5; harness) | 8 | `43ce90a45e9af2b6d5046682495ce351398bf68a3bf67703b64e49f7f2364349` |

The two replaced copies differ from the current ones (sha256 `42c38c05…` and `65d0751a…`) only
in their docstring and in one allowed entry each (`diff` checked; P4).

Checklist (`HARNESS.md` → *Key test checklist*), per rule:
- *Query list and URLs (DATA-9):* (a) `limit` 1 and 1000 accepted, 0, 1001, −1 refused (list and
  `build_url`); `query_id` 60 characters accepted, 61 refused; `posted_from` = `posted_to`
  accepted, one day after refused; `list_version` "1", "12" accepted, "0", "01" refused. (b) a bad
  second entry and duplicates found in the second entry refused. (c) every one of the 43 root
  causes through `build_url` and back; near misses (case, trailing space, "Training") refused;
  every entry key missing and an extra key; every wrong type (`bool`, `float`, string date,
  `datetime`). (d) `missing_list` (absent, folder) and `bad_list`, each from an input that gives
  only it. (e) the URL changes with each of root cause, dates and limit, and not with `query_id`;
  the 13 shipped entries and URLs compared one by one.
- *Mapping (DATA-10):* (a) each pattern at and around its length (product number 3/4/5 digits,
  event number 4/5/6, cfRES 1/10/11, product code 2/3/4) and every date edge (leap days, 0001,
  9999, month 13, day 32, one-digit fields). (b) a refusal in a later field after good earlier
  ones (every code pair). (c) every dropped field × 10 odd values, at the top level and in
  `openfda`; every read field × 7 wrong types; every empty form of every required field. (d)
  each of the 14 codes alone, and every pair of codes on different fields in the spec's order.
  (e) every kept field given a value different from every other (`test_each_kept_field_comes_from_its_own_source`).
- *Text as data (DATA-11):* (a) marker near misses (`(b) (4)`, `(b)(46`, `(b)(7)(C)`, `(b)4`).
  (b) both markers from any two of the five fields, in both orders; a marker after a first
  unmarked part of the text. (c) both markers × both spellings × the five fields; all 43 root
  causes and their near misses; all six device classes and 13 near misses. (d) not applicable:
  no code of its own beyond the mapping's (`unknown_root_cause`, `unknown_device_class` are
  covered there and here). (e) a change in one text field changes only that field; text naming
  other values changes nothing.
- *Snapshot (DATA-9, DATA-10):* (a) counts 0 accepted (then refused by the later check), −1,
  booleans, floats and text refused; times at the first and last allowed second, leap days, and
  20 malformed or unreal times; sha256 of 63 characters and upper case. (b) every tampering at
  the first entry and at a later one (positions 4–12); rejections in list then result order. (c)
  every provenance key missing or extra; every `bad_response` form; each `meta` value off in both
  directions; each kind of file (symlink, wrong kind, unreadable folder, extra file or folder).
  (d) every code alone, and the order `bad_provenance` → `not_on_list` → `list_mismatch` →
  `url_mismatch` → files → `unexpected_file` → `hash_mismatch` → `bad_response` →
  `meta_mismatch` → mapping; `root_cause_mismatch` before `duplicate_record`. (e) distinct
  product numbers, event numbers, cfRES ids, reasons, URLs and times per query;
  `snapshot_record` for a second-query and the last record.
- *Downloader (DATA-9):* (a) key lengths 19, 20, 64, 65; answers of `MAX_RESPONSE_BYTES` and one
  byte more. (b) the 13 fetches in list order with a pause only between them; a bad answer at the
  fifth query stops there; each query's own time. (c) every transport error from `open` and from
  `read`; every clock form (naive, +01:00, −05:00, +00:00:01, text, number); every `out_dir` form
  (outside, sibling prefix, `..`, symlink out, nested inside); every existing-entry kind × both
  names; every bad-answer form. (d) every `DownloadError` code and every CLI error line, each
  from an input that gives only it. (e) the exact request (URL, method, both headers, timeout,
  read size), the URL per query, the time per query.

Mutation sweep (spec time): reference implementation in a throw-away clone of `main` at
`88a842a` (patch `logs/critique/recall-download/reference-implementation.patch`, sha256
`3f895c995eae6e8e515f80159bce3991dd42efab197c267efe9d460b7d77c974`, never committed); full sweep
3 (after the spec critique changed the code) of kinds 1–3 on `capa/recalls.py` and
`ingest/recall_download.py`, then two survivors-only reruns after added cases only (the second
after spec critique pass 2), with the seven
key tests at the sha256 above: kind 1 (guards) 87 total, 84 caught, 0 invalid, 3 survived; kind 2
(comparison operators) 212 total, 205 caught, 3 invalid, 4 survived; kind 3 (integers ±1) 28
total, 28 caught, 0 invalid, 0 survived; not covered: every kind other than 1–3. Unmutated: key
tests 1767 passed, whole suite 4009 (2350 on `main` + 1659), ruff clean. Survivors:
`len(set(ids)) != len(ids)` → `<` — equivalent (a set is never larger than its list);
`names != expected` → `>` — equivalent (every expected answer was checked present just before);
`_timestamp` and `_snapshot_id` `except ValueError: return False` → `pass` — equivalent (the
function returns `None`, refused like `False`); `__name__ == "__main__"` → `<=` — equivalent
(true when run as a module, false when imported; spec critique finding 2); the
`if __name__ == "__main__"` block removed and `==` → `<` — covered — criterion 14. Sweeps 1 and
3 found 11 gaps, each fixed by added cases (both directions of seven comparisons and of the
pinned list sha256, lenient snapshot ids, negative clock offsets, the `DATA_ROOT` default, an
unreadable `responses/`, which the spec now names); the critique found one more (a declared size
larger than the bytes), fixed the same way, and pass 2 one more (an object that claims equality
with any list, which the `is_approved_list` type check refuses). Hand mutations: 23; 22 caught
(criterion 9's M1–M14 and M20–M27), 1 equivalent (the record's root cause matched to its query ignoring case:
both values passed the exact table check and no two of the 43 values are equal ignoring case).
Record: `logs/critique/recall-download/sweep-record.md`.
Oracle: `capa/recalls.py` — `test_recall_mapping_contract.py::test_map_record_agrees_with_the_oracle`
(4000 derandomized examples, every outcome present); `ingest/recall_download.py` —
`test_recall_download.py::test_fetch_prechecks_agree_with_the_oracle` (3000 examples, all four
outcomes present). Both oracles written by a general-purpose subagent given only this spec
(2026-11-30, `logs/critique/recall-download/oracles-from-subagent.py`), copied without changing
their logic; both agree with the reference implementation. Its 10 reported ambiguities:
*Critique dispositions* → *Oracle subagent*.

## Files to read
- `DOMAIN_MODEL.md` §7, §10.6; `sop/SOP-CAPA-001.md` §13.6
- `capa/maude.py`, `ingest/maude_download.py`, `capa/warning_letters.py`,
  `ingest/warning_letters_download.py` (the patterns this spec follows)
- `tests/conftest.py`, `tests/product/test_guards.py`, `tests/product/test_no_real_api_in_tests.py`
- `specs/recall-download/` (the query list and all key tests)

## Files to change
- `capa/recalls.py` (new)
- `capa/recall_query_list_v1.toml` (new, copy of the list)
- `ingest/recall_download.py` (new)
- `tests/product/test_recall_query_list.py`, `test_recall_mapping_contract.py`,
  `test_recall_untrusted_text.py`, `test_recall_snapshot.py`, `test_recall_download.py` (new, key
  test copies, all under `tests/product/`)
- `tests/product/test_maude_download.py`, `tests/product/test_warning_letters_download.py`
  (changed: replaced by this spec's key-test copies)

## Outside git
- One recall snapshot in the main checkout's `data/recalls/` (git-ignored; checked on BASE
  2026-11-30: `git check-ignore` exit 0) · the PO runs the downloader once, with the PO's OK in chat
  for that exact command, typing the openFDA key at a hidden prompt (the MAUDE command form,
  `( read -rs "OPENFDA_API_KEY?openFDA key: " && export OPENFDA_API_KEY && echo &&
  .venv/bin/python -m ingest.recall_download; rc=$?; unset OPENFDA_API_KEY; echo "exit: $rc";
  exit $rc )`), in a Terminal tab Claude prepares in a temporary clone of the branch HEAD with its
  own `.venv`; free, one request per query (P1 (a): 13, about 30 seconds); Claude reads the tab
  only after `exit:` and moves the snapshot folder unchanged into the main checkout · before
  `/review` (criterion 12) · undo: delete that snapshot folder.
  **Recorded (12a, amendment #2): `SNAPSHOT_ID=rec-20261130t195555z`**, downloaded at `8bb9009` on
  2026-11-30 by the PO with the PO's OK in chat (exit 0; per query `50 of 77`, `47 of 47`, `50 of
  719`, `50 of 60`, `35 of 35`, `50 of 2154`, `50 of 82`, `50 of 1126`, `50 of 143`, `50 of
  781`, `50 of 302`, `22 of 22`, `50 of 102`; `records: 603`; one refusal, `rejected
  equipment-maintenance Z-0179-2022: missing_product_code`; `rejected total: 1`, 0.17 %). Run
  in the branch's worktree `.worktrees/recall-download` instead of a temporary clone (the app
  opens Terminal tabs only inside the project); same HEAD, its own `.venv`. Moved unchanged
  (every file's sha256 compared) into the main checkout's `data/recalls/`.
- P5 (a) only: the research probe (three requests, same hidden-prompt form, answers in a temporary
  directory, deleted after the formats are written into this spec) · the PO, with the PO's OK ·
  before the key tests are written · undo: nothing is kept.

## Acceptance criteria
Set once per clone, from its root: `KT="tests/product/test_recall_query_list.py
tests/product/test_recall_mapping_contract.py tests/product/test_recall_untrusted_text.py
tests/product/test_recall_snapshot.py tests/product/test_recall_download.py
tests/product/test_maude_download.py tests/product/test_warning_letters_download.py"` (one line;
`$KT` below is used unquoted, in `bash`: zsh does not split it). Every pytest command adds `-p
no:cacheprovider`. Rows 1, 10 and 11 are process checks. "On BASE" results marked *observed* were
run on `main` at `88a842a` on 2026-11-30 with the final key tests (the open-work list → *Spec rows that
run on BASE*).

| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE; the HEAD suite = the BASE tests plus the 1660 new key-test cases (2350 + 1660 = 4010 when BASE is `main` at this spec's commit) | harness | PASS |
| 2 | `.venv/bin/python -m pytest $KT -q -p no:cacheprovider` | 1768 passed | DATA-9, DATA-10, DATA-11 | FAIL — observed: exit 4 (files missing) |
| 3 | `.venv/bin/python -m pytest tests/product/test_recall_query_list.py -q -p no:cacheprovider` | 148 passed | DATA-9 | FAIL (file missing) |
| 4 | `.venv/bin/python -m pytest tests/product/test_recall_mapping_contract.py -q -p no:cacheprovider` | 610 passed | DATA-10 | FAIL (file missing) |
| 5 | `.venv/bin/python -m pytest tests/product/test_recall_untrusted_text.py -q -p no:cacheprovider` | 590 passed | DATA-11 | FAIL (file missing) |
| 6 | `.venv/bin/python -m pytest tests/product/test_recall_snapshot.py -q -p no:cacheprovider` | 201 passed | DATA-9, DATA-10 | FAIL (file missing) |
| 7 | `.venv/bin/python -m pytest tests/product/test_recall_download.py -q -p no:cacheprovider` | 111 passed | DATA-9 | FAIL (file missing) |
| 8 | `.venv/bin/python -m pytest tests/product/test_maude_download.py tests/product/test_warning_letters_download.py -q -p no:cacheprovider` | 108 passed (the replaced copies) | DATA-1, DATA-5; harness | PASS — observed: 108 passed on BASE's own copies (row 10 tells the copies apart) |
| 9 | in a fresh clone of HEAD with its own `.venv` (`UV_CACHE_DIR="$TMPDIR/uv-cache" uv sync --locked`): first `$KT` must pass unmutated; then for each of M1–M28 below, and each of `/review`'s own mutations (at least 3, its choice, listed in its report: discretionary extra evidence), separately on a fresh copy of the one file the mutation changes: apply it, run `.venv/bin/python -m pytest $KT -q -p no:cacheprovider` | exit code 1 for every mutation; `/review` notes the failing test ids and reports PASS / FAIL per mutation | DATA-9, DATA-10, DATA-11 | FAIL (files missing) |
| 10 | `shasum -a 256` of each key-test target and of `capa/recall_query_list_v1.toml` | each equals its sha256 in *Key tests* (row by row) and `107eeabd9f5ed658a55da774afc5ec29c98917c463521dce2606dfcdadbe7999` for the list | harness | FAIL — observed: the two existing copies are `42c38c05…` and `65d0751a…`; the other files missing |
| 11 | `git diff --name-only $BASE` | exactly the files in *Files to change*; no other existing file changed (`tests/conftest.py`, `pyproject.toml`, `uv.lock`, `capa/maude.py`, `ingest/maude_download.py`, `capa/warning_letters.py`, `ingest/warning_letters_download.py` included) | harness | FAIL — observed: empty output (0 lines) |
| 12 | (PO) **(12a) Download, once:** the PO, with the PO's OK in chat, runs the *Outside git* command in the Terminal tab Claude prepared, from a temporary clone of HEAD; Claude moves the snapshot folder, unchanged, into the main checkout's `data/recalls/` and records the snapshot id in *Outside git* before `/review`. **(12b) Final load, at the final HEAD:** in a checkout of HEAD, set `MAIN=<path to the main checkout>` and `SNAPSHOT_ID=<the recorded id>`, then `.venv/bin/python -c "import sys; from pathlib import Path; from capa.recalls import QUERY_LIST_PATH, load_query_list, load_snapshot; s = load_snapshot(Path(sys.argv[1]), load_query_list(QUERY_LIST_PATH)); p = s.provenance; print(p['snapshot_id'], p['query_list_sha256'], [q['results_returned'] for q in p['queries']], len(s.records), len(s.rejected))" "$MAIN/data/recalls/$SNAPSHOT_ID"`, and `grep -c 'Data provided by the U.S. Food and Drug Administration.' "$MAIN/data/recalls/$SNAPSHOT_ID/README.md"` | (12a) exit 0; per query `<returned> of <total>` with returned = min(50, total) (expected from the probe: 50 each, except labeling-mix-ups 22, material-component-contamination 35, use-error 47; FDA may have changed records since); more than 5 % of the records refused means stop: Claude proposes an amendment to the PO; a category with no record left in the window ends the run with `error: no_results` (*Change* step 5 (vi)) and also means stop: an amendment, or a list v2, decided by the PO. (12b) prints exactly `rec-20261130t195555z 107eeabd9f5ed658a55da774afc5ec29c98917c463521dce2606dfcdadbe7999 [50, 47, 50, 50, 35, 50, 50, 50, 50, 50, 50, 22, 50] 603 1` (amendment #2; checked by Claude at `8bb9009`); the grep prints `1` | DATA-9, DATA-10 | n/a — needs the snapshot (12a: network and the PO's OK) |
| 13 | `/review` reads `capa/recalls.py` and `ingest/recall_download.py` | `capa/recalls.py` imports only the modules of *Change* step 1 and opens no file except through `load_query_list` and `load_snapshot`; `map_record` builds its result only from the fields *Mapping contract* names; the key read only through `os.environ.get(API_KEY_ENV)` inside `default_fetch`, sent only as the `Authorization` header, never written by any code path; the downloader requests only `build_url` of the approved list's queries and writes only inside `out_dir` after the `DATA_ROOT` check; no key, person, firm or raw answer text hard-coded | DATA-9, DATA-10 | FAIL (files missing) |
| 14 | `.venv/bin/python -m ingest.recall_download --help` | exit 0; lists `--out` and no other option besides `-h` (a smoke check that the module runs as a command; the behaviour is in row 7) | DATA-9 | FAIL — observed: exit 1 (module missing) |
| 15 | `git check-ignore -q data/recalls/rec-20261201t100000z/responses/employee-error.json && git check-ignore -q data/recalls/rec-20261201t100000z/provenance.json; echo $?` | prints `0` (raw answers and provenance are git-ignored; a process check of a precondition, not of this change: the write boundary itself is tested in row 7) | DATA-10 | PASS by design — observed: `0` (`data/` already ignored) |

Mutations for criterion 9 (each applied alone; texts exact in
`logs/critique/recall-download/hand_mutations.py` and `sweep-ref-2.json`). In `capa/recalls.py`:
M1 the device class read from a top-level `device_class` instead of `openfda`; M2 markers read
from `reason_for_recall` only; M3 `duplicate_record` checked before `root_cause_mismatch`; M4
only the first provenance entry's URL compared; M5 optional text trimmed; M6 the record id built
from the event number; M7 a malformed product number echoed as the rejection ref; M8 the URL
without the `%22` quotes around the term; M9 the approved sha256 read from a copy taken at
import; M15 `downloader_version` compared with `>` instead of `!=`; M16 the `_snapshot_id` format
check removed (only `strptime` left); M19 an unreadable `responses/` not turned into
`not_regular`. In `ingest/recall_download.py`: M10 the start time written as every query's
`downloaded_at`; M11 the key cached across calls; M12 the pause after every request instead of
between; M13 the refusals of a failed run printed to stdout; M14 the downloader's approval checked
by the list's sha256 string only, not through `is_approved_list`; M17 the clock's offset compared with `>`
instead of `!=` (negative offsets accepted); M18 `DATA_ROOT` built from `parents[2]`; M22 the
`Authorization` header printed by `default_fetch`; M23 another message for a refused URL. In
`capa/recalls.py` (spec critique): M20 `is_approved_list` comparing only the list's sha256
string with `QUERY_LIST_SHA256`; M21 a declared size larger than the stored bytes accepted
(`len(body) > response_bytes`); M24 `is_approved_list` without its type check (spec critique
pass 2). In `ingest/recall_download.py` (pass 2): M25 `default_fetch` creating an empty marker
file; M26 `default_fetch` creating a folder; M27 `out_dir` created before the fetches. Amendment #1, in
`capa/recalls.py`: M28 an unlistable `responses/` not turned into `not_regular` (the
`except OSError` around listing `responses/` replaced by `pass`).

## PO acceptance
- [x] (PO, chat, 2026-11-30: OK; Z-0931-2021 "Employee error", Z-1518-2021 "Vendor change
  control", Z-0770-2021 "Under Investigation by firm": reason, root cause, description and action
  equal to the raw values character for character; no contact, address or firm field in the
  mapped records; firm and brand names inside the free text left to the DATA-4 review of the RCA
  spec) Claude shows the PO three mapped records from the real snapshot (one "Employee error", one
  supplier-type, one "Under Investigation by firm"), each next to its raw record → the PO confirms
  the reason and root cause are copied whole and that no contact, address or (P2 a) firm field is
  in the mapped record.

## Spec-time steps still to do (Claude, before asking for approval)
1. Done: the PO decided P1–P5 (option (a) each, 2026-11-30).
2. Done: the probe (2026-11-30); formats, spellings and counts in *Research* → *Probe results*
   and *Mapping contract*.
3. Done (2026-11-30): the query list v1, `specs/recall-download/query-list-v1.toml`, sha256
   `107eeabd9f5ed658a55da774afc5ec29c98917c463521dce2606dfcdadbe7999`: the 13 categories of P1
   (a), each spelled as in the 43-value list (checked), window 2021-01-01 – 2024-12-31, limit 50.
   Approved by the PO with this spec (2026-11-30).
4. Rule and requirement critique done (two passes, 2026-11-30, *Critique dispositions*). The
   full texts of *Requirement changes* go into `DOMAIN_MODEL.md` with this spec's commit, after
   the PO's approval (not before: the folder is shared and the rows are part of this change).
5. Done (2026-11-30): key tests, reference implementation, two sweeps, hand mutations, oracles;
   *Key tests* completed with digests, checklist, coverage statement and verdicts; counts in the
   criteria.
6. Done: spec critique, two passes (2026-11-30), dispositions written in (*Critique
   dispositions*).
7. Done (2026-11-30): rows 2, 8, 10, 11, 14 and 15 run on BASE with the final key tests; observed
   results in *Acceptance criteria*. After the critique's changes the BASE results are the same
   (the new files are absent on BASE, the replaced copies are BASE's own).
8. Done: the PO approved the spec in chat (2026-11-30) → `Status: APPROVED`; Claude commits the
   spec, `specs/recall-download/` and the `DOMAIN_MODEL.md` changes with the PO's OK.

## Out of scope
- The RCA agent, its cases and labels (`specs/2026-11-30-rca-agent.md`).
- **Handover to the RCA agent spec:** (1) DATA-4 for the recall records its dataset writes: the
  reviewed fields (every versioned field), their canonical serialization and sha256, the fixed
  reason codes, the firm and brand traces in the text, and the loader that refuses records
  without `clear`; (2) DATA-10: `product_res_number`, `res_event_number`, `cfres_id`, the record
  id and the snapshot's provenance never reach the agent's input, a prompt, an eval CAPA file or
  any output shown to the agent; (3) SOP §13.6 at the agent: every kept text field (recall status
  included) is framed as untrusted data; (4) each eval case stores its `snapshot_record`, so it is
  traceable to the snapshot and the query.
- `device/enforcement` (recall class), bulk zip files, paging beyond one query (`skip`), other
  openFDA endpoints, scheduled downloads.
- The MAUDE downloader's `HTTPException` gap (the open-work list), any change to `capa/maude.py`,
  `ingest/maude_download.py`, `capa/warning_letters.py`, `ingest/warning_letters_download.py`.
- A repo `README.md` with the credit line (comes when the repo is prepared for publishing).
