"""Build a tiny notes PDF and a DFP package in the CVM format. No real filing is stored."""
from __future__ import annotations

import base64
import zipfile
from pathlib import Path

PROSE = ["1. Contexto operacional", "Notas explicativas. A companhia produz aço."]
DEBT_PAGE = ["14. Empréstimos e financiamentos", "Debêntures CDI + 1,5% a.a.", "Bonds SOFR + 2,0% a.a."]
SCHEDULE = ["Cronograma de vencimento dos empréstimos", "2027 100", "2028 200", "2029 300"]
COVENANTS = ["Cláusulas restritivas (covenants)", "Dívida líquida / EBITDA até 3,5"]
NOTES = [PROSE, DEBT_PAGE, SCHEDULE, COVENANTS, PROSE, PROSE, PROSE]


def pdf(pages: list[list[str]], pictures: dict[int, list[tuple[int, int, int, int]]] | None = None) -> bytes:
    """A PDF of 300 x 200 points per page, with 1 text line per string. A page with no line has no text layer.

    `pictures`: page number from 1 -> the left, bottom, width and height of each embedded picture.
    """
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(len(pages)))
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        f"<</Type/Pages/Kids[{kids}]/Count {len(pages)}>>".encode(),
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>",
    ]
    for i, lines in enumerate(pages):
        shown = b"".join(
            b"(" + line.encode("cp1252").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b") Tj T* "
            for line in lines
        )
        drawn = b"".join(
            f"q {width} 0 0 {height} {left} {bottom} cm BI /W 1 /H 1 /CS /G /BPC 8 ID ".encode() + b"\x80 EI Q "
            for left, bottom, width, height in (pictures or {}).get(i + 1, [])
        )
        stream = drawn + b"BT /F1 12 Tf 14 TL 20 180 Td " + shown + b"ET"
        objects.append(
            f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 200]/Resources<</Font<</F1 3 0 R>>>>/Contents {5 + 2 * i} 0 R>>".encode()
        )
        objects.append(f"<</Length {len(stream)}>>stream\n".encode() + stream + b"\nendstream")
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj".encode() + body + b"endobj\n"
    table = "".join(f"{offset:010d} 00000 n \n" for offset in offsets)
    end = f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n{table}trailer<</Size {len(objects) + 1}/Root 1 0 R>>\nstartxref\n{len(out)}\n%%EOF"
    return out + end.encode()


def package(path: Path, attachments: list[tuple[str, str, bytes]], prolog: str = "") -> Path:
    """A DFP package with the given (group, file name, PDF) attachments and a full statement PDF."""
    items = "".join(
        "<XmlDemonstracoesFinanceirasDadosDFPAnexoDocumento>"
        f"<NumeroGrupoRelacionado>{group}</NumeroGrupoRelacionado><NomeArquivoPdf>{name}</NomeArquivoPdf>"
        f"<ImagemObjetoArquivoPdf>{base64.b64encode(data).decode()}</ImagemObjetoArquivoPdf>"
        "</XmlDemonstracoesFinanceirasDadosDFPAnexoDocumento>"
        for group, name, data in attachments
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("000001DFP31-12-2025v1.xml", f'<?xml version="1.0" encoding="utf-8"?>{prolog}<Dados>{items}</Dados>')
        archive.writestr("FormularioDemonstracaoFinanceiraDFP.xml", "<Formulario/>")
        archive.writestr("1_000001_full.pdf", pdf([["Full statement: empréstimos CDI IPCA SELIC"]]))
    return path
