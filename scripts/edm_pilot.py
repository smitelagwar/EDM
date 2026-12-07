"""Reproducible EDM pilots using a dedicated Windows fixture and local evidence."""

from __future__ import annotations

import argparse
import base64
import ctypes
import hashlib
import json
import math
import os
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from ctypes import wintypes
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import edm
from edm.actions.windowops import focus_window
from edm.capture.select import parse_target
from edm.config import Config
from edm.errors import EdmError, ErrorCode
from edm.geometry import Point, Rect
from edm.observe.render import encode_image, make_preview
from edm.perception.ocr import match_text, ocr_image
from edm.service import Edm
from edm.win32.dpi import ensure_dpi_awareness
from edm.win32.windows import WindowInfo, window_info

TARGET = "Çizim Alanı"
FILE_NAME = "Ölçü Çizimi Şubat.txt"
FILE_BYTES = "Çizgi ve ölçü doğrulandı.\n".encode()
UNIQUE_LABELS = (
    TARGET,
    "Çizgi",
    "Dikdörtgen",
    "Çember",
    "Yay",
    "Eksen",
    "Duvar",
    "Ölçü",
    "Katman",
    "Görünüm",
    "Kesişim",
    "Yakınlaştır",
    "Uzaklaştır",
    "Hizala",
    "Döndür",
    "Taşı",
    "Kopyala",
    "Yapıştır",
    "Büyüt",
    "Küçült",
    "Yazdır",
    "Yayımla",
    "Birleştir",
    "Yerleşim",
)
DUPLICATE_LABELS = ("Önizleme", "Izgara", "Seçim")
MISSING_LABELS = ("Kalibrasyon", "Arşivleme", "Onaylama")
ICONS = ("Üçgen simgesi", "Ok simgesi", "Kare simgesi", "Artı simgesi")


def _fixture(mode: str, directory: Path, title: str) -> None:
    import tkinter as tk
    from tkinter import filedialog

    ensure_dpi_awareness()
    root = tk.Tk()
    root.title(title)
    root.geometry("860x450+100+100")
    root.resizable(False, False)
    root.attributes("-topmost", True)
    root.update()
    root.lift()
    root.focus_force()
    if mode == "dialog":
        selected = filedialog.askopenfilename(
            parent=root, title=title, initialdir=directory, filetypes=[("Text", "*.txt")]
        )
        evidence = {}
        if selected:
            path = Path(selected).resolve()
            evidence = {
                "selected_name": path.name,
                "selected_expected_path": path == (directory / FILE_NAME).resolve(),
                "sha256": (
                    hashlib.sha256(path.read_bytes()).hexdigest()
                    if path.parent == directory.resolve()
                    and path.name in {FILE_NAME, "Olcu Cizimi Subat.txt"}
                    else None
                ),
            }
        (directory / "selection.json").write_text(json.dumps(evidence), encoding="utf-8")
        root.destroy()
        return

    labels = UNIQUE_LABELS + DUPLICATE_LABELS * 2
    widgets: list[tk.Widget] = []
    for index, label in enumerate(labels):
        button = tk.Button(root, text=label, font=("Segoe UI", 13))
        button.place(x=12 + 165 * (index % 5), y=12 + 50 * (index // 5), width=148, height=37)
        widgets.append(button)
    for index in range(len(ICONS)):
        canvas = tk.Canvas(root, bg="white", highlightthickness=1, width=44, height=34)
        canvas.place(x=15 + index * 65, y=330)
        if index == 0:
            canvas.create_polygon(8, 25, 22, 6, 35, 25, outline="black", fill="")
        elif index == 1:
            canvas.create_line(6, 17, 35, 17, arrow=tk.LAST, width=2)
        elif index == 2:
            canvas.create_rectangle(9, 5, 33, 27, outline="black", width=2)
        else:
            canvas.create_line(22, 6, 22, 28, width=2)
            canvas.create_line(10, 17, 34, 17, width=2)
        widgets.append(canvas)

    root.update_idletasks()
    cases: dict[str, list[list[int]]] = {name: [] for name in MISSING_LABELS}
    for label, widget in zip(labels + ICONS, widgets, strict=True):
        if isinstance(widget, tk.Button):
            ctypes.windll.user32.SetWindowTextW(widget.winfo_id(), label)
        x, y = widget.winfo_rootx(), widget.winfo_rooty()
        cases.setdefault(label, []).append(
            [x, y, x + widget.winfo_width(), y + widget.winfo_height()]
        )
    prepared = directory / "targets.pending"
    prepared.write_text(json.dumps(cases, ensure_ascii=False), encoding="utf-8")
    prepared.replace(directory / "targets.json")
    root.mainloop()


@contextmanager
def _child(mode: str, directory: Path, title: str) -> Iterator[subprocess.Popen[bytes]]:
    # The Windows venv launcher may create a different PID for the Python process.
    interpreter = getattr(sys, "_base_executable", sys.executable)
    environment = {**os.environ, "PYTHONPATH": os.pathsep.join(path for path in sys.path if path)}
    process = subprocess.Popen(
        [interpreter, str(Path(__file__).resolve()), "fixture", mode, str(directory), title],
        stdin=subprocess.DEVNULL,
        env=environment,
    )
    try:
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=5)


def _process_windows(pid: int) -> list[WindowInfo]:
    user32 = ctypes.windll.user32
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    get_pid = user32.GetWindowThreadProcessId
    get_pid.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    get_pid.restype = wintypes.DWORD
    enumerate_windows = user32.EnumWindows
    enumerate_windows.argtypes = [callback_type, wintypes.LPARAM]
    enumerate_windows.restype = wintypes.BOOL
    handles = []

    def collect(hwnd: int, _ignored: int) -> bool:
        owner = wintypes.DWORD()
        if get_pid(hwnd, ctypes.byref(owner)) and owner.value == pid:
            handles.append(int(hwnd))
        return True

    enumerate_windows(callback_type(collect), 0)
    result = []
    for hwnd in handles:
        try:
            info = window_info(hwnd)
        except EdmError as exc:
            if exc.code != ErrorCode.WINDOW_NOT_FOUND:
                raise
            continue
        except OSError as exc:
            # A native window can be destroyed between enumeration and inspection.
            if exc.winerror not in (6, 1400, -2147024890):
                raise
            continue
        if info.visible:
            result.append(info)
    return result


def _owned_foreground(
    child: subprocess.Popen[bytes],
    title: str,
    *,
    activate: bool = False,
    dialog: bool = False,
) -> WindowInfo:
    get_foreground = ctypes.windll.user32.GetForegroundWindow
    get_foreground.argtypes = []
    get_foreground.restype = wintypes.HWND
    deadline = time.monotonic() + 5
    focused_handles = set()
    windows = []
    foreground = 0
    while time.monotonic() < deadline:
        if child.poll() is not None:
            raise RuntimeError(f"Fixture exited with code {child.returncode}.")
        foreground = get_foreground() or 0
        windows = _process_windows(child.pid)
        matching = [
            win
            for win in windows
            if win.title == title and (not dialog or win.class_name == "#32770")
        ]
        if dialog and not matching:
            matching = [win for win in windows if win.class_name == "#32770"]
        if len(matching) == 1:
            win = matching[0]
            if win.hwnd == foreground:
                return win
            if activate and win.hwnd not in focused_handles:
                focused_handles.add(win.hwnd)
                if focus_window(win.hwnd):
                    return win
        time.sleep(0.05)
    observed = [(win.hwnd, win.class_name, win.title) for win in windows]
    foreground_pid = None
    if foreground:
        try:
            foreground_pid = window_info(foreground).pid
        except EdmError as exc:
            if exc.code != ErrorCode.WINDOW_NOT_FOUND:
                raise
    raise TimeoutError(
        f"Fixture pid={child.pid} never foreground. "
        f"Visible owned windows={observed}, foreground pid={foreground_pid} hwnd={foreground}."
    )


def _dialog_trial(edm: Edm, directory: Path, candidate: bool) -> dict[str, Any]:
    title = f"EDM file pilot {uuid4().hex[:8]}"
    (directory / FILE_NAME).write_bytes(FILE_BYTES)
    (directory / "Olcu Cizimi Subat.txt").write_bytes(b"decoy\n")
    started = time.perf_counter()
    selection: dict[str, Any] = {}
    error = None
    wrong_target = False
    image_bytes = 0
    try:
        with _child("dialog", directory, title) as child:
            win = _owned_foreground(child, title, activate=True, dialog=True)
            if win.class_name != "#32770":
                raise RuntimeError(f"Expected a native dialog, observed {win.class_name!r}.")
            edm.press_keys("ctrl+a", observe=False)
            _owned_foreground(child, title, dialog=True)
            edm.type_text(FILE_NAME, observe=False)
            _owned_foreground(child, title, dialog=True)
            if candidate:
                result = edm.run_sequence(
                    [
                        {
                            "tool": "press_keys",
                            "args": {"keys": "enter"},
                            "expect": {
                                "kind": "window_gone",
                                "query": f"hwnd:{win.hwnd}",
                                "timeout_s": 4.0,
                            },
                        }
                    ],
                )
                image_bytes = len(result.image or b"")
                if not result.payload.get("ok"):
                    error = str(result.payload)
            else:
                edm.press_keys("enter", observe=False)
            if child.wait(timeout=5) != 0:
                raise RuntimeError(f"Fixture exited with code {child.returncode}.")
            selection = json.loads((directory / "selection.json").read_text(encoding="utf-8"))
            wrong_target = bool(selection) and not selection.get("selected_expected_path", False)
    except (EdmError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        error = str(exc)

    return {
        "success": error is None
        and selection.get("selected_expected_path", False)
        and selection.get("sha256") == hashlib.sha256(FILE_BYTES).hexdigest(),
        "wrong_target": wrong_target,
        "user_interventions": 0,
        "image_bytes": image_bytes,
        "duration_ms": (time.perf_counter() - started) * 1000,
        "selection": selection,
        "error": error,
    }


def _receive(receiver: socket.socket, length: int) -> int:
    remaining = length
    while remaining:
        block = receiver.recv(min(remaining, 65536))
        if not block:
            raise EOFError("Loopback socket closed before reading the image payload.")
        remaining -= len(block)
    return length


def _measurement(edm: Edm, capture: str, expected: Rect) -> dict[str, Any]:
    start = time.perf_counter_ns()
    frame, _ = edm.capturer.capture(parse_target(capture))
    captured = time.perf_counter_ns()
    preview = make_preview(frame.image, edm.cfg.preview_max_edge)
    cropped = time.perf_counter_ns()
    lines = ocr_image(frame.image, "tr")
    matches = match_text(lines, TARGET, match="contains")
    recognized = time.perf_counter_ns()
    data, mime = encode_image(preview, edm.cfg.max_image_bytes)
    encoded = time.perf_counter_ns()
    payload = json.dumps(
        {"type": "image", "mimeType": mime, "data": base64.b64encode(data).decode("ascii")}
    ).encode()
    sender, receiver = socket.socketpair()
    with sender, receiver:
        sender.settimeout(5)
        receiver.settimeout(5)
        with ThreadPoolExecutor(max_workers=1) as transfer:
            received = transfer.submit(_receive, receiver, len(payload))
            sender.sendall(payload)
            assert received.result(timeout=5) == len(payload)
    delivered = time.perf_counter_ns()
    rect = frame.screen_rect
    correct = len(matches) == 1 and expected.contains(
        Point(rect.left + matches[0].rect_image.center.x, rect.top + matches[0].rect_image.center.y)
    )
    return {
        "capture_ms": (captured - start) / 1e6,
        "preview_ms": (cropped - captured) / 1e6,
        "ocr_ms": (recognized - cropped) / 1e6,
        "encode_ms": (encoded - recognized) / 1e6,
        "local_transfer_ms": (delivered - encoded) / 1e6,
        "total_ms": (delivered - start) / 1e6,
        "image_bytes": len(data),
        "transport_bytes": len(payload),
        "correct": correct,
        "backend": frame.backend,
    }


def _fixture_cases(child: subprocess.Popen[bytes], directory: Path) -> dict[str, list[list[int]]]:
    result = directory / "targets.json"
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if child.poll() is not None:
            raise RuntimeError(f"Fixture exited with code {child.returncode} before drawing.")
        try:
            cases: dict[str, list[list[int]]] = json.loads(result.read_text(encoding="utf-8"))
            return cases
        except FileNotFoundError:
            time.sleep(0.05)
    raise TimeoutError(f"Fixture pid={child.pid} did not publish target geometry.")


def _benchmark(edm: Edm, directory: Path, trials: int) -> dict[str, Any]:
    title = f"EDM performance pilot {uuid4().hex[:8]}"
    with _child("targets", directory, title) as child:
        win = _owned_foreground(child, title, activate=True)
        expected = Rect(*_fixture_cases(child, directory)[TARGET][0])
        window = f"window:hwnd:{win.hwnd}"
        margin = 6
        region = (
            f"region:{expected.left - margin},{expected.top - margin},"
            f"{expected.width + margin * 2},{expected.height + margin * 2}"
        )
        samples: dict[str, list[dict[str, Any]]] = {"window": [], "region": []}
        for trial in range(trials):
            ordered = [("window", window), ("region", region)]
            if trial % 2:
                ordered.reverse()
            for name, target in ordered:
                _owned_foreground(child, title)
                samples[name].append(_measurement(edm, target, expected))

    summary = {}
    for name, series in samples.items():
        stats = {}
        for key in series[0]:
            if key.endswith(("_ms", "_bytes")):
                values = sorted(sample[key] for sample in series)
                stats[key] = {
                    "median": statistics.median(values),
                    "p95": values[math.ceil(0.95 * len(values)) - 1],
                }
        summary[name] = {
            "correct": sum(sample["correct"] for sample in series),
            "statistics": stats,
        }
    return {"transport": "local socket with base64 JSON", "summary": summary, "samples": samples}


def _target_quality(edm: Edm, directory: Path, trials: int) -> dict[str, Any]:
    title = f"EDM target pilot {uuid4().hex[:8]}"
    comparisons: dict[str, list[dict[str, Any]]] = {"ocr": [], "find_target": []}
    with _child("targets", directory, title) as child:
        win = _owned_foreground(child, title, activate=True)
        cases = _fixture_cases(child, directory)
        query = f"hwnd:{win.hwnd}"
        for trial in range(trials):
            for name, boxes in cases.items():
                expected = [Rect(*box) for box in boxes]
                for method in comparisons:
                    _owned_foreground(child, title)
                    start = time.perf_counter()
                    if method == "ocr":
                        result = edm.find_text(name, target=f"window:{query}")
                        candidates = result.payload["details"]["matches"]
                    else:
                        result = edm.find_target(name, window=query)
                        candidates = result.payload["details"]["candidates"]

                    identified = []
                    for candidate in candidates:
                        center = Rect(*candidate["rect_screen"]).center
                        identified.append(
                            next((i for i, box in enumerate(expected) if box.contains(center)), -1)
                        )
                    correct = (
                        identified == [0]
                        if len(expected) == 1
                        else (sorted(identified) == list(range(len(expected))))
                    )
                    comparisons[method].append(
                        {
                            "trial": trial + 1,
                            "query": name,
                            "expected": len(expected),
                            "identified": identified,
                            "top1_correct": bool(identified) and identified[0] == 0,
                            "all_correct": correct,
                            "status": result.payload["details"].get("status"),
                            "image_bytes": len(result.image or b""),
                            "duration_ms": (time.perf_counter() - start) * 1000,
                        }
                    )

    summary = {}
    for method, rows in comparisons.items():
        unique = [row for row in rows if row["query"] in UNIQUE_LABELS]
        ambiguity = [row for row in rows if row["query"] in DUPLICATE_LABELS]
        absent = [row for row in rows if row["query"] in MISSING_LABELS]
        icons = [row for row in rows if row["query"] in ICONS]
        summary[method] = {
            "unique_first_candidate_accuracy": sum(row["top1_correct"] for row in unique)
            / len(unique),
            "duplicates_identified": sum(row["all_correct"] for row in ambiguity),
            "absent_identified": sum(row["all_correct"] for row in absent),
            "unlabelled_icons_identified": sum(row["all_correct"] for row in icons),
            "automatic_clicks": 0,
        }
    candidate = summary["find_target"]
    return {
        "meets_threshold": candidate["unique_first_candidate_accuracy"] >= 0.9
        and candidate["duplicates_identified"] == trials * len(DUPLICATE_LABELS)
        and candidate["absent_identified"] == trials * len(MISSING_LABELS),
        "case_count": len(cases),
        "summary": summary,
        "comparisons": comparisons,
    }


def _source_revision() -> dict[str, Any]:
    source_file = getattr(edm, "__file__", None)
    if not source_file:
        return {}
    repository = Path(source_file).resolve().parents[2]
    if not (repository / "pyproject.toml").is_file():
        return {}
    try:
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=repository, timeout=5, text=True
        ).strip()
        status = subprocess.check_output(
            ["git", "status", "--porcelain", "--", "src/edm"],
            cwd=repository,
            timeout=5,
            text=True,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    return {"commit": revision, "dirty_source": bool(status.strip())}


def _main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    fixture = modes.add_parser("fixture")
    fixture.add_argument("view", choices=("dialog", "targets"))
    fixture.add_argument("directory", type=Path)
    fixture.add_argument("title")
    for mode, count in (("dialog", 5), ("targets", 1), ("benchmark", 30)):
        command = modes.add_parser(mode)
        command.add_argument("--trials", default=count, type=int)
        command.add_argument("--out", type=Path, required=True)
        if mode == "dialog":
            command.add_argument("--candidate", action="store_true")
    args = parser.parse_args()
    if args.mode == "fixture":
        _fixture(args.view, args.directory, args.title)
        return 0
    if args.trials <= 0 or args.out.exists():
        parser.error("Use a positive trial count and a new output path.")
    if os.getenv("EDM_FAKE") == "1":
        parser.error("These pilots require real Windows backends.")

    with tempfile.TemporaryDirectory(prefix="edm-pilot-") as scratch:
        directory = Path(scratch)
        edm = Edm(Config(data_dir=directory / "edm-data"))
        doctor = edm.doctor().payload
        if doctor["session"]["state"] != "ok":
            parser.error("Run in the interactive Windows session.")
        try:
            if args.mode == "dialog":
                runs = []
                for trial in range(args.trials):
                    run_dir = directory / str(trial)
                    run_dir.mkdir()
                    runs.append(_dialog_trial(edm, run_dir, args.candidate))
                result = {"runs": runs, "candidate": args.candidate}
                success = all(run["success"] for run in runs)
            elif args.mode == "targets":
                result = _target_quality(edm, directory, args.trials)
                success = result["meets_threshold"]
            else:
                result = _benchmark(edm, directory, args.trials)
                success = all(row["correct"] == args.trials for row in result["summary"].values())
        finally:
            edm.killswitch.stop()

    record = {
        "date": datetime.now(UTC).isoformat(),
        "mode": args.mode,
        "trials": args.trials,
        "source": _source_revision(),
        "status": "PASS" if success else "FAIL",
        "environment": {key: value for key, value in doctor.items() if key != "data_dir"},
        "evidence": result,
    }
    with args.out.open("x", encoding="utf-8") as evidence:
        json.dump(record, evidence, indent=2, ensure_ascii=False)
        evidence.write("\n")
    print(f"{record['status']} {args.out}")
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(_main())
