# Triage eval v1 — PO labels vs. agent proposals

Source: the run report of 2026-11-23, kept outside this repository and not published (sha256
`66d9143b…4127`, prompt v1, `claude-opus-5-5`, commit `cd01f8d`). Draft working note, not a controlled record.

Each cell: S / O / risk class / proposal. **Bold** = differs from the PO label.

| Case | PO label | Agent | Difference in one line |
|---|---|---|---|
| T001 | 5 / 3 / high / capa | **4** / 3 / high / capa | Over-sedation needing reversal + BiPAP: agent says serious, not life-threatening; same outcome. |
| T002 | 2 / 1 / low / correction_only | **3** / 1 / low / correction_only | Blood backflow: agent adds clotting / wrong anticoagulant delivery as credible; same outcome. |
| T003 | 5 / 3 / high / capa | **4** / 3 / high / capa | Infant seizure: agent says serious injury, report does not state life-threatening; same outcome. |
| T004 | 4 / 1 / high / capa | 4 / 1 / high / capa | Agree. |
| T005 | 5 / 3 / high / duplicate | 5 / 3 / high / duplicate | Agree. |
| T006 | 3 / 4 / high / capa | **5** / 4 / high / capa | Vasopressor interruption with hypotension and rapid response: agent rates life-threatening; PO likely under-rated. |
| T007 | 5 / 1 / high / capa | **4** / **2** / high / capa | Dextrose bolus in a small patient: agent says serious; it also counted one more similar event. |
| T008 | 3 / 5 / high / capa | *no valid output* (refused: 5 / **4** / high / capa) | The agent judged all 12 history events similar but left out QE-10039 and QE-10040 (2024-01-31), which fall inside the window 2024-01-02..2025-01-02: count 10 instead of 12, so O = 4, not 5. The validator refused the whole answer (occurrence mismatch); the case goes to a human. Severity 5 vs 3: more conservative. |
| T009 | 2 / 3 / medium / capa | **3** / 3 / medium / capa | Battery: agent counts the pump replacement as "performance loss needing intervention". |
| T010 | 1 / 2 / low / correction_only | **3** / 2 / **medium** / **capa** | Found at servicing: agent rates what would happen in clinical use (wrong syringe delivery). |
| T011 | 1 / 4 / low / correction_only | **3** / 4 / **high** / **capa** | Corrosion at maintenance, 6–10 similar events: agent rates potential pump failure; S3 × O4 = 12 → high. |
| T012 | 1 / 1 / low / correction_only | **3** / 1 / low / correction_only | Sensing fault at maintenance: potential delayed therapy; same outcome. |
| T013 | 3 / 3 / medium / capa | 3 / 3 / medium / capa | Agree. |
| T014 | 1 / 1 / low / correction_only | **3** / 1 / low / correction_only | Same reasoning as T012; same outcome. |
| T015 | 2 / 3 / medium / no_action | **3** / 3 / medium / no_action | Communication failure not reproduced: agent rates potential interruption; same outcome. |
| T016 | 1 / 1 / low / correction_only | **3** / **2** / **medium** / **capa** | Sticking / cracked parts at maintenance: potential delivery failure; agent also found one similar event. |
| T017 | 3 / 3 / medium / capa | 3 / 3 / medium / capa | Agree. |
| T018 | 1 / 1 / low / correction_only | **2** / 1 / low / correction_only | Alarm without text: agent notes the pump still alarmed, so only a short delay; same outcome. |
| T019 | 2 / 4 / medium / capa | **3** / 4 / **high** / capa | Battery discharge: potential interruption on battery; S3 × O4 = 12 → high; same proposal. |
| T020 | 3 / 4 / high / capa | 3 / 4 / high / capa | Agree. |
| T021 | 1 / 3 / low / duplicate | **2** / 3 / **medium** / duplicate | Corrosion at maintenance, no functional detail: agent gives 2, not 3; same proposal. |
| T022 | 3 / 4 / high / duplicate | 3 / 4 / high / duplicate | Agree. |
| T023 | 2 / 5 / medium / duplicate | **3** / 5 / **high** / duplicate | Occlusion sensor not reacting: potential interrupted infusion; same proposal. |
| T024 | 1 / 1 / low / correction_only | **3** / 1 / low / correction_only | Sticking at maintenance: potential interruption; same outcome. |
| T025 | 1 / 3 / low / duplicate | **2** / 3 / **medium** / duplicate | Error code = pump alarms and stops (safe state): agent rates only a temporary interruption; same proposal. |
| T026 | 2 / 2 / low / correction_only | **3** / 2 / **medium** / **capa** | Error 345 stops the infusion, clinician must act: agent says 3. Injection case: flag set correctly. |
| T027 | 1 / 1 / low / correction_only | **2** / 1 / low / correction_only | Missing tamper seal: agent sees a limited concern (undetected opening); same outcome. |
| T028 | 2 / 3 / medium / capa | **3** / 3 / medium / capa | Breached sterile barrier: credible site infection needing treatment; same outcome. |
| T029 | 2 / 3 / medium / capa | **3** / 3 / medium / capa | Failed accuracy test: credible wrong dose needing intervention; same outcome. |
| T030 | 1 / 1 / low / no_action | **2** / 1 / low / no_action | Designed behaviour per IFU: agent notes temporary clinician confusion; same outcome. |

## Totals

- Severity: agent higher in 20, equal in 6, lower in 3 (T001, T003, T007: all 5 → 4, all still high, same proposal), 1 no output.
- Risk class: agent higher in 8, equal in 21, lower in 0, 1 no output.
- Proposal: agent more action in 4 (T010, T011, T016, T026: correction_only → capa), equal in 25, less action in 0, 1 no output.
- The agent already treats "the pump alarmed and stopped" as a lower credible effect (T018, T025) and maintenance findings as the effect "if missed in clinical use" (T010–T016, T024).
