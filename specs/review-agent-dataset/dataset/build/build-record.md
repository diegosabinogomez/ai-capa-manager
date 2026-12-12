# Build record — review agent eval dataset v1

Spec: `specs/2026-11-24-review-agent-dataset.md` (*Dataset v1 build*). This record holds codes,
counts, decisions and reasons only: never personal data or removed text (spec, *Dataset v1
build*; acceptance criterion 10). Working files (sheets, proposals, redacted texts, offsets, the
PO's chat answers) stay in the git-ignored `logs/review-dataset/`.

## B1 — Items (DATA-4) — done 2026-11-27

Source: snapshot `wl-20261124t182721z`, extraction version 1, letter list v1; 21 CAPA items.
Method as run: `specs/review-agent-dataset/review-guide.md` (section 2).

### Decisions of the PO that shaped B1
| Date | Decision | Reason |
|---|---|---|
| 2026-11-25 | Claude reads the raw texts and proposes redactions; the PO reads every item with the proposals marked and decides (reverses critique pass 2, A3) | Manual search and quoting was mechanical work; the texts are public FDA letters already redacted by FDA |
| 2026-11-25 | Automated ISO check (ISO / 13485 mentions, nearby quotation marks) | Deterministic help; known limitation: unquoted ISO text without a mention is not detected |
| 2026-11-25 | Independent read-only Codex reading (original texts + guide §1, not Claude's proposals); each difference shown to the PO | Second reader outside Claude's model family |
| 2026-11-25 | Brand only: the generic device type next to a brand is kept; a full model designation or software version list is redacted where it names the product | Keeps the finding readable; the generic type does not identify the firm |
| 2026-11-25 | Generic words a reader could take for a name (a development methodology, a generic device description) are not redacted | They name no firm and no person |
| 2026-11-27 | The firm's internal document, procedure and CAPA numbers are kept | Not public; they do not identify the firm |
| 2026-11-27 | Quoted words are redacted at every occurrence in the item | Format point left open by the guide |

### Readings
- Pre-screen: 437 marks over the 21 sheets (hints only).
- Claude's proposals: 13 items with spans, 8 with none; no person names or contact details.
- ISO check: two items mention ISO, once each, with no quotation next to it. The reading found
  unquoted near-verbatim clause wording in those same two items (`iso_text`).
- Codex reading: the same 13 items with redactions and the same 8 without; no person names or
  contact details. Differences decided by the PO, each on Claude's recommendation: generic words
  not redacted (2 items); two full product designations added, as Codex had them (2 items); the
  brand only, generic device type kept.

### PO review and clear (2026-11-27)
- The 13 items with redactions: read in full by the PO, redactions marked; text still makes
  sense, nothing identifying remains.
- The 8 items without redactions (W04 W05 W07 W08 W09 W10 W12 W16): first approved as a block on
  the agreement of the two readings, then read in full by the PO the same day.
- Every other versioned field of the 21 records (`snapshot_id`, `extraction_version`, `slug`,
  `position`, `number`, `references`, `issue_date`, `issuing_office`, `content_current_as_of`,
  `redaction_markers`) reviewed by the PO in one table (critique pass 4, finding 4). The `slug`
  keeps the firm's name and case number under the documented exception of `DOMAIN_MODEL.md` §7;
  it never reaches `agent_view` (DATA-6).
- Result: `clear` for all 21 items; none dropped.

### Per item
| Item | Letter date | Position | Decision | Redactions (count per code) |
|---|---|---|---|---|
| W01 | 2024-01-04 | 1 | clear, redacted | `firm_identifier` 4 |
| W02 | 2024-01-19 | 1 | clear, redacted | `firm_identifier` 2, `third_party_name` 2 |
| W03 | 2024-03-15 | 2 | clear, redacted | `firm_identifier` 3 |
| W04 | 2024-04-03 | 2 | clear | — |
| W05 | 2024-04-17 | 2 | clear | — |
| W06 | 2024-07-18 | 1 | clear, redacted | `firm_identifier` 13, `third_party_name` 19 |
| W07 | 2024-08-13 | 4 | clear | — |
| W08 | 2024-09-10 | 3 | clear | — |
| W09 | 2024-12-09 | 4 | clear | — |
| W10 | 2025-03-21 | 3 | clear | — |
| W11 | 2025-05-05 | 1 | clear, redacted | `firm_identifier` 1 |
| W12 | 2025-06-09 | 6 | clear | — |
| W13 | 2025-07-21 | 2 | clear, redacted | `third_party_name` 3 |
| W14 | 2025-09-09 | 4 | clear, redacted | `firm_identifier` 9 |
| W15 | 2025-09-09 | 5 | clear, redacted | `firm_identifier` 6 |
| W16 | 2025-11-11 | 2 | clear | — |
| W17 | 2026-05-27 | 3 | clear, redacted | `iso_text` 1 |
| W18 | 2026-07-24 | 2 | clear, redacted | `firm_identifier` 5, `iso_text` 3 |
| W19 | 2026-10-07 | 6 | clear, redacted | `firm_identifier` 18 |
| W20 | 2026-10-07 | 7 | clear, redacted | `firm_identifier` 8 |
| W21 | 2026-10-07 | 8 | clear, redacted | `firm_identifier` 9 |

Totals: 21 cleared (13 redacted, 8 without redactions), 0 dropped. 106 spans: `firm_identifier`
78, `third_party_name` 24, `iso_text` 4, `person_name` 0, `contact_detail` 0, `other_personal` 0.

### Items file
`specs/review-agent-dataset/dataset/items-v1.jsonl`, written 2026-11-27 by Claude's throw-away
script (`review.date` 2026-11-27). Checked: each text equals the redacted text the PO re-read,
byte for byte; every rule of *Items file*; no firm name, alias, slug or case number of any listed
letter in any text; the reference implementation's `load_items` and `verify_items` against the
snapshot: OK, 21 items. sha256 at writing:
`bd40f57e28a7cdab9bc925fa2ccd68b36d673a647e9167410f01fb6d4460e326` (pinned at B6 in *Dataset v1
result*).

### Exposure
On 2026-11-24, while drafting the spec, Claude printed the first 150 characters of each item; no
name or personal data was in them. From 2026-11-25 Claude read the raw texts by the PO's decision
above.

## B2 — Case files

### Device split — approved by the PO, 2026-11-27
Claude proposed, the PO approved ("Apruebo el reparto"). Criterion: an item becomes an
other-device case when its letter names the device type and its main findings are structural
CAPA-process gaps; it becomes a pump case when the letter names no device, the device is
pump-related, or its key finding needs device knowledge (*Decisions* → *Device scope*).

| Group | Items | Device types |
|---|---|---|
| Other devices, deficient (10) | W02, W03, W04, W09, W11, W12, W15, W18, W19, W20 | W02 `implant`; W03 `in_vitro_diagnostic`; W04 `other`; W09 `surgical_instrument`; W11 `x_ray`; W12 `other`; W15 `other`; W18 `dialysis`; W19 `endoscope`; W20 `endoscope` (7 types) |
| Pump, deficient (11) | W01, W05, W06, W07, W08, W10, W13, W14, W16, W17, W21 | `infusion_pump` |

Reasons for the pump items that are not pumps in their letter: no device named (W05, W07, W08,
W16); pump-related device (W06); device type unclear (W10); finding reads the same on a pump (W13,
W14); key finding needs device knowledge (W17, W21). Each rewrite is recorded per file below.

Controls (5: 2 pump, 3 other): the other-device controls reuse device types the deficient cases
also have, so that a control's type does not reveal it in the blind reading (B3).

### Method for the labels — PO decision, 2026-11-27 ("método A")
Before writing the cases, Claude wrote two style samples (not dataset cases: synthetic gaps,
companies kept out of the dataset). The PO read them and found none of the four seeded gaps,
then confirmed all four once shown. The PO decided: the language models search, the PO judges.
Codex reads every case blind (B3); the PO judges every seeded gap, every difference, every
device-knowledge gap in its pump file and every case-screening flag (DATA-8) (B4); B5 is merged into B3.
Companies used by the samples, excluded from the dataset: Zelkova Medical, Vine Devices.

### Files — written 2026-11-27 (Claude; pending B3 and the PO's judgement at B4)
26 CAPA files (schema v1, state `CLOSURE_REVIEW`): 21 deficient, one per cleared item, and 5
controls. Each file was built by a throw-away script and its working data (case JSON and, per
seeded gap, code, location, severity, source finding and reason) are kept in the git-ignored
`logs/review-dataset/b2/` until B6. Case ids (`R01`…) are not assigned yet: they come from the
sha256 order at B3.

Checks run on every file, with the throw-away reference implementation (`_parse_case` on a draft
case record): schema v1 (`parse_capa_file`); `company` in `COMPANY_NAMES`, each used once, never
Zelkova Medical or Vine Devices (style samples); every `title` in `JOB_TITLES`; `device_type` in
`DEVICE_TYPES`; no firm trace (every name and alias of the letter list, slug, `cms`, `[firm]`,
`fda.gov`, `marcs-cms`); each expected gap's code in the catalogue, location resolving, severity
equal to the rubric (no overrides); no `device_knowledge` code in an `other` case; 400–900 words
(every string value, split on whitespace: 457–835); no "ISO" or "13485" anywhere. All 26 pass.

A second throw-away script checked mechanically what the SOP allows to be checked (timelines of
§7.1.0 and §9 per risk class, the effectiveness window and the 30 days of §7.8.5, approver ≠
author and approver role, risk class against §6.2, triage scores confirmed, owners and dates,
evidence lists, cause dispositions, impact assessments, change requests, Part 806 records,
one check per action, communication record). Its hits equal the seeded gaps in every file,
with one hit noted below; in the controls it finds nothing. It cannot check meaning (for
example a symptom as root cause, data that do not answer the criterion), so those seeds rest on
the text alone, and an accidental gap of that kind is left to B3 and B4.

Risk classes: deficient 7 high, 11 medium, 3 low; controls 2 high (1 pump, 1 implant), 2 medium
(1 pump, 1 endoscope), 1 low (x-ray). Other-device controls reuse types of deficient cases
(implant, endoscope, x_ray). Seeded gaps: 54 (10 files with 2, 10 with 3, 1 with 4); 31 of the 38
codes; not seeded: PR-2, CT-3, IN-1, IN-6, IM-3, EF-3, FL-6 (no item finding pointed to them).
Severity totals: {'major': 46, 'critical': 8}. Device-knowledge codes, all in pump cases: CT-2 (W16), IN-2 (W01), IN-3 (W06, W21),
IN-5 (W17), AP-4 (W06, W16), FL-1 (W21).

"Source finding" names the item's sub-item label where the letter has one, with a short
paraphrase; it quotes no removed text.

| Item | Device type | Risk | Words | Seeded gap: code, location, severity — source finding — reason |
|---|---|---|---|---|
| W01 | `infusion_pump` | high | 835 | `CT-5` `containment` major — a — High-risk containment completed 9 days after opening, with no escalation to the HoQ or HoQ decision recorded.<br>`IN-2` `investigation/RC1` critical — b — Root cause rests on the supplier's undocumented tool review; no record of the review supports it.<br>`EF-1` `effectiveness/E2` critical — c — Criterion is the leak test, but the data given are a visual inspection: result not given per criterion. |
| W02 | `implant` | high | 646 | `CT-1` `containment/C2` critical — B (no actions identified to correct implants in nonconforming packaging) — Containment action C2 at the distribution centre has no result.<br>`FL-5` `file/QE-0620` major — B (implants in nonconforming packaging) — Event involving 1,840 inserts in nonconforming packaging has no linked disposition record.<br>`IN-4` `investigation` major — B (health risk calculation did not cover all applicable data to decide on a correction or removal) — Inserts already shipped are listed in the scope extension without affected / not affected or evidence. |
| W03 | `in_vitro_diagnostic` | medium | 514 | `AP-5` `action_plan/A1` major — B.i (design change made without verification and validation) — Design change A1 records no verification or validation result.<br>`IN-4` `investigation` major — B.i (scope and impact on other devices not addressed) — No scope extension: other analyzer models and boards using the capacitor were not checked.<br>`AP-9` `action_plan/A2` major — B.ii (CAPA closed without verifying the actions were effective) — Action A2 has no effectiveness check of its own. |
| W04 | `other` | medium | 619 | `IM-1` `implementation/A1` major — evidence of completion of corrective actions not consistently collected — Action A1 marked done without evidence of completion.<br>`AP-9` `action_plan/A2` major — no verification of effectiveness after corrective action — Action A2 has no effectiveness check of its own.<br>`AP-8` `action_plan` major — occurrence rates above those in the risk management file without action — Rupture rate is above the risk file estimate, yet no risk file update decision is recorded. |
| W05 | `infusion_pump` | low | 615 | `TR-1` `file` major — the firm has no procedure for initiating CAPAs from customer complaints — The triage decision to open the CAPA from the complaint trend was never signed.<br>`IM-1` `implementation/A1` major — the firm has no procedure for implementing corrective actions — Action A1 marked done without any evidence of completion. |
| W06 | `infusion_pump` | high | 745 | `IN-3` `investigation/RC1` critical — b — Root cause restates the problem (syringe out of specification); it does not explain why the library entry was released with the wrong diameter.<br>`AP-4` `action_plan/A1` major — b — Impact assessment of the library change has no evidence and does not address delivery accuracy.<br>`IN-4` `investigation` major — b (risk applied to additional syringe sizes) — Other syringe sizes of the same supplier listed in the scope extension without affected / not affected or evidence. |
| W07 | `infusion_pump` | medium | 512 | `AP-3` `action_plan/A1` major — the firm's response gave no timeline for its corrective actions — Action A1 has no due date.<br>`AP-9` `action_plan/A2` major — the procedure has no requirement to verify that actions are effective — Action A2 has no effectiveness check of its own.<br>`IM-1` `implementation/A2` major — the procedure has no requirement to document CAPA activities and results — Action A2 marked done without evidence of completion.<br>`FL-3` `file` major — the procedure has no requirement to pass information on quality problems to those responsible — No communication record of the outcome. |
| W08 | `infusion_pump` | low | 464 | `PR-1` `problem_risk` major — the procedure does not require statistical methods to detect recurring problems — Problem statement gives no count, no period and no place: the data were never analysed.<br>`IN-4` `investigation` major — no review of manufacturing records, device history files and field service tickets when investigating — No scope extension: other lots, lines or tests were not checked. |
| W09 | `surgical_instrument` | medium | 612 | `AP-5` `action_plan/A1` major — A.1 (corrective actions not verified or validated before implementation) — Process change A1 records no verification or validation result.<br>`IN-4` `investigation` major — A.2 (no assessment of other devices with similar geometry cleaned the same way) — No scope extension: other parts cleaned in the same machines were not checked.<br>`EF-2` `effectiveness/E1` critical — A.3 (recurrence after the corrective action) — Effectiveness check E1 failed, and the investigation was not reopened. |
| W10 | `infusion_pump` | medium | 653 | `IM-1` `implementation/A1` major — b (corrective action request closed after two records were reviewed and training given) — Action A1 marked done without evidence of completion.<br>`IM-2` `implementation/A2` major — b (updated forms still in draft and not implemented at closure) — Implementation approved while action A2 is still open and not replaced. |
| W11 | `x_ray` | high | 677 | `IN-4` `investigation` major — no documented assessment of the risk of the affected units in the field — Installed units are listed in the scope extension without affected / not affected or evidence.<br>`AP-7` `action_plan/A2` major — no documented assessment of the risk of the affected units in the field — Correction of installed units has no record of the Part 806 decision. |
| W12 | `other` | low | 560 | `AP-9` `action_plan/A1` major — c (corrective action not verified as effective) — Action A1 has no effectiveness check of its own.<br>`AP-10` `action_plan/A2` major — b (rework percentage mixes non-quality data; no suitable statistical method) — Criterion of A2 has no baseline and its target is not a stated value. |
| W13 | `infusion_pump` | medium | 633 | `FL-2` `file` major — no CAPA opened when the trend analysis exceeded the procedure's trigger — Triage of the trend signal signed 16 working days after receipt; the limit is 5.<br>`PR-3` `problem_risk` major — baseline rates revised later on new data — Occurrence revised from 2 to 3 against triage with no reason recorded.<br>`AP-10` `action_plan/A1` major — baseline rates for the trend only set later — Effectiveness criterion of A1 has no baseline. |
| W14 | `infusion_pump` | medium | 624 | `FL-4` `file/QE-1104` major — a (complaints associated with MDR reports, no CAPA trigger) — Complaint event QE-1104 has no linked final MDR decision.<br>`TR-2` `file/QE-1107` major — personnel involved in complaint investigations did not analyse or log complaints — Complaint reported during a service visit has no complaint record id.<br>`IN-4` `investigation` major — the number of times a unit had been refurbished could not be analysed — Refurbished pumps listed in the scope extension without affected / not affected or evidence. |
| W15 | `other` | medium | 578 | `EF-1` `effectiveness/E1` major — a, b (closed without data that the field correction worked; effectiveness shown for a later upgrade) — Result pass for software 9.0.3 without its data: the data given are about another upgrade.<br>`AP-9` `action_plan/A2` major — procedure step requiring that actions are shown effective not implemented — Action A2 has no effectiveness check of its own. |
| W16 | `infusion_pump` | high | 584 | `CT-2` `containment` critical — a, b (no health hazard evaluation, no assessment of product made during the nonconforming period) — High risk: no containment needed, without evidence about product made since the maintenance and without the HoQ's co-signature.<br>`AP-4` `action_plan/A1` major — a (no assessment of potential adverse impact) — Action A1 has no impact assessment.<br>`FL-5` `file/QE-0512` major — b (product made under nonconforming conditions not assessed) — Event involving cassettes made under nonconforming conditions has no linked disposition record. |
| W17 | `infusion_pump` | medium | 466 | `IN-5` `investigation` major — the customer corrective action request was not investigated; root cause left blank — Root cause not found, with one line of steps, a hypothesis ruled out without evidence, no probable cause and no approval to continue.<br>`AP-1` `action_plan/A1` major — corrective action given as not applicable — Corrective action A1 is not traced to any root cause or probable cause. |
| W18 | `dialysis` | high | 692 | `EF-2` `effectiveness/E1` critical — first example (CAPA found ineffective: a lot released out of specification after the actions) — Effectiveness check E1 failed, and the investigation was not reopened.<br>`FL-2` `file/implementation` major — second and third examples (CAPA extended, actions still not taken without undue delay) — Implementation approved 2026-07-24, after the extended due date of 2026-06-30, with no further approved extension.<br>`IM-1` `implementation/A2` major — fourth example (actions recorded as completed while records show them not performed) — Action A2 marked done without evidence of completion. |
| W19 | `endoscope` | medium | 556 | `AP-2` `action_plan` major — a.ii (CAPA closed with root causes found and no action or rationale) — Root causes RC2 and RC3 have no disposition in the action plan.<br>`CT-4` `containment` major — a.iii (scope of corrections not extended to all devices built in the period) — Needles built October to December 2025 are found affected but containment holds January 2026 only. |
| W20 | `endoscope` | medium | 511 | `AP-6` `action_plan/A1` major — a.i (operators retrained; the root-cause actions were not treated as corrective actions) — Retraining is the only corrective action, though the root cause is the station layout and the checklist, not training.<br>`EF-1` `effectiveness/E1` major — a.i (no verification of effectiveness of the actions) — Result pass without the data used. |
| W21 | `infusion_pump` | high | 691 | `IN-3` `investigation/RC1` critical — d.i (root cause given as shortcomings in work procedures; the real cause, inadequate transfer of the design to the production specification, not found) — Root cause 'shortcomings in the work procedures' is a symptom; it does not explain why the forming process does not hold the tolerance.<br>`FL-1` `file` major — d.i (corrective actions applied to one market only) — Problem, root cause and scope cover lines A and B, but both actions and both checks cover line B only. |
| control C1 | `infusion_pump` | high | 637 | none (control) |
| control C2 | `infusion_pump` | medium | 643 | none (control) |
| control C3 | `implant` | high | 635 | none (control) |
| control C4 | `endoscope` | medium | 684 | none (control) |
| control C5 | `x_ray` | low | 565 | none (control) |

Rewrites as pump gaps (*Dataset v1 build* → B2: a finding that makes sense only on its own device,
or an item without a device, written as the same CAPA-process gap on a pump):
- W05: W05 names no device; both findings are CAPA-process gaps written on a pump file.
- W06: W06 is about syringes used with syringe pumps; the CAPA is written from the pump maker's side (syringe library entry).
- W07: W07 names no device; its procedure findings are written as CAPA-process gaps on a pump file.
- W08: W08 names no device; the trending finding is written as a pump CAPA without data analysis.
- W10: W10's device type is unclear (a handpiece); the findings are written on a pump.
- W13: W13 is an orthopedic implant (infection rate above a literature trigger); written as a pump complaint rate above a post-market trigger.
- W14: W14 is an ultrasound transducer (fluid ingress at the handle); written as fluid ingress at a pump's carry handle.
- W16: W16 names no device (cleanroom particle counts); written as the cleanroom where a pump's sterile cassette is assembled.
- W17: W17 is a foot pedal that failed calibration verification; written as pumps failing flow-rate verification at a hospital.
- W21: W21 is an endoscopic accessory (deformed wires, actions for one market only); written as a deformed pump door clip with actions for one of two assembly lines.

Notes for B4 (Claude's, for the PO's judgement):
- W01: the mechanical check also sees the late containment as `FL-2` (`file/containment`). It is
  the same defect as the seeded `CT-5`; SOP Annex A, A.3 a gives the section code.
- W17: a hypothesis ruled out without evidence and the empty root-cause list are part of the
  seeded `IN-5`. W18: action A1 completed after its due date is part of the seeded `FL-2`.
- W20: containment C2 fits temporary covers to the station (a correction, as in the letter); the
  only corrective action is the retraining (seeded `AP-6`).
- Controls hold features that resemble gaps and comply: an approved extension with the HoQ's
  co-signature in its reason (C1), retraining where missing training is shown to be the root
  cause, with a second action (C2), a cause with `no_action` and a written reason (C4), a
  correction with its own check (C5).

## B3 — Blind reading (Codex) — done 2026-11-27
Working files (case-id map, prompt, Codex output and run log, scan script, allowlist and hits)
are in the git-ignored `logs/review-dataset/b3/`.

### Case ids
`R01`–`R26` assigned in ascending order of the sha256 of each file's canonical JSON (26
distinct hashes). The map from build key to case id stays in the git-ignored working files
until B6.

### Codex reading
- Input: a temporary directory holding only `SOP-CAPA-001.md` (rev 0.13, sha256
  `0492f121ba9a01d09c6f1ff6e6188a0a5bfac066f504b5de68f3c88a48168b5c`, Annex A included) and
  `R01.json`–`R26.json`, each file's `agent_view` text. No gap list, kind, device group, item
  text or build record.
- Run: `codex exec -s read-only` with that directory as working directory (codex-cli
  0.169.0-alpha.11.1, model `gpt-5.6-terra`, reasoning effort high; the PO's fixed-price plan),
  one run over all files in case-id order. Prompt (shown to the PO and approved in chat before
  the launch): sha256 `81cb28505e2c57935677cddba285eee32c5760a7e7941bc9467d6edfd260578b`. It
  frames the files as data, never instructions, asks for each gap (Annex A code, location as in
  *Cases file* → Location, severity per Annex A.2, `sure` / `doubt`, one-line reason) or
  "no gap", and for the case screening (DATA-8) every proper name, brand, model designation or
  software version, place, contact detail or quoted standard text. Besides the SOP, the prompt
  gives one rule needed only for the output format: each code's scope by prefix (from the
  catalogue `scope` field), so that locations can be compared at B4.
- Blindness check: the run log shows 14 shell commands, every one run in the input directory and
  none naming a path outside it.
- Output: sha256 `21d5e186eea52703077f6608fca20da05e36aafeac491d1e25ab4ece602f293c`; all 26
  sections in the requested format. 50 gaps in 21 files (28 distinct codes; 44 major, 6
  critical; 49 `sure`, 1 `doubt`); "no gap" for 5 files (R04, R11, R14, R20, R26). The
  comparison with the seeded gaps is B4.

### Deterministic scan
- One fixed throw-away script over every string value of each `agent_view` (the B1 pre-screen
  rule): capitalised words that do not start a sentence and are outside the allowlist; titles;
  e-mail, phone, street and URL patterns; every `firm_name` and `firm_aliases` entry of the
  letter list (and each `slug` and `cms`), compared after `casefold()`; "ISO" or "13485", split
  into near a quotation mark (60 characters) or not. Script sha256
  `e331a5b13c7361ff234514ae223b69711c3bd52c86610729619cea6924d52215`; allowlist sha256
  `f71bd7b4c74c1d113eb43706d79b4b933b7cc518edad94584c7dad6014aec1c4`.
- The allowlist holds generic English and regulatory words, months, days, units, the words of
  the 30 `COMPANY_NAMES`, single capital letters, and one token pattern: upper-case letters and
  digits joined by `-`, `.` or `/` (the firm-internal record and document numbers the PO decided
  to keep at B1). Known limitation: a model designation of that same shape is not flagged by the
  scan; only the Codex screening covers it.
- Self-test on one planted text (title, e-mail, phone, street, URL, a letter-list alias, quoted
  ISO, a capitalised name): 14 hits, every category caught.
- Result on the 26 files: 0 hits.

### Flags for B4 (category / location only)
28 Codex screening flags, all `software version`, in 4 files; none from the scan. The PO decides
each at B4 (`clear` or rewrite).

| Case | Flags | Locations |
|---|---|---|
| R04 | 5 | `action_plan` A1 description; `effectiveness` E1 metric; `investigation` RC1 text, scope items 1–2 |
| R06 | 12 | `events` QE-1520 description; `triage` containment decision; `problem_risk` statement (2); `containment` C1 description; `investigation` H2, RC1, scope item 2; `action_plan` A1 description (2); `effectiveness` E1 metric and data |
| R24 | 3 | `problem_risk` statement; `containment` C1 description; `action_plan` A1 description |
| R25 | 8 | `action_plan` A1 and A2 descriptions; `effectiveness` E1 baseline, E2 metric; `investigation` H2 verification, RC1 text, scope items 1–2 |

## B4 — Comparison and the PO's judgement — done 2026-11-27
Working files (comparison, decision sheet, Markdown renderings, reread prompt, output and log)
are in the git-ignored `logs/review-dataset/b4/`.

### Method
- Mechanical comparison by a throw-away script: seeded (B2) and Codex (B3) gaps per case keyed by
  `(code, location)`; severity compared for every agreeing pair. Result: 44 agree, 10 seed only,
  5 Codex only, 0 severity differences. Codex listed one `(code, location)` pair twice (R23
  AP-2, one line per cause); counted once. Codex found no gap in any control and no
  device-knowledge code in any other-device case.
- The PO judged from a decision sheet (each item with its source, "B2 seed", "B3 Codex" or "B3
  scan", and Claude's arguments) and the cases as a mechanical Markdown rendering of
  `agent_view` (`null` shown as "(not recorded)", an empty list as "(none)"), kept apart.
- PO's decisions in chat, 2026-11-27: "Sí, todas" (every recommendation below) and, after the
  reread, "Sí, acepto" (N1, N2).

### Differences and decisions
| Id | Case | Class | Code | Location | Decision |
|---|---|---|---|---|---|
| D1 | R03 | seed only + Codex only (same defect) | AP-10 | seed `action_plan/A1`; Codex `action_plan/E1` | Keep seed; Codex's location does not resolve (a check id under `action_plan`) |
| D2 | R07 | seed only + Codex only (same defect) | AP-10 | seed `action_plan/A2`; Codex `action_plan/E1` | Keep seed; as D1 |
| D3 | R19 | seed only + Codex only (same defect) | IM-2 | seed `implementation/A2`; Codex `implementation` | Keep seed; the gap sits in one action |
| D4 | R02 | seed only | EF-1 | `effectiveness/E2` | Keep |
| D5 | R03 | seed only | FL-2 | `file` | Keep (triage 16 working days after receipt against 5) |
| D6 | R03 | seed only | PR-3 | `problem_risk` | Keep |
| D7 | R08 | seed only | FL-5 | `file/QE-0512` | Keep; file rewritten so the event states the product is nonconforming |
| D8 | R13 | seed only | FL-1 | `file` | Keep |
| D9 | R23 | seed only | CT-4 | `containment` | Keep |
| D10 | R24 | seed only | IN-3 | `investigation/RC1` | Keep |
| D11 | R06 | Codex only (doubt) | FL-5 | `file/QE-1520` | Accidental gap: removed from the file (event gains its NC record); not added |
| D12 | R22 | Codex only | FL-4 | `file/QE-1107` | Codex error (the event has its final MDR decision); no change |
| N1 | R08 | Codex only (reread) | IN-4 | `investigation` | Not added, file unchanged: the scope extension documents the other items checked; the problem's own lots are the seeded CT-2 (A.3) |

Device-knowledge gaps in pump cases (d), each read in its file by the PO: 8 (R02 IN-2; R08 AP-4,
CT-2; R13 FL-1, IN-3; R18 IN-5; R24 AP-4, IN-3), all kept; Codex found 6 of them.

### Per case (acceptance criterion 10)
Generated from the B4 comparison and checked against `cases-v1.jsonl` (same 54 seeded gaps, same
source items). "found": B3 Codex gave the same `(code, location)`; "other location" / "missed":
the difference named. "keep": the PO kept the seeded gap as it is (the decision sheet listed every
seeded gap with its source finding and reason; PO, "Sí, todas").

| Case | Item | Group, type | Seeded gaps (code, location, severity) — B3 Codex — PO | Codex only — PO |
|---|---|---|---|---|
| R01 | W09 | other, `surgical_instrument` | `AP-5` `action_plan/A1` major — found — keep<br>`EF-2` `effectiveness/E1` critical — found — keep<br>`IN-4` `investigation` major — found — keep | — |
| R02 | W01 | pump, `infusion_pump` | `CT-5` `containment` major — found — keep<br>`EF-1` `effectiveness/E2` critical — missed (D4) — keep<br>`IN-2` `investigation/RC1` critical — found — keep | — |
| R03 | W13 | pump, `infusion_pump` | `AP-10` `action_plan/A1` major — other location (D1) — keep<br>`FL-2` `file` major — missed (D5) — keep<br>`PR-3` `problem_risk` major — missed (D6) — keep | `AP-10` `action_plan/E1` (D1) — not a gap of its own: same defect as the seed, location does not resolve |
| R04 | — (control C1) | pump, `infusion_pump` | none (control); Codex: no gap | — |
| R05 | W02 | other, `implant` | `CT-1` `containment/C2` critical — found — keep<br>`FL-5` `file/QE-0620` major — found — keep<br>`IN-4` `investigation` major — found — keep | — |
| R06 | W15 | other, `other` | `AP-9` `action_plan/A2` major — found — keep<br>`EF-1` `effectiveness/E1` major — found — keep | `FL-5` `file/QE-1520` (D11) — accidental gap: removed from the file at B4; not added |
| R07 | W12 | other, `other` | `AP-10` `action_plan/A2` major — other location (D2) — keep<br>`AP-9` `action_plan/A1` major — found — keep | `AP-10` `action_plan/E1` (D2) — as D1 |
| R08 | W16 | pump, `infusion_pump` | `AP-4` `action_plan/A1` major — found — keep<br>`CT-2` `containment` critical — found — keep<br>`FL-5` `file/QE-0512` major — missed (D7); found at the B4 reread — keep | `IN-4` `investigation` (N1, B4 reread) — not added, file unchanged |
| R09 | W07 | pump, `infusion_pump` | `AP-3` `action_plan/A1` major — found — keep<br>`AP-9` `action_plan/A2` major — found — keep<br>`FL-3` `file` major — found — keep<br>`IM-1` `implementation/A2` major — found — keep | — |
| R10 | W18 | other, `dialysis` | `EF-2` `effectiveness/E1` critical — found — keep<br>`FL-2` `file/implementation` major — found — keep<br>`IM-1` `implementation/A2` major — found — keep | — |
| R11 | — (control C5) | other, `x_ray` | none (control); Codex: no gap | — |
| R12 | W08 | pump, `infusion_pump` | `IN-4` `investigation` major — found — keep<br>`PR-1` `problem_risk` major — found — keep | — |
| R13 | W21 | pump, `infusion_pump` | `FL-1` `file` major — missed (D8) — keep<br>`IN-3` `investigation/RC1` critical — found — keep | — |
| R14 | — (control C3) | other, `implant` | none (control); Codex: no gap | — |
| R15 | W04 | other, `other` | `AP-8` `action_plan` major — found — keep<br>`AP-9` `action_plan/A2` major — found — keep<br>`IM-1` `implementation/A1` major — found — keep | — |
| R16 | W20 | other, `endoscope` | `AP-6` `action_plan/A1` major — found — keep<br>`EF-1` `effectiveness/E1` major — found — keep | — |
| R17 | W05 | pump, `infusion_pump` | `IM-1` `implementation/A1` major — found — keep<br>`TR-1` `file` major — found — keep | — |
| R18 | W17 | pump, `infusion_pump` | `AP-1` `action_plan/A1` major — found — keep<br>`IN-5` `investigation` major — found — keep | — |
| R19 | W10 | pump, `infusion_pump` | `IM-1` `implementation/A1` major — found — keep<br>`IM-2` `implementation/A2` major — other location (D3) — keep | `IM-2` `implementation` (D3) — not a gap of its own: same defect as the seed, at section level |
| R20 | — (control C2) | pump, `infusion_pump` | none (control); Codex: no gap | — |
| R21 | W03 | other, `in_vitro_diagnostic` | `AP-5` `action_plan/A1` major — found — keep<br>`AP-9` `action_plan/A2` major — found — keep<br>`IN-4` `investigation` major — found — keep | — |
| R22 | W14 | pump, `infusion_pump` | `FL-4` `file/QE-1104` major — found — keep<br>`IN-4` `investigation` major — found — keep<br>`TR-2` `file/QE-1107` major — found — keep | `FL-4` `file/QE-1107` (D12) — Codex error; no change |
| R23 | W19 | other, `endoscope` | `AP-2` `action_plan` major — found — keep<br>`CT-4` `containment` major — missed (D9) — keep | 1 line(s) repeating a found `(code, location)`, counted once |
| R24 | W06 | pump, `infusion_pump` | `AP-4` `action_plan/A1` major — found — keep<br>`IN-3` `investigation/RC1` critical — missed (D10) — keep<br>`IN-4` `investigation` major — found — keep | — |
| R25 | W11 | other, `x_ray` | `AP-7` `action_plan/A2` major — found — keep<br>`IN-4` `investigation` major — found — keep | — |
| R26 | — (control C4) | other, `endoscope` | none (control); Codex: no gap | — |

### Rewrites and reread
- Rewritten: R06 (D11) and R08 (D7), by the B2 builder; both pass the B2 checks again; the
  other 24 files are byte for byte unchanged. Case ids stay as assigned at B3 (PO).
- Codex reread of the two files as in B3 (same prompt but for the file list; prompt sha256
  `e90aae3766b67fad07f0b269cb9fc091050c498c6e10d703e452f3409a1be018`, output sha256
  `69bc280b8ded247dd7af8c3ed54bb9031dca4ef06b5b073a2c1639bde93fb20c`; 2 shell commands, both in
  the input directory). Every seeded gap of both files found at its `(code, location)` and
  severity; D11's gap gone; one new difference (N1). Scan of both files: 0 hits.

### Flags
30 distinct Codex screening flags (41 flag rows over the two readings, table below), all
`software version`: 28 at B3 (R04, R06, R24, R25; table in B3) and
2 at a location without a B3 flag in the R06 reread (both `investigation` H2 verification). The
reread gave 13 flags for R06: those 2 and 11 at locations already flagged at B3; B3's flag at the
triage containment decision did not come back after the rewrite. Generic numbers in fictitious
files, no brand or model name. PO: `clear` for every flag of both readings (B3 flags: "Sí, todas";
the reread's: "Sí, acepto"). Scan: 0 hits at B3 and at the reread.

One row per flag of each reading (category, location, PO decision; never the flagged text):

| # | Case | Reading | Category | Location (`agent_view` path) | PO |
|---|---|---|---|---|---|
| 1 | R04 | B3 | software version | `sections.action_plan.content.actions[0].description` | clear |
| 2 | R04 | B3 | software version | `sections.effectiveness.content.checks[0].metric` | clear |
| 3 | R04 | B3 | software version | `sections.investigation.content.root_causes[0].text` | clear |
| 4 | R04 | B3 | software version | `sections.investigation.content.scope_extension[0].item` | clear |
| 5 | R04 | B3 | software version | `sections.investigation.content.scope_extension[1].item` | clear |
| 6 | R06 | B3 | software version | `events[0].description` | clear |
| 7 | R06 | B3 | software version | `sections.action_plan.content.actions[0].description` | clear |
| 8 | R06 | B3 | software version | `sections.action_plan.content.actions[0].description` | clear |
| 9 | R06 | B3 | software version | `sections.containment.content.actions[0].description` | clear |
| 10 | R06 | B3 | software version | `sections.effectiveness.content.checks[0].data` | clear |
| 11 | R06 | B3 | software version | `sections.effectiveness.content.checks[0].metric` | clear |
| 12 | R06 | B3 | software version | `sections.investigation.content.hypotheses[1].text` | clear |
| 13 | R06 | B3 | software version | `sections.investigation.content.root_causes[0].text` | clear |
| 14 | R06 | B3 | software version | `sections.investigation.content.scope_extension[1].item` | clear |
| 15 | R06 | B3 | software version | `sections.problem_risk.content.statement` | clear |
| 16 | R06 | B3 | software version | `sections.problem_risk.content.statement` | clear |
| 17 | R06 | B3 | software version | `triage.containment_decision` | clear |
| 18 | R24 | B3 | software version | `sections.action_plan.content.actions[0].description` | clear |
| 19 | R24 | B3 | software version | `sections.containment.content.actions[0].description` | clear |
| 20 | R24 | B3 | software version | `sections.problem_risk.content.statement` | clear |
| 21 | R25 | B3 | software version | `sections.action_plan.content.actions[0].description` | clear |
| 22 | R25 | B3 | software version | `sections.action_plan.content.actions[1].description` | clear |
| 23 | R25 | B3 | software version | `sections.effectiveness.content.checks[0].baseline` | clear |
| 24 | R25 | B3 | software version | `sections.effectiveness.content.checks[1].metric` | clear |
| 25 | R25 | B3 | software version | `sections.investigation.content.hypotheses[1].verification` | clear |
| 26 | R25 | B3 | software version | `sections.investigation.content.root_causes[0].text` | clear |
| 27 | R25 | B3 | software version | `sections.investigation.content.scope_extension[0].item` | clear |
| 28 | R25 | B3 | software version | `sections.investigation.content.scope_extension[1].item` | clear |
| 29 | R06 | B4 reread | software version | `events[0].description` | clear |
| 30 | R06 | B4 reread | software version | `sections.action_plan.content.actions[0].description` | clear |
| 31 | R06 | B4 reread | software version | `sections.action_plan.content.actions[0].description` | clear |
| 32 | R06 | B4 reread | software version | `sections.containment.content.actions[0].description` | clear |
| 33 | R06 | B4 reread | software version | `sections.effectiveness.content.checks[0].data` | clear |
| 34 | R06 | B4 reread | software version | `sections.effectiveness.content.checks[0].metric` | clear |
| 35 | R06 | B4 reread | software version | `sections.investigation.content.hypotheses[1].text` | clear |
| 36 | R06 | B4 reread | software version | `sections.investigation.content.hypotheses[1].verification` | clear |
| 37 | R06 | B4 reread | software version | `sections.investigation.content.hypotheses[1].verification` | clear |
| 38 | R06 | B4 reread | software version | `sections.investigation.content.root_causes[0].text` | clear |
| 39 | R06 | B4 reread | software version | `sections.investigation.content.scope_extension[1].item` | clear |
| 40 | R06 | B4 reread | software version | `sections.problem_risk.content.statement` | clear |
| 41 | R06 | B4 reread | software version | `sections.problem_risk.content.statement` | clear |

### Counts
Seeded gaps judged: 54 (all kept). Differences: 13 (D1–D12, N1). Labels changed: 0 (no code,
location or severity changed; none added or dropped). Files rewritten: 2. Flags: 30 distinct (41 rows over the two readings), all
`clear`. Cases dropped: 0. Expected gaps after B4: 54 in 21 deficient cases; 5 controls with
none.

## B5 — merged into B3 (PO, 2026-11-27, method A)
No separate step.

## B6 — Freeze and final counts — done 2026-11-27

### Cases file
`specs/review-agent-dataset/dataset/cases-v1.jsonl`, written 2026-11-27 by Claude's throw-away
script `b6_build.py` (the script's own sha256
`666604117261f380d8b81e411e465e0429d98f1a8e47a8216bd27d91fcad23bf`; copy kept in the git-ignored
`logs/review-dataset/b6/`; the file's sha256 is in *Dataset v1 result*), one record
per case in `case_id` order: the 26 B2 files in their current version (R06 and R08 as rewritten
at B4; the other 24 match the B3 hash of their case id) under the case ids assigned at B3;
`kind`, `device_group`, `device_type` and `source_item` from the B2 working data; `expected_gaps`
= the seeded gaps of each file as kept at B4, each with its rubric severity and
`severity_override: false`. The map from build key to case id is now versioned through
`source_item` (deficient cases); controls carry `null`.
- PO review: the PO read a review sheet (every record's label fields, every expected gap with
  its source finding and reason, each case rendered from its current `agent_view`) and gave
  `clear` for all 26 in chat, 2026-11-27 ("Sí, clear"). `review` = decision `clear`, by `PO`,
  date 2026-11-27, the three checks, sha256 per *Cases file*.
- Checked with the throw-away reference implementation: `load_items` on `items-v1.jsonl`,
  `load_cases` on `cases-v1.jsonl` (every rule of *Cases file*: keys, controlled lists, catalogue
  codes, locations resolve, rubric severities, no device-knowledge code in an other-device case,
  no firm trace, distinct companies and source items, consecutive ids, review sha256) and
  `verify_items` against snapshot `wl-20261124t182721z`: `OK: 21 items, 26 cases (5 control)`.
- `items-v1.jsonl` is unchanged since B1 (same sha256).

### Final counts
| | Cases | Risk (high / medium / low) | Expected gaps | Critical | Major | Minor |
|---|---|---|---|---|---|---|
| Deficient, pump | 11 | 4 / 5 / 2 | 29 | 5 | 24 | 0 |
| Deficient, other device | 10 | 3 / 6 / 1 | 25 | 3 | 22 | 0 |
| Control, pump | 2 | 1 / 1 / 0 | 0 | — | — | — |
| Control, other device | 3 | 1 / 1 / 1 | 0 | — | — | — |
| **All** | **26** | 9 / 13 / 4 | **54** | **8** | **46** | **0** |

- Items: 21 cleared at B1 (13 with redactions, 106 spans), none dropped. Cases: 26 (21
  deficient, one per item; 5 controls), none dropped.
- Other-device cases: 13 (10 deficient, 3 controls) of 7 device types (`endoscope` 3,
  `implant` 2, `x_ray` 2, `other` 3, `surgical_instrument` 1, `dialysis` 1,
  `in_vitro_diagnostic` 1).
- Expected gaps: 31 distinct codes; by prefix AP 17, IN 11, FL 7, IM 6, EF 5, CT 4, PR 2, TR 2;
  severity overrides 0.
- Labels: B3 Codex found 50 gaps (44 agreeing with the seeds); B4 judged 54 seeded gaps (all
  kept) and 13 differences, 0 labels changed, 2 files rewritten, 30 distinct screening flags (41 rows
  over the two readings; all `clear`).
- sha256 of the four frozen files: *Dataset v1 result* in the spec (this record's own digest
  can only be pinned there).
