"""A debt note is kept whole, from its heading to the next numbered heading. No download."""
import pytest

from src.pages.locate import MAX_NOTE_PAGES, debt_notes, locate, page_hits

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
