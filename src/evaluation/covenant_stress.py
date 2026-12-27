"""Do the covenant levels of the trustee reports change the stress test?

The rules were fixed in docs/COVENANT_STRESS.md before this module was written.

Run:    python -m src.evaluation.covenant_stress
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TRUSTEE = ROOT / "store" / "linked" / "trustee"
INPUTS = Path(__file__).with_name("covenant_inputs.json")

LEVERAGE, COVERAGE = "net_debt_to_ebitda", "ebitda_to_interest"
BALANCE_DATE = "2025-12-31"
EBITDA_FALL, DOLLAR_RISE, RATE_RISE = 0.25, 0.30, 0.05
MIN_CORRELATION = 0.8


def _rows(name: str) -> list[dict]:
    return [json.loads(line) for line in (TRUSTEE / f"{name}.jsonl").read_text().splitlines()]


def headroom(metric: str, level: float, limit: float) -> float:
    """Distance to the limit as a fraction. Below 0 is a breach."""
    return 1 - level / limit if metric == LEVERAGE else 1 - limit / level


def tightest_covenants(companies: dict) -> dict:
    """For each company and ratio: (level, limit) of the row with the least headroom."""
    issuers = {r["asset_code"]: r["issuer_cnpj"] for r in _rows("instrument")}
    names = {c["cnpj"]: name for name, c in companies.items()}
    found: dict = {}
    for r in _rows("covenant_test"):
        name = names.get(issuers.get(r["asset_code"]))
        metric = r["metric"]
        if not name or r["state"] != "read" or r["period_end"] != BALANCE_DATE:
            continue
        if metric not in (LEVERAGE, COVERAGE) or r["level"] is None:
            continue
        pair = float(r["level"]), float(r["limit_value"])
        old = found.setdefault(name, {}).get(metric)
        if old is None or headroom(metric, *pair) < headroom(metric, *old):
            found[name][metric] = pair
    return found


def rank_correlation(a: list[float], b: list[float]) -> float:
    """Spearman correlation. Ties get their mean rank."""
    def ranks(v):
        order = sorted(v)
        return [order.index(x) + (order.count(x) + 1) / 2 for x in v]

    ra, rb = ranks(a), ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    return cov / (sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb)) ** 0.5


def evaluate(company: dict, covenants: dict) -> dict:
    net_debt = company["debt_short"] + company["debt_long"] - company["cash"] - company["investments"]
    ebitda = company["ebit"] - company["depreciation"]  # depreciation is filed as a negative value
    level, limit = covenants[LEVERAGE]
    rooms = [headroom(m, *pair) for m, pair in covenants.items()]
    out = {
        "leverage": net_debt / ebitda,
        "headroom": min(rooms),
        "ebitda_shock": headroom(LEVERAGE, level / (1 - EBITDA_FALL), limit),
        "dollar_shock": headroom(LEVERAGE, level * (1 + DOLLAR_RISE * company["fx_unhedged"] / net_debt), limit),
        "rate_shock": None,
        # the move that reaches the limit
        "ebitda_fall_to_breach": headroom(LEVERAGE, level, limit),
        "dollar_rise_to_breach": (limit / level - 1) * net_debt / company["fx_unhedged"]
        if company["fx_unhedged"] > 0 else None,
    }
    if COVERAGE in covenants:
        cov_level, floor = covenants[COVERAGE]
        interest = ebitda / cov_level  # the interest that gives the reported level
        out["ebitda_shock"] = min(out["ebitda_shock"], headroom(COVERAGE, cov_level * (1 - EBITDA_FALL), floor))
        out["rate_shock"] = headroom(COVERAGE, ebitda / (interest + RATE_RISE * net_debt), floor)
    return out


def main() -> dict:
    companies = json.loads(INPUTS.read_text())["companies"]
    covenants = tightest_covenants(companies)
    rows = {name: evaluate(companies[name], covenants[name]) for name in covenants}
    names = list(rows)
    rho = rank_correlation([-rows[n]["headroom"] for n in names], [rows[n]["leverage"] for n in names])
    shocks = ("ebitda_shock", "dollar_shock", "rate_shock")
    breaches = sorted({(n, s) for n in names for s in shocks if rows[n][s] is not None and rows[n][s] < 0})

    pct = lambda v: "" if v is None else f"{v:.0%}"
    print("company       headroom  leverage  EBITDA-25%  dollar+30%  rate+5pp  EBITDA fall / dollar rise to breach")
    for n in sorted(names, key=lambda n: rows[n]["headroom"]):
        r = rows[n]
        print(f"{n:12} {pct(r['headroom']):>9} {r['leverage']:>9.2f} {pct(r['ebitda_shock']):>11} "
              f"{pct(r['dollar_shock']):>11} {pct(r['rate_shock']):>9}  {pct(r['ebitda_fall_to_breach'])} / "
              f"{pct(r['dollar_rise_to_breach']) or '-'}")
    print(f"\ncompanies: {len(names)}  breaches: {breaches}  rank correlation: {rho:.2f}")
    print("covenants help" if breaches or rho < MIN_CORRELATION else "covenants do not help")
    return {"rows": rows, "breaches": breaches, "correlation": rho}


if __name__ == "__main__":
    main()
