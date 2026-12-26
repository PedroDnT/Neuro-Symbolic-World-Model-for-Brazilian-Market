"""The settled gold, on 1 invented company: every action of a decision, the build, and 1 failure for each check."""
import csv
import json

import pytest

from src.benchmark import readings
from src.benchmark.check_gold import main
from src.pages.store import INDEX_FIELDS, text_hash, write_index, write_pages

COMPANY, ID_DOC = 7, 70
UNIT = "(em milhares de reais)\r\n"
PAGES = {
    10: UNIT + "Consolidado\r\n31/12/2025 31/12/2024\r\nBanco Alfa CDI + 1,50% 1.000 900\r\n"
        "Banco Beta IPCA + 5,00% 2.000 1.800\r\nBanco Gama 3.500 3.100\r\nBanco Delta 500 450\r\nBanco Zeta 700 650",
    11: UNIT + "Vencimentos da dívida\r\n2026 1.200\r\n2027 2.300\r\n2028 em diante 3.500",
    12: UNIT + "Outro cronograma\r\n2026 1.210\r\n2027 2.310\r\n2028 em diante 3.510",
    13: UNIT + "Fluxo de caixa\r\nPeríodo 2026 2027\r\nPrincipal 110 220\r\nJuros 11 22",
    14: "Dívida líquida / EBITDA menor ou igual a 3,50 nas debêntures.\r\n"
        "Cobertura de juros maior ou igual a 2,00 no contrato.",
    15: "Os detalhes dos financiamentos estão demonstrados a seguir:",
}
THOUSAND = {"unit": "thousand", "unit_as_written": "em milhares de reais"}


def debt(quote, amount, indexer, page=10, **more):
    return {"page": page, "quote": quote, "instrument": None, "lender": None, "stated_rate": None, "indexer": indexer,
            "currency": "BRL", "swapped_to_cdi": False, "amounts": [amount], **THOUSAND, **more}


def bucket(page, quote, label, *amounts, last="same", **more):
    year = label[:4]
    return {"page": page, "quote": quote, "period_label": label, "period_basis": "calendar", "first_year": year,
            "starts_after_first_year": False, "last_year": year if last == "same" else last, "from_months": None,
            "to_months": None, "amount_basis": "carrying", "includes_leases": False, "amounts": list(amounts),
            "printed_as_outflow": False, **THOUSAND, **more}


def ratio(quote, name, metric, comparator, threshold, **more):
    return {"page": 14, "quote": quote, "metric": metric, "metric_as_written": name, "comparator": comparator,
            "threshold": threshold, "current_level": None, "level_unit": "times", "unit": None, "unit_as_written": None,
            "test_frequency": "not_stated", "instrument": None, "compliance_status": "not_stated", **more}


def schedule(page, *amounts):
    first, second, third = amounts
    return [bucket(page, f"2026 {first}", "2026", first), bucket(page, f"2027 {second}", "2027", second),
            bucket(page, f"2028 em diante {third}", "2028 em diante", third, last=None)]


ALFA = debt("Banco Alfa CDI + 1,50% 1.000 900", "1.000", "CDI", lender="Banco Alfa")
BETA = debt("Banco Beta IPCA + 5,00% 2.000 1.800", "2.000", "IPCA")
GAMA, DELTA, ZETA = debt("Banco Gama 3.500 3.100", "3.500", "OTHER"), debt("Banco Delta 500 450", "500", "OTHER"), debt(
    "Banco Zeta 700 650", "700", "OTHER")
LEVERAGE = ratio("Dívida líquida / EBITDA menor ou igual a 3,50 nas debêntures", "Dívida líquida / EBITDA",
                 "net_debt_to_ebitda", "<=", "3,50", compliance_status="waived")
COVER = ratio("Cobertura de juros maior ou igual a 2,00 no contrato", "Cobertura de juros", "ebitda_to_interest", ">=",
              "2,00")
PICTURE = debt("FINEM TJLP + 1,72% 6.100 5.900", "6.100", "TJLP_TLP", page=15, picture_only=True)
OTHER_SCHEDULE = schedule(12, "1.210", "2.310", "3.510")
A = {"debt_lines": [ALFA, BETA, GAMA, DELTA, ZETA],
     "maturity_buckets": schedule(11, "1.200", "2.300", "3.500") + OTHER_SCHEDULE,
     "covenants": [LEVERAGE, COVER]}
B = {"debt_lines": [{**ALFA, "lender": None}, BETA, {**GAMA, "indexer": "FIXED"}, {**DELTA, "indexer": "FIXED"},
                    {**ZETA, "indexer": "FIXED"}, PICTURE],
     "maturity_buckets": A["maturity_buckets"], "covenants": [{**LEVERAGE, "compliance_status": "not_stated"}, COVER]}
# Principal and interest in 2 rows: no quote of 1 row proves the 2 amounts, so the check refuses the item.
REFUSED = bucket(13, "Principal 110 220", "2027", "220", "22", amount_basis="undiscounted")


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def load(root, name):
    return json.loads((root / "gold" / name).read_text(encoding="utf-8"))


def change(root, name, edit):
    value = load(root, name)
    edit(value)
    dump(root / "gold" / name, value)


@pytest.fixture
def root(tmp_path):
    """A store with 2 readings that differ, their comparison, omitted items and 1 decision for each action."""
    directory = tmp_path / "store"
    filing = {"cd_cvm": COMPANY, "id_doc": ID_DOC, "version": 1, "received": "2026-03-01"}
    write_pages(directory / "pages", COMPANY, [
        {**filing, "page": page, "located_by": ["rule"], "text": text, "text_sha256": text_hash(text)}
        for page, text in PAGES.items()])
    write_index(directory / "pages", [{
        **dict.fromkeys(INDEX_FIELDS, ""), **filing, "name": "INVENTADA S.A.", "status": "ok",
        "pages_located": len(PAGES), "picture_pages": "15"}])
    row = {**filing, "name": "INVENTADA S.A.", "cnpj": "00.000.000/0001-00", "reference_date": "2025-12-31",
           "debt_brl": "7700000"}
    with open(directory / "universe_round1.csv", "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, row)
        writer.writeheader()
        writer.writerow(row)
    for reader, channel, lists in (("A", "text", A), ("B", "image", B)):
        dump(directory / "gold" / "readings" / str(COMPANY) / f"{reader}.json", {
            "reader": reader, "channel": channel, "cd_cvm": COMPANY, "id_doc": ID_DOC, "pages": list(PAGES), **lists})
    assert readings.main(["--store", str(directory), "compare"]) == 0
    for reader, table in (("A", "maturity_buckets"), ("B", "maturity_bucket")):  # the files use both names
        dump(directory / "gold" / "omitted" / f"{reader}_{COMPANY}.json", [
            {"table": table, "page": 13, "quote": REFUSED["quote"], "why": "a doubt", "item": REFUSED}])
    listed = load(directory, "readings/disagreements.json")
    group = {one["A"]["item"]["quote"] if one["A"] else "picture": one["group"] for one in listed["disagreements"]}
    dump(directory / "gold" / "settled" / "decisions.json", {"decisions": [
        {"id": "D1", "action": "take_A", "groups": [group[GAMA["quote"]]], "reason": "r1"},
        {"id": "D2", "action": "take_B", "decided_by": "session", "groups": [group[DELTA["quote"]]], "reason": "r2"},
        {"id": "D3", "action": "set_aside", "groups": [group[ZETA["quote"]]], "reason": "r3",
         "agreed": [{"cd_cvm": COMPANY, "table": "maturity_bucket", "page": 12}],
         "omitted": [{"cd_cvm": COMPANY, "table": "maturity_bucket", "page": 13}]},
        {"id": "D4", "action": "picture_fact", "groups": [group["picture"]], "reason": "r4"},
        {"id": "U1", "action": "take_B", "decided_by": "session", "reason": "r5", "unscored": [
            {"cd_cvm": COMPANY, "table": "covenant", "field": "compliance_status", "A": "waived", "B": "not_stated"}]},
    ]})
    return directory


def build(root):
    return main([str(root / "gold"), "--build"])


@pytest.fixture
def built(root):
    assert build(root) == 0
    return root


def failures(root, capsys, *arguments):
    """The problems that the command prints. It must fail."""
    capsys.readouterr()
    assert main([str(root / "gold"), *arguments]) == 1
    return [line for line in capsys.readouterr().out.splitlines() if line.startswith("PROBLEM ")]


def settled(root, table):
    return {one["item"]["quote"]: one for one in load(root, f"settled/{COMPANY}.json")[table]}


# The build


def test_the_built_gold_passes_and_the_summary_counts_the_session_apart(built, capsys):
    capsys.readouterr()
    assert main([str(built / "gold")]) == 0
    printed = capsys.readouterr().out
    assert printed.startswith("no problems: 1 companies, 9 gold items (4 debt_lines, 3 maturity_buckets, 2 covenants; ")
    assert "7 agreed, 1 by the owner, 1 by the session), 6 set aside, 1 picture facts" in printed
    assert "decisions: 3 by the owner, 2 by the session" in printed


def test_an_agreed_item_takes_reader_a_and_keeps_the_value_of_b(built):
    alfa = settled(built, "debt_lines")[ALFA["quote"]]
    assert alfa["decision"] == {"kind": "agreed"} and alfa["values"] == {"amount": "1000000", "indexer": "CDI"}
    assert alfa["pairing"] == {"amount_brl": "1000000", "indexer": "CDI"}
    assert alfa["item"]["lender"] == "Banco Alfa"
    assert alfa["unscored"] == {"lender": {"A": "Banco Alfa", "B": None, "took": "A"}}


def test_take_a_and_take_b(built):
    lines = settled(built, "debt_lines")
    assert set(lines) == {one["quote"] for one in (ALFA, BETA, GAMA, DELTA)}
    gama, delta = lines[GAMA["quote"]], lines[DELTA["quote"]]
    assert gama["decision"] == {"kind": "owner", "id": "D1", "took": "A"} and gama["pairing"]["indexer"] == "OTHER"
    assert delta["decision"] == {"kind": "session", "id": "D2", "took": "B"} and delta["pairing"]["indexer"] == "FIXED"


def test_an_unscored_decision_takes_the_value_of_b(built):
    covenant = settled(built, "covenants")[LEVERAGE["quote"]]
    assert covenant["decision"] == {"kind": "agreed"} and covenant["item"]["compliance_status"] == "not_stated"
    assert covenant["unscored"]["compliance_status"] == {
        "A": "waived", "B": "not_stated", "took": "B", "kind": "session", "id": "U1"}
    assert covenant["pairing"] == {
        "metric": "net_debt_to_ebitda", "comparator": "<=", "threshold": "3.5", "level_unit": "times"}


def test_the_pairing_of_a_bucket(built):
    last = settled(built, "maturity_buckets")["2028 em diante 3.500"]
    assert last["pairing"] == {
        "amount_basis": "carrying", "period_basis": "calendar", "from_months": None, "to_months": None,
        "first_year": 2028, "last_year": None, "amount_brl": "3500000"}


def test_set_aside_holds_each_form_once(built):
    aside = load(built, "settled/set_aside.json")
    assert {(one["decision"]["id"], one["reason"]) for one in aside} == {("D3", "r3")}
    group = [one for one in aside if one["source"] == "group"]
    assert sorted((one["pairing"]["indexer"], *one["check"]) for one in group) == [("FIXED", "B"), ("OTHER", "A")]
    agreed = [one for one in aside if one["source"] == "agreed"]
    assert [one["page"] for one in agreed] == [12] * 3
    assert all(one["check"] == {"A": "passed", "B": "passed"} for one in agreed)
    assert {one["item"]["page"] for one in settled(built, "maturity_buckets").values()} == {11}


def test_an_omitted_item_that_the_check_refuses_has_values_and_a_mark(built):
    omitted = [one for one in load(built, "settled/set_aside.json") if one["source"] == "omitted"]
    assert len(omitted) == 1 and set(omitted[0]["check"]) == {"A", "B"} and "passed" not in omitted[0]["check"].values()
    assert omitted[0]["pairing"] == {
        "amount_basis": "undiscounted", "period_basis": "calendar", "from_months": None, "to_months": None,
        "first_year": 2027, "last_year": 2027, "amount_brl": "242000"}


def test_2_equal_items_of_1_reader_are_2_entries(root):
    path = f"omitted/A_{COMPANY}.json"
    change(root, path, lambda items: items.append(items[0]))
    assert build(root) == 0
    omitted = [one for one in load(root, "settled/set_aside.json") if one["source"] == "omitted"]
    assert sorted(len(one["check"]) for one in omitted) == [1, 2] and len({one["id"] for one in omitted}) == 2


def test_a_picture_fact_is_apart(built):
    facts = load(built, "settled/picture_facts.json")
    assert [(one["page"], one["reader"], one["decision"]["id"], one["pairing"]) for one in facts] == [
        (15, "B", "D4", {"amount_brl": "6100000", "indexer": "TJLP_TLP"})]


def test_the_documents(built):
    folder = built / "gold" / "settled"
    sample, readme = ((folder / name).read_text(encoding="utf-8") for name in ("SAMPLE.md", "README.md"))
    assert "R$ 1,000,000, indexer CDI" in sample and "at most 3.5 times" in sample and "due in 2026" in sample
    assert GAMA["quote"] not in sample  # only agreed items
    assert "| **all** | 9 | 7 | 1 | 1 | 6 | 1 |" in readme and len(readme.splitlines()) <= 60


def test_the_build_is_the_same_twice(built):
    folder = built / "gold" / "settled"
    before = {path.name: path.read_bytes() for path in folder.iterdir()}
    assert build(built) == 0
    assert {path.name: path.read_bytes() for path in folder.iterdir()} == before and len(before) == 6


# 1 failure for each check


def test_a_reading_that_changed_after_the_comparison(built, capsys):
    change(built, f"readings/{COMPANY}/B.json", lambda one: one["debt_lines"][0].update(note="uma dúvida"))
    assert any("7: stale comparison" in line and line.endswith("reading B") for line in failures(built, capsys))


def test_a_comparison_and_a_list_that_were_edited(built, capsys):
    change(built, "readings/disagreements.json", lambda one: one["disagreements"].pop())
    assert any("disagreements.json is not what the comparisons give" in line for line in failures(built, capsys))
    change(built, f"readings/{COMPANY}/comparison.json", lambda one: one["agreed"].pop())
    assert any("7: stale comparison" in line for line in failures(built, capsys))


@pytest.mark.parametrize("edit, words", [
    (lambda every: every.pop(0), "named by 0 decisions"),
    (lambda every: every[1]["groups"].extend(every[0]["groups"]), "named by 2 decisions"),
    (lambda every: every[0]["groups"].append("7-group-0"), "decision D1: no group 7-group-0"),
    (lambda every: every[2]["agreed"][0].update(page=99), "decision D3: the agreed selector"),
    (lambda every: every[2]["omitted"][0].update(page=99), "decision D3: the omitted selector"),
    (lambda every: every[4]["unscored"][0].update(A="breached"), "decision U1: the unscored selector"),
    (lambda every: every[0].update(action="take_C"), "decision D1: the action take_C"),
    (lambda every: every[1].update(id="D1"), "decision D1: the id is there 2 times"),
])
def test_a_decision_that_does_not_fit_stops_the_build(built, capsys, edit, words):
    before = (built / "gold" / "settled" / f"{COMPANY}.json").read_bytes()
    change(built, "settled/decisions.json", lambda one: edit(one["decisions"]))
    for arguments in ((), ("--build",)):
        assert any(words in line for line in failures(built, capsys, *arguments))
    assert (built / "gold" / "settled" / f"{COMPANY}.json").read_bytes() == before


def test_a_file_that_is_missing_or_too_many(built, capsys):
    folder = built / "gold" / "settled"
    (folder / f"{COMPANY}.json").rename(folder / "8.json")
    printed = " ".join(failures(built, capsys))
    assert "settled/7.json: no such file" in printed and "settled/8.json: the build does not write this file" in printed


def test_a_company_with_no_reading(built, capsys):
    (built / "gold" / "readings" / str(COMPANY) / "A.json").unlink()
    assert any("7: no A.json" in line for line in failures(built, capsys))


@pytest.mark.parametrize("edit, words", [
    (lambda one: one.update(unscored={}), "not equal to a fresh build"),
    (lambda one: one.pop("decision"), "no decision that exists"),
    (lambda one: one.update(decision={"kind": "owner", "id": "D9", "took": "A"}), "no decision that exists"),
    (lambda one: one.update(decision={"kind": "owner", "id": "D1", "took": "B"}), "no decision that exists"),
    (lambda one: one["item"].update(quote="Banco Alfa CDI 1.000"), "the quote is not in the text layer"),
    (lambda one: one["item"].update(indexer="IPCA"), "the check refuses it: indexer_mismatch"),
    (lambda one: one["pairing"].update(amount_brl="900000"), "the check gives other values"),
    (lambda one: one.pop("item"), "settled/7.json: damaged"),
])
def test_a_settled_item_that_was_edited(built, capsys, edit, words):
    change(built, f"settled/{COMPANY}.json", lambda one: edit(one["debt_lines"][0]))
    assert any(words in line for line in failures(built, capsys))


@pytest.mark.parametrize("name", ["set_aside.json", "picture_facts.json"])
def test_a_settled_item_that_is_also_in_another_list(built, capsys, name):
    item = settled(built, "debt_lines")[ALFA["quote"]]
    change(built, f"settled/{name}", lambda every: every.append({**every[0], "table": "debt_line", "page": 10, **{
        field: item[field] for field in ("id", "item", "pairing")}}))
    assert any(f"it is also in {name}" in line for line in failures(built, capsys))


def test_a_picture_fact_that_the_text_layer_prints(built, capsys):
    change(built, "settled/picture_facts.json", lambda every: every[0].update(
        page=10, item={**ALFA, "picture_only": True}))
    assert any("not a picture fact" in line for line in failures(built, capsys))


def test_a_directory_that_is_not_the_gold(tmp_path):
    with pytest.raises(SystemExit) as stopped:
        main([str(tmp_path)])
    assert stopped.value.code == 2
