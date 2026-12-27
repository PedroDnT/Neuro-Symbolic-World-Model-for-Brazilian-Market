"""The run of a model on the obligations, and its score. A mock transport sits under the real SDK: no call leaves."""
import json
from decimal import Decimal

import httpx2
import pytest

from src.extraction_v2.cost import Ledger, Prices
from src.obligations import gold, run
from src.obligations.schemas import Obligations

MODEL = "mistralai/mistral-5-flash"
USIMINAS, KLABIN = 154757, 154693


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-0123456789")


def reading(id_doc, reader="A"):
    data = json.loads((gold.STORE / "readings" / str(id_doc) / f"{reader}.json").read_text(encoding="utf-8"))
    return {name: data[name] for name in Obligations.model_fields}


def endpoint(*replies):
    """Gives the replies in order and keeps the requests."""
    seen = []

    def answer(request):
        seen.append(json.loads(request.content)["messages"][1]["content"])
        return httpx2.Response(200, json={
            "model": MODEL, "provider": "Test", "usage": {"prompt_tokens": 10, "completion_tokens": 10, "cost": 0.001},
            "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps(replies[len(seen) - 1])}}]})

    return httpx2.Client(transport=httpx2.MockTransport(answer)), seen


def read(tmp_path, id_doc, *replies, cap="2"):
    http, seen = endpoint(*replies)
    status = run.read_filing(gold.filings()[id_doc], MODEL, tmp_path, Ledger(tmp_path / "ledger.json", cap),
                             Prices.load(gold.STORE.parent / "benchmark" / "prices.json"), http_client=http)
    return status, seen


def test_a_good_reply_needs_1_call_and_is_not_paid_twice(tmp_path):
    status, seen = read(tmp_path, USIMINAS, reading(USIMINAS))
    assert (status, len(seen)) == (("ok", None), 1)
    assert seen[0].count("=== page ") == 125
    assert read(tmp_path, USIMINAS)[0] == ("done before", None)


def test_the_retry_names_the_problem_and_keeps_what_was_proven(tmp_path):
    good = reading(USIMINAS)
    bad = json.loads(json.dumps(good))
    bad["items"][0]["amounts"] = ["1"]
    status, seen = read(tmp_path, USIMINAS, bad, {**good, "items": good["items"][:1], "lease_maturities": []})
    assert (status, len(seen)) == (("ok", None), 2)
    assert "item 0 (" in seen[1] and seen[1].startswith(seen[0])
    result = run.score(tmp_path)[MODEL.replace("/", "--")]
    assert result["differences"].get(str(USIMINAS)) is None
    assert result["cost_usd"] == Decimal("0.002") and str(USIMINAS) not in map(str, result["failed"])


def test_the_cap_stops_before_a_call(tmp_path):
    (status, stop), seen = read(tmp_path, USIMINAS, reading(USIMINAS), cap="0.0001")
    assert type(stop).__name__ == "BudgetExceeded" and seen == []


def test_the_key_scores_1_against_itself_and_a_reader_scores_below(tmp_path):
    for reader in gold.READERS:
        for id_doc in gold.filings():
            path = tmp_path / reader / f"{id_doc}.json"
            path.parent.mkdir(exist_ok=True)
            path.write_text(json.dumps({"status": "ok", "calls": [{"cost_usd": "0", "value": reading(id_doc, reader)}]}))
    result = run.score(tmp_path)
    for one in result.values():
        assert one["failed"] == [] and one["lease_maturities"]["f1"] == 1 and 0.9 < one["facts"]["f1"] < 1
    # Reader A gave the sentence of Klabin that the key accepts in place of the balance.
    assert "facts" in result["A"]["differences"][str(KLABIN)]
    assert not any(fact[0] == "supplier_finance" for fact in result["A"]["differences"][str(KLABIN)]["facts"]["missing"])


def test_a_pair_needs_the_same_value_except_for_1_percent_of_a_maturity():
    lease = ("lease_maturity", "undiscounted", "calendar", 2026, 2026)
    parts = run.pair({("lease", "balance", "100"), (*lease, "1000")}, {("lease", "balance", "101"), (*lease, "1010")})
    assert (len(parts["right"]), len(parts["wrong"]), len(parts["missing"])) == (1, 1, 1)
    skipped = run.pair(set(), {("other", "balance", "5")}, aside=[("other", "balance", "5")])
    assert not skipped["wrong"] and not skipped["right"]


def test_the_interval_holds_the_value_and_is_a_point_when_all_companies_are_equal():
    from src.obligations.interval import interval

    assert interval([(8, 2, 8, 2)] * 5, 200) == {name: [0.8, 0.8, 0.8] for name in ("precision", "recall", "f1")}
    mixed = interval([(9, 0, 9, 1), (2, 6, 2, 8), (5, 1, 5, 0)], 500)
    assert all(low < value < high for value, low, high in mixed.values())


def test_the_facts_of_all_models_use_the_set_aside_list_like_those_of_1_model():
    from src.obligations.interval import intervals
    from src.obligations.run import together

    store, out = gold.STORE.parent / "obligations_new", gold.STORE.parent / "benchmark_obligations_new"
    precision, recall, _ = (one[0] for one in intervals(out, store)["all models"]["facts"].values())
    both = together(out, store)["all"]
    assert (round(float(both["precision"]), 3), round(float(both["recall"]), 3)) == (precision, recall)
