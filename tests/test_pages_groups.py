"""One company per economic group: the control links, their quotes and the selection. No download."""
import copy
import csv

import pytest

from src.pages.cache import UNIVERSE_CSV
from src.pages.groups import NAMES, link_problems, load_evidence, load_links, mentions, selected_children


def universe():
    with open(UNIVERSE_CSV, encoding="utf-8", newline="") as handle:
        return {int(row["cd_cvm"]): row for row in csv.DictReader(handle)}


def test_every_quote_is_on_the_recorded_page_of_the_notes():
    links = load_links()
    assert links
    assert link_problems(links, load_evidence()) == []


def test_no_selected_company_is_controlled_by_another_one():
    links, selected = load_links(), universe()
    assert selected_children(links, set(selected)) == []
    for link in links:
        # The quote comes from the filing of the parent that the selection uses.
        assert selected[link["parent_cd_cvm"]]["id_doc"] == str(link["parent_id_doc"])
        assert link["child_cd_cvm"] not in selected


@pytest.mark.parametrize("change, problem", [
    ({"quote": "controlada Empresa Inventada S.A."}, "the quote is not on page"),
    ({"quote": " "}, "the quote is not on page"),
    ({"notes_page": 999}, "no recorded text of page 999"),
])
def test_a_wrong_link_is_found(change, problem):
    links = load_links()
    assert problem in link_problems([links[0] | change], load_evidence())[0]


def test_a_changed_page_is_found():
    evidence = copy.deepcopy(load_evidence())
    evidence[0]["text"] += " "
    assert "hash does not match" in link_problems([], evidence)[0]


def test_both_ends_of_a_link_in_the_selection_are_found():
    link = load_links()[0]
    child, parent = link["child_cd_cvm"], link["parent_cd_cvm"]
    assert len(selected_children([link], {child, parent})) == 1
    assert selected_children([link], {child}) == selected_children([link], {parent}) == []


def test_a_mention_near_a_word_of_control_is_listed_for_a_person():
    pages = ["A controlada Klabin S.A. emitiu", "A KLABIN\r\né subsidiária", "Venda para a Klabin S.A.", "controlada Outra"]
    found = mentions(pages, {12653, 19739})
    assert [number for number, _ in found[12653]] == [1, 2] and list(found) == [12653]
    assert mentions(["subsidiárias localizadas no Sul"], {19739}) == {}
    with pytest.raises(ValueError, match="no name in NAMES"):
        mentions(pages, {1})


def test_the_guard_has_a_name_for_every_selected_company():
    assert set(universe()) <= set(NAMES)
