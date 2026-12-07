"""Window-scoped target discovery backed by UI Automation and OCR."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PIL import Image

from edm.errors import EdmError, ErrorCode
from edm.geometry import Rect
from edm.perception.ocr import OcrLine, match_text
from edm.perception.textnorm import tr_fold
from edm.perception.uia import Element

Ocr = Callable[[Image.Image, str | None], list[OcrLine]]


@dataclass(frozen=True)
class Candidate:
    name: str
    role: str | None
    rect: Rect
    reason: str


def search_area(size: tuple[int, int], region: list[int] | None) -> Rect:
    width, height = size
    bounds = Rect(0, 0, width, height)
    if region is None:
        return bounds
    if len(region) != 4 or any(type(value) is not int for value in region):
        raise EdmError(ErrorCode.INVALID_ARGUMENT, "Region must be [x,y,width,height] in pixels.")
    rect = Rect.from_xywh(*region)
    if bounds.intersection(rect) != rect:
        raise EdmError(ErrorCode.POINT_OUT_OF_BOUNDS, "Region must lie inside captured window.")
    return rect


def locate_candidates(
    query: str,
    role: str | None,
    area: Rect,
    elements: list[Element],
    image: Image.Image,
    ocr: Ocr,
) -> list[Candidate]:
    """Use exact UIA names first, then text at native or enlarged region scale."""
    folded = tr_fold(query.strip())
    candidates = [
        Candidate(el.name, el.control_type, el.rect, "uia_exact_name")
        for el in elements
        if el.enabled
        and area.contains(el.rect.center)
        and tr_fold(el.name.strip()) == folded
        and (role is None or el.control_type.casefold() == role.strip().casefold())
    ]
    if candidates:
        return candidates

    # Small images are already enlarged by the Windows OCR adapter. A second
    # explicit pass can recover small text in a larger crop.
    factor = 1
    matches = match_text(ocr(image, None), query, match="exact")
    if not matches and min(image.size) >= 800 and max(image.size) <= 1600:
        factor = 2
        enlarged = image.resize(
            (image.width * factor, image.height * factor), Image.Resampling.BICUBIC
        )
        matches = match_text(ocr(enlarged, None), query, match="exact")
    return [
        Candidate(
            hit.text,
            None,
            Rect(
                area.left + hit.rect_image.left // factor,
                area.top + hit.rect_image.top // factor,
                area.left + (hit.rect_image.right + factor - 1) // factor,
                area.top + (hit.rect_image.bottom + factor - 1) // factor,
            ),
            "ocr_exact_text" if factor == 1 else "ocr_zoom_exact_text",
        )
        for hit in matches
    ]
