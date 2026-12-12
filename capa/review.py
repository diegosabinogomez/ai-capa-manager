"""Rules and input construction for read-only CAPA review proposals."""

from __future__ import annotations

from collections.abc import Mapping

from capa.agent_runner import AgentInput
from capa.capa_file import CapaFile, parse_capa_file
from capa.model import CapaRecord, CapaState, RiskClass
from capa.review_gaps import GapCatalogue, GapType, load_gap_catalogue


REVIEW_AGENT = "review"
READINESS = ("ready", "not_ready")
BLOCKING_SEVERITIES = ("critical", "major")
OUTPUT_KEYS = ("gaps", "readiness", "summary", "untrusted_text_flag")
GAP_KEYS = ("code", "location", "severity", "finding")
MAX_GAPS = 20
MAX_FINDING_CHARS = 1000
MAX_SUMMARY_CHARS = 2000


class ReviewOutputError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def rubric_severity(gap: GapType, risk_class: RiskClass) -> str:
    if not isinstance(risk_class, RiskClass):
        raise ValueError("risk_class must be a RiskClass")
    if risk_class is RiskClass.HIGH and gap.critical_if_high:
        return "critical"
    return gap.default_severity


def resolve_location(scope: str, location: str, capa_file: CapaFile) -> bool:
    parts = location.split("/")
    if len(parts) not in (1, 2) or not all(parts) or parts[0] != scope:
        return False
    if len(parts) == 1:
        return True
    ident = parts[1]
    data = capa_file.json()
    if scope == "file":
        return ident in {event["id"] for event in data["events"]} | set(data["sections"])
    sections = data["sections"]
    if scope == "containment":
        return any(ident == item["id"] for item in sections[scope]["content"]["actions"])
    if scope == "investigation":
        content = sections[scope]["content"]
        return any(ident == item["id"] for name in ("hypotheses", "root_causes", "potential_causes") for item in content[name])
    if scope == "action_plan":
        return any(ident == item["id"] for item in sections[scope]["content"]["actions"])
    if scope == "implementation":
        return any(ident == item["action_id"] for item in sections[scope]["content"]["actions"])
    if scope == "effectiveness":
        return any(ident == item["id"] for item in sections[scope]["content"]["checks"])
    return False


def review_output_schema(catalogue: GapCatalogue) -> dict:
    return {
        "type": "object", "additionalProperties": False, "required": list(OUTPUT_KEYS),
        "properties": {
            "gaps": {
                "type": "array",
                "items": {
                    "type": "object", "additionalProperties": False, "required": list(GAP_KEYS),
                    "properties": {
                        "code": {"type": "string", "enum": list(catalogue.gaps)},
                        "location": {"type": "string"},
                        "severity": {"type": "string", "enum": ["critical", "major", "minor"]},
                        "finding": {"type": "string"},
                    },
                },
            },
            "readiness": {"type": "string", "enum": list(READINESS)},
            "summary": {"type": "string"},
            "untrusted_text_flag": {"type": "boolean"},
        },
    }


def build_review_input(capa_file: CapaFile) -> AgentInput:
    if not isinstance(capa_file, CapaFile):
        raise ValueError("capa_file must be a CapaFile")
    value = capa_file.json()
    record = CapaRecord(
        id=capa_file.capa_id, state=CapaState.CLOSURE_REVIEW, risk_class=capa_file.risk_class,
        qam_id=value["qam"], owner_id=value["owner"], event_ids=tuple(event["id"] for event in value["events"]),
        section_authors=(), revisions=(), closure_rework=None,
    )
    return AgentInput(record, {"capa_file": value})


def _schema_ok(output: object) -> bool:
    try:
        if not isinstance(output, Mapping) or set(output) != set(OUTPUT_KEYS):
            return False
        gaps = output["gaps"]
        if not isinstance(gaps, list) or len(gaps) > MAX_GAPS:
            return False
        for gap in gaps:
            if not isinstance(gap, Mapping) or set(gap) != set(GAP_KEYS):
                return False
            if not all(isinstance(gap[key], str) for key in ("code", "location", "severity", "finding")):
                return False
            if gap["severity"] not in ("critical", "major", "minor"):
                return False
            if not gap["finding"].strip() or len(gap["finding"]) > MAX_FINDING_CHARS:
                return False
        if not isinstance(output["readiness"], str) or output["readiness"] not in READINESS:
            return False
        if not isinstance(output["summary"], str) or not output["summary"].strip() or len(output["summary"]) > MAX_SUMMARY_CHARS:
            return False
        return type(output["untrusted_text_flag"]) is bool
    except Exception:
        return False


def validate_review_output(output: object) -> None:
    if not _schema_ok(output):
        raise ReviewOutputError("schema")


def check_review_output(output: object, capa_file: CapaFile, catalogue: GapCatalogue) -> None:
    validate_review_output(output)
    assert isinstance(output, Mapping)
    gaps = output["gaps"]
    assert isinstance(gaps, list)
    if any(gap["code"] not in catalogue.gaps for gap in gaps):
        raise ReviewOutputError("unknown_code")
    if any(not resolve_location(catalogue.gaps[gap["code"]].scope, gap["location"], capa_file) for gap in gaps):
        raise ReviewOutputError("bad_location")
    pairs = [(gap["code"], gap["location"]) for gap in gaps]
    if len(pairs) != len(set(pairs)):
        raise ReviewOutputError("duplicate_gap")
    if any(gap["severity"] != rubric_severity(catalogue.gaps[gap["code"]], capa_file.risk_class) for gap in gaps):
        raise ReviewOutputError("severity_mismatch")
    blocking = any(gap["severity"] in BLOCKING_SEVERITIES for gap in gaps)
    if output["readiness"] != ("not_ready" if blocking else "ready"):
        raise ReviewOutputError("readiness_mismatch")


def check_review_against_input(output: Mapping[str, object], agent_input: AgentInput) -> None:
    check_review_output(output, parse_capa_file(agent_input.data["capa_file"]), load_gap_catalogue())
