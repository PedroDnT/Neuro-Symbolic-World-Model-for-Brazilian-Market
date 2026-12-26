"""The check against the PDF text layer. Most tests try to pass a wrong number; the last ones show that true facts pass.

The pages are invented, except in the tests that read the committed page store.
"""
import csv
from datetime import date
from decimal import Decimal

import pytest

from src.extraction.validate import normalize
from src.extraction_v2.check import REASONS, PageText, check, declared_units, read_numbers, unit_named
from src.extraction_v2.readers import Page, read_text
from src.extraction_v2.schemas import Extraction
from src.pages.cache import PAGES_DIR, UNIVERSE_CSV

DECEMBER, MARCH = date(2025, 12, 31), date(2025, 3, 31)
HEAD = "(Em milhares de reais)\r\n"
PAGE = HEAD + (
    "Modalidade Circulante Não circulante Total 2025\r\n"
    "Debêntures CDI + 1,50% a.a. 1.234.567 2.000.000 3.234.567\r\n"
    "BNDES TJLP + 2,10% a.a. 50.000 250.000 300.000\r\n"
    "Banco Alfa 2.027 em 2027\r\n"
)


def page(text, number=1, markdown=None):
    return Page(cd_cvm=1, id_doc=11, page=number, text_layer=text, model_text=text if markdown is None else markdown)


def debt(quote, *amounts, **changes):
    return {
        "page": 1, "quote": quote, "instrument": None, "lender": None, "stated_rate": None,
        "indexer": "TJLP_TLP" if "TJLP" in quote else "CDI",
        "currency": "BRL", "swapped_to_cdi": False, "amounts": list(amounts), "unit": "thousand",
        "unit_as_written": "Em milhares de reais", **changes,
    }


def bucket(quote, label, *amounts, **changes):
    """A calendar bucket for a label with years, a relative one when `months` is given."""
    months = changes.pop("months", None)
    years = [word for word in label.split() if word.isdigit() and len(word) == 4]
    period = {"period_basis": "relative", "first_year": None, "last_year": None} if months else {
        "period_basis": "calendar", "first_year": years[0] if years else None, "last_year": years[-1] if years else None}
    return {
        "page": 1, "quote": quote, "period_label": label, **period, "starts_after_first_year": False,
        "from_months": months[0] if months else None, "to_months": months[1] if months else None,
        "amount_basis": "carrying", "includes_leases": False, "amounts": list(amounts), "printed_as_outflow": False,
        "unit": "thousand", "unit_as_written": "Em milhares de reais", **changes,
    }


def covenant(quote, threshold, level=None, **changes):
    return {
        "page": 1, "quote": quote, "metric": "other", "metric_as_written": "Índice", "comparator": "<=",
        "threshold": threshold, "current_level": level, "level_unit": "times", "unit": None, "unit_as_written": None,
        "test_frequency": "not_stated", "instrument": None, "compliance_status": "not_stated", **changes,
    }


def reply(*items):
    lists = {"debt_lines": [], "maturity_buckets": [], "covenants": []}
    for item in items:
        name = "covenants" if "threshold" in item else "maturity_buckets" if "period_label" in item else "debt_lines"
        lists[name].append(item)
    return Extraction.model_validate(lists)


def run(pages, *replies, reader="text", reference=DECEMBER, filed=None):
    pages = [page(pages)] if isinstance(pages, str) else pages
    replies = [answer if isinstance(answer, Extraction) else reply(*answer) for answer in replies]
    return check(replies, pages, run_id="run", reference_date=reference, reader=reader, filed_debt=filed)


def reasons(result):
    return [drop.reason for drop in result.drops]


def refused(pages, item, reason, **options):
    """The item is dropped for this reason and nothing at all is written."""
    result = run(pages, [item], **options)
    assert reasons(result) == [reason], result.drops
    assert not any(result.records.values())
    return result


def kept(pages, item, **options):
    result = run(pages, [item], **options)
    assert result.drops == []
    return next(records for records in result.records.values() if records)[0]


BNDES = "BNDES TJLP + 2,10% a.a. 50.000 250.000 300.000"

# AC1: the quote


def test_a_good_item_is_kept_and_its_quote_is_the_text_of_the_page():
    text = "Em milhares de reais\r\nFinancia\ufffe\r\nmento  BNDES – 50.000 \r\n250.000 300.000 fim"
    record = kept(text, debt("financiamento bndes 50.000 250.000 300.000", "300.000"))
    assert record.quote == "Financia\ufffe\r\nmento  BNDES – 50.000 \r\n250.000 300.000"
    assert (record.amount_as_written, record.amount_brl, record.unit_basis) == (300_000, 300_000_000, "stated")
    assert (record.page, record.id_doc, record.cd_cvm, record.run_id, record.occurrence) == (1, 11, 1, "run", 1)


@pytest.mark.parametrize("quote, reason", [
    ("Banco Gama CDI + 9,99% a.a. 300.000", "quote_not_on_page"),
    (BNDES.replace("BNDES", "BNB"), "quote_not_on_page"),
    (BNDES.replace("50.000 250", "51.000 250"), "quote_not_on_page"),  # 1 wrong digit
    ("BNDES TJLP + 2,10% a.a. 300.000", "quote_not_on_page"),  # 2 distant pieces
    ("Debêntures CDI + 1,50% a.a. 1.234.567 ... 300.000", "quote_not_on_page"),
    ("300.000", "quote_too_short"),
    ("50.000 250.000 300.000 3", "quote_not_on_page"),
    ("", "quote_too_short"),
    (PAGE * 3, "quote_too_long"),
])
def test_a_quote_that_the_page_does_not_print_is_refused(quote, reason):
    refused(PAGE, debt(quote, "300.000"), reason)


def test_a_quote_of_nothing_but_the_amount_is_refused():
    refused(HEAD + "Total\r\n1.234.567.890\r\n", debt("1.234.567.890", "1.234.567.890"), "quote_too_short")


def test_a_short_row_is_a_quote_when_it_has_text_beside_the_number():
    text = HEAD + "Vencimento 2025 2024\r\n2032 99 100\r\nXP 75 80\r\nA 75 80\r\n"
    assert kept(text, bucket("2032 99 100", "2032", "99")).amount_brl == 99_000
    assert kept(text, debt("XP 75", "75")).amount_brl == 75_000
    refused(text, debt("A 75", "75"), "quote_too_short")


def test_a_quote_on_another_page_is_refused_and_the_detail_says_where():
    pages = [page(PAGE), page(HEAD + "Nada aqui", 2)]
    result = refused(pages, debt(BNDES, "300.000", page=2), "quote_not_on_page")
    assert result.drops[0].detail == "it is on page 1"
    refused(pages, debt(BNDES, "300.000", page=3), "page_not_read")


def test_the_check_never_reads_what_the_model_read():
    pages = [page(PAGE, markdown=PAGE + "Banco Gama 999.000 no total")]
    refused(pages, debt("Banco Gama 999.000 no total", "999.000"), "quote_not_on_page")


# AC1: the numbers


@pytest.mark.parametrize("amount, reason", [
    ("300.001", "amount_not_in_quote"),
    ("550.000", "amount_not_in_quote"),  # a sum that the model made
    ("1.234.567", "amount_not_in_quote"),  # the line above
    ("2.027", "amount_not_in_quote"),  # the next line
    ("300", "amount_not_in_quote"),
    ("2,10", "not_an_amount"),
    ("2,10%", "not_an_amount"),
    ("300,000", "amount_not_a_number"),
    ("300 mil", "amount_not_a_number"),
    ("-", "amount_is_a_dash"),
    ("(300.000)", "negative_amount"),
])
def test_an_amount_that_the_quote_does_not_print_is_refused(amount, reason):
    refused(PAGE, debt(BNDES, amount), reason)


@pytest.mark.parametrize("text, quote, amount", [
    ("Banco 1.234.567 fim", "Banco 1.234", "1.234"),
    ("Banco 1.234.567 fim do quadro", "34.567 fim do quadro", "34.567"),
    ("Banco Alfa 34.5678", "Banco Alfa 34.567", "34.567"),
    ("Banco Alfa 1.234,56", "Banco Alfa 1.234", "1.234"),
    ("Banco Alfa 1.234,56", "Banco Alfa 1.234,5", "1.234,5"),
    ("Banco Alfa (3. 733.660) x", "733.660) x e mais", "733.660"),
    ("Banco Alfa 3. 733.660", "Banco Alfa 3", "3"),
])
def test_a_cut_number_is_refused(text, quote, amount):
    text = HEAD + text + " e mais\r\n"
    refused(text, debt(quote, amount), "quote_cuts_number")


@pytest.mark.parametrize("text, amount", [
    ("Captação do Banco Alfa 3. 733.660 total", "733.660"),  # a space of the text layer breaks 3.733.660
    ("Captação do Banco Alfa 34.5678 total", "34.567"),
    ("Captação do Banco Alfa 1.234.5671 total", "1.234.567"),  # a footnote mark stuck to it
    ("Captação do Banco Alfa12.139 total", "12.139"),
    ("Captação do Banco Alfa 12.139/20 total", "12.139"),
])
def test_an_unclear_number_of_the_page_is_no_amount(text, amount):
    result = run(HEAD + text, [debt(text, amount)])
    assert reasons(result)[0] in ("amount_not_in_quote", "not_an_amount") and result.records["debt_line"] == []


def test_a_space_that_the_model_adds_or_removes_makes_no_number():
    text = "Em milhares de reais\r\nBanco Alfa 1234 5.678\r\nBanco Beta 12 34\r\n"
    assert kept("Em milhares de reais\r\nBanco Alfa 1234 no total", debt("Banco Alfa 12 34 no total", "1234")).amount_as_written == 1234
    refused("Em milhares de reais\r\nBanco Alfa 1234 no total", debt("Banco Alfa 12 34 no total", "34"), "amount_not_in_quote")
    refused("Em milhares de reais\r\nBanco Alfa 1234 no total", debt("Banco Alfa 12 34 no total", "12 34"), "amount_not_a_number")
    refused(text, debt("Banco Beta 1234 e", "1234"), "quote_not_on_page")
    refused("Em milhares de reais\r\nBanco Beta 12 34 no total", debt("Banco Beta 1234 no total", "1234"), "amount_not_in_quote")
    # 2 columns that the model joins, and 1 number that it splits in 2.
    refused(PAGE, debt(BNDES.replace("50.000 250.000", "50.000250.000"), "50.000.250.000"), "amount_not_in_quote")


@pytest.mark.parametrize("line, amount", [
    ("Banco Alfa, vencimento em 2027, contrato novo", "2027"),
    ("Banco Alfa, vencimento em 2027, contrato novo", "2.027"),
    ("Banco Alfa, vencimento 31.12.2027 total 5.000", "2027"),
    ("Banco Alfa, vencimento 04/2027 total 5.000", "2027"),
    ("Banco Alfa, vencimento 04/2027 total 5.000", "04"),
    ("Banco Alfa, 107,5 % do CDI, total 5.000", "107,5"),
    ("Banco Alfa, taxa de 10,90 a.a., total 5.000", "10,90"),
    ("Banco Alfa, 12 parcelas de 5.000", "12"),
    ("Banco Alfa, equivalente a US$ 90.000 no total", "90.000"),
    ("Banco Alfa, equivalente a EUR 90.000 no total", "90.000"),
    ("Banco Alfa, equivalente a 90 milhões de dólares", "90"),
    ("Banco Alfa, 11ª emissão, total 5.000", "11"),
    ("Banco Alfa, contrato 50001 total 5.000", "50001"),  # 5.000 with a footnote mark, or a code
])
def test_a_number_that_is_no_amount_in_reais_is_refused(line, amount):
    result = run(HEAD + line, [debt(line, amount)])
    assert set(reasons(result)) <= {"not_an_amount", "amount_not_in_quote", "amount_not_a_number"} and len(result.drops) == 1


def test_an_amount_with_a_dot_can_look_like_a_year():
    assert kept(PAGE, debt("Banco Alfa 2.027 em 2027", "2.027")).amount_brl == 2_027_000


def test_the_sign_comes_from_the_page():
    text = HEAD + "Custo de captação (12.345) no ano\r\nAjuste -7.000 no ano\r\nBanco - 8.000 no ano"
    refused(text, debt("Custo de captação (12.345) no ano", "12.345"), "sign_mismatch")
    refused(text, debt("Custo de captação (12.345) no ano", "(12.345)"), "negative_amount")
    refused(text, debt("Ajuste -7.000 no ano", "7.000"), "sign_mismatch")
    refused(text, debt("Ajuste 7.000 no ano", "7.000"), "sign_mismatch")  # the quote hides the sign
    assert kept(text, debt("Banco - 8.000 no ano", "8.000")).amount_as_written == 8000  # an empty cell, not a minus


def test_a_printed_zero_is_a_balance_and_a_dash_is_not():
    text = HEAD + "Banco Alfa 0 no ano\r\nBanco Beta - no ano"
    assert kept(text, debt("Banco Alfa 0 no ano", "0")).amount_brl == 0
    refused(text, debt("Banco Beta - no ano", "0"), "amount_not_in_quote")
    refused(text, debt("Banco Beta - no ano", "-"), "amount_is_a_dash")


@pytest.mark.parametrize("line, amount", [
    ("Recebíveis do Agronegócio - CRA CDI + spread mai-37 Real 5.287.623", "37"),
    ("Debêntures da Segunda Série, com vencimento em 15 de agosto de 2027", "15"),
    ("Bonds Nota 15 (c) 39.036 43.921", "15"),
    ("Bonds Nota explicativa 15 39.036 43.921", "15"),
    ("Debêntures (Lei 12.431) 5.102.678 2.956.899", "12.431"),
    ("Debêntures (Lei nº 12.431) 5.102.678 2.956.899", "12.431"),
    ("Loan 4.131 VC + 4,04% 828.619 2.695.565", "4.131"),
    ("Empréstimo Lei 4.131 828.619 2.695.565", "4.131"),
    ("Dívida líquida de 4,5x o LAJIDA", "4,5"),
])
def test_a_date_a_reference_or_a_ratio_is_no_amount(line, amount):
    refused(HEAD + line, debt(line, amount), "not_an_amount")


def test_an_amount_beside_such_words_is_one():
    for line, amount in (("Notas 39.036 no ano", "39.036"), ("Syndicated Loan 14.131 no ano", "14.131"), ("Debêntures mai-37 5.287 no ano", "5.287")):
        assert kept(HEAD + line, debt(line, amount)).amount_brl == int(amount.replace(".", "")) * 1000


# 2 amounts


def test_2_amounts_are_2_printed_numbers():
    text = HEAD + "Banco Alfa 50.000 250.000 total\r\nBanco Beta 70.000 80.000 70.000 fim\r\n"
    record = kept(text, debt("Banco Alfa 50.000 250.000 total", "50.000", "250.000"))
    assert (record.amount_as_written, record.amount_brl) == (300_000, 300_000_000)
    refused(text, debt("Banco Alfa 50.000 250.000 total", "50.000", "50.000"), "amount_not_in_quote")
    assert kept(text, debt("Banco Beta 70.000 80.000 70.000 fim", "70.000", "70.000")).amount_as_written == 140_000
    refused(text, debt("Banco Beta 70.000 80.000 70.000 fim", "70.000", "80.000", "70.000"), "too_many_amounts")


def test_a_part_and_its_total_are_not_added():
    refused(PAGE, debt(BNDES, "50.000", "300.000"), "amounts_overlap")
    assert kept(PAGE, debt(BNDES, "50.000", "250.000")).amount_as_written == 300_000


# AC2: the vision reader


MARKDOWN = "| Banco | Total |\n|---|---|\n| **BNDES** TJLP + 2,10% a.a. | 50.000 | 250.000 | 300.000 |"


def test_a_markdown_row_finds_the_line_of_the_text_layer():
    row = "| **BNDES** TJLP + 2,10% a.a. | 50.000 | 250.000 | 300.000 |"
    record = kept([page(PAGE, markdown=MARKDOWN)], debt(row, "300.000"), reader="vision")
    assert record.quote == BNDES
    # The text reader has no markdown, so there the same quote is wrong.
    refused(PAGE, debt(row, "300.000"), "quote_not_on_page")


def test_separator_rows_are_ignored():
    text = HEAD + "Banco Total\r\nBNDES novo 300.000 fim"
    assert kept(text, debt("Banco | Total\n|:---|---:|\nBNDES novo | 300.000 | fim", "300.000"), reader="vision").amount_as_written == 300_000


@pytest.mark.parametrize("row, amount, reason", [
    ("| BNDES TJLP + 2,10% a.a. | 50.000 | 250.000 | 305.000 |", "305.000", "quote_not_on_page"),
    ("| Banco Gama | 999.000 |", "999.000", "quote_not_on_page"),
    ("| BNDES | 300.000 |", "300.000", "quote_not_on_page"),  # a row with cells left out
    ("| BNDES TJLP + 2,10% a.a. | 50.000 | 250.000 |", "300.000", "amount_not_in_quote"),
    ("| BNDES TJLP + 2,10% a.a. | 50.0 | 00 | 250.000 |", "50.0", "amount_not_a_number"),
    ("| BNDES TJLP + 2,10% a.a. | 50.000 | 250 | .000 |", "50.000250", "amount_not_a_number"),
    ("| BNDES TJLP + 2,10% a.a. | 50.000 | 250 |", "250", "quote_cuts_number"),
    ("[BNDES](x) TJLP + 2,10% a.a. 50.000 250.000 300.000", "300.000", "quote_not_on_page"),
])
def test_a_number_that_is_only_in_the_markdown_is_refused(row, amount, reason):
    refused([page(PAGE, markdown=PAGE + row)], debt(row, amount), reason, reader="vision")


def test_a_page_with_pictures_proves_nothing():
    row = "| Banco Alfa | 5.000 |"
    refused([page("Empréstimos\r\n", markdown=row)], debt(row, "5.000"), "quote_not_on_page", reader="vision")


# The unit


@pytest.mark.parametrize("text, unit, words, factor", [
    ("(Em milhares de reais)", "thousand", "Em milhares de reais", 1000),
    ("(Em milhões de reais, exceto se indicado)", "million", "milhões de reais", 10**6),
    ("Exposição (R$ mil)", "thousand", "R$ mil", 1000),
    ("(Em reais)", "reais", "Em reais", 1),
])
def test_a_printed_unit_is_stated(text, unit, words, factor):
    line = "Banco Alfa 5.000 no ano"
    record = kept(f"{text}\r\n{line}", debt(line, "5.000", unit=unit, unit_as_written=words))
    assert (record.unit_factor, record.unit_basis, record.amount_brl) == (factor, "stated", 5000 * factor)


@pytest.mark.parametrize("line, unit, words, reason", [
    ("Banco Alfa 5.000 no ano", "million", "Em milhares de reais", "unit_conflict"),
    ("Banco Alfa 5.000 no ano, emissão de R$ 3 milhões", "million", "milhões", "unit_conflict"),
    ("Banco Alfa 5.000 no ano", "thousand", "Em milhares de euros", "unit_not_copied"),
    ("Banco Alfa 5.000 no ano", "thousand", None, "unit_not_copied"),
    ("Banco Alfa, saldo de R$ 5.000 milhões", "thousand", "Em milhares de reais", "unit_conflict"),
    ("Banco Alfa, saldo de R$ 5.000 e R$ 6.000 milhões", "thousand", "Em milhares de reais", "unit_conflict"),
    ("Banco Alfa 5.000,00 no ano", "thousand", "Em milhares de reais", "unit_conflict"),
])
def test_a_wrong_unit_is_refused(line, unit, words, reason):
    refused(HEAD + line, debt(line, "5.000", unit=unit, unit_as_written=words), reason)


def test_the_unit_beside_the_number_wins_over_the_heading():
    line = "Banco Alfa, saldo de R$ 5 \r\nmilhões"
    assert kept(HEAD + line, debt(line, "5", unit="million", unit_as_written="milhões")).amount_brl == 5_000_000
    # The quote can stop before the unit word: the page still shows it.
    refused(HEAD + line, debt("Banco Alfa, saldo de R$ 5", "5"), "unit_conflict")


def test_2_units_on_a_page_leave_the_amount_unknown():
    line = "Banco Alfa 5.000 no ano"
    text = HEAD + "(em milhões de reais)\r\n" + line
    result = run(text, [debt(line, "5.000"), bucket("2027 6.000 total", "2027", "6.000")])
    record, = result.records["debt_line"]
    assert (record.amount_brl, record.unit_factor, record.unit_basis) == (None, None, None)
    assert ("amount_without_unit", "page 1: the line is kept with no amount") in result.warnings


def test_the_unit_of_another_page_counts_only_when_the_page_has_none():
    line = "Banco Alfa 5.000 no ano"
    record = kept([page(line), page(HEAD, 2)], debt(line, "5.000"))
    assert record.unit_factor == 1000
    refused([page("(em milhões de reais)\r\n" + line), page(HEAD, 2)], debt(line, "5.000"), "unit_conflict")


def test_declared_units_and_words():
    assert declared_units("captou R$ 3.700 milhões, ou US$ 500 mil. Taxas em US$ mil") == set()
    assert declared_units("As demonstrações são apresentadas em reais (R$)") == set()
    assert declared_units("(Em mi\ufffe\r\nlhares de Reais – R$)") == {"thousand"}
    assert [unit_named(words) for words in ("R$ mil", "US$ mil", "milhões", "reais", "mil e milhões", "R$")] == [
        "thousand", None, "million", "reais", None, None]


@pytest.mark.parametrize("words, unit", [
    ("Todos os saldos foram arredondados para o milhar mais próximo, exceto quando indicado", "thousand"),
    ("As cifras foram arredondadas para o \r\nmilhar mais próximo", "thousand"),
    ("Os valores são arredondados para o milhão mais próximo", "million"),
])
def test_a_page_can_declare_its_unit_as_a_rounding(words, unit):
    assert declared_units(words) == {unit} and unit_named(words) == unit
    line = "Banco Alfa 5.000 no ano"
    record = kept([page(line), page(words, 2)], debt(line, "5.000", unit=unit, unit_as_written=words))
    assert (record.unit_factor, record.unit_basis) == ({"thousand": 1000, "million": 10**6}[unit], "stated")
    other = "million" if unit == "thousand" else "thousand"
    refused([page(line), page(words, 2)], debt(line, "5.000", unit=other, unit_as_written=words), "unit_conflict")


def test_a_rounding_of_something_else_declares_no_unit():
    assert declared_units("arredondados para o inteiro mais próximo. Um milhar de clientes, o mais próximo") == set()


UNSTATED = {"unit": "not_stated", "unit_as_written": None}
LINES = "Banco Alfa 500.000 fim\r\nBanco Beta 300.000 fim\r\nBanco Gama 250.000 fim\r\n"
THREE = [debt(f"Banco {name} {amount} fim", amount, **UNSTATED) for name, amount in (("Alfa", "500.000"), ("Beta", "300.000"), ("Gama", "250.000"))]


@pytest.mark.parametrize("filed, factor", [
    (10**9, 1000), (2 * 10**9, 1000), (10**12, 10**6), (10**6, 1), (525_000_000, 1000),
    (524_000_000, None), (2_200_000_000, None), (10**10, None), (None, None), (0, None),
])
def test_a_unit_that_no_page_prints_comes_from_the_filed_debt(filed, factor):
    result = run(LINES, [*THREE], filed=filed)
    assert result.inferred_factor == factor
    assert {(record.unit_factor, record.unit_basis) for record in result.records["debt_line"]} == {(factor, factor and "inferred")}
    assert len(result.records["debt_line"]) == 3


def test_few_amounts_do_not_show_a_unit():
    result = run(LINES, THREE[:2], filed=10**9)
    assert [record.amount_brl for record in result.records["debt_line"]] == [None, None]


def test_no_unit_is_inferred_against_the_text_or_the_item():
    claims_million = {**THREE[0], "unit": "million", "unit_as_written": "em milhões"}
    result = run(LINES, [claims_million, *THREE[1:], debt("Banco Delta 100.000 fim", "100.000", **UNSTATED)], filed=10**9)
    amounts = {record.quote: record.amount_brl for record in result.records["debt_line"]}
    assert amounts["Banco Alfa 500.000 fim"] is None and amounts["Banco Beta 300.000 fim"] == 300_000_000


def test_an_honest_not_stated_takes_the_unit_that_all_pages_declare():
    pages = [page(LINES), page(HEAD, 2), page("(em milhares de reais)", 3)]
    result = run(pages, THREE, filed=10**9)
    assert {(record.unit_factor, record.unit_basis) for record in result.records["debt_line"]} == {(1000, "inferred")}
    assert result.drops == []
    # 1 item is too few for the filed debt to say anything: the declaration alone gives the unit.
    assert kept(pages, THREE[0], filed=10**9).unit_basis == "inferred"
    record = kept(HEAD + "2027 6.000 total", bucket("2027 6.000 total", "2027", "6.000", **UNSTATED))
    assert (record.amount_brl, record.unit_basis) == (6_000_000, "inferred")


def test_a_declared_unit_that_the_filed_debt_or_a_page_contradicts_is_not_used():
    result = run([page(LINES), page(HEAD, 2)], THREE, filed=10**12)  # the sum fits only in millions
    assert [record.amount_brl for record in result.records["debt_line"]] == [None] * 3
    result = run([page(LINES), page(HEAD, 2), page("(em milhões de reais)", 3)], THREE, filed=10**9)
    assert [record.amount_brl for record in result.records["debt_line"]] == [None] * 3
    refused([page(HEAD + LINES), page("(em milhões de reais)", 2)], THREE[0], "unit_not_copied")
    line = "Patrimônio líquido mínimo de R$ 500 no ano"
    refused([page(line), page(HEAD, 2)], covenant(line, "500", level_unit="reais", comparator=">=", unit="not_stated"), "unit_unknown")


def test_a_bucket_and_a_limit_need_a_unit():
    refused("2027 6.000 total", bucket("2027 6.000 total", "2027", "6.000", **UNSTATED), "unit_unknown")
    line = "Patrimônio líquido mínimo de R$ 500 no ano"
    refused(line, covenant(line, "500", level_unit="reais", metric="equity", metric_as_written="Patrimônio líquido",
                           comparator=">=", unit="not_stated"), "unit_unknown")


def test_an_amount_far_above_the_filed_debt_is_refused():
    refused(PAGE, debt(BNDES, "300.000"), "amount_above_filed_debt", filed=90_000_000)


# The other fields of a debt line


@pytest.mark.parametrize("line, amount, wrong, right", [
    ("Debêntures IPCA + 5,75% 10,27% 452.845 433.499", "452.845", "CDI", "IPCA"),
    ("Braskem 1ª nov-2029 CDI + 1,70 1.129 1.123", "1.129", "IPCA", "CDI"),
    ("BNDES (Finem) URTJLP + 2,06% 1.428.087", "1.428.087", "OTHER", "TJLP_TLP"),
    ("BNDES TLP 13,50% 5.740.737", "5.740.737", "FIXED", "TJLP_TLP"),
    ("Debêntures Selic + 0,5% 452.845", "452.845", "CDI", "SELIC"),
    ("Debêntures 99% do DI 452.845", "452.845", "SELIC", "CDI"),
    ("BNDES TR 1,21% 27.005 no ano", "27.005", "IPCA", "OTHER"),
    ("CRI pré-fixado 8,25% 2.785.877", "2.785.877", "CDI", "FIXED"),
    ("Empréstimo SOFR + 2% 847.000", "847.000", "CDI", "USD"),
    ("Financiamentos em Euro 847.000", "847.000", "USD", "EUR"),
])
def test_the_indexer_that_the_quote_names_decides(line, amount, wrong, right):
    def item(indexer):
        return debt(line, amount, indexer=indexer, currency=indexer if indexer in ("USD", "EUR") else "BRL")

    refused(HEAD + line, item(wrong), "indexer_mismatch")
    assert kept(HEAD + line, item(right)).indexer == right


@pytest.mark.parametrize("line, indexer, more", [
    ("Perpetual Notes pré-fixado 8,25% 2.785.877", "USD", {}),
    ("Loan 4131 em dólar, CDI + 1,2% 2.785.877", "USD", {"swapped_to_cdi": True}),
    ("Loan 4131, CDI + 1,2% 2.785.877", "USD", {"swapped_to_cdi": True}),
    ("Loan 4131, CDI + 1,2% 2.785.877", "USD", {}),
    ("Debêntures, CDI + 1,2% após o swap 2.785.877", "IPCA", {"swapped_to_cdi": True}),
    ("CPR CDI/IPCA 14,20% 2.785.877", "OTHER", {}),
    ("Bond (xiv) 2.785.877", "OTHER", {}),
    ("BNDES TR 1,21% 2.785.877", "OTHER", {}),
])
def test_an_indexer_that_the_quote_does_not_contradict_passes(line, indexer, more):
    currency = "USD" if indexer == "USD" else "BRL"
    assert kept(HEAD + line, debt(line, "2.785.877", indexer=indexer, currency=currency, **more)).indexer == indexer


@pytest.mark.parametrize("line, indexer, currency", [
    ("Outros PRE/IPCA - mar/28 2.785.877", "OTHER", "BRL"),
    ("FINEP TJLP/PRÉ 0,5% 2.785.877", "OTHER", "BRL"),
    ("Certificados de Depósitos Interbancários - CDI 16,02% Pós-fixada 2.785.877", "OTHER", "BRL"),
    ("Cesta de moedas e títulos em US$ indexados a SOFR 2.785.877", "OTHER_FX", None),
    ("Cesta de moedas e títulos em US$ indexados a SOFR 2.785.877", "USD", "USD"),
])
def test_a_line_with_several_indexers_or_a_name_that_looks_like_one(line, indexer, currency):
    assert kept(HEAD + line, debt(line, "2.785.877", indexer=indexer, currency=currency)).indexer == indexer


@pytest.mark.parametrize("line, indexer, currency, swapped", [
    ("Outros PRE/IPCA - mar/28 2.785.877", "CDI", "BRL", False),
    ("Empréstimo PRE 4,93% US$ 900.000 2.785.877", "FIXED", "BRL", False),
    ("Certificados de Depósitos Interbancários - CDI 16,02% 2.785.877", "IPCA", "BRL", False),
    ("Certificados de Depósitos Interbancários - CDI, 99% do CDI 2.785.877", "OTHER", "BRL", False),
    ("Certificados de Recebíveis CDI + 1% 2.785.877", "OTHER", "BRL", False),
    ("Cesta de moedas e títulos em US$ indexados a SOFR 2.785.877", "OTHER_FX", "JPY", False),
    ("Títulos em US$ indexados a SOFR 2.785.877", "OTHER_FX", None, False),
    # The indexer is the one that the line prints, also when another page tells the contract before the swap.
    ("Debêntures 99,48% CDI 2.785.877", "IPCA", "BRL", False),
    ("Debêntures 99,48% CDI 2.785.877", "IPCA", "BRL", True),
    ("Debêntures USD + 5,40% 2.785.877", "CDI", "BRL", True),
])
def test_an_indexer_that_the_line_contradicts_is_still_refused(line, indexer, currency, swapped):
    item = debt(line, "2.785.877", indexer=indexer, currency=currency, swapped_to_cdi=swapped)
    refused(HEAD + line, item, "indexer_mismatch")


def test_a_rate_that_the_quote_does_not_print_is_null_and_the_amount_stays():
    line = "Safra (iv) 317.299 141.653 (38.941) 423.652"
    text = f"{HEAD}{line}\r\n(iv) TERM SOFR+2,40% a.a.\r\nDebêntures IPCA + 5,75% 10,27% 452.845\r\n"
    result = run(text, [debt(line, "423.652", indexer="USD", currency="USD", stated_rate="TERM SOFR+2,40% a.a.")])
    record, = result.records["debt_line"]
    assert (record.amount_brl, record.stated_rate) == (423_652_000, None)
    assert result.warnings == [("rate_not_in_quote", "page 1, written as null: TERM SOFR+2,40% a.a.")]
    line = "Debêntures IPCA + 5,75% 10,27% 452.845"
    for wrong in ("IPCA + 5,57%", "IPCA + 10,27%", "0,27%"):  # a changed digit, 2 pieces, a cut number
        assert kept(text, debt(line, "452.845", indexer="IPCA", stated_rate=wrong)).stated_rate is None
    assert kept(text, debt(line, "452.845", indexer="IPCA", stated_rate="IPCA + 5,75%")).stated_rate == "IPCA + 5,75%"


def test_the_names_bring_no_new_number():
    refused(PAGE, debt(BNDES, "300.000", instrument="13ª emissão"), "name_number_not_on_page")
    record = kept(PAGE, debt(BNDES, "300.000", stated_rate="TJLP + 2,10% a.a.", lender="BNDES", indexer="TJLP_TLP"))
    assert (record.stated_rate, record.lender) == ("TJLP + 2,10% a.a.", "BNDES")
    result = run(PAGE, [debt(BNDES, "300.000", lender="Banco Inventado")])
    assert [code for code, _ in result.warnings] == ["name_not_on_pages"]


def test_the_contract_refuses_a_currency_that_does_not_agree():
    refused(PAGE, debt("Banco Alfa 2.027 em 2027", "2.027", indexer="USD", currency="BRL"), "contract")


def test_a_line_that_starts_with_the_parent_company_is_refused():
    text = HEAD + "Controladora 7.172 4.987\r\nConsolidado 13.204 7.648\r\nControladora e Consolidado 9.999"
    refused(text, debt("Controladora 7.172 4.987", "7.172"), "parent_company_line")
    kept(text, debt("Consolidado 13.204 7.648", "13.204"))
    kept(text, debt("Controladora e Consolidado 9.999", "9.999"))


# Repeats


def test_a_fact_is_written_once_unless_the_page_prints_it_twice():
    item = debt(BNDES, "300.000")
    result = run(PAGE, [item, item])
    assert len(result.records["debt_line"]) == 1 and reasons(result) == ["duplicate"]
    result = run(PAGE + BNDES, [item, item, item])
    assert [record.occurrence for record in result.records["debt_line"]] == [1, 2]
    assert reasons(result) == ["duplicate"]


def test_1_printed_number_is_not_2_debts():
    other = debt(BNDES, "300.000", swapped_to_cdi=True)
    result = run(PAGE, [debt(BNDES, "300.000"), other])
    assert result.records["debt_line"] == [] and reasons(result) == ["number_already_used"] * 2
    # Also when the second item quotes a longer piece, or takes the same amount from another column.
    result = run(PAGE, [debt(BNDES, "300.000"), debt("BNDES TJLP + 2,10% a.a. 50.000 250.000", "50.000", "250.000", swapped_to_cdi=True)])
    assert reasons(result) == ["number_already_used"] * 2


def test_a_quote_that_is_there_twice_with_2_units_is_ambiguous():
    text = HEAD + "Banco Alfa, saldo de R$ 5 e nada\r\nBanco Alfa, saldo de R$ 5 milhões"
    refused(text, debt("Banco Alfa, saldo de R$ 5", "5"), "quote_ambiguous")


def test_a_match_that_cuts_a_number_gives_way_to_a_whole_one():
    text = HEAD + "Banco Alfa 1.234.567 fim\r\nBanco Alfa 1.234 fim"
    record = kept(text, debt("Banco Alfa 1.234", "1.234"))
    assert record.amount_as_written == 1234


# Maturity buckets


def test_a_bucket_adds_principal_and_interest_that_are_printed_apart():
    text = HEAD + "Vencimento Principal Juros Derivativos Total\r\n2027 700 300 (50) 950\r\n"
    record = kept(text, bucket("2027 700 300 (50) 950", "2027", "700", "300", amount_basis="undiscounted"))
    assert (record.amount_as_written, record.amount_brl) == (1000, 1_000_000)


ROWS = HEAD + "Vencimento 2025 2024\r\nCirculante 380 300\r\n2027 420 310\r\n2028 a 2030 700 320\r\n2031 em diante 500 330\r\nNão circulante 1.620 960\r\n"


@pytest.mark.parametrize("item, first, last", [
    (bucket("2027 420 310", "2027", "420"), 2027, 2027),
    (bucket("2028 a 2030 700 320", "2028 a 2030", "700"), 2028, 2030),
    (bucket("2031 em diante 500 330", "2031 em diante", "500", last_year=None), 2031, None),
])
def test_calendar_buckets(item, first, last):
    record = kept(ROWS, item)
    assert (record.first_year, record.last_year, record.includes_leases) == (first, last, False)


@pytest.mark.parametrize("item, reason", [
    (bucket("2027 420 310", "2026", "420"), "label_not_on_page"),
    (bucket("2027 420 310", "2031 em diante", "420", last_year=None), "label_mismatch"),
    (bucket("2027 420 310\r\n2028 a 2030 700 320", "2027", "700"), "amount_not_in_quote"),  # the next line
    (bucket("2027 420 310\r\n2028 a 2030 700 320", "2028 a 2030", "420"), "amount_not_in_quote"),  # the line before
    (bucket("2027 420 310", "2027", "420", last_year="2028"), "label_years_mismatch"),
    (bucket("2028 a 2030 700 320", "2028 a 2030", "700", last_year="2028"), "label_years_mismatch"),
    (bucket("2031 em diante 500 330", "2031 em diante", "500"), "label_years_mismatch"),
    (bucket("2031 em diante 500 330", "2031 em diante", "500", last_year=None, starts_after_first_year=True), "label_years_mismatch"),
    (bucket("2027 420 310", "2027", "420", first_year=None), "no_first_year"),
    (bucket("2027 420 310", "2027", "2027"), "not_an_amount"),
    (bucket("2027 420 310", "2027"), "no_amount"),
    (bucket("Não circulante 1.620 960", "Circulante", "1.620", months=(0, 12)), "label_mismatch"),
])
def test_a_bucket_that_does_not_agree_with_its_label_is_refused(item, reason):
    refused(ROWS, item, reason)


def test_a_label_that_excludes_its_year():
    text = HEAD + "Após 2029 800 700"
    record = kept(text, bucket(text[len(HEAD):], "Após 2029", "800", last_year=None, starts_after_first_year=True))
    assert (record.first_year, record.last_year) == (2030, None)
    refused(text, bucket(text[len(HEAD):], "Após 2029", "800", last_year=None), "label_years_mismatch")


def test_a_year_before_the_reference_date_is_the_prior_year_column():
    text = HEAD + "2025 - 2.207.199"
    refused(text, bucket("2025 - 2.207.199", "2025", "2.207.199"), "period_before_reference")
    # A year that closes in March: 2025 can still be the rest of the calendar year.
    assert kept(text, bucket("2025 - 2.207.199", "2025", "2.207.199"), reference=MARCH).first_year == 2025


def test_a_sentence_pairs_each_amount_with_its_own_year():
    line = "vencem R$ 100 em 2026, R$ 464 em 2029 e R$ 146 em 2030."
    result = run(HEAD + line, [bucket(line, "2026", "100"), bucket(line, "2029", "464"), bucket(line, "2030", "146")])
    assert result.drops == [] and len(result.records["maturity_bucket"]) == 3
    refused(HEAD + line, bucket(line, "2029", "100"), "amount_not_in_quote")


@pytest.mark.parametrize("label, months, good", [
    ("Até 1 ano", (0, 12), True), ("Até um ano", (0, 12), True), ("De 1 a 2 anos", (12, 24), True),
    ("De 2 a 3 anos", (12, 36), True), ("De 2 a 3 anos", (24, 36), True), ("13 a 24 meses", (12, 24), True),
    ("De 6 meses a 1 ano", (6, 12), True), ("2-12 meses", (2, 12), True), ("Acima de 5 anos", (60, None), True),
    ("Mais que 5 anos", (60, None), True), ("49 meses em diante", (48, None), True),
    ("Até 1 ano", (0, 24), False), ("Até 1 ano", (12, 24), False), ("De 1 a 2 anos", (0, 24), False),
    ("De 2 a 3 anos", (24, 48), False), ("De 2 a 3 anos", (36, 48), False), ("Acima de 5 anos", (48, None), False),
    ("Acima de 5 anos", (60, 72), False), ("Até 90 dias", (0, 3), False), ("De 2 a 5 anos", (24, None), False),
])
def test_the_months_agree_with_the_label(label, months, good):
    text = f"{HEAD}{label}\r\nEmpréstimos 5.000"
    item = bucket("Empréstimos 5.000", label, "5.000", months=months)
    if good:
        assert kept(text, item).from_months == months[0]
    else:
        refused(text, item, "label_months_mismatch")


COLUMNS = HEAD + "Até 1 ano De 1 a 3 \r\nanos\r\nAcima de 3 \r\nanos Total\r\nFornecedores 1.000 - - 1.000\r\nEmpréstimos 610 1.050 1.900 3.560\r\n"
LINE = "Empréstimos 610 1.050 1.900 3.560"


def columns(*amounts, quote=LINE, **changes):
    labels = (("Até 1 ano", (0, 12)), ("De 1 a 3 anos", (12, 36)), ("Acima de 3 anos", (36, None)))
    return [bucket(quote, label, amount, months=months, **changes) for (label, months), amount in zip(labels, amounts)]


def test_periods_as_column_headings():
    result = run(COLUMNS, columns("610", "1.050", "1.900"))
    assert result.drops == [] and result.warnings == []
    assert [(one.from_months, one.to_months, one.first_year, one.last_year) for one in sorted(
        result.records["maturity_bucket"], key=lambda one: one.from_months)] == [(0, 12, 2026, 2026), (12, 36, 2027, 2028), (36, None, 2029, None)]


def test_amounts_in_another_order_than_the_periods_are_refused():
    result = run(COLUMNS, columns("1.050", "610", "1.900"))
    assert result.records["maturity_bucket"] == [] and reasons(result) == ["column_order"] * 3


def test_1_printed_number_is_not_2_periods():
    result = run(COLUMNS, columns("610", "610", "1.900"))
    assert result.records["maturity_bucket"] == [] and reasons(result) == ["column_order"] * 3
    text = COLUMNS.replace("610 1.050", "610 610")
    assert len(run(text, columns("610", "610", "1.900", quote=LINE.replace("1.050", "610"))).records["maturity_bucket"]) == 3


def test_a_label_of_another_table_is_refused():
    text = COLUMNS + "Consolidado 2026 2027 Total\r\nDebêntures 7.000 8.000 15.000\r\n"
    quote = "Debêntures 7.000 8.000 15.000"
    refused(text, bucket(quote, "Até 1 ano", "7.000", months=(0, 12)), "label_mismatch")
    refused(text, bucket(LINE, "2027", "610"), "label_mismatch")
    kept(text, bucket(quote, "2027", "8.000"))


BROKEN = HEAD + (
    "Controladora – 2025\r\nAté Entre um e Acima de\r\num ano dois anos dois anos Total\r\n"
    "Empréstimos 510 950 1.800 3.260\r\n"
    "Consolidado – 2025\r\nAté Entre um e Acima de\r\nTotal dos\r\npassivos\r\n"
    "um ano dois anos dois anos Financeiros\r\n"
    "Empréstimos 610 1.050 1.900 3.560\r\nBonds 20 - 2.890 2.910\r\nNotas 710 2.050 2.760\r\n"
)


def broken_columns(*amounts, quote=LINE):
    labels = (("Até um ano", (0, 12)), ("Entre um e dois anos", (12, 24)), ("Acima de dois anos", (24, None)))
    return [bucket(quote, label, amount, months=months) for (label, months), amount in zip(labels, amounts) if amount]


def test_column_headings_that_break_over_2_lines():
    bonds = broken_columns("20", None, "2.890", quote="Bonds 20 - 2.890 2.910")
    result = run(BROKEN, broken_columns("610", "1.050", "1.900") + bonds)
    assert result.drops == []
    assert sorted((one.period_label, int(one.amount_as_written)) for one in result.records["maturity_bucket"]) == [
        ("Acima de dois anos", 1900), ("Acima de dois anos", 2890), ("Até um ano", 20), ("Até um ano", 610),
        ("Entre um e dois anos", 1050)]


@pytest.mark.parametrize("items, reason", [
    (broken_columns("1.050", "1.900", "3.560"), "amount_not_in_quote"),  # shifted by 1 column
    (broken_columns(None, "610", "1.050"), "amount_not_in_quote"),
    (broken_columns(None, None, "2.910", quote="Bonds 20 - 2.890 2.910"), "amount_not_in_quote"),  # the total
    (broken_columns("710", "2.050", quote="Notas 710 2.050 2.760"), "label_mismatch"),  # an empty cell with no dash
    (broken_columns("510", "950", "1.800", quote="Empréstimos 510 950 1.800 3.260"), "parent_company_line"),
    ([bucket(LINE, "Entre dois e três anos", "1.050", months=(24, 36))], "label_not_on_page"),
    ([bucket(LINE, "Acima de um ano", "1.050", months=(12, None))], "label_mismatch"),  # parts that do not go together
])
def test_a_wrong_period_below_a_broken_heading_is_refused(items, reason):
    result = run(BROKEN, items)
    assert result.records["maturity_bucket"] == [] and set(reasons(result)) == {reason}


def test_a_broken_heading_with_other_parts_proves_no_label():
    for heading in ("Até Acima de\r\num ano dois anos dois anos Total", "Até Entre um e Total\r\num ano dois anos"):
        refused(f"{HEAD}{heading}\r\n{LINE}", broken_columns(None, "1.050")[0], "label_not_on_page")


def test_a_table_of_the_prior_year_is_refused():
    text = COLUMNS + "Até 1 ano De 1 a 3 anos 2024\r\nDebêntures 7.000 8.000 15.000\r\n"
    refused(text, bucket("Debêntures 7.000 8.000 15.000", "Até 1 ano", "7.000", months=(0, 12)), "prior_year_table")


def test_a_later_period_does_not_take_a_number_between_those_of_another_one():
    # 2 parts for the first period, and the second period between them.
    first, second, _ = columns("610", "1.050", "1.900")
    result = run(COLUMNS, [{**first, "amounts": ["610", "1.900"]}, second])
    assert result.records["maturity_bucket"] == [] and reasons(result) == ["column_order"] * 2


def test_an_older_bucket_that_a_new_one_crosses_stays():
    first, second, _ = columns("610", "1.050", "1.900")
    result = run(COLUMNS, [second], [{**first, "amounts": ["1.900"]}])
    assert [record.amount_as_written for record in result.records["maturity_bucket"]] == [1050]
    assert [(drop.attempt, drop.reason) for drop in result.drops] == [(2, "column_order")]


@pytest.mark.parametrize("heading, reason", [
    ("Consolidado Controladora\r\n31/12/2024 31/12/2024\r\nEm moeda \r\nestrangeira", "prior_year_table"),
    ("Consolidado em 31 de dezembro de 2024", "prior_year_table"),
    ("31.12.24", "prior_year_table"),
    ("31/12/2025 31/12/2024", None),
    ("31/12/2025\r\n31/12/2024", None),
    ("Emissão em 15/08/2024", None),  # not a balance date
    ("Vencimento", None),
])
def test_the_nearest_balance_date_above_a_year_row_decides(heading, reason):
    row = "2026 3.743.647 2.451.482 6.195.129"
    for item in (bucket(row, "2026", "6.195.129"), debt(row, "6.195.129")):
        text = f"{HEAD}31 de dezembro de 2025\r\n2026 7.909.035\r\n{heading}\r\n2025 5.793.468\r\n{row}\r\n"
        if reason:
            refused(text, item, reason)
        else:
            kept(text, item)
    march = f"{HEAD}{heading}\r\n{row}"  # 31 December is no balance date of a year that closes in March
    kept(march, bucket(row, "2026", "6.195.129"), reference=MARCH)


def test_outflows_in_parentheses():
    text = COLUMNS.replace("610 1.050 1.900 3.560", "(610) (1.050) (1.900) (3.560)")
    quote = "Empréstimos (610) (1.050) (1.900) (3.560)"
    item, = columns("(610)", quote=quote, printed_as_outflow=True)
    assert kept(text, item).amount_as_written == 610
    refused(text, {**item, "printed_as_outflow": False}, "negative_amount")
    refused(text, {**item, "amounts": ["610"]}, "sign_mismatch")


def test_a_schedule_with_leases_is_written_and_marked():
    assert kept(COLUMNS, columns("610", includes_leases=True)[0]).includes_leases is True


def test_circulante_becomes_a_year_only_in_a_calendar_schedule_of_december():
    circulante = bucket("Circulante 380 300", "Circulante", "380", months=(0, 12))
    year = bucket("2027 420 310", "2027", "420")

    def period(result):
        one, = [one for one in result.records["maturity_bucket"] if one.period_label == "Circulante"]
        return one.period_basis, one.from_months, one.to_months, one.first_year, one.last_year

    assert period(run(ROWS, [circulante, year])) == ("calendar", None, None, 2026, 2026)
    assert period(run(ROWS, [circulante])) == ("relative", 0, 12, 2026, 2026)
    assert period(run(ROWS, [circulante, {**year, "amount_basis": "undiscounted"}])) == ("relative", 0, 12, 2026, 2026)
    assert period(run(ROWS, [circulante, year], reference=MARCH)) == ("relative", 0, 12, 2025, 2026)
    refused(ROWS, {**circulante, "to_months": 24}, "label_months_mismatch")


def test_circulante_that_repeats_a_year_of_the_schedule_is_refused():
    text = HEAD + "2026 380 300\r\n2027 420 310\r\nCirculante 380 300\r\n"
    items = [bucket("2026 380 300", "2026", "380"), bucket("2027 420 310", "2027", "420"),
             bucket("Circulante 380 300", "Circulante", "380", months=(0, 12))]
    result = run(text, items)
    assert reasons(result) == ["period_given_twice"] and len(result.records["maturity_bucket"]) == 2


def test_a_gap_is_a_warning_and_changes_nothing():
    result = run(ROWS, [bucket("2027 420 310", "2027", "420"), bucket("2031 em diante 500 330", "2031 em diante", "500", last_year=None)])
    assert result.warnings == [("schedule_gap", "page 1, carrying: 2027 / 2031 em diante")]
    assert len(result.records["maturity_bucket"]) == 2


# Covenants


LIMITS = HEAD + (
    "Dívida líquida / EBITDA ≤ 3,50 2,10\r\nICSD ≥ 1,20 0,844\r\nCapital de terceiros ≤ 60% 48%\r\n"
    "manter patrimônio líquido não inferior a R$ 500 milhões em 2025\r\nLiquidez superior a US$ 90 milhões por mês\r\n"
    "Cobertura <= 2,0 2,0\r\nmedido em 2 (dois) trimestres, limite de 4,5 vezes\r\n"
)


def test_a_ratio_a_percentage_and_an_amount():
    ratio = kept(LIMITS, covenant("Dívida líquida / EBITDA ≤ 3,50 2,10", "3,50", "2,10"))
    assert (ratio.threshold, ratio.current_level, ratio.unit_factor) == (Decimal("3.50"), Decimal("2.10"), None)
    percent = kept(LIMITS, covenant("Capital de terceiros ≤ 60% 48%", "60", "48", level_unit="percent"))
    assert (percent.threshold, percent.current_level) == (60, 48)
    equity = kept(LIMITS, covenant("patrimônio líquido não inferior a R$ 500 milhões", "500", metric="equity", comparator=">=",
                                   level_unit="reais", unit="million", unit_as_written="milhões"))
    assert (equity.threshold, equity.threshold_as_written, equity.unit_basis) == (500_000_000, 500, "stated")
    assert kept(LIMITS, covenant("Cobertura <= 2,0 2,0", "2,0", "2,0")).current_level == 2


@pytest.mark.parametrize("item, reason", [
    (covenant("Dívida líquida / EBITDA ≤ 3,50 2,10", "3,00"), "threshold_not_in_quote"),
    (covenant("Dívida líquida / EBITDA ≤ 3,50 2,10", "3,50", "2,11"), "level_not_in_quote"),
    (covenant("Dívida líquida / EBITDA ≤ 3,50", "3,50", "2,10"), "level_not_in_quote"),
    (covenant("Dívida líquida / EBITDA ≤ 3,50 2,10", "3,50", "3,50"), "level_not_in_quote"),
    (covenant("Dívida líquida / EBITDA ≤ 3,50 2,10", "3,50", comparator=">="), "comparator_mismatch"),
    (covenant("Dívida líquida / EBITDA ≤ 3,50 2,10", "3,50", comparator="<"), "comparator_mismatch"),
    (covenant("Dívida líquida / EBITDA ≤ 3,50 2,10", "3,50", comparator="not_stated"), "comparator_mismatch"),
    (covenant("Dívida líquida / EBITDA ≤ 3,50 2,10", "3,50", level_unit="percent"), "level_unit_mismatch"),
    (covenant("ICSD ≥ 1,20 0,844", "1,20", "0,84", comparator=">="), "level_not_in_quote"),
    (covenant("ICSD ≥ 1,20 0,844", "1,20", "0,844", comparator=">="), "level_not_a_number"),
    (covenant("Capital de terceiros ≤ 60% 48%", "60"), "level_unit_mismatch"),
    (covenant("Capital de terceiros ≤ 60% 48%", "60", level_unit="reais", unit="thousand", unit_as_written="Em milhares de reais"), "level_unit_mismatch"),
    (covenant("patrimônio líquido não inferior a R$ 500 milhões", "500", level_unit="times"), "level_unit_mismatch"),
    (covenant("patrimônio líquido não inferior a R$ 500 milhões", "500", level_unit="reais", unit="thousand",
              unit_as_written="Em milhares de reais", comparator=">="), "unit_conflict"),
    (covenant("patrimônio líquido não inferior a R$ 500 milhões em 2025", "2025"), "level_unit_mismatch"),
    (covenant("Liquidez superior a US$ 90 milhões", "90", level_unit="reais", unit="million", unit_as_written="milhões"), "level_unit_mismatch"),
    (covenant("medido em 2 (dois) trimestres, limite de 4,5 vezes", "2"), "level_unit_mismatch"),
    (covenant("Dívida líquida / EBITDA ≤ 3,50 2,10", "3,50", metric="equity"), "contract"),
])
def test_a_wrong_limit_or_level_is_refused(item, reason):
    refused(LIMITS, item, reason)


def test_1_limit_read_in_2_ways_is_refused():
    item = covenant("Dívida líquida / EBITDA ≤ 3,50 2,10", "3,50", "2,10")
    result = run(LIMITS, [item, {**item, "metric": "net_debt_to_ebitda"}])
    assert result.records["covenant"] == [] and reasons(result) == ["number_already_used"] * 2


DIRECTIONS = (
    "Dívida líquida (xiii)/EBITDA (ii) não poderá ser superior a 3,5x 1,94\r\n"
    "Dívida Líquida / EBITDA (Bonds) Menor igual a 4,0 3,0 3,7\r\n"
    "O LAJIDA (EBITDA) ajustado não deve ser \r\ninferior a 2x as despesas com juros.\r\n"
    "O limite máximo do índice é 2,5x, entretanto\r\n"
    "EBITDA / Despesa Financeira Paga Igual ou superior a 2,35\r\n"
    "Alavancagem Limite: Até 4,75x\r\nÍndice mínimo de cobertura de juros de 3,00:1,00\r\n"
    "Dívida líquida ajustada / EBITDA Menor que 1,25 0,75\r\nAlavancagem de 5,5x no máximo\r\n"
    "relação entre passivo não circulante e capital inferior a 0,8\r\n"
    "O não atingimento do índice igual ou superior a 1,1 é informado\r\n"
    "Índice não deve ser superior a 3,1 1,9\r\nICSD maior que 1,4 1,8\r\n"
    "Índice anual Não atingido\r\nLiquidez Imediata superior a 0,9\r\n"
)


@pytest.mark.parametrize("quote, limit, right", [
    ("Dívida líquida (xiii)/EBITDA (ii) não poderá ser superior a 3,5x 1,94", "3,5", "<="),
    ("ser superior a 3,5x 1,94", "3,5", "<="),  # the quote leaves the negation out
    ("Dívida Líquida / EBITDA (Bonds) Menor igual a 4,0 3,0 3,7", "4,0", "<="),
    ("EBITDA) ajustado não deve ser inferior a 2x as despesas", "2", ">="),
    ("O limite máximo do índice é 2,5x", "2,5", "<="),
    ("EBITDA / Despesa Financeira Paga Igual ou superior a 2,35", "2,35", ">="),
    ("Alavancagem Limite: Até 4,75x", "4,75", "<="),
    ("Índice mínimo de cobertura de juros de 3,00", "3,00", ">="),
    ("Dívida líquida ajustada / EBITDA Menor que 1,25 0,75", "1,25", "<="),  # strict words do not refuse <=
    ("Dívida líquida ajustada / EBITDA Menor que 1,25 0,75", "1,25", "<"),
    ("Alavancagem de 5,5x no máximo", "5,5", "<="),
    ("passivo não circulante e capital inferior a 0,8", "0,8", "<="),
    ("Liquidez Imediata superior a 0,9", "0,9", ">="),
    ("ICSD maior que 1,4 1,8", "1,4", ">="),  # the negation is of the row above
    ("não atingimento do índice igual ou superior a 1,1", "1,1", ">="),
])
def test_the_comparator_comes_from_the_words(quote, limit, right):
    assert kept(DIRECTIONS, covenant(quote, limit, comparator=right)).comparator == right
    refused(DIRECTIONS, covenant(quote, limit, comparator=">=" if right[0] == "<" else "<="), "comparator_mismatch")


def test_a_direction_that_no_word_gives_is_refused():
    line = "relação Dívida Líquida /EBITDA, cujo limite contratual é de 4,25X"
    refused(line, covenant(line, "4,25"), "comparator_not_stated")
    # The words of the covenant above are of its own limit. A heading has no number.
    refused("Cobertura não inferior a 2,0x\r\n" + line, covenant(line, "4,25", comparator=">="), "comparator_not_stated")
    table = "Índice Limite máximo 2025\r\nDívida líquida / EBITDA 3,50 2,10\r\nDívida bruta / EBITDA 4,50 3,10\r\n"
    kept(table, covenant("Dívida bruta / EBITDA 4,50 3,10", "4,50", "3,10"))
    refused(table, covenant("Dívida bruta / EBITDA 4,50 3,10", "4,50", "3,10", comparator=">="), "comparator_mismatch")


def test_words_that_tell_a_breach_do_not_refuse_the_limit():
    line = "vencimento antecipado caso o índice Dívida líquida/EBITDA seja superior a 3,5x"
    assert kept(line, covenant(line, "3,5")).comparator == "<="
    refused(line, covenant(line, "3,5", comparator="not_stated"), "comparator_mismatch")


@pytest.mark.parametrize("text, quote, level", [
    ("o índice, cujo limite contratual é de 4,25X. Na data", "índice, cujo limite contratual é de 4,25X", None),
    ("Cobertura não inferior a 2,0x\r\ntem o limite (nota 15) de 4,25x", "tem o limite (nota 15) de 4,25x", None),
    ("Índice Limite 2025\r\nCobertura 1,50 2,00\r\nAlavancagem 4,25 3,10\r\n", "Alavancagem 4,25 3,10", "3,10"),
])
def test_a_limit_with_no_direction_is_kept_as_not_stated(text, quote, level):
    record = kept(text, covenant(quote, "4,25", level, comparator="not_stated"))
    assert (record.comparator, record.threshold) == ("not_stated", Decimal("4.25"))
    for guess in ("<=", ">="):
        refused(text, covenant(quote, "4,25", level, comparator=guess), "comparator_not_stated")


@pytest.mark.parametrize("text, quote, limit, reason", [
    ("o limite não deve superar 4,25x", "o limite não deve superar 4,25x", "4,25", "comparator_mismatch"),
    ("o limite não poderá ser superior a 4,25x do EBITDA", "4,25x do EBITDA", "4,25", "comparator_mismatch"),  # cut
    ("o limite do índice é de 4,25x no máximo", "o limite do índice é de 4,25x", "4,25", "comparator_mismatch"),
    ("Índice Limite máximo\r\nAlavancagem 4,25 3,10", "Alavancagem 4,25 3,10", "4,25", "comparator_mismatch"),
    ("caso exceda o limite de 4,25x", "caso exceda o limite de 4,25x", "4,25", "comparator_mismatch"),
    ("o índice é de 3,10x e o limite de 4,25x", "o índice é de 3,10x e o limite de 4,25x", "3,10", "limit_not_stated"),
    ("tem o limite de 4,25x. O descumprimento desse limite importa\r\nO índice é de 3,10x", "O índice é de 3,10x",
     "3,10", "limit_not_stated"),
    ("Limite: 4,25x\r\nA alavancagem é de 3,10x", "A alavancagem é de 3,10x", "3,10", "limit_not_stated"),
])
def test_a_false_not_stated_is_refused(text, quote, limit, reason):
    refused(text, covenant(quote, limit, comparator="not_stated"), reason)


def test_a_limit_with_a_decimal_point():
    text = ("Alavancagem Limite: Até 4.75x\r\nCapital de terceiros ≤ 60.5% 48,2%\r\nCobertura ≥ 1.25 no ano\r\n"
            "Saldo ≤ 7.123x\r\n")
    assert kept(text, covenant("Alavancagem Limite: Até 4.75x", "4.75")).threshold == Decimal("4.75")
    percent = kept(text, covenant("Capital de terceiros ≤ 60.5% 48,2%", "60.5", "48,2", level_unit="percent"))
    assert (percent.threshold, percent.current_level) == (Decimal("60.5"), Decimal("48.2"))
    for item, reason in (
        (covenant("Alavancagem Limite: Até 4.75x", "4.75", comparator=">="), "comparator_mismatch"),
        (covenant("Alavancagem Limite: Até 4.75x", "4.75", comparator="not_stated"), "comparator_mismatch"),
        (covenant("Alavancagem Limite: Até 4.75x", "4.7"), "threshold_not_in_quote"),
        (covenant("Alavancagem Limite: Até 4.75x", "4,75"), "threshold_not_in_quote"),
        (covenant("Alavancagem Limite: Até 4.75x", "4.75", level_unit="percent"), "level_unit_mismatch"),
        (covenant("Capital de terceiros ≤ 60.5% 48,2%", "60.5", "48.2", level_unit="percent"), "level_not_in_quote"),
        (covenant("Cobertura ≥ 1.25 no ano", "1.25", comparator=">="), "threshold_not_in_quote"),  # no "x" and no "%"
        (covenant("Saldo ≤ 7.123x", "7.12"), "threshold_not_in_quote"),
    ):
        refused(text, item, reason)
    refused(HEAD + "Banco Alfa CDI 4.75x", debt("Banco Alfa CDI 4.75x", "4.75"), "amount_not_a_number")


def test_a_limit_and_a_level_that_change_places_are_refused():
    refused(DIRECTIONS, covenant("(xiii)/EBITDA (ii) não poderá ser superior a 3,5x 1,94", "1,94", "3,5"), "limit_and_level_swapped")
    refused(LIMITS, covenant("Dívida líquida / EBITDA ≤ 3,50 2,10", "2,10", "3,50"), "limit_and_level_swapped")


# The retry


def test_the_retry_adds_and_never_removes():
    good, wrong = debt(BNDES, "300.000"), debt("Debêntures CDI + 1,50% a.a. 1.234.567 2.000.000 3.234.567", "3.234.568")
    first = run(PAGE, [good, wrong])
    assert reasons(first) == ["amount_not_in_quote"] and len(first.fixable(1)) == 1
    fixed = {**wrong, "amounts": ["3.234.567"]}
    result = run(PAGE, [good, wrong], [fixed, good])
    assert [record.amount_as_written for record in result.records["debt_line"]] == [300_000, 3_234_567]
    assert result.repeated == 1 and [(drop.attempt, drop.reason) for drop in result.drops] == [(1, "amount_not_in_quote")]


@pytest.mark.parametrize("second", [
    [],
    [debt(BNDES, "300.000", swapped_to_cdi=True)],
    [debt(BNDES, "50.000", "250.000", swapped_to_cdi=True)],
    [bucket("2027 420 310", "2027", "310"), bucket("2027 420 310", "2027", "420", amount_basis="undiscounted")],
    [covenant("Dívida líquida / EBITDA ≤ 3,50 2,10", "3,50", "2,10", metric="debt_to_equity")],
    [covenant("Dívida líquida / EBITDA ≤ 3,50 2,10", "3,50")],
])
def test_a_retry_that_contradicts_a_kept_fact_changes_nothing(second):
    text = PAGE + ROWS + LIMITS
    first = [debt(BNDES, "300.000"), bucket("2027 420 310", "2027", "420"), covenant("Dívida líquida / EBITDA ≤ 3,50 2,10", "3,50", "2,10")]
    assert run(text, first, second).records == run(text, first).records


def test_only_reasons_that_the_model_can_fix_go_back():
    text = LIMITS + "relação Dívida Líquida /EBITDA, cujo limite contratual é de 4,25X.\r\n"
    quote = "relação Dívida Líquida /EBITDA, cujo limite contratual é de 4,25X"
    honest, invented = covenant(quote, "4,25", comparator="not_stated"), covenant(quote, "4,25")
    result = run(text, [invented, bucket("2027 420 310", "2027")], [honest])
    assert reasons(result) == ["no_amount", "comparator_not_stated"]
    assert [drop.reason for drop in result.fixable(1)] == ["comparator_not_stated"]
    assert [record.comparator for record in result.records["covenant"]] == ["not_stated"]  # the retry is right
    assert REASONS["no_amount"] is False


# The real pages


UNIVERSE = {int(row["cd_cvm"]): row for row in csv.DictReader(open(UNIVERSE_CSV, encoding="utf-8", newline=""))}


def real(cd_cvm, *items):
    row = UNIVERSE[cd_cvm]
    return run(read_text(cd_cvm, PAGES_DIR), list(items), reference=date.fromisoformat(row["reference_date"]), filed=int(row["debt_brl"]))


def test_the_way_back_to_the_page_uses_the_normalization_of_the_first_extraction():
    for cd_cvm in UNIVERSE:
        for one in read_text(cd_cvm, PAGES_DIR):
            text = PageText(one.text_layer)
            assert text.plain == normalize(one.text_layer)
            for number in read_numbers(one.text_layer):
                assert one.text_layer[number.start:number.end] == number.raw


def test_true_facts_of_azul_pass():
    words = {"unit_as_written": "Em milhares de reais – R$"}
    line = "Empréstimos e financiamentos 23.059.604 27.492.023 13.811.356 13.470.438 210.229"
    flows = {"amount_basis": "undiscounted", "page": 63, **words}
    result = real(
        24112,
        debt("DIP – 2026 15,0% 23,1% (b) fev/26 - 9.390.624 - - - (588.089) 589.039 (95.266) - 298.553 9.594.861", "9.594.861",
             page=28, indexer="USD", currency="USD", instrument="DIP – 2026", stated_rate="15,0%", **words),
        debt("Debêntures (a) CDI + 4,0% 18,8% fev/31 841.858 - - - (210.379) (104.684) 134.564 - (9.635) 6.749 658.473",
             "658.473", page=28, instrument="Debêntures", stated_rate="CDI + 4,0%", **words),
        bucket("2026 13.783.259 1.211.585", "2026", "13.783.259", page=30, **words),
        bucket("Após 2029 2.237.976 3.614.248", "Após 2029", "2.237.976", page=30, last_year=None, starts_after_first_year=True, **words),
        bucket(line, "Até 1 ano", "13.811.356", months=(0, 12), **flows),
        bucket(line, "De 2 a 5 anos", "13.470.438", months=(12, 60), **flows),
        bucket(line, "Acima de 5 anos", "210.229", months=(60, None), **flows),
        covenant("(i) O saldo total de caixa no último dia do trimestre não seja inferior a R$1 bilhão.", "1", page=32, metric="cash",
                 metric_as_written="saldo total de caixa", comparator=">=", level_unit="reais", unit="billion", unit_as_written="bilhão"),
        covenant("(ii) alavancagem financeira menor ou igual a 6,5 em 2023; 5,0 em 2024 e 2025", "5,0", page=32),
    )
    assert result.drops == []


def test_true_facts_of_engie_pass_with_an_inferred_unit():
    line = "Empréstimos e financiamentos1 2.139.613 3.018.862 2.893.893 13.449.547 21.501.915 15.173.052"
    flows = {"page": 55, "amount_basis": "undiscounted", **UNSTATED}
    result = real(
        17329,
        debt("Scotiabank IV - 2,00% a.a. com swap para CDI + 1,35% a.a. Semestrais 07.2026 07.2026 555.814", "555.814", page=63,
             indexer="USD", currency="USD", swapped_to_cdi=True, lender="Scotiabank", stated_rate="2,00% a.a.", **UNSTATED),
        bucket(line, "Até 1 ano", "2.139.613", months=(0, 12), **flows),
        bucket(line, "De 2 a 3 anos", "3.018.862", months=(12, 36), **flows),
        bucket(line, "De 4 a 5 anos", "2.893.893", months=(36, 60), **flows),
        bucket(line, "Mais de 5 anos", "13.449.547", months=(60, None), **flows),
        covenant("(ii) Dívida bruta /Ebitda ≤ 4,5 (ii) 3,84", "4,5", "3,84", page=69),
        covenant("Comprometimento da capacidade de pagamento2 ≤ 70%", "70", page=69, level_unit="percent"),
    )
    assert result.drops == [] and result.inferred_factor == 1000
    assert result.records["debt_line"][0].amount_brl == 555_814_000


def test_true_facts_of_equatorial_pass():
    words = {"unit_as_written": "Valores expressos em milhares de reais"}
    result = real(
        20010,
        debt("IPCA de 0,96% a.a. até 11,00% a.a. 876.761 7.386.592 8.263.353", "8.263.353", page=74, indexer="IPCA", **words),
        bucket("Circulante 3.499.540 17%", "Circulante", "3.499.540", months=(0, 12), page=75, **words),
        bucket("2027 4.960.990 24%", "2027", "4.960.990", page=75, **words),
        bucket("De 2031 a 2048 8.519.017 41%", "De 2031 a 2048", "8.519.017", page=75, **words),
        covenant("1ª Dívida líquida/EBITDA: <= 4,5 2,1", "4,5", "2,1", page=77),
    )
    assert result.drops == []
    assert {one.period_basis for one in result.records["maturity_bucket"]} == {"calendar"}


def test_true_facts_of_sabesp_pass():
    line = "Total Geral 5.092.816 2.259.452 1.794.450 4.172.569 7.336.464 4.579.565 14.907.031 40.142.347"
    buckets = [bucket(line, label, amount, page=43, includes_leases=True) for label, amount in (
        ("2026", "5.092.816"), ("2030", "7.336.464"), ("2031", "4.579.565"), ("2031 até 2048", "14.907.031"))]
    result = real(
        14443, *buckets,
        debt("JICA 150.779 1.965.688 2.116.467", "2.116.467", page=41, indexer="OTHER_FX", currency="JPY", lender="JICA"),
        covenant("Dívida líquida em relação ao EBITDA ajustado deve ser menor ou igual a 3,50;", "3,50", page=47),
    )
    assert result.drops == [] and len(result.records["maturity_bucket"]) == 4


def test_the_prior_year_table_of_raizen_is_refused():
    line = "Empréstimos e financiamentos 6.675.237 2.216.479 15.982.686 28.533.315 53.407.717"
    result = real(25917, bucket(line, "Até 1 ano", "6.675.237", months=(0, 12), page=34))
    assert reasons(result) == ["prior_year_table"]
