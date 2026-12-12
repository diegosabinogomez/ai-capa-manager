import pytest

from capa.capa_file import CapaFileError, check_section
from capa.model import Section
from tests.product.conftest import SECTION_CONTENT, investigation_content


@pytest.mark.req("APR-1")
@pytest.mark.parametrize(
    "name",
    ["", "a", "risk", "zzz", "unknown", "problem_risk ", "problem_risks"],
)
def test_check_section_refuses_unknown_names_on_both_sides_of_problem_risk(name):
    with pytest.raises(CapaFileError) as error:
        check_section(name, {}, set())

    assert error.value.code == "bad_value"


@pytest.mark.req("APR-1")
@pytest.mark.parametrize(
    "name, content",
    [
        (Section.PROBLEM_RISK.value, SECTION_CONTENT[Section.PROBLEM_RISK]),
        (Section.CONTAINMENT.value, SECTION_CONTENT[Section.CONTAINMENT]),
        (Section.INVESTIGATION.value, investigation_content()),
        (Section.ACTION_PLAN.value, SECTION_CONTENT[Section.ACTION_PLAN]),
        (Section.IMPLEMENTATION.value, SECTION_CONTENT[Section.IMPLEMENTATION]),
        (Section.EFFECTIVENESS.value, SECTION_CONTENT[Section.EFFECTIVENESS]),
    ],
)
def test_check_section_accepts_valid_content_for_each_known_name(name, content):
    check_section(name, content, set())
