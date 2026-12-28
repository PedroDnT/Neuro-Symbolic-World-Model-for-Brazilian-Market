"""Create a self-contained review workbook with clickable IDs and audited cached formulas."""

from design import read
from pathlib import Path
import pandas as pd, numpy as np, xlsxwriter as xl
from xlsxwriter.utility import xl_col_to_name
import datetime
from openpyxl import load_workbook

out = Path("test_slack")
path = "FIDC_Folga_Incremental.xlsx"
wb = xl.Workbook(path, {"strings_to_formulas": False, "strings_to_urls": False})
wb.set_properties(
    {
        "title": "Folga de subordinação • FIDCs",
        "created": datetime.datetime(2026, 12, 27),
    }
)
dark = "#0D3534"
green = "#00685B"
pale = "#EFF6F1"
text = "#153330"


def fmt(**k):
    return wb.add_format(
        dict(font_name="Calibri", font_size=11, font_color=text, valign="vcenter") | k
    )


title = fmt(bold=True, font_size=18, bg_color=dark, font_color="#FFFFFF", indent=1)
sub = fmt(font_size=11, bg_color="#D9EBDA", font_color=dark, indent=1, text_wrap=True)
head = fmt(
    font_color="white", bg_color=green, bold=True, text_wrap=True, align="center"
)
warn = fmt(bg_color="#FBE1D5", font_color="#8B3213")
brand = fmt(font_color=green, bold=True, font_size=13)
model = {
    "A": "A · Tabular",
    "B": "B · Grafo",
    "C": "C · Relacional",
    "A10": "A10 · Controle",
}
variant = {
    "base": "Sem piso ou folga",
    "slack": "Só folga",
    "coverage": "Só disponibilidade",
    "floor": "Só piso",
    "both": "Piso e folga",
    "full": "Bloco completo",
    "wide": "Folga ampliada",
}
scope = {"all": "Todos", "covered": "Com folga"}
kind = {
    "sub_min": "Subordinadas / PL",
    "senior_max": "Teto sênior / PL",
    "pl_senior_min": "Mínimo PL / sênior",
    "reject": "Excluído",
}
formats = {
    "g": "0.0000;[Red](0.0000);0.0000",
    "p": "0.00%;[Red](0.00%);0.00%",
    "v": "0.0000%;[Red](0.0000%);0.0000%",
    "d": "+0.0000;[Red]-0.0000;0.0000",
    "n": "#,##0",
    "c": "+0.00;[Red]-0.00;0.00",
    "s": "+0;[Red]-0;0",
    "pp": "+0.0000;[Red]-0.0000;0.0000",
    "date": "yyyy-mm-dd",
    "time": "yyyy-mm-dd hh:mm",
}


def cf(tag, alt):
    k = dict(bg_color=pale if alt else "#FFFFFF")
    if tag in formats:
        k.update(num_format=formats[tag], align="right")
    if tag == "link":
        k.update(font_color="#08685B", underline=True)
    if tag == "long":
        k.update(text_wrap=True)
    return fmt(**k)


styles = {(u, i): cf(u, i) for u in [*formats, "link", "long", "txt"] for i in [0, 1]}


def make(
    name, label, info, columns, types, width, rows, freeze=2, high=21, formula=None
):
    w = wb.add_worksheet(name)
    w.hide_gridlines(2)
    w.set_zoom(90)
    w.freeze_panes(4, freeze)
    w.set_tab_color(green)
    w.set_landscape()
    w.fit_to_pages(1, 0)
    w.repeat_rows(0, 3)
    n = len(columns)
    assert n == len(types) == len(width)
    w.merge_range(0, 0, 0, n - 1, label, title)
    w.set_row(0, 37)
    w.merge_range(1, 0, 1, n - 1, info, sub)
    w.set_row(1, 31)
    w.set_row(2, 6)
    w.set_row(3, 33)
    for i, (c, wd) in enumerate(zip(columns, width)):
        w.write(3, i, c, head)
        w.set_column(i, i, wd)
    for ix, row in enumerate(rows, 4):
        assert len(row) == n, (name, len(row), n)
        w.set_row(ix, high)
        for j, (v, typ) in enumerate(zip(row, types)):
            fs = styles[typ, ix % 2]
            if pd.isna(v):
                w.write_blank(ix, j, None, fs)
            elif typ == "link":
                url = (
                    "https://fnet.bmfbovespa.com.br/fnet/publico/downloadDocumento?id="
                    + str(int(v))
                )
                w.write_url(ix, j, url, fs, str(int(v)))
            elif typ in ("time", "date"):
                w.write_datetime(ix, j, pd.Timestamp(v).floor("s").to_pydatetime(), fs)
            elif formula and j in formula:
                w.write_formula(
                    ix, j, formula[j].replace("@", str(ix + 1)), fs, float(v)
                )
            else:
                w.write(ix, j, v, fs)
    w.autofilter(3, 0, 3 + len(rows), n - 1)
    return w


s = read(out / "summary.csv").set_index(["scope", "model", "variant"])
p = read(out / "paired.csv")
q = p[p.variant.eq("slack") & p.ref.eq("base")]
rows = []
for r in q.itertuples():
    a = s.loc[r.scope, r.model, r.ref]
    b = s.loc[r.scope, r.model, r.variant]
    rows.append(
        [
            scope[r.scope],
            model[r.model],
            a.gini,
            b.gini,
            r.gini,
            a.hits,
            b.hits,
            r.hits,
            a.events,
            a.recall,
            b.recall,
            a.alerts,
            a.known,
            a.n,
        ]
    )
w = make(
    "Resumo",
    "Efeito de acrescentar apenas a folga",
    "Jan/24 a mar/26  •  A, B e C usam o mesmo universo. A10 é o controle compacto. A fila “Com folga” refaz o corte mensal apenas entre observações cobertas.",
    [
        "Fila",
        "Modelo",
        "Gini sem",
        "Gini com",
        "Δ Gini",
        "Acertos sem",
        "Acertos com",
        "Δ acertos",
        "Eventos",
        "Captura sem",
        "Captura com",
        "Vagas",
        "Rótulos",
        "Fundos-mês",
    ],
    ["txt", "txt", "g", "g", "d", "n", "n", "s", "n", "p", "p", "n", "n", "n"],
    [16, 21, 12, 12, 12, 12, 12, 12, 12, 13, 13, 11, 12, 14],
    rows,
    high=27,
    formula={4: "=D@-C@", 7: "=G@-F@", 9: "=F@/I@", 10: "=G@/I@"},
)
notes = [
    "A usa dados do próprio fundo. B acrescenta estatísticas dos vizinhos. C aprende mensagens por relação usando previsões temporais de A.",
    "O teste central mantém a subordinação observada e todos os demais campos. Acrescenta a folga corrente ao fundo e aos pares quando aplicável.",
    "A fila é fechada antes dos rótulos. Ausentes ocupam vaga quando selecionados. O Gini agregado usa os desfechos conhecidos.",
    "Evento significa alta da inadimplência de pelo menos 5 p.p. de m+2 a m+7, com três ou mais meses observados. Um FIDC pode gerar vários eventos.",
    "Os intervalos pareados por fundo estão na aba Comparações. A aba Cenários separa o percentual do piso da informação de que existe um documento.",
    "Na aba Folga, os valores do piso e da proteção estão em % do PL e a folga em pontos percentuais. Valor negativo é indicação para conferência.",
    "Os protocolos nas abas de evidência abrem o documento público no Fundos.NET. A entrega histórica é uma aproximação da disponibilidade pública.",
]
w.write(13, 0, "Como ler", brand)
for i, t in enumerate(notes, 14):
    w.merge_range(i, 0, i, 13, t, sub)
    w.set_row(i, 27)
mo = read(out / "monthly.csv")
a = mo[mo.variant == "base"].merge(
    mo[mo.variant == "slack"],
    on=["scope", "model", "month", "n", "events", "alerts", "known"],
    suffixes=("_a", "_b"),
    validate="1:1",
)
rows = [
    [
        scope[r.scope],
        model[r.model],
        r.month,
        r.n,
        r.known,
        r.events,
        r.alerts,
        r.hits_a,
        r.hits_b,
        r.hits_b - r.hits_a,
        r.unknown_selected_a,
        r.unknown_selected_b,
        r.gini_a,
        r.gini_b,
    ]
    for r in a.itertuples()
]
make(
    "Mensal",
    "Captura por competência",
    "O orçamento de alertas corresponde ao teto de 10% dos fundos de cada competência. Desempate por CNPJ crescente. Os Ginis mensais não devem ser somados.",
    [
        "Fila",
        "Modelo",
        "Mês",
        "Fundos",
        "Rótulos",
        "Eventos",
        "Vagas",
        "Acertos sem",
        "Acertos com",
        "Δ acertos",
        "Sem rótulo na fila antes",
        "Sem rótulo na fila depois",
        "Gini sem",
        "Gini com",
    ],
    ["txt", "txt", "txt"] + ["n"] * 6 + ["s", "n", "n", "g", "g"],
    [16, 21, 12, 10, 10, 11, 10, 12, 12, 12, 17, 17, 13, 13],
    rows,
    freeze=3,
    formula={9: "=I@-H@"},
)
o = read(out / "observed.csv")
rows = [
    [
        r.period.capitalize(),
        r.fund,
        r.month,
        r.xml,
        r.id,
        r.page,
        r.floor_pp / 100,
        r.observed_pp / 100,
        r.slack_pp,
        r.decision[:10],
        r.report_filed,
        r.filed,
        r.reference,
        r.effective_override,
        kind[r.kind],
        r.clause,
        r.origin,
    ]
    for r in o.itertuples()
]
w = make(
    "Folga",
    "Subordinação por fundo e competência",
    "A margem normalizada é medida em pontos percentuais do PL. Para piso PL/sênior e teto sênior/PL, a proteção observada equivale a 1 menos sênior/PL.",
    [
        "Período",
        "CNPJ do FIDC",
        "Mês",
        "Informe",
        "Regulamento",
        "Página",
        "Piso",
        "Proteção",
        "Folga (p.p.)",
        "Decisão até",
        "Entrega do informe",
        "Entrega da regra",
        "Referência",
        "Vigência explícita",
        "Base original",
        "Cláusula",
        "Leitura",
    ],
    [
        "txt",
        "txt",
        "txt",
        "link",
        "link",
        "n",
        "v",
        "v",
        "pp",
        "date",
        "time",
        "time",
        "date",
        "date",
        "txt",
        "long",
        "txt",
    ],
    [13, 21, 12, 14, 17, 10, 14, 14, 14, 15, 22, 22, 16, 16, 25, 39, 16],
    rows,
    freeze=3,
    high=32,
    formula={8: "=(H@-G@)*100"},
)
w.conditional_format(
    4, 8, 3 + len(o), 8, {"type": "cell", "criteria": "<", "value": 0, "format": warn}
)
f = read(out / "floors.csv")
rows = [
    [
        r.fund,
        r.id,
        r.origin,
        "Sim" if r.strict else "Não",
        kind[r.kind],
        r.threshold,
        r.floor,
        r.page,
        r.clause,
        r.time,
        r.reference,
        r.effective_override,
        r.notes,
        r.sha256_pdf,
    ]
    for r in f.sort_values(["fund", "time"]).itertuples()
]
make(
    "Pisos",
    "Extrações contratuais por versão",
    "A coluna de evidência estrita exige CNPJ no texto e percentual na página. A vigência e os saldos de cada mês são verificados depois. A aba Folga mostra onde o cálculo foi possível.",
    [
        "CNPJ do FIDC",
        "Regulamento",
        "Leitura",
        "Evidência estrita",
        "Razão contratual",
        "Limiar original",
        "Piso sobre PL",
        "Página",
        "Cláusula",
        "Protocolo em",
        "Referência",
        "Vigência explícita",
        "Interpretação",
        "SHA-256 do PDF",
    ],
    [
        "txt",
        "link",
        "txt",
        "txt",
        "txt",
        "v",
        "v",
        "n",
        "long",
        "time",
        "date",
        "date",
        "long",
        "txt",
    ],
    [21, 17, 14, 14, 25, 16, 16, 10, 38, 22, 16, 16, 76, 70],
    rows,
    high=48,
)
e = read("extra/evidence.csv")
rows = [
    [
        r.fund,
        r.id,
        r.filed,
        r.reference,
        kind[r.kind],
        r.threshold,
        r.page,
        r.clause,
        r.notes,
    ]
    for r in e.itertuples()
]
make(
    "Revisão",
    "Amostra adicional de 63 regulamentos",
    "Uma versão por mês de entrega, sem repetir fundo. As exclusões preservam a justificativa e a localização da evidência.",
    [
        "CNPJ do FIDC",
        "Protocolo",
        "Entrega",
        "Referência",
        "Decisão",
        "Limiar",
        "Página",
        "Cláusula",
        "Justificativa",
    ],
    ["txt", "link", "time", "date", "txt", "v", "n", "long", "long"],
    [21, 15, 22, 16, 25, 13, 10, 38, 85],
    rows,
    high=64,
)
rows = [
    [
        scope[r.scope],
        model[r.model],
        variant[r.variant],
        r.n,
        r.known,
        r.events,
        r.alerts,
        r.gini,
        r.hits,
        r.recall,
        r.covered_hits,
        r.other_hits,
        r.unknown_selected,
    ]
    for r in s.reset_index().itertuples()
]
make(
    "Cenários",
    "Resultados de todos os controles",
    "A folga ampliada inclui as leituras manuais com apenas uma ou nenhuma das duas confirmações automáticas. As capturas cobertas usam sempre a definição estrita.",
    [
        "Fila",
        "Modelo",
        "Entradas adicionais",
        "Fundos-mês",
        "Rótulos",
        "Eventos",
        "Vagas",
        "Gini",
        "Acertos",
        "Captura",
        "Acertos com cobertura",
        "Acertos sem cobertura",
        "Vagas sem rótulo",
    ],
    ["txt", "txt", "txt", "n", "n", "n", "n", "g", "n", "p", "n", "n", "n"],
    [16, 21, 23, 15, 12, 11, 10, 12, 11, 12, 17, 17, 15],
    rows,
)
rows = [
    [
        scope[r.scope],
        model[r.model],
        variant[r.variant],
        variant[r.ref],
        r.gini,
        r.gini_lo,
        r.gini_hi,
        r.hits,
        r.hits_lo,
        r.hits_hi,
        r.wins,
        r.ties,
        r.losses,
        r.changed,
        r.new_hits,
        r.lost_hits,
    ]
    for r in p.itertuples()
]
make(
    "Comparações",
    "Diferenças pareadas entre cenários",
    "Cenário menos referência. Percentis de 1.000 reamostragens por fundo com escores fixos e filas reconstruídas. Os limites percentis de captura podem ser fracionários.",
    [
        "Fila",
        "Modelo",
        "Cenário",
        "Referência",
        "Δ Gini",
        "Limite 2,5%",
        "Limite 97,5%",
        "Δ acertos",
        "Limite 2,5%",
        "Limite 97,5%",
        "Meses acima",
        "Empates",
        "Meses abaixo",
        "Vagas trocadas",
        "Novos acertos",
        "Acertos perdidos",
    ],
    ["txt", "txt", "txt", "txt", "d", "d", "d", "s", "c", "c"] + ["n"] * 6,
    [16, 21, 23, 23, 13, 13, 13, 13, 13, 13, 11, 12, 12, 12, 13, 13],
    rows,
)
compact = read(out / "compact_posthoc.csv")
labels = {
    "base": "Dez variáveis",
    "flag": "Só indicador de cobertura",
    "floor": "Só piso",
    "subord": "Subordinação sobre cotas",
    "observable": "Proteção na mesma cobertura",
    "slack": "Folga",
}
rows = [
    [
        scope[r.scope],
        labels[r.ref],
        r.gini,
        r.hits,
        r.slack_minus_gini,
        r.gini_lo,
        r.gini_hi,
        r.slack_minus_hits,
        r.hits_lo,
        r.hits_hi,
    ]
    for r in compact.itertuples()
]
make(
    "Controle A10",
    "A10 • Diagnósticos exploratórios",
    "Folga menos cada alternativa. Comparações adicionais decididas depois do teste principal. A proteção na mesma cobertura usa exatamente o conjunto de linhas com folga.",
    [
        "Fila",
        "Acréscimo ao controle",
        "Gini",
        "Acertos",
        "Δ Gini",
        "IC 2,5%",
        "IC 97,5%",
        "Δ acertos",
        "IC 2,5%",
        "IC 97,5%",
    ],
    ["txt", "txt", "g", "n", "d", "d", "d", "s", "c", "c"],
    [16, 36, 12, 11, 13, 13, 13, 13, 13, 13],
    rows,
)
wb.close()
book = load_workbook(path, read_only=True, data_only=True)
assert len(book.sheetnames) == 8 and book["Folga"].max_row == len(o) + 4
for i, r in enumerate(q.itertuples(), 5):
    assert (
        book["Resumo"].cell(i, 8).value == r.hits
        and abs(book["Resumo"].cell(i, 5).value - r.gini) < 1e-10
    )
check = [row[8] for row in book["Folga"].iter_rows(min_row=5, values_only=True)]
assert np.allclose(check, o.slack_pp)
book.close()
print("PASS • eight sheets, cached deltas and all monthly slack values verified.")
