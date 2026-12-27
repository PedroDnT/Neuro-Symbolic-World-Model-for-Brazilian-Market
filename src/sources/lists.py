"""The lists of what exists, written from files that were downloaded before.

    python -m src.sources.lists store/sources/lists [--cache DIRECTORY]

The command makes no request. Save these files in the cache (default .cache/sources/, not committed) and run it again to
refresh the lists. The date of capture is the date of the file.

    package_list.json          https://dados.cvm.gov.br/api/3/action/package_list
                               Open it by hand: the robots.txt of the site asks programs not to use /api/.
    ipe_cia_aberta_2026.zip    https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/IPE/DADOS/ipe_cia_aberta_2026.zip
    fre_cia_aberta_2026.zip    https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/FRE/DADOS/fre_cia_aberta_2026.zip
    fnet_certificados.html     https://fnet.bmfbovespa.com.br/fnet/publico/abrirGerenciadorDocumentosCertificadosCVM
                               Save it by hand: the server refuses programs (HTTP 403). It holds the list of categories.
    SILO-BZ                    a clone of SILO-BZ, or a link to one. It is only read.

It writes cvm_datasets.json, ipe_types.json, fre_tables.json, fnet_types.json, named_sources.json and silo_tables.json.
facts.json and HOW_TO_WRITE_A_CARD.md in the same directory are written by hand.

Every entry has 1 group, and the phase of that group writes its card. The rule: the types of the register and the tables
of the reference form are "company"; Fundos.NET is "fund"; a dataset of CVM is "fund" when it is of funds, their
managers or securitisation, and "company" in all other cases; the sources outside CVM and Fundos.NET are "other".

Exit code: 0 good, 1 a file is missing or is not what it should be, 2 wrong arguments.
"""
from __future__ import annotations

import argparse
import csv
import html
import io
import json
import re
import subprocess
import sys
import unicodedata
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from src.data_ingestion.download import ROOT
from src.sources.silo import READS, read_tables

CVM = "https://dados.cvm.gov.br"
IPE, FRE = "ipe_cia_aberta_2026", "fre_cia_aberta_2026"
FNET = "https://fnet.bmfbovespa.com.br/fnet/publico/abrirGerenciadorDocumentosCertificadosCVM"
EVIDENCE = "docs/ideation/2026-12-27-unread-sources-evidence.md"
FUND = ("adm_cart-", "adm_fii-", "fi-", "fiagro-", "fidc-", "fie-", "fii-", "fip-", "securit-")
# Documents of funds delivered in November 2026, counted in the register of SILO-BZ (EVIDENCE, "Funds and certificates")
FNET_COUNTED = {
    "Regulamento": 778, "Assembleia": 1496, "Relatório Gerencial": 528, "Fato Relevante": 356,
    "Relatório de Agência de Rating": 221, "Demonstrações Financeiras": 235, "Prospecto": 26,
}
# Types that SILO-BZ reads the body of (its src/pipeline/fnet_diff.py:78 and src/pipeline/fnet_distribution.py:67)
FNET_READ = {
    "Informe Mensal Estruturado": ["fnet_document", "fnet_document_body", "fnet_document_diff"],
    "Rendimentos e Amortizações": ["fnet_distribution", "fnet_distribution_body", "fnet_document"],
}
# The sources outside the official lists (docs/waves/specs/F7.md, "In scope"): each one needs a card, never an exclusion
NAMED = {
    "sec_20f": "SEC (20-F of Brazilian issuers)", "trustees": "Sites of the trustees",
    "rating_agencies": "Rating agencies", "anbima": "ANBIMA", "b3": "B3", "central_bank": "Central bank (BCB)",
    "sector_regulators": "Sector regulators", "courts": "Courts", "official_gazettes": "Official gazettes",
}


class ListError(Exception):
    """A file of the cache is missing or is not what the list needs."""


def slug(text: str) -> str:
    """Lower case, no accent, 1 underscore between the words: the stable part of an id."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", plain).strip("_")


def _file(cache: Path, name: str) -> tuple[Path, str]:
    path = cache / name
    if not path.is_file():
        raise ListError(f"missing file: {path} (the addresses are in src/sources/lists.py)")
    return path, datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).date().isoformat()


def _rows(archive: zipfile.ZipFile, name: str) -> tuple[list[str], list[dict[str, str]]]:
    """The columns and the rows of a CSV file of CVM. It has no quoting: a quote mark is text."""
    with archive.open(name) as handle:
        lines = csv.reader(io.TextIOWrapper(handle, "cp1252", newline=""), delimiter=";", quoting=csv.QUOTE_NONE)
        header = next(lines)
        rows = list(lines)
    if any(len(row) != len(header) for row in rows):
        raise ListError(f"{name}: a row does not have {len(header)} columns")
    return header, [dict(zip(header, row)) for row in rows]


def cvm_datasets(cache: Path) -> dict:
    path, captured = _file(cache, "package_list.json")
    body = json.loads(path.read_text(encoding="utf-8"))
    if not body.get("success") or not body.get("result"):
        raise ListError(f"{path}: not the answer of package_list")
    return {
        "source_url": f"{CVM}/api/3/action/package_list", "captured": captured,
        "entries": [{
            "id": f"cvm:{name}", "name": name, "group": "fund" if name.startswith(FUND) else "company",
            "url": f"{CVM}/dataset/{name}", "silo_tables": READS.get(f"cvm:{name}", []),
        } for name in sorted(body["result"])],
    }


def ipe_types(cache: Path) -> dict:
    """1 entry for each category and type. A document is 1 link: some rows repeat a link or have no protocol number."""
    path, captured = _file(cache, f"{IPE}.zip")
    with zipfile.ZipFile(path) as archive:
        _, rows = _rows(archive, f"{IPE}.csv")
    kinds: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        kinds.setdefault((row["Categoria"].strip(), row["Tipo"].strip()), []).append(row)
    entries = []
    for (category, kind), found in sorted(kinds.items()):
        species: dict[str, set[str]] = {}
        for row in found:
            species.setdefault(row["Especie"].strip(), set()).add(row["Link_Download"])
        keyed = {row["Link_Download"] for row in found if row["Protocolo_Entrega"].strip()}
        entries.append({
            "id": "ipe:" + "/".join(slug(part) for part in (category, kind) if part),
            "name": " > ".join(part for part in (category, kind) if part), "group": "company",
            "category": category, "type": kind,
            "documents": len({row["Link_Download"] for row in found}), "documents_with_protocol": len(keyed),
            "companies": len({row["Codigo_CVM"] for row in found}),
            "species": {name: len(links) for name, links in sorted(species.items()) if name},
            # cia_event has the key (protocol, version): a row with no protocol number cannot be there
            "silo_tables": ["cia_event"] if keyed else [],
        })
    return {
        "source_url": f"{CVM}/dados/CIA_ABERTA/DOC/IPE/DADOS/{IPE}.zip", "captured": captured,
        "delivered_from": min(row["Data_Entrega"] for row in rows),
        "delivered_to": max(row["Data_Entrega"] for row in rows),
        "rows": len(rows), "documents": len({row["Link_Download"] for row in rows}),
        "companies": len({row["Codigo_CVM"] for row in rows}), "entries": entries,
    }


def fre_tables(cache: Path) -> dict:
    path, captured = _file(cache, f"{FRE}.zip")
    entries = []
    with zipfile.ZipFile(path) as archive:
        for name in sorted(archive.namelist()):
            table = "index" if name == f"{FRE}.csv" else name.removeprefix("fre_cia_aberta_").removesuffix("_2026.csv")
            columns, rows = _rows(archive, name)
            company = "CNPJ_CIA" if table == "index" else "CNPJ_Companhia"
            entries.append({
                "id": f"fre:{slug(table)}", "name": table, "group": "company", "file": name, "rows": len(rows),
                "companies": len({row[company] for row in rows}), "columns": columns,
                "silo_tables": READS.get(f"fre:{slug(table)}", []),
            })
    return {"source_url": f"{CVM}/dados/CIA_ABERTA/DOC/FRE/DADOS/{FRE}.zip", "captured": captured, "entries": entries}


def fnet_types(cache: Path) -> dict:
    """The categories of the search page, and the types that a named file counts or reads."""
    path, captured = _file(cache, "fnet_certificados.html")
    chosen = re.search(r'<select id="categoriaDocumento".*?</select>', path.read_text(encoding="utf-8"), re.DOTALL)
    options = re.findall(r'<option value="([1-9]\d*)"\s*>([^<]+)</option>', chosen[0]) if chosen else []
    if not options:
        raise ListError(f"{path}: the list of categories is not in the page")
    entries = []
    for number, text in options:
        name = " ".join(html.unescape(text).split())
        entries.append({
            "id": f"fnet:category/{slug(name)}", "name": name, "group": "fund", "level": "category",
            "category_id": int(number), "documents_2026_11": FNET_COUNTED.get(name),
            "silo_tables": ["fnet_document"] if name in FNET_COUNTED else [],
        })
    categories = {entry["name"] for entry in entries}
    for name in sorted((FNET_COUNTED.keys() | FNET_READ.keys()) - categories):
        entries.append({
            "id": f"fnet:type/{slug(name)}", "name": name, "group": "fund", "level": "type",
            "documents_2026_11": FNET_COUNTED.get(name), "silo_tables": FNET_READ.get(name, ["fnet_document"]),
        })
    return {
        "source_url": FNET, "captured": captured, "counts_from": EVIDENCE,
        "note": "The categories are all the options of the page. The types are only those that the evidence file "
                "counts or SILO-BZ reads: the page loads the others with a script, and the server refused the listing "
                "(HTTP 403 on 2026-12-27). A null count means not counted.",
        "entries": sorted(entries, key=lambda entry: entry["id"]),
    }


def named_sources() -> dict:
    return {
        "source": 'docs/waves/specs/F7.md, "In scope"',
        "entries": [
            {"id": f"other:{key}", "name": name, "group": "other", "silo_tables": []} for key, name in NAMED.items()],
    }


def write_lists(out: Path, cache: Path) -> dict[str, int]:
    """Write every list, or nothing when 1 of them has a problem. Return the number of entries of each list."""
    if not (cache / "SILO-BZ").exists():
        raise ListError(f"missing: {cache / 'SILO-BZ'}, a clone of SILO-BZ or a link to one")
    tables = read_tables(cache / "SILO-BZ")
    lists = {
        "cvm_datasets": cvm_datasets(cache), "ipe_types": ipe_types(cache), "fre_tables": fre_tables(cache),
        "fnet_types": fnet_types(cache), "named_sources": named_sources(),
    }
    entries = [entry for content in lists.values() for entry in content["entries"]]
    ids = [entry["id"] for entry in entries]
    if len(set(ids)) != len(ids):
        raise ListError(f"2 entries have the same id: {sorted({name for name in ids if ids.count(name) > 1})}")
    if unknown := READS.keys() - set(ids):
        raise ListError(f"src/sources/silo.py names entries that are in no list: {sorted(unknown)}")
    if unknown := {name for entry in entries for name in entry["silo_tables"]} - set(tables["tables"]):
        raise ListError(f"src/sources names tables that SILO-BZ does not have: {sorted(unknown)}")
    out.mkdir(parents=True, exist_ok=True)
    for name, content in (lists | {"silo_tables": tables}).items():
        (out / f"{name}.json").write_text(json.dumps(content, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return {name: len(content["entries"]) for name, content in lists.items()} | {"silo_tables": len(tables["tables"])}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--cache", type=Path, default=ROOT / ".cache" / "sources")
    args = parser.parse_args(argv)
    try:
        counts = write_lists(args.out, args.cache)
    except (ListError, OSError, KeyError, ValueError, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(", ".join(f"{name} {count}" for name, count in counts.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
