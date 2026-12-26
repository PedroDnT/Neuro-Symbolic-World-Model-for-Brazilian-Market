"""The spending cap and the model client of extractor v2. No network: a mock transport sits
under the real SDK, so the tests read the request that would leave the machine."""
import base64
import json
import multiprocessing
import os
import struct
import threading
import traceback
from decimal import Decimal
from enum import Enum

import httpx2  # the HTTP layer of the openai SDK 3.x
import pytest
from pydantic import BaseModel

from src.extraction_v2.client import OVERHEAD_TOKENS, CallFailed, Client, IncompleteReply, InvalidReply, MissingKey, Reply
from src.extraction_v2.cost import (
    BudgetExceeded,
    CostAboveReservation,
    Ledger,
    LedgerError,
    PriceError,
    Prices,
    image_token_bound,
    text_token_bound,
)

KEY = "sk-test-0123456789"
OTHER = "https://llm.example.com/v1"


def entry(model, **pricing):
    overrides = pricing.pop("overrides", None)
    prices = dict(pricing, **({"overrides": overrides} if overrides else {}))
    return {
        "id": model,
        "context_length": 1048576,
        "top_provider": {"max_completion_tokens": 943718},
        "supported_parameters": ["max_tokens", "reasoning", "structured_outputs"],
        "architecture": {"input_modalities": ["text", "image"]},
        "pricing": prices,
    }


MODELS = {"data": [
    entry("plain", prompt="0.0000003", completion="0.0000012", input_cache_read="0.000000006"),
    entry("tiers", prompt="0.000008", completion="0.00004", input_cache_write="0.00001", web_search="0.01",
          overrides=[{"min_prompt_tokens": 272000, "prompt": "0.000016", "completion": "0.00006",
                      "input_cache_write": "0.00002"}]),
    entry("hours", prompt="0.000000075", completion="0.0000003",
          overrides=[{"utc_start": 100, "utc_end": 1500, "prompt": "0.00000015", "completion": "0.0000006"}]),
    entry("vision", prompt="0.000001", completion="0.000002", image="0.000003", request="0.01",
          internal_reasoning="0.000005"),
    entry("router", prompt="-1", completion="-1"),
    entry("no-completion", prompt="0.000001"),
    entry("strange", prompt="0.000001", completion="0.000001", surcharge="0.5"),
    dict(entry("text-only", prompt="0.000001", completion="0.000001"), supported_parameters=["max_tokens"],
         architecture={"input_modalities": ["text"]}),
]}


class Unit(str, Enum):
    brl = "BRL"
    usd = "USD"


class Line(BaseModel):
    lender: str | None
    amount: str
    unit: Unit | None = None


class Lines(BaseModel):
    lines: list[Line]
    note: str | None = None


GOOD = '{"lines": [{"lender": null, "amount": "1.234", "unit": "BRL"}], "note": null}'


def body(content=GOOD, *, finish="stop", usage=None, message=None, **top):
    usage = {"prompt_tokens": 100, "completion_tokens": 10, "cost": 0.00125} if usage is None else usage
    return {"id": "x", "model": "plain-20261221", "provider": "Acme", "usage": usage,
            "choices": [{"index": 0, "finish_reason": finish,
                         "message": message or {"role": "assistant", "content": content}}], **top}


class Endpoint:
    """Answers each request with `answer` and keeps what was sent."""

    def __init__(self, answer):
        self.answer, self.requests = answer, []

    def __call__(self, request):
        self.requests.append(request)
        answer = self.answer(request) if callable(self.answer) else self.answer
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, httpx2.Response) else httpx2.Response(200, json=answer)

    @property
    def sent(self):
        return json.loads(self.requests[-1].content)


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", KEY)

    def build(answer=None, *, model="plain", cap="10", **options):
        endpoint = Endpoint(body() if answer is None else answer)
        ledger = Ledger(tmp_path / "ledger.json", cap)
        http = httpx2.Client(transport=httpx2.MockTransport(endpoint))
        options = {"max_output_tokens": 1000, **options}
        return Client(model, ledger, Prices(MODELS), http_client=http, **options), endpoint, ledger

    return build


def png(path, width=1240, height=1754):
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", width, height) + b"rest")
    return path


def last(ledger):
    return ledger.entries()[-1]


# --- the cap -------------------------------------------------------------------------------


def test_a_call_that_could_pass_the_cap_is_never_sent(make):
    client, endpoint, ledger = make(cap="0.0012")  # the output limit alone costs 0.0012
    with pytest.raises(BudgetExceeded):
        client.extract(Lines, "read", "text")
    assert endpoint.requests == [] and ledger.entries() == []
    assert ledger.spent_usd == ledger.reserved_usd == 0


def test_the_cap_itself_can_be_reached_but_not_passed(tmp_path):
    ledger = Ledger(tmp_path / "l.json", "1.00")
    first = ledger.reserve(Decimal("0.6"), method="extract", model="m")
    second = ledger.reserve(Decimal("0.4"), method="extract", model="m")
    with pytest.raises(BudgetExceeded):
        ledger.reserve(Decimal("0.000001"), method="extract", model="m")
    ledger.settle(first, Decimal("0.1"), "reported")
    ledger.settle(second, Decimal("0.4"), "worst_case")
    ledger.reserve(Decimal("0.5"), method="extract", model="m")
    assert (ledger.spent_usd, ledger.reserved_usd) == (Decimal("0.5"), Decimal("0.5"))


def test_threads_cannot_pass_the_cap_together(tmp_path):
    ledger, taken = Ledger(tmp_path / "l.json", 1), []

    def work():
        for _ in range(5):
            try:
                taken.append(ledger.reserve(Decimal("0.1"), method="extract", model="m"))
            except BudgetExceeded:
                pass

    threads = [threading.Thread(target=work) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(taken) == 10 and ledger.reserved_usd == 1


def _reserve_many(path, start, results):
    ledger, count = Ledger(path, 1), 0
    start.wait()
    for _ in range(8):
        try:
            ledger.reserve(Decimal("0.1"), method="extract", model="m")
            count += 1
        except BudgetExceeded:
            pass
    results.put(count)


def test_processes_cannot_pass_the_cap_together(tmp_path):
    context = multiprocessing.get_context("spawn")
    start, results = context.Barrier(3), context.Queue()
    workers = [context.Process(target=_reserve_many, args=(tmp_path / "l.json", start, results)) for _ in range(3)]
    [w.start() for w in workers]
    counts = [results.get(timeout=60) for _ in workers]
    [w.join() for w in workers]
    assert sum(counts) == 10


def _reserve_and_die(path):
    Ledger(path, 1).reserve(Decimal("0.7"), method="extract", model="m")
    os._exit(1)


def test_a_reservation_of_a_crashed_process_keeps_counting(tmp_path):
    worker = multiprocessing.get_context("spawn").Process(target=_reserve_and_die, args=(tmp_path / "l.json",))
    worker.start()
    worker.join()
    ledger = Ledger(tmp_path / "l.json", 1)
    assert ledger.reserved_usd == Decimal("0.7")
    with pytest.raises(BudgetExceeded):
        ledger.reserve(Decimal("0.4"), method="extract", model="m")


# --- the ledger file -----------------------------------------------------------------------


@pytest.mark.parametrize("damage", [
    "", "{", "[]", '{"version": 1}',
    '{"version": 1, "total_usd": "0", "calls": [{"cost_usd": "3"}], "reservations": {}}',
    '{"version": 1, "total_usd": "-3", "calls": [{"cost_usd": "-3"}], "reservations": {}}',
    '{"version": 1, "total_usd": "NaN", "calls": [{"cost_usd": "NaN"}], "reservations": {}}',
])
def test_a_ledger_that_cannot_be_read_is_an_error(tmp_path, damage):
    path = tmp_path / "l.json"
    path.write_text(damage)
    with pytest.raises(LedgerError):
        Ledger(path, 10)
    assert path.read_text() == damage


def test_a_ledger_that_disappears_is_an_error(tmp_path):
    ledger = Ledger(tmp_path / "l.json", 10)
    (tmp_path / "l.json").unlink()
    with pytest.raises(LedgerError):
        ledger.reserve(Decimal("0.1"), method="extract", model="m")


def test_the_ledger_file_holds_money_as_text_and_survives_a_restart(make, tmp_path):
    client, _, _ = make()
    client.extract(Lines, "read", "text")
    stored = json.loads((tmp_path / "ledger.json").read_text())
    (call,) = stored["calls"]
    assert stored["total_usd"] == call["cost_usd"] == "0.00125"
    assert (call["method"], call["model"], call["basis"]) == ("extract", "plain", "reported")
    assert (call["input_tokens"], call["output_tokens"]) == (100, 10) and call["time"]
    assert stored["reservations"] == {}
    assert Ledger(tmp_path / "ledger.json", 10).spent_usd == Decimal("0.00125")


def test_a_reservation_is_settled_once(tmp_path):
    ledger = Ledger(tmp_path / "l.json", 10)
    call = ledger.reserve(Decimal("1"), method="extract", model="m")
    ledger.settle(call, Decimal("1"), "worst_case")
    with pytest.raises(LedgerError):
        ledger.settle(call, Decimal("1"), "worst_case")
    assert ledger.spent_usd == 1


@pytest.mark.parametrize("cap", [-1, "nan", "inf", "ten"])
def test_a_cap_must_be_an_amount(tmp_path, cap):
    with pytest.raises(ValueError):
        Ledger(tmp_path / "l.json", cap)


# --- prices and bounds ---------------------------------------------------------------------


def test_the_highest_reachable_price_is_used():
    prices = Prices(MODELS)
    low, high = prices.rates("tiers", 271_999), prices.rates("tiers", 272_000)
    assert (low.input, low.output) == (Decimal("0.00001"), Decimal("0.00004"))  # cache write is dearer
    assert (high.input, high.output) == (Decimal("0.00002"), Decimal("0.00006"))
    # A price for some hours of the day can always be reached.
    assert prices.rates("hours", 1).input == Decimal("0.00000015")
    # Reasoning is output; the image price is a price per token in the list.
    vision = prices.rates("vision", 1)
    assert (vision.output, vision.image, vision.request) == (Decimal("0.000005"), Decimal("0.000003"), Decimal("0.01"))
    assert vision.worst(text_tokens=10, image_tokens=100, output_tokens=20) == Decimal("0.01041")


@pytest.mark.parametrize("model", ["router", "no-completion", "strange", "unknown"])
def test_a_model_without_a_usable_price_is_refused(make, model):
    client, endpoint, ledger = make(model=model)
    with pytest.raises(PriceError):
        client.extract(Lines, "read", "text")
    assert endpoint.requests == [] and ledger.entries() == []


def test_the_token_bounds():
    assert text_token_bound("a" * 100_000) == 50_000
    assert text_token_bound("1.234,56") == 8  # some tokenizers give 1 token to each digit
    assert text_token_bound("ção") == 5  # bytes for the letters outside ASCII
    # 36,835 tokens is what the densest known rule (gpt-4o-mini tiles) gives for an A4 page.
    assert image_token_bound(1240, 1754) == 50_000
    assert image_token_bound(2480, 3508) > 170_000


def test_the_price_list_is_read_without_a_key_and_saved(tmp_path):
    endpoint = Endpoint(MODELS)
    http = httpx2.Client(transport=httpx2.MockTransport(endpoint))
    prices = Prices.fetch(http_client=http)
    assert str(endpoint.requests[0].url) == "https://openrouter.ai/api/v1/models"
    assert "authorization" not in endpoint.requests[0].headers
    prices.save(tmp_path / "prices.json")
    loaded = Prices.load(tmp_path / "prices.json")
    assert loaded.rates("tiers", 300_000) == prices.rates("tiers", 300_000)
    assert (loaded.source, loaded.read_at) == (prices.source, prices.read_at) and loaded.read_at
    assert len(endpoint.requests) == 1


@pytest.mark.parametrize("answer", [httpx2.Response(500), httpx2.Response(200, text="<html>"), {"models": []}])
def test_a_bad_price_list_is_an_error(answer):
    with pytest.raises(PriceError):
        Prices.fetch(http_client=httpx2.Client(transport=httpx2.MockTransport(Endpoint(answer))))


# --- what is sent --------------------------------------------------------------------------


def test_the_structured_request(make):
    client, endpoint, _ = make(effort="low")
    reply = client.extract(Lines, "read the page", "Total 1.234")
    assert reply == Reply(value=Lines.model_validate_json(GOOD), cost_usd=Decimal("0.00125"), input_tokens=100,
                          output_tokens=10, model="plain-20261221", provider="Acme")
    sent = endpoint.sent
    assert str(endpoint.requests[0].url) == "https://openrouter.ai/api/v1/chat/completions"
    assert sent["model"] == "plain" and sent["max_tokens"] == 1000
    assert sent["messages"] == [{"role": "system", "content": "read the page"},
                                {"role": "user", "content": "Total 1.234"}]
    assert sent["reasoning"] == {"effort": "low"} and "reasoning_effort" not in sent
    assert sent["provider"] == {"require_parameters": True,
                                "max_price": {"prompt": 0.3, "completion": 1.2, "request": 0}}


@pytest.mark.parametrize("size, prompt, completion, cache_write", [
    (10, 8, 40, "0.00001"),
    (600_000, 16, 60, "0.00002"),  # the bound of the text reaches the tier of 272,000 tokens
])
def test_the_provider_limit_is_the_plain_price_and_the_reservation_the_dearest(make, size, prompt, completion, cache_write):
    seen = []
    client, endpoint, ledger = make(lambda request: seen.append(ledger.reserved_usd) or body(), model="tiers", cap="50")
    client.extract(Lines, "read", "t" * size)
    assert endpoint.sent["provider"]["max_price"] == {"prompt": prompt, "completion": completion, "request": 0}
    output = 1000 * Decimal(completion) / 1_000_000
    assert seen[0] >= (OVERHEAD_TOKENS + size // 2) * Decimal(cache_write) + output


def test_the_schema_is_strict_with_nested_and_nullable_fields(make):
    client, endpoint, _ = make()
    client.extract(Lines, "read", "text")
    form = endpoint.sent["response_format"]
    assert form["type"] == "json_schema"
    assert form["json_schema"]["name"] == "Lines" and form["json_schema"]["strict"] is True
    schema = form["json_schema"]["schema"]
    line = schema["$defs"]["Line"]
    assert schema["required"] == ["lines", "note"] and line["required"] == ["lender", "amount", "unit"]
    assert schema["additionalProperties"] is line["additionalProperties"] is False
    assert line["properties"]["lender"]["anyOf"] == [{"type": "string"}, {"type": "null"}]
    assert "default" not in line["properties"]["unit"]


def test_the_reservation_covers_instructions_schema_and_text(make):
    seen = []
    client, endpoint, ledger = make(lambda request: seen.append(ledger.reserved_usd) or body())
    client.extract(Lines, "i" * 2000, "t" * 4000)
    schema = json.dumps(endpoint.sent["response_format"])
    assert seen[0] >= (OVERHEAD_TOKENS + 1000 + 2000 + len(schema) // 2) * Decimal("0.0000003") + 1000 * Decimal("0.0000012")
    assert ledger.reserved_usd == 0


def test_another_endpoint_gets_no_vendor_fields(make, monkeypatch):
    monkeypatch.setenv("OTHER_KEY", "other-key")
    client, endpoint, _ = make(base_url=OTHER, api_key_env="OTHER_KEY", effort="high")
    client.extract(Lines, "read", "text")
    assert endpoint.requests[0].url.host == "llm.example.com"
    assert endpoint.requests[0].headers["authorization"] == "Bearer other-key"
    assert endpoint.sent["reasoning_effort"] == "high"
    assert not {"provider", "reasoning"} & set(endpoint.sent)


def test_a_page_image_becomes_markdown(make, tmp_path):
    seen = []
    client, endpoint, ledger = make(lambda request: seen.append(ledger.reserved_usd) or body("| a |"), model="vision")
    page = png(tmp_path / "p0001.png")
    assert client.to_markdown(page, "copy the page").value == "| a |"
    (part,) = endpoint.sent["messages"][1]["content"]
    assert part["type"] == "image_url"
    assert base64.b64decode(part["image_url"]["url"].removeprefix("data:image/png;base64,")) == page.read_bytes()
    assert "response_format" not in endpoint.sent
    assert endpoint.sent["provider"]["max_price"] == {"prompt": 1, "completion": 2, "request": 0.01, "image": 0.000003}
    assert seen[0] >= 50_000 * Decimal("0.000003") + 1000 * Decimal("0.000005") + Decimal("0.01")
    assert last(ledger)["method"] == "to_markdown"


def test_what_the_model_cannot_do_is_refused_before_the_call(make, tmp_path):
    client, endpoint, _ = make(model="text-only")
    with pytest.raises(ValueError, match="structured"):
        client.extract(Lines, "read", "text")
    with pytest.raises(ValueError, match="image"):
        client.to_markdown(png(tmp_path / "p.png"), "read")
    (tmp_path / "p.jpg").write_bytes(b"\xff\xd8\xff")
    client, endpoint2, _ = make()
    with pytest.raises(ValueError, match="PNG"):
        client.to_markdown(tmp_path / "p.jpg", "read")
    assert endpoint.requests == endpoint2.requests == []


def test_no_personal_data_from_the_environment_in_the_headers(make, monkeypatch):
    monkeypatch.setenv("OPENAI_ORG_ID", "org-secret")
    monkeypatch.setenv("OPENAI_PROJECT_ID", "proj-secret")
    monkeypatch.setenv("OPENAI_CUSTOM_HEADERS", "X-Title: secret\nAuthorization: Bearer secret")
    client, endpoint, _ = make()
    client.extract(Lines, "read", "text")
    headers = endpoint.requests[0].headers
    assert not {"http-referer", "referer", "x-title", "openai-organization", "openai-project"} & set(headers)
    assert headers["authorization"] == f"Bearer {KEY}"
    assert "secret" not in str(headers.raw)


def test_the_default_limits_leave_room_for_hundreds_of_debt_lines(tmp_path):
    client = Client("plain", Ledger(tmp_path / "l.json", 1), Prices(MODELS))
    assert (client.max_output_tokens, client._sdk("k").timeout) == (64_000, 600)


def test_the_default_http_client_sends_1_request_only(tmp_path):
    sdk = Client("plain", Ledger(tmp_path / "l.json", 1), Prices(MODELS))._sdk("k")
    assert sdk.max_retries == 0 and sdk._client.follow_redirects is False
    sdk.close()


# --- the booking ---------------------------------------------------------------------------


def test_tokens_are_priced_when_no_cost_is_reported(make):
    client, _, ledger = make(body(usage={"prompt_tokens": 100, "completion_tokens": 10}))
    assert client.extract(Lines, "read", "text").cost_usd == Decimal("0.000042")
    assert last(ledger)["basis"] == "computed"


def test_a_reply_without_usage_is_booked_at_its_worst_case(make):
    client, _, ledger = make(body(usage={}))
    reply = client.extract(Lines, "read", "text")
    assert reply.value and reply.input_tokens is None
    assert reply.cost_usd == Decimal(last(ledger)["worst_usd"]) and last(ledger)["basis"] == "worst_case"


FAILED = {
    "timeout": httpx2.ReadTimeout("slow"),
    "connection lost": httpx2.RemoteProtocolError("lost"),
    "500": httpx2.Response(500, json={"error": {"message": "down"}}),
    "408": httpx2.Response(408),
    "redirect": httpx2.Response(307, headers={"location": "https://elsewhere.example.com"}),
    "not json": httpx2.Response(200, text="<html>"),
    "json list": httpx2.Response(200, text="[]"),
    "error in a 200": {"error": {"code": 429, "message": "busy"}},
    "error in the choice": {"choices": [{"error": {"code": 502, "message": "down"}, "message": {"content": GOOD}}]},
    "no choice": {"choices": []},
    "not the schema": body('{"lines": 3}', usage={"prompt_tokens": 9, "completion_tokens": 9}),
    "empty": body("", usage={"prompt_tokens": 9, "completion_tokens": 9}),
}


@pytest.mark.parametrize("name", FAILED)
def test_a_failed_sent_call_is_booked_at_its_worst_case_and_not_repeated(make, name):
    client, endpoint, ledger = make(FAILED[name])
    with pytest.raises((CallFailed, InvalidReply)) as error:
        client.extract(Lines, "read", "text")
    call = last(ledger)
    assert len(endpoint.requests) == 1 and len(ledger.entries()) == 1
    assert call["basis"] == "worst_case" and call["cost_usd"] == call["worst_usd"]
    assert ledger.spent_usd == error.value.cost_usd > Decimal("0.0012") and ledger.reserved_usd == 0


@pytest.mark.parametrize("answer", [
    body('{"lines": 3}'),
    {"error": {"code": 502, "message": "down"}, "usage": {"cost": 0.00125}},
    httpx2.Response(502, json={"error": {"message": "down"}, "usage": {"cost": 0.00125}}),
])
def test_a_failed_call_with_a_reported_cost_is_booked_at_it(make, answer):
    client, _, ledger = make(answer)
    with pytest.raises((CallFailed, InvalidReply)):
        client.extract(Lines, "read", "text")
    assert (last(ledger)["basis"], ledger.spent_usd) == ("reported", Decimal("0.00125"))


@pytest.mark.parametrize("status", [400, 401, 402, 403, 404, 422, 429])
def test_a_client_error_is_not_billed(make, status):
    client, endpoint, ledger = make(httpx2.Response(status, json={"error": {"message": "no"}}))
    with pytest.raises(CallFailed) as error:
        client.extract(Lines, "read", "text")
    assert error.value.status_code == status and len(endpoint.requests) == 1
    assert (last(ledger)["basis"], ledger.spent_usd, ledger.reserved_usd) == ("not_billed", 0, 0)


@pytest.mark.parametrize("failure", [httpx2.ConnectError("refused"), httpx2.ConnectTimeout("slow")])
def test_a_connection_that_was_never_made_is_not_billed(make, failure):
    client, _, ledger = make(failure)
    with pytest.raises(CallFailed):
        client.extract(Lines, "read", "text")
    assert (last(ledger)["basis"], ledger.spent_usd) == ("not_billed", 0)


def test_an_interrupted_call_is_booked_at_its_worst_case(make):
    def interrupt(request):
        raise KeyboardInterrupt

    client, _, ledger = make(interrupt)
    with pytest.raises(KeyboardInterrupt):
        client.extract(Lines, "read", "text")
    assert last(ledger)["basis"] == "worst_case" and ledger.reserved_usd == 0


def test_a_cost_above_the_reservation_is_booked_and_loud(make):
    client, _, ledger = make(body(usage={"prompt_tokens": 1, "completion_tokens": 1, "cost": 3}))
    with pytest.raises(CostAboveReservation):
        client.extract(Lines, "read", "text")
    assert ledger.spent_usd == 3 and ledger.reserved_usd == 0


@pytest.mark.parametrize("answer", [
    body(message={"role": "assistant", "content": None, "refusal": "no"}),
    body(None, finish="content_filter"),
])
def test_a_refusal_has_no_value_but_a_cost(make, answer):
    client, _, ledger = make(answer)
    reply = client.extract(Lines, "read", "text")
    assert reply.value is None and reply.cost_usd == ledger.spent_usd == Decimal("0.00125")


def test_a_reply_cut_by_the_limit_is_booked_and_raises(make):
    client, _, ledger = make(body("", finish="length"))
    with pytest.raises(IncompleteReply) as error:
        client.extract(Lines, "read", "text")
    assert error.value.cost_usd == ledger.spent_usd == Decimal("0.00125")


# --- the key -------------------------------------------------------------------------------


@pytest.mark.parametrize("key", [None, "", "sk-with a space", "sk-çedilha"])
def test_a_bad_key_stops_before_the_reservation_and_is_not_shown(make, monkeypatch, key):
    client, endpoint, ledger = make()
    monkeypatch.delenv("OPENROUTER_API_KEY")
    if key is not None:
        monkeypatch.setenv("OPENROUTER_API_KEY", key)
    with pytest.raises(MissingKey, match="OPENROUTER_API_KEY") as error:
        client.extract(Lines, "read", "text")
    assert not key or key not in str(error.value)
    assert endpoint.requests == [] and ledger.entries() == []


def test_the_key_is_in_no_error_ledger_repr_or_log(make, tmp_path, caplog):
    caplog.set_level("DEBUG")
    client, _, ledger = make(httpx2.Response(401, json={"error": {"message": f"bad key {KEY}"}}))
    with pytest.raises(CallFailed) as error:
        client.extract(Lines, "read", "text")
    shown = "".join(traceback.format_exception(error.value)) + repr(error.value) + repr(client) + repr(vars(client))
    assert error.value.__context__ is None
    assert KEY not in shown + (tmp_path / "ledger.json").read_text() + caplog.text
