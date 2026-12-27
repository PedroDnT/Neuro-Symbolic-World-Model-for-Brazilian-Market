"""The reading of the obligations outside the loan note: strict schema, prompt pin, check and comparison.

The quotes are lines and sentences of real pages in store/obligations/pages/.
"""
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
