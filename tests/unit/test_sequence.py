from __future__ import annotations

import pytest

from edm.actions.sequence import Step
from edm.errors import EdmError, ErrorCode
from edm.service import Edm
from edm.win32.input import KEYEVENTF_UNICODE


def test_sequence_validates_all_first(fake_edm: Edm) -> None:
    shot = fake_edm.screenshot(target="screen")
    obs_id = shot.payload["observation"]["id"]

    steps = [
        Step("click", {"observation_id": obs_id, "x": 156.25, "y": 156.25}),
        Step("type_text", {"text": "hello"}),
        Step("unknown_tool", {}),
    ]
    with pytest.raises(EdmError) as exc_info:
        fake_edm.run_sequence(steps)
    assert exc_info.value.code == ErrorCode.INVALID_ARGUMENT
    assert fake_edm.input_sink.events == []


def test_sequence_max_25(fake_edm: Edm) -> None:
    steps = [Step("type_text", {"text": "a"}) for _ in range(26)]
    with pytest.raises(EdmError) as exc_info:
        fake_edm.run_sequence(steps)
    assert exc_info.value.code == ErrorCode.INVALID_ARGUMENT
    assert fake_edm.input_sink.events == []


def test_sequence_stops_on_error(fake_edm: Edm) -> None:
    steps = [
        Step("type_text", {"text": "ok"}),
        Step("click", {"observation_id": "o-missing", "x": 10, "y": 10}),
        Step("type_text", {"text": "never"}),
    ]
    # Pre-validation catches o-missing before any event is sent!
    with pytest.raises(EdmError) as exc_info:
        fake_edm.run_sequence(steps, stop_on_error=True)
    assert exc_info.value.code == ErrorCode.OBSERVATION_NOT_FOUND
    assert fake_edm.input_sink.events == []

    # Runtime error mid-sequence (2nd step fails at runtime)
    orig_send = fake_edm.input_sink.send
    call_n = 0

    def _fail_second(events):  # type: ignore[no-untyped-def]
        nonlocal call_n
        call_n += 1
        if call_n == 2:
            raise EdmError(ErrorCode.INPUT_BLOCKED, "blocked at step 2")
        return orig_send(events)

    fake_edm.input_sink.send = _fail_second  # type: ignore[method-assign]
    res = fake_edm.run_sequence(
        [
            Step("type_text", {"text": "a"}),
            Step("type_text", {"text": "b"}),
            Step("type_text", {"text": "c"}),
        ],
        stop_on_error=True,
    )
    assert res.payload["ok"] is False
    assert res.payload["error"]["code"] == "INPUT_BLOCKED"
    assert res.payload["details"]["completed"] == 1
    assert len(res.payload["details"]["steps"]) == 2


def test_sequence_continue_when_flag_false(fake_edm: Edm) -> None:
    orig_send = fake_edm.input_sink.send
    call_n = 0

    def _fail_second(events):  # type: ignore[no-untyped-def]
        nonlocal call_n
        call_n += 1
        if call_n == 2:
            raise EdmError(ErrorCode.INPUT_BLOCKED, "blocked at step 2")
        return orig_send(events)

    fake_edm.input_sink.send = _fail_second  # type: ignore[method-assign]
    res = fake_edm.run_sequence(
        [
            Step("type_text", {"text": "a"}),
            Step("type_text", {"text": "b"}),
            Step("type_text", {"text": "c"}),
        ],
        stop_on_error=False,
    )
    assert res.payload["details"]["completed"] == 2
    assert len(res.payload["details"]["steps"]) == 3
    assert res.payload["details"]["steps"][1]["ok"] is False
    assert res.payload["details"]["steps"][2]["ok"] is True


def test_sequence_aborts_on_killswitch_midway(fake_edm: Edm) -> None:
    orig_send = fake_edm.input_sink.send
    call_n = 0

    def _abort_after_two(events):  # type: ignore[no-untyped-def]
        nonlocal call_n
        res = orig_send(events)
        call_n += 1
        if call_n == 2:
            fake_edm.killswitch.signal()
        return res

    fake_edm.input_sink.send = _abort_after_two  # type: ignore[method-assign]
    res = fake_edm.run_sequence(
        [
            Step("type_text", {"text": "1"}),
            Step("type_text", {"text": "2"}),
            Step("type_text", {"text": "3"}),
            Step("type_text", {"text": "4"}),
        ],
        stop_on_error=False,
    )
    assert res.payload["ok"] is False
    assert res.payload["error"]["code"] == "ABORTED_BY_USER"
    assert res.payload["details"]["completed"] == 2
    assert len(res.payload["details"]["steps"]) == 3


@pytest.mark.parametrize("attempt", range(10))
def test_expected_dialog_does_not_replay_input(
    fake_edm: Edm, monkeypatch: pytest.MonkeyPatch, attempt: int
) -> None:
    from edm.fakes import fake_windows

    polls = 0

    def windows():
        nonlocal polls
        polls += 1
        return fake_windows() if polls >= 2 else []

    monkeypatch.setattr(fake_edm, "_windows_provider", windows)
    result = fake_edm.run_sequence(
        [
            {
                "tool": "type_text",
                "args": {"text": str(attempt)},
                "expect": {"kind": "window", "query": "exe:fake.exe", "timeout_s": 1},
            }
        ]
    )
    assert result.payload["ok"]
    assert result.payload["details"]["last_completed_index"] == 0
    verification = result.payload["details"]["steps"][0]["verification"]
    assert verification["kind"] == "window"
    assert verification["matched"] is True
    assert len(fake_edm.input_sink.events) == 2


@pytest.mark.parametrize("attempt", range(10))
def test_timeout_reports_uncertain_side_effect_without_retry(fake_edm: Edm, attempt: int) -> None:
    from edm.fakes import FakeInputSink

    assert isinstance(fake_edm.input_sink, FakeInputSink)
    result = fake_edm.run_sequence(
        [
            {"tool": "key_state", "args": {"key": "shift", "action": "down"}},
            {
                "tool": "type_text",
                "args": {"text": str(attempt)},
                "expect": {"kind": "window", "query": "exe:never.exe", "timeout_s": 0.01},
            },
            {"tool": "type_text", "args": {"text": "skipped"}},
        ],
        stop_on_error=False,
    )
    assert not result.payload["ok"]
    assert result.payload["error"]["code"] == "TIMEOUT"
    assert result.payload["error"]["retryable"] is False
    assert result.payload["details"]["last_completed_index"] == 0
    assert len(result.payload["details"]["steps"]) == 2
    assert result.payload["details"]["steps"][1]["action_state"] == "sent"
    assert (
        len(
            [
                e
                for e in fake_edm.input_sink.events
                if e["type"] == "key" and e["flags"] & KEYEVENTF_UNICODE
            ]
        )
        == 2
    )
    assert not fake_edm.input_sink.held_vks


def test_invalid_expectation_is_rejected_before_input(fake_edm: Edm) -> None:
    with pytest.raises(EdmError) as err:
        fake_edm.run_sequence(
            [
                {"tool": "type_text", "args": {"text": "skip"}},
                {
                    "tool": "type_text",
                    "args": {"text": "skip too"},
                    "expect": {"kind": "window", "query": "hwnd:nope"},
                },
            ]
        )
    assert err.value.code is ErrorCode.INVALID_ARGUMENT
    assert not fake_edm.input_sink.events


@pytest.mark.parametrize("attempt", range(10))
def test_moved_window_returns_fresh_observation_without_click(
    fake_edm: Edm, monkeypatch: pytest.MonkeyPatch, attempt: int
) -> None:
    from dataclasses import replace

    from edm.fakes import FakeInputSink, fake_windows
    from edm.geometry import Rect

    assert isinstance(fake_edm.input_sink, FakeInputSink)
    original = fake_windows()[0]
    moved = replace(original, rect=Rect(110 + attempt, 100, 910 + attempt, 700))
    window = original
    monkeypatch.setattr(fake_edm, "_windows_provider", lambda: [window])
    backend = fake_edm.capture_backends["gdi"]
    capture_window = backend.capture_window
    monkeypatch.setattr(
        backend,
        "capture_window",
        lambda hwnd: replace(capture_window(hwnd), screen_rect=window.rect),
    )
    observation = fake_edm.screenshot("window:hwnd:1001").payload["observation"]
    window = moved
    result = fake_edm.run_sequence(
        [
            {
                "tool": "click",
                "args": {"observation_id": observation["id"], "x": 20, "y": 20},
                "expect": {"kind": "window", "query": "hwnd:1001"},
            }
        ],
    )
    assert result.payload["error"]["code"] == "STALE_OBSERVATION"
    assert result.payload["details"]["last_completed_index"] is None
    assert result.payload["observation"]["id"] != observation["id"]
    assert result.payload["observation"]["frame_rect"] == moved.rect.as_list()
    assert fake_edm.input_sink.events == []


def test_sequence_verifies_uia_field_value(fake_edm: Edm, monkeypatch: pytest.MonkeyPatch) -> None:
    from dataclasses import replace

    from edm.fakes import FakeUiaProvider

    provider = FakeUiaProvider()
    provider.items[1] = replace(provider.items[1], value="Ölçü 5")
    monkeypatch.setattr(fake_edm, "_uia_provider", provider)
    result = fake_edm.run_sequence(
        [
            {
                "tool": "type_text",
                "args": {"text": "Ölçü 5"},
                "expect": {
                    "kind": "value",
                    "target": "window:hwnd:1001",
                    "query": "editMain",
                    "value": "Ölçü 5",
                    "timeout_s": 0.5,
                },
            }
        ]
    )
    assert result.payload["ok"]
    assert result.payload["details"]["steps"][0]["verification"] == {
        "kind": "value",
        "query": "editMain",
        "hwnd": 1001,
        "matched": True,
    }


def test_abort_during_verification_releases_held_keys(
    fake_edm: Edm, monkeypatch: pytest.MonkeyPatch
) -> None:
    from edm.fakes import FakeInputSink

    assert isinstance(fake_edm.input_sink, FakeInputSink)
    triggered = False

    def windows():
        nonlocal triggered
        triggered = True
        return []

    monkeypatch.setattr(fake_edm.killswitch, "triggered", lambda: triggered)
    monkeypatch.setattr(fake_edm, "_windows_provider", windows)
    result = fake_edm.run_sequence(
        [
            {
                "tool": "key_state",
                "args": {"key": "shift", "action": "down"},
                "expect": {"kind": "window", "query": "hwnd:1001", "timeout_s": 1},
            }
        ]
    )
    assert result.payload["error"]["code"] == "ABORTED_BY_USER"
    assert result.payload["details"]["steps"][0]["action_state"] == "sent"
    assert fake_edm.input_sink.held_vks == set()


def test_blocked_native_verify_releases_input_at_deadline(
    fake_edm: Edm, monkeypatch: pytest.MonkeyPatch
) -> None:
    import threading
    import time

    from edm.actions import waits
    from edm.fakes import FakeInputSink

    assert isinstance(fake_edm.input_sink, FakeInputSink)
    probe_lock = threading.Lock()
    started = threading.Event()
    unblock = threading.Event()

    def blocked(_image, _lang):
        started.set()
        unblock.wait(timeout=2.0)
        return []

    monkeypatch.setattr(waits, "_VERIFICATION_PROBE", probe_lock)
    monkeypatch.setattr(fake_edm, "_ocr_fn", blocked)
    start = time.monotonic()
    try:
        result = fake_edm.run_sequence(
            [
                {
                    "tool": "key_state",
                    "args": {"key": "shift", "action": "down"},
                    "expect": {
                        "kind": "text",
                        "target": "region:0,0,32,32",
                        "query": "Tamam",
                        "timeout_s": 0.3,
                    },
                }
            ]
        )
        assert started.is_set()
        assert result.payload["error"]["code"] == "TIMEOUT"
        assert time.monotonic() - start < 1.5
        assert not fake_edm.input_sink.held_vks
    finally:
        unblock.set()
        if probe_lock.acquire(timeout=2.0):
            probe_lock.release()


def test_expect_observes_owned_window_before_it_goes_away(
    fake_edm: Edm, monkeypatch: pytest.MonkeyPatch
) -> None:
    from edm import service
    from edm.fakes import fake_windows

    probes = 0

    def list_windows(*, include_owned: bool = False):
        if not include_owned:
            return []
        nonlocal probes
        probes += 1
        return fake_windows() if probes == 1 else []

    monkeypatch.setattr(service, "list_windows", list_windows)
    monkeypatch.setattr(fake_edm, "_windows_provider", list_windows)
    result = fake_edm.run_sequence(
        [
            {
                "tool": "press_keys",
                "args": {"keys": "escape"},
                "expect": {"kind": "window_gone", "query": "hwnd:1001", "timeout_s": 1},
            }
        ]
    )
    assert result.payload["ok"]
    assert probes == 2
