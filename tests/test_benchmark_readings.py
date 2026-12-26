"""The 2 readings of the benchmark, on 1 invented company: the format, the check, the comparison and the commands."""
import csv
import json
import random
from datetime import date

import pytest

from src.benchmark import readings
from src.benchmark.readings import check_reading, find_lines, main
from src.extraction_v2.check import check
from src.extraction_v2.readers import read_text
from src.extraction_v2.schemas import Extraction
from src.extraction_v2.writer import Store
from src.pages.cache import STORE_DIR
from src.pages.images import image_path
from src.pages.store import INDEX_FIELDS, text_hash, write_index, write_pages
from src.warehouse.records import CONTRACTS

COMPANY, ID_DOC = 7, 70
HEADING = "(em milhares de reais)\r\nConsolidado\r\n31/12/2025 31/12/2024\r\n"
PAGES = {
    10: HEADING + "Banco Alfa CDI + 1,50% 1.000 900\r\nBanco Beta IPCA + 5,00% 2.000 1.800\r\nBanco Gama CDI + 2,00% 3.500 3.100\r\n"
        "Agência Delta pré-fixado\r\nde 6,00% 500 450\r\nTotal 7.000 6.250",
    11: HEADING + "Empréstimos em CDI 4.500 4.000\r\nEmpréstimos em IPCA 2.000 1.800\r\nEmpréstimos em taxa pré-fixada 500 450",
    12: "(em milhares de reais)\r\nVencimentos da dívida\r\n2026 1.200\r\n2027 2.300\r\n2028 em diante 3.500\r\nTotal 7.000",
    13: "(em milhares de reais)\r\nFluxo de caixa contratual\r\nAté 1 ano De 1 a 2 anos Acima de 2 anos\r\nEmpréstimos e financiamentos 1.500 2.900 4.100",
    14: "Dívida líquida / EBITDA menor ou igual a 3,50 nas debêntures da 1ª emissão.\r\n"
        "Dívida líquida / EBITDA menor ou igual a 3,50 nas debêntures da 2ª emissão.\r\nPatrimônio líquido não inferior a R$ 500 milhões.",
    15: "Os detalhes dos financiamentos estão demonstrados a seguir:",
}


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("ROUND1_CACHE", str(tmp_path / "cache"))
    directory = tmp_path / "store"
    filing = {"cd_cvm": COMPANY, "id_doc": ID_DOC, "version": 1, "received": "2026-03-01"}
    write_pages(directory / "pages", COMPANY, [
        {**filing, "page": page, "located_by": ["rule"], "text": text, "text_sha256": text_hash(text)} for page, text in PAGES.items()])
    write_index(directory / "pages", [{**dict.fromkeys(INDEX_FIELDS, ""), **filing, "name": "INVENTADA S.A.", "status": "ok",
                                       "pages_located": len(PAGES), "picture_pages": "15"}])
    with open(directory / "universe_round1.csv", "w", encoding="utf-8", newline="") as handle:
        row = {**filing, "name": "INVENTADA S.A.", "cnpj": "00.000.000/0001-00", "reference_date": "2025-12-31", "debt_brl": "7000000"}
        writer = csv.DictWriter(handle, row)
        writer.writeheader()
        writer.writerow(row)
    return directory


THOUSAND = {"unit": "thousand", "unit_as_written": "em milhares de reais"}


def debt(page, quote, amounts, indexer, **more):
    return {"page": page, "quote": quote, "instrument": None, "lender": None, "stated_rate": None, "indexer": indexer,
            "currency": "BRL", "swapped_to_cdi": False, "amounts": [amounts] if isinstance(amounts, str) else amounts, **THOUSAND, **more}


def bucket(page, quote, label, amount, basis="carrying", years=None, months=(None, None), **more):
    return {"page": page, "quote": quote, "period_label": label, "period_basis": "calendar" if years else "relative",
            "first_year": years and years[0], "starts_after_first_year": False, "last_year": years and years[1], "from_months": months[0],
            "to_months": months[1], "amount_basis": basis, "includes_leases": False, "amounts": [amount], "printed_as_outflow": False,
            **THOUSAND, **more}


def ratio(edition, **more):
    return {"page": 14, "quote": f"Dívida líquida / EBITDA menor ou igual a 3,50 nas debêntures da {edition} emissão", "metric": "net_debt_to_ebitda",
            "metric_as_written": "Dívida líquida / EBITDA", "comparator": "<=", "threshold": "3,50", "current_level": None, "level_unit": "times",
            "unit": None, "unit_as_written": None, "test_frequency": "not_stated", "instrument": f"debêntures da {edition} emissão",
            "compliance_status": "not_stated", **more}


EQUITY = {**ratio("1ª"), "quote": "Patrimônio líquido não inferior a R$ 500 milhões", "metric": "equity", "metric_as_written": "Patrimônio líquido",
          "comparator": ">=", "threshold": "500", "level_unit": "reais", "unit": "million", "unit_as_written": "milhões", "instrument": None}
ALFA = debt(10, "Banco Alfa CDI + 1,50% 1.000 900", "1.000", "CDI", lender="Banco Alfa", stated_rate="CDI + 1,50%")
BETA = debt(10, "Banco Beta IPCA + 5,00% 2.000 1.800", "2.000", "IPCA", lender="Banco Beta")
GAMA = debt(10, "Banco Gama CDI + 2,00% 3.500 3.100", "3.500", "CDI")
DELTA = debt(10, "Agência Delta pré-fixado de 6,00% 500 450", "500", "FIXED")
TABLE_X = [ALFA, BETA, GAMA, DELTA]
TABLE_Y = [debt(11, "Empréstimos em CDI 4.500 4.000", "4.500", "CDI"), debt(11, "Empréstimos em IPCA 2.000 1.800", "2.000", "IPCA"),
           debt(11, "Empréstimos em taxa pré-fixada 500 450", "500", "FIXED")]
SCHEDULE = [bucket(12, "2026 1.200", "2026", "1.200", years=("2026", "2026")), bucket(12, "2027 2.300", "2027", "2.300", years=("2027", "2027")),
            bucket(12, "2028 em diante 3.500", "2028 em diante", "3.500", years=("2028", None))]
ROW = "Empréstimos e financiamentos 1.500 2.900 4.100"
CASH_FLOW = [bucket(13, ROW, "Até 1 ano", "1.500", "undiscounted", months=(0, 12)), bucket(13, ROW, "De 1 a 2 anos", "2.900", "undiscounted", months=(12, 24)),
             bucket(13, ROW, "Acima de 2 anos", "4.100", "undiscounted", months=(24, None))]
COVENANTS = [ratio("1ª"), ratio("2ª"), EQUITY]
PICTURE = [debt(15, "FINEM TJLP + 1,72% 6.100 5.900", "6.100", "TJLP_TLP", picture_only=True),
           debt(15, "Dólar US$ + 1,85% 800 700", "800", "USD", currency="USD", picture_only=True)]


def write(root, reader, debts=(), buckets=(), covenants=(), /, **more):
    path = root / "gold" / "readings" / str(COMPANY) / f"{reader}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "reader": reader, "channel": {"A": "text", "B": "image"}[reader], "cd_cvm": COMPANY, "id_doc": ID_DOC, "pages": list(PAGES),
        "debt_lines": list(debts), "maturity_buckets": list(buckets), "covenants": list(covenants), **more}, ensure_ascii=False), encoding="utf-8")
    return path


def checked(root, name, /, *lists, **more):
    return check_reading(write(root, name, *lists, **more), Store(root))


def problems(root, name, /, *lists, **more):
    return checked(root, name, *lists, **more).problems


def compared(root, a, b):
    write(root, "A", *a)
    write(root, "B", *b)
    assert main(["--store", str(root), "compare"]) == 0
    return json.loads((root / "gold" / "readings" / str(COMPANY) / "comparison.json").read_text(encoding="utf-8"))


def kinds(found):
    return [(one["table"], one["kind"], len(one["disagreements"])) for one in found["groups"]]


# The format


def test_a_good_reading_has_no_problem(root):
    found = checked(root, "A", TABLE_X, SCHEDULE + CASH_FLOW, COVENANTS)
    assert found.problems == [] and found.warnings == []
    assert [entry.index for entry in found.entries] == [0, 1, 2, 3, 0, 1, 2, 3, 4, 5, 0, 1, 2]


@pytest.mark.parametrize("change, words", [
    ({"pages": [10, 11]}, "are stored and were not read"),
    ({"pages": [*PAGES, 99]}, "[99] are not stored pages"),
    ({"pages": [*PAGES, 10]}, "a page is there twice"),
    ({"id_doc": 71}, "id_doc: the stored filing is 70"),
    ({"channel": "image"}, "reader A reads the channel text"),
    ({"cd_cvm": 8}, "company 8 is not in the universe"),
    ({"reader": "B", "channel": "image"}, "the path must end with 7/B.json"),
    ({"reader": "C"}, "reader: format"),
    ({"sum": 1}, "sum: format"),
])
def test_the_head_of_the_file(root, change, words):
    assert any(words in problem for problem in problems(root, "A", **change))


@pytest.mark.parametrize("change", [{"page": "10"}, {"indexer": "LIBOR"}, {"total": 5}, {"amounts": [1000]}, {"note": 3}])
def test_an_item_with_a_wrong_field(root, change):
    found = problems(root, "A", [{**ALFA, **change}])
    assert len(found) == 1 and found[0].startswith("debt_lines.0.") and "format" in found[0]


def test_a_missing_field_and_a_file_that_is_no_json(root):
    assert "debt_lines.0.unit: format" in problems(root, "A", [{name: value for name, value in ALFA.items() if name != "unit"}])[0]
    path = write(root, "A")
    path.write_text("{", encoding="utf-8")
    assert "format" in check_reading(path, Store(root)).problems[0]


def test_a_list_that_is_there_twice_is_not_lost_in_silence(root):
    path = write(root, "A", [ALFA])
    path.write_text(path.read_text(encoding="utf-8")[:-1] + ', "debt_lines": []}', encoding="utf-8")
    assert "'debt_lines' is there twice" in check_reading(path, Store(root)).problems[0]


def test_the_example_of_the_documentation_is_good(root):
    text = (STORE_DIR / "gold" / "readings" / "README.md").read_text(encoding="utf-8")
    example = json.loads(text.split("```json\n")[1].split("```")[0])
    assert all(example[name] for name in ("debt_lines", "maturity_buckets", "covenants"))
    assert problems(root, "B", **{**example, "pages": list(PAGES)}) == []


# The check of the items


@pytest.mark.parametrize("item, reason", [
    ({**ALFA, "page": 99}, "page_not_read"),
    ({**ALFA, "page": 11}, "quote_not_on_page"),
    ({**ALFA, "quote": "Banco Alfa 1.000 CDI"}, "quote_not_on_page"),
    ({**ALFA, "quote": "Banco Alfa CDI + 1,50%"}, "amount_not_in_quote"),
    ({**ALFA, "quote": "1.000"}, "quote_too_short"),
    ({**ALFA, "indexer": "IPCA"}, "indexer_mismatch"),
    ({**ALFA, "unit": "million"}, "unit_conflict"),
    ({**ALFA, "unit_as_written": None}, "unit_not_copied"),
    ({**ALFA, "currency": "USD"}, "contract"),
])
def test_a_debt_line_that_the_page_does_not_prove(root, item, reason):
    found = problems(root, "A", [BETA, item])
    assert len(found) == 1 and found[0].startswith("debt_lines[1] (page") and f": {reason}: " in found[0]


@pytest.mark.parametrize("item, reason", [
    ({**SCHEDULE[0], "period_label": "2031", "first_year": "2031", "last_year": "2031"}, "label_not_on_page"),
    ({**SCHEDULE[2], "last_year": "2028"}, "label_years_mismatch"),
    ({**CASH_FLOW[1], "to_months": 36}, "label_months_mismatch"),
    ({**SCHEDULE[0], "amounts": []}, "no_amount"),
])
def test_a_period_that_cannot_be_read(root, item, reason):
    assert [f": {reason}: " in problem for problem in problems(root, "A", [], [item])] == [True]


@pytest.mark.parametrize("change, reason", [
    ({"comparator": "not_stated"}, "comparator_mismatch"), ({"comparator": ">="}, "comparator_mismatch"),
    ({"threshold": "4,00"}, "threshold_not_in_quote")])
def test_a_covenant_that_the_page_does_not_prove(root, change, reason):
    assert [f": {reason}: " in problem for problem in problems(root, "A", [], [], [ratio("1ª", **change)])] == [True]


def test_every_problem_is_listed_and_the_exit_code_is_1(root, capsys):
    path = write(root, "A", [{**ALFA, "page": 99}, BETA, {**GAMA, "indexer": "SELIC"}], [{**SCHEDULE[0], "amounts": ["9.999"]}])
    assert main(["--store", str(root), "check", str(path)]) == 1
    printed = capsys.readouterr().out
    assert printed.count("PROBLEM") == 3 and all(name in printed for name in ("debt_lines[0]", "debt_lines[2]", "maturity_buckets[0]"))
    write(root, "A", TABLE_X)
    assert main(["--store", str(root), "check", str(path)]) == 0


def test_an_amount_with_no_unit_is_a_problem(root):
    path = root / "pages" / f"{COMPANY}.jsonl"
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    for line in lines:
        line["text"] = line["text"].replace("(em milhares de reais)", "(valores)")
        line["text_sha256"] = text_hash(line["text"])
    write_pages(root / "pages", COMPANY, lines)
    unknown = {"unit": "not_stated", "unit_as_written": None}
    assert ": unit_unknown: " in problems(root, "A", [{**ALFA, **unknown}])[0]
    assert problems(root, "A", [{**item, **unknown} for item in TABLE_X]) == []  # the filed debt shows it


def test_a_reader_of_images_is_told_how_to_find_the_line(root, capsys):
    wrong = {**DELTA, "quote": "Agência Delta 500 450 pré-fixado de 6,00%"}
    problem = problems(root, "B", [wrong])[0]
    assert f"find {COMPANY} 10 '500'" in problem and "picture_only" in problem
    assert "find" not in problems(root, "A", [wrong])[0]
    assert main(["--store", str(root), "find", str(COMPANY), "10", "500", "450"]) == 0
    assert capsys.readouterr().out == "de 6,00% 500 450\n"


# Picture items


def test_picture_items_pass_without_the_text_layer(root):
    found = checked(root, "B", PICTURE)
    assert found.problems == [] and [entry.values["amount"] for entry in found.entries] == ["6100000", "800000"]
    assert {entry.record.page for entry in found.entries} == {15}


def test_picture_buckets_with_column_headings_pass(root):
    row = "Financiamentos 1.111 2.222 3.333"
    items = [bucket(15, row, label, amount, years=years, picture_only=True) for label, amount, years in (
        ("2027", "1.111", ("2027", "2027")), ("2028", "2.222", ("2028", "2028")), ("2029 em diante", "3.333", ("2029", None)))]
    found = checked(root, "B", [], items)
    assert found.problems == [] and [entry.values["period"] for entry in found.entries] == ["2027", "2028", "2029-"]


@pytest.mark.parametrize("reader, item, words", [
    ("B", {**ALFA, "picture_only": True}, "the text layer of the page prints these numbers"),
    ("A", PICTURE[0], "reader A reads the text layer"),
    ("B", {**PICTURE[0], "page": 98}, "not a stored page"),
    ("B", {**PICTURE[0], "amounts": ["6.200"]}, "amount_not_in_quote"),
    ("B", {**PICTURE[0], "indexer": "IPCA"}, "indexer_mismatch"),
])
def test_a_wrong_picture_item(root, reader, item, words):
    found = problems(root, reader, [item])
    assert len(found) == 1 and words in found[0]


def test_the_direction_of_a_picture_covenant_comes_from_its_own_quote(root):
    one = ratio("1ª", page=15, picture_only=True, instrument=None, quote="Dívida líquida / EBITDA limite máximo 2,75", threshold="2,75")
    other = {**one, "quote": "Cobertura de juros 1,25", "metric": "other", "metric_as_written": "Cobertura de juros", "threshold": "1,25"}
    found = problems(root, "B", [], [], [one, other])
    assert len(found) == 1 and "covenants[1]" in found[0] and "comparator_not_stated" in found[0]


def test_a_picture_item_on_a_page_of_text_gets_a_warning(root):
    assert any("does not name page 11" in warning for warning in checked(root, "B", [{**PICTURE[0], "page": 11}]).warnings)


# The seam to the warehouse


def test_an_accepted_item_is_the_record_that_the_extractor_gives(root):
    lists = {"debt_lines": TABLE_X, "maturity_buckets": SCHEDULE[::-1] + CASH_FLOW, "covenants": COVENANTS}
    entries = checked(root, "A", *lists.values()).entries
    result = check([Extraction.model_validate(lists)], read_text(COMPANY, root / "pages"), run_id="gold-A", reference_date=date(2025, 12, 31),
                   reader="text", filed_debt=7_000_000)
    assert result.drops == [] and len(entries) == 13
    for table, records in result.records.items():
        ours = [entry.record for entry in entries if entry.table == table]
        assert sorted(record.key() for record in ours) == sorted(record.key() for record in records)
        for record in ours:
            assert CONTRACTS[table].model_validate_json(record.model_dump_json()) == record
    for entry in entries:  # each record is the one of its own item
        assert "".join(entry.record.quote.split()) == "".join(entry.item.quote.split())
    assert entries[0].record.stated_rate == "CDI + 1,50%" and entries[-1].values["threshold"] == "500000000 reais"


def test_a_picture_item_is_a_record_too(root):
    for entry in checked(root, "B", PICTURE).entries:
        assert CONTRACTS["debt_line"].model_validate_json(entry.record.model_dump_json()).page == 15


# The comparison


def test_equal_readings_agree(root):
    lists = TABLE_X, SCHEDULE + CASH_FLOW, COVENANTS
    found = compared(root, lists, lists)
    assert len(found["agreed"]) == 13 and found["disagreements"] == found["groups"] == found["small_differences"] == []


def test_a_field_that_is_not_scored_is_a_small_difference(root):
    found = compared(root, ([ALFA], [], [ratio("1ª")]), ([{**ALFA, "lender": None}], [], [ratio("1ª", test_frequency="annual")]))
    assert found["disagreements"] == [] and len(found["agreed"]) == 2
    assert [(one["field"], one["A"], one["B"]) for one in found["small_differences"]] == [
        ("lender", "Banco Alfa", None), ("test_frequency", "not_stated", "annual")]


def test_an_item_of_1_reader_only(root):
    found = compared(root, (TABLE_X,), ([ALFA, BETA, GAMA],))
    assert kinds(found) == [("debt_line", "only_in_A", 1)]
    only = found["disagreements"][0]
    assert only["page"] == 10 and only["B"] is None and only["A"]["item"]["quote"] == DELTA["quote"]
    assert kinds(compared(root, ([ALFA, BETA, GAMA],), (TABLE_X,))) == [("debt_line", "only_in_B", 1)]


def test_2_lines_that_1_reader_missed_are_2_questions(root):
    assert kinds(compared(root, (TABLE_X,), ([BETA, GAMA],))) == [("debt_line", "only_in_A", 1)] * 2


def test_the_same_line_with_another_amount_is_1_disagreement(root):
    found = compared(root, (TABLE_X,), ([{**ALFA, "amounts": ["900"], "note": "2 colunas"}, *TABLE_X[1:]],))
    assert kinds(found) == [("debt_line", "different_value", 1)]
    one = found["disagreements"][0]
    assert one["fields"] == ["amount"] and one["A"]["values"]["amount"] == "1000000" and one["B"]["values"]["amount"] == "900000"
    assert one["B"]["item"]["note"] == "2 colunas"


def test_the_same_amount_with_another_indexer_is_1_disagreement(root):
    plain = debt(10, "Total 7.000 6.250", "7.000", "OTHER")
    found = compared(root, ([plain],), ([{**plain, "indexer": "CDI"}],))
    assert kinds(found) == [("debt_line", "different_value", 1)] and found["disagreements"][0]["fields"] == ["indexer"]


def test_another_table_for_the_same_debt_is_1_question(root):
    found = compared(root, (TABLE_X,), (TABLE_Y,))
    assert kinds(found) == [("debt_line", "different_table", 3)]
    assert len(found["agreed"]) == 2  # 2 lines are equal in both tables
    group = found["groups"][0]
    assert (group["pages_A"], group["pages_B"]) == ([10], [11]) and {one["kind"] for one in found["disagreements"]} == {"different_table"}


def test_a_total_against_its_parts_is_1_question(root):
    parts = [debt(10, "Banco Alfa CDI + 1,50% 1.000 900", "1.000", "CDI"), BETA, GAMA, DELTA]
    total = debt(10, "Total 7.000 6.250", "7.000", "OTHER")
    assert kinds(compared(root, (parts,), ([total],))) == [("debt_line", "different_table", 5)]


def test_a_schedule_of_1_reader_only_is_1_question(root):
    found = compared(root, ([], SCHEDULE + CASH_FLOW), ([], SCHEDULE))
    assert kinds(found) == [("maturity_bucket", "only_in_A", 3)] and found["groups"][0]["amount_A_brl"] == "8500000"


def test_the_same_schedule_with_another_basis_is_1_question(root):
    found = compared(root, ([], CASH_FLOW), ([], [{**item, "amount_basis": "not_stated"} for item in CASH_FLOW]))
    assert kinds(found) == [("maturity_bucket", "other_basis", 3)]
    assert all(one["fields"] == ["amount_basis"] for one in found["disagreements"])


def test_the_same_period_with_another_amount(root):
    path = root / "pages" / f"{COMPANY}.jsonl"
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    lines[2]["text"] = lines[2]["text"].replace("2027 2.300", "2027 2.300 2.400")
    lines[2]["text_sha256"] = text_hash(lines[2]["text"])
    write_pages(root / "pages", COMPANY, lines)
    other = [{**item, "quote": item["quote"].replace("2.300", "2.300 2.400")} for item in SCHEDULE]
    found = compared(root, ([], other), ([], [other[0], {**other[1], "amounts": ["2.400"]}, other[2]]))
    assert kinds(found) == [("maturity_bucket", "different_value", 1)] and found["disagreements"][0]["fields"] == ["amount"]


def test_the_same_covenant_with_several_instruments_is_1_question(root):
    found = compared(root, ([], [], COVENANTS), ([], [], [EQUITY]))
    assert kinds(found) == [("covenant", "only_in_A", 2)] and len(found["agreed"]) == 1


def test_a_covenant_with_another_comparator(root):
    found = compared(root, ([], [], COVENANTS), ([], [], [ratio("1ª", comparator="<"), ratio("2ª", comparator="<"), EQUITY]))
    assert kinds(found) == [("covenant", "different_value", 2)] and found["disagreements"][0]["fields"] == ["comparator"]


def test_what_only_a_picture_prints_is_1_question(root, capsys):
    found = compared(root, ([ALFA],), ([ALFA, *PICTURE],))
    assert kinds(found) == [("debt_line", "picture_only", 2)]
    assert main(["--store", str(root), "report"]) == 0
    printed = capsys.readouterr().out
    assert "agreement 100%" in printed and "Questions for the owner: 1" in printed


# Ids and determinism


def test_the_result_does_not_depend_on_the_order_of_the_items(root):
    a, b = (TABLE_X, SCHEDULE + CASH_FLOW, COVENANTS), (TABLE_Y + PICTURE, CASH_FLOW, [ratio("1ª", comparator="<"), EQUITY])

    def shape(found):
        groups = sorted((group["id"], group["kind"], group["question"], sorted(group["disagreements"])) for group in found["groups"])
        return groups, sorted(one["id"] for one in found["agreed"]), sorted(one["id"] for one in found["disagreements"])

    first = compared(root, a, b)
    path = root / "gold" / "readings" / "disagreements.json"
    before = path.read_bytes()
    assert compared(root, a, b) == first and path.read_bytes() == before
    for seed in range(5):
        mixed = [[random.Random(seed).sample(items, len(items)) for items in lists] for lists in (a, b)]
        assert shape(compared(root, *mixed)) == shape(first)


def test_a_note_keeps_the_ids_and_a_new_amount_does_not(root):
    first = compared(root, (TABLE_X,), ([ALFA, BETA, GAMA],))
    noted = compared(root, ([{**item, "note": "uma dúvida", "instrument": None} for item in TABLE_X],), ([ALFA, BETA, GAMA],))
    changed = compared(root, ([ALFA, BETA, GAMA, {**DELTA, "amounts": ["450"]}],), ([ALFA, BETA, GAMA],))
    assert noted["groups"][0]["id"] == first["groups"][0]["id"] != changed["groups"][0]["id"]


def test_every_item_is_there_once_and_every_disagreement_in_1_group(root):
    found = compared(root, (TABLE_X, SCHEDULE + CASH_FLOW, COVENANTS), (TABLE_Y + PICTURE, CASH_FLOW, [EQUITY]))
    for reader, size in (("A", 13), ("B", 9)):
        places = [(one["table"], one[reader]["index"]) for one in found["agreed"] + found["disagreements"] if one[reader]]
        assert len(places) == len(set(places)) == size
    grouped = [name for group in found["groups"] for name in group["disagreements"]]
    assert sorted(grouped) == sorted(one["id"] for one in found["disagreements"]) and len(set(grouped)) == len(grouped)


# The commands


def test_compare_refuses_a_bad_or_a_missing_reading(root, capsys):
    write(root, "A", TABLE_X)
    assert main(["--store", str(root), "compare", str(COMPANY)]) == 1
    assert "no B.json" in capsys.readouterr().err
    write(root, "B", [{**ALFA, "page": 99}])
    assert main(["--store", str(root), "compare"]) == 1
    assert "B.json has 1 problems" in capsys.readouterr().err
    assert not (root / "gold" / "readings" / str(COMPANY) / "comparison.json").exists()


def test_an_old_comparison_does_not_reach_the_owner(root):
    compared(root, (TABLE_X,), ([ALFA, BETA, GAMA],))
    write(root, "B", [{**ALFA, "page": 99}])
    assert main(["--store", str(root), "compare"]) == 1
    everything = json.loads((root / "gold" / "readings" / "disagreements.json").read_text(encoding="utf-8"))
    assert everything == {"companies": [], "groups": [], "disagreements": []}


def test_pages_gives_the_text_or_the_images(root, capsys):
    assert main(["--store", str(root), "pages", str(COMPANY), "--channel", "text"]) == 0
    text = capsys.readouterr().out
    assert text.startswith("=== page 10 ===\n") and "Banco Gama" in text and text.count("=== page") == len(PAGES)
    assert main(["--store", str(root), "pages", str(COMPANY), "--channel", "image"]) == 1
    assert capsys.readouterr().out == ""
    for page in PAGES:
        path = image_path(COMPANY, str(ID_DOC), page)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"png")
    assert main(["--store", str(root), "pages", str(COMPANY), "--channel", "image"]) == 0
    printed = capsys.readouterr().out.splitlines()
    assert len(printed) == len(PAGES) and printed[0] == f"page 10: {image_path(COMPANY, str(ID_DOC), 10)}"


def test_find_prints_only_the_lines_with_the_numbers(root, capsys):
    assert find_lines(PAGES[10], ["1.000"]) == (["Banco Alfa CDI + 1,50% 1.000 900"], [])
    assert find_lines("Banco\nAlfa\n1.000\n900\nBanco Beta 5", ["1.000", "900"]) == (["Alfa\n1.000\n900"], [])
    assert find_lines(PAGES[10], ["1.000", "3.500"])[0] == ["Banco Alfa CDI + 1,50% 1.000 900\nBanco Beta IPCA + 5,00% 2.000 1.800\nBanco Gama CDI + 2,00% 3.500 3.100"]
    assert main(["--store", str(root), "find", str(COMPANY), "15", "6.100"]) == 1
    printed = capsys.readouterr()
    assert printed.out == "" and "not in the text layer of page 15: 6.100" in printed.err
    assert main(["--store", str(root), "find", str(COMPANY), "99", "6.100"]) == 1


def test_report_warns_of_a_doubled_table(root, capsys):
    both = TABLE_X + TABLE_Y
    compared(root, (both,), (TABLE_X,))
    capsys.readouterr()
    assert main(["--store", str(root), "report"]) == 0
    printed = capsys.readouterr().out
    assert "A debt lines 14 million = 200% of the filed 7 million  LOOK" in printed
    assert "B debt lines 7 million = 100% of the filed 7 million\n" in printed
    assert "agreement 57%" in printed


def test_the_fields_of_the_items_are_those_of_the_extractor():
    for ours, table in ((readings.ReadDebtLine, "debt_lines"), (readings.ReadBucket, "maturity_buckets"), (readings.ReadCovenant, "covenants")):
        theirs = Extraction.model_fields[table].annotation.__args__[0]
        assert set(ours.model_fields) - set(theirs.model_fields) == {"note", "picture_only"}
