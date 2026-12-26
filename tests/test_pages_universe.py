"""The round 1 selection rule, on a small zip in the CVM format. No download."""
import zipfile

import pandas as pd
import pytest

from src.data_ingestion.universe import FINANCIAL_SECTORS, normalize_sector
from src.pages.cache import UNIVERSE_CSV
from src.pages.universe import TOP_N, rank_filers, select

LABEL = "Empréstimos e Financiamentos"
BALANCE_HEAD = "CNPJ_CIA;DT_REFER;VERSAO;DENOM_CIA;CD_CVM;MOEDA;ESCALA_MOEDA;ORDEM_EXERC;CD_CONTA;DS_CONTA;VL_CONTA"
INDEX_HEAD = "CNPJ_CIA;DT_REFER;VERSAO;DENOM_CIA;CD_CVM;CATEG_DOC;ID_DOC;DT_RECEB;LINK_DOC"


def debt(code, short, long, version=1, scale="MIL", period="ÚLTIMO", label=LABEL, date="2025-12-31"):
    head = f"0;{date};{version};C{code};{code:06d};REAL;{scale};{period}"
    return [f"{head};2.01.04;{label};{short}", f"{head};2.02.01;{label};{long}"]


def build(tmp_path, balance, sectors, versions=None):
    codes = sorted({int(line.split(";")[4]) for line in balance} | set(sectors))
    index = [
        f"0;2025-12-31;{v};C{c};{c:06d};DFP;{c * 10 + v};2026-03-0{v};http://www.rad.cvm.gov.br/{c}/{v}"
        for c in codes for v in range(1, (versions or {}).get(c, 1) + 1)
    ]
    path, register = tmp_path / "dfp.zip", tmp_path / "cad.csv"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("dfp_cia_aberta_2025.csv", "\n".join([INDEX_HEAD, *index]).encode("latin1"))
        archive.writestr("dfp_cia_aberta_BPP_con_2025.csv", "\n".join([BALANCE_HEAD, *balance]).encode("latin1"))
    lines = [f"{c:06d};{s};ATIVO;2000-01-01" for c, s in sectors.items()]
    register.write_bytes("\n".join(["CD_CVM;SETOR_ATIV;SIT;DT_REG", *lines]).encode("latin1"))
    return path, register


def test_the_same_zip_gives_the_same_25_codes_in_the_same_order(tmp_path):
    balance = [line for code in range(1, 41) for line in debt(code, 1, code // 4)]
    path, register = build(tmp_path, balance, {c: "Bancos" if c % 5 == 0 else "Alimentos" for c in range(1, 41)})
    first, second = select(path, register), select(path, register)
    pd.testing.assert_frame_equal(first, second)
    assert len(first) == TOP_N == 25
    assert not set(first["sector"]) & FINANCIAL_SECTORS
    # Codes 36 to 39 have the same debt: the smaller code is first. 40 is a bank.
    assert list(first["cd_cvm"][:4]) == [36, 37, 38, 39]


def test_sector_rule_for_banks_holdings_and_filers_without_a_register_row(tmp_path):
    balance = debt(1, 9, 9) + debt(2, 8, 8) + debt(3, 7, 7) + debt(4, 6, 6) + debt(80233, 99, 99) + debt(16772, 5, 5)
    path, register = build(tmp_path, balance, {
        1: "Emp. Adm. Part. - Intermediação Financeira", 2: "Emp. Adm. Part. - Energia Elétrica",
        3: "Emp. Adm. Part. - Sem Setor Principal", 4: "Bancos", 16772: "Emp. Adm. Participações",
    })
    assert list(select(path, register)["cd_cvm"]) == [2, 3]
    reasons = rank_filers(path, register).set_index("cd_cvm")["excluded"]
    assert reasons[80233] == "no sector in the CVM register"
    assert reasons[1] == reasons[4] == reasons[16772] == "financial"


def test_debt_is_in_reais_and_counts_a_repeated_row_once(tmp_path):
    balance = (
        debt(1, 2, 3) + debt(1, 2, 3) + debt(1, 900, 900, period="PENÚLTIMO") + debt(2, 4000, 2000, scale="UNIDADE")
        + debt(3, 50, 50, label="Depósitos")
    )
    path, register = build(tmp_path, balance, {1: "Alimentos", 2: "Alimentos", 3: "Alimentos"})
    assert select(path, register).set_index("cd_cvm")["debt_brl"].to_dict() == {2: 6000, 1: 5000}


def link(child, parent):
    return {"child_cd_cvm": child, "child_name": f"C{child}", "parent_cd_cvm": parent, "parent_name": f"C{parent}"}


def test_a_filer_controlled_by_a_filer_ranked_above_it_gives_its_place_to_the_next(tmp_path):
    balance = [line for code, amount in ((1, 9), (2, 8), (3, 7), (4, 6), (5, 5)) for line in debt(code, 0, amount)]
    path, register = build(tmp_path, balance, {1: "Alimentos", 2: "Alimentos", 3: "Alimentos", 4: "Bancos", 5: "Alimentos"})
    # 3 is a child of 2, which is a child of 1. 5 is a child of a bank, which is not in the ranking.
    links = [link(2, 1), link(3, 2), link(5, 4)]
    assert list(select(path, register, top_n=2, links=[])["cd_cvm"]) == [1, 2]
    assert list(select(path, register, top_n=2, links=links)["cd_cvm"]) == [1, 5]
    reasons = rank_filers(path, register, links).set_index("cd_cvm")["excluded"]
    assert (reasons[2], reasons[3], reasons[5]) == ("controlled by 1 C1", "controlled by 2 C2", "")


def test_a_child_ranked_above_its_parent_raises(tmp_path):
    path, register = build(tmp_path, debt(1, 9, 9) + debt(2, 9, 9), {1: "Alimentos", 2: "Alimentos"})
    with pytest.raises(ValueError, match="1 C1 is controlled by 2 C2"):
        select(path, register, links=[link(1, 2)])


def test_two_values_for_one_account_raise(tmp_path):
    path, register = build(tmp_path, debt(1, 2, 3) + debt(1, 2, 4), {1: "Alimentos"})
    with pytest.raises(ValueError, match="2 different values"):
        select(path, register)


def test_the_newest_version_counts(tmp_path):
    path, register = build(tmp_path, debt(1, 1, 1) + debt(1, 5, 5, version=2), {1: "Alimentos"}, versions={1: 2})
    row = select(path, register).iloc[0]
    assert (row["version"], row["id_doc"], row["debt_brl"], row["received"]) == (2, "12", 10_000, "2026-03-02")


def test_a_filer_without_a_consolidated_statement_is_not_ranked(tmp_path):
    path, register = build(tmp_path, debt(1, 1, 1), {1: "Alimentos", 2: "Alimentos"})
    assert list(select(path, register)["cd_cvm"]) == [1]


def test_the_committed_selection_has_25_companies_and_no_financial_sector():
    table = pd.read_csv(UNIVERSE_CSV)
    assert list(table["rank"]) == list(range(1, 26)) and table["cd_cvm"].is_unique
    assert not set(table["sector"].map(normalize_sector)) & FINANCIAL_SECTORS
    order = table.sort_values(["debt_brl", "cd_cvm"], ascending=[False, True])
    assert list(order["cd_cvm"]) == list(table["cd_cvm"])
