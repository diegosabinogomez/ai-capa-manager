"""PO final labels of triage dataset v1 (2026-11-22), after the rule check and the second look.

Data module read by build_dataset.py. case_id -> (severity, occurrence, proposal, duplicate_of,
rationale). Rationales are the PO's own words translated to English by Claude; the PO confirmed
the translation in chat on 2026-11-22. Risk class is derived from severity and occurrence.
"""

L = {
    "T001": (5, 3, "capa", None, "Over-infusion that required a reversal medication and BiPAP to stabilise the patient: high risk. The open CAPA is about a different problem."),
    "T002": (2, 1, "correction_only", None, "Blood backflow into the set with no reported harm; the credible effect is an occluded line and an interrupted treatment, other effects look remote. No similar event in the window: low risk."),
    "T003": (5, 3, "capa", None, "Over-infusion of parenteral nutrition that led to a seizure in an infant: high risk. The open CAPA is about another problem, so this is the first CAPA for this issue."),
    "T004": (4, 1, "capa", None, "Patient hospitalised after an unspecified pump malfunction: high risk. The report gives no further information."),
    "T005": (5, 3, "duplicate", "CAPA-2024-003", "High risk because of the air embolism. Open CAPA-2024-003 (air-in-line detector fails to detect air) covers this problem."),
    "T006": (3, 4, "capa", None, "Treatment interruption that needed clinical intervention; high risk with many recurrences."),
    "T007": (5, 1, "capa", None, "Over-infusion; the pump does not seem to control the infused volume. High risk and no open CAPA covers it."),
    "T008": (3, 5, "capa", None, "Possible under-delivery of insulin from a leaking reservoir; high risk with many similar cases."),
    "T009": (2, 3, "capa", None, "Battery does not hold a charge: minor, temporary, no medical intervention. Medium risk, but a recurring issue, so a CAPA."),
    "T010": (1, 2, "correction_only", None, "No effect on safety or performance; a test detects the problem. Low risk: the pump is repaired."),
    "T011": (1, 4, "correction_only", None, "No effect on safety or performance; found during preventive maintenance. Low risk: the pump is repaired."),
    "T012": (1, 1, "correction_only", None, "No effect on safety or performance; found during preventive maintenance. Low risk: the pump is repaired. No open CAPA."),
    "T013": (3, 3, "capa", None, "A faulty occlusion sensor could miss an occlusion (reversible harm or loss of performance needing intervention). No open CAPA, and an occlusion can be dangerous."),
    "T014": (1, 1, "correction_only", None, "No effect on safety or performance; found during preventive maintenance. Low risk: the pump is repaired. No open CAPA."),
    "T015": (2, 3, "no_action", None, "The manufacturer could not reproduce the communication failure and found no fault, so the event is not a confirmed nonconformity, as the procedure requires for no action."),
    "T016": (1, 1, "correction_only", None, "No effect on safety or performance; found during preventive maintenance; no recurrence of this failure seen. Low risk: the pump is repaired."),
    "T017": (3, 3, "capa", None, "Therapy interruption (reversible, may need intervention). Medium risk; no CAPA yet but several similar cases."),
    "T018": (1, 1, "correction_only", None, "No effect on safety or performance. Low risk: replace or repair the pump."),
    "T019": (2, 4, "capa", None, "Short delay until the pump is changed; low severity, but the failure recurs often, so a CAPA."),
    "T020": (3, 4, "capa", None, "Insulin under-delivery with high blood glucose needing correction (severity 3, possibly 4). High risk and no open CAPA covers it."),
    "T021": (1, 3, "duplicate", "CAPA-2024-016", "No effect on safety or performance; found during preventive maintenance. Open CAPA-2024-016 covers corrosion found at maintenance."),
    "T022": (3, 4, "duplicate", "CAPA-2024-017", "Occlusion with therapy interruption (reversible, may need intervention). Open CAPA-2024-017 covers recurring insulin flow blocked alarms."),
    "T023": (2, 5, "duplicate", "CAPA-2024-020", "The pump did not work because of a faulty occlusion-sensor reading ('cassette not attached'). Open CAPA-2024-020 covers this error."),
    "T024": (1, 1, "correction_only", None, "No effect on safety or performance; found during preventive maintenance, and an alarm should trigger. Low risk."),
    "T025": (1, 3, "duplicate", "CAPA-2024-023", "No effect on safety or performance; the module raises an error. Open CAPA-2024-023 covers mechanism error codes from worn or deformed parts."),
    "T026": (2, 2, "correction_only", None, "Minor, temporary, no medical intervention; the faulty pump is replaced. The same thermistor error once before in the last 12 months; still low risk, so correction only."),
    "T027": (1, 1, "correction_only", None, "Cosmetic defect: the seal may have been broken in many ways, which does not mean the pump is faulty. Low risk."),
    "T028": (2, 3, "capa", None, "Sterile packaging not intact and use not ruled out, so an infection is credible. Medium risk; similar cases before, so a CAPA."),
    "T029": (2, 3, "capa", None, "Failed accuracy test; pump alarms do not detect inaccurate delivery, so a wrong dose is credible if undetected. Medium risk; similar cases before, so a CAPA."),
    "T030": (1, 1, "no_action", None, "Not a nonconformity: the lower infused total is the designed behaviour after an occlusion, described in the instructions for use; the pump performed as expected."),
}
