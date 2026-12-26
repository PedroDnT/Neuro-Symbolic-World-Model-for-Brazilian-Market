"""Build the fixture of extractor v2: an invented store, a mocked endpoint and the real output of the CLI on them.

Run: python -m tests.fixtures.extraction_v2.make
"""
from __future__ import annotations

import csv
import json
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import httpx2

from src.extraction_v2.cli import main
from src.extraction_v2.schemas import Extraction
from src.pages.store import INDEX_FIELDS, text_hash, write_index, write_pages
from src.pages.universe import COLUMNS

HERE = Path(__file__).parent
MODEL = "invented/model-1"
COMPANY, EMPTY = 900101, 900102
START = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)

HEADER = "EMPRESA INVENTADA UM S.A.\r\nNotas explicativas (dados inventados)\r\n(Em milhares de reais)\r\n"
PAGES = {
    10: HEADER + (
        "15 Empréstimos, financiamentos e debêntures\r\nConsolidado\r\n"
        "Modalidade Encargos Circulante Não circulante Total 2025 Total 2024\r\n"
        "Debêntures 1ª emissão CDI + 1,50% a.a. 200.000 800.000 1.000.000 1.100.000\r\n"
        "BNDES TJLP + 2,10% a.a. 50.000 250.000 300.000 350.000\r\n"
        "Banco Alfa, em dólar com swap para o CDI, 4,20% a.a. 100.000 400.000 500.000 620.000\r\n"
        "Captações junto ao Banco Beta: IPCA + 5,00% a.a., 30.000 no circulante e 170.000 no não circulante.\r\n"
    ),
    11: HEADER + (
        "15.1 Cronograma de vencimento\r\nConsolidado\r\nVencimento 2025\r\nCirculante 380.000\r\n2027 420.000\r\n"
        "2028 a 2030 700.000\r\n2031 em diante 500.000\r\nTotal 2.000.000\r\n"
        "15.2 Risco de liquidez: fluxos de caixa não descontados, com arrendamentos\r\n"
        "Até 1 ano De 1 a 3 \r\nanos\r\nAcima de 3 \r\nanos Total\r\n"
        "Empréstimos, debêntures e arrendamentos 610.000 1.050.000 1.900.000 3.560.000\r\n"
    ),
    12: HEADER + (
        "15.3 Cláusulas restritivas\r\nÍndice Limite 2025\r\nDívida líquida / EBITDA ≤ 3,50 2,10\r\n"
        "Capital de terceiros sobre o ativo ≤ 60% 48%\r\n"
        "A Companhia deve manter patrimônio líquido não inferior a R$ 500 milhões, apurado anualmente.\r\n"
        "A dívida bruta sobre o patrimônio líquido tem o limite contratual de 0,80x.\r\n"
        "Os índices foram cumpridos em 31 de dezembro de 2025.\r\n"
    ),
}
UNIT = {"unit": "thousand", "unit_as_written": "Em milhares de reais"}


def debt(quote: str, amounts: list[str], indexer: str, **changes) -> dict:
    return {
        "page": 10, "quote": quote, "instrument": None, "lender": None, "stated_rate": None, "indexer": indexer,
        "currency": "BRL", "swapped_to_cdi": False, "amounts": amounts, **UNIT, **changes,
    }


def bucket(quote: str, label: str, amount: str, **changes) -> dict:
    return {
        "page": 11, "quote": quote, "period_label": label, "period_basis": "calendar", "first_year": None,
        "starts_after_first_year": False, "last_year": None, "from_months": None, "to_months": None,
        "amount_basis": "carrying", "includes_leases": False, "amounts": [amount], "printed_as_outflow": False, **UNIT,
        **changes,
    }


def covenant(quote: str, metric: str, name: str, comparator: str, threshold: str, level: str | None, **changes) -> dict:
    return {
        "page": 12, "quote": quote, "metric": metric, "metric_as_written": name, "comparator": comparator,
        "threshold": threshold, "current_level": level, "level_unit": "times", "unit": None, "unit_as_written": None,
        "test_frequency": "not_stated", "instrument": None, "compliance_status": "complied", **changes,
    }


ROW = "Empréstimos, debêntures e arrendamentos 610.000 1.050.000 1.900.000 3.560.000"
RELATIVE = {"period_basis": "relative", "amount_basis": "undiscounted", "includes_leases": True}
BNDES = debt("BNDES TJLP + 2,10% a.a. 50.000 250.000 300.000 350.000", ["300.000"], "TJLP_TLP", lender="BNDES",
             stated_rate="TJLP + 2,10% a.a.")
FIRST = {
    "debt_lines": [
        debt("Debêntures 1ª emissão CDI + 1,50% a.a. 200.000 800.000 1.000.000 1.100.000", ["1.000.000"], "CDI",
             instrument="Debêntures 1ª emissão", stated_rate="CDI + 1,50% a.a."),
        {**BNDES, "amounts": ["305.000"]},  # an invented amount: the retry corrects it
        debt("Banco Alfa, em dólar com swap para o CDI, 4,20% a.a. 100.000 400.000 500.000 620.000", ["500.000"], "USD",
             currency="USD", swapped_to_cdi=True, lender="Banco Alfa", stated_rate="4,20% a.a."),
        debt("Captações junto ao Banco Beta: IPCA + 5,00% a.a., 30.000 no circulante e 170.000 no não circulante.",
             ["30.000", "170.000"], "IPCA", lender="Banco Beta", stated_rate="IPCA + 5,00% a.a."),
        debt("Banco Gama CDI + 9,99% a.a. 77.000 88.000", ["88.000"], "CDI", lender="Banco Gama"),  # no such line
    ],
    "maturity_buckets": [
        bucket("Circulante 380.000", "Circulante", "380.000", period_basis="relative", from_months=0, to_months=12),
        bucket("2027 420.000", "2027", "420.000", first_year="2027", last_year="2027"),
        bucket("2028 a 2030 700.000", "2028 a 2030", "700.000", first_year="2028", last_year="2030"),
        bucket("2031 em diante 500.000", "2031 em diante", "500.000", first_year="2031"),
        bucket(ROW, "Até 1 ano", "610.000", from_months=0, to_months=12, **RELATIVE),
        bucket(ROW, "De 1 a 3 anos", "1.050.000", from_months=12, to_months=36, **RELATIVE),
        bucket(ROW, "Acima de 3 anos", "1.900.000", from_months=36, **RELATIVE),
        bucket("Total 2.000.000", "2027", "", first_year="2027", last_year="2027", amounts=[]),  # not for the retry
    ],
    "covenants": [
        covenant("Dívida líquida / EBITDA ≤ 3,50 2,10", "net_debt_to_ebitda", "Dívida líquida / EBITDA", "<=", "3,50", "2,10"),
        covenant("Capital de terceiros sobre o ativo ≤ 60% 48%", "other", "Capital de terceiros sobre o ativo", "<=", "60",
                 "48", level_unit="percent"),
        covenant("patrimônio líquido não inferior a R$ 500 milhões, apurado anualmente", "equity", "patrimônio líquido",
                 ">=", "500", None, level_unit="reais", unit="million", unit_as_written="milhões", test_frequency="annual"),
        covenant("A dívida bruta sobre o patrimônio líquido tem o limite contratual de 0,80x", "debt_to_equity",
                 "dívida bruta sobre o patrimônio líquido", "not_stated", "0,80", None),
    ],
}
# The retry corrects 1 item, still invents another one, and repeats an item that was accepted.
RETRY = {"debt_lines": [BNDES, FIRST["debt_lines"][4], FIRST["debt_lines"][0]], "maturity_buckets": [], "covenants": []}

PRICES = {"source": "invented", "data": [{
    "id": MODEL, "pricing": {"prompt": "0.0000003", "completion": "0.0000012"},
    "supported_parameters": ["max_tokens", "structured_outputs"], "architecture": {"input_modalities": ["text", "image"]},
}]}


def dump(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def write_store(directory: Path) -> None:
    """The store of the 2 invented companies. The second one has no located page."""
    received, universe, index = "2026-02-01", [], []
    for rank, (cd_cvm, name) in enumerate([(COMPANY, "EMPRESA INVENTADA UM S.A."), (EMPTY, "EMPRESA INVENTADA DOIS S.A.")], 1):
        filing = {"cd_cvm": cd_cvm, "id_doc": cd_cvm * 10 + 1, "version": 1, "received": received}
        pages = [
            {**filing, "page": number, "located_by": ["debt"], "text": text, "text_sha256": text_hash(text)}
            for number, text in PAGES.items()
        ] if cd_cvm == COMPANY else []
        write_pages(directory / "pages", cd_cvm, pages)
        universe.append({
            **dict.fromkeys(COLUMNS, ""), **filing, "rank": rank, "cnpj": f"00.000.00{rank}/0001-00", "name": name,
            "sector": "Inventado", "debt_brl": 2_000_000_000, "reference_date": "2025-12-31",
        })
        index.append({
            **dict.fromkeys(INDEX_FIELDS, ""), **filing, "name": name, "status": "ok" if pages else "no_located_page",
            "reason": "" if pages else "no page meets the rule (invented)", "pages_total": 20, "pages_located": len(pages),
            "picture_pages": "12" if pages else "",
        })
    write_index(directory / "pages", index)
    with open(directory / "universe_round1.csv", "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(universe)


def completion(value, *, cost: float = 0.01, model: str = "invented/model-1-20260101") -> httpx2.Response:
    content = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return httpx2.Response(200, json={
        "id": "x", "model": model, "provider": "Invented",
        "usage": {"prompt_tokens": 1000, "completion_tokens": 100, "cost": cost},
        "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}],
    })


def endpoint(request: httpx2.Request) -> httpx2.Response:
    """The mocked endpoint: the saved first reply, and the saved retry when the request lists failed items."""
    text = json.loads(request.content)["messages"][1]["content"]
    name, cost = ("retry", 0.004) if "=== items of your last answer" in text else ("first", 0.01)
    return completion((HERE / "mock" / f"{name}.json").read_text(encoding="utf-8"), cost=cost)


def write_inputs() -> None:
    write_store(HERE / "store")
    for name, reply in (("first", FIRST), ("retry", RETRY)):
        dump(HERE / "mock" / f"{name}.json", Extraction.model_validate(reply).model_dump())
    dump(HERE / "mock" / "prices.json", PRICES)


def build(out: Path, ledger: Path) -> int:
    """Run the CLI on the committed inputs. It needs a key in the environment, but nothing leaves the process."""
    http = httpx2.Client(transport=httpx2.MockTransport(endpoint))
    return main(
        ["all", "--model", MODEL, "--reader", "text", "--out", str(out), "--store", str(HERE / "store"), "--cap", "1",
         "--prices", str(HERE / "mock" / "prices.json"), "--ledger", str(ledger)],
        http_client=http, clock=lambda: START,
    )


def outputs(directory: Path) -> dict[str, bytes]:
    """The files that the CLI writes, by name."""
    paths = [*directory.glob("*.jsonl"), *directory.glob("*.json"), *(directory / "runs").rglob("*.json")]
    return {str(path.relative_to(directory)): path.read_bytes() for path in paths}


if __name__ == "__main__":
    os.environ["OPENROUTER_API_KEY"] = "invented-key"  # the endpoint is a function of this file
    write_inputs()
    for name in outputs(HERE):
        (HERE / name).unlink()
    with tempfile.TemporaryDirectory() as work:
        code = build(Path(work) / "out", Path(work) / "ledger.json")
        shutil.copytree(Path(work) / "out", HERE, dirs_exist_ok=True)
    raise SystemExit(code)
