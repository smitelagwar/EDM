"""Run the mandatory interactive desktop checks and write a text-only report."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_CASES = {
    "L1": "tests.live.test_capture_live::test_gdi_pixel_colors",
    "L2": "tests.live.test_capture_live::test_window_capture_size",
    "L2b": "tests.live.test_uia_live::test_uia_button_click",
    "L3": "tests.live.test_capture_live::test_occluded_window_uses_wgc_or_printwindow",
    "L4": "tests.live.test_actions_live::test_click_accuracy",
    "L5": "tests.live.test_actions_live::test_click_norm1000_accuracy",
    "L6": "tests.live.test_actions_live::test_type_unicode",
    "L7": "tests.live.test_actions_live::test_drag_and_scroll",
    "L8": "tests.live.test_ocr_live::test_find_text_turkish",
    "L9": "tests.live.test_actions_live::test_stale_after_move",
    "L10": "tests.live.test_actions_live::test_killswitch_mid_sequence",
    "L11": "tests.live.test_snip_live::test_snip_driven_by_edm",
    "L12": "tests.live.test_actions_live::test_draw_path_continuous",
}

type Results = dict[str, tuple[str, str]]


def read_junit(report: Path) -> Results:
    results: Results = {}
    for case in ElementTree.parse(report).iter("testcase"):
        identity = f"{case.get('classname')}::{case.get('name')}"
        if identity in results:
            results[identity] = ("FAIL", "Duplicate test result")
            continue
        for tag, status in (("error", "FAIL"), ("failure", "FAIL"), ("skipped", "SKIPPED")):
            detail = case.find(tag)
            if detail is not None:
                results[identity] = (status, detail.get("message", ""))
                break
        else:
            results[identity] = ("PASS", "")
    return results


def evaluate(results: Results, pytest_code: int) -> tuple[str, Results]:
    required = {
        case_id: results.get(identity, ("MISSING", "No test result"))
        for case_id, identity in REQUIRED_CASES.items()
    }
    statuses = {status for status, _ in required.values()}
    if "FAIL" in statuses or pytest_code not in {0, 5}:
        return "FAIL", required
    if statuses != {"PASS"} or pytest_code == 5:
        return "INCOMPLETE", required
    return "PASS", required


def _cell(value: str) -> str:
    return " ".join(value.split()).replace("|", r"\|")


def _report(
    status: str,
    cases: Results,
    doctor: dict[str, Any],
    run_detail: str,
) -> Path:
    now = datetime.now().astimezone()
    folder = ROOT / "docs" / "acceptance"
    folder.mkdir(exist_ok=True)
    path = folder / f"live-{now:%Y-%m-%d-%H%M%S}-{uuid4().hex[:8]}.md"
    session = doctor.get("session", {})
    lines = [
        "# EDM canlı kabul raporu",
        "",
        f"- **Durum** `{status}`",
        f"- **Zaman** {now.isoformat(timespec='seconds')}",
        f"- **Sürüm** EDM {doctor.get('version')} / Windows {doctor.get('os_build')}"
        f" / Python {doctor.get('python')}",
        f"- **Oturum** {session.get('station')}\\{session.get('thread_desktop')}"
        f" ({session.get('state')})",
        f"- **DPI farkındalığı** {doctor.get('dpi_awareness')}",
        f"- **Monitörler** `{json.dumps(doctor.get('monitors', []))}`",
        f"- **Koşu bilgisi** {run_detail}",
        "",
        "| ID | Test | Durum | Not |",
        "| --- | --- | --- | --- |",
    ]
    for case_id, (outcome, detail) in cases.items():
        lines.append(f"| {case_id} | `{REQUIRED_CASES[case_id]}` | {outcome} | {_cell(detail)} |")
    lines.extend(
        ("", "Gerçek uygulama denemeleri için [M1–M8 raporu](TEMPLATE.md) kullanılır.", "")
    )
    with path.open("x", encoding="utf-8") as report:
        report.write("\n".join(lines))
    return path


def main() -> int:
    # Each subprocess uses the real backend and returns UTF-8 structured data.
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    env.pop("EDM_FAKE", None)
    try:
        probe = subprocess.run(
            [sys.executable, "-m", "edm", "doctor"],
            cwd=ROOT,
            env=env,
            capture_output=True,
            encoding="utf-8",
            check=True,
            timeout=20,
        )
        doctor = json.loads(probe.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        print(f"edm doctor failed: {exc}", file=sys.stderr)
        return 1
    if doctor.get("session", {}).get("state") != "ok":
        cases = dict.fromkeys(REQUIRED_CASES, ("SKIPPED", "Interactive desktop unavailable"))
        path = _report("LIVE-PENDING", cases, doctor, "Pytest was not started.")
        print(f"LIVE-PENDING · {path}")
        return 3

    with tempfile.TemporaryDirectory(prefix="edm-live-") as temporary:
        junit = Path(temporary) / "junit.xml"
        try:
            run = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "tests/live",
                    "-m",
                    "live",
                    "--timeout=120",
                    "-p",
                    "no:cacheprovider",
                    f"--junitxml={junit}",
                    "-v",
                ],
                cwd=ROOT,
                env=env,
                check=False,
                timeout=len(REQUIRED_CASES) * 120 + 60,
            )
            code = run.returncode
            detail = f"pytest exit={code}"
        except (OSError, subprocess.TimeoutExpired) as exc:
            code = 1
            detail = f"Pytest stopped: {type(exc).__name__}"
        try:
            results = read_junit(junit)
        except (OSError, ElementTree.ParseError):
            results = {}
            detail += ", no readable JUnit report"
            if code != 5:
                code = 1

    status, cases = evaluate(results, code)
    path = _report(status, cases, doctor, detail)
    print(f"{status} · {path}")
    return {"PASS": 0, "FAIL": 1, "INCOMPLETE": 2}[status]


if __name__ == "__main__":
    raise SystemExit(main())
