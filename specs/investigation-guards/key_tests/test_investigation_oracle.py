"""Key test: the three INVESTIGATION guards agree with an oracle written from the spec alone
(investigation-guards spec).

`oracle_guards` was written by a read-only Codex run given only the spec's *Change* step 2
(`logs/critique/investigation-guards/oracle-from-codex.md`, prompt `oracle-prompt.md`); it is copied
here without changing its logic. It covers well-formed investigations; malformed ones are generated
by a fixed list of breaks and must give `investigation_malformed` from every guard.
"""

from __future__ import annotations

from datetime import datetime, timezone

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
import pytest

from capa.guards import cause_evidence_documented, root_cause_not_found_documented, scope_extension_documented
from capa.model import CapaState, Role, User
from capa.signatures import SimulatedIdentity
from capa.state_machine import StateMachine
from tests.product.conftest import advance, open_capa


# ---- oracle (Codex, from the spec text only; logic unchanged) -----------------------------------

def oracle_guards(
    content: dict, basis: str
) -> tuple[str | None, str | None, str | None]:
    if basis == "root_cause" and not content["root_causes"]:
        cause = "no_root_cause"
    elif basis == "potential_cause" and not content["potential_causes"]:
        cause = "no_potential_cause"
    elif any(
        not item["evidence"]
        for item in content["root_causes"] + content["potential_causes"]
    ):
        cause = "cause_without_evidence"
    else:
        cause = None

    if not content["scope_extension"]:
        scope = "no_scope_extension"
    elif any(item["affected"] is None for item in content["scope_extension"]):
        scope = "scope_item_undecided"
    elif any(not item["evidence"] for item in content["scope_extension"]):
        scope = "scope_item_without_evidence"
    else:
        scope = None

    not_found = content["root_cause_not_found"]
    if basis != "probable_cause":
        root_not_found = "not_found_unexpected" if not_found is not None else None
    elif not_found is None:
        root_not_found = "not_found_missing"
    elif not not_found["probable_cause_ids"]:
        root_not_found = "no_probable_cause"
    elif any(
        cause_id in not_found["probable_cause_ids"][:index]
        for index, cause_id in enumerate(not_found["probable_cause_ids"])
    ):
        root_not_found = "probable_cause_duplicate"
    elif any(
        cause_id not in [hypothesis["id"] for hypothesis in content["hypotheses"]]
        for cause_id in not_found["probable_cause_ids"]
    ):
        root_not_found = "probable_cause_unknown"
    elif any(
        hypothesis["outcome"] == "ruled_out"
        and hypothesis["id"] in not_found["probable_cause_ids"]
        for hypothesis in content["hypotheses"]
    ):
        root_not_found = "probable_cause_ruled_out"
    elif any(
        hypothesis["outcome"] == "ruled_out" and not hypothesis["evidence"]
        for hypothesis in content["hypotheses"]
    ):
        root_not_found = "ruled_out_without_evidence"
    else:
        root_not_found = None

    return cause, scope, root_not_found


# ---- a record to save into ----------------------------------------------------------------------

_USERS = {
    "qam": User("qam", "QA Manager", frozenset({Role.QAM})),
    "hoq": User("hoq", "Head of Quality", frozenset({Role.HOQ})),
    "owner": User("owner", "CAPA Owner", frozenset()),
}
_IDS = {key: SimulatedIdentity(user) for key, user in _USERS.items()}
_STATE: dict[str, object] = {}


def _record_with(content):
    """Save `content` into one CAPA kept at INVESTIGATION (repeated saves replace the open revision)."""
    if "machine" not in _STATE:
        machine = StateMachine(_USERS, lambda: datetime(2026, 12, 3, tzinfo=timezone.utc))
        _STATE["machine"] = machine
        _STATE["id"] = advance(machine, _IDS, open_capa(machine, _IDS), CapaState.INVESTIGATION).id
    return _STATE["machine"].save_section_content(_STATE["id"], _IDS["owner"], content, "generated")


def _real(content, basis):
    record = _record_with(content)
    params = {"cause_basis": basis}
    return (cause_evidence_documented(record, params), scope_extension_documented(record, params),
            root_cause_not_found_documented(record, params))


# ---- generators ---------------------------------------------------------------------------------

TEXT = st.sampled_from(["record R-1", "test T-2", "ü log"])
EVIDENCE = st.lists(TEXT, min_size=0, max_size=2)
OUTCOMES = st.sampled_from(["confirmed", "ruled_out", "open", None])
BASES = st.sampled_from(["root_cause", "probable_cause", "potential_cause"])


@st.composite
def investigations(draw):
    numbers = draw(st.lists(st.integers(0, 99), min_size=0, max_size=4, unique=True))
    hypotheses = [{"id": f"H{n}", "text": draw(TEXT), "verification": draw(st.one_of(st.none(), TEXT)),
                   "outcome": draw(OUTCOMES), "evidence": draw(EVIDENCE)} for n in numbers]

    def causes(prefix):
        ids = draw(st.lists(st.integers(1, 99), min_size=0, max_size=3, unique=True))
        return [{"id": f"{prefix}{n}", "text": draw(TEXT), "evidence": draw(EVIDENCE)} for n in ids]

    scope = draw(st.lists(st.fixed_dictionaries({
        "item": TEXT, "affected": st.sampled_from([True, False, None]), "evidence": EVIDENCE}), min_size=0, max_size=3))
    if draw(st.booleans()):
        real = [h["id"] for h in hypotheses]
        kept = [h["id"] for h in hypotheses if h["outcome"] != "ruled_out"]
        mode = draw(st.integers(0, 4))
        if kept and mode >= 2:  # mostly distinct ids of hypotheses not ruled out: the deepest checks
            probable = draw(st.lists(st.sampled_from(kept), min_size=1, max_size=2, unique=True))
        elif real and mode == 1:
            probable = draw(st.lists(st.sampled_from(real), min_size=1, max_size=2, unique=True))
        else:
            probable = draw(st.lists(st.sampled_from(real + ["H100", "RC1", "PC1"]), min_size=0, max_size=3))
        block = {"steps": draw(TEXT), "probable_cause_ids": probable, "approved_by": None}
    else:
        block = None
    return {
        "method": draw(st.sampled_from(["5_whys", "ishikawa", "both", None])),
        "hypotheses": hypotheses, "root_causes": causes("RC"), "potential_causes": causes("PC"),
        "scope_extension": scope, "root_cause_not_found": block,
    }


BREAKS = (
    lambda c: c.pop("scope_extension"),
    lambda c: c.update(extra=1),
    lambda c: c.update(method="8d"),
    lambda c: c["hypotheses"].append({"id": "Hx", "text": "t", "verification": None, "outcome": None, "evidence": []}),
    lambda c: c["root_causes"].append({"id": "RC1", "text": " ", "evidence": []}),
    lambda c: c["scope_extension"].append({"item": "lot", "affected": "yes", "evidence": []}),
    lambda c: c.update(root_cause_not_found={"steps": "s", "probable_cause_ids": [], "approved_by": "qam"}),
)


_SETTINGS = settings(max_examples=2000, derandomize=True, deadline=None,
                     suppress_health_check=[HealthCheck.too_slow])


@pytest.mark.req("CA-b", "PA-a")
@_SETTINGS
@given(content=investigations(), basis=BASES)
def test_guards_match_the_oracle(content, basis):
    assert _real(content, basis) == oracle_guards(content, basis)


@pytest.mark.req("CA-b", "PA-a")
@settings(max_examples=150, derandomize=True, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(content=investigations(), basis=BASES, which=st.integers(0, len(BREAKS) - 1))
def test_broken_form_fails_every_guard(content, basis, which):
    BREAKS[which](content)
    assert _real(content, basis) == ("investigation_malformed",) * 3


@pytest.mark.req("CA-b", "PA-a")
def test_generator_reaches_every_code():
    seen = set()

    @settings(max_examples=2000, derandomize=True, deadline=None, database=None,
              suppress_health_check=[HealthCheck.too_slow])
    @given(content=investigations(), basis=BASES)
    def collect(content, basis):
        seen.update(oracle_guards(content, basis))

    collect()
    assert seen == {None, "no_root_cause", "no_potential_cause", "cause_without_evidence", "no_scope_extension",
                    "scope_item_undecided", "scope_item_without_evidence", "not_found_unexpected",
                    "not_found_missing", "no_probable_cause", "probable_cause_duplicate", "probable_cause_unknown",
                    "probable_cause_ruled_out", "ruled_out_without_evidence"}
