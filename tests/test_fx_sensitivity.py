"""The FX-sensitivity extraction check and page search. No download, no model call."""
from src.extraction.sources import Section, locate_sensitivity_pages
from src.extraction.validate import validate_sensitivity

TEXT = "Análise de sensibilidade - câmbio. Dólar norte-americano Possível (25%) (1.234.567) 2.345.678"
SECTIONS = [{"location": "page 10", "text": TEXT}]


def item(**fields):
    base = {"currency": "USD", "scenario": "Possível (25%)", "rate_change_pct": 25.0,
            "effect_on_profit": -1234567.0, "effect_on_equity": None,
            "quote": "Dólar norte-americano Possível (25%) (1.234.567) 2.345.678"}
    return {**base, **fields}


def test_an_effect_must_be_a_number_of_its_quote():
    kept, dropped = validate_sensitivity({"scenarios": [item(), item(effect_on_profit=-999.0)]}, SECTIONS)
    assert len(kept) == 1 and dropped[0]["reason"] == "effect not in quote"


def test_a_row_with_no_effect_is_dropped():
    _, dropped = validate_sensitivity({"scenarios": [item(effect_on_profit=None)]}, SECTIONS)
    assert dropped[0]["reason"] == "no effect given"


def test_the_25_percent_is_not_read_as_an_amount():
    _, dropped = validate_sensitivity({"scenarios": [item(effect_on_profit=-25.0)]}, SECTIONS)
    assert dropped[0]["reason"] == "effect not in quote"


def test_pages_need_sensitivity_and_currency_words():
    pages = [Section("page 1", "Empréstimos em dólar e câmbio, sem análise."),
             Section("page 2", "Análise de sensibilidade de juros: CDI."),
             Section("page 4", "Análise de sensibilidade: real frente ao dólar."),
             Section("page 3", TEXT + " moeda estrangeira")]
    assert {p.location for p in locate_sensitivity_pages(pages)} == {"page 3", "page 4"}
