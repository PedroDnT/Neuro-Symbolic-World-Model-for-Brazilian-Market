"""What SILO-BZ has: its table names, read from the SQL of 1 commit, and the list entries that a table already holds."""
from __future__ import annotations

import io
import re
import subprocess
import tarfile
from pathlib import Path

SECURIT = ["cvm_securit_fluxo", "cvm_securit_mensal", "cvm_securit_serie"]
# List entry -> the SILO-BZ tables that hold it. Read there in src/fetchers/cvm_config.py (the address), and in
# src/parsers/field_maps/ and src/pipeline/ (the table). A card on one of these entries cannot say "absent". A stopped
# table is still a table.
READS = {
    "cvm:cia_aberta-cad": ["cia_company"],
    "cvm:cia_aberta-doc-dfp": ["cia_account", "cia_filing", "cia_parecer", "cia_share_count"],
    "cvm:cia_aberta-doc-fca": ["cia_ticker"],
    "cvm:cia_aberta-doc-fre": ["cia_fre_capital", "cia_fre_free_float", "cvm_fre_outro_valor_mobiliario"],
    "cvm:cia_aberta-doc-ipe": ["cia_event"],
    "cvm:cia_aberta-doc-itr": ["cia_account", "cia_filing", "cia_parecer", "cia_share_count"],
    "cvm:cia_aberta-doc-vlmo": ["cvm_vlmo_filing", "cvm_vlmo_movement"],
    "cvm:fi-cad": [
        "cvm_fi_cad_hist", "cvm_fund_registry", "cvm_registro_classe", "cvm_registro_fundo", "cvm_registro_subclasse"],
    "cvm:fi-doc-balancete": ["cvm_fi_balancete_resumo"],
    "cvm:fi-doc-cda": ["cvm_fi_cda", "cvm_fi_cda_acoes", "cvm_fi_cda_cotas", "cvm_fi_cda_debentures"],
    "cvm:fi-doc-extrato": ["cvm_fi_extrato"],
    "cvm:fi-doc-inf_diario": ["cvm_fi_diario"],
    "cvm:fi-doc-lamina": ["cvm_fi_lamina"],
    "cvm:fi-doc-perfil_mensal": ["cvm_fi_perfil"],
    "cvm:fiagro-doc-inf_mensal": ["cvm_fiagro_mensal"],
    "cvm:fidc-doc-inf_mensal": [
        "cvm_fidc_aging", "cvm_fidc_cedente", "cvm_fidc_garantia", "cvm_fidc_mensal", "cvm_fidc_sacado", "cvm_fidc_scr",
        "cvm_fidc_setor", "cvm_fidc_tranche", "cvm_fidc_tranche_flows"],
    "cvm:fii-doc-dfin": ["cvm_fii_periodic"],
    "cvm:fii-doc-inf_anual": ["cvm_fii_periodic"],
    "cvm:fii-doc-inf_mensal": ["cvm_fii_mensal"],
    "cvm:fii-doc-inf_trimestral": ["cvm_fii_imovel", "cvm_fii_periodic"],
    "cvm:fip-doc-inf_quadrimestral": ["cvm_fip_periodic"],
    "cvm:fip-doc-inf_trimestral": ["cvm_fip_periodic"],
    "cvm:oferta-distrib": ["cvm_oferta_distrib_160", "cvm_oferta_distrib_400"],
    "cvm:securit-doc-dfin_cra": ["cvm_securit_dfin"],
    "cvm:securit-doc-dfin_cri": ["cvm_securit_dfin"],
    "cvm:securit-doc-inf_mensal_cra": SECURIT,
    "cvm:securit-doc-inf_mensal_cri": SECURIT,
    "cvm:securit-doc-inf_mensal_ots": SECURIT,
    "fre:acao_entregue": ["cvm_fre_acao_entregue"],
    "fre:administrador_membro_conselho_fiscal": ["cvm_fre_administrador"],
    "fre:auditor": ["cvm_fre_auditor"],
    "fre:capital_social": ["cia_fre_capital"],
    "fre:capital_social_classe_acao": ["cvm_fre_capital_social_classe_acao"],
    "fre:capital_social_titulo_conversivel": ["cvm_fre_capital_social_titulo_conversivel"],
    "fre:distribuicao_capital": ["cia_fre_free_float"],
    "fre:distribuicao_capital_classe_acao": ["cvm_fre_distribuicao_capital_classe_acao"],
    "fre:membro_comite": ["cvm_fre_membro_comite"],
    "fre:mercado_estrangeiro": ["cvm_fre_mercado_estrangeiro"],
    "fre:outro_valor_mobiliario": ["cvm_fre_outro_valor_mobiliario"],
    "fre:participacao_sociedade": ["cvm_fre_participacao_sociedade"],
    "fre:posicao_acionaria": ["cvm_fre_posicao_acionaria"],
    "fre:posicao_acionaria_classe_acao": ["cvm_fre_posicao_acionaria_classe_acao"],
    "fre:relacao_familiar": ["cvm_fre_relacao_familiar"],
    "fre:relacao_subordinacao": ["cvm_fre_relacao_subordinacao"],
    "fre:remuneracao_acao": ["cvm_fre_remuneracao_acao"],
    "fre:remuneracao_maxima_minima_media": ["cvm_fre_remuneracao_maxima_minima_media"],
    "fre:remuneracao_total_orgao": ["cvm_fre_remuneracao_orgao"],
    "fre:remuneracao_variavel": ["cvm_fre_remuneracao_variavel"],
    "fre:titular_valor_mobiliario": ["cvm_fre_titular_valor_mobiliario"],
    "fre:titulo_exterior": ["cvm_fre_titulo_exterior"],
    "fre:transacao_parte_relacionada": ["cvm_fre_transacao_parte_relacionada"],
}
EVENT = re.compile(
    r"create\s+(?:unlogged\s+)?table\s+(?:if\s+not\s+exists\s+)?(?:public\.)?(?P<made>[a-z_0-9]+)\s*\("
    r"|alter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?(?:public\.)?(?P<old>[a-z_0-9]+)"
    r"\s+rename\s+to\s+(?P<new>[a-z_0-9]+)"
    r"|drop\s+table\s+(?:if\s+exists\s+)?(?:public\.)?(?P<gone>[a-z_0-9]+)", re.IGNORECASE)
COMMENT = re.compile(r"--[^\n]*|/\*.*?\*/", re.DOTALL)


def table_names(files: list[str]) -> list[str]:
    """The tables that exist after the SQL files, in their order. A partition is a part of its table and not 1 more."""
    tables: set[str] = set()
    for text in files:
        for event in EVENT.finditer(COMMENT.sub(" ", text)):
            if event["made"]:
                tables.add(event["made"].lower())
            else:
                tables.discard((event["old"] or event["gone"]).lower())
                if event["new"]:
                    tables.add(event["new"].lower())
    return sorted(tables)


def read_tables(repository: Path) -> dict:
    """The table names at the HEAD commit of a local copy. It reads git objects and never the working files."""
    def git(*words: str) -> bytes:
        return subprocess.run(["git", "-C", str(repository), *words], check=True, capture_output=True).stdout

    commit, when = git("log", "-1", "--format=%H %cs").decode().split()
    files = {}
    packed = io.BytesIO(git("archive", commit, "src/store/schema.sql", "src/store/migrations"))
    with tarfile.open(fileobj=packed) as archive:
        for member in archive.getmembers():
            if member.name.endswith(".sql"):
                files[Path(member.name).name] = archive.extractfile(member).read().decode("utf-8")
    migrations = sorted(files.keys() - {"schema.sql"}, key=lambda name: (int(name.split("_")[0]), name))
    return {
        "source": "CREATE TABLE statements of src/store/schema.sql and src/store/migrations/*.sql of SILO-BZ",
        "commit": commit, "commit_date": when,
        "tables": table_names([files[name] for name in migrations] + [files["schema.sql"]]),
    }
