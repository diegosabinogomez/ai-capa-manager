# CAPA process — swimlanes

Version: `sop/SOP-CAPA-001.md` rev 0.14 and `DOMAIN_MODEL.md` as of 2026-11-14 (DRAFT, written as a
design before the code). When the SOP or the domain model change, these diagrams are updated in
the same commit.

## End to end

Who does what in each phase, from the quality event to closure. Lanes: event source, system
(deterministic state machine and audit trail), AI agents (draft / review, sign nothing), humans
(CAPA owner, QA Manager, Head of Quality, action owners) and the other SOPs the CAPA links to.

![CAPA process swimlane](capa-swimlane.svg)

## One section

This is the target design. The prototype registers agents for triage, root-cause analysis and
closure review only, so the agent steps below are not all implemented.

The loop that runs for every section (problem & risk, containment, investigation, action plan,
implementation, effectiveness): agent draft → agent critique → author confirms each statement with
evidence → final review → gaps → QA Manager approval.

![CAPA section workflow](capa-section-workflow.svg)

## Notes

- The diagrams summarise the SOP; where they differ, the SOP wins.
- Signatures are simulated in the demo (`DOMAIN_MODEL.md` §5.1).
- Other SOPs (CMP, MDR, NC, CHG, REC, RM) are not written; the CAPA only stores the link and
  blocks on it (SOP §2.3).
- Synthetic demo process, designed to support ISO 13485:2016 §8.5 and FDA QMSR; not validated for
  production use.
