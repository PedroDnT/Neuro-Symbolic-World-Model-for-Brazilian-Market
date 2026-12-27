"""The score command on invented reports. 2 reports of the layout of Oliveira Trust have 10 facts each."""
import json

import pytest

from src.trustee import read, score
from tests.test_trustee_readers import fixture, make_store

NAMES = {"instrument": "instruments", "covenant_test": "covenant_tests", "rating_claim": "rating_claims"}


@pytest.fixture
def gold(tmp_path):
    """The answer key of 2 reports, equal to what the readers give. A test changes it before it calls the command."""
    keys = ["P1_1", "P2_1"]
    text = fixture("oliveira_trust")
    store = make_store(tmp_path / "store", [(key, "Oliveira Trust", "gold", text) for key in keys])
    tables, _ = read.read_reports(store, keys)
    return {key: {"report": key, **{
        name: [{"page": None, **row, "agency": row.get("agency_name")} for row in tables[table]
               if row["source_id"] == key[:2]]
        for table, name in NAMES.items()}} for key in keys}


@pytest.fixture
def run(tmp_path, capsys):
    """The exit code of the command and what it prints."""
    def command(gold, minimum="0.95"):
        settled = tmp_path / "gold/settled"
        settled.mkdir(parents=True, exist_ok=True)
        for key, content in gold.items():
            (settled / f"{key}.json").write_text(json.dumps(content), encoding="utf-8")
        code = score.main([str(tmp_path / "gold"), "--reports", str(tmp_path / "store"), "--min-precision", minimum])
        printed = capsys.readouterr()
        return code, printed.out + printed.err
    return command


def scores(printed, name):
    found = next(line for line in printed.splitlines() if line.startswith(name))
    return found.split("precision ")[1].split()[0], found.split("recall ")[1].split()[0]


def test_all_right(gold, run):
    code, printed = run(gold, "1")
    assert code == 0
    assert scores(printed, "all facts") == ("20/20", "20/20")
    assert scores(printed, "instrument") == ("6/6", "6/6")
    assert scores(printed, "covenant_test") == ("6/6", "6/6")
    assert scores(printed, "rating_claim") == ("8/8", "8/8")
    assert scores(printed, "Oliveira Trust (2)") == ("20/20", "20/20")
    assert "reports with no wrong fact: 2/2" in printed
    assert "wrong or missing facts: 0" in printed
    assert printed.splitlines()[-1].startswith("PASS")


def test_a_wrong_value_is_listed_and_exactly_the_minimum_passes(gold, run):
    gold["P1_1"]["covenant_tests"][0]["level"] = 2.16
    code, printed = run(gold)
    assert code == 0
    assert scores(printed, "all facts") == ("19/20", "19/20")
    assert "reports with no wrong fact: 1/2" in printed
    assert "WRONG P1_1 covenant_test: EXMP17, net_debt_to_ebitda, Dívida líquida/EBITDA, 2025-12-31" in printed
    assert "given: state read, comparator <=, limit_value 3.25, level 2.15, level_unit times (page 3)" in printed
    assert "gold:  state read, comparator <=, limit_value 3.25, level 2.16, level_unit times (page 3)" in printed
    assert run(gold, "0.9500001")[0] == 1


def test_below_the_minimum_fails(gold, run):
    gold["P1_1"]["instruments"][0]["isin"] = None
    gold["P2_1"]["rating_claims"][0]["rating_date"] = "2025-06-10"
    code, printed = run(gold)
    assert code == 1
    assert scores(printed, "all facts") == ("18/20", "18/20")
    assert printed.splitlines()[-1].startswith("FAIL")


def test_a_fact_that_the_gold_does_not_have_is_wrong(gold, run):
    del gold["P1_1"]["instruments"][0]
    code, printed = run(gold, "1")
    assert code == 1
    assert scores(printed, "all facts") == ("19/20", "19/19")
    assert "WRONG P1_1 instrument: EXMP17" in printed and "gold:  no such fact" in printed


def test_a_fact_that_the_readers_do_not_give_is_missing(gold, run):
    gold["P1_1"]["instruments"].append({**gold["P1_1"]["instruments"][0], "asset_code": "EXMP99"})
    code, printed = run(gold, "1")
    assert code == 0
    assert scores(printed, "all facts") == ("20/20", "20/21")
    assert "MISSING P1_1 instrument: EXMP99" in printed and "given: no such fact" in printed


def test_another_key_is_1_wrong_and_1_missing_fact(gold, run):
    gold["P1_1"]["covenant_tests"][0]["period_end"] = "2025-09-30"
    _, printed = run(gold)
    assert scores(printed, "all facts") == ("19/20", "19/20")
    assert "WRONG P1_1" in printed and "MISSING P1_1" in printed


def test_a_repeated_fact_is_right_only_once():
    row = {"asset_code": "EXMP11", "isin": None, "issue": "1", "series": "1", "page": 1}
    pairs = score.match("instrument", "P1_1", [row, row], [row])
    assert [pair.right for pair in pairs] == [True, False]
    pairs = score.match("instrument", "P1_1", [row | {"issue": "2"}, row], [row])
    assert sorted(pair.right for pair in pairs) == [False, True]


def test_other_metrics_are_matched_by_name_and_spaces_and_case_do_not_count():
    row = {"asset_code": "EXMP11", "state": "read", "metric": "other", "metric_as_written": "Índice A", "page": 1,
           "period_end": "2025-12-31", "comparator": ">=", "limit_value": 1, "level": 2.0, "level_unit": "times"}
    second = row | {"metric_as_written": "Índice B", "level": 3}
    same = [second | {"metric_as_written": "ÍNDICE  B"}, row | {"level": 2}]
    assert [pair.right for pair in score.match("covenant_test", "P1_1", [row, second], same)] == [True, True]
    named = [one | {"metric": "equity"} for one in (row, second)]
    assert not any(pair.right for pair in score.match("covenant_test", "P1_1", named, [row, second]))


def test_a_picture_fact_is_not_in_the_recall(gold, run):
    gold["P1_1"]["instruments"].append(
        {**gold["P1_1"]["instruments"][0], "asset_code": "EXMP99", "picture": True, "quote": None})
    _, printed = run(gold)
    assert scores(printed, "all facts") == ("20/20", "20/20")
    assert "facts in a picture, not in the recall: 1, found 0" in printed
    assert "MISSING P1_1 instrument: EXMP99, in a picture" in printed


def test_states_and_unscored_fields_are_printed_apart(gold, run):
    covenants = gold["P1_1"]["covenant_tests"]
    covenants[0]["index_owner"] = "guarantor"
    covenants[2]["state"] = "not_in_document"  # the readers say no_covenant: a fact that the gold does not have
    _, printed = run(gold)
    assert scores(printed, "covenant_test") == ("5/6", "5/5")
    assert "covenant_test no_covenant: given 2, gold 1, on both sides 1" in printed
    assert "covenant_test not_in_document: given 0, gold 1, on both sides 0, not in the scores" in printed
    assert "index_owner: 3/4" in printed and "result_as_printed: 4/4" in printed


def test_no_fact_at_all_fails(tmp_path, gold, run):
    (tmp_path / "store").rename(tmp_path / "old")
    make_store(tmp_path / "store", [(key, "Oliveira Trust", "gold", "Outro documento") for key in gold])
    code, printed = run(gold, "0")
    assert code == 1
    assert scores(printed, "all facts") == ("0/0", "0/20")
    assert "2 with a layout that the readers do not know" in printed
    assert "reports with no wrong fact: 0/2" in printed


def test_a_gold_set_that_is_not_complete_gives_no_score(gold, run):
    del gold["P2_1"]
    code, printed = run(gold)
    assert code == 1
    assert "no score" in printed and "PASS" not in printed


def test_an_unknown_state_gives_no_score(gold, run):
    gold["P1_1"]["covenant_tests"][0]["state"] = "stated"
    code, printed = run(gold)
    assert code == 1 and "unknown state" in printed
