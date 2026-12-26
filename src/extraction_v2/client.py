"""The model client of extractor v2: 1 method for structured output, 1 for page images.

It speaks Chat Completions through the openai SDK to any OpenAI-compatible endpoint. The
default is OpenRouter; its own fields (`provider`, `reasoning`) go only to it.

Each call is 1 request, never repeated by the SDK, and follows the cap rule of cost.py:
reserve the worst case, send, book. What is booked:
    reported    the cost that the endpoint reports, also for a call that failed
    computed    tokens times the highest prices, for a good, refused or cut reply with no cost
    worst_case  a sent call that failed or was interrupted, or a reply with no usage
    not_billed  0, for a client error (HTTP 4xx, but not 408 or 499) and for a connection that
                was never made

The key is read from the environment for each call and kept nowhere.
"""
from __future__ import annotations

import base64
import json
import os
import re
import struct
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

from pydantic import BaseModel, ValidationError

from src.extraction_v2.cost import OPENROUTER, BudgetExceeded, Ledger, Prices, _amount, image_token_bound, text_token_bound

__all__ = ["BudgetExceeded", "CallError", "CallFailed", "Client", "IncompleteReply", "InvalidReply", "MissingKey", "Reply"]

# Reasoning tokens count against this limit. 32,000 cut the reply for a company with 210 debt lines.
MAX_OUTPUT_TOKENS = 64_000
TIMEOUT_SECONDS = 600.0
# Room for what the endpoint adds around the messages: roles, the chat template, a line that
# asks for JSON.
OVERHEAD_TOKENS = 1_000


class MissingKey(RuntimeError):
    """The environment variable of the key is empty or is not a key. Nothing was sent."""


class CallError(RuntimeError):
    """A call that gave no value. `cost_usd` is what was booked for it."""

    def __init__(self, message: str, *, cost_usd: Decimal = Decimal(0), status_code: int | None = None):
        super().__init__(message)
        self.cost_usd, self.status_code = cost_usd, status_code


class CallFailed(CallError):
    """The endpoint or the connection failed. `status_code` is None when there was no answer."""


class InvalidReply(CallError):
    """The reply is not JSON, is empty, or does not fit the schema."""


class IncompleteReply(CallError):
    """The token limit cut the reply. It is not a refusal."""


@dataclass(frozen=True)
class Reply:
    """`value` is None on a refusal. The tokens are None when the endpoint does not report them."""

    value: Any
    cost_usd: Decimal
    input_tokens: int | None
    output_tokens: int | None
    model: str | None
    provider: str | None


@dataclass
class _Outcome:
    """What a call gives and how it is booked. `cost_usd` None means the worst case."""

    cost_usd: Decimal | None = None
    basis: str = "worst_case"
    input_tokens: int | None = None
    output_tokens: int | None = None
    value: Any = None
    model: str | None = None
    provider: str | None = None
    error: CallError | None = None


def _object(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _count(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _json(content: bytes) -> dict | None:
    try:
        data = json.loads(content, parse_float=Decimal)
    except (ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def _usage(data: dict) -> _Outcome:
    """The tokens and the reported cost of a reply, if any."""
    usage = _object(data.get("usage"))
    outcome = _Outcome(input_tokens=_count(usage.get("prompt_tokens")),
                       output_tokens=_count(usage.get("completion_tokens")))
    try:
        outcome.cost_usd, outcome.basis = _amount(usage.get("cost")), "reported"
    except ValueError:
        pass  # no usable cost: the caller of _usage computes it or keeps the worst case
    return outcome


def _png_size(image: bytes) -> tuple[int, int]:
    if image[:8] != b"\x89PNG\r\n\x1a\n" or image[12:16] != b"IHDR" or len(image) < 24:
        raise ValueError("the page image is not a PNG file")
    return struct.unpack(">II", image[16:24])


class Client:
    """`model` is the id in the price list. `effort` is the reasoning effort: OpenRouter gets
    `reasoning: {"effort": ...}`, another endpoint gets `reasoning_effort`. `http_client` is for
    tests: an httpx2 client that must not follow redirects."""

    def __init__(self, model: str, ledger: Ledger, prices: Prices, *, base_url: str = OPENROUTER,
                 api_key_env: str = "OPENROUTER_API_KEY", effort: str | None = None,
                 max_output_tokens: int = MAX_OUTPUT_TOKENS, timeout: float = TIMEOUT_SECONDS,
                 http_client: Any = None):
        if max_output_tokens <= 0:
            raise ValueError("max_output_tokens must be above 0")
        self.model, self.ledger, self.prices = model, ledger, prices
        self.base_url, self.api_key_env, self.effort = base_url, api_key_env, effort
        self.max_output_tokens, self.timeout, self._http_client = max_output_tokens, timeout, http_client
        self._host = urlsplit(base_url).hostname or ""

    def extract(self, schema: type[BaseModel], instructions: str, text: str) -> Reply:
        """Read `text` into `schema`."""
        from openai.lib._pydantic import to_strict_json_schema

        self.prices.check(self.model, structured=True)
        name = re.sub(r"[^A-Za-z0-9_-]", "_", schema.__name__)[:64]
        response_format = {"type": "json_schema", "json_schema": {
            "name": name, "strict": True, "schema": to_strict_json_schema(schema)}}
        # Indented, because an endpoint can print the schema into the prompt like this.
        written = json.dumps(response_format, indent=2, ensure_ascii=False)
        return self._call(
            "extract", instructions, text, schema.model_validate_json,
            text_tokens=sum(map(text_token_bound, (instructions, written, text))),
            response_format=response_format,
        )

    def to_markdown(self, image: Path, instructions: str) -> Reply:
        """Read 1 page image (PNG) into markdown."""
        self.prices.check(self.model, image=True)
        content = Path(image).read_bytes()
        width, height = _png_size(content)
        url = "data:image/png;base64," + base64.b64encode(content).decode("ascii")
        return self._call(
            "to_markdown", instructions, [{"type": "image_url", "image_url": {"url": url}}], str,
            text_tokens=text_token_bound(instructions), image_tokens=image_token_bound(width, height),
        )

    def _call(self, method: str, instructions: str, content: Any, parse: Callable[[str], Any], *,
              text_tokens: int, image_tokens: int = 0, **fields: Any) -> Reply:
        text_tokens += OVERHEAD_TOKENS
        rates = self.prices.rates(self.model, text_tokens + image_tokens)
        worst = rates.worst(text_tokens=text_tokens, image_tokens=image_tokens,
                            output_tokens=self.max_output_tokens)
        with_image = image_tokens > 0
        request = {
            "model": self.model,
            "messages": [{"role": "system", "content": instructions}, {"role": "user", "content": content}],
            # OpenAI's own endpoint refuses max_tokens for its reasoning models.
            "max_completion_tokens" if self._host == "api.openai.com" else "max_tokens": self.max_output_tokens,
            **fields,
        }
        if self._host == "openrouter.ai" or self._host.endswith(".openrouter.ai"):
            request["extra_body"] = {"provider": {"require_parameters": True,
                                                  "max_price": rates.max_price(with_image=with_image)}}
            if self.effort:
                request["extra_body"]["reasoning"] = {"effort": self.effort}
        elif self.effort:
            request["reasoning_effort"] = self.effort

        key = self._key()
        sdk = self._sdk(key)
        try:
            call_id = self.ledger.reserve(worst, method=method, model=self.model)
            outcome = _Outcome()  # the worst case, until an answer proves another cost
            try:
                outcome = self._send(sdk, request, parse, key)
                answered = outcome.error is None or isinstance(outcome.error, IncompleteReply)
                if answered and outcome.cost_usd is None and None not in (outcome.input_tokens, outcome.output_tokens):
                    outcome.basis = "computed"
                    outcome.cost_usd = rates.computed(input_tokens=outcome.input_tokens,
                                                      output_tokens=outcome.output_tokens, with_image=with_image)
            finally:
                cost = worst if outcome.cost_usd is None else outcome.cost_usd
                self.ledger.settle(call_id, cost, outcome.basis, input_tokens=outcome.input_tokens,
                                   output_tokens=outcome.output_tokens)
        finally:
            if self._http_client is None:
                sdk.close()
        if outcome.error is not None:
            outcome.error.cost_usd = cost
            raise outcome.error
        return Reply(value=outcome.value, cost_usd=cost, input_tokens=outcome.input_tokens,
                     output_tokens=outcome.output_tokens, model=outcome.model, provider=outcome.provider)

    def _key(self) -> str:
        key = os.environ.get(self.api_key_env, "").strip()
        if not key or not key.isascii() or not key.isprintable() or " " in key:
            raise MissingKey(f"the environment variable {self.api_key_env} has no usable API key")
        return key

    def _sdk(self, key: str) -> Any:
        import openai

        # No redirects: the SDK follows them by default, and that would be a second request.
        http = self._http_client or openai.DefaultHttpxClient(timeout=self.timeout, follow_redirects=False)
        sdk = openai.OpenAI(base_url=self.base_url, api_key=key, max_retries=0, timeout=self.timeout, http_client=http)
        # The SDK also takes headers from OPENAI_ORG_ID, OPENAI_PROJECT_ID and
        # OPENAI_CUSTOM_HEADERS. They name the user, and the last can replace the key.
        sdk.organization = sdk.project = None
        sdk._custom_headers = {}
        return sdk

    def _send(self, sdk: Any, request: dict, parse: Callable[[str], Any], key: str) -> _Outcome:
        """Send 1 request. An error is returned, not raised, so that no SDK error (which holds
        the request and the text of the endpoint) is chained to the one the caller sees."""
        import httpx2  # the HTTP layer of the SDK, installed with it
        import openai

        def failed(outcome: _Outcome, message: str, status: int | None = None) -> _Outcome:
            shown = f"{self.model}: {message}".replace(key, "[key]")[:1000]
            outcome.error = CallFailed(shown, status_code=status)
            return outcome

        try:
            raw = sdk.chat.completions.with_raw_response.create(**request)
            content = raw.http_response.content
        except openai.APIStatusError as exc:
            status = exc.status_code
            outcome = _usage(_json(exc.response.content) or {})
            if outcome.cost_usd is None and 400 <= status < 500 and status not in (408, 499):
                outcome.cost_usd, outcome.basis = Decimal(0), "not_billed"
            return failed(outcome, f"HTTP {status}: {exc.message}", status)
        except openai.APIConnectionError as exc:
            cause = exc.__cause__
            outcome = _Outcome()
            if isinstance(cause, (httpx2.ConnectError, httpx2.ConnectTimeout, httpx2.PoolTimeout)):
                outcome = _Outcome(cost_usd=Decimal(0), basis="not_billed")
            return failed(outcome, f"{exc.message} ({type(cause).__name__})")
        except Exception as exc:
            return failed(_Outcome(), f"{type(exc).__name__}: {exc}")
        return self._read(content, parse, failed)

    def _read(self, content: bytes, parse: Callable[[str], Any], failed: Callable[..., _Outcome]) -> _Outcome:
        """Read the body of an HTTP 200 answer."""
        data = _json(content)
        if data is None:
            return _Outcome(error=InvalidReply(f"{self.model}: the reply is not a JSON object"))
        outcome = _usage(data)
        outcome.model = data["model"] if isinstance(data.get("model"), str) else None
        outcome.provider = data["provider"] if isinstance(data.get("provider"), str) else None
        choices = data.get("choices")
        choice = _object(choices[0]) if isinstance(choices, list) and choices else {}
        message, finish = _object(choice.get("message")), choice.get("finish_reason")
        error = data.get("error") or choice.get("error")
        if error or finish == "error":
            detail = _object(error)
            return failed(outcome, f"error in the reply: {detail.get('code')}: {detail.get('message') or error}",
                          _count(detail.get("code")))
        if finish == "length":
            outcome.error = IncompleteReply(f"{self.model}: the limit of {self.max_output_tokens} output tokens cut the reply")
            return outcome
        if message.get("refusal") or finish == "content_filter":
            return outcome
        text = message.get("content")
        if not isinstance(text, str) or not text.strip():
            outcome.error = InvalidReply(f"{self.model}: the reply has no content (finish_reason {finish})")
            return outcome
        try:
            outcome.value = parse(text)
        except ValidationError as exc:
            problems = [f"{'.'.join(map(str, item['loc']))}: {item['msg']}" for item in exc.errors(include_input=False)[:5]]
            outcome.error = InvalidReply(f"{self.model}: the reply does not fit the schema: {'; '.join(problems)}")
        except Exception as exc:
            outcome.error = InvalidReply(f"{self.model}: the reply cannot be read: {type(exc).__name__}")
        return outcome
