# Triage records its judgements — the state machine stores and enforces the SOP §6 rules

Date: 2026-12-07 · Status: DONE (merged `--ff-only` at 59caace after PO acceptance, chat,
2026-12-08, "Sí, fusiona"; approved 2026-12-08, "Sí, apruebo"; `spec/sop-risk-rules` merged into
`main` at `8caa731`, DONE at `d7fef3a`)
Critique: draft critique done (Codex, read-only, 2026-12-07, 8 findings: 3 accepted, 2 partly,
3 rejected; `specs/triage-record/critique-draft-r1.md`, verdicts in *Draft critique*); final
critique done (Codex, read-only, 2026-12-08, with key tests, reference implementation and sweep;
13 findings: 1 accepted, 4 partly, 8 rejected; `specs/triage-record/critique-final.md`, verdicts
in *Final critique*).

## Draft critique (Codex, 2026-12-07)
1. *The new form "at any date" contradicts §6.5.* **Accepted:** the new set is refused before
   2026-12-06 (`rules_not_in_force`, P3, Change 2).
2. *The cut reads the machine clock, not the signature time; near midnight they can differ.*
   **Partly accepted:** P3 now says the signing time is the trail entry's timestamp, which the
   store replay reproduces exactly, so replay cannot disagree. Matching it to the signatures'
   timestamps (taken a moment earlier by the caller) is rejected: no rule asks for it.
3. *Every 0.13 CAPA is exempt from §7.3.2, while §6.5 says a later revision uses the rules in
   force.* **Partly accepted:** stated as a known limit (P4) and out of scope. Rejected fix: a
   CAPA file schema change (it is the review agent's input, so its dataset and eval would follow);
   only old demo stores hold such CAPAs.
4. *§6.3's other branches (trend signal at low risk, no-action evidence, unknown-cause
   justification) are missing.* **Rejected for this spec:** rev 0.14 did not change them; they are
   the stubs of the backlog item *Remaining gate guards in code*. Named in *Out of scope*.
5. *A duplicate may point to a closed or cancelled CAPA.* **Rejected for this spec, noted:** a
   rule of rev 0.12, not of 0.14; proposed as an addition to *Remaining gate guards in code*.
6. *The S1 walks stop at the problem-and-risk approval after 2026-12-06.* **Accepted:** P5 now
   fixes the strategy: walks sign S1's triage with the draft's scores; a new key test shows the
   refusal with the agent's scores.
7. *The planned edges miss the matrix edges and do not isolate the floors.* **Accepted:** the
   planned key test now lists every matrix edge, each floor where only the floor decides, all
   five sources and the date edge.
8. *`capa/guards.py` and `capa/capa_file.py` should be High modules of this spec.* **Rejected:**
   they follow only from findings 3–5, which stay out of scope; neither file changes here.

## Final critique (Codex, 2026-12-08)
Numbered as in `specs/triage-record/critique-final.md` (question.finding).
- *1.1 / 6.4 — criterion 5 names `<file>` and may be skipped "if present".* **Partly accepted:**
  the command now names the file and the temp copy literally. The condition stays: `data/` is
  never committed (CLAUDE.md), so the store exists only on the PO's machine; old-form replay is
  also covered without it by the executor's `test_triage_old_form_replay.py` (criterion 4).
- *1.2 / 3.1 / 6.1 — §6.4 (a containment decision on every triage) is cited by RISK-1 but not
  enforced or tested.* **Partly accepted:** RISK-1's source is now §6.1–§6.3. §6.4 was not
  changed by rev 0.14; its guard `containment_decision_recorded` already runs on the four triage
  transitions and is one of the stubs of the backlog item *Remaining gate guards in code*
  (*Out of scope*).
- *2.1 — `TriageScores` does not enforce its own invariants.* **Rejected:** the only producer is
  `check_triage_decision`, whose every return is checked field by field by the key tests; no
  wrong behaviour is reachable, and Change 1 asks for a plain frozen dataclass.
- *2.2 — moving the triage rules after the signatures passes the key tests.* **Accepted:** new key
  test case `test_the_triage_rules_run_before_the_signatures` (each refusal of the machine table
  with a signature over other parameters still gives the triage code); hand mutation H13.
- *2.3 / 4.1 — a UI that always sends `False` for the audit answers, or maps a judgement to the
  wrong parameter, passes; `ui/app.py` should be High.* **Partly accepted:** Change 6 now asks
  the executor's form test to check, for each source, that the signed parameters equal what was
  entered. The class stays Medium: the UI's class is the streamlit-ui decision D7 with the
  backlog item *UI: raise to High before real data*; the QAM signs what the form shows.
- *3.2 — a duplicate only of an open CAPA covering the same problem is not tested.* **Rejected for
  this spec:** a rev 0.12 rule, in *Out of scope* and proposed for *Remaining gate guards in
  code* (draft critique 5).
- *3.3 / 6.2 — a 0.13 CAPA revised later under 0.14 (§6.5, second sentence) is out of scope.*
  **Rejected:** the PO decided it as a known limit (P4; draft critique 3).
- *3.4 — §7.3.2 "triage risk scores" covers more than S and O.* **Rejected:** the section keeps one
  severity and one occurrence; P4 (PO decision) reads severity as the counted S. Potential
  severity, exposure and the audit answers stay on the signed triage.
- *6.3 — §6.5 calls the old form "one severity", RISK-2 "a risk class and a rationale".*
  **Rejected:** under rev 0.13 the severity was the agent's proposal; the signed triage held only
  `risk_class` and `rationale` (the declared params on `main`), which is what RISK-2 describes and
  what replays.
- *5 and 7:* none.

## Spec-time findings (reference implementation, 2026-12-08)
Found while writing the key tests and the reference implementation (*Before approval* 4–5); each
is now in *Change* or *Key tests*. None changes a PO decision.
1. *A new field on `QualityEventRecord` changes the triage agent's input.* The runner serializes
   the whole event record into the model input (`capa/agent_runner.py`, `canonical_json({"record":
   …})`), so a `triage` field adds `"triage": null` to every triage input: the recorded S1 and S2
   answers no longer match their input (`test_prompt_history.py` fails) and the v2 eval would
   have been run on another input. **Fixed:** the scores live on the machine
   (`StateMachine.triage_scores`), and no record changes (Change 1, 3).
2. *`test_ui_labels.py` does not see the new codes.* It collects codes raised as
   `TransitionRejected`, `UiError`, `FormError` or `EventDetailsError` with a literal; the new
   codes are raised as `TriageDecisionError` and re-raised by the machine with a variable. **Fixed:**
   its replacement copy adds `TriageDecisionError` (Change 5), so a missing word fails.
3. *Eight new codes, not seven* (`rules_not_in_force` was missing from the list). **Fixed** in
   Change 5.
4. *A blank reason never reaches the §7.3.2 check through `fire`:* schema v1 refuses a blank
   `risk_change_reason` at the approval (`section_invalid`, `bad_value`, APR-1 runs first). The
   rule keeps its blank case (defence in depth); the direct key tests cover it, and the machine
   key test shows the APR-1 refusal first.
5. *S × O = 11 cannot occur* (11 is prime and S ≤ 5): the matrix edge below 12 is tested at 10
   (2 × 5) and 9 (3 × 3).
6. *The UI clock is the real clock*, so every UI test that clicks a triage now gives the scores;
   tests that sign through `ui.workflow` with a clock before 2026-12-06 keep the old form. The
   exact list of replaced key-test copies and edited executor tests is in *Key tests* and
   *Files to change*.
7. *`data/po-screens-20261205.sqlite3` no longer loads on `main`* (`replay_failed`; inside,
   `return_section` refused with `nothing_to_return`): it holds a return of a section nothing was
   saved in, which APR-2 (approval-content, merged after that store was written) now refuses. It
   fails the same way on BASE, so it is not this spec's; criterion 5 uses
   `po-acceptance-20261205` only, and a backlog item is proposed at close (keep or delete the
   store, or replay old returns as signed).

## Problem
The signed triage decision stores only a risk class typed by the QAM and a rationale
(`capa/state_machine.py`, `TRANSITIONS`, the four `triage_*` transitions). SOP rev 0.14 (spec
`sop-risk-rules`) makes the class follow from the QAM's own judgements: potential severity,
exposure, occurrence and, for an audit finding, two yes/no answers (SOP §6.1.1, §6.1.2), with two
floors at Medium (§6.2) and a direct and repeated audit finding handled as High (§6.3). Today
nothing records those judgements, nothing refuses a class that does not follow from them, and the
problem-and-risk section cannot be compared with the triage scores (SOP §7.3.2: in the 3b-1
acceptance the S1 draft said O = 3 while the triage agent proposed O = 2, and nothing noticed).

## Why now
- What this unblocks or solves now: step 2 of the live agents block (the open-work list → *Live agents
  block*; spec `sop-risk-rules` D1: "3b-2 waits for both"). Spec 3b-2 puts the triage agent live
  in the UI; from that day its proposals name these judgements, and the QAM's signed decision
  must hold them too, checked by code.
- What happens if it is not done: the SOP rules are binding text that no code enforces; a QAM
  can sign `low` for a potential-severity-5 complaint, or correction only for a direct and
  repeated audit finding, and the record does not even hold the scores that would show it.

## Decisions
Proposed by Claude, decided by the PO in chat on 2026-12-07, one at a time (*Before approval*
1). Each keeps what Claude recommended and why.

- **P1 — the judgements are parameters of the four triage transitions, signed with them.**
  *(decided: PO, chat, 2026-12-07, "si se firma": the risk class stays a signed parameter and
  must equal the derived one)*
  `triage_no_action`, `triage_correction_only`, `triage_duplicate` and `triage_open_capa` gain
  five parameters: `potential_severity` and `occurrence` (the strings `"1"` … `"5"`), `exposure`
  (`"released"`, `"contained"`, `"unclear"`), `direct_process` and `repeat_finding` (booleans).
  `risk_class` stays a parameter and must equal the class derived from the five (refusal
  `risk_class_mismatch`), so the QAM signs the class they see. The counted severity is derived,
  not typed.
  *Why strings for the scores:* audit trail parameters are text, booleans or null
  (`capa/audit_trail.py`, `AuditTrailEntry.params`); strings keep the trail, the store replay,
  the export and the CAPA file untouched. *Alternative:* integers, which changes the trail entry
  type, the export and their key tests (a larger High change for no gain in the record).
  *Alternative for the class:* drop `risk_class` and derive it only; rejected by Claude because a
  signature should cover the class the signer read.
- **P2 — what the SOP fixes is refused, what it leaves to the QAM is stored as given.**
  *(decided: PO, chat, 2026-12-07, "sí, así": no citation of an earlier finding asked of the
  QAM)* Refused
  (SOP text): a complaint or MAUDE report whose exposure is not `released` (§6.1.1 "every
  complaint and every MAUDE report"; refusal `exposure_must_be_released`); `direct_process` or
  `repeat_finding` true for a source other than `audit_finding` (§6.1.2 "for every other source
  both answers are no"; refusal `audit_answer_wrong_source`). Stored as the QAM's judgement, not
  checked: the potential severity, the occurrence, `contained` vs `unclear` for an NCR, audit
  finding or trend signal, and whether an audit finding is direct or a repeat (PO, 2026-12-05,
  backlog item: "a wrong one is the QAM's responsibility and the audit's to find"). In
  particular the machine does not look for the earlier audit finding a repeat claims (the triage
  agent's validator does, `repeat_not_cited`; the QAM may know of findings the system does not
  hold).
- **P3 — the SOP §6.5 transition by signing date.** *(decided: PO, chat, 2026-12-07, "sí,
  así")* A triage signed before rev 0.14 took effect
  keeps the old form. The machine accepts the old parameter set (`risk_class`, `rationale` and
  the transition's own `duplicate_of` / `owner_id`, nothing else) only when the signing time
  (the machine's clock, UTC) falls on a date before `2026-12-06`, the date of rev 0.14's row in
  SOP §15; from that date on the old set is refused (`risk_scores_required`). The new set is
  accepted only from that date on; before it, it is refused (`rules_not_in_force`), since a
  triage signed then falls under the earlier rules (§6.5). The signing time is the trail
  entry's timestamp (the machine clock in `fire`), which a store replay reproduces exactly; the
  signatures' own timestamps, taken a moment earlier by the caller, are not used. The event
  records which rules applied (`"0.13"` or `"0.14"`, rule critique finding 4 of
  `sop-risk-rules`). *Why:* the PO's demo stores from 2026-12-05
  (`data/po-acceptance-20261205.sqlite3`, `data/po-screens-20261205.sqlite3`) and every test
  whose clock is before that date replay and pass unchanged, as §6.5 says they should.
  *Alternative:* no old form at all; every stored triage then fails to replay (`replay_failed`)
  and the old demo stores must be deleted.
- **P4 — SOP §7.3.2 checked at the problem-and-risk approval.** *(decided: PO, chat,
  2026-12-07, "sí, inclúyela así, con las casillas rellenas": the form starts from the triage's
  scores, Change 4)* `approve_problem_risk` is
  refused when the CAPA's opening triage used rules `"0.14"` and the current revision of the
  problem-and-risk section (a) leaves `severity` or `occurrence` empty (`risk_scores_missing`:
  the section must confirm or revise, §7.3.2), or (b) gives a `severity` different from the
  triage's counted severity or an `occurrence` different from the triage's occurrence while
  `risk_change_reason` is empty (`risk_change_unexplained`). The section's `severity` is read as
  the counted severity S of §6.2 (the CAPA file schema keeps its one severity field; the form
  label says so). Triages under rules `"0.13"` stored no scores: the check does not apply to
  them. *Not in this spec:* a revised score does not change the CAPA's risk class (that needs an
  SOP rule the SOP does not state; proposed backlog item at close, *Out of scope*). *Known
  limit:* a CAPA opened by a rev 0.13 triage whose section later revises its scores under rev
  0.14 (§6.5, second sentence) cannot record a potential severity or exposure, since the section
  keeps one severity; only old demo stores hold such CAPAs (*Out of scope*).
- **P5 — stories S1 and S2 unchanged.** *(decided: PO, chat, 2026-12-07, "sí, déjala como
  está"; S1's prepared draft wins over the triage's starting values, P4)* S2 ends in correction only and never reaches the
  problem-and-risk section. S1's prepared draft says S = 4, O = 3 with no reason; a QAM who signs
  the triage agent's proposal (potential 5, released, O = 2) is refused at the problem-and-risk
  approval until the author writes a reason, which is the §7.3.2 rule at work (PO acceptance box
  3). Changing S1 would also change the input its recorded review answer was made from.
  Consequence for the tests: every walk of S1 to closure (key-test copies and executor tests)
  signs S1's triage with potential 4, `released`, occurrence 3 (the draft's own scores; class
  high since S ≥ 4), so the walk passes the problem-and-risk approval as today; a new key test
  signs it with the agent's scores and asserts the refusal, then the reason, then the approval.
  *Alternative:* a reason in S1's draft, or a draft equal to the agent's scores (a new S1 file
  after `sop-risk-rules`, and a check that the recorded review answer is still current).
- **P6 — new requirement IDs.** *(decided: PO, chat, 2026-12-07, "sí, así")* In `DOMAIN_MODEL.md` §10, a new subsection *10.10 Project triage
  decision rules (from SOP §6, §7.1.3, §7.3.2; not from a standard)*, written by Claude in the
  approval commit, text in *Proposed `DOMAIN_MODEL.md` text*: RISK-1 (the signed triage holds
  the judgements and the class follows from them), RISK-2 (the §6.5 transition), RISK-3 (the
  §7.3.2 check). CA-a and CA-c are cited too (the triage gate).

## Proposed `DOMAIN_MODEL.md` text (P6; written in the approval commit)
New subsection after §10.9:

> ### 10.10 Project triage decision rules (from SOP §6, §7.1.3, §7.3.2; not from a standard)
> House rules for what the QAM's signed triage decision holds. They make the SOP §6 rules checkable
> by code on the human decision, as TRI-1 does on the agent's proposal.
>
> | ID | Source | Requirement | Covered by | Status |
> |---|---|---|---|---|
> | RISK-1 | SOP §6.1–§6.3 (rev 0.14), §7.1.3 | A triage decision signed under rev 0.14 holds the QAM's potential severity (1–5), exposure (`released`, `contained`, `unclear`), occurrence (1–5) and, as yes/no, whether an audit finding's process is direct and whether it repeats an earlier audit finding. The machine derives the counted severity (§6.1.1) and the risk class (§6.2 with both floors) and refuses, with nothing changed: a risk class that differs from the derived one; an exposure other than `released` for a complaint or MAUDE report; a yes for either audit answer on another source; correction only or no action when the class is high or the finding is direct and repeated (§6.3). The judgements themselves are the QAM's and are not second-guessed. | `capa/triage_decision.py`, `StateMachine.fire` (triage-record spec) | designed |
> | RISK-2 | SOP §6.5 | A triage signed on a date before rev 0.14's §15 date keeps the earlier form (a risk class and a rationale, no scores) and is replayed as it was signed; from that date on a triage without the scores is refused, and before it a triage with them is refused. The signing date is the date of the triage's audit trail entry (UTC). Each triaged event records which rules applied (`0.13` or `0.14`). | same | designed |
> | RISK-3 | SOP §7.3.2 | The problem-and-risk approval of a CAPA opened by a rev 0.14 triage is refused, with nothing changed, when the section leaves severity or occurrence empty, or when its severity differs from the triage's counted severity or its occurrence from the triage's occurrence and no reason for the change is written. | same | designed |

## Requirements
| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| RISK-1 | Parameters, derivation, the five refusals, the stored scores | 2, 3, 4, 6 |
| RISK-2 | Old form before 2026-12-06, refused from that date; rules revision stored; old stores replay | 2, 4, 5 |
| RISK-3 | The problem-and-risk approval against the triage scores | 2, 3 |
| CA-a | The triage gate records the judgements behind its decision | 2, 4 |
| CA-c | The need for action follows the class and the direct-and-repeat rule | 2, 3 |
| ISO-4.2.5 | The judgements are signed parameters in the hash-chained trail and survive a save and load | 2, 4, 5 |

## Change
1. **`capa/model.py`:** a new frozen dataclass `TriageScores` with fields `rules` (`"0.13"` or
   `"0.14"`), `potential_severity`, `exposure`, `counted_severity`, `occurrence` (`int | None`,
   `str | None`), `direct_process`, `repeat_finding` (`bool | None`); every score field is `None`
   when `rules == "0.13"`, none is `None` when `rules == "0.14"`. No record changes:
   `QualityEventRecord` and `CapaRecord` keep their fields (an event record is serialized whole
   into every triage agent input, `capa/agent_runner.py`; a new field would change the input the
   recorded story answers and the eval were made from, *Spec-time findings* 1), and
   `signed_payload_hash` is unchanged (the judgements are already in its `params`).
2. **`capa/triage_decision.py` (new):**
   - `RULES_0_14_FROM = datetime.date(2026, 12, 6)` — the date of rev 0.14's row in SOP §15.
   - `SCORE_VALUES = ("1", "2", "3", "4", "5")`, `JUDGEMENT_PARAMS = ("potential_severity",
     "exposure", "occurrence", "direct_process", "repeat_finding")`.
   - `check_triage_decision(source: str, transition: str, params: Mapping[str, object],
     signed_on: datetime.date) -> TriageScores`. It receives the parameters after the machine's
     own checks of the old set (`_validate_params`: set, `risk_class` a `RiskClass`, rationale,
     `duplicate_of`, `owner_id`) and checks, in this order, raising `TriageDecisionError(code)`
     (a new `ValueError` subclass in this module with a `code` attribute, so the module does not
     import `capa.state_machine`; the machine turns it into `TransitionRejected(code)`); the
     first failing check wins:
     1. `transition` is not one of the four triage transitions, or the parameter set is neither
        the old set (that transition's declared `params` in `TRANSITIONS`: `risk_class`,
        `rationale`, plus `duplicate_of` for `triage_duplicate` and `owner_id` for
        `triage_open_capa`) nor the old set plus all of `JUDGEMENT_PARAMS` → `invalid_params`;
     2. old set and `signed_on >= RULES_0_14_FROM` → `risk_scores_required`; old set before that
        date: only the rule of today applies (class `HIGH` with `triage_no_action` or
        `triage_correction_only` → `risk_high_requires_capa`), then it returns
        `TriageScores("0.13", None, …)` and no check below runs; new set and `signed_on <
        RULES_0_14_FROM` → `rules_not_in_force`;
     3. `potential_severity` or `occurrence` not in `SCORE_VALUES` (type `str`, exact), `exposure`
        not in `capa.triage.EXPOSURES`, `direct_process` or `repeat_finding` not of type `bool`
        → `invalid_params`;
     4. `source in ("complaint", "maude_report")` and `exposure != "released"` →
        `exposure_must_be_released`;
     5. `source != "audit_finding"` and (`direct_process` or `repeat_finding`) →
        `audit_answer_wrong_source`;
     6. `params["risk_class"]` is not `capa.triage.risk_class_v2(counted, occurrence,
        direct_process, exposure == "contained" and potential >= 4)` with `counted =
        capa.triage.counted_severity(potential, exposure)` → `risk_class_mismatch`;
     7. transition `triage_no_action` or `triage_correction_only` and (class `HIGH` or
        (`direct_process` and `repeat_finding`)) → `risk_high_requires_capa` for a high class,
        else `direct_repeat_requires_capa`.
     It returns `TriageScores("0.14", potential, exposure, counted, occurrence, direct_process,
     repeat_finding)` with the scores as `int`. It imports `counted_severity`, `risk_class_v2`
     and `EXPOSURES` from `capa.triage` (single source of truth: the same functions the triage
     agent's validator uses; a key test checks `is`).
   - `check_problem_risk_scores(triage: TriageScores | None, content: Mapping[str, object]) ->
     None` (P4), raising `TriageDecisionError` as above: nothing when `triage` is `None` or
     `triage.rules == "0.13"`; else
     `risk_scores_missing` when `content["severity"]` or `content["occurrence"]` is `None`;
     else `risk_change_unexplained` when (`severity != triage.counted_severity` or `occurrence
     != triage.occurrence`) and `risk_change_reason` is `None` or blank after `strip()`.
3. **`capa/state_machine.py`:**
   - `StateMachine` gains the attribute `triage_scores: dict[str, TriageScores]` (event id → the
     scores of its signed triage), empty at creation; an event has an entry from the moment its
     triage is signed. A store load rebuilds it by replay, like every other part of the machine.
   - `TRANSITIONS`: no change to the declared `params` tuples (the old set stays the declared
     set); `_validate_params` accepts, for the four triage transitions, the declared set or the
     declared set plus `JUDGEMENT_PARAMS`, and nothing else.
   - In `fire`, the current high-risk check (`risk_high_requires_capa`) is replaced, for the four
     triage transitions, by `check_triage_decision(record.source, transition, params,
     now.date())`, run at the same place (after `_validate_params`, before the signatures), with
     `now = self._now()` read once for the whole `fire` call, right after `_validate_params`, for
     every transition, and passed to `_apply` (today `fire` reads the clock only after the
     guards; the one read moves up). A `TriageDecisionError` becomes
     `TransitionRejected(error.code)`. Its result is kept for `_apply`.
   - `_apply` sets `self.triage_scores[<event id>] = <the result>` for the four triage
     transitions; no other transition touches it. `capa_created` and the `CapaRecord` do not
     change.
   - For `approve_problem_risk`, after the APR-1 checks (section filled and valid) and before the
     named guards: `check_problem_risk_scores(self.triage_scores.get(record.event_ids[0]),
     <current revision content>)`. A `TriageDecisionError` becomes `TransitionRejected(error.code)`
     (detail `""`).
   - `_append` and the store are unchanged: the new parameters are strings and booleans.
4. **`ui/app.py`, triage form** (`_transition_param` and `_transition_controls`): for the four
   triage transitions the form asks, in this order, potential severity (1–5), exposure,
   occurrence (1–5) and, only for an `audit_finding` event, the two yes/no questions (for other
   sources both are sent as `False` and not shown); for a complaint or MAUDE report the exposure
   is shown as `released` and not editable. Below them it shows the counted severity and the
   derived risk class ("from your scores"), computed with the same `capa.triage` functions, and
   sends that class as `risk_class`; the risk class is no longer a free choice (no `risk_class`
   widget). The widgets keep the form's key pattern `param-<record id>-<transition>-<name>` for
   `potential_severity`, `exposure` (not for complaint and MAUDE report), `occurrence`,
   `direct_process`, `repeat_finding`; the scores are offered as the strings of `SCORE_VALUES`.
   Until all the judgements are given, no class is shown and the sign button refuses with
   `missing_input` naming the missing judgements (and not `risk_class`). The event's page shows
   the stored judgements of a signed triage (rules `0.14`, from `machine.triage_scores`) or
   "Triaged under rev 0.13, no scores." (rules `0.13`).
   **Problem-and-risk form (P4):** when the CAPA's opening triage used rules `0.14` and the
   current revision has no saved value for `severity` or `occurrence` (never saved, or saved as
   null), that field starts filled with the triage's counted severity or occurrence, and a line
   above says "From the signed triage: S <n>, O <n>. Change them only with a reason." A value
   saved in the revision, or given by a story's prepared draft, shows as today. Nothing is saved
   until the author saves; the approval check (Change 3) reads only what was saved. The starting
   values live in `ui/app.py` (`_section_form`); `ui/forms.py` does not change.
5. **`ui/labels.py`:** `PARAM_NAMES` gains plain names for the five parameters
   (`potential_severity` "Potential severity (1-5)", `occurrence` "Occurrence O (1-5)", and words
   of the executor's choice for the other three, without `_`); `CODE_WORDS` gains words for the
   eight new refusal codes (`risk_scores_required`, `rules_not_in_force`,
   `exposure_must_be_released`, `audit_answer_wrong_source`, `risk_class_mismatch`,
   `direct_repeat_requires_capa`, `risk_scores_missing`, `risk_change_unexplained`); the
   problem-and-risk field labels (`FIELD_OVERRIDES`) become "Severity S, counted (1-5)" and
   "Occurrence O (1-5)". The replacement copy of `test_ui_labels.py` adds `TriageDecisionError` to
   the errors whose codes need words (*Spec-time findings* 2).
6. **Executor tests** (new files of its own, besides the key-test copies): the triage form for
   each source (audit questions shown only for an audit finding; exposure fixed for complaint and
   MAUDE report; the signed parameters equal what was entered, the audit answers as given for an
   audit finding), the derived class shown, the problem-and-risk form's starting values and line,
   the event page's scores, an old-form triage replayed from a store written before 2026-12-06.
   Two existing executor tests choose the risk class in the UI and must give the scores instead:
   `tests/product/test_ui_walk_extra.py` and `tests/product/test_ui_app_extra.py`;
   `specs/triage-record/test_updates.patch` (sha256
   `48cc4eadd5bd329eb2c5d71dd847d1529365453878a7244f594fb75fb65a48e4`) is the reference
   implementation's edit of both, a guide the executor may follow or redo (it is not a key test).
7. **Key-test copies** (*Key tests*), byte for byte; some replace earlier specs' copies (below).

## Agent card
none — no agent, prompt, schema or model changes. The triage agent's functions are imported, not
changed.

## Risk class
- `capa/triage_decision.py` — High — it decides whether a signed triage decision is accepted;
  nothing later re-checks the class or the outcome against the judgements; test gaps: block in
  round 1 — a wrong refusal order or a floor missed lets a wrong triage through silently.
- `capa/state_machine.py` — High — the state machine (already High); test gaps: block in round
  1 — same reason, and the old-form path touches the replay of every stored record.
- `capa/model.py` — High — record type of the state machine (already High); test gaps: backlog —
  a dataclass with no logic.
- `ui/app.py` — Medium — it builds the parameters, and the machine refuses a wrong set or class;
  the problem-and-risk starting values are checked at the approval, which reads only what was
  saved (streamlit-ui D7 kept it Medium; the backlog item *UI: raise to High before real data* is
  unchanged).
- `ui/labels.py` — Low — words only, checked by the existing label key test.
Spec class: **High** · `/review` round cap: 3.

## Key tests
Cases on the reference implementation: 145, 4, 43 and 17 in the four new files; 4, 1, 5, 65, 28
and 13 in the six replaced copies (BASE's copies: 4, 1, 5, 64, 28, 13: no case removed;
`test_ui_screens.py` gains one).

Ten files instead of 3–6: four new files carry this spec's rules; six are earlier specs' key tests
that must be replaced because they sign a triage from 2026-12-06 on without the scores, choose the
risk class in the UI, or assert the old labels (they would fail on the new rule, not on a rule of
theirs). Each replacement only adds the scores, gives them instead of the class, moves a clock
before the cut, or updates a label; their own rules are unchanged. The PO approves the number with
the spec.

| File | Target in tests/ | Rule it guards (req. IDs) | Criterion # | sha256 |
|------|------------------|---------------------------|-------------|--------|
| `test_triage_decision_rules.py` | `tests/product/test_triage_decision_rules.py` | `check_triage_decision` called directly: each refusal from an input that gives only that code; matrix edges, both floors with and without their condition, counted severity for each potential and exposure, the outcome rules, every source, every value and near miss, the date edge for both sets, the refusal order; single source (`is`) and `RULES_0_14_FROM` equal to SOP §15 (RISK-1, RISK-2, CA-c) | 2 | `4b3478d320d93784607e05fb0059b4b1ad9df6d9607c32078f52c8a0e174540b` |
| `test_triage_decision_oracle.py` | `tests/product/test_triage_decision_oracle.py` | both rules against oracles written from this spec alone, directly and through `fire` (RISK-1, RISK-2, RISK-3) | 2 | `a20f10949a64098a5c6977e99f16df77d0967748942e42a854cf97e5294d8126` |
| `test_triage_record_machine.py` | `tests/product/test_triage_record_machine.py` | through `fire`: each refusal changes nothing; the triage rules run before the signatures; record shapes unchanged; the stored `TriageScores` and trail parameters for each transition; the date edge (23:59:59 / 00:00:00 UTC); the clock read once; signatures cover each judgement; save and load across the cut (RISK-1, RISK-2, CA-a, CA-c, ISO-4.2.5) | 2 | `22be364d10dc59a081d1cac981a5a4bcae830a0ae6e15fb5cc7a8f20609eebc7` |
| `test_problem_risk_scores.py` | `tests/product/test_problem_risk_scores.py` | `check_problem_risk_scores` directly and `approve_problem_risk` through `fire`: equal scores, each score changed with and without a reason, blank reasons, empty scores, check order after APR-1 and the signatures, old-form CAPA not checked, the opening event's scores and not a later duplicate's, only this approval checked; story S1 signed with the agent's scores: refused, reason, approved (RISK-3, RISK-1, RISK-2, APR-1) | 2 | `31c847b776e845b2f7502827eda559c84fcd8118945f2f53bfc858fb5a81d758` |
| `test_waiting_for.py` | same (replaces waiting-box's copy) | its rules; S1's and the low-risk triage give scores (S1: its draft's, P5) (UI-1) | 4 | `578da4e4533c5831bf80ddddb1f0afb30344164a1e4d03a572b584d7e95cbf8e` |
| `test_waiting_box_walk.py` | same (replaces waiting-box's copy) | its rules; S1's triage gives its draft's scores (UI-1) | 4 | `0bef0bcb8f789119536ffae76896e0a9c27acaf3fede4d138d90b7598a7db2bb` |
| `test_waiting_box_screen.py` | same (replaces waiting-box's copy) | its rules; as `test_waiting_for.py` (UI-1) | 4 | `5d364904700e5a143830c1b087c7d56212d7ee96b5c4d898277f48e44e188058` |
| `test_ui_screens.py` | same (replaces ui-screen-fixes' copy) | its rules; the triage clicks give the scores, not the class; the missing-value cases name potential severity and occurrence instead of the risk class (one case more) (CA-r, FDA-11) | 4 | `fd637fabbff683f40062ad8495e8898ce7654827ccec643cd16fd548bf19382a` |
| `test_ui_labels.py` | same (replaces ui-screen-fixes' copy) | its rules; `TriageDecisionError` codes need words too; the two problem-and-risk labels (CA-r, ISO-4.2.5) | 3 | `9358ce24b2d9c9b9425ce723388622455210c55d1fd62397a271ad6dabe1de58` |
| `test_store_roundtrip.py` | same (replaces approval-content's copy) | its rules; the "diverged" history uses another clock before 2026-12-06 instead of 2030 (CA-r, ISO-4.2.5, FDA-11) | 4 | `efe99afbcbf4bb17ce6712f0794b4a6f3749636b8fdeed20c7511b680de2329d` |

Not key tests: the edits to `test_ui_walk_extra.py` and `test_ui_app_extra.py` (executor tests,
Change 6) and the executor's new `test_triage_form.py` and `test_triage_old_form_replay.py`. The UI
rules are Medium (`ui/app.py`): the machine refuses a wrong set, class or unexplained score.

Checklist (HARNESS.md → *Test strength*), per rule; `rules` = `test_triage_decision_rules.py`,
`machine` = `test_triage_record_machine.py`, `problem` = `test_problem_risk_scores.py`, `oracle` =
`test_triage_decision_oracle.py`:
- **`check_triage_decision`** (RISK-1, RISK-2, CA-c; `rules`, `machine`, `oracle`): (a) S × O 4
  low / 5 medium; 10 and 9 medium / 12 high (11 cannot occur, *Spec-time findings* 5); S 3 / 4 at
  O 1; the contained floor at potential 3 / 4 (both counted 2, O 2); counted severity 2 → 1 / 3 → 2
  when contained; score values `"1"` and `"5"` accepted, `"0"` and `"6"` refused; the date
  2026-12-05 / 2026-12-06 for both sets directly and 23:59:59 / 00:00:00 UTC through `fire`;
  (b) the parameter set with each of the five judgements missing alone (first and last included),
  for each transition; the sources list: complaint first and MAUDE report later both must be
  released, and every later source refuses the audit answers; (c) all five sources, the three
  exposures, the four transitions and four non-triage names, the five score values each accepted
  and near misses (`" 3"`, `"3.0"`, `3`, `True`, `None`, `""`, `"Released"`, `"released "`,
  `"contain"`, `0` / `1` / `"False"` / `"no"` for the answers), each class against the two wrong
  ones; (d) `invalid_params`, `risk_scores_required`, `rules_not_in_force`,
  `exposure_must_be_released`, `audit_answer_wrong_source`, `risk_class_mismatch`,
  `risk_high_requires_capa` (new and old set), `direct_repeat_requires_capa`, each from an input
  that gives only that code, plus one test of the order with a pair of failing checks at every
  step; (e) the returned scores with different values in every field (potential 5 / occurrence 2,
  potential 4 / counted 2 / occurrence 3, potential 3 / occurrence 1, direct yes / repeat no and
  the reverse), the trail parameters by name, a signature over each judgement changed alone, the
  scoring functions and `EXPOSURES` imported (`is`), the cut date read from SOP §15.
- **`check_problem_risk_scores` and its place in `fire`** (RISK-3; `problem`, `oracle`): (a) each
  score one below and one above the triage's (counted 3: 2 / 4; occurrence 2: 1 / 3; counted 4:
  5 / 3); empty versus given; (b) the CAPA's events: the opening event first, a later duplicate
  with other scores (the opening one decides); (c) no triage, rules `0.13`, rules `0.14`; reasons
  `None`, `""`, `" "`, `"\t\n "`, `" x "` and a sentence; (d) `risk_scores_missing` and
  `risk_change_unexplained` each alone; after `section_empty`, `missing_signature` and
  `section_invalid` (`bad_value`), each from one CAPA; (e) counted severity versus potential
  (contained 4 → 2), severity and occurrence swapped, the opening event versus a later one.
- **Storage, clock and record shapes** (RISK-1, RISK-2, ISO-4.2.5; `machine`): (a) the clock edge
  as above, and a clock that changes between two reads (one read decides and stamps the entry);
  (b) save and load of three triages across the cut, the first and the later ones; (c) all four
  transitions store their scores; `correction_verified` refuses a judgement set; (d) no own code;
  (e) the scores per event id (a second event's scores never replace the first's), the record
  field lists unchanged.
- **Words** (`test_ui_labels.py`): every code raised in `capa/` or `ui/`, now with
  `TriageDecisionError`, has its own words; (a), (b), (e) do not apply.

Mutation sweep (spec time): kinds 1–3 on `capa/triage_decision.py`, `capa/state_machine.py`, `capa/model.py` (whole files), reference implementation `logs/critique/triage-record/reference-implementation.patch` (sha256 `2938b519983706dd48603ae882594e514b1eefdefeea6ab5be831177a70d8d68`) on `main` `d7fef3a`. Guard 90 mutations: 80 caught, 10 survived; compare 518: 473 caught, 45 survived; integer 38: 35 caught, 1 invalid, 2 survived. Key tests first, then each survivor on the whole suite (900 s timeout). Two survivors were gaps, closed by `test_a_partial_old_set_is_invalid` and `test_a_partial_or_extended_set_through_fire_is_invalid`; the survivors were rerun after that and after `test_the_triage_rules_run_before_the_signatures` (tests only added; none caught). The 57 survivors are equivalent: 41 with the verdicts of earlier sweep records on unchanged lines, 16 on new lines (asserts on types already checked, string orderings that select the same values, `event_ids[0]` on a one-element tuple, an extra parameter refused by `check_triage_decision` with the same code). Every survivor, with its reason: `logs/critique/triage-record/sweep-record.md`. Kinds not covered: every kind other than 1–3.

Hand mutations (`logs/critique/triage-record/hand_mutations.py`, results `hand-mutations.json`),
all caught by the key tests: H1 the problem-and-risk check reads the last event linked to the CAPA;
H2 it compares the potential severity instead of the counted one; H3 the contained floor tests the
counted severity; H4 only a complaint must be released; H5 the direct-and-repeat rule needs only the
direct answer; H6 the scores stored only when a CAPA is opened; H7 the rules read the clock a second
time; H8 potential and occurrence swapped in the result; H9 the check skipped for duplicates; H10
the §7.3.2 check moved before the signatures; H11 the audit answers checked only for the direct
answer; H12 a judgement set accepted on `correction_verified`; H13 the triage rules run after the
signatures (final critique 2.2).

Oracle: `test_triage_decision_oracle.py`, three property tests (`hypothesis`, `derandomize=True`:
1500 examples for `check_triage_decision`, 400 through `fire`, 1000 for
`check_problem_risk_scores`) against `oracle_triage` and `oracle_problem_risk`, written by a
read-only Codex run given only this spec's decisions P1–P4, *Change* 1–2 and SOP §6.1–§6.5
(`logs/critique/triage-record/oracle-prompt.md`, answer `oracle-from-codex.md`; it ran no command
and opened no file), copied without changing their logic. The generator draws every source,
transition, class, score value and near miss and six dates around the cut; half the new-form cases
take the class the oracle derives and a quarter are direct and repeated audit findings, so every
outcome is reached (a fourth test checks that on the fixed seeds). Codex's one note (the tuple
passed to `oracle_problem_risk` is the inner one) needed no change.

## Files to read
- `sop/SOP-CAPA-001.md` §6, §7.1, §7.3.2, §15 (rev 0.14 after `sop-risk-rules`).
- `capa/state_machine.py`, `capa/model.py`, `capa/triage.py` (`counted_severity`,
  `risk_class_v2`, `EXPOSURES`), `capa/capa_file.py` (`_problem`), `capa/store.py`,
  `capa/audit_trail.py`, `capa/signatures.py`.
- `ui/app.py`, `ui/labels.py`, `ui/workflow.py`, `ui/forms.py`.
- `tests/product/` files that fire a triage (`grep -l 'triage_' tests/product`).

## Files to change
- `capa/model.py`, `capa/triage_decision.py` (new), `capa/state_machine.py`
- `ui/app.py`, `ui/labels.py`
- key tests (*Key tests*), each copied byte for byte: the four new files
  `tests/product/test_triage_decision_rules.py`, `tests/product/test_triage_decision_oracle.py`,
  `tests/product/test_triage_record_machine.py`, `tests/product/test_problem_risk_scores.py`; the
  six replacement copies `tests/product/test_waiting_for.py`,
  `tests/product/test_waiting_box_walk.py`, `tests/product/test_waiting_box_screen.py`,
  `tests/product/test_ui_screens.py`, `tests/product/test_ui_labels.py`,
  `tests/product/test_store_roundtrip.py`
- executor tests: new files `tests/product/test_triage_form.py` and
  `tests/product/test_triage_old_form_replay.py`; the existing
  `tests/product/test_ui_walk_extra.py` and `tests/product/test_ui_app_extra.py`, only to give the
  scores instead of choosing the class, and to write a reason where the saved problem-and-risk
  scores differ from the triage's (Change 6)
Not changed: `capa/triage.py`, `capa/audit_trail.py`, `capa/store.py`, `capa/export.py`,
`capa/capa_file.py`, `capa/signatures.py`, `capa/agent_runner.py`, `ui/forms.py`,
`ui/workflow.py`, the SOP, prompts, agent configs, `demo/stories/`, every other test.

## Outside git
none

## Acceptance criteria
`$BASE` = `git merge-base main HEAD` on the spec branch; `py` = `.venv/bin/python`. The *On BASE*
column was filled on 2026-12-08 by running each row on a clean clone of `main` at `d7fef3a`
(`$BASE` = `d7fef3a`), with the repo's `.venv` (*Before approval* 6).

| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE | harness | passes (`RESULT: PASS`, 0 files vs BASE) |
| 2 | `py -m pytest -q -p no:cacheprovider tests/product/test_triage_decision_rules.py tests/product/test_triage_decision_oracle.py tests/product/test_triage_record_machine.py tests/product/test_problem_risk_scores.py` | all pass, 0 skipped | RISK-1, RISK-2, RISK-3, CA-a, CA-c, ISO-4.2.5 | fails: `ERROR: file or directory not found: tests/product/test_triage_decision_rules.py`, no tests ran (exit 4) |
| 3 | `py -m pytest -q -p no:cacheprovider tests/product/test_triage_form.py tests/product/test_ui_labels.py` | all pass, 0 skipped | RISK-1, RISK-2, RISK-3, CA-c | fails: `ERROR: file or directory not found: tests/product/test_triage_form.py` (exit 4) |
| 4 | `py -m pytest -q -p no:cacheprovider tests/product/test_ui_stories.py tests/product/test_ui_app.py tests/product/test_ui_screens.py tests/product/test_ui_walk_extra.py tests/product/test_ui_app_extra.py tests/product/test_waiting_for.py tests/product/test_waiting_box_walk.py tests/product/test_waiting_box_screen.py tests/product/test_store_roundtrip.py tests/product/test_triage_old_form_replay.py tests/product/test_prompt_history.py` | all pass, 0 skipped (S1 and S2 still walk; S1's triage signed with the draft's scores, P5; old-form triages replay; the stories' recorded agent inputs unchanged) | RISK-1, RISK-2, CA-a, ISO-4.2.5 | fails: `ERROR: file or directory not found: tests/product/test_triage_old_form_replay.py` (exit 4) |
| 5 | If `data/po-acceptance-20261205.sqlite3` is present (it is git-ignored; `/review` notes its absence; `po-screens-20261205` no longer loads on BASE, *Spec-time findings* 7): `cp data/po-acceptance-20261205.sqlite3 "$TMPDIR/" && py -c "from pathlib import Path; from datetime import datetime, timezone; from capa.store import CapaStore; from capa.demo_users import DEMO_USERS; m = CapaStore(Path('$TMPDIR/po-acceptance-20261205.sqlite3')).load(DEMO_USERS, lambda: datetime.now(timezone.utc)); print(len(m.trail.entries), sorted({s.rules for s in m.triage_scores.values()}))" | prints `47 ['0.13']`: an old store still replays (P3) | RISK-2, ISO-4.2.5 | fails: `AttributeError: 'StateMachine' object has no attribute 'triage_scores'` |
| 6 | For each key-test file and its target: `shasum -a 256` | equal digests, and equal to *Key tests* | harness | fails: `specs/triage-record/` does not exist on `main` |
| 7 | `git diff --name-only $BASE..HEAD` | only files in *Files to change* | harness | passes trivially (no diff) |
| 8 | `git diff --stat $BASE..HEAD -- capa/triage.py capa/audit_trail.py capa/store.py capa/export.py capa/capa_file.py capa/signatures.py capa/agent_runner.py ui/forms.py ui/workflow.py sop/ capa/prompts/ capa/agents.toml capa/prompt_history.toml demo/stories/` | no output | harness | passes trivially (no diff) |

## PO acceptance
- [ ] Type a new complaint and open the triage form → potential severity, exposure (fixed at
  `released`), occurrence; no audit questions; once all are given, the counted severity and the
  risk class appear; sign → the event page shows the scores.
- [ ] Type an audit finding and triage it with direct process yes, repeat yes, potential 2,
  unclear, occurrence 1 → class medium shown; "Correction only" is refused with a plain
  sentence; "Open a CAPA" is accepted.
- [ ] Start story S1, sign its triage with the agent's proposal (potential 5, released,
  occurrence 2), open the CAPA, approve the prepared problem-and-risk draft (S 4, O 3, no reason)
  → refused, saying a reason for the change is missing; add a reason as the author, approve →
  accepted.
- [ ] Type a new complaint, triage it (e.g. potential 3, occurrence 2), open a CAPA, open the
  problem-and-risk form → severity 3 and occurrence 2 are already filled, with the line "From the
  signed triage"; save and approve without changes → accepted; in another CAPA change the
  occurrence without a reason → the approval is refused.
- [ ] Open the older store `data/po-acceptance-20261205.sqlite3` (if kept) → it loads; its
  triaged events say "Triaged under rev 0.13, no scores."

## Before approval (Claude, with the PO where marked)
1. ~~The PO decides P1–P6, one at a time~~ (2026-12-07, all as proposed; P4 with the form
   starting from the triage's scores).
2. ~~`spec/sop-risk-rules` merged into `main`~~ (2026-12-07, `8caa731`; status commit
   `d7fef3a`). Re-checked on 2026-12-08 against `main`: SOP §6.1–§6.5 as this spec reads them
   (counted severity, the two floors, the direct-and-repeat rule, §6.5); §15 row 0.14 dated
   `2026-12-06`; `demo/stories/S1.json` draft S 4, O 3, no reason, triage answer potential 5,
   `released`, O 2, class high; `capa/triage.py` `counted_severity`, `risk_class_v2`,
   `EXPOSURES` as named in *Change* 2; event sources `capa.rca.EVENT_SOURCES` (five, with
   `trend_signal`). No change to the draft was needed.
3. ~~Requirement IDs RISK-1–RISK-3 in `DOMAIN_MODEL.md` §10.10 (P6)~~ (2026-12-08, written in
   the working tree with the text above; shown to the PO in the approval commit).
4. ~~Key tests written (checklist (a)–(e) per rule); the oracle from a read-only Codex run given
   only this spec~~ (2026-12-08, *Key tests*).
5. ~~Reference implementation in a temporary clone of `main`; the whole suite run on it to fix the
   final list of replacement key-test copies and executor test edits; mutation sweep (kinds 1–3)
   on `capa/triage_decision.py`, `capa/state_machine.py`, `capa/model.py`, and ≥ 3 hand
   mutations; every survivor judged; coverage statement into *Key tests*~~ (2026-12-08,
   *Spec-time findings*, *Key tests*).
6. ~~*On BASE* column filled on a clean clone of `main`~~ (2026-12-08, `d7fef3a`, each row run).
7. ~~Final Codex critique (with key tests, classes, sweep and verdicts); findings fixed~~
   (2026-12-08, *Final critique*); ~~PO approval; `Status: APPROVED`; commit~~ (2026-12-08).

## Out of scope
- A revised severity or occurrence in the problem-and-risk section changing the CAPA's risk
  class (and with it the HoQ signatures): the SOP does not say it does; proposed backlog item at
  close.
- The CAPA file schema (`capa/capa_file.py`, review agent input): its triage block keeps one
  severity; mapping the stored scores into it is the review input builder of spec 3b-2.
- Checking a repeat audit finding against stored earlier findings (P2).
- The other §6.3 branches, which rev 0.14 did not change and which are stubs today: no action
  only with evidence, correction only with an unknown cause justified, a CAPA when a trend signal
  exists at low risk, and a duplicate only of an **open** CAPA covering the same problem (today
  `triage_duplicate` checks only that the CAPA exists). They belong to the backlog item
  *Remaining gate guards in code* (`capa/guards.py`); the duplicate-of-an-open-CAPA check is
  proposed as an addition to that item at close.
- A rev 0.13 CAPA whose scores are revised later under rev 0.14 (§6.5, second sentence): the
  problem-and-risk section cannot hold a potential severity and exposure (P4, known limit).
- Copying the agent's triage proposal into the form (backlog *Small UI items from the 3b-1
  acceptance*).
- Review gap codes for the scoring rules (backlog *Review codes for the triage scoring rules*).
- SOP §6.4 (a containment decision on every triage): unchanged by rev 0.14; its guard
  `containment_decision_recorded` runs on the four triage transitions and is a stub of
  *Remaining gate guards in code* (final critique 1.2).
- The SOP text and §7.3.2 wording: unchanged (any SOP change would need new RCA and review prompt
  versions and eval reruns).
