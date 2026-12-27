"""The keys of the committed rows: every CNPJ is valid, none is made of zeros, and no CPF is in store/linked."""
import json
import re
from pathlib import Path

import pytest

from src.linked.records import CPF_CANDIDATE, PRINTED_CPF, _is_cpf, check_cnpj

LINKED = Path(__file__).parents[1] / "store" / "linked"
FILES = sorted(LINKED.rglob("*.jsonl"))


def fields(path):
    with path.open("rb") as lines:
        for line in lines:
            yield from json.loads(line).items()


def holds_cpf(name, value):
    # The 64 digits of a hash can hold 11 decimal digits that look like a CPF.
    if not isinstance(value, str) or name.endswith("_sha256") and re.fullmatch(r"[0-9a-f]{64}", value):
        return False
    digits = ("".join(filter(str.isdigit, found)) for found in CPF_CANDIDATE.findall(value))
    return bool(PRINTED_CPF.search(value)) or any(map(_is_cpf, digits))


def test_the_store_has_the_files():
    assert {"company.jsonl", "company_control.jsonl", "service.jsonl"} <= {path.name for path in FILES}


@pytest.mark.parametrize("path", FILES, ids=lambda path: str(path.relative_to(LINKED)))
def test_every_cnpj_is_valid_and_none_is_zeros(path):
    faults = {(name, check_cnpj(value)[1]) for name, value in fields(path) if name.endswith("cnpj") and value}
    assert faults <= {(name, None) for name, _ in faults}


@pytest.mark.parametrize("path", FILES, ids=lambda path: str(path.relative_to(LINKED)))
def test_no_text_holds_a_cpf(path):
    for name, value in fields(path):
        assert not holds_cpf(name, value), f"{path.name}: {name}"


HASH = "a12345678909b".ljust(64, "c")  # holds an invented CPF with right check digits


@pytest.mark.parametrize("name, value, expected", [
    ("text_sha256", HASH, False),
    ("quote", HASH, True),
    ("text_sha256", HASH[:-1], True),
    ("text_sha256", HASH.upper(), True),
    ("text_sha256", HASH + "\n", True),
    ("text_sha256", "123.456.789-09", True),
    ("name", "Pessoa Exemplo 12345678909", True),
])
def test_only_a_whole_hash_in_a_hash_field_is_not_searched(name, value, expected):
    assert holds_cpf(name, value) is expected
