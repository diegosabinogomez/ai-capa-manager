# Final critique — triage-record (Codex, read-only, 2026-12-08)

English translation of Codex's answer (it answered in Spanish; the original is
`logs/critique/triage-record/sc-final.md`, prompt `sc-final-prompt-head.md`). Line numbers refer to
the spec as it stood before the fixes. Verdicts: the spec's *Final critique*.

1. Acceptance criteria that do not exercise the change or would pass on wrong code
   1. `specs/2026-12-07-triage-record.md:456` — Criterion 5 cannot be run as written: it uses the
      literal placeholder `<file>`, the named file does not exist in this checkout, and "if
      present" lets the check be skipped. So it does not prove backward compatibility. — Add a
      versioned fixture or a concrete existing path, remove the condition, give a literal
      reproducible command.
   2. `specs/2026-12-07-triage-record.md:453`; `sop/SOP-CAPA-001.md:167`; `DOMAIN_MODEL.md:74` —
      Criterion 2 can pass even though the four triage decisions do not record a containment
      decision with a reason, required by SOP §6.4 and by the model's flow. None of the four new
      tests checks it. — Include those fields signed, stored and replayed, with accept/refuse
      cases for each transition.
2. Wrong code that would pass the key tests
   1. `specs/2026-12-07-triage-record.md:192-195`; `test_triage_decision_rules.py:80-87` — A
      `TriageScores` without invariant checks passes: a `0.13` instance with scores, or a `0.14`
      one with a `None`, is not tested; the reference implementation uses a plain frozen
      dataclass. — Enforce the invariants in `__post_init__` and test both invalid forms.
   2. `specs/2026-12-07-triage-record.md:250-256`; `test_triage_record_machine.py:129-156,245-251` —
      Moving `check_triage_decision` after `_validate_signatures` passes the key tests: the rule
      refusals carry valid signatures and the only invalid-signature case carries valid scores.
      It would change the required order and the first refusal code when both fail. — Add an
      invalid score with an invalid signature and require the triage code.
   3. `specs/2026-12-07-triage-record.md:265-278`; `test_ui_screens.py:500-523` — A UI that always
      sends `direct_process=False` and `repeat_finding=False` and never shows the audit questions
      passes: the only new UI click uses a complaint. — Add screen key tests for `audit_finding`,
      MAUDE and NCR: question visibility, fixed/editable exposure, signed parameters, class shown.
3. Rules the spec names that the key tests do not test
   1. `sop/SOP-CAPA-001.md:167`; `DOMAIN_MODEL.md:610` — Recording containment needed / not needed
      with a reason is not tested. — Add tests of the fields, their signature, trail, load, and
      refusal when missing.
   2. `sop/SOP-CAPA-001.md:144-153`; spec 509-514 — A High or direct-and-repeated duplicate may
      only link to an open CAPA covering the same problem: not tested; the spec puts it out of
      scope while citing §6.3. — Implement and test closed/cancelled CAPA and problem not covered,
      or drop that source and the claim to cover §6.
   3. `sop/SOP-CAPA-001.md:169-172,228`; spec 135-149; `DOMAIN_MODEL.md:611-612` — A later revision
      of a 0.13 triage under the rules in force, required by §6.5, is neither specified nor
      tested. — Define storage and validation of the 0.14 revision for that CAPA and add a
      replay-plus-revision test.
   4. `sop/SOP-CAPA-001.md:228`; spec 237-242 — §7.3.2 speaks of confirming or revising the
      "triage risk scores"; the tests cover only counted severity and occurrence, not potential,
      exposure or the audit answers. — Define the allowed scope explicitly, or make the section
      keep, compare and justify every §6 field.
4. Module risk classes too low
   1. spec 318-321 — `ui/app.py` is Medium, but the part that captures the QAM's judgements and
      maps them to signed parameters is High: a hidden control, an inverted audit question or a
      field sent under the wrong name can produce a wrong signed decision the machine cannot
      detect. — Class `ui/app.py` High, or move that parameter building to a High module with
      oracle, sweep and High key tests.
5. Wrong survivor verdicts: none.
6. Contradictions, ambiguities, steps an executor cannot follow
   1. `sop/SOP-CAPA-001.md:167`; `DOMAIN_MODEL.md:74,610`; spec 91-103,191-199 — The change and
      RISK-1 claim to cover SOP §6.1–§6.4 but leave out the containment decision §6.4 requires. —
      Add it to the transition contract and RISK-1, or honestly narrow the source and scope.
   2. `sop/SOP-CAPA-001.md:169-171`; spec 135-149,515-516; `DOMAIN_MODEL.md:611-612` — The spec puts
      out of scope exactly the case §6.5 orders: new evidence revising a 0.13 CAPA under the rules
      in force; RISK-3 also limits itself to CAPAs opened by a 0.14 triage. — Design how the 0.14
      scores of the later revision are recorded and require it to name the rules applied.
   3. `sop/SOP-CAPA-001.md:169-171`; spec 120-129; `DOMAIN_MODEL.md:611` — §6.5 describes the old
      format as "one severity, no exposure, no audit-finding answers"; P3/RISK-2 redefine it as a
      risk class and rationale only, losing even that severity. — Clarify and keep the
      historical severity field, or correct the SOP/requirement by an explicit PO decision.
   4. spec 456 — An executor who sees only the spec, tests and repo cannot complete criterion 5:
      `<file>` is not identified, the path is absent, and what "`/review` notes its absence" means
      is not defined. — Version the artifact or replace it with a fixture built in the test.
7. Replaced key-test copies weakening an earlier check: none — the six copies only add scores,
   update labels or move the clock before the cut; no case is removed; `test_ui_screens.py` gains
   one case, as the spec states.

No web search or paid API used.
