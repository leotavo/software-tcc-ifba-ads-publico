"""Pacote 6a sobre os arquivos reais: DISMES contra proventos, conciliação de eventos e razão de preço nos sete ativos.

Contagens medidas em 02/11 (painel 86, `MEDIDAS-D7.md`) e refeitas em 07/11 com o leitor do produto. Os testes de
pendência descrevem o estado de 07/11/2026: a linha da ITSA4 de 30/05/2018 (sem documento) e os cinco grupos de linhas
idênticas da coleta esperam decisão do autor; quando ela vier, o teste correspondente muda junto com o manifesto ou
com `eventos.csv`.
"""

import pandas as pd
import pytest

from avaliacao import manifesto
from avaliacao.dados import ler_zips
from avaliacao.eventos import (
    candidatas,
    conciliar,
    conferir_razao,
    fatores,
    ler_capital,
    ler_portal,
    ler_proventos,
    mudancas,
)

ACOES = ["ABEV3", "EQTL3", "ITSA4", "LREN3", "PETR4", "TOTS3"]
# Últimos dias "com" de provento dentro da série, todos com mudança de DISMES no pregão seguinte (338 no total).
PROVENTOS_NA_SERIE = {"ABEV3": 31, "EQTL3": 23, "ITSA4": 123, "LREN3": 73, "PETR4": 46, "TOTS3": 42}
EVENTOS = {"ABEV3": 0, "EQTL3": 2, "ITSA4": 10, "LREN3": 5, "PETR4": 0, "TOTS3": 2}  # 19 com documento
DESCARTES = {"PETR4": ["2022-05-23"], "TOTS3": ["2020-04-27", "2025-12-15"]}
REPETIDOS_PENDENTES = {"EQTL3": ["2012-03-19", "2013-04-30"], "PETR4": ["2024-04-25", "2024-05-02", "2025-04-16"]}


@pytest.fixture(scope="session")
def painel_direito(valores, dados_conferidos):
    ativos = valores["ativos"]
    return ler_zips(
        manifesto.arquivos_cotahist(valores),
        ativos["codigos"],
        ativos["mercado"],
        valores["dados"]["codificacao"],
        direito=True,
    )


@pytest.fixture(scope="session")
def por_ativo(valores, dados_conferidos, painel_direito):
    """Por ação: série bruta, proventos, eventos de capital, portal e mudanças de DISMES."""
    ev = valores["eventos"]
    bova = painel_direito[painel_direito["ativo"] == "BOVA11"]
    saida = {}
    for ativo in ACOES:
        serie = painel_direito[painel_direito["ativo"] == ativo].reset_index(drop=True)
        (isin,) = serie["isin"].unique()
        proventos = ler_proventos(dados_conferidos / valores["dados"]["proventos"], ativo, ev)
        saida[ativo] = {
            "serie": serie,
            "proventos": proventos,
            "capital": ler_capital(manifesto.RAIZ / ev["capital"], ativo, ev["cisao"]),
            "portal": ler_portal(dados_conferidos / valores["dados"]["portal_eventos"], isin, ev["rotulos_portal"]),
            "mudancas": mudancas(serie, proventos, bova),
        }
    return saida


def datas(*texto):
    return [pd.Timestamp(t) for t in texto]


@pytest.mark.rf("RF02", "RF03")
def test_toda_data_com_de_provento_tem_mudanca_de_dismes_no_pregao_seguinte(por_ativo):
    for ativo, d in por_ativo.items():
        serie, proventos = d["serie"], d["proventos"]
        dentro = proventos[
            (proventos["data_com"] >= serie["data"].iloc[0]) & (proventos["data_com"] < serie["data"].iloc[-1])
        ]
        assert len(dentro) == PROVENTOS_NA_SERIE[ativo], ativo
        assert dentro["data_com"].isin(d["mudancas"]["data_com"]).all(), ativo


@pytest.mark.rf("RF03")
def test_um_isin_por_acao_e_bova11_sem_candidata(painel_direito, valores):
    assert painel_direito.groupby("ativo")["isin"].nunique().eq(1).all()
    bova = painel_direito[painel_direito["ativo"] == "BOVA11"].reset_index(drop=True)
    vazio = pd.DataFrame({"data_com": pd.to_datetime([]), "valor": []})
    tabela = mudancas(bova, vazio, bova)
    assert len(tabela) == 16
    assert not candidatas(tabela, valores["eventos"]["limite_salto"]).any()  # declarado vazio no BOVA11
    assert tabela["salto"].abs().max() < 0.012


@pytest.mark.rf("RF03")
def test_conciliacao_fecha_com_os_descartes_esperados(por_ativo, valores):
    limite = valores["eventos"]["limite_salto"]
    for ativo, d in por_ativo.items():
        assert len(d["capital"]) == EVENTOS[ativo], ativo
        if ativo == "ITSA4":
            continue  # pendência do autor: teste abaixo
        saida = conciliar(d["mudancas"], d["serie"]["data"], d["proventos"], d["capital"], d["portal"], limite)
        assert saida["descartes"]["data_com"].tolist() == datas(*DESCARTES.get(ativo, [])), ativo


@pytest.mark.rf("RF03")
def test_itsa4_para_na_mudanca_de_2018_sem_documento(por_ativo, valores):
    # DISMES 383 -> 385 em 01/06/2018, resíduo -6,4%, BOVA11 +0,9%; fora da tabela do RI e do portal.
    d = por_ativo["ITSA4"]
    with pytest.raises(ValueError) as erro:
        conciliar(
            d["mudancas"],
            d["serie"]["data"],
            d["proventos"],
            d["capital"],
            d["portal"],
            valores["eventos"]["limite_salto"],
        )
    linhas = [linha.strip() for linha in str(erro.value).splitlines()[1:]]
    assert len(linhas) == 1 and linhas[0].startswith("candidata sem documento em 2018-05-30")


@pytest.mark.rf("RF02", "RF03")
def test_razao_de_preco_dentro_da_tolerancia_e_cisao_isenta(por_ativo, valores):
    ev = valores["eventos"]
    for ativo, d in por_ativo.items():
        tabela = conferir_razao(d["mudancas"], d["capital"], ev["tolerancia_razao"], ev["cisao_isenta_razao"])
        assert len(tabela) == EVENTOS[ativo], ativo
        if ativo == "EQTL3":
            cisao = tabela[tabela["tipo"] == "cisao"]
            assert cisao["isento"].tolist() == [True]
            assert cisao["desvio"].iloc[0] == pytest.approx(0.0657, abs=5e-4)  # abertura 0,6298 contra o fator 0,591


@pytest.mark.rf("RF02")
def test_repetidos_sem_decisao_param_o_ajuste(por_ativo):
    for ativo, d in por_ativo.items():
        proventos, serie = d["proventos"], d["serie"]
        dentro = (proventos["data_com"] >= serie["data"].iloc[0]) & (proventos["data_com"] < serie["data"].iloc[-1])
        pendentes = proventos.loc[dentro & proventos["repetido_pendente"], "data_com"].tolist()
        assert pendentes == datas(*REPETIDOS_PENDENTES.get(ativo, [])), ativo
        if pendentes:
            with pytest.raises(ValueError, match="linhas idênticas"):
                fatores(serie, proventos, d["capital"])


@pytest.mark.rf("RF02")
def test_rendimento_da_petr4_listado_e_nenhum_outro_tipo_listado_na_serie(por_ativo):
    # REST CAP DIN só aparece antes da série (ABEV3 em 2000, EQTL3 em 2009); RENDIMENTO só na PETR4.
    for ativo, d in por_ativo.items():
        proventos, serie = d["proventos"], d["serie"]
        dentro = (proventos["data_com"] >= serie["data"].iloc[0]) & (proventos["data_com"] < serie["data"].iloc[-1])
        assert proventos.loc[dentro, "listado"].sum() == (14 if ativo == "PETR4" else 0), ativo
