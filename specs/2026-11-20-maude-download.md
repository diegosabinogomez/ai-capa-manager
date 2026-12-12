# MAUDE download and the MAUDE → QualityEvent mapping contract

Date: 2026-11-20 · Status: DONE
Critique: 2026-11-20, read-only Codex, two passes each. Rule and requirement critique of
`DOMAIN_MODEL.md` §7 / §10.6: pass 1, 6 findings (6 accepted); pass 2, 9 items (5 confirm pass 1
fixed, 4 new, all accepted). Spec critique: pass 1, 12 findings (9 accepted, 3 partly); pass 2, 19
items (11 confirm pass 1 fixed, 1 partly fixed, 7 new: 4 accepted, 2 partly, 1 rejected). Reports
`logs/critique/{rc,sc}-maude-download{,-p2}.md` (git-ignored); dispositions in *Critique
dispositions*.
Amendment #1: **APPROVED** (PO's OK in chat for this text, 2026-11-20; option chosen by the PO
in chat the same day): the first real download got HTTP 403
`API_KEY_MISSING`; openFDA now requires a free API key. The key is read only from
`OPENFDA_API_KEY`, sent only as a basic-auth header, typed by the PO at a hidden prompt, and never
reaches the URL, the output or a file (*Field list check*, *Scope decisions*, *Change* steps 4–5,
*Key tests* `test_maude_download.py`, M31–M44, *Outside git*, criteria 1, 2, 8, 9, 12, 13).
Amendment #2: **APPROVED** (PO's OK in chat for this text, keeping `MAPPING_VERSION = "1"`,
2026-11-20; option chosen by the PO in chat the same day): the real download (snapshot `frn-20261120t135132z`, run by
the PO, exit 0) mapped 996 of 1000 reports; the 4 refused all carry `report_source_code` "User
Facility report", a spelling the field definitions do not show. Mapping version 1 now also maps
that exact spelling to `user_facility`; every other spelling is still refused, with no case
folding or trimming. `MAPPING_VERSION` stays `"1"`: the contract binds from this spec's merge
(*Mapping contract*); before it no mapped record is stored and no eval exists (*Field list
check*, *Mapping contract*, *Change* step 2, *Key tests* `test_maude_mapping_contract.py` and
`test_maude_invalid_reports.py`, M45–M48, criteria 1, 2, 3, 5, 9, 12).
Amendment #3: **APPROVED** (PO's OK in chat for this text, 2026-11-20; option chosen by the PO
in chat the same day): `/review` of
`d74a4c7` found that removing the real-time check of `downloaded_at` in `load_snapshot` (keeping
only the format check) passes every key test, although *Change* step 4 (b) requires
`YYYY-MM-DDTHH:MM:SSZ` *forming a real time*. Step 4 (b) now spells out what a real time is; 13
well-formed or nearly well-formed but invalid times now each expect `bad_provenance`, and four
real edge times (two leap days, the first and the last allowed second) must load. The rule's
meaning and the code interface do not change; the code at `d74a4c7` already behaves this way (*Change* step 4 (b), *Key tests* `test_maude_snapshot.py`,
M49–M53, criteria 1, 2, 7, 9).
Amendment #4: **APPROVED** (PO's OK in chat for this text, 2026-11-21; option chosen by the PO
in chat the same day): `/review` of `9b94bf1` found four mutations of rules the spec
already names that pass every key test: a text-prefix `DATA_ROOT` check that accepts the sibling
`data/maude-other/` (*Change* step 5 (ii-b)); `report_number` left out of the redaction-marker
scan (step 2); a count of `-1` accepted in `provenance.json` (step 4 (b)); and no check for a
leftover `.tmp-<id>`, which then downloads and deletes that folder (step 5 (iii)). Once approved
and copied by the executor, the key tests cover each case and its neighbours: two prefix-sibling
folders and a symlink out of `DATA_ROOT` refused by `download_snapshot` before any fetch, and a
nested folder inside it accepted; all four spellings of both markers counted in each kept string
field and in a later list value, patient, device (each field) and narrative (each type); the
three counts refused at `-1` (the total also in `meta`), as `True`, `False`, a float or text, and
accepted at `0`; any entry already at `.tmp-<id>` or at the target refused before any fetch and
left untouched. One rule is made precise and needs a code change: step 5 (iii) "exists" means
any directory entry, a dangling symlink included, checked without following symlinks. The code
at `9b94bf1` uses `Path.exists`, which treats a dangling symlink as absent: it then fetches, and
a dangling symlink at the target would be replaced by the rename (two key-test cases fail
there). Nothing else changes in the rules, the interface or the code (*Change* step 5 (iii),
*Key tests* `test_maude_snapshot.py` and `test_maude_untrusted_text.py`, M54–M66, criteria 1,
2, 6, 7, 9).

## Problem
No external data has entered the project yet (`DOMAIN_MODEL.md` §7, "nothing downloaded"). The
triage agent (next loop) needs real FDA MAUDE adverse-event reports to build its 50-case eval
dataset, in one fixed format. Without a fixed mapping each later spec would read the raw openFDA
JSON its own way, personal data could reach versioned files, and an eval case could not be traced
back to the exact download it came from.

## Why now
- What this unblocks or solves now: Loop 10, the triage agent spec (the open-work list → *Triage agent
  spec*). Its eval dataset v1 is built from the snapshot this spec downloads, mapped by this
  spec's contract, with no second mapping (PO, 2026-11-20).
- What happens if it is not done: the triage spec would have to design the download and the
  mapping itself, inside a spec that also brings the first real model calls, and its eval cases
  would rest on hand-picked JSON with no recorded source.

## Requirements
New IDs `DATA-1` … `DATA-4` (`DOMAIN_MODEL.md` §10.6, committed before this spec).

| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| DATA-1 | MAUDE snapshot: exact source URL, query, UTC download time, sha256 and size of the stored bytes, openFDA `last_updated`, total, terms and license (checked against the stored answer), credit line; the import refuses a snapshot whose provenance is missing, inconsistent or does not match its bytes; a new download never overwrites an earlier one; every mapped event can be tied to its snapshot (`snapshot_record`); the downloader talks only to the fixed openFDA URL, follows no redirect and writes only under `data/maude/` | 2, 7, 8, 9, 10, 11, 12, 13 |
| DATA-2 | Mapping version 1: only the allowlisted fields of *Mapping contract* survive; patient demographics, every contact / address / reporter / distributor field and every unknown field (GMDN-like included) are dropped: never copied into the mapped event and never influencing it, whatever their value or type; a report that does not fit is refused with a code and listed, never guessed; the raw answer stays in the git-ignored `data/maude/` | 2, 3, 4, 5, 7, 8, 9, 12, 13 |
| DATA-3 | In the mapping, kept free text (narratives, problem terms) and kept identifiers are copied verbatim; no field is derived from their contents, except `redaction_markers`; controlled values go only through the fixed value tables | 2, 6, 9 |

`DATA-4` (human review of kept free text for personal data before any versioned file) is **not**
covered: this spec writes no versioned data. It is a handover to the triage spec (*Out of
scope*). The other half of SOP §13.6, keeping external text from acting as an instruction to an
agent, is also the triage spec's.

`CA-a` (review nonconformities, including complaints) is not advanced by this spec: the snapshot is
only the input of the triage review. Its *Verified by* changes with the triage eval.

## Field list check (`DOMAIN_MODEL.md` §7)
Checked on **2026-11-20** against `https://open.fda.gov/fields/deviceevent.yaml` (machine-readable
field definitions), the endpoint pages under `https://open.fda.gov/apis/device/event/`,
`https://open.fda.gov/apis/query-parameters/`, `https://open.fda.gov/apis/authentication/` and
`https://api.fda.gov/download.json`. Findings that shape this spec:
- Record shape: top-level fields, plus arrays `device[]` (with an `openfda` object), `patient[]` and
  `mdr_text[]`. The full lists, as checked, are the `DROPPED_*` tuples and the kept fields in the
  key test `test_maude_drops_personal_data.py`.
- **No GMDN field** in `device/event`. The allowlist drops any future or GMDN-like field anyway.
- Problems are FDA problem *terms* (strings), not codes: `product_problems`,
  `patient[].patient_problems`. Outcomes: `patient[].sequence_number_outcome`.
- `mdr_text[].text_type_code` values: "Description of Event or Problem", "Manufacturer Evaluation
  Summary", "Additional Manufacturer Narrative".
- `event_type` values: Death, Injury, Malfunction, Other, "No answer provided" (the definitions
  also show the internal injury codes IN / IL / IJ under one label "Injury").
- `report_source_code` values: Manufacturer report, Voluntary report, User facility report,
  Distributor report. Amendment #2: the real download (2026-11-20) also shows "User Facility
  report" (4 of 1000 reports); "User facility report" did not occur in it, but stays mapped, as
  documented.
- Personal data: patient age, sex, weight, ethnicity, race; manufacturer contact name, title,
  phone and address; distributor and manufacturer addresses. No reporter or patient name field is
  documented.
- **Not documented** (the real download, criterion 11, checks them): the literal date format (this
  spec assumes `YYYYMMDD`, as the openFDA query examples use), that `mdr_report_key` is all
  digits, and the `(b)(4)` / `(b)(6)` redaction markers (they appear inside text).
- **Corrected by amendment #1 (2026-11-20):** the real download got HTTP 403 `API_KEY_MISSING`;
  the authentication page now says a key is required for every call (free of charge), sent as the
  `api_key` parameter or as a basic-auth user name. With a key: 240 requests / minute, 120,000 /
  day. The next bullet is the first check, **superseded** and kept only as history: do not follow
  it.
- *(Superseded by amendment #1.)* Limits without an API key: 240 requests / minute, 1,000 / day per IP; `limit` ≤ 1000, `skip` ≤
  25000. One query of ≤ 1000 records needs no key and no paging. Bulk files are zipped JSON parts
  of ~50–80 MB (not used here).
- `meta` of a query answer has `disclaimer`, `terms`, `license`, `last_updated` and `results`
  (`skip`, `limit`, `total`). No attribution text is given on these pages; the credit line is the
  one `DOMAIN_MODEL.md` §7 records from the openFDA terms page (checked 2026-11-12).

## Scope decisions (PO, 2026-11-20, chat)
- A small downloader runs **one fixed query** against the openFDA API and stores a snapshot under
  the git-ignored `data/maude/`. No bulk zip, no file downloaded by hand in a browser: the data
  comes only through the downloader. A free openFDA API key (amendment #1, PO, 2026-11-20):
  created by the PO; for each run the PO starts the downloader and types the key at a hidden
  prompt; never given to Claude or the executor, never stored in a file.
- Device family: **infusion pumps**, FDA product code `FRN`.
- Real manufacturer and brand names are **kept**, also in later versioned eval data.
- Patient data: only problems and outcomes are kept; age, sex, weight, race and ethnicity are
  dropped.
- The downloader takes the query as arguments (product code, date range, limit), so a later
  family or window needs no code change; this loop runs only the one FRN query of *Outside git*,
  and every run needs the PO's OK in chat.

## Mapping contract (version 1)
This table and *Change* steps 2–4 are the contract. The triage spec and its eval dataset reuse it
unchanged. Any change after this spec is merged (a field or value added, dropped or mapped
differently) raises `MAPPING_VERSION`, is a PO decision and reruns every eval built on the
mapping. Before the merge, the contract changes only by an approved amendment of this spec
(amendment #2: one report-source spelling), with no version change: no mapped record is stored
(the snapshot keeps the raw answer and is mapped at each load) and no eval exists yet.

`QualityEvent` (`DOMAIN_MODEL.md` §2) ↔ `MaudeEvent`: `id` = `event_id`; `source` = `source`;
`received_at` = `received_at`; `product` = `devices[]`; `lot/serial` = `devices[].lot_number`;
`description` (untrusted text) = `narratives[]` with `text_type == "event_description"`;
`attachments`: none (MAUDE has none).

| openFDA field (path) | `MaudeEvent` field | Rule |
|---|---|---|
| — | `event_id` | `"MAUDE-" + mdr_report_key` |
| — | `source` | always `"maude_report"` (`SOURCE`) |
| — | `mapping_version` | always `"1"` (`MAPPING_VERSION`) |
| `mdr_report_key` | `mdr_report_key` | required; 1–20 ASCII digits, no spaces |
| `report_number` | `report_number` | optional text |
| `date_received` | `received_at` | required; `YYYYMMDD` → `date` |
| `date_of_event` | `date_of_event` | optional; `YYYYMMDD` → `date` |
| `event_type` | `event_type` | required; Death → `death`, Injury → `injury`, Malfunction → `malfunction`, Other → `other`, "No answer provided" → `no_answer`; exact spelling |
| `report_source_code` | `report_source` | optional; Manufacturer report → `manufacturer`, Voluntary report → `voluntary`, User facility report → `user_facility`, User Facility report → `user_facility` (amendment #2), Distributor report → `distributor`; exact spelling |
| `adverse_event_flag` | `adverse_event_flag` | optional; `Y` → `True`, `N` → `False` |
| `product_problem_flag` | `product_problem_flag` | optional; as above |
| `product_problems[]` | `product_problems` | text list, verbatim, first occurrence kept |
| `patient[].patient_problems[]` | `patient_problems` | union over patients, in order, first occurrence kept |
| `patient[].sequence_number_outcome[]` | `patient_outcomes` | union over patients, as above |
| `remedial_action[]` | `remedial_actions` | text list, as `product_problems` |
| `device[]` | `devices` | one `MaudeDevice` per element, in order |
| `device[].brand_name` | `MaudeDevice.brand_name` | optional text (real name kept) |
| `device[].generic_name` | `MaudeDevice.generic_name` | optional text |
| `device[].device_report_product_code` | `MaudeDevice.product_code` | optional text |
| `device[].model_number` | `MaudeDevice.model_number` | optional text |
| `device[].catalog_number` | `MaudeDevice.catalog_number` | optional text |
| `device[].lot_number` | `MaudeDevice.lot_number` | optional text |
| `device[].udi_di` | `MaudeDevice.udi_di` | optional text |
| `device[].manufacturer_d_name` | `MaudeDevice.manufacturer_name` | optional text (real name kept) |
| `device[].device_operator` | `MaudeDevice.device_operator` | optional text |
| `device[].openfda.device_class` | `MaudeDevice.device_class` | optional text |
| `device[].openfda.device_name` | `MaudeDevice.device_name` | optional text |
| `mdr_text[]` | `narratives` | one `MaudeNarrative(text_type, text)` per element whose text is not empty, in order; "Description of Event or Problem" → `event_description`, "Manufacturer Evaluation Summary" → `manufacturer_evaluation`, "Additional Manufacturer Narrative" → `additional_manufacturer_narrative`; text verbatim |
| (all kept text) | `redaction_markers` | sorted list of `"(b)(4)"` / `"(b)(6)"` found, case-insensitive, in any kept string value |

**Dropped** (never copied into a `MaudeEvent`, never influencing it): every other field. Named here because
they hold personal or contact data: `patient[].patient_age`, `patient_sex`, `patient_weight`,
`patient_ethnicity`, `patient_race`, `sequence_number_treatment`, `patient_sequence_number`,
`date_received`; all `manufacturer_contact_*`, `manufacturer_g1_*`, `manufacturer_*` address
fields and the top-level `manufacturer_name` (the reporting site; the device's
`manufacturer_d_name` is kept); all `distributor_*`; `device[].manufacturer_d_*` except
`manufacturer_d_name`; `reporter_occupation_code`, `health_professional`. Also dropped:
`udi_public`, `other_id_number`, the `openfda` fields `fei_number`, `registration_number`,
`regulation_number`, `medical_specialty_description`, every date other than the two kept, every
`*_key` other than `mdr_report_key`, and any field not named in the table (GMDN-like included).
The raw response stays in `data/maude/` (git-ignored) for re-mapping; nothing from it is
committed.

## Change
Names and signatures below are the public interface the key tests use; keep them exactly.

1. **`capa/maude.py`** (new; standard library only: `dataclasses`, `datetime`, `hashlib`, `json`,
   `pathlib`, `re`, `types`, `collections.abc`; no network, no process launch, so the existing
   import checks in `tests/product/test_guards.py` and `tests/product/test_no_real_api_in_tests.py`
   cover it unchanged):
   - Constants: `MAPPING_VERSION = "1"`, `SOURCE = "maude_report"`,
     `CREDIT_LINE = "Data provided by the U.S. Food and Drug Administration."`,
     `API_URL = "https://api.fda.gov/device/event.json"`, `DOWNLOADER_VERSION = "1"`.
   - `class MaudeMappingError(ValueError)` and `class SnapshotError(ValueError)`, each built with
     one `code: str`, kept as attribute `.code` and as the message.
   - Frozen dataclasses, fields in exactly this order:
     `MaudeDevice(brand_name, generic_name, product_code, model_number, catalog_number,
     lot_number, udi_di, manufacturer_name, device_operator, device_class, device_name)`, all
     `str | None`;
     `MaudeNarrative(text_type: str, text: str)`;
     `MaudeEvent(event_id: str, source: str, mapping_version: str, mdr_report_key: str,
     report_number: str | None, received_at: date, date_of_event: date | None, event_type: str,
     report_source: str | None, adverse_event_flag: bool | None,
     product_problem_flag: bool | None, product_problems: tuple[str, ...],
     patient_problems: tuple[str, ...], patient_outcomes: tuple[str, ...],
     remedial_actions: tuple[str, ...], devices: tuple[MaudeDevice, ...],
     narratives: tuple[MaudeNarrative, ...], redaction_markers: tuple[str, ...])`.
2. **`map_report(raw: object) -> MaudeEvent`** applies *Mapping contract*. It never changes `raw`;
   its result and its errors depend only on the fields the table names. "Empty" means `None`, a missing key, or a string
   with no non-whitespace character. Rules, each raising `MaudeMappingError(code)`:
   - `raw` not a `dict` → `bad_type`. A read field of the wrong JSON type → `bad_type`: a text
     field that is not a string (numbers and booleans included); a list field that is not a list
     or holds a non-string; `device`, `patient` or `mdr_text` not a list of objects; `openfda`
     present and not an object; `mdr_text[].text` present and not a string.
   - `mdr_report_key` empty → `missing_report_key`; not matching `^[0-9]{1,20}$` →
     `bad_report_key`.
   - `date_received` empty → `missing_date_received`; it or a non-empty `date_of_event` not
     exactly 8 digits forming a real calendar date → `bad_date`.
   - `event_type` empty → `missing_event_type`; not one of the five exact values →
     `unknown_event_type`.
   - `report_source_code` not empty and not one of the five exact spellings of *Mapping
     contract* → `unknown_report_source` (no case folding, no trimming; amendment #2).
   - A flag not empty and not exactly `Y` or `N` → `bad_flag`.
   - Any `mdr_text[]` element whose `text_type_code` is not one of the three exact values
     (missing included) → `unknown_text_type`, whatever its text.
   - No `event_description` narrative with non-empty text → `no_event_description`.
   - Optional text: empty → `None`, else the string verbatim (no trim, no case change). Lists:
     empty elements skipped, then the first occurrence of each value kept, order preserved.
     Narratives with empty text are skipped; kept text is verbatim.
   - `redaction_markers`: over every kept string value (report number, list values, device
     fields, narrative texts), lowercased, the markers `(b)(4)` and `(b)(6)` found as exact
     substrings, sorted, each once. Markers in dropped fields do not count.
3. **`event_to_dict(event: MaudeEvent) -> dict[str, object]`**: keys in `MaudeEvent` field
   order; dates as ISO `YYYY-MM-DD` strings; tuples as lists; each device as a dict in
   `MaudeDevice` field order; each narrative as `{"text_type": …, "text": …}`. The result is
   JSON-serialisable and is the form the triage spec puts into `AgentInput.data`.
4. **Query and snapshot (in `capa/maude.py`):**
   - `@dataclass(frozen=True) class MaudeQuery(product_code: str, received_from: date,
     received_to: date, limit: int)`.
   - `build_url(query: MaudeQuery) -> str` raises `ValueError` unless `product_code` matches
     `^[A-Z]{3}$`, both dates are `date` objects and not `datetime`, `received_from` ≤
     `received_to`, and `limit` is an `int` (not `bool`) in 1–1000. Returns exactly
     `f"{API_URL}?search=device.device_report_product_code:{code}+AND+date_received:[{from:%Y%m%d}+TO+{to:%Y%m%d}]&sort=date_received:asc&limit={limit}"`.
     No API key in the URL, ever (amendment #1: the key travels only in a header, step 5).
   - `@dataclass(frozen=True) class SnapshotImport(snapshot_id: str, provenance:
     Mapping[str, object], events: tuple[MaudeEvent, ...], rejected: tuple[tuple[str, str], ...])`;
     `provenance` is read-only, nested objects included.
   - `load_snapshot(directory: Path) -> SnapshotImport`, checks in this order, raising
     `SnapshotError(code)`:
     (a) `provenance.json` or `response.json` missing → `missing_file`;
     (b) `provenance.json` not UTF-8 JSON, not an object, keys not exactly `snapshot_id`,
     `source_url`, `query`, `downloaded_at`, `response_sha256`, `response_bytes`,
     `openfda_last_updated`, `results_total`, `results_returned`, `terms`, `license`, `credit`,
     `downloader_version`; `query` not an object with exactly `product_code`, `received_from`,
     `received_to` (ISO `YYYY-MM-DD` strings) and `limit`; `build_url` of that query raising or
     differing from `source_url`; `snapshot_id` ≠ the directory name; `credit` ≠ `CREDIT_LINE`;
     `downloader_version` ≠ `DOWNLOADER_VERSION`; `downloaded_at` not
     `YYYY-MM-DDTHH:MM:SSZ` forming a real time (amendment #3: exactly that pattern, every field
     zero-padded to its width; a date of the proleptic Gregorian calendar, years 0001–9999, leap
     years divisible by 4 except centuries not divisible by 400; hours 00–23, minutes and
     seconds 00–59, so no `24:00` and no leap second); `response_sha256` not 64 lowercase hex;
     `response_bytes`, `results_total`, `results_returned` not non-negative `int` (not `bool`);
     `openfda_last_updated`, `terms`, `license` not strings → `bad_provenance`;
     (c) size or sha256 of the `response.json` bytes ≠ provenance → `hash_mismatch`;
     (d) body not UTF-8 JSON, not an object, `results` not a list, its length ≠
     `results_returned`, `meta` not an object, `meta.last_updated` not a string or
     `meta.results.total` not an `int` → `bad_response`;
     (d2) `meta.last_updated` ≠ `openfda_last_updated`, `meta.results.total` ≠ `results_total`,
     or `meta.terms` / `meta.license` (each `""` when missing) ≠ `terms` / `license` →
     `meta_mismatch`;
     (e) each result is mapped with `map_report`; a refused one goes to `rejected` as
     `(ref, code)`, where `ref` is its `mdr_report_key` only when that is a string matching
     `^[0-9]{1,20}$`, else `#<0-based index>` (a malformed key, which could hold personal data,
     is never echoed); a mapped event whose `mdr_report_key` equals an earlier mapped event's
     goes to `rejected` as `(key, "duplicate_report_key")`; order = result order;
     (f) no mapped event → `no_events`.
   - `snapshot_record(snapshot: SnapshotImport, event: MaudeEvent) -> dict[str, object]`: raises
     `ValueError` unless `event` is one of `snapshot.events`; returns, keys in this order,
     `{"snapshot_id", "source_url", "response_sha256", "event": event_to_dict(event)}` (values
     from the provenance). This is the record the triage spec stores per eval case, so each case
     is traceable to its snapshot (DATA-1).
5. **`ingest/maude_download.py`** (new; outside `capa/`, the only module allowed to open a network
   connection, and among network modules it imports only `urllib.request` and `urllib.error`;
   `ingest/__init__.py` new and empty, with no network import):
   - `class DownloadError(Exception)` built with one `code: str` (attribute `.code`); it is not an
     `OSError`.
   - `class NoRedirect(urllib.request.HTTPRedirectHandler)` whose `redirect_request(...)` raises
     `DownloadError("redirect")`: no redirect is ever followed, to any host.
   - `API_KEY_ENV = "OPENFDA_API_KEY"` (amendment #1): the name of the environment variable
     that holds the openFDA API key. The key is read only from there, at each `default_fetch`
     call (never cached); `default_fetch` keeps exactly the parameters `url, timeout`; the key is
     never a parameter, a default, a constant or read from a file, and the downloader never
     writes it (output, errors, snapshot files). Tested: read per call, signature, missing /
     malformed refused before any connection, the exact header, never in the URL, the output, an
     error or the snapshot files. Checked by `/review` reading the code (criterion 13): read only
     through `os.environ.get(API_KEY_ENV)` in `default_fetch`, no write of it anywhere.
   - `default_fetch(url: str, timeout: float) -> bytes`, in this order, all before any
     connection and before `build_opener` is called: (1) raises `ValueError` unless `url` starts
     with `API_URL + "?"` and contains no `api_key`; (2) `key = os.environ.get(API_KEY_ENV)`:
     missing or `""` → `DownloadError("missing_api_key")`; not matching
     `^[A-Za-z0-9]{20,64}$` (ASCII, whole string; 20 and 64 accepted) →
     `DownloadError("bad_api_key")`; (2b) `url` contains the key's value, under any parameter
     name → `ValueError`; (3) builds
     `urllib.request.Request(url, headers={"User-Agent": "ai-capa-project-maude-download/1",
     "Authorization": "Basic " + base64.b64encode((key + ":").encode("ascii")).decode("ascii")},
     method="GET")` (modules `os` and `base64` imported for this; the key as basic-auth user
     name with an empty password, as the openFDA authentication page documents; no other header,
     no body; the URL never carries the key), calls `urllib.request.build_opener(NoRedirect)`
     at each call (looked up on the module, so tests can replace it) and returns
     `opener.open(request, timeout=timeout).read()`; `urllib.error.HTTPError` →
     `DownloadError("http_error")`; any other `urllib.error.URLError` or `OSError` →
     `DownloadError("network_error")`; a `DownloadError` (redirect) passes through unchanged.
     No error code or message ever contains the key, the header, the URL or the server's error
     text: each `DownloadError`'s message is exactly its code, and each `ValueError` of steps (1)
     and (2b) has a fixed message.
   - `download_snapshot(query: MaudeQuery, out_dir: Path, *, fetch=default_fetch, now=<UTC
     clock>) -> Path`, in this order: (i) `build_url(query)` (its `ValueError` propagates);
     (ii) `now()` must be an aware datetime with UTC offset 0, else `ValueError`;
     (ii-b) `out_dir` and `DATA_ROOT` resolved (symlinks followed); unless `out_dir` is
     `DATA_ROOT` or inside it → `DownloadError("out_not_allowed")`, before anything is created
     or fetched (so no caller, CLI or not, can write a raw answer outside `data/maude/`);
     (iii) `snapshot_id = f"{product_code.lower()}-{now:%Y%m%dt%H%M%Sz}"`, target
     `out_dir / snapshot_id`; if it or `out_dir / f".tmp-{snapshot_id}"` exists →
     `FileExistsError`, before any fetch (amendment #4: "exists" = any directory entry there,
     a folder, a file or a symlink, a dangling symlink included, checked without following
     symlinks, e.g. `os.path.lexists`); (iv) `body = fetch(url, 60.0)` (exceptions propagate);
     (v) parse: body not UTF-8 JSON or not an object → `DownloadError("bad_response")`; key
     `error` present → `"api_error"`; `results` not a list, `meta` not an object,
     `meta.last_updated` not a string, or `meta.results.total` not an `int` → `"bad_response"`;
     `results` empty → `"no_results"`; (vi) create `out_dir` (parents too), write into
     `out_dir / f".tmp-{snapshot_id}"`: `response.json` (the body bytes, unchanged),
     `provenance.json` (the keys of step 4 (b); `terms` and `license` from `meta`, `""` when
     missing; bytes exactly `json.dumps(provenance, indent=2, sort_keys=True) + "\n"` in UTF-8)
     and `README.md` (credit line, source URL, download time, terms URL, and the sentence "MAUDE
     reports are passive, unverified reports: no event rates or causation can be derived from
     them."), then move it to the target with `Path.rename`; on any error after the temporary
     directory exists it is removed and the error re-raised; (vii) `load_snapshot(target)`; on
     `SnapshotError` remove the target and re-raise; (viii) return the target. On every failure
     nothing new is left in `out_dir`.
   - `DATA_ROOT = Path(__file__).resolve().parents[1] / "data" / "maude"` (module constant, read
     at each `download_snapshot` call, so tests can point it at a temporary folder).
   - `main(argv: list[str] | None = None, *, fetch=default_fetch, now=<UTC clock>) -> int`, run
     as `.venv/bin/python -m ingest.maude_download --product-code FRN --received-from 2025-01-01
     --received-to 2025-03-31 --limit 1000 [--out <dir>]` (all but `--out` required; dates ISO;
     argparse usage errors keep argparse's exit code 2). In this order: (a) `out` = `--out`, default
     `DATA_ROOT`; (b) `download_snapshot(query, out, fetch=fetch, now=now)` (its step (ii-b)
     refuses an `out` outside `DATA_ROOT` before any fetch); a `ValueError` prints `error: invalid_query`, a
     `FileExistsError` `error: snapshot_exists`, a `DownloadError` or `SnapshotError`
     `error: <code>`, each to stderr, and returns 1; (c) on success print to stdout exactly these
     lines and return 0: `snapshot: <path>`, `results: <results_returned> of <results_total>`,
     `events: <number mapped>`, then one `rejected <ref>: <code>` per rejection in order, then
     `rejected total: <n>`. (The `out_not_allowed` error prints as `error: out_not_allowed`.)

## Critique dispositions
Rule and requirement critique (`DOMAIN_MODEL.md`): all 6 accepted and applied before this spec:
DATA-1 scoped to openFDA downloads; DATA-2 scoped to product records and versioned files (the raw
answer stays in git-ignored `data/`), "GMDN content" narrowed to GMDN-designated and unnamed
fields; the "free of personal data" claim narrowed to structured fields; DATA-3 scoped to the
mapping (agent side → triage); `(b)(4)` / `(b)(6)` described as evidence of single redactions;
new DATA-4 (`gap`) for human review of free text before versioning.

Spec critique, 12 findings:
1. Partly: the downloader stays generic in its arguments; the FRN-only decision is the one run of
   *Outside git*, each run with the PO's OK (*Scope decisions*). Restricting `build_url` to FRN
   would only force a code change for the next family.
2. Partly: `$KT` is now an explicit shell assignment. `/review`'s own mutations stay its choice
   (`HARNESS.md` → *Spec loop* step 3), but its report lists them.
3. Accepted: `main` prints every rejection and the total; tested.
4. Accepted: step 4 (d2) compares provenance with `meta`; four tamper cases keep size and hash
   consistent.
5. Accepted: nested provenance read-only; tested on `query`.
6. Partly: "never read" became "never copied, never influencing, whatever value or type" (spying
   on every dict access would fix the implementation, not the rule); the odd-type test now covers
   the dropped top-level lists and `openfda` fields.
7. Accepted: `NoRedirect`, a fake-opener test of URL, method, timeout and the single header, and
   an AST check of `ingest/`.
8. Accepted: `main` writes only under `DATA_ROOT` (resolved, symlinks followed); outside, `..`,
   symlink and parent cases tested.
9. Partly: `snapshot_record` ties each event to its snapshot (accepted); no separate
   `description` field: the mapping table already names `narratives` (`event_description`) as
   `QualityEvent.description`, and duplicating the text would send it twice to the agent.
10. Accepted: DATA-4 handover in *Out of scope*, and in the open-work list → *Triage agent spec*.
11. Accepted: tests for the exact `provenance.json` bytes, the README sentence, `main`, and the
   write-failure cleanup (M13 now caught by a test).
12. Accepted: SOP §13.6 handover to the triage spec (prompt framing, injection cases in the eval).

Rule and requirement critique, pass 2 (4 new, all accepted): DATA-1 … DATA-3 scoped to the MAUDE
download only (their status stays `designed`); DATA-3 limited to free text and identifiers,
controlled values going through the value tables; DATA-4 now requires a recorded `clear`, or
drop / redact and re-review, and a writer that refuses records without `clear`.

Spec critique, pass 2: findings 1, 3–12 of pass 1 confirmed fixed; on 2, see 18 below. New:
13. Accepted: the `DATA_ROOT` check moved into `download_snapshot` (step (ii-b)), so no caller
   can write a raw answer outside `data/maude/`; tests point `DATA_ROOT` at a temporary folder.
14. Accepted: a rejection reference echoes `mdr_report_key` only when it is all digits; tested
   with an e-mail address as key.
15. Accepted: unknown fields in `patient[]` and `mdr_text[]` added to the dropped-field tests.
16. Accepted: blank `date_received`, non-text `report_source_code`, blank flags, non-text and
   unknown `text_type_code` with empty text added.
17. Rejected: a race between two downloads in the same second. Downloads are single manual runs
   with the PO's OK, never concurrent; a rename onto a non-empty directory fails on POSIX, so
   only an empty directory planted in that window could be replaced, and nothing in it is lost.
18. Partly: row 9 names the file per mutation and builds the clone's `.venv`; `/review`'s own
   mutations are declared discretionary evidence; rows 1, 10, 11 are labelled process checks;
   row 14 is a smoke check only. Row 1 stays: the template makes it mandatory.
19. Partly: *Out of scope* (4) says the triage spec selects the description from
   `event_to_dict` output, a read and not a second mapping; no new field (pass 1, finding 9).

Amendment #1 critique (read-only Codex, pass 1, 12 findings; report
`logs/critique/sc-maude-download-a1.md`, git-ignored): 10 accepted, 2 partly.
1. Accepted: the key is read again at each call (test with a second key, then none; M39).
2. Accepted: `default_fetch` signature fixed to `url, timeout` (test; M40); criterion 13 names the
   static checks.
3. Accepted: the server's error text never echoed, stderr exactly `error: http_error` (M38).
4. Partly: "never written anywhere" narrowed to what the downloader writes (output, errors,
   snapshot files), which is tested; any other write is a `/review` code read (criterion 13).
   An interceptor on every file write would test the implementation, not the rule.
5. Accepted: `main` with a malformed key prints exactly `error: bad_api_key`, nothing else.
6. Accepted: step 5 says which parts are tested and which are a code read; the hidden prompt is
   an operational control in *Outside git*.
7. Accepted: the exact `base64` expression and the `os` / `base64` imports.
8. Accepted: the first limits bullet is marked superseded.
9. Accepted: "no manual download" reworded (no browser download; the PO starts the downloader).
10. Accepted: the Terminal command has the literal flags and keeps the exit code across `unset`.
11. Partly: wording fixed (the key lives in that shell and the one process it starts, until
   `unset`). Kept: the tab is in the app, because the prompt does not echo and Claude reads the
   tab only after `exit:`; the PO is not a developer and a separate terminal adds steps, not
   protection.
12. Accepted: the amendment is marked DRAFT until the PO's OK.

Pass 2 (report `logs/critique/sc-maude-download-a1-p2.md`): findings 1–3, 5–9 and 12 confirmed
fixed; 4 and 11 partly, as decided above; 10 partly, now fixed (the command runs in a subshell
that ends with the downloader's exit code). New, all accepted: (13) keys of exactly 20 and 64
characters accepted, 19 refused (M41: `{21,63}`); (14) a URL with `api_key` refused first, with
or without the key set, and a URL carrying the key under any name refused (step (2b); M42:
key read and opener built before the URL check; M43: only `api_key` checked); (15) transport
errors' message is exactly their code, and URL errors name neither the URL nor the key (M44: the
server text appended to `network_error`).

Amendment #2 critique (read-only Codex, one pass, 4 findings; report
`logs/critique/sc-maude-download-a2.md`, git-ignored): 3 accepted, 1 partly.
1. Accepted: criterion 12 split into the recorded download (12a) and a final load (12b) that
   prints the exact snapshot id, sha256, size, counts and an empty rejection list, plus a README
   check.
2. Accepted: right-padded and title-case spellings refused (M48: `rstrip` only).
3. Accepted: the kept snapshot is identified by id, sha256 and size in 12b.
4. Partly: kept `MAPPING_VERSION = "1"` and reworded *Mapping contract* so the version rule binds
   from the merge; `DOMAIN_MODEL.md` §7 ("a later change is a PO decision with an eval rerun")
   holds as is: this is the PO's decision and no eval exists. Rejected: raising the version to
   `"2"` for a contract that has never produced a stored record or an eval. The PO approved
   keeping version 1 with the amendment (2026-11-20).

Amendment #3 critique (read-only Codex, two passes; reports
`logs/critique/sc-maude-download-a3{,-p2}.md`, git-ignored). Pass 1, 4 findings: 3 accepted,
1 partly.
1. Partly: added refusals for 31 April, 29 February 1900, month 00, day 00, year 0000 and one-digit
   hour and second (the last two catch M50, which the first draft missed), and a test that real
   leap days (2024-02-29, 2000-02-29, the second at 23:59:59) load (M51, M52). Not added:
   fractional seconds, spaces and other offsets, already refused by the format check that
   `time_not_utc` and the one-digit cases guard, and more valid times, since the base fixture
   already loads at 10:15:00.
2. Accepted: *Change* step 4 (b) now spells out "a real time" (calendar, years, leap rule,
   ranges, no `24:00`, no leap second).
3. Accepted: the amendment line says the PO chose an amendment, and that this text is not
   approved or applied before the PO's OK.
4. Accepted: this entry.
Pass 2: findings 2–4 confirmed fixed, 1 partly (one-digit month, day, minute and year, spaces,
fractions and offsets still not each tested: rejected as above, one format check guards them
all). New: (5) accepted: the first and the last allowed second (`0001-01-01T00:00:00Z`,
`9999-12-31T23:59:59Z`) must load (M53: years before 1900 refused); (6) rejected: "row 1 cannot
compare with BASE": the *Acceptance criteria* intro already says row 1's count is read from
`scripts/check`'s output on HEAD against BASE's (two runs), and row 1 is not touched by this
amendment.

Amendment #4 critique (read-only Codex, pass 1, 5 findings; report
`logs/critique/sc-maude-download-a4.md`, git-ignored): 3 accepted, 1 partly, 1 rejected.
1. Rejected: "the counts are 13 too high (77 in `test_maude_snapshot.py`, 234 in all)". The count
   was made by reading the files; `pytest --collect-only` collects the stated numbers (90 and 247
   in that draft), and `/review` of `9b94bf1` ran 84 and 224, as the spec says.
2. Accepted: booleans refused for the three counts (M58) and `0` accepted, each then refused only
   by its later check (`hash_mismatch`, `bad_response`, `meta_mismatch`; M59).
3. Accepted: both markers in every kept string field, plus a later list value, patient, device,
   additional-manufacturer narrative and event description (M60: first value only).
4. Partly: added a symlink out of `DATA_ROOT` passed to `download_snapshot` directly (M61; before,
   only through `main`) and a leftover `.tmp-<id>` that is a file. Not added: other prefix names
   (one prefix rule, two cases guard it); a dangling symlink as `.tmp-<id>` (`Path.exists` treats
   it as absent; the later `mkdir` still fails and nothing is deleted, so no data is lost); more
   orderings (the order of step 5 is already tested where it can be observed: query, clock and
   `out_dir` refused before any fetch).
5. Accepted: `repr(event)` replaced by `event_to_dict` output, the public form of *Change* step 3.
   Also accepted (consistency note): the amendment line is worded as what the key tests cover
   once approved and copied.
Pass 2 (report `logs/critique/sc-maude-download-a4-p2.md`): finding 1's rejection confirmed
(counts right); 5 confirmed fixed; 2, 3 and 4 partly fixed, now accepted in full:
(2) `False`, floats equal to the true count, and text for all three counts refused (M64);
(3) a second device with each of its 11 fields, a second narrative of each type, and all four
spellings `(B)(4)`, `(b)(4)`, `(B)(6)`, `(b)(6)` in every place (M65); (4) pass 1's reason for a
dangling `.tmp-<id>` was wrong: the rule says "before any fetch", and the code at `9b94bf1`
fetches first. Step 5 (iii) now says what "exists" means; a dangling symlink at `.tmp-<id>` and at
the target are refused (M62), so the executor changes one check. New, accepted: (5) a nested
folder inside `DATA_ROOT` is accepted (M63).
Pass 3 (report `logs/critique/sc-maude-download-a4-p3.md`): pass-2 findings 2–5 confirmed fixed;
the step 5 (iii) wording confirmed unambiguous and consistent with the cleanup of step (vi) and
with HARNESS step 4 (the amendment commit holds only the spec and key tests; the executor makes
the code change in `ingest/maude_download.py`, already in *Files to change*). New, accepted:
(6) a regular file at the target is refused before any fetch too (M66).

## Agent card
none. No agent is built; the triage spec uses `event_to_dict` output as agent input.

## Key tests
Six files (394 cases; 180 before amendment #1, which added 21 to `test_maude_download.py`; amendment #2 added 1 to `test_maude_mapping_contract.py` and 5 to `test_maude_invalid_reports.py`; amendment #3 added 17 to `test_maude_snapshot.py`; amendment #4 added 26 to `test_maude_snapshot.py` and 144 to `test_maude_untrusted_text.py`). Each guards one data rule; the mapping contract file is the golden record
of mapping version 1. Six, not five, because the critique asked for the downloader's own
boundary (network, redirects, write location, CLI) to be tested apart from the snapshot rules.

| File | Target in tests/ | Rule it guards (req. IDs) | Criterion # | sha256 |
|------|------------------|---------------------------|-------------|--------|
| `specs/maude-download/key_tests/test_maude_mapping_contract.py` | `tests/product/test_maude_mapping_contract.py` | Mapping v1 field by field: names, order, value maps, empty handling, union and de-duplication, a golden full report (DATA-2) | 3 | `7e6d174775bff7c3922e3a9bf7368c4c73a21f52c7a3cf6d06af86e153a009dc` |
| `specs/maude-download/key_tests/test_maude_drops_personal_data.py` | `tests/product/test_maude_drops_personal_data.py` | Every documented non-contract field and unknown / GMDN-like fields are dropped and never influence the event, whatever their type; real names kept (DATA-2) | 4 | `d12c6e03271b8ca1f913440c42320b0758fbae5044abb75e67f010bf5ce29621` |
| `specs/maude-download/key_tests/test_maude_invalid_reports.py` | `tests/product/test_maude_invalid_reports.py` | A report outside the contract is refused with its code, never guessed (DATA-2) | 5 | `a3bda94e6afcb6eae89f0b3f3eb2043d5d8381b41fc7ce37a655a750992e733e` |
| `specs/maude-download/key_tests/test_maude_untrusted_text.py` | `tests/product/test_maude_untrusted_text.py` | Text verbatim, drives no other field; redaction markers only from kept fields (DATA-3) | 6 | `4b09e6a0b6aef4e00d252f553afaead8186902c1fa5bea1e066b51633abd29da` |
| `specs/maude-download/key_tests/test_maude_snapshot.py` | `tests/product/test_maude_snapshot.py` | Fixed query URL; provenance written byte for byte and checked against bytes and `meta`; deep read-only provenance; tampering refused; no overwrite; failures leave nothing; event ↔ snapshot record; fetch refuses other URLs offline (DATA-1, DATA-2) | 7 | `a885b567649eb696c229fdb4c7cfa194988bee9cafe4cc1744a090bec798a4de` |
| `specs/maude-download/key_tests/test_maude_download.py` | `tests/product/test_maude_download.py` | One plain GET through a no-redirect opener; transport errors as codes; write failure leaves nothing; CLI writes only under `DATA_ROOT`, prints every rejection, reports failures; only the downloader may import network modules in `ingest/`; the key (amendment #1) read only from `OPENFDA_API_KEY`, refused before any connection when missing or malformed, sent only in the `Authorization` header, never in the URL, the output, an error or a stored file (DATA-1, DATA-2; harness) | 8 | `3f4542b2e757f906ef3b442ed3ae23d8a38537e95a82226a6bf5918abe836790` |

Checked by Claude before the PO's approval, against a throw-away reference implementation in a
temporary directory (never committed): all 180 cases pass, and each of the 30 planted mutations
below fails at least one key test. Amendment #1 was checked the same way: the branch code plus the
key handling of step 5 passes all 201 cases; the branch code before it fails to import
`API_KEY_ENV`; each of M31–M44 fails at least one test in `test_maude_download.py`. Amendment #2
likewise: the branch code at `c22881b` plus the new spelling passes all 207 cases, without it
fails one; each of M45–M48 fails at least one key test; the real snapshot then maps 1000 of 1000.
Amendment #3 likewise: the branch code at `d74a4c7` plus the amended key test passes all 224
cases (84 in `test_maude_snapshot.py`); each of M49–M53 fails at least one of the 17 new cases
(M49: 11, M50: 2, M51: 1, M52: 2, M53: 1).
Amendment #4 likewise, with the two amended key tests (394 cases: 110 in `test_maude_snapshot.py`,
154 in `test_maude_untrusted_text.py`, counted by `pytest --collect-only`): the branch code at
`9b94bf1` passes all but the two dangling-symlink cases; with step 5 (iii) checked by
`os.path.lexists` (a one-line reference change, never committed) it passes all 394, and the whole
suite 929; then each of M54–M66 fails at least one of the 170 new cases (M54: 2, M55: 4, M56: 3,
M57: 3, M58: 6, M59: 3, M60: 4, M61: 1, M62: 2, M63: 1, M64: 3, M65: 40, M66: 1). M54–M57 passed every key
test at `9b94bf1`.

Mutations for criterion 9 (each applied alone): M1 a patient demographic reaches the event;
M2 narrative text trimmed; M3 sha256 not checked; M4 unknown `event_type` mapped to `other`;
M5 existing snapshot overwritten; M6 credit line not checked; M7 redaction markers taken from
narratives only; M8 `http://` accepted by `default_fetch`; M9 `api_key` accepted; M10 duplicate
report keys kept; M11 refused reports not listed; M12 a snapshot with no mappable event kept;
M13 temporary directory left after a write error; M14 list values not de-duplicated; M15 ISO dates
(`2025-01-17`) accepted; M16 `source_url` not compared with the query; M17 a manufacturer contact
name copied into `manufacturer_name`; M18 a non-UTC clock accepted; M19 a report without an event
description accepted; M20 `Yes` / `y` accepted as flags; M21 provenance not compared with `meta`;
M22 nested provenance left writable; M23 the default redirect handler used; M24 an `out_dir` outside
`DATA_ROOT` accepted by `download_snapshot`; M25 rejections not printed; M26 `snapshot_record` accepts an event from
another snapshot; M27 an extra identifying header sent; M28 the MAUDE limits sentence missing from
the README; M29 a malformed `mdr_report_key` (e.g. an e-mail address) echoed as a rejection
reference; M30 an unknown `patient[]` field influencing the event.
Amendment #1, in `ingest/maude_download.py`: M31 the key sent in the URL; M32 a missing key not
refused; M33 the key format checked as a prefix only (CR / LF accepted); M34 the key printed;
M35 a `Bearer` scheme instead of `Basic`; M36 the key encoded without the `:`; M37 the opener built
before the key check; M38 the server's error text echoed in the error code; M39 the first valid
key cached and reused; M40 an extra `key=None` parameter on `default_fetch`; M41 key lengths
`{21,63}`; M42 the key read and the opener built before the URL check; M43 the key's value in the
URL not checked; M44 the transport error text appended to `network_error`.
Amendment #2, in `capa/maude.py`: M45 "User Facility report" refused; M46 report sources matched
ignoring case; M47 report sources trimmed before matching; M48 report sources right-trimmed only
(`rstrip`) before matching.
Amendment #3, in `capa/maude.py`: M49 the real-time check of `downloaded_at` removed; only the
`YYYY-MM-DDTHH:MM:SSZ` format check kept; M50 the format check removed; only the
`datetime.strptime` check kept (it accepts one-digit fields); M51 the real-time check replaced by
a hand-written one that treats every year divisible by 4 as a leap year; M52 every 29 February
refused; M53 years before 1900 refused.
Amendment #4: M54 (`ingest/maude_download.py`) `out_dir` checked against `DATA_ROOT` as a text
prefix (`str(out).startswith(str(root))`), so `data/maude-other/` is accepted; M55
(`capa/maude.py`) `report_number` left out of the redaction-marker scan; M56 (`capa/maude.py`)
the non-negative check of the three counts moved to `< -1`; M57 (`ingest/maude_download.py`)
only the target folder checked before the fetch, not `.tmp-<id>`; M58 (`capa/maude.py`) booleans
accepted as counts; M59 (`capa/maude.py`) a count of `0` refused; M60 (`capa/maude.py`) only the
first `product_problems` value scanned for markers; M61 (`ingest/maude_download.py`) `out_dir`
made absolute with `os.path.abspath` instead of resolved, so a symlink out of `DATA_ROOT` passes;
M62 (`ingest/maude_download.py`) step 5 (iii) checked with `Path.exists`, so a dangling symlink is
not refused (the code at `9b94bf1`); M63 (`ingest/maude_download.py`) only `DATA_ROOT` and its
direct children allowed; M64 (`capa/maude.py`) a float accepted as a count; M65 (`capa/maude.py`)
in devices after the first, only `brand_name` scanned for markers; M66 (`ingest/maude_download.py`)
the target refused only when it is a folder or a symlink, so a regular file there is fetched over.

## Files to read
- `DOMAIN_MODEL.md` §2 (`QualityEvent`), §7, §10.6
- `sop/SOP-CAPA-001.md` §13.6
- `capa/model.py`, `capa/agent_runner.py` (`AgentInput`), `capa/signatures.py` (`canonical_json`)
- `tests/conftest.py`, `tests/product/test_guards.py`, `tests/product/test_no_real_api_in_tests.py`
- `specs/maude-download/key_tests/` (all six files)

## Files to change
- `capa/maude.py` (new)
- `ingest/__init__.py` (new, empty)
- `ingest/maude_download.py` (new)
- `tests/product/test_maude_mapping_contract.py` (new, key test copy)
- `tests/product/test_maude_drops_personal_data.py` (new, key test copy)
- `tests/product/test_maude_invalid_reports.py` (new, key test copy)
- `tests/product/test_maude_untrusted_text.py` (new, key test copy)
- `tests/product/test_maude_snapshot.py` (new, key test copy)
- `tests/product/test_maude_download.py` (new, key test copy)

## Outside git
- One MAUDE snapshot in the main checkout's `data/maude/` (git-ignored), from the query
  `--product-code FRN --received-from 2025-01-01 --received-to 2025-03-31 --limit 1000` · the PO
  runs it, with the PO's OK in chat for that exact command (free, one request to `api.fda.gov`);
  amendment #1: Claude prepares a temporary clone of the branch HEAD with its own `.venv` and
  puts this one command line into a Terminal tab of the app, from the clone's root, for the PO
  to run (zsh):
  `( read -rs "OPENFDA_API_KEY?openFDA key: " && export OPENFDA_API_KEY && echo && .venv/bin/python -m ingest.maude_download --product-code FRN --received-from 2025-01-01 --received-to 2025-03-31 --limit 1000; rc=$?; unset OPENFDA_API_KEY; echo "exit: $rc"; exit $rc )`.
  The PO pastes the key at the hidden prompt: it is not echoed, not in the shell history, and
  lives only in that subshell and the one downloader process it starts, both gone when the
  subshell exits with the downloader's exit code; it is never
  typed into the chat, a file or the command line. Claude reads the tab only after `exit:` is
  printed, and the printed result never contains the key (criterion 8). Operational control,
  not a test: Claude never asks for the key, never reads `.env` or the shell environment, and
  the PO revokes the key on the openFDA site if it is ever shown · before `/review`
  (criterion 12): run without `--out`
  (it writes into the clone's own `data/maude/`), then Claude moves the snapshot folder unchanged
  into the main checkout's `data/maude/` · undo: delete that snapshot folder; the key can be
  revoked or replaced on the openFDA site.

## Acceptance criteria
Set once per clone, from its root: `KT="tests/product/test_maude_mapping_contract.py
tests/product/test_maude_drops_personal_data.py tests/product/test_maude_invalid_reports.py
tests/product/test_maude_untrusted_text.py tests/product/test_maude_snapshot.py
tests/product/test_maude_download.py"` (one line; `$KT` below is used unquoted). Every pytest
command adds `-p no:cacheprovider`. Rows 1, 10 and 11 are process checks (no regression, copy integrity, scope); row 1's count is
read from `scripts/check`'s output on HEAD against BASE's.

| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE; the HEAD suite = the BASE tests plus the 394 key-test cases | harness | PASS |
| 2 | `.venv/bin/python -m pytest $KT -q -p no:cacheprovider` | 394 passed | DATA-1, DATA-2, DATA-3 | FAIL (files missing) |
| 3 | `.venv/bin/python -m pytest tests/product/test_maude_mapping_contract.py -q -p no:cacheprovider` | 23 passed | DATA-2 | FAIL (file missing) |
| 4 | `.venv/bin/python -m pytest tests/product/test_maude_drops_personal_data.py -q -p no:cacheprovider` | 4 passed | DATA-2 | FAIL (file missing) |
| 5 | `.venv/bin/python -m pytest tests/product/test_maude_invalid_reports.py -q -p no:cacheprovider` | 56 passed | DATA-2 | FAIL (file missing) |
| 6 | `.venv/bin/python -m pytest tests/product/test_maude_untrusted_text.py -q -p no:cacheprovider` | 154 passed | DATA-3 | FAIL (file missing) |
| 7 | `.venv/bin/python -m pytest tests/product/test_maude_snapshot.py -q -p no:cacheprovider` | 110 passed | DATA-1, DATA-2 | FAIL (file missing) |
| 8 | `.venv/bin/python -m pytest tests/product/test_maude_download.py -q -p no:cacheprovider` | 47 passed | DATA-1, DATA-2 | FAIL (file missing) |
| 9 | in a fresh clone of HEAD with its own `.venv` (`UV_CACHE_DIR="$TMPDIR/uv-cache" uv sync --locked`): first `$KT` must pass unmutated; then for each of M1–M66, and each of `/review`'s own mutations (at least 3, its choice, listed in its report: discretionary extra evidence, not a fixed list), separately on a fresh copy of the one file the mutation changes (`capa/maude.py` or `ingest/maude_download.py`): apply it, run `.venv/bin/python -m pytest $KT -q -p no:cacheprovider` | exit code 1 for every mutation; `/review` notes the failing test ids and reports PASS / FAIL per mutation | DATA-1, DATA-2, DATA-3 | FAIL (files missing) |
| 10 | `shasum -a 256` of each key-test target | equals the sha256 in *Key tests*, row by row | harness | FAIL (files missing) |
| 11 | `git diff --name-only $BASE` | exactly the files in *Files to change*; no existing file changed (`tests/conftest.py`, `pyproject.toml`, `uv.lock` and the import checks included) | harness | FAIL (empty) |
| 12 | (PO) The PO, with the PO's OK in chat, runs the *Outside git* command once in the Terminal tab Claude prepared, from a temporary clone of HEAD (its `DATA_ROOT` is the clone's `data/maude/`; Claude then moves the snapshot folder, unchanged, into the main checkout's `data/maude/`), then `.venv/bin/python -c "from pathlib import Path; from capa.maude import load_snapshot; s = load_snapshot(Path('<snapshot dir>')); print(len(s.events), s.rejected)"` from a checkout of the branch HEAD (`main` has no `capa/maude.py` before the merge), with `<snapshot dir>` the moved folder in the main checkout. Amendment #2 splits this row in two. **(12a) Download, done once, not repeated:** run by the PO at `c22881b` on 2026-11-20; recorded result: exit 0, `snapshot: …/frn-20261120t135132z`, `results: 1000 of 12898`, `events: 996`, four `rejected <key>: unknown_report_source` lines (21054366, 21054372, 21054414, 21065985), `rejected total: 4`; `provenance.json` has the exact URL of `build_url` and the README the credit line (both checked by Claude after the move). **(12b) Final load, at the final HEAD:** in a checkout of HEAD, `.venv/bin/python -c "from pathlib import Path; from capa.maude import load_snapshot; s = load_snapshot(Path('<main checkout>/data/maude/frn-20261120t135132z')); p = s.provenance; print(p['snapshot_id'], p['response_sha256'], p['response_bytes'], p['results_returned'], len(s.events), s.rejected)"`, and `grep -c 'Data provided by the U.S. Food and Drug Administration.' <snapshot dir>/README.md` | (12a) as recorded; more than 5 % rejected would have meant stop. (12b) prints exactly `frn-20261120t135132z 3e1aae1def5e4d1c9dc051fbbed2a33334d40dd382e7496e31abeaa9457f2155 7285308 1000 1000 ()` (the same snapshot, by id, sha256 and size; all 1000 reports mapped); the grep prints `1` | DATA-1, DATA-2 | n/a — needs the snapshot (12a: network and the PO's OK) |
| 13 | `/review` reads `capa/maude.py` and `ingest/maude_download.py` | `capa/maude.py` imports only the modules of *Change* step 1; no key value, credential or personal header anywhere in the code; the key read only through `os.environ.get(API_KEY_ENV)` inside `default_fetch` (no global, cache, default, extra parameter or file read), sent only as the `Authorization` header, and never written by any code path (amendment #1; the dynamic parts are in row 8); `map_report` copies no field outside *Mapping contract*; `main` checks `--out` before any fetch | DATA-1, DATA-2 | FAIL (files missing) |
| 14 | `.venv/bin/python -m ingest.maude_download --help` | exit 0; lists `--product-code`, `--received-from`, `--received-to`, `--limit`, `--out` (a smoke check that the module runs as a command; the behaviour is in row 8) | DATA-1 | FAIL (module missing) |

## PO acceptance
- [ ] Claude shows the PO three mapped events from the real snapshot (one `death` or `injury`
  if present, one `malfunction`, one with a redaction marker if present), each next to its raw
  report → the PO confirms the mapping keeps what triage needs and that no personal or contact
  data is in the mapped event.

## Out of scope
- The triage agent, its prompt, eval dataset and labels; synthetic similar-event history, open
  CAPAs and duplicates (triage spec).
- Wiring `MaudeEvent` into `StateMachine.receive_event` or the `QualityEventRecord` (triage spec).
- **Handover to the triage spec (from the critique):** (1) DATA-4: before an eval case is
  written to a versioned file, a human (the PO) reviews its kept text for personal data and
  records `clear` (or the case is dropped, or redacted and re-reviewed); writing the dataset is
  blocked without a `clear`, with a test;
  (2) SOP §13.6 at the agent: the prompt frames `narratives` as untrusted data, and the eval
  includes prompt-injection cases; (3) each eval case stores its `snapshot_record`, so it is
  traceable to the snapshot; (4) `QualityEvent.description` is `narratives` with
  `text_type == "event_description"`: the triage spec reads it from `event_to_dict` output by
  that selection, a read, not a second mapping, and changes no field.
- Storing the openFDA key in any file (`.env` included) or passing it on the command line.
- Bulk zip downloads, paging beyond one query (`skip`), scheduled or repeated
  downloads, other openFDA endpoints (recalls) and other device families.
- A repo `README.md` with the FDA credit line: comes when the repo is prepared for publishing
  (`CONTEXT.md` → *Environment*); the snapshot's own `README.md` carries it until then.
- Any change to the state machine, the audit trail, the agent entry point or the existing tests.
