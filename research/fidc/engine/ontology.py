"""Compile Neuro's typed schema into versioned facts; retrospective evidence is quarantined."""

import pandas as pd
import numpy as np
from pathlib import Path
from design import read, TRAIN, TEST

TYPES = {
    "administrator": ("administrator", "manages", "fund"),
    "manager": ("fund_manager", "manages", "fund"),
    "auditor": ("auditor", "audits", "fund"),
    "agency": ("rating_agency", "issued", "rating"),
    "cedente": ("fund", "receivables_from", "originator"),
    "custodian": ("custodian", "custodies", "fund"),
}
EXTRA = {TYPES["cedente"], TYPES["custodian"]}
PRED = {
    ("fund", "issued", "document"): (
        "local",
        "Protocolos e versões de informes. A relação indica vínculo de divulgação no FNET.",
    ),
    ("fund", "issued", "share"): (
        "local",
        "Saldos por tipo de cota no informe, sem presumir continuidade de uma série sem ISIN.",
    ),
    ("fund", "has_covenant", "covenant"): (
        "local",
        "Último piso verificável e margem do próprio fundo.",
    ),
    ("document", "restates", "document"): (
        "local",
        "Par inferido por fundo, competência e versões consecutivas, com entrega crescente.",
    ),
    ("fund", "has_rating", "rating"): (
        "local",
        "Nota de cota ou grupo de séries, limitada ao relatório elegível.",
    ),
    TYPES["administrator"]: (
        "rede",
        "Administradora declarada na edição histórica do informe.",
    ),
    TYPES["manager"]: (
        "rede",
        "Gestor explicitamente identificado no regulamento válido.",
    ),
    TYPES["custodian"]: (
        "rede",
        "Custodiante nomeado no regulamento válido. Extensão do mapa.",
    ),
    TYPES["auditor"]: ("rede", "Auditor nomeado no regulamento válido."),
    TYPES["agency"]: ("rede", "Agência identificada no relatório da cota."),
    TYPES["cedente"]: (
        "rede",
        "Cedente PJ e peso no informe. Extensão do estudo anterior.",
    ),
}
for k in ["share", "debenture", "fund"]:
    PRED["fund", "holds", k] = (
        "retrospectivo",
        "Informes de carteira somente depois do treino. Não entram nos escores.",
    )
PRED["issuer", "issued", "debenture"] = (
    "retrospectivo",
    "Cadastro de títulos verificado depois do último corte.",
)


def schema():
    s = read("schema/relacoes.csv")
    keys = set(s[["subject", "relation", "object"]].itertuples(index=False, name=None))
    assert (
        len(s) == len(keys) == 44
        and (s.candidatas > 0).sum() == 38
        and not (keys & EXTRA)
    )
    assert set(PRED) <= keys | EXTRA
    return s


def compile_facts(x, links, contracts, folder="inputs"):
    catalog = schema()
    registered = (
        set(
            catalog[["subject", "relation", "object"]].itertuples(
                index=False, name=None
            )
        )
        | EXTRA
    )
    tables = []

    def emit(triple, df, src, tgt, stamp, doc, scope="dated", period=None):
        assert triple in registered
        if not len(df):
            return
        t = pd.DataFrame(
            dict(
                src_type=triple[0],
                edge=triple[1],
                dst_type=triple[2],
                src=df[src].astype(str),
                dst=df[tgt].astype(str),
                available_at=df[stamp].astype(str),
                evidence=df[doc].astype(str),
                scope=scope,
                month="" if period is None else df[period].astype(str),
            )
        )
        assert (
            not (t[["src", "dst", "available_at"]].isin(["nan", "NaT", "None", ""]))
            .any()
            .any()
        )
        tables.append(t)

    events = read("docs/events.csv")
    emit(("fund", "issued", "document"), events, "fund", "id", "filed", "id")
    emit(
        ("fund", "issued", "document"), x, "fund", "xml", "filed", "xml", period="month"
    )
    revisions = read("docs/restates.csv")
    emit(
        ("document", "restates", "document"), revisions, "id", "previous", "filed", "id"
    )
    shares = read(Path(folder) / "tranches.csv").merge(
        x[["fund", "month", "xml", "filed"]], on="xml", validate="m:1"
    )
    shares["ref"] = (
        shares.xml.astype(str) + "/" + shares.role + "/" + shares.ordinal.astype(str)
    )
    emit(
        ("fund", "issued", "share"),
        shares,
        "fund",
        "ref",
        "filed",
        "xml",
        period="month",
    )
    dated = contracts.copy()
    dated["rule"] = dated.id.astype(str) + "/aggregate"
    dated["available"] = dated[["filed", "reference", "effective_override"]].max(axis=1)
    emit(
        ("fund", "has_covenant", "covenant"),
        dated,
        "fund",
        "rule",
        "available",
        "id",
        period="month",
    )
    e = links.merge(x[["xml", "filed"]], on="xml", validate="m:1")
    for role in ["administrator", "cedente"]:
        sub = e[e.role == role]
        a, b = ("fund", "entity") if role == "cedente" else ("entity", "fund")
        emit(TYPES[role], sub, a, b, "filed", "xml", period="month")
    for role in ["manager", "auditor", "custodian"]:
        sub = dated[dated[role].notna()]
        emit(TYPES[role], sub, role, "fund", "available", "id", period="month")
    grades = read("ratings/grades.csv")
    grades["rating"] = (
        grades.id.astype(str) + "/" + grades.groupby("id").cumcount().astype(str)
    )
    emit(("fund", "has_rating", "rating"), grades, "fund", "rating", "filed", "id")
    emit(TYPES["agency"], grades, "agency", "rating", "filed", "id")
    # Evidence from the CDA subsample is explicitly blocked from all predictors.
    holds = pd.read_csv("docs/holdings_sample.csv", dtype=str)
    assert set(holds.used_for_prediction) == {"0"}
    a = holds[holds.target_kind.eq("fund_share")].copy()
    a["share_id"] = "quota/" + a.target
    emit(("fund", "holds", "share"), a, "fund", "share_id", "filed", "id", "audit_only")
    emit(("fund", "holds", "fund"), a, "fund", "target", "filed", "id", "audit_only")
    bonds = pd.read_csv("docs/holdings_debenture_reference.csv", dtype=str)
    b = holds.merge(bonds, left_on="target", right_on="codigo", validate="m:1")
    b["seen"] = b[["filed", "observed_at"]].max(axis=1)
    emit(
        ("fund", "holds", "debenture"), b, "fund", "target", "seen", "id", "audit_only"
    )
    emit(
        ("issuer", "issued", "debenture"),
        b,
        "emissor_cnpj",
        "target",
        "seen",
        "codigo",
        "audit_only",
    )
    facts = pd.concat(tables, ignore_index=True)
    facts["available_at"] = pd.to_datetime(facts.available_at, format="mixed")
    assert (
        facts.loc[facts.scope.eq("dated"), "available_at"]
        .le(pd.Timestamp("2026-11-30 23:59:59"))
        .all()
    )
    return facts


def coverage(facts, roll, x):
    s = schema()
    out = []
    freq = facts.groupby(["src_type", "edge", "dst_type"]).size()
    for t in list(
        s[["subject", "relation", "object"]].itertuples(index=False, name=None)
    ) + sorted(EXTRA):
        a, r, b = t
        if "fund" in (a, b) and r == "sued_in":
            default = "O mapa cita outra categoria de fundo. Não houve processo ligado a este FIDC com data de conhecimento."
        elif "fund" in (a, b):
            default = "Sem vínculo datado com a coorte no treino."
        else:
            default = "Falta caminho histórico verificado até um FIDC da coorte. O papel da empresa ou do título não se transfere ao fundo."
        kind, note = PRED.get(t, ("sem vínculo", default))
        n = int(freq.get(t, 0))
        if not n and kind != "sem vínculo":
            kind = "sem vínculo"
        vals = [None, None]
        if kind == "rede":
            role = next(k for k, v in TYPES.items() if v == t)
            c = roll[roll.role.eq(role)].set_index("stage")
            vals = [int(c.loc[j, "connected"]) for j in ["train", "test"]]
            if vals[0] == 0:
                kind = "sem pares no treino"
                note += " Não havia pares no treino para estimar uma mensagem."
        out.append(
            dict(
                subject=a,
                relation=r,
                object=b,
                tipo="Extensão" if t in EXTRA else "Neuro",
                estado=kind,
                registros=n,
                conectados_treino=vals[0],
                conectados_teste=vals[1],
                nota=note,
            )
        )
    result = pd.DataFrame(out)
    assert len(result) == 46
    return result


if __name__ == "__main__":
    from design import assemble, nodes, make_graph, label

    x, ced, co = assemble()
    x = label(x)
    links = nodes(x, ced)
    _, roll = make_graph(x, links)
    facts = compile_facts(x, links, co)
    facts.to_csv("results/facts.csv", index=False)
    r = coverage(facts, roll, x)
    r.to_csv("results/ontology_coverage.csv", index=False)
    print(r.groupby(["tipo", "estado"]).size())
