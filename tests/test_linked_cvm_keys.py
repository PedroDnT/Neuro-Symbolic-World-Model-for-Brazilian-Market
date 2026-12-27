"""The keys of the committed rows: every CNPJ is valid, none is made of zeros, and no CPF is in store/linked."""
import json
from pathlib import Path

import pytest

from src.linked.records import CPF_CANDIDATE, PRINTED_CPF, _is_cpf, check_cnpj

LINKED = Path(__file__).parents[1] / "store" / "linked"
FILES = sorted(LINKED.rglob("*.jsonl"))


def fields(path):
    with path.open("rb") as lines:
        for line in lines:
            yield from json.loads(line).items()


def test_the_store_has_the_files():
    assert {"company.jsonl", "company_control.jsonl", "service.jsonl"} <= {path.name for path in FILES}


@pytest.mark.parametrize("path", FILES, ids=lambda path: str(path.relative_to(LINKED)))
def test_every_cnpj_is_valid_and_none_is_zeros(path):
    faults = {(name, check_cnpj(value)[1]) for name, value in fields(path) if name.endswith("cnpj") and value}
    assert faults <= {(name, None) for name, _ in faults}


@pytest.mark.parametrize("path", FILES, ids=lambda path: str(path.relative_to(LINKED)))
def test_no_text_holds_a_cpf(path):
    for name, value in fields(path):
        if isinstance(value, str):
            digits = ("".join(filter(str.isdigit, found)) for found in CPF_CANDIDATE.findall(value))
            assert not PRINTED_CPF.search(value) and not any(map(_is_cpf, digits)), f"{path.name}: {name}"
