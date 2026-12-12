# FDA warning letters download and the warning-letter extraction contract

Date: 2026-11-24 · Status: DONE (merged `0b8a69c`, 2026-11-24)
Critique: 2026-11-24, read-only Codex, covering this spec, its key tests and the
`DOMAIN_MODEL.md` changes. Pass 1: 8 findings (7 accepted, 1 partly). Pass 2: pass-1 findings confirmed fixed (5 and 8 partly,
as decided), 4 new findings on one point, all accepted. Report
`logs/critique/sc-warning-letters-download.md` (git-ignored); dispositions in *Critique
dispositions*.
Amendment #1 (2026-11-24, after the first real download): approved by the PO in chat
(*Amendments*). Amendment #2 (2026-11-24, the read-only Codex critique of #1, report
`logs/critique/sc-warning-letters-download-a1.md`, 5 findings, all accepted): approved by
the PO in chat.

## Problem
The review agent ("mock FDA inspector", the open-work list) needs real FDA findings about deficient
CAPA systems to build its eval: synthetic deficient CAPA files with expected gaps. No warning
letter has entered the project yet. Without a fixed download and extraction, each later spec
would read the letter pages its own way, personal data and the real firm's name could reach
versioned files, and an eval case could not be traced to the exact page it came from.

## Why now
- What this unblocks or solves now: the review agent, first of the PO's MVP order (the open-work list
  → *MVP order after Loop 10*); its eval dataset is built from this spec's snapshot and
  extraction, with no second extraction.
- What happens if it is not done: the review agent spec would have to design the download and the
  extraction itself, inside a spec that also brings a new agent, and its eval cases would rest on
  hand-copied text with no recorded source.

## Requirements
| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| DATA-5 | Letter list v1 (fixed format, pinned by sha256); snapshot with per-letter provenance (URL, UTC time, sha256 and size, "Content current as of"), list version and sha256, credit line; the import refuses missing, inconsistent or mismatched provenance, letters not on the list and a snapshot of another list; no overwrite; no redirect; the downloader opens only the list's exact URLs and writes only under `data/warning_letters/` | 2, 3, 6, 7, 8, 9, 12, 13, 14 |
| DATA-6 | Extraction version 1: only the list-selected CAPA items and the letter metadata survive; the firm's name and its listed aliases replaced by one placeholder; a letter that does not fit is refused with a code and listed, never guessed; raw pages git-ignored | 2, 3, 4, 6, 7, 9, 12, 13, 15 |
| DATA-7 | Item text verbatim except the placeholder; only the regulation references (fixed patterns, first paragraph) and the redaction markers derived; an item whose reference nearly fits a pattern, or has none, is refused | 2, 4, 5, 9, 13 |

`DATA-4` is **not** covered: this spec writes no versioned extracted text. The PO's personal-data
review of the extracted CAPA items, the reviewed-file format (fixed role, reason codes, sha256 of
the reviewed fields) and its loader belong to the spec that writes the review agent's eval
dataset (*Out of scope*). The letter list is versioned under the documented exception of
`DOMAIN_MODEL.md` §7.

## Requirement changes (`DOMAIN_MODEL.md` §10.6, in this spec's commit)
Reviewed by this spec's critique (`HARNESS.md` → *Rule and requirement critique*).
1. **DATA-6, kept items:** "Kept: the numbered violation items" → the items the PO-approved
   letter list selects for that letter (extraction version 1: the items citing CAPA); every
   other item is read only to check the letter's structure against the list, then dropped.
2. **DATA-6, aliases:** the placeholder replaces the company name as the heading gives it and
   every other form of it that the letter list names for that letter (its aliases), by the
   replacement rule of *Extraction contract*; any other trace of the firm (other spellings,
   product names) is left to the DATA-4 review.
3. **DATA-4, Covered by:** the warning-letter part moves from "warning-letter extraction" to the
   review agent's eval dataset spec (this spec writes no versioned extracted text).
4. **DATA-6, kept metadata** (critique pass 1): the page's "Content current as of" date is kept
   too (`ExtractedLetter.content_current_as_of`), next to the case number, issue date, issuing
   office and source URL.

## Scope decisions
PO, 2026-11-24, chat:
- **Warning letters only.** Form 483s are left for later (`DOMAIN_MODEL.md` §7 records why).
- **Fixed letter list**, versioned, approved by the PO with this spec; the downloader opens only
  the URLs on it; no crawl of the FDA listing.
- **About 20 letters, both bases:** former 21 CFR 820.100 (QSR) and ISO 13485 §8.5.2 (QMSR).
  Result: 18 letters (16 QSR, 2 QMSR); only two QMSR letters citing §8.5.2 were found.
- **No real company name** in extracted text or fields, in anything an agent reads, or in eval
  CAPA files. Documented exception: the letter list and each record's source URL and case number
  are versioned (the URL slug holds the firm's name).
- **Only the CAPA items** (those citing 21 CFR 820.100 or ISO 13485 §8.5.2) are extracted for
  later versioned use: 21 items, about 11,000 words, so about one hour of DATA-4 review. Every
  other item stays only in the raw page under `data/`.

Proposed by Claude in this spec, approved with it (PO, at approval):
- **FDA's assessment of the firm's response stays in the item.** The draft dropped paragraphs
  starting "The adequacy of your response". The re-fetch shows them interleaved between
  sub-findings (Olympus items 6–8: "a. … The adequacy … b. …"): cutting there would drop the
  rest of the finding. They are FDA text about the deficiency and its correction, useful to an
  inspector-like eval, and there is no fixed pattern for all their forms ("We reviewed your
  firm's response…", "The response dated … is not adequate"). They are about 2,900 of the
  11,068 words (paragraphs counted by their opening words, 2026-11-24), so about 15 more
  minutes of DATA-4 review.
- **Aliases = forms of the firm's own name.** Each list entry names the shorter forms of the
  heading name, its distinctive words when they are not ordinary English words ("Linemaster",
  not "Envoy" or "Pinnacle"), and every other form of the firm's name found in its CAPA items
  ("Philips Ultrasound", "EpiCare-Zenith", "ResetSmile"). Product brand names not built from
  the firm's name and other companies' names that occur in the CAPA items (found on
  2026-11-24: product brands in at least 9 of the 21 items, other firms' names in 1) are **not**
  aliases: the DATA-4 review handles them (`DOMAIN_MODEL.md` DATA-4: "anything else that
  identifies the real firm"). A case variant of a listed name inside a kept item refuses the
  letter (`firm_name_variant`), so a missed capitalisation cannot slip through.
- **One existing key-test copy changes.** `tests/product/test_maude_download.py` (a key test of
  `specs/2026-11-20-maude-download.md`, `Status: DONE`) refuses any network import in
  `ingest/` outside `ingest/maude_download.py`. This spec replaces that copy with
  `specs/warning-letters-download/key_tests/test_maude_download.py`: one line changed, so the
  check also allows `ingest/warning_letters_download.py`, with the same two `urllib` modules
  (the check now accepts more, so this spec names it, `HARNESS.md` → *Stop, never weaken
  silently*). The new key test `test_warning_letters_download.py` checks the same boundary for
  both downloaders. The MAUDE spec's own *Key tests* table keeps its historical sha256.

## Research (2026-11-24)
Sources read: the FDA warning-letter listing and its XLSX export, the FDA website policies, the
FDA Data Dashboard API pages (`DOMAIN_MODEL.md` §7), and the raw HTML of 22 candidate CDRH letter
pages, fetched with `curl` into a temporary directory (never committed). The 18 pages of the
list were fetched again the same day for this spec (all HTTP 200, `text/html; charset=UTF-8`,
no redirect, 44–118 KB) and kept only in a temporary directory: they hold personal data. A
throw-away reference implementation of *Change* (never committed) extracts all 18 letters with
the list below: 21 CAPA items, 11,068 words, none refused, 13 placeholders, no form of a listed
firm name left in any item (checked case-insensitively).

### Page structure (all 22 pages)
- URL: `https://www.fda.gov/inspections-compliance-enforcement-and-criminal-investigations/warning-letters/<slug>`,
  slug = `<firm-words>-<6-digit CMS number>-<MMDDYYYY issue date>`.
- Letter inside `<article id="main-content">`. Heading: `<h1 class="… content-title">` holding the
  firm name as text, then `<span>MARCS-CMS <number> — <time datetime="YYYY-MM-DDT00:00:00Z">`
  (the issue date).
- The letter body is the one `<div class="col-md-8">` (exact class) inside the article: its
  direct children are two metadata boxes (`div.inset-column`, `div.row inset-column`), `<hr>`
  rules and the letter as a flat run of `<p>`, `<ul>`, `<ol>`, `<table>` blocks (no container
  per item). All 21 CAPA items are direct-child `<p>` blocks of that div.
- Metadata: `<dl>` pairs `<dt>Delivery Method:</dt>`, `<dt>Product:</dt>`, `<dt>Recipient:</dt>`
  (with `field--name-field-recipient-name` / `-title` divs and a `<p class="address">`),
  `<dt>Issuing Office:</dt>`. Issuing office seen: "Center for Devices and Radiological Health",
  "Division of Medical Device and Radiological Health Operations Central" and
  `"OHT2: Office of Cardiovascular Devices, Office of Product Evaluation and Quality"` (with the
  quotes). Product seen: "Medical Devices" and "Medical Devices UDI".
- "Content current as of:" in `<li class="node-current-date …">` → `<time>MM/DD/YYYY</time>`,
  inside the article.
- Personal data appear in the recipient block, the salutation ("Dear Mr. …"), the
  response-address and contact paragraphs, the signature block and the "Cc:" line; none of
  "Mr. / Ms. / Mrs. / Dr. <name>" and no "@" in the 21 CAPA items. Two CAPA items cite journal
  articles by their authors' surnames (for the DATA-4 review). Redaction markers seen: `(b)(4)`
  (799 times, often inside `<strong>`), `(b)(6)` (20), `(b)(7)(C)` (5); `(b)(1)`, `(b)(2)`,
  `(b)(1)(i)` occur only as paragraphs of cited regulations.
- Items end before the next item or a bold section heading in all 21 CAPA items; after the last
  item of each letter come closing paragraphs (the stop phrases of *Extraction contract*) and
  the signature.

## Letter list v1
The list is the file `specs/warning-letters-download/letter-list-v1.toml` (sha256
`bdc064508b77adf67701a2ad356f8cd264d06d33d5f420249639bef0590de2ca`), approved by the PO with this
spec (proposed for the PO's approval until the spec's `Status` says `APPROVED`) and copied byte
for byte by the executor to `capa/warning_letter_list_v1.toml`. Summary
(URL prefix as above; *Kept* = position : printed number : references, as extracted):

| # | Issue date | CMS | Slug | Basis | Item sequence | Kept | Firm aliases (besides the heading name) |
|---|---|---|---|---|---|---|---|
| 1 | 2024-01-04 | 671249 | `fresenius-kabi-ag-671249-01042024` | QSR | 1,2,3,4,1,2 | 1 : 1 : 21 CFR 820.100(a) | Fresenius Kabi, Fresenius, Kabi |
| 2 | 2024-01-19 | 669904 | `exactech-inc-669904-01192024` | QSR | 1,2,3,4 | 1 : 1 : 21 CFR 820.100(a) | Exactech |
| 3 | 2024-03-15 | 678042 | `beckman-coulter-inc-678042-03152024` | QSR | 1,2,3,4 | 2 : 2 : 21 CFR 820.100(a) | Beckman Coulter, Beckman, Coulter |
| 4 | 2024-04-03 | 678281 | `bioptimal-international-678281-04032024` | QSR | 1,2,3,4,5,1,2 | 2 : 2 : 21 CFR 820.100(a) | Bioptimal |
| 5 | 2024-04-17 | 676367 | `pinnacle-labs-tennessee-llc-dba-pinnacle-biolabs-676367-04172024` | QSR | 1,2,3 | 2 : 2 : 21 CFR 820.100(a) | Pinnacle Labs of Tennessee, Pinnacle BioLabs, Pinnacle Labs, BioLabs |
| 6 | 2024-07-18 | 687033 | `jiangsu-caina-medical-co-ltd-687033-07182024` | QSR | 1,2 | 1 : 1 : 21 CFR 820.100(a) | Jiangsu Caina Medical, Jiangsu Caina, Caina |
| 7 | 2024-08-13 | 683606 | `optikem-international-inc-683606-08132024` | QSR | 1,2,3,4 | 4 : 4 : 21 CFR 820.100 | Optikem International, Optikem |
| 8 | 2024-09-10 | 692084 | `micro-x-ltd-692084-09102024` | QSR | 1,2,3,4,5 | 3 : 3 : 21 CFR 820.100(a) | Micro-X |
| 9 | 2024-12-09 | 697119 | `phillips-precision-inc-697119-12092024` | QSR | 1,…,8 | 4 : 4 : 21 CFR 820.100(a) | Phillips Precision, Phillips |
| 10 | 2025-03-21 | 702493 | `epicare-acquisitions-llc-702493-03212025` | QSR | 1,…,6 | 3 : 3 : 21 CFR 820.100(a) | EpiCare Acquisitions, EpiCare-Zenith, EpiCare |
| 11 | 2025-05-05 | 707156 | `sedecal-sa-707156-05052025` | QSR | 1,2,3,4 | 1 : 1 : 21 CFR 820.100(a) | Sedecal |
| 12 | 2025-06-09 | 704828 | `reset-technology-corporation-704828-06092025` | QSR | 1,…,9 | 6 : 6 : 21 CFR 820.100(a) | Reset Technology, ResetSmile |
| 13 | 2025-07-21 | 712573 | `onkos-surgical-inc-712573-07212025` | QSR | 1,…,5 | 2 : 2 : 21 CFR 820.100(a) | Onkos Surgical, Onkos |
| 14 | 2025-09-09 | 709948 | `royal-philips-709948-09092025` | QSR | 1,…,9 | 4 : 4 : 21 CFR 820.100(a); 5 : 5 : 21 CFR 820.100(a)(4) | Philips Ultrasound, Philips |
| 15 | 2025-11-11 | 718762 | `envoy-medical-inc-718762-11112025` | QSR | 1,2,3 | 2 : 2 : 21 CFR 820.100(a) | Envoy Medical |
| 16 | 2026-05-27 | 730215 | `linemaster-switch-corporation-730215-05272026` | QMSR | 1,…,5 | 3 : 3 : ISO 13485:2016 clause 8.5.2 | Linemaster Switch, Linemaster |
| 17 | 2026-07-24 | 732874 | `nipro-renal-solutions-usa-corporation-732874-07242026` | QMSR | 1,…,9 | 2 : 2 : ISO 13485:2016 clause 8.5.2 | Nipro Renal Solutions, Nipro |
| 18 | 2026-10-07 | 729208 | `olympus-medical-systems-corporation-729208-10072026` | QSR (inspection before 2026-02-02) | 1,…,12 | 6 : 6 : 21 CFR 820.100(a)(3); 7 : 7 : 21 CFR 820.100(a)(4); 8 : 8 : 21 CFR 820.100(a)(1) | Olympus Medical Systems, Olympus |

Excluded candidates (each fetched and parsed on 2026-11-24):
- `lemaitre-vascular-inc-713502-08112025`: item 5 cites "21 820…" (no "CFR"), a near miss
  (`unknown_reference`).
- `leltek-inc-710787-07172025`: its CAPA item cites "CFR 820.100(a)(1)" (no "21"), a near miss.
- `technological-medical-advancements-llc-712715-09262025`: no CAPA item in the "N. Failure to"
  form.
- `medline-industries-lp-677545-03182024`: item 1 is not in the "N. Failure to" form (sequence
  starts at 2).

Size: CAPA items per letter 64–2,943 words (Olympus: three items, 2,943); total 21 items,
11,068 words.

## Extraction contract (version 1)
This section and *Change* steps 2–4 are the contract. The review agent's dataset spec reuses it
unchanged. Any change after this spec is merged (a kept field, a pattern, a stop phrase, the
rendering or the alias rule) raises `EXTRACTION_VERSION`, is a PO decision and reruns every eval
built on the extraction. Before the merge it changes only by an approved amendment of this spec.

`ExtractedLetter` keeps: `source` (`"fda_warning_letter"`), `extraction_version`, `source_url`,
`cms`, `issue_date`, `issuing_office`, `content_current_as_of` and the kept `items`, each a
`LetterItem(position, number, references, text, redaction_markers)`. Nothing else of the page
reaches it: no recipient, salutation, contact, signature, cc, product or delivery field, no
non-CAPA item, no text outside the article. `source_url` and `cms` are traceability metadata
only (DATA-6): the later spec that builds agent input leaves them out.

1. **HTML reading.** The page bytes are decoded as UTF-8 (strict). They are parsed with the
   standard library's `html.parser.HTMLParser(convert_charrefs=True)` into a tree: a start tag
   opens a child element of the current one; void elements (`area base br col embed hr img
   input link meta param source track wbr`) and self-closing tags (`<x/>`) open none; an end tag
   closes the nearest open element of that name (and every element opened after it), and is
   ignored when no element of that name is open; text, with entities decoded, is a child of the
   current element; comments and declarations are ignored. Only the *article* is read: the
   elements `article` with `id="main-content"`; there must be exactly one. Inside it the
   *heading* is the one `h1` whose class list contains `content-title`, and the *body* the one
   `div` whose `class` attribute is exactly `col-md-8` (exactly one each).
2. **Text of an element:** its text children in order, where each child element that is not
   inline (inline: `a abbr b cite code em font i mark q s small span strong sub sup time u`) and
   each void element count as a space before and after; then every run of whitespace (Python
   `str.split()`, so non-breaking spaces too) becomes one space, with none at either end.
3. **Metadata.** Firm name = the text of the heading without its `span` children; CMS = every
   `MARCS-CMS (\d+)` in the heading's text (exactly one); issue date = the `datetime` of the
   heading's one `time` element, exactly `YYYY-MM-DDT00:00:00Z` forming a real date; issuing
   office = the text of the child that follows the article's one `dt` whose text is exactly
   `Issuing Office:` among its parent's children, skipping text children that are blank
   (empty after the whitespace rule of step 2; comments are not children, step 1); that child
   must be a `dd` with non-empty text (kept verbatim); non-blank text or any other element
   before it refuses the letter (amendment #1: real pages put blank lines between the `dt` and
   its `dd`); content current
   as of = the text of the one `time` inside the article's one `li` whose class list contains
   `node-current-date`, exactly `MM/DD/YYYY` forming a real date.
4. **Items.** The body's children are read in order. A `p` whose text matches (Python
   `re.match`) `([0-9]{1,2})\.\s+Failure to\b` starts an item (number = group 1, the `p` is its
   first block); if an item is open, that `p` first closes it (the `p` is not added to it).
   Before the first item everything is skipped. While an item is open: a `p` with
   empty text, an element with empty text and blank text are skipped; a *heading paragraph*
   (a `p` whose non-blank text all lies inside `strong`, `b` or `u` elements of it), a `p` whose
   text starts (case-sensitive) with one of the stop phrases below, and an `hr` end the item and
   are not part of it; anything else (a `p`, `ul`, `ol`, any other element, non-blank text) is
   the item's next block. After an item ends, everything is skipped until the next item start.
   Stop phrases, exactly: "Your firm should take prompt action", "Other federal agencies",
   "U.S. federal agencies", "Please notify this office", "Finally, you should know",
   "Sincerely", "Our inspection also revealed", "This inspection also revealed", "A follow up
   inspection", "A follow-up inspection", "Failure to address any violations". FDA's
   assessment of the firm's response is not a stop phrase (*Scope decisions*).
5. **References**, read from the text of each item's first block only, before the placeholder:
   every match of `21 ?CFR (?:§ ?)?(?:Part )?((?>[0-9]{3,4}(?:\.[0-9]{1,3}(?:\([a-z0-9]{1,4}\))*)?))(?![0-9])`
   gives `21 CFR <group 1>`; every match of
   `ISO 13485: ?2016[,:]? +Clause +((?>[0-9]+(?:\.[0-9]+){0,3}))(?!\.?[0-9])` gives
   `ISO 13485:2016 clause <group 1>` (the `(?>…)` groups take the number whole: "820.1000" is no
   match). The references are these canonical strings, each once, in text order. With every
   match blanked out, a remaining near miss
   `C\.?F\.?R\.? ?(?:§ ?)?(?:Part )?[0-9]|\b21 (?:§ ?)?[0-9]{3,4}\.[0-9]|ISO ?13485|Clause +[0-9]`
   refuses the letter (`unknown_reference`); so does a first block with no reference
   (`no_reference`). Other citations (ISO 14971, "§ 803.52", "21 U.S.C. § 360i", a bare
   "820.40") are not references and are not refused.
6. **CAPA item:** an item with a reference equal to `21 CFR 820.100` or starting with
   `21 CFR 820.100(`, or equal to `ISO 13485:2016 clause 8.5.2` or starting with
   `ISO 13485:2016 clause 8.5.2.`. The list's kept positions must be exactly the positions of
   the CAPA items.
7. **Item text** (kept items only): the blocks rendered and joined by one blank line (`"\n\n"`):
   a `p` gives its text; a `ul` or `ol` gives one line `"- " + <text of the li>` per child `li`
   with non-empty text, joined by `"\n"`; a `ul`/`ol` child that is non-blank text or a non-`li`
   element with non-empty text, and any other block (a `table`, a `div`, non-blank text…), refuse
   the letter (`unsupported_block`).
8. **Placeholder:** `FIRM_PLACEHOLDER = "[FIRM]"`. A rendered text that already contains it
   refuses the letter (`placeholder_in_text`). The names = the entry's `firm_name` and
   `firm_aliases`, sorted by length (longest first), then by text; one `re.sub` of the
   alternation of their `re.escape` forms in that order replaces, left to right in one pass, the
   longest name that matches at each position (case-sensitive, as a substring, so "Olympus's"
   becomes "[FIRM]'s"); replaced text is not scanned again. Then, with each placeholder taken
   out, any name found case-insensitively (`str.casefold`) refuses the letter
   (`firm_name_variant`).
9. **Redaction markers:** over the final item text, every match of
   `(?<![0-9A-Za-z)])\([bB]\)\((4|6|7\)\([cC])\)` gives `(b)(4)`, `(b)(6)` or `(b)(7)(C)`; the
   sorted distinct list. "803.50(b)(4)" (a regulation paragraph) is not a marker.

## Change
Names and signatures below are the public interface the key tests use; keep them exactly.

1. **`capa/warning_letters.py`** (new; standard library only: `__future__`, `collections.abc`,
   `dataclasses`, `datetime`, `hashlib`, `html.parser`, `json`, `os` (only `os.lstat`),
   `pathlib`, `re`, `stat`, `tomllib`, `types`; no network, no process launch, so the existing checks in
   `tests/product/test_guards.py` and `tests/product/test_no_real_api_in_tests.py` cover it
   unchanged):
   - Constants: `EXTRACTION_VERSION = "1"`, `DOWNLOADER_VERSION = "1"`,
     `SOURCE = "fda_warning_letter"`,
     `CREDIT_LINE = "Data provided by the U.S. Food and Drug Administration."`,
     `URL_PREFIX = "https://www.fda.gov/inspections-compliance-enforcement-and-criminal-investigations/warning-letters/"`,
     `SLUG_PATTERN = r"[a-z0-9]+(?:-[a-z0-9]+)*-[0-9]{6}-[0-9]{8}"` (always used with
     `re.fullmatch`), `FIRM_PLACEHOLDER = "[FIRM]"`, `STOP_PHRASES` (the tuple of *Extraction
     contract* step 4, in that order),
     `LETTER_LIST_PATH = Path(__file__).resolve().parent / "warning_letter_list_v1.toml"`.
   - `class LetterListError(ValueError)`, `class WarningLetterError(ValueError)` and
     `class SnapshotError(ValueError)`, each built with one `code: str`, kept as `.code` and as
     the message, except that `SnapshotError(code: str, rejected: tuple[tuple[str, str], ...] =
     ())` also keeps `.rejected`, always a tuple of `(slug, code)` tuples (an iterable given is
     converted; amendment #1, #2). The class does not restrict `rejected` by code;
     `load_snapshot` fills it only for `no_letters` (step 4 (i)) and leaves it `()` for every
     other code.
   - Frozen dataclasses, fields in exactly this order:
     `LetterEntry(slug: str, cms: str, issue_date: date, firm_name: str,
     firm_aliases: tuple[str, ...], item_numbers: tuple[int, ...],
     kept_positions: tuple[int, ...])` with the property `url` = `URL_PREFIX + slug`;
     `LetterList(version: str, sha256: str, entries: tuple[LetterEntry, ...])`;
     `LetterItem(position: int, number: int, references: tuple[str, ...], text: str,
     redaction_markers: tuple[str, ...])`;
     `ExtractedLetter(source: str, extraction_version: str, source_url: str, cms: str,
     issue_date: date, issuing_office: str, content_current_as_of: date,
     items: tuple[LetterItem, ...])`;
     `SnapshotImport(snapshot_id: str, provenance: Mapping[str, object],
     letters: tuple[ExtractedLetter, ...], rejected: tuple[tuple[str, str], ...])`.
2. **`load_letter_list(path: Path) -> LetterList`.** The file cannot be read (missing, a
   folder) → `LetterListError("missing_list")`. Everything else wrong → `"bad_list"`: bytes
   not UTF-8 or not TOML (`tomllib`); top-level keys not exactly `list_version` and `letter`;
   `list_version` not a string matching `[1-9][0-9]*`; `letter` not a non-empty array of
   tables; an entry whose keys are not exactly `slug`, `cms`, `issue_date`, `firm_name`,
   `firm_aliases`, `item_numbers`, `kept_positions`; `slug` not matching `SLUG_PATTERN` or its
   last eight digits (`MMDDYYYY`) not a real date; `cms` not a string equal to the slug's
   six-digit part; `issue_date` not a TOML local date (a `date`, not a `datetime` or a string)
   equal to the slug's date; `firm_aliases` not an array; the firm name or an alias not a
   string, empty, shorter than 3 characters, not already whitespace-normalised (as step 2 of
   *Extraction contract*), or containing `[` or `]`; the firm name and the aliases not all
   distinct; `item_numbers` not a non-empty array of integers (not booleans or floats) in 1–99;
   `kept_positions` not a non-empty, strictly increasing array of integers in
   1–`len(item_numbers)`; two entries with the same slug or the same CMS. `sha256` = the
   lowercase hex sha256 of the file's exact bytes; entries in file order.
3. **`extract_letter(page: bytes, entry: LetterEntry) -> ExtractedLetter`** applies
   *Extraction contract* steps 1–9 and raises `WarningLetterError(code)`, checking in this
   order: `bad_page` (not `bytes`, not UTF-8, or not exactly one article, heading and body);
   `heading_mismatch` (firm name ≠ `entry.firm_name`); `cms_mismatch` (CMS list ≠
   `[entry.cms]`); `date_mismatch` (issue date missing, malformed or ≠ `entry.issue_date`);
   `missing_issuing_office`; `missing_current_date`; `item_sequence_mismatch` (the tuple of item
   numbers ≠ `entry.item_numbers`); per item in page order `unknown_reference`, then
   `no_reference`; `kept_item_not_capa` (a kept position is not a CAPA item);
   `capa_item_not_kept` (a CAPA item at a position not kept); then per kept item in position
   order `unsupported_block`, `placeholder_in_text`, `firm_name_variant`. It returns
   `ExtractedLetter(SOURCE, EXTRACTION_VERSION, entry.url, entry.cms, entry.issue_date,
   <issuing office>, <content current as of>, <kept items in position order>)`. It never
   changes its inputs; its result and its errors depend only on what the contract reads.
   **`content_current_as_of(page: bytes) -> date`** applies steps 1 and 3 for that one date
   (codes `bad_page`, `missing_current_date`).
4. **`load_snapshot(directory: Path, letter_list: LetterList) -> SnapshotImport`**, checks in
   this order, raising `SnapshotError(code)`:
   (a) no directory entry at `provenance.json` → `missing_file`; an entry that is a symlink or
   not a regular file → `not_regular` (checked with `os.lstat`, never following symlinks; the
   same rule for `pages/`, a regular directory, and each page in (e), so only bytes stored in
   the snapshot itself are read);
   (b) `provenance.json` not UTF-8 JSON or not an object; keys not exactly `snapshot_id`,
   `letter_list_version`, `letter_list_sha256`, `credit`, `downloader_version`, `letters`;
   `snapshot_id` not `wl-YYYYMMDDtHHMMSSz` forming a real UTC time (as `downloaded_at` below) or
   ≠ the directory name; `letter_list_version` not a string; `letter_list_sha256` not 64
   lowercase hex; `credit` ≠ `CREDIT_LINE`; `downloader_version` ≠ `DOWNLOADER_VERSION`;
   `letters` not a non-empty list of objects each with exactly `slug`, `source_url`,
   `downloaded_at`, `page_sha256`, `page_bytes`, `content_current_as_of`; a `slug` not as in
   step 2; `source_url` ≠ `URL_PREFIX + slug`; `downloaded_at` not `YYYY-MM-DDTHH:MM:SSZ`
   forming a real time (every field zero-padded; proleptic Gregorian years 0001–9999 with the
   Gregorian leap rule; hours 00–23, minutes and seconds 00–59); `page_sha256` not 64 lowercase
   hex; `page_bytes` not a non-negative `int` (not `bool`); `content_current_as_of` not an ISO
   `YYYY-MM-DD` real date; two letters with one slug → `bad_provenance`;
   (c) a slug not among the list's entries → `not_on_list`;
   (d) `letter_list_version` ≠ `letter_list.version`, `letter_list_sha256` ≠
   `letter_list.sha256`, or the slugs not exactly the list's slugs in list order →
   `list_mismatch`;
   (e) `pages/`, then each `pages/<slug>.html` in sorted name order, by the rule of (a):
   absent → `missing_file`, a symlink or of the wrong kind → `not_regular`; any other
   entry in `pages/` (a file or a folder) → `unexpected_file`;
   (f) a page's size or sha256 ≠ its provenance → `hash_mismatch`;
   (g) `content_current_as_of(page)` raising, or its ISO date ≠ the provenance value →
   `meta_mismatch`;
   (h) each letter, in list order, through `extract_letter` with its list entry; a refused one
   goes to `rejected` as `(slug, code)`;
   (i) no letter extracted → `SnapshotError("no_letters", <the refusals of (h), in list
   order>)` (amendment #1: the refusals are kept on the error, so the CLI can report them).
   `provenance` is read-only, nested objects and lists included (mappings become read-only
   mappings, lists tuples).
5. **`ingest/warning_letters_download.py`** (new; besides `ingest/maude_download.py` the only
   module allowed to open a network connection; its imports: `__future__`, `argparse`,
   `datetime`, `hashlib`, `http.client` (amendment #1, only for `HTTPException`), `json`, `os`,
   `pathlib`, `re`, `shutil`, `sys`, `time`, `urllib.request`, `urllib.error`,
   `capa.warning_letters`):
   - Constants: `DATA_ROOT = Path(__file__).resolve().parents[1] / "data" / "warning_letters"`
     (read at each `download_snapshot` call, so tests can point it at a temporary folder);
     `USER_AGENT = "ai-capa-project-warning-letters-download/1"`; `PAUSE_SECONDS = 2.0`;
     `MAX_PAGE_BYTES = 2_000_000`; `README_WARNING = "These are raw FDA warning-letter pages.
     They hold personal data (names, titles, addresses, e-mail addresses): never commit them or
     copy any part of them into a versioned file."` (one line); `LETTER_LIST_PATH` imported
     from `capa.warning_letters` and read at each `main` call.
   - `utc_now() -> datetime`: returns `datetime.now(timezone.utc)`; the default clock of
     `download_snapshot` and `main`.
   - `class DownloadError(Exception)` built with one `code: str` (attribute `.code`, message =
     code); not an `OSError`. `class NoRedirect(urllib.request.HTTPRedirectHandler)` whose
     `redirect_request(...)` raises `DownloadError("redirect")`.
   - `default_fetch(url: str, timeout: float) -> bytes`, exactly these parameters: raises
     `ValueError` unless `url` is a `str` that starts with `URL_PREFIX` and whose rest fully
     matches `SLUG_PATTERN`, before `build_opener` is called; builds
     `urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="GET")` (no other
     header, no body), calls `urllib.request.build_opener(NoRedirect)` at each call (looked up
     on the module) and reads `opener.open(request, timeout=timeout).read(MAX_PAGE_BYTES + 1)`;
     more than `MAX_PAGE_BYTES` bytes → `DownloadError("too_large")`;
     `urllib.error.HTTPError` → `"http_error"`; any other `urllib.error.URLError`, `OSError` or
     `http.client.HTTPException` (amendment #1: e.g. `IncompleteRead`, a connection cut while the
     body is read), raised by `open` or by `read` → `"network_error"`; every mapped error is
     raised `from None` (amendment #2), so neither its message nor its cause carries the URL or
     the server's text; a `DownloadError` passes through unchanged (the same object).
   - `download_snapshot(letter_list: LetterList, out_dir: Path, *, fetch=default_fetch,
     now=utc_now, sleep=time.sleep) -> Path`, in this order: (i) `letter_list` not a
     `LetterList` → `TypeError`; (ii) `start = now()` must be an aware `datetime` with UTC offset
     0, else `ValueError`; (iii) `out_dir` and `DATA_ROOT` resolved (symlinks followed); unless
     `out_dir` is `DATA_ROOT` or inside it → `DownloadError("out_not_allowed")`; (iv)
     `snapshot_id = f"wl-{start:%Y%m%dt%H%M%Sz}"`, target `out_dir / snapshot_id`; any directory
     entry (folder, file or symlink, a dangling one included, checked without following
     symlinks, e.g. `os.path.lexists`) at the target or at `out_dir / f".tmp-{snapshot_id}"` →
     `FileExistsError`; (v) for each entry in list order: before every fetch but the first,
     `sleep(PAUSE_SECONDS)`; `body = fetch(entry.url, 60.0)` (exceptions propagate); `now()`
     again, UTC as in (ii), its time is that letter's `downloaded_at`; a body that is not
     `bytes`, or whose `content_current_as_of` raises → `DownloadError("bad_page")`; (vi) create
     `out_dir` (parents too), write into `out_dir / f".tmp-{snapshot_id}"`: `pages/<slug>.html`
     (each body unchanged), `provenance.json` (the keys of step 4 (b): `letter_list_version` and
     `letter_list_sha256` from the list, `letters` in list order with `source_url` =
     `entry.url`, sha256 and size of the body and the ISO content date; bytes exactly
     `json.dumps(provenance, indent=2, sort_keys=True) + "\n"` in UTF-8) and `README.md`
     (UTF-8, exactly: `CREDIT_LINE`, a blank line, `Source: FDA warning-letter pages under
     <URL_PREFIX>`, `Letter list version: <version> (sha256 <sha256>)`, `Download started:
     <start as YYYY-MM-DDTHH:MM:SSZ>`, a blank line, `README_WARNING`, each line ending in
     `"\n"`; informative only: `load_snapshot` does not read it, the credit line it must check
     is `provenance.json`'s `credit`), then move it to the target with `Path.rename`; on any error after the temporary
     folder exists it is removed and the error re-raised; (vii) `load_snapshot(target,
     letter_list)`; on `SnapshotError` remove the target and re-raise (an extraction refusal is
     not a `SnapshotError`: the snapshot stays and lists it); (viii) return the target. Every
     check of (i)–(iv) happens before any fetch, and on every failure nothing new is left in
     `out_dir`.
   - `main(argv: list[str] | None = None, *, fetch=default_fetch, now=utc_now,
     sleep=time.sleep) -> int`, run as `.venv/bin/python -m ingest.warning_letters_download
     [--out <dir>]` (no other option; argparse usage errors keep exit code 2): `out` = `--out`,
     default `DATA_ROOT`; `load_letter_list(LETTER_LIST_PATH)`, then `download_snapshot(…)`, then
     `load_snapshot(…)`; a `LetterListError`, `DownloadError` or `SnapshotError` prints
     `error: <code>` (a `SnapshotError` first prints one `rejected <slug>: <code>` line per entry
     of its `.rejected`, in order, so only `error: <code>` when it is empty; amendment #1;
     `load_snapshot` is looked up on the module at each call, so a test can replace it), a `FileExistsError` `error: snapshot_exists`, any other `ValueError`
     `error: invalid_input`, each to stderr, nothing to stdout, and returns 1; on success it
     prints exactly `snapshot: <path>`, `letters: <extracted> of <entries in the list>`,
     `items: <kept items in all extracted letters>`, one `rejected <slug>: <code>` per
     rejection in order, then `rejected total: <n>`, and returns 0.
6. **`capa/warning_letter_list_v1.toml`** (new): a byte-for-byte copy of
   `specs/warning-letters-download/letter-list-v1.toml`.
7. **`tests/product/test_maude_download.py`** (changed): replaced by a byte-for-byte copy of
   `specs/warning-letters-download/key_tests/test_maude_download.py` (*Scope decisions*).

## Critique dispositions
Pass 1 (one read-only Codex run covering the spec, its key tests and the `DOMAIN_MODEL.md`
changes), 8 findings:
1. Accepted: DATA-6 listed the kept fields exhaustively but left out "Content current as of",
   which `ExtractedLetter` keeps; DATA-6 now names it (*Requirement changes* 4).
2. Accepted: the spec and the list said "approved by the PO" while `DRAFT`. The list header now
   says it is approved, if at all, with this spec, as its `Status` line records (so it stays
   true after approval, and its sha256 changed once, to `bdc06450…`); *Letter list v1* says
   "proposed" until `APPROVED`.
3. Accepted: *Extraction contract* step 4 now says that an item start closes the open item.
4. Accepted: the order of refusals was tested only at the heading. A new case per boundary
   (14 cases: date before office before content date before sequence, references before the
   CAPA selection, per item in page order, `unknown_reference` before `no_reference`,
   `kept_item_not_capa` before `capa_item_not_kept`, then per kept item in position order
   `unsupported_block`, `placeholder_in_text`, `firm_name_variant`); M74, M76.
5. Partly: `README.md` is declared informative (*Change* step 5 (vi)) instead of checked at
   load. DATA-5's credit line is the provenance `credit` field, which `load_snapshot` checks
   (M44); the README repeats provenance values a check would only compare with themselves.
6. Accepted: the default clock is the public `utc_now()`; a test checks the defaults of
   `download_snapshot` and `main` and that `utc_now()` is aware UTC (M75).
7. Accepted: criterion 12b now sets `MAIN` and `SNAPSHOT_ID` from 12a's output and prints a
   literal expected line.
8. Accepted: a key test now checks that no listed firm name, alias or slug is written into the
   two modules (M77); a new process row 15 checks that the snapshot's files are git-ignored.
   The agent-side rules (DATA-6 metadata kept from agents, SOP §13.6) are marked as deferred,
   not tested here (*Out of scope*).

Pass 2 (report `logs/critique/sc-warning-letters-download-p2.md`): pass-1 findings 1–4, 6, 7
confirmed fixed; 5 partly, disposition confirmed sound; 8 partly: names, aliases and slugs of
the list are tested, people's names and page text in the code stay a `/review` code read
(criterion 13), since no test can list every text that must be absent. New, all on one point
and all accepted:
9–12. `load_snapshot` did not say whether "file" and "folder" follow symlinks, so a
   `pages/<slug>.html` (or `provenance.json`, or `pages/`) linked to a file outside `data/`
   would be read and pass every key test. Step 4 (a) and (e) now require a regular file or
   directory checked with `os.lstat`, code `not_regular`; six new cases (each of the three as a
   symlink out of the snapshot or of the wrong kind); M78, M79.

## Amendments
**#1 — real pages put blank lines between `dt` and `dd`; a cut connection crashed the CLI**
(2026-11-24, approved by the PO in chat).
- *What happened (criterion 12a):* the first real run at `c4a6e0c` printed `error: no_letters`
  and left nothing (as *Change* step 5 (vii) requires). A diagnostic run (PO's OK in chat; the
  project's own `default_fetch` and `extract_letter`, pages kept only in a temporary directory,
  only slugs, sizes and codes printed) found: (1) the first 8 letters all refused
  `missing_issuing_office`; (2) at letter 9 the server cut the response mid-body, and
  `http.client.IncompleteRead` (not an `OSError`) escaped `default_fetch`: the CLI ended with
  a traceback instead of `error: network_error`.
- *Cause of (1):* on the real pages the `dt`/`dd` pair is laid out over several lines; the
  implementation took the `dt`'s next child, a blank text node, and refused. The contract's
  "the element right after" left blank text unstated, and the key tests' page builder wrote
  `<dt>…</dt><dd>…</dd>` with nothing between, so no key test showed the gap. The research's
  throw-away implementation read the next element and so passed the real pages.
- *Changes:* *Extraction contract* step 3 (blank text skipped, anything else refuses);
  *Change* steps 1 and 4 (i) (`SnapshotError.rejected`, filled for `no_letters`) and step 5
  (`http.client` import; `HTTPException` → `network_error`; the CLI lists every refusal on
  stderr before `error: no_letters`, so a failed real run tells why without a second
  download). `EXTRACTION_VERSION` stays `"1"`: the contract is not merged yet (*Extraction
  contract*). No retry: one GET per listed URL stays the rule; a cut run is rerun by hand.
- *Key tests:* four files change (*Key tests*): the page builder's issuing-office pair now has
  the real pages' blank lines and indentation, so every extraction, snapshot and download test
  runs on that layout; 9 new extraction cases (4 refusals, 5 accepted layouts), 9 new download
  cases (two transport errors, five errors raised while reading, the CLI on a cut connection,
  the CLI's refusal report), the `no_letters` refusals checked in the snapshot test, and both
  `ingest/` network checks now allow `http.client` for `ingest/warning_letters_download.py`
  only (a check that accepts more, named here, `HARNESS.md` → *Stop, never weaken silently*).
  `test_warning_letter_list.py` and `test_warning_letter_untrusted_text.py` are unchanged.
- *Checked by Claude before the PO's approval,* in temporary clones of `c4a6e0c` (never committed):
  with a throw-away fix of the three points, 421 key-test cases and the whole suite (1451) pass,
  ruff clean, and the 8 saved real pages extract with the list's kept positions and references;
  with the executor's code unchanged, the new layout fails 157 key-test cases and errors 79
  (the golden letter included); M80–M90 (*Key tests*) are each caught. M1–M79 were not rerun
  against the new builder: criterion 9 reruns them all at `/review`.
- *Not changed:* the letter list, its sha256, the stop phrases, the patterns, the rendering.
  The MAUDE downloader has the same `IncompleteRead` gap; it is out of scope here and is added
  to the open-work list at loop close (*Spec loop* step 6; amendment #2).

**#2 — the critique of amendment #1** (2026-11-24, approved by the PO in chat). One
read-only Codex run on `276bd82` (report `logs/critique/sc-warning-letters-download-a1.md`):
counts, sha256 values, criteria and M80–M90 found consistent; no M1–M79 found that the new page
layout lets pass (a static reading; criterion 9 still reruns them). Five findings, all accepted:
1. The blank-text rule was not tested for other blank characters, a comment right next to the
   tags, text after the `dd`, or an element (`span`, a void `br`, an empty element) before it.
   Seven extraction cases added (four accepted layouts, three refusals); M94–M96.
2. A plain `http.client.HTTPException` raised by `open` was not tested, nor the cause of mapped
   errors. A case added, and every transport-error case now checks `__cause__ is None` and a
   suppressed context (a `DownloadError` passes through as the same object); *Change* step 5
   now says every mapped error is raised `from None`; M93, M97.
3. The refusal order was tested only with a list in slug order; `.rejected`'s type and the CLI
   on another `SnapshotError` were not tested. Added: the CLI with the list reversed, the tuple
   type (also when a list is given), `hash_mismatch` from `load_snapshot` with `rejected ==
   ()`, and the CLI printing only `error: hash_mismatch` (a replaced `load_snapshot`); M91, M92.
4. "each built with one `code`" contradicted `SnapshotError`'s new signature, and who may fill
   `rejected` was open: *Change* step 1 now names the exception and says the class does not
   restrict it while `load_snapshot` fills it only for `no_letters`.
5. "goes to the open-work list" named no entry: it is now added at loop close.
Checked by Claude, as for #1: with the throw-away fix, 432 key-test cases and the whole suite
(1462) pass, ruff clean; the code at `c4a6e0c` fails 162 and errors 80; M80–M97 are each
caught.

## Agent card
none. No agent is built; the review agent spec builds agent input from `ExtractedLetter` after
the DATA-4 review.

## Key tests
Six files (432 cases after amendments #1 and #2, counted by `pytest --collect-only`; 403
before, 421 after #1). Each guards one data rule; the
extraction file holds the synthetic page builder the other warning-letter files import. Six, not
five, because the existing MAUDE network-boundary check must change with this spec (*Scope
decisions*) and a key-test copy changes only by a key test.

| File | Target in tests/ | Rule it guards (req. IDs) | Criterion # | sha256 |
|------|------------------|---------------------------|-------------|--------|
| `specs/warning-letters-download/key_tests/test_warning_letter_list.py` | `tests/product/test_warning_letter_list.py` | The list format and its refusals; the shipped list v1 pinned by sha256, its 18 slugs and 21 kept positions (DATA-5, DATA-6) | 3 | `b4a8f5ee3aa137cf46726f50f1026ae0412aa8c521fe73a019f2e5058df5975d` |
| `specs/warning-letters-download/key_tests/test_warning_letter_extraction.py` | `tests/product/test_warning_letter_extraction.py` | Extraction v1: a golden letter, every dropped part dropped and never influencing the result, item starts and ends, rendering, aliases and placeholder, every refusal code and its order (DATA-6) | 4 | `472366d2bbb662fbe4f9982685a364d9d6420f1e38c05644ec1618277aa58a1f` |
| `specs/warning-letters-download/key_tests/test_warning_letter_untrusted_text.py` | `tests/product/test_warning_letter_untrusted_text.py` | Reference patterns, canonical forms, near misses, the CAPA rule, first paragraph only; redaction markers; text verbatim and driving no other field (DATA-7) | 5 | `e613283930c2cee5105b81f6a2e99d02b9db61f919eaf3c5ff68095563cfed7c` |
| `specs/warning-letters-download/key_tests/test_warning_letter_snapshot.py` | `tests/product/test_warning_letter_snapshot.py` | Provenance and README written byte for byte; read-only provenance; every tampering refused with its code and in order; refused letters listed (DATA-5, DATA-6) | 6 | `4ec16b5c28b87c84bab109934636026fa9c19a7dab4195d6e7d8423d2b9f1326` |
| `specs/warning-letters-download/key_tests/test_warning_letters_download.py` | `tests/product/test_warning_letters_download.py` | One plain GET per listed URL through a no-redirect opener, size limit, pause, UTC clock, writes only under `DATA_ROOT`, no overwrite, nothing left on failure, CLI output and errors; the default clock; no listed firm name in the code; only the two downloaders may use the network in `ingest/`; the modules' imports (DATA-5; harness) | 7 | `65d0751a07f7cc2ef821a4dedcf47d04a190d5446472aa44f8ca73b2191798fc` |
| `specs/warning-letters-download/key_tests/test_maude_download.py` | `tests/product/test_maude_download.py` (replaces the existing copy) | The MAUDE downloader rules, unchanged; the `ingest/` network check also allows `ingest/warning_letters_download.py` (DATA-1, DATA-2; harness) | 8 | `42c38c05f797c5c533699bfdbadf237c489de476b1d32f5eddbd132a30d1b9b7` |

Checked by Claude before the PO's approval, against a throw-away reference implementation of
*Change* in a temporary clone (never committed): all 403 cases pass, the whole suite 1433
(1077 on `main` plus 356 new), ruff clean (after amendments #1 and #2: 432 cases, suite 1462,
1077 plus 385 new; see *Amendments*); the same implementation extracts the 18 real pages
with the list (*Research*). Each of the 79 planted mutations below, applied alone, fails at
least one key test (M29 passed in the first run; the marker test then got cases with only the
upper-case spelling; M74–M77 came with critique pass 1, M78–M79 with pass 2).

Mutations for criterion 9 (each applied alone). In `capa/warning_letters.py`: M1 aliases not
replaced; M2 aliases replaced shortest first; M3 aliases replaced one after another with
`str.replace`; M4 aliases replaced ignoring case; M5 no `firm_name_variant` check; M6 no
`placeholder_in_text` check; M7 "The adequacy of" added as a stop phrase; M8 heading paragraphs
do not end an item; M9 `hr` does not end an item; M10 "Sincerely" missing from the stop
phrases; M11 stop phrases matched ignoring case; M12 any numbered paragraph starts an item;
M13 the item start matched ignoring case; M14 references read from the whole item; M15 no
near-miss check; M16 an item without a reference accepted; M17 every `820.10…` reference counted
as CAPA; M18 every clause `8.5…` counted as CAPA; M19 a CAPA item not kept accepted; M20 a kept
non-CAPA item accepted; M21 the item sequence not checked; M22 the heading name not checked;
M23 the CMS not compared; M24 any time accepted in the issue date; M25 tables rendered instead
of refused; M26 whitespace not normalised; M27 `strong` treated as a block element; M28 list
items joined by spaces; M29 markers matched case-sensitively; M30 markers without the
look-behind (regulation paragraphs counted); M31 markers from the first paragraph only; M32
empty paragraphs kept; M33 a missing issuing office replaced by a default; M34 the content date
not checked as a real date; M35 reference numbers not taken whole (`820.1000` read as `820`);
M36 unsorted kept positions accepted; M37 an alias equal to the firm name accepted; M38 the
issue date not compared with the slug; M39 booleans accepted as item numbers; M40 the list
version not checked; M41 page sha256 not checked; M42 page size not checked; M43 the snapshot id
not compared with the folder name; M44 the credit line not checked; M45 `not_on_list` not
raised (falls to `list_mismatch`); M46 the list sha256 not compared; M47 the list order not
compared; M48 unexpected files in `pages/` accepted; M49 the content date not compared; M50
provenance left writable; M51 an extraction refusal not listed; M52 a snapshot with no
extracted letter accepted; M53 `downloaded_at` checked for format only; M54 booleans accepted as
`page_bytes`; M73 a network import (`urllib.parse`) added. In
`ingest/warning_letters_download.py`: M55 the default redirect handler used; M56 an extra
`Accept` header sent; M57 the URL checked by prefix only; M58 no pause; M59 a pause before every
request; M60 `out_dir` checked as a text prefix; M61 `out_dir` made absolute without resolving
symlinks; M62 `Path.exists` instead of `os.path.lexists`; M63 the `.tmp-<id>` entry not
checked; M64 the temporary folder left after a write error; M65 a snapshot that does not load
kept; M66 a page without its content date not turned into `bad_page`; M67 no size limit on
`read`; M68 rejections not printed; M69 `main` reading a fixed list path instead of
`LETTER_LIST_PATH`; M70 `provenance.json` written without `sort_keys`; M71 the README warning
missing; M72 the start time written as every letter's `downloaded_at`; M75 `utc_now` returning a
naive time. Critique pass 1, in `capa/warning_letters.py`: M74 a kept item's
`firm_name_variant` checked before the references of every item; M76 the content date checked
before the issuing office; M77 a firm name of the list written into the module. Critique pass 2,
in `capa/warning_letters.py`: M78 `os.stat` instead of `os.lstat` (symlinks followed at load);
M79 a page checked only with `Path.exists` (a symlinked page accepted). Amendment #1, in
`capa/warning_letters.py`: M80 blank text between `dt` and `dd` not skipped (the code at
`c4a6e0c`); M81 any text between them skipped; M82 the first `dd` after the label taken,
skipping elements; M83 only spaces and newlines counted as blank (no step-2 rule); M86 the
refusals not kept on `no_letters`. In `ingest/warning_letters_download.py`: M84
`http.client.HTTPException` not caught; M85 it mapped to `http_error`; M87 the refusals of a
failed run printed to stdout; M88 not printed; M89 printed after the error line; M90
`HTTPException` mapped with its cause kept. Amendment #2: in `capa/warning_letters.py` M91 the
refusals sorted by slug; M92 `.rejected` kept as given (a list stays a list); M94 a void
element before the `dd` skipped; M95 an empty element before the `dd` skipped; M96 only ASCII
whitespace and NBSP counted as blank. In `ingest/warning_letters_download.py`: M93
`HTTPException` caught only while reading; M97 `http_error` raised with its cause.

## Files to read
- `DOMAIN_MODEL.md` §7, §10.6
- `sop/SOP-CAPA-001.md` §13.6
- `ingest/maude_download.py`, `capa/maude.py` (the MAUDE pattern this spec follows)
- `tests/conftest.py`, `tests/product/test_guards.py`, `tests/product/test_no_real_api_in_tests.py`
- `specs/warning-letters-download/` (the list and all six key tests)

## Files to change
- `capa/warning_letters.py` (new)
- `capa/warning_letter_list_v1.toml` (new, copy of the list)
- `ingest/warning_letters_download.py` (new)
- `tests/product/test_warning_letter_list.py` (new, key test copy)
- `tests/product/test_warning_letter_extraction.py` (new, key test copy)
- `tests/product/test_warning_letter_untrusted_text.py` (new, key test copy)
- `tests/product/test_warning_letter_snapshot.py` (new, key test copy)
- `tests/product/test_warning_letters_download.py` (new, key test copy)
- `tests/product/test_maude_download.py` (changed: replaced by this spec's key test copy)

## Outside git
- One warning-letter snapshot in the main checkout's `data/warning_letters/` (git-ignored) ·
  the PO runs the downloader once, or Claude runs it when the app's Terminal runs as a macOS
  user that cannot open Claude's temporary clone (as on 2026-11-24); either way only with the
  PO's OK in chat for that exact command: free, no
  key, 18 GET requests to `www.fda.gov` with a 2-second pause (about 40 seconds). Claude
  prepares a temporary clone of the branch HEAD with its own `.venv`
  (`UV_CACHE_DIR="$TMPDIR/uv-cache" uv sync --locked`) and puts this one command line into a
  Terminal tab of the app, from the clone's root:
  `.venv/bin/python -m ingest.warning_letters_download; echo "exit: $?"` (no `--out`: it writes
  into the clone's own `data/warning_letters/`). Claude reads the tab only after `exit:` is
  printed, then moves the snapshot folder unchanged into the main checkout's
  `data/warning_letters/` · before `/review` (criterion 12) · undo: delete that snapshot folder.
  **Recorded (12a): `SNAPSHOT_ID=wl-20261124t182721z`**, downloaded at `fc29ca8` on 2026-11-24
  by Claude with the PO's OK in chat (`letters: 18 of 18`, `items: 21`, `rejected total: 0`,
  exit 0), moved unchanged into the main checkout's `data/warning_letters/`. Earlier tries that
  day left no snapshot: `no_letters` at `c4a6e0c` (amendment #1) and one `network_error` at
  `fc29ca8` (a cut connection, rerun by hand as amendment #1 says).
  The pages hold personal data: they stay in `data/` (never committed), and only Claude's
  spot check (*PO acceptance*) and the later DATA-4 review read them.

## Acceptance criteria
Set once per clone, from its root: `KT="tests/product/test_warning_letter_list.py
tests/product/test_warning_letter_extraction.py tests/product/test_warning_letter_untrusted_text.py
tests/product/test_warning_letter_snapshot.py tests/product/test_warning_letters_download.py
tests/product/test_maude_download.py"` (one line; `$KT` below is used unquoted). Every pytest
command adds `-p no:cacheprovider`. Rows 1, 10 and 11 are process checks (no regression, copy
integrity, scope); row 1's count is read from `scripts/check`'s output on HEAD against BASE's.

| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE; the HEAD suite = the BASE tests plus the 385 new key-test cases (1077 + 385 = 1462 when BASE is `main` at this spec's commit; amendments #1, #2) | harness | PASS |
| 2 | `.venv/bin/python -m pytest $KT -q -p no:cacheprovider` | 432 passed | DATA-5, DATA-6, DATA-7 | FAIL (files missing) |
| 3 | `.venv/bin/python -m pytest tests/product/test_warning_letter_list.py -q -p no:cacheprovider` | 60 passed | DATA-5, DATA-6 | FAIL (file missing) |
| 4 | `.venv/bin/python -m pytest tests/product/test_warning_letter_extraction.py -q -p no:cacheprovider` | 122 passed | DATA-6, DATA-7 | FAIL (file missing) |
| 5 | `.venv/bin/python -m pytest tests/product/test_warning_letter_untrusted_text.py -q -p no:cacheprovider` | 62 passed | DATA-7 | FAIL (file missing) |
| 6 | `.venv/bin/python -m pytest tests/product/test_warning_letter_snapshot.py -q -p no:cacheprovider` | 80 passed | DATA-5, DATA-6 | FAIL (file missing) |
| 7 | `.venv/bin/python -m pytest tests/product/test_warning_letters_download.py -q -p no:cacheprovider` | 61 passed | DATA-5, DATA-6 | FAIL (file missing) |
| 8 | `.venv/bin/python -m pytest tests/product/test_maude_download.py -q -p no:cacheprovider` | 47 passed | DATA-1, DATA-2, DATA-5 | PASS (the BASE copy; criterion 10 tells the copies apart) |
| 9 | in a fresh clone of HEAD with its own `.venv` (`UV_CACHE_DIR="$TMPDIR/uv-cache" uv sync --locked`): first `$KT` must pass unmutated; then for each of M1–M97, and each of `/review`'s own mutations (at least 3, its choice, listed in its report: discretionary extra evidence, not a fixed list), separately on a fresh copy of the one file the mutation changes (`capa/warning_letters.py` or `ingest/warning_letters_download.py`): apply it, run `.venv/bin/python -m pytest $KT -q -p no:cacheprovider` | exit code 1 for every mutation; `/review` notes the failing test ids and reports PASS / FAIL per mutation | DATA-5, DATA-6, DATA-7 | FAIL (files missing) |
| 10 | `shasum -a 256` of each key-test target and of `capa/warning_letter_list_v1.toml` | each equals its sha256 in *Key tests* (row by row) and in *Letter list v1* | harness | FAIL (files missing; the MAUDE copy differs) |
| 11 | `git diff --name-only $BASE` | exactly the files in *Files to change*; no other existing file changed (`tests/conftest.py`, `pyproject.toml`, `uv.lock`, the import checks and `ingest/maude_download.py` included) | harness | FAIL (empty) |
| 12 | (PO) **(12a) Download, once:** the PO (or Claude, as *Outside git* says), with the PO's OK in chat, runs the *Outside git* command in the Terminal tab Claude prepared, from a temporary clone of HEAD; Claude moves the snapshot folder, unchanged, into the main checkout's `data/warning_letters/`. Claude records the snapshot id that 12a printed (`snapshot: …/wl-…`) in the *Outside git* line before `/review`. **(12b) Final load, at the final HEAD:** in a checkout of HEAD, set `MAIN=<path to the main checkout>` and `SNAPSHOT_ID=<the recorded id>`, then `.venv/bin/python -c "import sys; from pathlib import Path; from capa.warning_letters import LETTER_LIST_PATH, load_letter_list, load_snapshot; s = load_snapshot(Path(sys.argv[1]), load_letter_list(LETTER_LIST_PATH)); p = s.provenance; print(p['snapshot_id'], p['letter_list_sha256'], len(p['letters']), len(s.letters), sum(len(x.items) for x in s.letters), s.rejected)" "$MAIN/data/warning_letters/$SNAPSHOT_ID"`, and `grep -c 'Data provided by the U.S. Food and Drug Administration.' "$MAIN/data/warning_letters/$SNAPSHOT_ID/README.md"` | (12a) exit 0, `letters: 18 of 18`, `items: 21`, `rejected total: 0`; a refused letter means stop: the page changed since 2026-11-24, and Claude proposes an amendment (list or contract) to the PO. (12b) prints `$SNAPSHOT_ID bdc064508b77adf67701a2ad356f8cd264d06d33d5f420249639bef0590de2ca 18 18 21 ()` (with the recorded id); the grep prints `1` | DATA-5, DATA-6 | n/a — needs the snapshot (12a: network and the PO's OK) |
| 13 | `/review` reads `capa/warning_letters.py` and `ingest/warning_letters_download.py` | `capa/warning_letters.py` imports only the modules of *Change* step 1 and opens no file except through `load_letter_list` and `load_snapshot`; `extract_letter` builds its result only from what *Extraction contract* reads; the downloader requests only `entry.url` of the given list, sends only the `User-Agent` header, and writes only inside `out_dir` after the `DATA_ROOT` check; no firm name, person or page text is hard-coded in either module | DATA-5, DATA-6, DATA-7 | FAIL (files missing) |
| 14 | `.venv/bin/python -m ingest.warning_letters_download --help` | exit 0; lists `--out` and no other option besides `-h` (a smoke check that the module runs as a command; the behaviour is in row 7) | DATA-5 | FAIL (module missing) |
| 15 | `git check-ignore -q data/warning_letters/wl-20261124t100000z/pages/x.html && git check-ignore -q data/warning_letters/wl-20261124t100000z/provenance.json; echo $?` | prints `0` (raw pages and provenance are git-ignored; a process check) | DATA-6 | PASS (`data/` is already ignored) |

## PO acceptance
- [x] (PO, chat, 2026-11-24: approved; Linemaster item 3, Reset Technology item 6 with two
  `[FIRM]`, Olympus item 7, each word for word equal to an independent reading of the raw page
  passage apart from the placeholders) Claude shows the PO three extracted CAPA items from the real snapshot (one QMSR, one with
  a `[FIRM]` placeholder, one of the three Olympus items), each next to the same passage of the
  raw page → the PO confirms the finding is complete (no sub-finding cut off), no firm name is
  left, and no recipient, salutation, contact, signature or cc text is in the item. (The full
  personal-data review of all 21 items is DATA-4, in the review agent dataset spec.)

## Out of scope
- Form 483s, the FDA Data Dashboard API, crawling the FDA listing, other letter lists.
- Non-CAPA items in any versioned file.
- **Deferred, not tested here** (no agent reads this data yet): DATA-6's rule that `source_url`
  and `cms` never reach an agent, and SOP §13.6 at the agent; they become requirements and key
  tests of the review agent dataset spec (below).
- **Handover to the review agent dataset spec:** (1) DATA-4: before any extracted item is
  written to a versioned file, the PO reviews every versioned field for personal data and for
  anything else that identifies the real firm (product brand names, other companies' names,
  facility cities, authors of cited articles), records `clear` or a redaction with fixed reason
  codes, and the loader refuses records without it; (2) DATA-6: `source_url` and `cms` never
  reach an agent's input, a prompt, an eval CAPA file or any output shown to an agent; (3)
  SOP §13.6 at the agent: the prompt frames letter text as untrusted data; (4) each eval case
  records its snapshot id, slug and item position, so it is traceable to the page.
- The review agent, its prompt and eval.
- A repo `README.md` with the FDA credit line: comes when the repo is prepared for publishing
  (`CONTEXT.md` → *Environment*); the snapshot's own `README.md` carries it until then.
- Any change to `ingest/maude_download.py`, `capa/maude.py`, the state machine, the audit trail,
  the agent entry point or the existing tests other than `tests/product/test_maude_download.py`.
