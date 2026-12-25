"""Prices, worst-case bounds and the spending ledger of extractor v2.

The rule: before a call, the caller reserves the most that the call can cost. The ledger
refuses the reservation when spent + reserved + worst case is above the cap. After the call
the reservation is replaced by the booked cost. The check and the reservation are one step
under a file lock, so threads and processes that share a ledger file cannot pass the cap
together. The lock is `fcntl.flock` (Linux and macOS, local disk).

A reservation that a crashed process left behind is never released by the code: its call may
have been sent and billed, so it counts against the cap for good. It stays visible in
`reservations` (time, process id, model). A person who knows that the call was not billed can
delete it from the file while no run is active.

Money is Decimal in the code and text in the files. All prices are US$ for 1 token.
"""
from __future__ import annotations

import fcntl
import json
import os
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterator

OPENROUTER = "https://openrouter.ai/api/v1"
BASES = ("reported", "computed", "worst_case", "not_billed")
MILLION = Decimal(1_000_000)


class PriceError(ValueError):
    """The price list cannot be read, or it has no usable price for the model."""


class BudgetExceeded(RuntimeError):
    """The call could pass the cap. It was not sent."""


class LedgerError(RuntimeError):
    """The ledger file cannot be trusted. Nothing is spent until a person looks at it."""


class CostAboveReservation(RuntimeError):
    """A call cost more than its worst case. The cost is booked, but the bound is wrong."""


def _amount(value: Any) -> Decimal:
    """A finite amount that is not negative, or ValueError."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        raise ValueError(f"not an amount: {value!r}")
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        raise ValueError(f"not an amount: {value!r}") from None
    if not amount.is_finite() or amount < 0:
        raise ValueError(f"not an amount: {value!r}")
    return amount


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _write(path: Path, data: dict) -> None:
    temporary = path.with_name(path.name + ".tmp")
    with open(temporary, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=1, ensure_ascii=False, default=str)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, path)


# --- bounds --------------------------------------------------------------------------------


def text_token_bound(text: str) -> int:
    """The most tokens that the text can be: 2 characters for a token of ASCII letters and
    spaces, and 1 token for each byte of the rest. Several tokenizers give 1 token to each
    digit, and debt tables are mostly digits, so 2 characters for a token is not safe there."""
    plain = sum(char.isascii() and (char.isalpha() or char.isspace()) for char in text)
    return (plain + 1) // 2 + len(text.encode("utf-8")) - plain


def image_token_bound(width: int, height: int) -> int:
    """The most tokens that an image can be: 1 token for each 7 x 7 pixels, at least 50,000.

    Vision models cut an image into patches of 14 to 32 pixels, and most merge 4 patches into
    1 token: an A4 page at 150 DPI (1240 x 1754) is about 1,500 to 11,000 tokens. The densest
    known rule bills tiles instead (gpt-4o-mini: 2,833 + 5,667 for each 512-pixel tile): 36,835
    tokens for that page and 48,169 at most, because it scales the image down first. The floor
    of 50,000 is above that maximum, and it also covers a model that scales a small image up."""
    if width <= 0 or height <= 0:
        raise ValueError(f"not an image size: {width} x {height}")
    return max(50_000, -(-width * height // 49))


# --- prices --------------------------------------------------------------------------------

INPUT = ("prompt", "input_cache_read", "input_cache_write", "input_cache_write_1h")
OUTPUT = ("completion", "internal_reasoning")
IMAGE = ("image", "image_token")
# Prices of things that this client never asks for: sound, web search, image output.
# "discount" can only make a call cheaper.
UNUSED = ("audio", "audio_output", "input_audio_cache", "web_search", "image_output", "discount")
CONDITIONS = ("min_prompt_tokens", "utc_start", "utc_end")


@dataclass(frozen=True)
class Rates:
    """The highest prices that a call can reach. `image` is for each image token.

    `input` and `output` are for the reservation: they include cache writes and reasoning.
    `prompt` and `completion` are the highest plain prices over the same tiers, for the limit
    that goes to the provider. `image_listed` is the image price as the list prints it, None
    when it prints none."""

    input: Decimal
    output: Decimal
    request: Decimal
    image: Decimal
    image_listed: Decimal | None
    prompt: Decimal
    completion: Decimal

    def worst(self, *, text_tokens: int, output_tokens: int, image_tokens: int = 0) -> Decimal:
        return (text_tokens * self.input + image_tokens * self.image
                + output_tokens * self.output + self.request)

    def computed(self, *, input_tokens: int, output_tokens: int, with_image: bool = False) -> Decimal:
        """The cost of a reply that reports tokens but no cost, at the same highest prices."""
        price = self.image if with_image else self.input
        return input_tokens * price + output_tokens * self.output + self.request

    def max_price(self, *, with_image: bool = False) -> dict[str, float]:
        """The limit for the provider: US$ for 1 million tokens, and the request and image
        prices as listed.

        It can be below the prices of the reservation. The endpoint compares it with the plain
        prompt and completion prices of a provider. With a dearer cache-write price as the limit,
        a provider with a dearer prompt price could serve the call, and its own cache writes
        could then cost more than the reservation."""
        limit = {"prompt": float(self.prompt * MILLION), "completion": float(self.completion * MILLION),
                 "request": float(self.request)}
        if with_image and self.image_listed is not None:
            limit["image"] = float(self.image_listed)
        return limit


class Prices:
    """The model list of an endpoint, read once for a run.

    `Prices(reply)` takes the parsed reply of GET <base_url>/models. `Prices.fetch` reads it
    from the endpoint, `save` and `load` keep it with the run. `load` also takes a file with
    the raw reply."""

    KEPT = ("id", "canonical_slug", "context_length", "top_provider", "supported_parameters",
            "architecture", "pricing")

    def __init__(self, reply: dict, *, source: str | None = None, read_at: str | None = None):
        models = reply.get("data") if isinstance(reply, dict) else None
        if not isinstance(models, list) or not models:
            raise PriceError("the price list has no models")
        self.source, self.read_at = source, read_at
        self._models = [{key: model[key] for key in self.KEPT if key in model}
                        for model in models if isinstance(model, dict)]

    @classmethod
    def fetch(cls, base_url: str = OPENROUTER, *, timeout: float = 60.0, http_client: Any = None) -> Prices:
        """Read the list from the endpoint. No key is sent."""
        import openai

        url = base_url.rstrip("/") + "/models"
        client = http_client or openai.DefaultHttpxClient(timeout=timeout)
        try:
            response = client.get(url)
            response.raise_for_status()
            reply = json.loads(response.content, parse_float=Decimal)
        except Exception as exc:
            raise PriceError(f"cannot read the price list {url}: {type(exc).__name__}: {exc}") from exc
        finally:
            if http_client is None:
                client.close()
        return cls(reply, source=url, read_at=_now())

    @classmethod
    def load(cls, path: Path | str) -> Prices:
        try:
            reply = json.loads(Path(path).read_text(encoding="utf-8"), parse_float=Decimal)
        except (OSError, ValueError) as exc:
            raise PriceError(f"cannot read the price list {path}: {exc}") from exc
        meta = reply if isinstance(reply, dict) else {}
        return cls(reply, source=meta.get("source"), read_at=meta.get("read_at"))

    def save(self, path: Path | str) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        _write(path, {"source": self.source, "read_at": self.read_at, "data": self._models})

    def entry(self, model: str) -> dict:
        found = [item for item in self._models if item.get("id") == model]
        if len(found) != 1:
            raise PriceError(f"the price list has {len(found)} entries for the model {model}")
        return found[0]

    def rates(self, model: str, input_tokens: int) -> Rates:
        """The highest prices that a prompt of up to `input_tokens` can reach: over the base
        price, cache writes, and every tier. A tier is left out only when the prompt is too
        small for it; a tier for some hours of the day always counts."""
        pricing = self.entry(model).get("pricing")
        if not isinstance(pricing, dict):
            raise PriceError(f"the model {model} has no price")
        overrides = pricing.get("overrides") or []
        if not isinstance(overrides, list) or not all(isinstance(tier, dict) for tier in overrides):
            raise PriceError(f"the model {model} has price tiers that this code cannot read")
        highest: dict[str, Decimal] = {}
        base = {key: value for key, value in pricing.items() if key != "overrides"}
        for tier in [base, *overrides]:
            try:
                if input_tokens < _amount(tier.get("min_prompt_tokens", 0)):
                    continue
                for key, value in tier.items():
                    if key in CONDITIONS or key in UNUSED or value is None:
                        continue
                    price = _amount(value)
                    if key not in INPUT + OUTPUT + IMAGE + ("request",) and price > 0:
                        raise ValueError(f"unknown price {key}")
                    highest[key] = max(price, highest.get(key, price))
            except ValueError as exc:
                raise PriceError(f"the model {model} has no usable price: {exc}") from None
        if "prompt" not in highest or "completion" not in highest:
            raise PriceError(f"the model {model} has no price for its input or its output")
        dearest = max(highest.get(key, Decimal(0)) for key in INPUT)
        return Rates(
            input=dearest,
            output=max(highest.get(key, Decimal(0)) for key in OUTPUT),
            request=highest.get("request", Decimal(0)),
            # The list prints the image price for 1 token (it equals the prompt price). If a
            # model prints a price for 1 image, this is far above it, which is safe.
            image=max(dearest, *(highest.get(key, Decimal(0)) for key in IMAGE)),
            image_listed=highest.get("image"),
            prompt=highest["prompt"],
            completion=highest["completion"],
        )

    def check(self, model: str, *, structured: bool = False, image: bool = False) -> None:
        """Raise ValueError when the list says that the model cannot do the work. An entry that
        does not say it passes: the endpoint decides."""
        entry = self.entry(model)
        parameters = entry.get("supported_parameters")
        if structured and isinstance(parameters, list) and "structured_outputs" not in parameters:
            raise ValueError(f"the model {model} has no structured output")
        modalities = (entry.get("architecture") or {}).get("input_modalities")
        if image and isinstance(modalities, list) and "image" not in modalities:
            raise ValueError(f"the model {model} does not read an image")


# --- ledger --------------------------------------------------------------------------------


class Ledger:
    """The money spent and reserved, in 1 JSON file, with 1 entry for each call.

    The file is created when it does not exist. A file that exists and cannot be read, or that
    disappears later, is a LedgerError: it is never replaced by an empty one."""

    def __init__(self, path: Path | str, cap_usd: Decimal | str | int | float):
        self.cap_usd = _amount(cap_usd)
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._locked():
            if self.path.exists():
                self._read()
            else:
                _write(self.path, {"version": 1, "total_usd": "0", "calls": [], "reservations": {}})

    @contextmanager
    def _locked(self) -> Iterator[None]:
        # A separate lock file, because each write replaces the ledger file. Each use opens it
        # again, so the lock also holds between threads.
        with open(self.path.with_name(self.path.name + ".lock"), "a") as file:
            fcntl.flock(file, fcntl.LOCK_EX)
            yield

    def _read(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if data["version"] != 1:
                raise ValueError(f"unknown version {data['version']}")
            if _amount(data["total_usd"]) != self._spent(data):
                raise ValueError("the total is not the sum of the calls")
            self._reserved(data)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise LedgerError(f"cannot read the ledger {self.path}: {type(exc).__name__}: {exc}") from exc
        return data

    @staticmethod
    def _spent(data: dict) -> Decimal:
        return sum((_amount(call["cost_usd"]) for call in data["calls"]), Decimal(0))

    @staticmethod
    def _reserved(data: dict) -> Decimal:
        return sum((_amount(item["worst_usd"]) for item in data["reservations"].values()), Decimal(0))

    def _load(self) -> dict:
        with self._locked():
            return self._read()

    @property
    def spent_usd(self) -> Decimal:
        return self._spent(self._load())

    @property
    def reserved_usd(self) -> Decimal:
        return self._reserved(self._load())

    def entries(self) -> list[dict]:
        return self._load()["calls"]

    def reserve(self, worst_usd: Decimal, *, method: str, model: str) -> str:
        """Reserve the worst case of 1 call and return the id for `settle`."""
        worst = _amount(worst_usd)
        with self._locked():
            data = self._read()
            spent, reserved = self._spent(data), self._reserved(data)
            if spent + reserved + worst > self.cap_usd:
                raise BudgetExceeded(
                    f"spent US$ {spent:.4f}, reserved US$ {reserved:.4f}; the next call can cost "
                    f"US$ {worst:.4f}; cap US$ {self.cap_usd:.4f}"
                )
            call_id = uuid.uuid4().hex
            data["reservations"][call_id] = {
                "time": _now(), "process": os.getpid(), "method": method, "model": model,
                "worst_usd": format(worst, "f"),
            }
            _write(self.path, data)
        return call_id

    def settle(self, call_id: str, cost_usd: Decimal, basis: str, *,
               input_tokens: int | None = None, output_tokens: int | None = None) -> None:
        """Replace the reservation by the cost. Raise CostAboveReservation, after the booking,
        when the cost is higher than the reservation."""
        cost = _amount(cost_usd)
        if basis not in BASES:
            raise ValueError(f"unknown basis {basis}")
        with self._locked():
            data = self._read()
            held = data["reservations"].pop(call_id, None)
            if held is None:
                raise LedgerError(f"the ledger {self.path} has no reservation {call_id}")
            data["calls"].append({
                "time": _now(), "method": held["method"], "model": held["model"],
                "input_tokens": input_tokens, "output_tokens": output_tokens,
                "cost_usd": format(cost, "f"), "worst_usd": held["worst_usd"], "basis": basis,
            })
            data["total_usd"] = format(self._spent(data), "f")
            _write(self.path, data)
        if cost > _amount(held["worst_usd"]):
            raise CostAboveReservation(
                f"{held['method']} with {held['model']} cost US$ {cost}, above its worst case of "
                f"US$ {held['worst_usd']}. The cost is booked. Stop and correct the bound."
            )
