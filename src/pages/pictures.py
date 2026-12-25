"""Find the stored pages whose tables are pictures: the text layer does not hold their numbers.

A page is a picture page when all of these are true:

- Its embedded pictures cover at least 20 % of the page. An area under 2 pictures counts once.
- Its text layer has fewer than 5 numbers in thousands format ("1.234", "1.234.567").
- Its text layer has fewer than 2,000 characters.

A background is not a table: 1 picture that alone covers at least 90 % of the page does not
count when the page has 500 characters of text or more. With less text it counts, because it
can be a scan.

The rule goes to the column `picture_pages` of store/pages/index.csv. A fact that is missing
on such a page can be in the picture, so it is not a sign that the debt does not exist. The
rule does not look at the picture: it also names a page with a photograph. Its limits: a page
with a picture table and also 5 numbers in the text is not named, nor is a picture inside a
form object or a table that is drawn with lines and curves.
"""
from __future__ import annotations

import re
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

from src.extraction.sources import _PDF_LOCK

MIN_COVER, MAX_NUMBERS, MAX_CHARACTERS = 0.20, 5, 2000
BACKGROUND_COVER, BACKGROUND_CHARACTERS = 0.90, 500
THOUSANDS = re.compile(r"\d{1,3}(?:\.\d{3})+")
Box = tuple[float, float, float, float]  # left, bottom, right, top


def _area(box: Box) -> float:
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def cover(boxes: list[Box], page: Box) -> float:
    """The part of the page, from 0 to 1, that the boxes cover together."""
    cut = [(max(b[0], page[0]), max(b[1], page[1]), min(b[2], page[2]), min(b[3], page[3])) for b in boxes]
    cut = [box for box in cut if _area(box) > 0]
    edges = sorted({edge for box in cut for edge in (box[0], box[2])})
    total = 0.0
    for left, right in zip(edges, edges[1:]):
        top_so_far = page[1]
        for _, bottom, _, top in sorted((box for box in cut if box[0] <= left and box[2] >= right), key=lambda box: box[1]):
            total += (right - left) * max(0.0, top - max(bottom, top_so_far))
            top_so_far = max(top_so_far, top)
    return total / _area(page)


def is_picture_page(text: str, boxes: list[Box], page: Box) -> bool:
    if len(text) >= MAX_CHARACTERS or len(THOUSANDS.findall(text)) >= MAX_NUMBERS:
        return False
    if len(text) >= BACKGROUND_CHARACTERS:
        boxes = [box for box in boxes if cover([box], page) < BACKGROUND_COVER]
    return cover(boxes, page) >= MIN_COVER


def picture_pages(notes: Path, texts: dict[int, str]) -> list[int]:
    """The picture pages among `texts` (page number from 1 -> text layer) of 1 notes PDF."""
    found = []
    with _PDF_LOCK:
        document = pdfium.PdfDocument(notes)
        try:
            for number, text in sorted(texts.items()):
                page = document[number - 1]
                pictures = page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_IMAGE], max_depth=1)
                if is_picture_page(text, [picture.get_bounds() for picture in pictures], page.get_bbox()):
                    found.append(number)
        finally:
            document.close()
    return found
