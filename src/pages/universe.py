"""Select the round 1 companies: the 25 largest non-financial filers by filed debt, DFP 2025.

Rules 1 to 5 and 7 were written before any note was read. Rule 6 was added on 2026-12-25, after
wave 1 had read the notes and before any extraction: the first version kept a holding and its
subsidiary, so the same debt was in the selection twice. It replaces that version.

1. Source: the CVM open-data zip of the DFP 2025. Each company counts with its newest version.
2. Debt = account 2.01.04 + account 2.02.01 of the consolidated balance sheet, period
   ÚLTIMO, in reais (ESCALA_MOEDA MIL is times 1,000). An account counts only with the label
   "Empréstimos e Financiamentos": banks and insurers use the same codes for other items.
   Some filings repeat a row; an exact repeat counts once, and 2 different values raise.
3. A filer with no consolidated balance sheet is not ranked. Its individual accounts are not
   used instead, because they leave out the debt of its subsidiaries.
4. Sector: SETOR_ATIV of the CVM company register. A filer with no register row or no sector
   (for example a foreign issuer such as JBS N.V.) cannot be shown to be non-financial, so
   it is excluded.
5. Holdings: the label "Emp. Adm. Part. - <sector>" counts as <sector>, so a holding of a bank
   is financial and a holding of a power company is not. "Sem Setor Principal" is
   not a financial sector. The 3 financial holdings that filed_panel.py names are excluded.
6. One company per economic group: a filer that is controlled by a filer ranked above it is
   left out, because the consolidated notes of the controlling filer already hold its debt.
   The next in rank takes the place. The links are in src/pages/groups.csv, each with a quote
   of the notes. A filer that rule 4 or 5 excludes leaves no company out, because its notes
   are not read. A joint venture is not control: Cosan and Raízen both stay.
7. Rank by debt, largest first; a tie goes to the smaller CVM code. Keep the first 25.

Output: store/universe_round1.csv
Run:    python -m src.pages.universe
"""
from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

import pandas as pd

from src.data_ingestion.download import CVM_BASE
from src.data_ingestion.filed_panel import FINANCIAL_HOLDINGS
from src.data_ingestion.universe import FINANCIAL_SECTORS, normalize_sector
from src.pages.cache import UNIVERSE_CSV, cache_dir, fetch
from src.pages.groups import load_links, selected_children

YEAR = 2025
TOP_N = 25
DEBT_ACCOUNTS = ("2.01.04", "2.02.01")
DEBT_LABEL = "Empréstimos e Financiamentos"
SCALES = {"MIL": 1000, "UNIDADE": 1}
COLUMNS = [
    "rank", "cd_cvm", "cnpj", "name", "sector", "debt_brl", "reference_date", "id_doc", "version", "received", "link",
    "source_sha256",
]


def _member(archive: zipfile.ZipFile, name: str) -> pd.DataFrame:
    with archive.open(name) as handle:
        frame = pd.read_csv(handle, sep=";", encoding="latin1", dtype=str)
    return frame.assign(cd_cvm=frame["CD_CVM"].astype(int), version=frame["VERSAO"].astype(int))


def newest_documents(index: pd.DataFrame) -> pd.DataFrame:
    """1 row per company: the newest version of its last fiscal year in the index."""
    ordered = index.assign(doc_number=index["ID_DOC"].astype(int))
    return ordered.sort_values(["cd_cvm", "DT_REFER", "version", "doc_number"]).drop_duplicates("cd_cvm", keep="last")


def filed_debt(balance: pd.DataFrame) -> pd.DataFrame:
    """Debt in reais of each filing (cd_cvm, DT_REFER, version)."""
    rows = balance[
        (balance["ORDEM_EXERC"] == "ÚLTIMO")
        & balance["CD_CONTA"].isin(DEBT_ACCOUNTS)
        & (balance["DS_CONTA"] == DEBT_LABEL)
    ]
    unknown = set(rows["ESCALA_MOEDA"]) - set(SCALES)
    if unknown or set(rows["MOEDA"]) - {"REAL"}:
        raise ValueError(f"unknown scale or currency: {sorted(unknown)} {sorted(set(rows['MOEDA']))}")
    filing = ["cd_cvm", "DT_REFER", "version"]
    rows = rows.assign(debt_brl=rows["VL_CONTA"].astype(float) * rows["ESCALA_MOEDA"].map(SCALES))
    rows = rows[filing + ["CD_CONTA", "debt_brl"]].drop_duplicates()
    if rows.duplicated(filing + ["CD_CONTA"]).any():
        raise ValueError("a filing has 2 different values for 1 debt account")
    return rows.groupby(filing, as_index=False)["debt_brl"].sum()


def sectors(register_csv: Path) -> pd.Series:
    """Sector by CVM code. A code with 2 register rows keeps the active one, then the newest."""
    frame = pd.read_csv(register_csv, sep=";", encoding="latin1", dtype=str)
    frame = frame.assign(cd_cvm=frame["CD_CVM"].astype(int), active=frame["SIT"] == "ATIVO")
    frame = frame.sort_values(["active", "DT_REG"]).drop_duplicates("cd_cvm", keep="last")
    return frame.dropna(subset=["SETOR_ATIV"]).set_index("cd_cvm")["SETOR_ATIV"].map(normalize_sector)


def controlled(ranked: pd.DataFrame, links: list[dict]) -> dict[int, str]:
    """Rule 6: CVM code -> the reason, for each filer with a controlling filer ranked above it."""
    parents: dict[int, list[int]] = {}
    for link in links:
        parents.setdefault(link["child_cd_cvm"], []).append(link["parent_cd_cvm"])
    above: dict[int, str] = {}
    reasons = {}
    for row in ranked[ranked["excluded"] == ""].itertuples():
        for parent in parents.get(row.cd_cvm, []):
            if parent in above:
                reasons[row.cd_cvm] = f"controlled by {parent} {above[parent]}"
        above[row.cd_cvm] = row.DENOM_CIA
    return reasons


def rank_filers(dfp_zip: Path, register_csv: Path, links: list[dict] | None = None) -> pd.DataFrame:
    """Every filer with consolidated debt, largest first. `excluded` is empty or the reason."""
    with zipfile.ZipFile(dfp_zip) as archive:
        index = _member(archive, f"dfp_cia_aberta_{YEAR}.csv")
        balance = _member(archive, f"dfp_cia_aberta_BPP_con_{YEAR}.csv")
    table = newest_documents(index).merge(filed_debt(balance), on=["cd_cvm", "DT_REFER", "version"])
    table["sector"] = table["cd_cvm"].map(sectors(register_csv))

    def reason(row) -> str:
        if pd.isna(row.sector):
            return "no sector in the CVM register"
        if row.sector in FINANCIAL_SECTORS or row.cd_cvm in FINANCIAL_HOLDINGS:
            return "financial"
        return ""

    table["excluded"] = [reason(row) for row in table.itertuples()]
    table = table.sort_values(["debt_brl", "cd_cvm"], ascending=[False, True]).reset_index(drop=True)
    reasons = controlled(table, load_links() if links is None else links)
    table["excluded"] = [reasons.get(row.cd_cvm, row.excluded) for row in table.itertuples()]
    return table


def select(dfp_zip: Path, register_csv: Path, top_n: int = TOP_N, links: list[dict] | None = None) -> pd.DataFrame:
    links = load_links() if links is None else links
    ranked = rank_filers(dfp_zip, register_csv, links)
    chosen = ranked[ranked["excluded"] == ""].head(top_n).reset_index(drop=True)
    both = selected_children(links, set(chosen["cd_cvm"]))
    if both:
        raise ValueError(f"a child is ranked above its parent: {both}")
    chosen = chosen.rename(columns={
        "CNPJ_CIA": "cnpj", "DENOM_CIA": "name", "DT_REFER": "reference_date", "ID_DOC": "id_doc",
        "DT_RECEB": "received", "LINK_DOC": "link",
    })
    chosen["rank"] = chosen.index + 1
    chosen["debt_brl"] = chosen["debt_brl"].round().astype("int64")
    chosen["source_sha256"] = hashlib.sha256(dfp_zip.read_bytes()).hexdigest()
    return chosen[COLUMNS]


def main() -> pd.DataFrame:
    name = f"dfp_cia_aberta_{YEAR}.zip"
    dfp_zip = fetch(f"{CVM_BASE}/DOC/DFP/DADOS/{name}", cache_dir() / name)
    register_csv = fetch(f"{CVM_BASE}/CAD/DADOS/cad_cia_aberta.csv", cache_dir() / "cad_cia_aberta.csv")
    chosen = select(dfp_zip, register_csv)
    UNIVERSE_CSV.parent.mkdir(parents=True, exist_ok=True)
    chosen.to_csv(UNIVERSE_CSV, index=False, lineterminator="\n")
    ranked = rank_filers(dfp_zip, register_csv)
    skipped = ranked[(ranked["excluded"] != "") & (ranked["debt_brl"] >= chosen["debt_brl"].min())]
    for row in skipped.itertuples():
        print(f"excluded: {row.cd_cvm} {row.DENOM_CIA}: {row.excluded} (R$ {row.debt_brl / 1e9:.1f} bn)")
    for row in chosen.itertuples():
        print(f"{row.rank:2d} {row.cd_cvm:6d} R$ {row.debt_brl / 1e9:6.1f} bn  {row.name} [{row.sector}]")
    return chosen


if __name__ == "__main__":
    main()
