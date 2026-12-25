"""Download the DFP package of a company and decode the notes PDF that it embeds.

The package is a zip. Its statement XML (`<code>DFP<date>v<n>.xml`) holds every attachment of
the filing as a base64 PDF, in elements `...DadosDFPAnexoDocumento`. The CVM form gives each
attachment a group code (NumeroGrupoRelacionado):

    1653 management report or earnings release    412 notes to the statements
    413  comments on projections                  416 capital budget, proposals
    419  other information the company adds

Rule: the notes are the attachments of group 412. The file name never decides, because
companies name the files freely. If the notes are split into several attachments of group
412, they are joined in the order of the XML, and `page` counts over the joined PDF. The
text of the notes is then checked: it must name notes or an operating context, and a debt
word. A package with no usable attachment of group 412 raises NoNotesPdf with the groups
that it does have. The full statement PDF of the package is never used instead.

The files are untrusted: the XML is read with defusedxml, which refuses entities and DTDs,
and sizes are checked before anything is unpacked.
"""
from __future__ import annotations

import base64
import binascii
import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

import pypdfium2 as pdfium
from defusedxml import ElementTree

from src.extraction.sources import _PDF_LOCK, _pdf_pages
from src.pages.cache import cache_dir, fetch

NOTES_GROUP = "412"
MAX_XML_BYTES = 400 << 20
NOTES_WORDS = re.compile(r"notas?\s+explicativas?|contexto\s+operacional|pol[íi]ticas\s+cont[áa]beis", re.I)
DEBT_WORDS = re.compile(r"empr[ée]stimos|financiamentos|deb[êe]ntures", re.I)


class NoNotesPdf(ValueError):
    """The package has no notes PDF that can be used. The message gives the reason."""


@dataclass(frozen=True)
class Attachment:
    group: str
    name: str
    data: bytes


@dataclass(frozen=True)
class Notes:
    path: Path
    names: list[str]
    pages: list[str]  # the text of each page, page 1 first
    chosen_by: str


def package_path(cd_cvm: int, id_doc: str) -> Path:
    return cache_dir() / "packages" / f"{cd_cvm}_{id_doc}.zip"


def notes_path(cd_cvm: int, id_doc: str) -> Path:
    return cache_dir() / "notes" / f"{cd_cvm}_{id_doc}.pdf"


def download_package(cd_cvm: int, id_doc: str, link: str) -> Path:
    path = fetch(link, package_path(cd_cvm, id_doc))
    if not zipfile.is_zipfile(path):
        path.unlink()
        raise zipfile.BadZipFile(f"the server did not send a zip for document {id_doc}")
    return path


def attachments(package: Path) -> list[Attachment]:
    """The attachments of the statement XML of a package, in file order."""
    found = []
    with zipfile.ZipFile(package) as archive:
        for info in archive.infolist():
            if not re.search(r"DFP[^/]*\.xml$", info.filename, re.I) or info.filename.lower().startswith("formulario"):
                continue
            if info.file_size > MAX_XML_BYTES:
                raise ValueError(f"{info.filename} is too large: {info.file_size} bytes")
            root = ElementTree.fromstring(archive.read(info), forbid_dtd=True)
            for item in root.iter():
                if not item.tag.endswith("AnexoDocumento"):
                    continue
                fields = {child.tag.split("}")[-1]: child.text or "" for child in item}
                if "ImagemObjetoArquivoPdf" not in fields:
                    continue
                name = fields.get("NomeArquivoPdf", "").replace("&amp;", "&").strip()
                try:
                    data = base64.b64decode(fields["ImagemObjetoArquivoPdf"])
                except binascii.Error as exc:
                    raise ValueError(f"attachment {name!r} is not valid base64") from exc
                found.append(Attachment(fields.get("NumeroGrupoRelacionado", ""), name, data))
    return found


def _joined(parts: list[Attachment]) -> bytes:
    """1 PDF with the pages of all parts. Raise when a part does not open."""
    with _PDF_LOCK:
        documents = []
        try:
            for part in parts:
                try:
                    documents.append(pdfium.PdfDocument(part.data))
                except pdfium.PdfiumError as exc:
                    raise NoNotesPdf(f"attachment {part.name!r} of group {NOTES_GROUP} does not open: {exc}") from exc
            if len(parts) == 1:
                return parts[0].data
            joined = pdfium.PdfDocument.new()
            for document in documents:
                joined.import_pages(document)
            buffer = io.BytesIO()
            joined.save(buffer)
            joined.close()
            return buffer.getvalue()
        finally:
            for document in documents:
                document.close()


def notes_pdf(package: Path, dest: Path) -> Notes:
    """Decode the notes PDF of a package into `dest`. Raise NoNotesPdf when there is none."""
    items = attachments(package)
    parts = [item for item in items if item.group == NOTES_GROUP and item.data]
    if not parts:
        others = "; ".join(f"{item.group}: {item.name}" for item in items) or "none"
        raise NoNotesPdf(f"no notes PDF: no attachment in group {NOTES_GROUP}. Attachments: {others}")
    data = _joined(parts)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    part.write_bytes(data)
    part.replace(dest)
    pages = _pdf_pages(data)
    text = "\n".join(pages)
    if not text.strip():
        content = "no text layer"
    elif NOTES_WORDS.search(text) and DEBT_WORDS.search(text):
        content = "content confirmed"
    else:
        content = "content not confirmed"
    count = f", {len(parts)} attachments joined" if len(parts) > 1 else ""
    return Notes(dest, [part.name for part in parts], pages, f"group {NOTES_GROUP}{count}, {content}")
