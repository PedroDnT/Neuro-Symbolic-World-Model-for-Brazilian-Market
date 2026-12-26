"""Page images go to the gitignored cache and never under store/. No download."""
import subprocess

import pytest

from src.data_ingestion.download import ROOT
from src.pages.cache import STORE_DIR, cache_dir
from src.pages.images import image_path, render
from src.pages.packages import notes_path
from tests.fixtures.pages.make import NOTES, pdf


def store_files():
    return {path for path in STORE_DIR.rglob("*") if path.is_file()}


def test_located_pages_are_rendered_into_the_cache_only(tmp_path, monkeypatch):
    monkeypatch.setenv("ROUND1_CACHE", str(tmp_path / "cache"))
    notes = notes_path(1, "77")
    notes.parent.mkdir(parents=True)
    notes.write_bytes(pdf(NOTES))
    before = store_files()
    paths = render(1, "77", [2, 4])
    assert [path.name for path in paths] == ["p0002.png", "p0004.png"]
    assert all(path.is_relative_to(tmp_path / "cache") for path in paths)
    assert all(path.read_bytes().startswith(b"\x89PNG\r\n") for path in paths)
    assert store_files() == before
    # A second run renders nothing again, so it does not need the PDF.
    notes.unlink()
    assert render(1, "77", [2, 4]) == paths


def test_the_default_cache_is_gitignored_and_outside_the_store(monkeypatch):
    monkeypatch.delenv("ROUND1_CACHE", raising=False)
    path = image_path(1, "77", 2)
    assert path.is_relative_to(ROOT / ".cache" / "pages") and not path.is_relative_to(STORE_DIR)
    assert subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", str(path)]).returncode == 0


@pytest.mark.parametrize("inside", ["", "pages", "pages/../images"])
def test_a_cache_inside_the_store_is_refused(monkeypatch, inside):
    monkeypatch.setenv("ROUND1_CACHE", str(STORE_DIR / inside))
    with pytest.raises(ValueError, match="committed store"):
        cache_dir()
    with pytest.raises(ValueError, match="committed store"):
        render(1, "77", [2])


def test_the_store_holds_no_image_and_no_pdf():
    assert not {path.suffix for path in store_files()} & {".png", ".jpg", ".pdf", ".zip"}
