"""The card of a source, and the reader of store/sources/. The guide is store/sources/lists/HOW_TO_WRITE_A_CARD.md."""
from __future__ import annotations

import json
import re
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Annotated, Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, model_validator

GROUPS = ("company", "fund", "other")
LISTS = ("cvm_datasets", "ipe_types", "fre_tables", "fnet_types", "named_sources")
NO_CARD_FILES = ("exclusions.json", "facts_extra.json")
# A CPF or an e-mail address: the repository is public
PERSONAL = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b|[\w.+-]+@[\w-]+\.\w+")

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Url = Annotated[str, StringConstraints(pattern=r"^https?://\S+$")]
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$")]
Points = Literal[1, 2, 3]


class Part(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Fact(Part):
    """1 fact that the source gives, with the place where it was read."""
    fact: Slug
    quote: Text
    page: Optional[Annotated[int, Field(ge=1)]] = None
    column: Optional[Text] = None
    url: Url
    opened: date

    @model_validator(mode="after")
    def _place(self) -> "Fact":
        if (self.page is None) == (self.column is None):
            raise ValueError("give a page (a document) or a column (a table), and only 1 of them")
        return self


class Key(Part):
    """1 key that the source prints or does not print, and of whom it is."""
    key: Literal["cnpj", "cvm_code", "asset_code", "isin", "ticker", "lei", "cik", "process_number"]
    of: Text
    printed: bool
    fill_rate: Optional[Annotated[float, Field(ge=0, le=1)]]
    basis: Text


class Documents(Part):
    count: Optional[Annotated[int, Field(ge=0)]]
    basis: Text


class Access(Part):
    status: Literal["open", "blocked", "login", "paid"]
    note: Text


class Terms(Part):
    """The terms of use: a quote with its address, or read = false."""
    read: bool
    quote: Optional[Text]
    url: Optional[Url]

    @model_validator(mode="after")
    def _quote(self) -> "Terms":
        if {self.quote is not None, self.url is not None} != {self.read}:
            raise ValueError("terms that were read need a quote and a url, and terms not read have none of them")
        return self


class Silo(Part):
    status: Literal["read", "planned", "registered_only", "stopped", "absent"]
    tables: list[Text]
    pointer: Text

    @model_validator(mode="after")
    def _tables(self) -> "Silo":
        if self.status in ("read", "registered_only", "stopped") and not self.tables:
            raise ValueError(f"the status {self.status} needs the name of a table")
        return self


class Opened(Part):
    url: Url
    layout: Text
    opened: date


class Relation(Part):
    subject: Slug
    relation: Slug
    object: Slug


class Feeds(Part):
    entities: list[Slug]
    relations: list[Relation]


class Score(Part):
    score: Points
    reason: Text


class Card(Part):
    id: Slug
    name: Text
    group: Literal["company", "fund", "other"]
    covers: Annotated[list[Text], Field(min_length=1)]
    facts: list[Fact]
    keys: Annotated[list[Key], Field(min_length=1)]
    format: Annotated[list[Literal["pdf", "csv", "json", "xml", "html", "xlsx", "docx", "txt"]], Field(min_length=1)]
    documents: Documents
    access: Access
    terms: Terms
    silo: Silo
    opened: list[Opened]
    candidate: bool
    reason: Text
    question: Text
    feeds: Feeds
    value: Score
    effort: Score

    @model_validator(mode="after")
    def _evidence(self) -> "Card":
        if self.candidate and not (self.opened and self.facts):
            raise ValueError("a candidate needs at least 1 opened document and 1 fact")
        if missing := {fact.url for fact in self.facts} - {document.url for document in self.opened}:
            raise ValueError(f"a fact quotes a document that is not in opened: {sorted(missing)}")
        return self


class Map:
    """Everything in store/sources/. What is wrong with a file is in `problems`, as (group or None, text)."""

    def __init__(self, directory: Path) -> None:
        self.problems: list[tuple[Optional[str], str]] = []
        lists = directory / "lists"
        self.lists = {name: _json(lists / f"{name}.json")["entries"] for name in LISTS}
        self.tables = set(_json(lists / "silo_tables.json")["tables"])
        self.facts: dict[str, dict] = _json(lists / "facts.json")
        self.entries = {entry["id"]: entry for entries in self.lists.values() for entry in entries}
        self.cards: list[Card] = []
        self.exclusions: dict[str, str] = {}
        cards = directory / "cards"
        for path in sorted(cards.iterdir()) if cards.is_dir() else []:
            if path.name not in GROUPS or not path.is_dir():
                self.problems.append((None, f"{path}: not a directory of a group ({', '.join(GROUPS)})"))
        for group in GROUPS:
            self._read_group(cards / group, group)

    def _read_group(self, directory: Path, group: str) -> None:
        for path in sorted(directory.iterdir()) if directory.is_dir() else []:
            try:
                text = path.read_text(encoding="utf-8")
                if path.suffix != ".json":
                    raise ValueError("only .json files belong here")
                if found := PERSONAL.search(text):
                    raise ValueError(f"personal data at character {found.start()} (a CPF or an e-mail address)")
                content = json.loads(text, object_pairs_hook=_no_repeat)
                if path.name in NO_CARD_FILES:
                    self._read_extra(path.name, content, group)
                    continue
                card = Card.model_validate(content)
                if (card.id, card.group) != (path.stem, group):
                    raise ValueError(f"the id and the group must be those of the path: {path.stem}, {group}")
                self.cards.append(card)
            except ValidationError as exc:
                for error in exc.errors():
                    place = ".".join(str(part) for part in error["loc"]) or "card"
                    self.problems.append((group, f"{path}: {place}: {error['msg']}"))
            except (ValueError, OSError) as exc:
                self.problems.append((group, f"{path}: {exc}"))

    def _read_extra(self, name: str, content: Any, group: str) -> None:
        if not isinstance(content, dict):
            raise ValueError("must be an object")
        if name == "exclusions.json":
            for entry, reason in content.items():
                if not isinstance(reason, str) or not reason.strip():
                    raise ValueError(f"{entry}: an exclusion needs a reason")
                if entry not in self.entries or self.entries[entry]["group"] != group:
                    raise ValueError(f"{entry}: not an entry of the group {group} in any list")
                self.exclusions[entry] = reason
            return
        for fact, label in content.items():
            if not isinstance(label, dict) or set(label) != {"pt", "en"} or not all(label.values()):
                raise ValueError(f"{fact}: a fact needs the texts pt and en")
            if self.facts.get(fact, label) != label:
                raise ValueError(f"{fact}: the fact exists with another text")
            self.facts[fact] = label

    def covered(self) -> Counter:
        """How many cards cover each entry."""
        return Counter(entry for card in self.cards for entry in card.covers)


def _no_repeat(pairs: list[tuple[str, Any]]) -> dict:
    names = [name for name, _ in pairs]
    if len(set(names)) != len(names):
        raise ValueError(f"a name is there 2 times: {sorted({name for name in names if names.count(name) > 1})}")
    return dict(pairs)


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))
