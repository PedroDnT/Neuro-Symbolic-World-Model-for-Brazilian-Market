"""Extract contemporaneous panel, avoiding any private-party personal IDs."""

import pandas as pd, numpy as np, re
from pathlib import Path
from defusedxml import ElementTree as ET
import math, collections

P = Path("data/xml")


def valid_cnpj(s):
    if len(s) != 14 or len(set(s)) < 2 or not s.isdigit():
        return False
    for idx, weights in [
        (12, [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]),
        (13, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]),
    ]:
        check = sum(int(z) * w for z, w in zip(s, weights)) % 11
        if int(s[idx]) != (0 if check < 2 else 11 - check):
            return False
    return True


def number(v):
    if v is None or not str(v).strip():
        return np.nan
    try:
        return float(v.strip().replace(",", "."))
    except ValueError:
        return np.nan


def num(node, name):
    return number(node.findtext(name)) if node is not None else np.nan


def navratio(v, pl):
    return np.sign(v) * np.log1p(abs(v) / pl) if pl > 0 else np.nan


def parse(raw, c, m):
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise ValueError("doctype")
    tree = ET.fromstring(raw)
    for elem in tree.iter():
        elem.tag = elem.tag.rsplit("}", 1)[-1]
    hdr = tree.find(".//CAB_INFORM")
    if hdr is None:
        raise ValueError("header")
    fund = re.sub(r"[ ./-]", "", hdr.findtext("NR_CNPJ_FUNDO", "") or "").zfill(14)
    classe = re.sub(r"[ ./-]", "", hdr.findtext("NR_CNPJ_CLASSE", "") or "")
    if c != fund or (classe and classe.zfill(14) != c):
        raise ValueError("identity")
    date = hdr.findtext("DT_COMPT", "").strip()
    if date != m[5:] + "/" + m[:4]:
        raise ValueError("month")
    if len(tree.findall(".//DESC_SERIE_CLASSE")) != 1:
        raise ValueError("tranches")
    pl = num(tree, ".//PATRLIQ/VL_PATRIM_LIQ")
    blocks = ["COMPMT_DICRED_AQUIS", "COMPMT_DICRED_SEM_AQUIS"]
    x = {}
    for prefix, block in zip(["V", "VI"], blocks):
        s = tree.find(".//" + block)
        x[prefix + "_due"] = num(s, "VL_SOM_PRAZO_VENC")
        x[prefix + "_od"] = num(s, "VL_SOM_INAD_VENC")
        x[prefix + "_due30"] = num(s, "VL_PRAZO_VENC_30")
        x[prefix + "_od90"] = (
            np.nansum(
                [
                    num(s, "VL_INAD_VENC_" + b)
                    for b in [
                        "91_120",
                        "121_150",
                        "151_180",
                        "181_360",
                        "361_720",
                        "721_1080",
                        "1080",
                    ]
                ]
            )
            if np.isfinite(x[prefix + "_od"])
            else np.nan
        )
        x["early_" + ("retained" if prefix == "V" else "unretained") + "_nav"] = (
            navratio(num(s, "VL_SOM_PAGO_ANTCP"), pl)
        )
    values = collections.defaultdict(float)
    good = True
    for t in tree.find(".//DESC_SERIE_CLASSE"):
        kind = t.tag.split("_")[-1]
        qty, price = num(t, "QT_COTAS"), num(t, "VL_COTAS")
        if kind not in ("SENIOR", "SUBORD") or not (qty >= 0 and price >= 0):
            good = False
            continue
        values[kind] += qty * price
    total = sum(values.values())
    x["subordination_share"] = (
        values["SUBORD"] / total if good and total > 0 else np.nan
    )
    x["valid"] = (
        good
        and pl > 0
        and values["SENIOR"] > 0
        and 0 < values["SUBORD"] < pl
        and abs(total / pl - 1) <= 0.01
    )
    x["sub_pl"] = values["SUBORD"] / pl if x["valid"] else np.nan
    x["pl"] = pl
    x["senior_pl"] = values["SENIOR"] / pl if x["valid"] else np.nan
    for name, tag in [("repurchase", "RECOMP"), ("substitution", "SUBST")]:
        x[name + "_nav"] = navratio(
            num(tree, ".//DICRED_MES_ALIEN_" + tag + "/VL_DICRED_ALIEN"), pl
        )
    for name, tag in [("0", ""), ("30", "_30"), ("90", "_90"), ("gt360", "_MAIS_360")]:
        x["liquidity_" + name + "_nav"] = navratio(
            num(tree, ".//LIQUIDEZ/VL_ATIV_LIQDEZ" + tag), pl
        )
    for name, tag in [("buy", "COMPRA"), ("sell", "VENDA")]:
        a = [
            num(n, "TX_MEDIO")
            for n in tree.iter()
            if n.tag.startswith("TAXA_NEGOC_DICRED_MES_") and n.tag.endswith("_" + tag)
        ]
        v = [z / (100 + abs(z)) for z in a if np.isfinite(z) and z != 0]
        x[name + "_mean_bounded"] = np.median(v) if v else np.nan
        x[name + "_nonzero"] = float(bool(v)) if np.isfinite(a).any() else np.nan
    for name, tag in [
        ("subscriptions", "CAPT_MES"),
        ("redemptions", "RESG_MES"),
        ("requests", "RESG_SOLIC"),
    ]:
        f = tree.find(".//CAPTA_RESGA_AMORTI/" + tag)
        vs = (
            []
            if f is None
            else [
                num(o, "VL_TOTAL")
                if o.find("VL_TOTAL") is not None
                else num(o, "VL_COTAS")
                for o in f
            ]
        )
        x[name + "_nav"] = navratio(sum(vs), pl) if vs and min(vs) >= 0 else np.nan
    s = tree.find(".//CART_SEGMT")
    book = num(s, "VL_SOM_CART_SEGMT")
    segs = (
        []
        if s is None
        else [
            number(n.text) if not len(n) else number(n[0].text)
            for n in s
            if n.tag != "VL_SOM_CART_SEGMT"
        ]
    )
    x["sector_hhi"] = (
        sum((v / sum(segs)) ** 2 for v in segs)
        if len(segs) == 11
        and book > 0
        and min(segs) >= 0
        and np.isclose(sum(segs), book, rtol=1e-9, atol=0.06)
        and sum(segs) > 0
        else np.nan
    )
    edges = {}
    for suffix in ["", "_CRED_EXISTE"]:
        for elem in tree.findall(".//CEDENT" + suffix):
            cj = re.sub(
                r"[ ./-]", "", elem.findtext("NR_PF_PJ_CEDENT" + suffix, "") or ""
            )
            sh = num(elem, "PR_CEDENT" + suffix)
            if valid_cnpj(cj) and 0 < sh <= 100:
                edges[cj] = max(sh, edges.get(cj, 0))
    return x, edges
