"""Regressions for a technically successful but incomplete pytest run."""

import runpy
from pathlib import Path

import pytest

_script = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "scripts" / "live_acceptance.py")
)
REQUIRED_CASES = _script["REQUIRED_CASES"]
evaluate = _script["evaluate"]
read_junit = _script["read_junit"]


@pytest.mark.parametrize(
    ("case_xml", "outcome"),
    [
        (
            '<testcase classname="tests.live.test_capture_live" name="test_gdi_pixel_colors">'
            '<skipped message="fixture unavailable" /></testcase>',
            "SKIPPED",
        ),
        ("", "MISSING"),
    ],
)
def test_exit_zero_cannot_hide_an_incomplete_live_case(
    tmp_path: Path, case_xml: str, outcome: str
) -> None:
    report = tmp_path / "outcomes.xml"
    other_cases = []
    for case_id, identity in REQUIRED_CASES.items():
        if case_id == "L1":
            continue
        classname, name = identity.split("::")
        other_cases.append(f'<testcase classname="{classname}" name="{name}" />')
    rows = "".join(other_cases)
    report.write_text(
        f"<testsuites><testsuite>{rows}{case_xml}</testsuite></testsuites>", encoding="utf-8"
    )
    status, results = evaluate(read_junit(report), pytest_code=0)
    assert status == "INCOMPLETE"
    assert results["L1"][0] == outcome
    assert all(results[case_id][0] == "PASS" for case_id in REQUIRED_CASES if case_id != "L1")


def test_required_cases_include_l2b_and_only_allow_pass_on_full_success() -> None:
    assert len(REQUIRED_CASES) == 13
    assert "L2b" in REQUIRED_CASES
    rows = {name: ("PASS", "") for name in REQUIRED_CASES.values()}
    assert evaluate(rows, pytest_code=0)[0] == "PASS"
    rows[REQUIRED_CASES["L2b"]] = ("FAIL", "test error")
    assert evaluate(rows, pytest_code=1)[0] == "FAIL"
