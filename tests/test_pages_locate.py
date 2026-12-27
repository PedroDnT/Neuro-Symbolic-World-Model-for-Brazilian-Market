"""A debt note is kept whole, from its heading to the next numbered heading. No download."""
import pytest

from src.pages import cache, collect
from src.pages.locate import MAX_NOTE_PAGES, debt_notes, locate, main, other_debt_hits, page_hits
from src.pages.packages import package_path
from tests.fixtures.pages.make import package, pdf

HIT, PROSE = "Vencimento antecipado", "Texto"
DEBT = "16. Empréstimos, financiamentos e debêntures\nCDI + 1,5% a.a."
# Rows of a table of issues that runs over the page end. It has no debt word in the plural.
ROWS = "Emissão Valor Principal\nNorte IPCA + 7,75% 7° Emissão 1.100.000 Em outubro de 2045\ntodo o período de financiamento."
SCHEDULE = "Cronograma dos empréstimos\n2027 1\n2028 2\n2029 3"


def test_a_continuation_page_with_no_debt_word_is_kept_inside_the_debt_note():
    assert page_hits(ROWS, 2025) == []
    pages = [PROSE, DEBT, PROSE, ROWS, ROWS, ROWS, SCHEDULE, "17. Conciliação dos passivos", PROSE, PROSE]
    located = locate(pages, 2025)
    assert list(located) == [2, 3, 4, 5, 6, 7, 8]
    assert located[4] == located[5] == located[6] == ["note"]


def test_a_gap_page_of_another_note_stays_out():
    # Page 4 is between 2 kept pages, but the debt note ended on page 2.
    pages = [PROSE, DEBT + "\n17. Fornecedores\nTexto", PROSE, ROWS, HIT]
    assert set(locate(pages, 2025)) == {2, 3, 5}


def test_a_gap_page_outside_a_debt_note_is_kept_only_when_it_holds_a_debt_word():
    assert locate([HIT, PROSE, "Debêntures", PROSE, HIT], 2025)[3] == ["between"]
    assert set(locate([HIT, PROSE, PROSE, PROSE, HIT], 2025)) == {1, 2, 5}


@pytest.mark.parametrize("heading, following", [
    ("16. Empréstimos e financiamentos", "17. Fornecedores"),
    ("16 EMPRÉSTIMOS E FINANCIAMENTOS", "17 FORNECEDORES"),
    ("NOTA 16 - EMPRÉSTIMOS", "NOTA 17 - FORNECEDORES"),
    ("NOTA 16. INSTRUMENTOS DE DÍVIDA", "NOTA 17. CONCESSÕES A PAGAR"),
    ("( 16 ) EMPRÉSTIMOS E FINANCIAMENTOS", "( 17 ) FORNECEDORES"),
    ("(16) DEBÊNTURES", "(17) FORNECEDORES"),
    ("5.4 Empréstimos", "5.5 Arrendamento"),
    ("5.4 Debêntures", "6. Fornecedores"),
])
def test_the_heading_styles_of_the_notes(heading, following):
    inside = "16.1 Detalhe\n17 2.000 3.000\n17,5% a.a.\n5.4.1 Detalhe"  # no line of it is the next heading
    note, = debt_notes([PROSE, heading, inside, following])
    assert (note.first, note.last, note.heading, note.next_heading) == (2, 4, heading, following)


def test_a_table_of_contents_does_not_keep_the_pages_after_it():
    contents = "16. Empréstimos ........ 40\n17. Fornecedores ........ 45"
    assert set(locate([contents, PROSE, PROSE, PROSE, HIT], 2025)) == {1, 2, 5}


def test_a_note_with_no_end_adds_no_page():
    far = [DEBT] + [PROSE] * MAX_NOTE_PAGES + ["17. Fornecedores"]
    for pages in ([DEBT, PROSE, PROSE, PROSE], far):
        assert debt_notes(pages)[0].last is None
        assert set(locate(pages, 2025)) == {1, 2}


def test_a_page_of_the_note_without_text_is_not_kept():
    assert set(locate([DEBT, PROSE, " \r\n", ROWS, "17. Fornecedores"], 2025)) == {1, 2, 4, 5}


def test_a_footnote_with_a_number_in_parentheses_is_not_a_heading():
    footnotes = "(2) Debêntures: emitidas pelas controladas\n(3) Empréstimos e contas a receber"
    assert debt_notes([footnotes]) == []
    # Neither a footnote nor a heading of the other style ends the note.
    note, = debt_notes(["( 16 ) EMPRÉSTIMOS", "(17) Valor em reais\n17 FORNECEDORES", "( 17 ) FORNECEDORES"])
    assert note.last == 3
    note, = debt_notes(["16. Empréstimos", "(17) FORNECEDORES", "17. Fornecedores"])
    assert note.last == 3


@pytest.mark.parametrize("contents", [
    "( 16 ) EMPRÉSTIMOS ............ 40\n( 17 ) FORNECEDORES ............ 45",
    "16. Empréstimos 40\n17. Fornecedores 45",
    "\n".join(f"{number}. {'Empréstimos' if number == 16 else 'Outra nota'}" for number in range(1, 25)),
])
def test_a_line_of_the_table_of_contents_is_marked(contents):
    assert [(note.last, note.in_contents) for note in debt_notes([contents])] == [(1, True)]
    assert debt_notes(["16. Empréstimos e financiamentos", "17. Fornecedores"])[0].in_contents is False


CONTENTS = ["16. Empréstimos ........ 2", "17. Fornecedores ........ 9"]


@pytest.mark.parametrize("pages, code", [
    ([CONTENTS, ["16. Empréstimos"], ["Texto"], ["17. Fornecedores"]], 0),
    ([CONTENTS, ["37.3 Empréstimos"], ["Texto"]], 1),  # the end is not found
    ([CONTENTS, ["Texto"]], 1),
    ([["Empréstimos com vencimento antecipado"]], 1),
])
def test_the_command_needs_a_debt_note_with_a_known_end(tmp_path, monkeypatch, capsys, pages, code):
    monkeypatch.setenv("ROUND1_CACHE", str(tmp_path / "cache"))
    monkeypatch.setattr(cache, "PAGES_DIR", tmp_path / "pages")
    company = {
        "cd_cvm": 1, "name": "TESTE", "id_doc": "77", "version": 1, "received": "2026-03-01",
        "reference_date": "2025-12-31", "link": "",
    }
    monkeypatch.setattr(collect, "load_universe", lambda: [company])
    package(package_path(1, "77"), [("412", "n.pdf", pdf(pages))])
    collect.collect([company], tmp_path / "pages")
    assert main() == code
    assert ("no debt note with a known end" in capsys.readouterr().out) == bool(code)


def test_the_page_that_says_the_unit_of_the_notes_is_kept_when_no_other_kept_page_says_it():
    for says in ("(Em milhares de\nreais, exceto quando indicado)", "arredondados para o milhar mais próximo"):
        assert locate([PROSE, says, says, PROSE, HIT], 2025) == {2: ["unit"], 5: ["covenant"]}
    assert set(locate([PROSE, "Em milhões de reais", PROSE, PROSE, HIT + " em milhares de reais"], 2025)) == {5}
    # No page about debt: nothing to give a unit to.
    assert locate([PROSE, "Em milhares de reais"], 2025) == {}


def test_an_amount_and_1_column_do_not_say_the_unit_of_the_notes():
    pages = ["captou R$ 5 milhões de reais", "Quantidade em milhares de ações", "Exposição (R$ mil)", PROSE, PROSE, HIT]
    assert set(locate(pages, 2025)) == {6}


# Debt outside the loan note. Its facts are often 1 sentence and not a table.
AMOUNTS = "Saldo 1.111 2.222 3.333 4.444 5.555 6.666 7.777 8.888"


@pytest.mark.parametrize("rule, text", [
    ("supplier_finance", "O saldo de faturas incluídas no Risco Sacado era de R$ 5.486.761 no Consolidado"),
    ("supplier_finance", "Títulos a pagar – Forfaiting 570.111 864.103"),
    ("supplier_finance", "Fornecedores - Convênios 990.000 938.000"),
    # The name of the operation is not printed: only its description, and the balance some sentences later.
    ("supplier_finance", "A Companhia assinou convênio de ordens de pagamento a seus\r\nfornecedores, que podem antecipar "
     "os valores por meio de cessão de crédito. " + "Os prazos não mudam. " * 30 + "O saldo é de R$2.010.718."),
    ("receivables_sold", "foram realizadas operações de desconto de recebíveis no montante de R$ 12.157.012"),
    ("receivables_sold", "o saldo de cessão de direitos creditórios é de R$10.601"),
    ("share_financing", "Total return swap com valor de referência de R$ 2.488.636"),
    ("share_repurchase", "Obrigação de recompra de ações de controlada 3.840.000"),
    ("acquisition_payable", "Valor a pagar referente a aquisição de empresas 1.269 3.630"),
    ("acquisition_payable", "Contraprestação contingente (i) - (247.760)"),
    ("guarantee", "o saldo das fianças bancárias contratadas foi de R$ 2.563.286"),
    ("shareholder_loan", "Mútuo com acionista não controlador 1.040.000"),
])
def test_a_sentence_about_debt_outside_the_loan_note_keeps_its_page(rule, text):
    assert rule in other_debt_hits(text)
    # The page alone is kept: it does not pull in the page after it.
    assert set(locate([PROSE, text, PROSE, PROSE], 2025)) == {2}


@pytest.mark.parametrize("text", [
    "A Companhia não tem operações de risco sacado.",  # no amount
    "Fornecedores 2.110.382 1.990.404",
    "Ativo de direito de uso 1.111 2.222",
    "A Companhia avalia seus contratos de arrendamento. Os arrendamentos de curto prazo são despesa.",
])
def test_a_page_with_no_such_debt_or_no_amount_stays_out(text):
    assert other_debt_hits(text) == []


def test_a_lease_liability_table_is_kept():
    assert other_debt_hits(f"Passivo de arrendamento\r\n{AMOUNTS}\r\nPagamento de arrendamentos\r\nNovos contratos") == ["lease"]


@pytest.mark.parametrize("heading, following", [
    ("20.5 Arrendamentos – Notes\r\n", "21. Fornecedores"),
    ("14.2 Passivo de arrendamento\r\n", "15 FORNECEDORES"),
    ("(18) ARRENDAMENTOS\r\n", "(19) FORNECEDORES"),
])
def test_a_lease_note_is_kept_whole_but_only_its_pages_with_a_table(heading, following):
    policy = "Os arrendamentos são reconhecidos na data de início."
    rows = f"Os montantes dos contratos de arrendamento são:\r\n{AMOUNTS}"
    located = locate([PROSE, heading + AMOUNTS, policy, rows, following, rows], 2025)
    assert set(located) == {2, 4}
    assert located[4] == ["lease_note"]


def test_a_lease_line_of_the_table_of_contents_keeps_no_page():
    pages = ["18. Arrendamentos ........ 40\n19. Fornecedores ........ 45", f"arrendamento {AMOUNTS}"]
    assert locate(pages, 2025) == {}


def test_the_new_rules_only_add_pages():
    unit = "Em milhares de reais"
    lease = f"Passivo de arrendamento {AMOUNTS} arrendamentos movimentação. {unit}"
    # The page that gives the unit of the debt pages stays, although the lease page also says the unit.
    located = locate([PROSE, unit, PROSE, HIT, PROSE, PROSE, lease], 2025)
    assert located == {2: ["unit"], 4: ["covenant"], 5: ["next"], 7: ["lease"]}
    # With no debt page, the unit is still found for the new page.
    assert locate([unit, PROSE, "Risco sacado 5.486.761"], 2025) == {1: ["unit"], 3: ["supplier_finance"]}
    # A page that both kinds of rule keep names both.
    assert locate([f"{HIT}. Risco sacado 5.486.761. {unit}"], 2025) == {1: ["covenant", "supplier_finance"]}
