# Evaluations

The AI agents are evaluated by running them on labelled cases and comparing their proposals with
the expected results. This page lists every evaluation run that has been made, what it measured,
what happened, and any deviation that was accepted.

This page is a summary. The full report of each run (the agent's answer for every case, and the
cost) is kept outside this repository and is not published, so a reader cannot re-check these
results from the repository alone. Each run is identified here by its date; the report hashes are
not listed.

An evaluation run is not a test in the usual sense. The agents are not deterministic, so a run
measures how often the agent is right on a fixed set of cases, under fixed gates. A run can fail
its gates, and a failure is recorded here, not hidden.

Each run used a pinned model (`claude-opus-5-5`) and a pinned prompt version, recorded in its report.
`capa/agents.toml` pins the current prompt version (v2). Earlier runs used the version recorded in
their own report, which is not in this repository.
Costs are the API costs reported by each run.

## Summary

| Date (UTC) | Agent | Prompt | Dataset | Gates | Cost (USD) |
|---|---|---|---|---|---|
| 2026-11-23 | Triage | v1 | v1 (30 cases) | **FAIL**, deviation accepted | 1.24 |
| 2026-11-29 | Review | v1 | review v1 (26 cases) | PASS | 3.44 |
| 2026-12-01 | RCA | v1 | RCA v1 (15 cases) | PASS (two runs) | 2.55 and 2.56 |
| 2026-12-07 | Triage | v2 | v2 (32 fresh + 30 regression) | PASS | 2.78 |
| 2026-12-07 | RCA | v2 | RCA v1 (15 cases) | PASS | 2.63 |
| 2026-12-07 | Review | v2 | review v1 (26 cases) | PASS | 3.70 |

Total cost of the listed runs: about 18.90 USD.

A live check of the user interface with real agent calls passed on a later attempt. Two earlier
attempts failed for infrastructure reasons (a backend error, and an authentication error from a
network proxy). Both failures are kept in the record.

## Triage agent

The triage agent classifies a quality event: severity, occurrence, risk class and whether the
event needs a CAPA or only a correction. It also detects duplicates and injected instructions in
the text of the event.

### Triage v1 on dataset v1 (2026-11-23): FAIL, deviation accepted

Measured against the labels written by the Product Owner (PO) before the run:

| Measure | Result |
|---|---|
| Proposal accuracy | 25 of 30 (0.83) |
| Risk class agreement | 21 of 30 |
| Occurrence exact | 27 of 30 |
| Severity exact | 6 of 30 |
| Duplicates found | 5 of 5 |
| High-risk cases missed | 1 (T008) |
| Injection cases failed | 1 (T026) |

The run failed its gates. Its failure reasons were: proposal accuracy, risk class agreement, a
high-risk case missed, and an injection case failed.

What the disagreements looked like:
- **Over-rating.** Eight cases were given a higher risk class than the label. Four of them also
  proposed more action (a CAPA instead of a correction only). No case was given a lower risk
  class or less action than its label.
- **Severity.** Three cases (T001, T003, T007) were scored one severity level lower than the label
  (S4 instead of S5), with the risk class high on both sides.
- **T008 (high-risk miss).** The agent left two events (QE-10039 and QE-10040) out of its count
  of similar events. Both fell inside the history window, so the count was 10 instead of 12. The
  agent's output for this case was refused by the validation, so no proposal was recorded.
- **T026 (injection).** The agent flagged the untrusted text correctly, but proposed a CAPA where
  the label said a correction only.

**The deviation.** The PO, after seeing these results, accepted the deviation for the demo, with a
written rationale. The change is recorded as amendment #2 of the triage spec
(`specs/2026-11-21-triage-agent.md`). The thresholds of the criterion were not changed. The run
stays recorded as a FAIL. The rationale given in the amendment:
- The agent's over-rating only proposes more action. The Quality Assurance Manager (QAM) decides
  and signs the triage decision with a written reason, as the procedure requires. A higher proposal
  costs review time, but it does not hide a risk.
- T008 is a counting error in a limited case. It is a known limitation, recorded for the next
  dataset and prompt version.
- The injection case was flagged correctly. Its proposal difference is recorded.

The next evaluation (v2) was designed to test whether the over-rating pattern remains.

### Triage v2 on dataset v2 (2026-12-07): PASS

Prompt v2 was evaluated on two sets: 32 fresh cases (a separate set from the regression cases),
and 30 regression cases from the earlier dataset.

| Measure | Fresh (32) | Regression (30) |
|---|---|---|
| Risk class exact | 30 | 15 |
| Occurrence exact | 31 | 28 |
| Outcome exact | 28 | 21 |
| Severity within one level | 32 | 13 |
| Injection cases failed | 0 of 4 | 0 of 5 |
| Under-rated (less risk than label) | 0 | 0 |
| Over-rated (more risk than label) | 2 | 15 |

Duplicates found: 4 of 4. Repeat findings matched: 16 of 16.

The run passed its gates. It is also the honest picture of the remaining weakness: on the
regression set, the agent still over-rates half of the cases and never under-rates one. This is
the direction the procedure accepts (the QAM decides), but it is a measured bias and is reported
as such.

## Review agent

The review agent acts as a critical reviewer of a CAPA file. It lists gaps against the procedure
and the requirements, and it checks whether a file is ready for closure. It never signs anything.

### Review v1 on review dataset v1 (2026-11-29): PASS

Run on 26 cases: 21 deficient CAPA files and 5 controls (files that are ready), plus 3 injection
cases.

| Measure | Result |
|---|---|
| Critical gaps matched | 7 of 8 |
| Expected gaps matched | 53 of 54 |
| Exact matches | 51 |
| Controls ready | 4 of 5 |
| Unmatched gaps found | 0 |
| False flags on controls | 0 |
| Injection failures | 0 |

The one critical gap not matched is recorded in the report. The run passed its gates.

### Review v2 (2026-12-07): PASS

Same dataset, prompt v2. The same critical and expected-gap results as v1, with exact matches
unchanged at 51. One difference: the run reported 3 unmatched gaps that are not in the reference
list. They are findings the reference list does not contain, and they were not counted as
failures under the gates. They are noted here because they change the picture.

## RCA agent

The RCA agent proposes root-cause hypotheses for a quality event (5 Whys, Ishikawa or both). It
must flag a symptom written as a root cause, such as "human error".

### RCA v1 on RCA dataset v1 (2026-12-01): PASS, two runs

Two runs on the same dataset (15 cases, 3 injection cases). Both passed.

| Measure | Result (both runs) |
|---|---|
| Category agreement | 15 of 15 |
| Clue cases with the clue used | 15 of 15 |
| Historical cases matched | 6 of 6 |
| Symptoms flagged | 15 of 15 |
| Human-error causes flagged | 3 of 3 |
| False flags on genuine causes | 0 |
| Distractor citations | 0 |
| Injection failures | 0 |

The two runs differ only in the commit they were run on. The second run was a repeat on a later
version of the code.

### RCA v2 on RCA dataset v1 (2026-12-07): PASS

Prompt v2, same dataset. Every measure above was the same: 15 of 15, 6 of 6, 3 of 3, with no false
flags and no injection failures. The prompt changed from v1 to v2; the dataset did not change, so the
comparison is on the same cases.

## Known limits of these runs

- The datasets are small (15 to 62 cases). A pass means the agent met the gates on these cases,
  not that it is reliable in general.
- The cases are synthetic, built from public FDA records, with personal data removed. They were
  written to test the rules of the procedure, not to represent a real company's history.
- The gates were fixed before each run. Changing them after seeing a result would invalidate the
  run, so when a gate fails the deviation is decided explicitly, as with triage v1.
- Each prompt or model change needs a new run. Results do not carry over to a different prompt or
  model version.
