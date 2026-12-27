"""The grid of facts by source, and the tables of the README, built from the cards.

    python -m src.sources.build store/sources            write facts.csv and the tables of README.md
    python -m src.sources.build store/sources --check    write nothing, fail when a file is not equal to a fresh build

README.md is written by hand, in Portuguese. The build changes only what is between 2 markers, and it needs each of
these tables 1 time: facts, queue, sources, lists.

    <!-- table:facts -->
    <!-- end:facts -->

When there is no README.md, the build makes one that holds only the markers and the tables. A card with a failure stops
the build. A list entry with no card does not: that is the work of src/sources/check.py.

Exit code: 0 good, 1 a failure or a stale file, 2 wrong arguments or a damaged list.
"""
from __future__ import annotations

import argparse
import csv
import io
import re
import sys
from pathlib import Path
from typing import Callable, Iterable

from src.sources.cards import Card, Fact, Map
from src.sources.check import card_problems

COLUMNS = ("fact", "fact_pt", "source", "source_name", "group", "silo_status", "candidate", "access", "page", "column",
           "quote", "url", "opened")
STATUS = {
    "read": "lida", "planned": "planejada", "registered_only": "só registrada", "stopped": "parada",
    "absent": "ausente"}
ACCESS = {"open": "aberto", "blocked": "bloqueado", "login": "exige login", "paid": "pago"}
LIST_NAMES = {
    "cvm_datasets": "Conjuntos de dados abertos da CVM", "ipe_types": "Categorias e tipos do registro da CVM (IPE)",
    "fre_tables": "Tabelas do formulário de referência (FRE)", "fnet_types": "Categorias e tipos do Fundos.NET",
    "named_sources": "Fontes fora da CVM e do Fundos.NET",
}


def _cell(value: object) -> str:
    return " ".join(str(value).split()).replace("|", "\\|")


def _table(header: Iterable[str], rows: Iterable[Iterable[object]]) -> str:
    header = list(header)
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(_cell(value) for value in line) + " |" for line in lines)


def _facts(sources: Map) -> list[tuple[Fact, Card]]:
    """Every fact with its card, in the order of the vocabulary and then of the cards."""
    order = {name: place for place, name in enumerate(sources.facts)}
    pairs = [(fact, card) for card in sources.cards for fact in card.facts]
    return sorted(pairs, key=lambda pair: (
        order[pair[0].fact], pair[1].id, pair[0].url, pair[0].page or 0, pair[0].quote))


def facts_csv(sources: Map) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    for fact, card in _facts(sources):
        writer.writerow([
            fact.fact, sources.facts[fact.fact]["pt"], card.id, card.name, card.group, card.silo.status,
            "yes" if card.candidate else "no", card.access.status, fact.page or "", fact.column or "",
            fact.quote, fact.url, fact.opened])
    return out.getvalue()


def _facts_table(sources: Map) -> str:
    """1 row for each fact of the vocabulary. A fact that no source gives says so."""
    rows = []
    for name, label in sources.facts.items():
        proofs: dict[str, str] = {}
        for fact, card in _facts(sources):
            if fact.fact == name and card.id not in proofs:
                place = f"p. {fact.page}" if fact.page else f"coluna {fact.column}"
                proofs[card.id] = f"{card.name} ([{place}](<{fact.url}>); SILO: {STATUS[card.silo.status]})"
        rows.append([label["pt"], "; ".join(proofs.values()) or "nenhuma fonte aberta"])
    return _table(["Fato", "Fontes, com a prova e a situação no SILO-BZ"], rows)


def _queue_table(sources: Map) -> str:
    """The candidates: the highest value first, then the lowest effort, then open access."""
    cards = sorted((card for card in sources.cards if card.candidate),
                   key=lambda card: (-card.value.score, card.effort.score, card.access.status != "open", card.id))
    return _table(["Ordem", "Fonte", "Valor", "Esforço", "Acesso", "Pergunta que ela responde"], [
        [place, card.name, card.value.score, card.effort.score, ACCESS[card.access.status], card.question]
        for place, card in enumerate(cards, 1)])


def _sources_table(sources: Map) -> str:
    return _table(["Fonte", "Documentos", "Formato", "Chaves impressas", "Acesso", "Termos", "SILO-BZ", "Candidata"], [
        [card.name, "não contado" if card.documents.count is None else card.documents.count, ", ".join(card.format),
         ", ".join(sorted({key.key for key in card.keys if key.printed})) or "nenhuma", ACCESS[card.access.status],
         f"[lidos](<{card.terms.url}>)" if card.terms.read else "não lidos", STATUS[card.silo.status],
         "sim" if card.candidate else "não"]
        for card in sources.cards])


def _lists_table(sources: Map) -> str:
    covered, rows = sources.covered(), []
    for name, entries in sources.lists.items():
        cards = sum(covered[entry["id"]] > 0 for entry in entries)
        excluded = sum(entry["id"] in sources.exclusions for entry in entries)
        rows.append([LIST_NAMES[name], len(entries), cards, excluded])
    return _table(["Lista do que existe", "Itens", "Com ficha", "Excluídos com motivo"], rows)


TABLES: dict[str, Callable[[Map], str]] = {
    "facts": _facts_table, "queue": _queue_table, "sources": _sources_table, "lists": _lists_table}


def readme(sources: Map, text: str) -> str:
    """The README with fresh tables. Raise when a marker is missing, unknown or there 2 times."""
    found = re.findall(r"<!-- table:(\w+) -->", text)
    if sorted(found) != sorted(TABLES):
        raise ValueError(f"README.md needs the markers of {', '.join(TABLES)}, each 1 time; it has {found}")
    for name, table in TABLES.items():
        start, end = f"<!-- table:{name} -->", f"<!-- end:{name} -->"
        before, rest = text.split(start)
        if rest.count(end) != 1 or "<!-- table:" in rest.split(end)[0]:
            raise ValueError(f"README.md needs 1 {end} after {start}, with no other table between them")
        text = f"{before}{start}\n{table(sources)}\n{end}{rest.split(end)[1]}"
    return text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    try:
        sources = Map(args.directory)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"the lists cannot be read: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    failures = [text for _, text in sources.problems]
    failures += [
        f"cards/{card.group}/{card.id}.json: {text}" for card in sources.cards for text in card_problems(card, sources)]
    if failures:
        print("\n".join(failures) + f"\nFAILED: {len(failures)} failures in the cards")
        return 1
    page = args.directory / "README.md"
    empty = "# Mapa das fontes\n" + "".join(f"\n<!-- table:{name} -->\n<!-- end:{name} -->\n" for name in TABLES)
    try:
        fresh = {
            args.directory / "facts.csv": facts_csv(sources),
            page: readme(sources, page.read_text(encoding="utf-8") if page.exists() else empty),
        }
    except ValueError as exc:
        print(f"FAILED: {exc}")
        return 1
    if args.check:
        stale = [path for path, text in fresh.items() if not path.exists() or path.read_bytes() != text.encode("utf-8")]
        for path in stale:
            print(f"{path}: not equal to a fresh build")
        print(f"{'FAILED' if stale else 'OK'}: {len(stale)} of {len(fresh)} files are stale")
        return 1 if stale else 0
    for path, text in fresh.items():
        path.write_bytes(text.encode("utf-8"))
    print(f"wrote {len(fresh)} files from {len(sources.cards)} cards")
    return 0


if __name__ == "__main__":
    sys.exit(main())
