"""Render the located pages of store/pages/ as PNG images for the page-reading models.

The images go to `<cache>/images/<cd_cvm>_<id_doc>/p<page>.png`, and only there: the cache
is gitignored, and cache_dir() refuses a cache inside store/. An image that exists is not
rendered again. The notes PDF comes from the cache; when it is not there, the package is
downloaded and decoded again.

Run: python -m src.pages.images
"""
from __future__ import annotations

from pathlib import Path

import pypdfium2 as pdfium

from src.extraction.sources import _PDF_LOCK
from src.pages.cache import PAGES_DIR, cache_dir
from src.pages.collect import load_universe
from src.pages.packages import download_package, notes_path, notes_pdf
from src.pages.store import pages_path, read_pages

DPI = 150


def image_path(cd_cvm: int, id_doc: str, page: int) -> Path:
    return cache_dir() / "images" / f"{cd_cvm}_{id_doc}" / f"p{page:04d}.png"


def render(cd_cvm: int, id_doc: str, pages: list[int]) -> list[Path]:
    """The image of each page (from 1) of the cached notes PDF of 1 company."""
    paths = [image_path(cd_cvm, id_doc, page) for page in pages]
    missing = [(page, path) for page, path in zip(pages, paths) if not path.exists()]
    if not missing:
        return paths
    with _PDF_LOCK:
        document = pdfium.PdfDocument(notes_path(cd_cvm, id_doc))
        try:
            for page, path in missing:
                path.parent.mkdir(parents=True, exist_ok=True)
                part = path.with_name(path.name + ".part")
                document[page - 1].render(scale=DPI / 72).to_pil().save(part, format="PNG")
                part.replace(path)
        finally:
            document.close()
    return paths


def main() -> None:
    total = 0
    for company in load_universe():
        cd_cvm, id_doc = int(company["cd_cvm"]), company["id_doc"]
        pages = [record["page"] for record in read_pages(pages_path(PAGES_DIR, cd_cvm))]
        if not pages:
            print(f"{cd_cvm}: no located page")
            continue
        if not notes_path(cd_cvm, id_doc).exists():
            notes_pdf(download_package(cd_cvm, id_doc, company["link"]), notes_path(cd_cvm, id_doc))
        total += len(render(cd_cvm, id_doc, pages))
    print(f"{total} images in {cache_dir() / 'images'}")


if __name__ == "__main__":
    main()
