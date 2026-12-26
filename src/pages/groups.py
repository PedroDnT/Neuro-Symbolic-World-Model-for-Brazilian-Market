"""Which filers are controlled by another filer. Rule 6 of universe.py reads these links.

groups.csv has 1 row per control link: the child, the parent, the parent's filing, the page
of its notes PDF and a verbatim quote that states the control. Direct and indirect control
count. A joint venture or an associate does not, because its debt is not in the consolidated
notes: Cosan calls Raízen a joint venture (its notes, page 16), so that pair is not listed.
The file covers the filers down to the last place of the selection, not every group in Brazil.

groups_evidence.jsonl holds the text of each quoted page with its SHA-256 and the SHA-256 of
the notes PDF, so that a test can check the quotes offline.

Run:    python -m src.pages.groups            check the quotes against the cached notes, then
                                              list the mentions that a person must judge
        python -m src.pages.groups --record   write groups_evidence.jsonl again

The mentions are a guard against a link that is missing in groups.csv: every page of the
notes of a selected company that names another selected company and holds a word of control.
A mention is not a link. Its limit: a company that the notes name in a way that NAMES does
not have, or only on a page with no text layer, is not found.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from pathlib import Path

GROUPS_CSV = Path(__file__).with_name("groups.csv")
EVIDENCE = Path(__file__).with_name("groups_evidence.jsonl")
CONTROL = re.compile(r"control(?:e|a|ad[ao]s?|ador[ae]?s?)\b|subsidi[áa]rias?", re.I)
# How the notes of other companies name each selected company, also in capitals.
NAMES: dict[int, tuple[str, ...]] = {
    2437: ("Axia", "Eletrobras", "Centrais Elétricas Brasileiras"),
    4030: ("CSN", "Companhia Siderúrgica Nacional"),
    4170: ("Vale S.A", "Vale S/A"),
    4820: ("Braskem",),
    9067: ("Suzano",),
    9512: ("Petrobras", "Petróleo Brasileiro"),
    11312: ("Oi S.A", "Oi S/A", "Grupo Oi"),
    12653: ("Klabin",),
    14443: ("Sabesp", "Saneamento Básico do Estado de São Paulo"),
    15253: ("Energisa",),
    15539: ("Neoenergia",),
    17329: ("Engie",),
    18660: ("CPFL",),
    18821: ("Motiva", "CCR"),
    19739: ("Localiza",),
    19836: ("Cosan",),
    20010: ("Equatorial",),
    20788: ("Marfrig", "MBRF"),
    22187: ("Prio", "PetroRio", "Petro Rio"),
    24112: ("Azul S.A", "Azul Linhas"),
    24821: ("Rede D'Or", "Rede D’Or", "Rede D´Or"),
    25003: ("Simpar",),
    25917: ("Raízen",),
    27642: ("Equipav",),
    28142: ("J&F",),
}


def one_line(text: str) -> str:
    """The text with every run of white space as 1 space: a quote can run over a line end."""
    return " ".join(text.split())


def load_links(path: Path = GROUPS_CSV) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    numbers = ("child_cd_cvm", "parent_cd_cvm", "parent_id_doc", "notes_page")
    return [row | {key: int(row[key]) for key in numbers} for row in rows]


def load_evidence(path: Path = EVIDENCE) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def link_problems(links: list[dict], evidence: list[dict]) -> list[str]:
    """Every link whose quote is not on the recorded page, and every page with a wrong hash."""
    pages = {(page["cd_cvm"], page["id_doc"], page["page"]): page["text"] for page in evidence}
    problems = [
        f"page {page['page']} of {page['cd_cvm']}: the hash does not match the text"
        for page in evidence if hashlib.sha256(page["text"].encode("utf-8")).hexdigest() != page["text_sha256"]
    ]
    for link in links:
        where = f"{link['parent_name']} -> {link['child_name']}"
        text = pages.get((link["parent_cd_cvm"], link["parent_id_doc"], link["notes_page"]))
        quote = one_line(link["quote"])
        if text is None:
            problems.append(f"{where}: no recorded text of page {link['notes_page']}")
        elif not quote or quote not in one_line(text):
            problems.append(f"{where}: the quote is not on page {link['notes_page']}")
    return problems


def selected_children(links: list[dict], selected: set[int]) -> list[str]:
    """The links that have both ends in the selection. The list must be empty."""
    return [
        f"{link['child_cd_cvm']} {link['child_name']} is controlled by {link['parent_cd_cvm']} {link['parent_name']}"
        for link in links if {link["child_cd_cvm"], link["parent_cd_cvm"]} <= selected
    ]


def mentions(pages: list[str], others: set[int]) -> dict[int, list[tuple[int, str]]]:
    """Other company -> (page, words around the name) of each page that also holds a word of control."""
    unnamed = others - set(NAMES)
    if unnamed:
        raise ValueError(f"no name in NAMES of src/pages/groups.py for {sorted(unnamed)}")
    found: dict[int, list[tuple[int, str]]] = {}
    for code in sorted(others):
        names = "|".join(re.escape(form) for name in NAMES[code] for form in (name, name.upper()))
        pattern = re.compile(rf"\b(?:{names})\b")
        for number, text in enumerate(map(one_line, pages), start=1):
            hits = list(pattern.finditer(text))
            if not hits or not CONTROL.search(text):
                continue
            words = [word.start() for word in CONTROL.finditer(text)]
            nearest = min(hits, key=lambda hit: min(abs(hit.start() - word) for word in words))
            found.setdefault(code, []).append((number, text[max(0, nearest.start() - 110):nearest.end() + 110]))
    return found


def _record(links: list[dict]) -> list[dict]:
    """The quoted pages, read from the cached notes PDFs."""
    from src.extraction.sources import _pdf_pages
    from src.pages.packages import notes_path

    records = []
    for cd_cvm, id_doc, page in sorted({(k["parent_cd_cvm"], k["parent_id_doc"], k["notes_page"]) for k in links}):
        data = notes_path(cd_cvm, str(id_doc)).read_bytes()
        text = _pdf_pages(data)[page - 1]
        records.append({
            "cd_cvm": cd_cvm, "id_doc": id_doc, "page": page, "notes_sha256": hashlib.sha256(data).hexdigest(),
            "text": text, "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        })
    return records


def main(arguments: list[str]) -> int:
    from src.extraction.sources import _pdf_pages
    from src.pages.collect import load_universe
    from src.pages.packages import notes_path

    links, records = load_links(), _record(load_links())
    if "--record" in arguments:
        lines = [json.dumps(record, ensure_ascii=False) + "\n" for record in records]
        EVIDENCE.write_text("".join(lines), encoding="utf-8", newline="\n")
    universe = {int(company["cd_cvm"]): company for company in load_universe()}
    problems = link_problems(links, load_evidence()) + selected_children(links, set(universe))
    if load_evidence() != records:
        problems.append("groups_evidence.jsonl is not the text of the cached notes PDFs")
    for code, company in universe.items():
        path = notes_path(code, company["id_doc"])
        if not path.exists():
            problems.append(f"{code} {company['name']}: no notes PDF in the cache, not searched")
            continue
        pages = _pdf_pages(path.read_bytes())
        for other, found in mentions(pages, set(universe) - {code}).items():
            print(f"judge: {company['name']} names {universe[other]['name']} on {len(found)} pages: {[n for n, _ in found]}")
            for number, words in found[:3]:
                print(f"    p{number}: {words}")
    for problem in problems:
        print(problem, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
