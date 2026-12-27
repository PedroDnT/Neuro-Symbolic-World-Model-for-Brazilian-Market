"""The real map in store/sources: the queue and the README against the cards."""
import csv
import json
import re
from collections import Counter
from pathlib import Path

import pytest

from src.sources.cards import Map

STORE = Path(__file__).resolve().parents[1] / "store" / "sources"
MAP = Map(STORE)
CARDS = {card.id: card for card in MAP.cards}
CANDIDATES = {name: card for name, card in CARDS.items() if card.candidate}
README = (STORE / "README.md").read_text(encoding="utf-8")
WRITTEN = README.split("\n## Tabelas geradas")[0]
LINK = re.compile(r"\]\(cards/(\w+)/(\w+)\.json\)")


def read(name):
    with (STORE / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def section(title):
    found = re.search(rf"^## {title}\n(.*?)(?=^## |\Z)", WRITTEN, re.MULTILINE | re.DOTALL)
    assert found, title
    return found[1]


def rows(text):
    """The cells of each table row that is not a header or a ruler."""
    lines = [line for line in text.splitlines() if line.startswith("|")]
    return [[cell.strip() for cell in line.strip("|").split("|")] for line in lines if set(line) - set("|- ")]


@pytest.mark.parametrize("fact", ["covenant_limit", "covenant_level", "rating", "annual_report"])
def test_fact_has_a_candidate_with_a_quote_and_a_page(fact):
    found = [row for row in read("facts.csv") if row["fact"] == fact and row["candidate"] == "yes"
             and row["quote"].strip() and row["page"]]
    assert found
    assert {row["source"] for row in found} <= CANDIDATES.keys()


def test_queue_has_each_candidate_once_with_the_values_of_its_card():
    queue = read("queue.csv")
    assert sorted(row["card"] for row in queue) == sorted(CANDIDATES)
    assert [int(row["rank"]) for row in queue] == list(range(1, len(CANDIDATES) + 1))
    for row in queue:
        card = CANDIDATES[row["card"]]
        assert (row["group"], row["question"], row["silo_status"], row["value"], row["effort"], row["access"]) == (
            card.group, card.question, card.silo.status, str(card.value.score), str(card.effort.score),
            card.access.status), card.id
        assert set(filter(None, row["keys"].split("; "))) == {key.key for key in card.keys if key.printed}, card.id
        assert row["gives"] and row["next_step"] and row["blocked_by"], card.id


def test_queue_order_follows_the_rules_except_where_it_gives_a_reason():
    def rule(row):
        return -int(row["value"]), int(row["effort"]), row["access"] != "open", row["card"]

    kept = [rule(row) for row in read("queue.csv") if not row["moved"]]
    assert kept == sorted(kept)


def test_queue_depends_on_real_cards_and_tables_that_come_first():
    queue = read("queue.csv")
    rank = {row["card"]: int(row["rank"]) for row in queue}
    for row in queue:
        for name in filter(None, row["depends_on"].split("; ")):
            if name.startswith("table:"):
                assert name.removeprefix("table:") in MAP.tables, row["card"]
            else:
                assert name in CARDS, row["card"]
                assert rank.get(name, 0) < rank[row["card"]], row["card"]


def test_readme_first_section_has_the_numbers_of_the_cards():
    answer = section("A resposta")
    read_now = sum(card.silo.status == "read" for card in CARDS.values())
    for text in (f"Mapeamos **{len(CARDS)} fontes**", f"O SILO-BZ lê **{read_now}** delas",
                 f"Vale a pena ingerir **{len(CANDIDATES)}**"):
        assert text in answer
    # the other numbers: "as 3 mais úteis" and the scale of the value, 1 to 3
    assert Counter(re.findall(r"\d+", answer)) == Counter(
        [str(len(CARDS)), str(read_now), str(len(CANDIDATES)), "3", "1", "3"])
    useful = next(line for line in answer.splitlines() if "mais úteis" in line)
    named = [name for _, name in LINK.findall(useful)]
    assert len(set(named)) == 3
    assert all(CANDIDATES[name].value.score == 3 for name in named)


def test_readme_links_only_to_cards():
    links = LINK.findall(WRITTEN)
    assert links and WRITTEN.count("(cards/") == len(links)
    for group, name in links:
        assert name in CARDS and CARDS[name].group == group, name


def test_readme_queue_tables_are_equal_to_the_queue():
    queue = {row["card"]: row for row in read("queue.csv")}
    groups = section("O que ingerir primeiro").split("\n### ")[1:]
    assert len(groups) == 3
    for text in groups:
        found = rows(text)[1:]
        assert 1 <= len(found) <= 6
        for rank, source, gives, value, effort, step in found:
            row = queue[LINK.search(source)[2]]
            assert [rank, gives, value, effort, step] == [
                row[name] for name in ("rank", "gives", "value", "effort", "next_step")]


def test_readme_loaded_tables_have_the_counts_of_the_linked_store():
    counts = json.loads((STORE.parent / "linked" / "cvm" / "counts.json").read_text(encoding="utf-8"))["rows"]
    shown = {LINK.search(row[0])[2]: int(row[2].replace(".", ""))
             for row in rows(section("Já carregadas neste repositório"))[1:]}
    assert shown == {"fre_subsidiaries": counts["company_control"], "fre_auditor": counts["service"],
                     "audit_opinion": counts["audit_opinion"]}
    assert all(CARDS[name].silo.status == "read" for name in shown)  # the page says that SILO-BZ reads them too


def test_readme_names_every_card_that_was_not_opened():
    """The rule that the page gives: `opened` is empty and SILO-BZ does not read the source."""
    text = section("Não abrimos")
    empty = {name for name, card in CARDS.items() if not card.opened}
    read_now = {name for name in empty if CARDS[name].silo.status == "read"}
    assert {name for row in rows(text) for _, name in LINK.findall(row[1])} == empty - read_now
    assert [int(count) for count in re.findall(r"\*\*(\d+) fichas\*\*", text)] == [
        len(empty - read_now), len(read_now)]


def test_readme_lists_no_stopped_load_as_a_file_that_silo_downloads():
    named = {name for row in rows(section("Partes não lidas de arquivos que o SILO já baixa"))
             for _, name in LINK.findall(row[1])}
    assert named and all(CANDIDATES[name].silo.status != "stopped" for name in named)


def test_readme_quotes_the_terms_of_the_cards():
    quotes = re.findall(r"“([^”]+)”", section("Licenças e bloqueios"))
    assert quotes
    terms = [card.terms.quote for card in CARDS.values() if card.terms.read]
    for quote in quotes:
        assert any(quote in text for text in terms), quote


def test_readme_ontology_counts_the_candidate_cards():
    entities = Counter(name for card in CANDIDATES.values() for name in set(card.feeds.entities))
    triples = Counter(triple for card in CANDIDATES.values() for triple in {
        (part.subject, part.relation, part.object) for part in card.feeds.relations})
    relations = Counter(name for card in CANDIDATES.values() for name in {
        part.relation for part in card.feeds.relations})
    shown = rows(section("Rascunho da ontologia"))
    split = next(place for place, row in enumerate(shown) if row[0] == "Relação")
    assert {row[0].strip("`"): int(row[2]) for row in shown[1:split]} == entities
    assert {row[0].strip("`"): int(row[2]) for row in shown[split + 1:]} == relations
    assert {(subject, row[0].strip("`"), other): int(count) for row in shown[split + 1:]
            for subject, other, count in re.findall(r"(\w+) → (\w+) \((\d+)\)", row[3])} == triples
