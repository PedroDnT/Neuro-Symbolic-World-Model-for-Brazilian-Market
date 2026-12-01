"""The FX-sensitivity extraction check and page search. No download, no model call."""
import pandas as pd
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


def test_the_older_tasks_use_the_version_received_by_the_information_date(monkeypatch):
    from src.extraction import pipeline, sources
    index = pd.DataFrame({"cd_cvm": [1, 1, 2], "version": [1, 2, 1], "DT_REFER": "2014-12-31",
                          "DT_RECEB": ["2015-03-20", "2015-08-01", "2015-06-10"],
                          "ID_DOC": ["a", "b", "c"], "LINK_DOC": ["la", "lb", "lc"]})
    monkeypatch.setattr(sources, "_index", lambda doc, year: index)
    assert sources.document_link("dfp", 2014, 1, "2015-04-30")["id_doc"] == "a"  # version 2 came later
    assert sources.document_link("dfp", 2014, 2, "2015-04-30")["id_doc"] == "c"  # none by then: the first
    assert sources.document_link("dfp", 2014, 1)["id_doc"] == "b"
    task = pipeline.TASKS["fx_sensitivity_2019"]
    assert task["year"] == 2019 and task["received_by"] == "2020-05-31"
    assert "2019 financial statements" in task["instructions"] and "2024" not in task["instructions"]


def test_a_scenario_table_without_the_word_sensitivity_is_found():
    page = Section("DFP 2014, page 114", "Dólar (perda) (73.875) (1.676.885) Para o cenário provável em moeda estrangeira foi considerada a taxa de câmbio média")
    other = Section("DFP 2014, page 2", "Balanço patrimonial")
    assert locate_sensitivity_pages([other, page]) == [page]
