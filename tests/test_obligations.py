"""The reading of the obligations outside the loan note: strict schema, prompt pin, check and comparison.

The quotes are lines and sentences of real pages in store/obligations/pages/.
"""
import dataclasses
import hashlib
import json
from datetime import date
from decimal import Decimal

import pytest
from openai.lib._parsing._completions import type_to_response_format_param

from src.extraction.validate import normalize
from src.extraction_v2.readers import Page
from src.obligations import gold
from src.obligations.check import check
from src.obligations.schemas import INSTRUCTIONS, PROMPT_VERSION, QUESTIONS, Obligations

# When this test fails, you changed what the model reads: set a new PROMPT_VERSION and add its hash here. Never
# change the hash of a version that a run used.
PINNED = {
    "obligations-v1": "0850abf489d50c5488de7fe89228198da6794e60de25ca5d35e77b8c319c6635",
    "obligations-v2": "9cf91af8ff8bf9cd9b20418d6c37b351b8b1642625724025838474b1da9b6ad1",
    "obligations-v3": "b30bb391364a1324c58503d4d3292095cdbf808cc61958f0cc7e7849ed903c0f",
    "obligations-v4": "752c2a4d9bbb2a0fdfc5bfce0c6d2b8c46f49308ad31773dbf0ee8cc1a2159d3",
}
KLABIN, KLABIN_QUARTER = 154693, 152627
SOLD = "realizadas operações de desconto de recebíveis com clientes específicos no montante de R$ 7.766.203 na controladora de R$ 12.157.012 no consolidado"


def pages(id_doc: int) -> list[Page]:
    return gold.read_pages(gold.filings()[id_doc], gold.STORE / "pages")


def item(**changes) -> dict:
    return {
        "page": 24, "quote": SOLD, "source": "text", "kind": "receivables_sold", "name_as_written": "desconto de recebíveis",
        "counterparty": None, "measure": "period_total", "amounts": ["12.157.012"], "unit": "thousand",
        "unit_as_written": "Em milhares de reais", "recorded": "off_balance",
    } | changes


def term(**changes) -> dict:
    return item(page=23, quote="corresponde a aproximadamente 90 dias (85 dias em 31 de dezembro de 2024)", amounts=["90"],
                name_as_written="prazo médio de recebimento", measure="term_days", unit=None, unit_as_written=None,
                recorded="not_stated") | changes


def reading(items: list[dict], **answers: dict) -> Obligations:
    found = {one["kind"] for one in items if one["measure"] != "term_days"}
    return Obligations.model_validate({"items": items, "lease_maturities": [], "answers": [
        answers.get(kind) or {"kind": kind, "answer": "found" if kind in found else "not_found", "page": None, "quote": None}
        for kind in QUESTIONS]})


def checked(items: list[dict], **answers: dict):
    return check(reading(items, **answers), pages(KLABIN), reference_date=date(2025, 12, 31))


def test_the_schema_is_strict():
    schema = type_to_response_format_param(Obligations)["json_schema"]["schema"]
    for node in [schema, *schema["$defs"].values()]:
        if node.get("type") == "object":
            assert node["additionalProperties"] is False and set(node["required"]) == set(node["properties"])


def test_a_change_of_what_the_model_reads_needs_a_new_version():
    text = INSTRUCTIONS + json.dumps(type_to_response_format_param(Obligations), sort_keys=True, ensure_ascii=False)
    assert PINNED.get(PROMPT_VERSION) == hashlib.sha256(text.encode()).hexdigest()


def test_every_kind_is_explained():
    for kind in (*QUESTIONS, "other"):
        assert f"{kind}: " in INSTRUCTIONS


def test_an_amount_in_a_sentence_and_a_term_in_days_are_proven():
    result = checked([item(), term()])
    assert result.problems == []
    assert [one.key for one in result.obligations] == [
        ("receivables_sold", "period_total", Decimal(12_157_012_000)), ("receivables_sold", "term_days", Decimal(90))]


@pytest.mark.parametrize("wrong, reason", [
    (item(amounts=["12.157.013"]), "amount_not_in_quote"),
    (item(page=23), "quote_not_on_page"),
    (item(unit="million", unit_as_written="em milhões de reais"), "unit"),
    (item(name_as_written="forfait"), "name_as_written"),
    (term(amounts=["2024"]), "amount_not_in_quote"),
    (term(kind="supplier_finance"), "contract"),
])
def test_an_item_that_the_page_does_not_prove_is_refused(wrong, reason):
    result = checked([wrong])
    assert result.obligations == [] and reason in result.problems[0]


def test_a_liability_in_parentheses_and_an_open_year_are_read():
    cosan = reading([item(page=31, quote="Contraprestação a pagar — — (195.057)", source="table", kind="acquisition_payable",
                          name_as_written="Contraprestação a pagar", measure="balance", amounts=["(195.057)"],
                          unit_as_written="Em milhares de reais", recorded="other_liability")])
    result = check(cosan, pages(155203), reference_date=date(2025, 12, 31))
    assert (result.problems, [one.value for one in result.obligations]) == ([], [Decimal(195_057_000)])

    bucket = {"page": 55, "quote": "2031+ 2.001 1.279 759 787", "period_label": "2031+", "period_basis": "calendar",
              "first_year": "2031", "starts_after_first_year": False, "last_year": None, "from_months": None, "to_months": None,
              "amount_basis": "undiscounted", "includes_leases": True, "amounts": ["2.001"], "printed_as_outflow": False,
              "unit": "million", "unit_as_written": "milhões de Reais"}
    braskem = Obligations.model_validate(reading([]).model_dump() | {"lease_maturities": [bucket]})
    result = check(braskem, pages(155756), reference_date=date(2025, 12, 31))
    assert result.problems == []
    assert [(one.first_year, one.last_year, one.amount_brl) for one in result.lease_maturities] == [(2031, None, 2_001_000_000)]


@pytest.mark.parametrize("quote", ["Em 31 de dezembro de 2025 1.676.138 1.737.531", "Total no passivo 1.676.138 1.737.531"])
def test_the_closing_balance_of_a_table_of_movements_is_not_of_the_prior_year(quote):
    lease = item(page=51, quote=quote, source="table", kind="lease", name_as_written="Passivos de arrendamentos", measure="balance",
                 amounts=["R$ 1.737.531"], recorded="other_liability")
    result = checked([lease])
    assert (result.problems, [one.value for one in result.obligations]) == ([], [Decimal(1_737_531_000)])


@pytest.mark.parametrize("changes, reason", [
    ({"quote": "Em 31 de dezembro de 2024 1.560.315 1.858.203", "amounts": ["1.858.203"]}, "prior_year_table"),
    ({"name_as_written": "Passivo de aluguel"}, "quote_not_on_page"),
])
def test_the_opening_balance_and_another_name_are_still_refused(changes, reason):
    lease = item(page=51, quote="Total no passivo 1.676.138 1.737.531", source="table", kind="lease",
                 name_as_written="Passivo de arrendamento", measure="balance", amounts=["1.737.531"]) | changes
    assert any(reason in problem for problem in checked([lease]).problems)


@pytest.mark.parametrize("name", ["obligations", "obligations_new"])
def test_a_fact_that_the_readers_left_out_is_on_its_page(name):
    store = gold.STORE.parent / name
    decisions = json.loads((store / "decisions.json").read_text(encoding="utf-8"))
    added = [(int(id_doc), one) for id_doc, several in decisions.items() for one in several if one.get("take") == "add"]
    assert added
    for id_doc, one in added:
        page = next(page for page in gold.read_pages(gold.filings(store)[id_doc], store / "pages") if page.page == one["page"])
        assert normalize(one["quote"]) in normalize(page.text_layer), one


def test_each_question_has_1_answer_that_agrees_with_the_items():
    lie = {"kind": "lease", "answer": "found", "page": None, "quote": None}
    assert any("a proven item is missing" in problem for problem in checked([item()], lease=lie).problems)
    unproven = {"kind": "lease", "answer": "stated_none", "page": 24, "quote": "A Companhia não possui arrendamentos"}
    assert any("not on page 24" in problem for problem in checked([item()], lease=unproven).problems)
    one = reading([item()])
    one.answers.pop()
    assert any("0 answers" in problem for problem in check(one, pages(KLABIN), reference_date=date(2025, 12, 31)).problems)


def test_a_term_alone_does_not_answer_the_question():
    assert checked([term()]).problems == []


def test_the_comparison_leaves_every_difference_to_the_owner():
    def one(reader, items):
        given = reading(items)
        return (gold.Reading(reader=reader, id_doc=KLABIN, notes=[], **{name: getattr(given, name) for name in Obligations.model_fields}),
                check(given, pages(KLABIN), reference_date=date(2025, 12, 31)))

    found = gold.compare(one("A", [item(), term()]), one("B", [item(recorded="not_stated")]))
    assert [fact["value"] for fact in found["agreed"]] == ["12157012000"]
    assert found["agreed"][0]["differs"] == {"recorded": ["off_balance", "not_stated"]}
    assert [fact["fact"] for fact in found["questions"]["only_in_A"]] == [["receivables_sold", "term_days", "90"]]
    assert found["questions"]["only_in_B"] == [] and found["questions"]["answers"] == {}


def test_a_decision_settles_a_question_and_an_unknown_one_is_reported():
    def fact(value):
        return {"fact": ["supplier_finance", "balance", value], "value": value}

    def found():
        return {"answers": {"supplier_finance": None}, "agreed": [], "questions": {
            "answers": {"supplier_finance": [{"answer": "found"}, {"answer": "not_found"}]},
            "only_in_A": [fact("1"), fact("2")], "only_in_B": []}}

    def decision(value, take, **more):
        return {"fact": ["supplier_finance", "balance", value], "take": take, "by": "owner", "reason": "a test", **more}

    both = found()
    assert gold.settle(both, [decision("1", "keep"), decision("2", "accept_instead", instead_of=[fact("1")["fact"]])]) == []
    assert both["answers"] == {"supplier_finance": "found"} and not any(both["questions"].values())
    none = found()
    assert gold.settle(none, [decision("1", "leave_out"), decision("2", "leave_out")]) == []
    assert none["answers"] == {"supplier_finance": "not_found"}
    half = found()
    assert gold.settle(half, [decision("1", "keep"), decision("3", "keep")]) == ["['supplier_finance', 'balance', '3']"]
    assert half["questions"]["answers"] and [one["value"] for one in half["questions"]["only_in_A"]] == ["2"]
    with pytest.raises(ValueError):
        gold.settle(found(), [decision("1", "drop")])


def test_the_committed_key_follows_from_the_readings(tmp_path):
    for name in ("filings.csv", "decisions.json", "pages", "readings"):
        (tmp_path / name).symlink_to(gold.STORE / name)
    assert gold.compare_files(tmp_path) == []
    for path in [*(gold.STORE / "settled").glob("*.json"), gold.STORE / "disagreements.json"]:
        assert (tmp_path / path.relative_to(gold.STORE)).read_bytes() == path.read_bytes(), path.name
    assert len(list((gold.STORE / "settled").glob("*.json"))) == len(gold.filings())


def test_the_stored_pages_are_whole():
    for filing in gold.filings().values():
        stored = gold.read_pages(filing, gold.STORE / "pages")
        assert stored and max(page.page for page in stored) <= filing.last_page - filing.first_page + 1


# The pages of the 30 new companies: what the check refused by mistake, and wrong amounts that it let pass.
NEW = gold.STORE.parent / "obligations_new"


def new(id_doc: int, items=(), leases=(), store=NEW):
    filing = gold.filings(store)[id_doc]
    given = reading([item(**dict(source="table", measure="balance", recorded="other_liability") | one) for one in items])
    given = Obligations.model_validate(given.model_dump() | {"lease_maturities": [{
        "unit": "thousand", "unit_as_written": "Em milhares de reais", "period_basis": "relative", "from_months": None,
        "to_months": None, "first_year": None, "last_year": None, "starts_after_first_year": False,
        "amount_basis": "undiscounted", "includes_leases": True, "printed_as_outflow": False} | one for one in leases]})
    found = check(given, gold.read_pages(filing, store / "pages"), reference_date=filing.reference_date)
    return [one.value for one in found.obligations] + [one.amount_brl for one in found.lease_maturities], \
        [problem for problem in found.problems if not problem.startswith("answer ")]


@pytest.mark.parametrize("id_doc, one, value", [
    # the page also prints the result per share "(em reais)"
    (155691, dict(page=36, quote="Seguro garantia 85.574 103.086 85.574 103.086", kind="bank_guarantee",
                  name_as_written="Seguro garantia", amounts=["85.574"]), 85_574_000),
    # another page prints "R$ 7.000.000,00 (sete milhões de reais)"
    (155819, dict(page=19, quote="Leasing 486 1.486", kind="lease", name_as_written="Leasing", amounts=["486"]), 486_000),
    # a date of 2024 stands in the text above a table of 2025
    (154722, dict(page=25, quote="Arrendamentos - 689 689", kind="lease", name_as_written="Arrendamentos", amounts=["689"],
                  unit_as_written="Em milhares de Reais"), 689_000),
    # a sentence below a table of 2024
    (155072, dict(page=10, quote="parcela de R$ 950, registrada em “Outras Obrigações”, a ser paga em 2027", kind="acquisition_payable",
                  name_as_written="parcela", amounts=["950"], unit_as_written="Em milhares de reais"), 950_000),
    # 2 pages declare a unit, and the 1st one is that of the filing
    (155466, dict(page=19, quote="R$ 1.166.450 (R$ 1.063.970 em 31 de dezembro de 2024) no consolidado", kind="receivables_sold",
                  name_as_written="consolidado", amounts=["1.166.450"]), 1_166_450_000),
])
def test_a_right_amount_is_no_longer_refused(id_doc, one, value):
    assert new(id_doc, [one]) == ([value], [])


@pytest.mark.parametrize("id_doc, one, value", [
    (147180, dict(page=39, quote="fev/27 68.333 6.076 14.418 88.827", period_label="fev/27", from_months=12, to_months=24,
                  amounts=["88.827"], amount_basis="carrying"), 88_827_000),
    (147180, dict(page=39, quote="Após Fevereiro/30 86.926 - - 86.926", period_label="Após Fevereiro/30", from_months=60,
                  amounts=["86.926"], amount_basis="carrying"), 86_926_000),
    (159790, dict(page=54, quote="Arrendamento mercantil 38.626 189.852 - 228.478", period_label="Entre 1 e", from_months=12,
                  to_months=24, amounts=["189.852"], amount_basis="carrying"), 189_852_000),
    (154722, dict(page=53, quote="Mais de um ano e menos de cinco anos 161.727 51.651 188.863 60.602", from_months=12, to_months=60,
                  period_label="Mais de um ano e menos de cinco anos", amounts=["188.863"],
                  unit_as_written="Em milhares de Reais"), 188_863_000),
    (154922, dict(page=46, quote="De 1 a 12 meses 5.131 2.978 25.730 26.861", period_label="De 1 a 12 meses", from_months=0,
                  to_months=12, amounts=["25.730"], amount_basis="carrying"), 25_730_000),
])
def test_a_right_period_is_no_longer_refused(id_doc, one, value):
    assert new(id_doc, leases=[one]) == ([value], [])


@pytest.mark.parametrize("id_doc, one, reason", [
    # the page prints "Em milhões de Reais" by mistake
    (155466, dict(page=31, quote="Consolidado 51.258 25.036 6.607 2.514 191 85.607", period_label="2026", period_basis="calendar",
                  first_year="2026", last_year="2026", amounts=["51.258"], unit="million", unit_as_written="Em milhões de Reais"), "unit_conflict"),
    # the columns are 2025 2024 2025 2024
    (154722, dict(page=52, quote="2026 - 40.340 - 46.069", period_label="2026", period_basis="calendar", first_year="2026",
                  last_year="2026", amounts=["46.069"], amount_basis="carrying", unit_as_written="Em milhares de Reais"), "amount_not_in_quote"),
    # another column of a heading that breaks over 2 lines, and other months than the label
    (159790, dict(page=54, quote="Arrendamento mercantil 38.626 189.852 - 228.478", period_label="Entre 1 e", from_months=12,
                  to_months=24, amounts=["38.626"]), "amount_not_in_quote"),
    (147180, dict(page=39, quote="fev/27 68.333 6.076 14.418 88.827", period_label="fev/27", from_months=0, to_months=12,
                  amounts=["88.827"]), "label_months_mismatch"),
])
def test_a_wrong_maturity_is_refused(id_doc, one, reason):
    values, problems = new(id_doc, leases=[one])
    assert values == [] and len(problems) == 1 and reason in problems[0]


def test_the_amount_of_the_prior_year_in_a_sentence_is_refused():
    one = dict(page=59, kind="share_repurchase", name_as_written="opção de venda", unit_as_written="Em milhares de Reais")
    quote = "exercício findo em 31 de dezembro de 2025, o montante é de R$651.384 (R$444.771 em 31"
    assert new(154722, [one | dict(quote=quote, amounts=["651.384"])]) == ([651_384_000], [])
    assert new(154722, [one | dict(quote=quote, amounts=["444.771"])])[0] == [], "the amount of 2024"


@pytest.mark.parametrize("quote, label, amount, months", [
    ("Arrendamentos a pagar 45.629 43.211 97.999 151.272 338.111 260.514", "menos de 1 ano", "45.629", (0, 12)),  # 2024
    ("Parcerias agrícolas a pagar 113.597 105.897 278.314 161.428 659.236 461.094", "acima de 5 anos", "161.428", (60, None)),  # 2024
])
def test_a_table_with_its_title_below_does_not_give_the_prior_year(quote, label, amount, months):
    """The text layer of this page prints "Consolidado 2025" below the table of 2025, so above the table of 2024."""
    values, problems = new(149619, leases=[dict(page=20, quote=quote, period_label=label, from_months=months[0], to_months=months[1],
                                                amounts=[amount])])
    assert values == [] and len(problems) == 1 and "prior_year_table" in problems[0]


# The pages of the 30 companies of the 2nd test: what the check refused by mistake, and wrong amounts that it let pass.
NEW_2 = gold.STORE.parent / "obligations_new_2"
CARAMURU = "Passivo de arrendamento 60.629 - 4.044 5.774 9.818 23.580 20.762 6.469 50.811"
CARAMURU_UNIT = "milhares de reais"


def lease(page, quote, label, amount, months, basis="undiscounted", **more):
    return dict(page=page, quote=quote, period_label=label, amounts=[amount], from_months=months[0], to_months=months[1], amount_basis=basis) | more


def year(page, quote, label, amount, years, basis):
    return lease(page, quote, label, amount, (None, None), basis, period_basis="calendar", first_year=years[0], last_year=years[1])


def test_a_price_with_cents_is_in_reais_and_not_in_thousands():
    one = dict(page=6, kind="share_repurchase", name_as_written="Opção de Venda", amounts=["1,00"], recorded="off_balance",
               quote="a) Opção de Venda: a KMP poderá vender à Randoncorp a totalidade de suas ações pelo valor de R$ 1,00")
    assert new(155317, [one | dict(unit="reais", unit_as_written="R$")], store=NEW_2) == ([1], [])
    values, problems = new(155317, [one], store=NEW_2)
    assert values == [] and "unit_conflict" in problems[0]


@pytest.mark.parametrize("id_doc, one, value", [
    (155564, lease(86, CARAMURU, "Menos de \n90 dias", "4.044", (0, 3), "carrying", unit_as_written=CARAMURU_UNIT), 4_044_000),
    (155564, lease(86, CARAMURU, "Mais de \n90 dias", "5.774", (3, 12), "carrying", unit_as_written=CARAMURU_UNIT), 5_774_000),
    (155509, lease(37, ">5 anos 247.319 85.755 161.564", ">5 anos", "247.319", (60, None)), 247_319_000),
    (155071, lease(61, "Passivo de arrendamento 42.885 15.467 44.496 8.346 68.309 423.234 85.729 480.913 420.286 986.928", "1 a 5",
                   "480.913", (12, 60), unit_as_written="em R$ mil"), 480_913_000),
    (155071, lease(61, "Passivo de arrendamento 42.885 15.467 44.496 8.346 68.309 423.234 85.729 480.913 420.286 986.928", "> de 5 anos",
                   "420.286", (60, None), unit_as_written="em R$ mil"), 420_286_000),
    (155850, year(32, "2026 1.153 1.280", "2026", "1.280", ("2026", "2026"), "carrying"), 1_280_000),
    (155850, year(32, "2028 em diante 730 879", "2028 em diante", "879", ("2028", None), "carrying"), 879_000),
])
def test_a_right_period_of_the_2nd_test_is_no_longer_refused(id_doc, one, value):
    assert new(id_doc, leases=[one], store=NEW_2) == ([value], [])


@pytest.mark.parametrize("id_doc, one, reason", [
    (155564, lease(86, CARAMURU, "Mais de \n90 dias", "5.774", (3, 24), "carrying", unit_as_written=CARAMURU_UNIT), "label_months_mismatch"),
    (155564, lease(86, CARAMURU, "Menos de \n90 dias", "4.044", (0, 12), "carrying", unit_as_written=CARAMURU_UNIT), "label_months_mismatch"),
    (155509, lease(37, ">5 anos 247.319 85.755 161.564", ">5 anos", "247.319", (48, 60)), "label_months_mismatch"),
    # the same page, in the table of movements of 2024
    (155850, lease(32, "Circulante 489 (648) 154 19 533 547", "Circulante", "547", (0, 12), "carrying"), "prior_year_table"),
])
def test_a_wrong_period_of_the_2nd_test_is_refused(id_doc, one, reason):
    values, problems = new(id_doc, leases=[one], store=NEW_2)
    assert values == [] and len(problems) == 1 and reason in problems[0]


def test_a_line_can_give_the_carrying_and_the_undiscounted_amount_of_1_period():
    quote = "2026 29.147 207.061 44.163 277.938"
    both = [year(46, quote, "2026", "207.061", ("2026", "2026"), "carrying"), year(46, quote, "2026", "277.938", ("2026", "2026"), "undiscounted")]
    values, problems = new(155271, leases=both, store=NEW_2)
    assert sorted(values) == [207_061_000, 277_938_000] and problems == []
    swapped = [both[0] | dict(amount_basis="undiscounted"), both[1] | dict(amount_basis="carrying")]
    same = [both[0], both[0] | dict(amount_basis="undiscounted")]
    for wrong in (swapped, same):
        values, problems = new(155271, leases=wrong, store=NEW_2)
        assert values == [] and len(problems) == 2 and all("period_given_twice" in one for one in problems)


def test_the_word_days_can_stand_only_after_the_number_of_the_parent_company():
    quote = "O prazo médio de recebimento das contas a receber de clientes é de 37 dias na controladora\ne 47 no consolidado em 31 de dezembro de 2025"
    one = dict(page=10, quote=quote, kind="receivables_sold", name_as_written="contas a receber de clientes", measure="term_days", unit=None,
               unit_as_written=None, recorded="not_stated")
    assert new(155314, [one | dict(amounts=["47"])], store=NEW_2) == ([47], [])
    assert new(155314, [one | dict(amounts=["31"])], store=NEW_2)[0] == []


def test_a_table_with_and_without_future_inflation_is_no_discounted_and_undiscounted_pair():
    quote = "2026 21.606 886 22.492"
    both = [year(18, quote, "2026", "21.606", ("2026", "2026"), "carrying"), year(18, quote, "2026", "22.492", ("2026", "2026"), "undiscounted")]
    values, problems = new(155691, leases=both)
    assert values == [] and len(problems) == 2 and all("inflation" in one for one in problems)


def test_an_alarm_moves_an_agreed_fact_to_review():
    from src.obligations.facts import alarms

    def row(kind, value, measure="balance", period=""):
        return {"status": "agreed", "reason": "", "kind": kind, "measure": measure, "period": period, "value": value}

    rows = [row("lease", "100"), row("bank_guarantee", "5000"), row("supplier_finance", "7"), row("receivables_sold", "7"),
            row("lease_maturity", "60", "carrying", "relative 0 12"), row("lease_maturity", "41", "carrying", "relative 12 24")]
    alarms(rows, Decimal(1000), date(2025, 12, 31))
    assert [one["status"] for one in rows] == ["agreed", "to_review", "to_review", "to_review", "agreed", "agreed"]
    rows = [row("lease", "100"), row("lease_maturity", "60", "carrying", "relative 0 12")]
    alarms(rows, Decimal(1000), date(2025, 12, 31))
    assert rows[1]["reason"] == "the periods do not add up to a lease balance" and rows[1]["value"] == "60"


def test_a_schedule_with_a_past_year_waits_for_a_review():
    from src.obligations.facts import alarms

    def row(status, value, page, reason=""):
        return {"status": status, "reason": reason, "kind": "lease_maturity", "measure": "undiscounted",
                "period": "calendar 2026 2026", "value": value, "page": page}

    rows = [row("refused", "", 59, "period_before_reference: 2025 is not after 2025-12-31"), row("agreed", "90", 59), row("agreed", "110", 29)]
    alarms(rows, Decimal(1000), date(2025, 12, 31))
    assert [one["status"] for one in rows] == ["refused", "to_review", "agreed"]


def test_a_period_after_a_hole_in_its_schedule_waits_for_a_review():
    from src.obligations.facts import alarms

    def row(period, value, page=49):
        return {"status": "agreed", "reason": "", "kind": "lease_maturity", "measure": "undiscounted", "period": period, "value": value,
                "page": page}

    hole = [row("calendar 2027 2027", "86"), row("calendar 2028 2028", "80"), row("calendar 2030 None", "32")]
    whole = [row("relative 0 12", "11", 15), row("relative 12 24", "12", 15), row("relative 24 None", "13", 15)]
    fiscal = [row("calendar 2026 2027", "21", 2), row("calendar 2027 2028", "22", 2), row("calendar 2028 None", "23", 2)]
    other = [row("relative 12 24", "31", 16), row("relative 24 None", "32", 16), row("relative 36 None", "32", 16)]
    alarms(other, Decimal(1000), date(2025, 12, 31))
    assert [one["status"] for one in other] == ["agreed", "agreed", "to_review"]
    for schedule in (hole, whole, fiscal):
        alarms(schedule, Decimal(1000), date(2025, 12, 31))
    assert [one["status"] for one in hole + whole + fiscal] == ["agreed", "agreed", "to_review"] + ["agreed"] * 6
    assert hole[2]["value"] == "32"


def test_2_schedules_that_do_not_agree_wait_for_a_review():
    from src.obligations.facts import alarms

    def statuses(*pages, reference=date(2025, 12, 31), measure="undiscounted", balances=()):
        def row(kind, measure, period, value, page):
            return {"status": "agreed", "reason": "", "kind": kind, "measure": measure, "period": period, "value": str(value), "page": page}

        rows = [row("lease_maturity", measure, period, value, page) for page, periods in enumerate(pages) for period, value in periods]
        alarms(rows + [row("lease", "balance", "", value, 9) for value in balances], Decimal(10 ** 9), reference)
        assert all(one["reason"] == "2 schedules of this filing do not agree" for one in rows if one["status"] == "to_review")
        return [one["status"] == "to_review" for one in rows]

    # Turbi, pages 14 and 22; then 2 schedules that agree but divide the time in 2 ways (Ultrapar, pages 33 and 72)
    assert statuses([("calendar 2026 2026", 5230), ("calendar 2027 2027", 5230)], [("calendar 2026 2026", 5916), ("calendar 2027 2027", 5916)]) == [True] * 4
    parts = [("relative 0 12", 483696), ("relative 12 24", 339415), ("relative 24 36", 265036)]
    assert statuses(parts, [("relative 12 36", 604451)]) == [False] * 4
    # Vamos, pages 31 and 47: the periods before the first difference stay, those after it wait
    months = [("relative 0 12", 20684), ("relative 12 24", 27012), ("relative 24 96", 43857)]
    years = [("calendar 2026 2026", 20684), ("calendar 2027 2027", 16764), ("calendar 2028 2028", 10248), ("calendar 2029 None", 43858)]
    assert statuses(months, years) == [False, True, True] + [False, True, True, True]
    # a year of a company that does not end its year in December is not the same as 12 months
    assert statuses(months, years, reference=date(2025, 6, 30)) == [False] * 7
    # Zamp, pages 42 and 21: the last period says 5 years, but the other schedule has an amount after them
    short = [("relative 0 3", 77236), ("relative 3 12", 231709), ("relative 12 60", 942857)]
    late = [("relative 0 12", 308945), ("relative 12 36", 567343), ("relative 36 60", 186472), ("relative 60 None", 189042)]
    assert statuses(short, late) == [False, False, True] + [False, True, True, True]
    assert statuses(short, [late[0], ("relative 60 120", 189042)])[:4] == [False, False, True, False]
    # a lone current part and the later years are 1 schedule; 2 leases with their own balances are 2 (JSL, pages 55 and 57)
    assert statuses([("relative 0 12", 98516)], [("calendar 2027 None", 355309)]) == [False] * 2
    assert statuses([("calendar 2026 None", 21275)], [("calendar 2026 None", 807427)], measure="carrying", balances=(21275, 807427)) == [False] * 2
    # Fleury, page 34: 1 schedule gives 2 amounts for 2026
    assert statuses([("calendar 2026 2026", 318732), ("calendar 2026 2026", 428740), ("calendar 2027 2027", 169845)]) == [True] * 3



def test_the_schedule_that_fits_the_lease_balance_does_not_wait():
    """The page prints the total of 1 schedule, the interest and the balance: a schedule with another total is the wrong one."""
    from src.obligations.facts import alarms

    def statuses(right, right_text, other, other_text, balance, quote=None):
        def row(kind, measure, period, value, page, quote=None):
            return {"status": "to_review" if value == 115804 else "agreed", "reason": "", "kind": kind, "measure": measure, "period": period, "value": str(value * 1000), "page": page, "quote": quote}

        rows = [row("lease_maturity", "undiscounted", period, value, 1) for period, value in right]
        rows += [row("lease_maturity", "undiscounted", period, value, 2, quote) for period, value in other]
        alarms(rows + [row("lease", "balance", "", balance, 1)], Decimal(10 ** 9), date(2025, 12, 31), {1: right_text, 2: other_text})
        return [one["status"] == "to_review" for one in rows]

    # Lojas Quero-Quero, pages 61 and 57: the first year differs by 1.8 %. On page 57, 1 model alone gives the 2nd period, and none the last
    right = [("relative 0 12", 130180), ("relative 12 60", 383090), ("relative 60 120", 166402), ("relative 120 None", 64255)]
    other = [("relative 0 12", 127927), ("relative 12 24", 115804), ("relative 24 36", 101731)]
    line = "Passivos de arrendamento 510.840 728.851 127.927 115.804 101.731 383.389"
    text = "Valores não descontados 741.571 2.356 743.927\nJuros embutidos (232.910) (177) (233.087)\nSaldo em 31/12/2025 508.661 2.179 510.840"
    assert statuses(right, text, other, line, 510840, line) == [False] * 4 + [True] * 3
    # no proof on the page: the interest is not printed, or the total of the other schedule is not known
    assert statuses(right, text.replace("233.087", "233.187"), other, line, 510840, line) == [False] * 5 + [True, False]
    assert statuses(right, text, other, "127.927 115.804 101.731", 510840, "127.927 115.804 101.731") == [False] * 5 + [True, False]
    # Turbi, pages 14 and 22: only the schedule that does not fit waits; the page rounds its total by 1
    right = [("calendar 2026 2026", 5230), ("calendar 2027 2027", 5230), ("calendar 2028 2028", 3588), ("calendar 2029 2029", 1074), ("calendar 2030 2030", 329)]
    other = [("calendar 2026 2026", 5916), ("calendar 2027 2027", 5916), ("calendar 2028 2028", 4059), ("calendar 2029 2029", 1215), ("calendar 2030 2030", 372)]
    assert statuses(right, "15.451 (2.028) 13.423", other, "17.479", 13423) == [False] * 5 + [True] * 5
    assert statuses(right, "15.451", other, "17.479", 13423) == [True] * 10
    # the same total in both: a label of 1 of them is wrong, and the total cannot say which
    late = [("calendar 2026 2026", 5230), ("calendar 2027 2027", 3588), ("calendar 2028 2028", 6633)]
    assert statuses(right, "15.451 (2.028) 13.423", late, "15.451", 13423) == [False] + [True] * 4 + [False] + [True] * 2


def test_the_current_part_and_the_later_years_are_1_schedule():
    from src.obligations.facts import alarms

    def statuses(first_year):
        def row(kind, measure, period, value):
            return {"status": "agreed", "reason": "", "kind": kind, "measure": measure, "period": period, "value": value, "page": 39}

        rows = [row("lease", "balance", "", "21137"), row("lease_maturity", "carrying", "relative 0 12", "3527"),
                row("lease_maturity", "carrying", f"calendar {first_year} {first_year}", "4043"),
                row("lease_maturity", "carrying", f"calendar {first_year + 1} None", "13567")]
        alarms(rows, Decimal(100000), date(2025, 12, 31))
        return [one["status"] for one in rows]

    assert statuses(2027) == ["agreed"] * 4
    assert statuses(2026) == ["agreed"] + ["to_review"] * 3  # the current part is 2026 too: the years are doubtful


def maturities_of(id_doc: int, page: int, unit: str, periods: list[tuple], edit=lambda text: text):
    """The proven lease maturities and the problems of a page. periods: (quote, amount, basis, label, from_months, to_months)."""
    store = gold.STORE.parent / "obligations_all"
    texts = [dataclasses.replace(one, text_layer=edit(one.text_layer)) for one in gold.read_pages(gold.filings(store)[id_doc], store / "pages")]
    given = reading([]).model_dump() | {"lease_maturities": [
        {"page": page, "quote": quote, "period_label": label, "period_basis": "relative", "first_year": None,
         "last_year": None, "starts_after_first_year": False, "from_months": first, "to_months": last, "amounts": [amount],
         "amount_basis": basis, "includes_leases": True, "printed_as_outflow": False, "unit": "thousand", "unit_as_written": unit} for quote, amount, basis, label, first, last in periods]}
    result = check(Obligations.model_validate(given), texts, reference_date=date(2025, 12, 31))
    return [one.amount_brl for one in result.lease_maturities], result.problems


def test_2_years_side_by_side_need_the_sums_of_both_halves():
    line = "Até 1 ano 49.436 (10.011) 39.425 39.855 (8.510) 31.345"

    def run(amount, quote=line, edit=lambda text: text):
        return maturities_of(155444, 40, "Em milhares de reais", [(quote, amount, "carrying", "Até 1 ano", 0, 12)], edit)

    assert run("39.425") == ([Decimal(39425000)], [])
    assert run("31.345")[0] == []  # the column of the prior year
    assert "parent_company_line" in run("32.944", "Até 1 ano 41.700 (8.756) 32.944 29.382 (6.543) 22.839")[1][0]
    broken = line.replace("49.436", "49.437")
    assert run("39.425", broken, lambda text: text.replace(line, broken))[0] == []


def test_short_labels_need_their_unit_above():
    periods = [("≤ 01 143.715 104.118", "143.715", "undiscounted", "≤ 01", 0, 12),
               ("01 - 02 117.101 80.387", "117.101", "undiscounted", "01 - 02", 12, 24),
               ("02 - 05 180.043 170.780", "180.043", "undiscounted", "02 - 05", 24, 60),
               ("> 05 43.870 55.692", "43.870", "undiscounted", "> 05", 60, None)]
    unit = "Valores expressos em milhares de reais"
    assert maturities_of(155868, 57, unit, periods) == ([Decimal(one) for one in (143715000, 117101000, 180043000, 43870000)], [])
    assert maturities_of(155868, 57, unit, periods, lambda text: text.replace("Em anos:", "Prazo:"))[0] == []
    assert maturities_of(155868, 57, unit, periods[:3], lambda text: text.replace("Em anos:", "Em meses:"))[0] == []


def test_the_3rd_reading_scores_accepted_and_right_claims():
    from src.obligations.third import claim_key, rates

    assert claim_key({"kind": "lease_maturity", "measure": "carrying", "period": "relative 12 None", "value": "5"}) == (
        "lease_maturity", "carrying", "relative", 12, None, "5")
    got = rates([(True, True), (True, False), (False, True), (False, False)])
    assert (got["accepted"], got["accepted_right"], got["precision"], got["recall"]) == (2, 1, "0.500", "0.500")
