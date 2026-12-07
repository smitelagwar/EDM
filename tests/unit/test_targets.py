from __future__ import annotations

import pytest
from PIL import Image

from edm.actions.addressing import Address, resolve_point
from edm.errors import EdmError
from edm.geometry import Point, Rect
from edm.perception.ocr import OcrLine, OcrWord
from edm.perception.targets import locate_candidates
from edm.perception.uia import Element
from edm.service import Edm


def test_read_only_service_returns_click_address(fake_edm: Edm) -> None:
    before = fake_edm.input_sink.cursor_pos()
    result = fake_edm.find_target("edm-ok", "exe:fake.exe", role="button")
    details = result.payload["details"]
    assert details["status"] == "found"
    (candidate,) = details["candidates"]
    point, _, _ = resolve_point(
        fake_edm, Address(observation_id=candidate["observation_id"], mark=candidate["mark"])
    )
    assert point == Point(250, 230)
    assert before == fake_edm.input_sink.cursor_pos()


def test_invalid_region(fake_edm: Edm) -> None:
    with pytest.raises(EdmError):
        fake_edm.find_target("OK", "exe:fake.exe", region=[-1, 0, 10, 10])


def test_duplicate_uia_names_and_roi() -> None:
    elements = [
        Element(1, "İleri", "Button", Rect(0, 0, 20, 20), True, "a", None),
        Element(2, "ileri", "Button", Rect(30, 0, 50, 20), True, "b", None),
    ]
    image = Image.new("RGB", (80, 70))
    all_hits = locate_candidates(
        "İLERİ", "Button", Rect(0, 0, 80, 70), elements, image, lambda *_: []
    )
    right_hits = locate_candidates(
        "İLERİ", "Button", Rect(25, 0, 80, 70), elements, image, lambda *_: []
    )
    assert len(all_hits) == 2
    assert [hit.rect for hit in right_hits] == [Rect(30, 0, 50, 20)]


def test_zoomed_ocr_returns_physical_box() -> None:
    box = Rect(40, 20, 80, 40)
    line = OcrLine("Şüphe", [OcrWord("Şüphe", box)], box)
    inputs = []

    def read(image: Image.Image, lang: str | None) -> list[OcrLine]:
        inputs.append(image.size)
        return [line] if image.width == 1800 else []

    hits = locate_candidates(
        "şüphe", None, Rect(100, 200, 1000, 1000), [], Image.new("RGB", (900, 800)), read
    )
    assert inputs == [(900, 800), (1800, 1600)]
    assert hits[0].reason == "ocr_zoom_exact_text"
    assert hits[0].rect == Rect(120, 210, 140, 220)


def test_role_mismatch_has_no_inferred_ocr_role() -> None:
    box = Rect(2, 2, 30, 20)
    line = OcrLine("Onayla", [OcrWord("Onayla", box)], box)
    elements = [Element(1, "Onayla", "Edit", box, True, "field", None)]
    hits = locate_candidates(
        "Onayla",
        "Button",
        Rect(0, 0, 50, 40),
        elements,
        Image.new("RGB", (50, 40)),
        lambda *_: [line],
    )
    assert hits[0].role is None
