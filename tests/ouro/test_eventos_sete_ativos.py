"""Pacote 6a sobre os arquivos reais: DISMES contra proventos, conciliação de eventos e razão de preço nos sete ativos.

Contagens medidas em 02/11 (painel 86, `MEDIDAS-D7.md`) e refeitas em 07/11 com o leitor do produto. Em 07/11/2026 as
pendências da conciliação fecharam com fonte da companhia: a ITSA4 de 30/05/2018 é uma bonificação de 10% (RI da
Itaúsa), o DISMES que pula dois em 26/04/2012 é bonificação mais subscrição (nota no manifesto) e os seis grupos de
linhas repetidas são parcelas reais (`repetidos_somam`). Os 15 eventos novos foram conferidos no mesmo dia contra os
documentos (planilha da Itaúsa, fatos relevantes da TOTVS, demonstrações de 2019 da Equatorial e portal da B3), e o
teste do fim (crítica do 6a, A5), que define o 6a fechado, passou de `xfail(strict=True)` a teste comum.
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
    pendentes,
)

ACOES = ["ABEV3", "EQTL3", "ITSA4", "LREN3", "PETR4", "TOTS3"]
# Últimos dias "com" de provento dentro da série, todos com mudança de DISMES no pregão seguinte (338 no total).
PROVENTOS_NA_SERIE = {"ABEV3": 31, "EQTL3": 23, "ITSA4": 123, "LREN3": 73, "PETR4": 46, "TOTS3": 42}
EVENTOS = {"ABEV3": 0, "EQTL3": 2, "ITSA4": 11, "LREN3": 5, "PETR4": 0, "TOTS3": 2}  # 20 com documento
DESCARTES = {"PETR4": ["2022-05-23"], "TOTS3": ["2020-04-27", "2025-12-15"]}
# Grupos repetidos que somam (parcelas reais), com o total por ação que a companhia divulgou.
REPETIDOS_SOMAM = {
    ("EQTL3", "2012-03-19"): 0.46,  # 3 parcelas de 0,1533 (Histórico de Dividendos do RI)
    ("EQTL3", "2013-04-30"): 0.17,  # 2 x 0,085
    ("ITSA4", "2025-02-28"): 2 * 0.0235295 * 0.85,  # JCP do 4º tri de 2024 e do 1º de 2025, líquido (G11, pacote 16)
}


def conc(d, ev):
    return conciliar(
        d["mudancas"],
        d["serie"]["data"],
        d["proventos"],
        d["capital"],
        d["portal"],
        ev["limite_salto"],
        ev["tolerancia_portal"],
        ev["notas_dismes"],
    )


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
            "portal": ler_portal(dados_conferidos / valores["dados"]["portal_eventos"], isin, ev),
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
    for ativo, d in por_ativo.items():
        assert len(d["capital"]) == EVENTOS[ativo], ativo
        saida = conc(d, valores["eventos"])
        assert saida["descartes"]["data_com"].tolist() == datas(*DESCARTES.get(ativo, [])), ativo


@pytest.mark.rf("RF03")
def test_itsa4_fecha_com_a_bonificacao_de_2018_e_a_nota_de_2012(por_ativo, valores):
    # 30/05/2018: DISMES 383 -> 385 = bonificação de 10% (deliberada em 24/05/2018) + dividendo de 0,015; razão de preço
    # com desvio de +2,99%, abaixo da tolerância de 3% (o BOVA11 subiu 0,92% no pregão).
    # 26/04/2012: DISMES 335 -> 337 = bonificação de 10% + subscrição, explicada em `notas_dismes` (crítica A8).
    ev = valores["eventos"]
    d = por_ativo["ITSA4"]
    assert conc(d, ev)["descartes"].empty
    razao = conferir_razao(d["mudancas"], d["capital"], ev["tolerancia_razao"], ev["cisao_isenta_razao"])
    linha = razao[razao["data_com"] == pd.Timestamp("2018-05-30")]
    assert linha["desvio"].iloc[0] == pytest.approx(0.0299, abs=5e-4)
    assert "ITSA4 26/04/2012" in ev["notas_dismes"]
    passos = d["mudancas"][d["mudancas"]["passo"] > 1]["data_com"].tolist()
    assert passos == datas("2012-04-26", "2018-05-30")


@pytest.mark.rf("RF02", "RF03")
def test_doze_datas_com_da_abev3_antes_do_primeiro_pregao(por_ativo, valores):
    # B2, item 3: a ABEV3 começa em 11/11/2013; 12 datas "com" de provento caem entre 04/01/2010 e o primeiro pregão.
    d = por_ativo["ABEV3"]
    inicio = pd.Timestamp(f"{valores['periodos']['ano_inicio']}-01-01")
    antes = d["proventos"].loc[
        (d["proventos"]["data_com"] >= inicio) & (d["proventos"]["data_com"] < d["serie"]["data"].iloc[0])
    ]
    assert d["serie"]["data"].iloc[0] == pd.Timestamp("2013-11-11")
    assert len(antes) == 12
    assert antes["data_com"].iloc[0] >= pd.Timestamp("2010-01-04") and antes["data_com"].iloc[-1] <= pd.Timestamp(
        "2013-11-08"
    )
    assert not fatores(d["serie"], d["proventos"], d["capital"])["data_com"].isin(antes["data_com"]).any()


@pytest.mark.rf("RF02")
def test_fator_da_cisao_da_eqtl3_sai_do_cotahist_de_2010(valores, dados_conferidos):
    # Crítica do 6a, A3: 0,591 = fechamento EQTL3 ex / (fechamento EQTL3 ex + fechamento RDTR3 ex), em 25/08/2010.
    (zip2010,) = [c for c in manifesto.arquivos_cotahist(valores) if c.name.endswith("2010.ZIP")]
    precos = ler_zips([zip2010], ["EQTL3", "RDTR3"], valores["ativos"]["mercado"], valores["dados"]["codificacao"])
    ex = precos[precos["data"] == pd.Timestamp("2010-08-25")].set_index("ativo")["fechamento"]
    fator = ex["EQTL3"] / (ex["EQTL3"] + ex["RDTR3"])
    assert round(fator, 3) == valores["eventos"]["cisao"]["EQTL3"]["fator"] == 0.591
    assert "RDTR3" in valores["eventos"]["cisao"]["EQTL3"]["base"]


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
def test_repetidos_decididos_somam_e_nenhum_fica_pendente(por_ativo, valores):
    assert len(valores["eventos"]["repetidos_somam"]) == 6 and valores["eventos"]["repetidos_unicos"] == []
    for ativo, d in por_ativo.items():
        proventos, serie = d["proventos"], d["serie"]
        dentro = (proventos["data_com"] >= serie["data"].iloc[0]) & (proventos["data_com"] < serie["data"].iloc[-1])
        assert not proventos.loc[dentro, "repetido_pendente"].any(), ativo
        fatores(serie, proventos, d["capital"])
    for (ativo, data), total in REPETIDOS_SOMAM.items():
        valor = por_ativo[ativo]["proventos"].set_index("data_com").loc[pd.Timestamp(data), "valor"]
        assert valor == pytest.approx(total, abs=1e-9), (ativo, data)


@pytest.mark.rf("RF02")
def test_rendimento_da_petr4_listado_e_nenhum_outro_tipo_listado_na_serie(por_ativo):
    # REST CAP DIN só aparece antes da série (ABEV3 em 2000, EQTL3 em 2009); RENDIMENTO só na PETR4.
    for ativo, d in por_ativo.items():
        proventos, serie = d["proventos"], d["serie"]
        dentro = (proventos["data_com"] >= serie["data"].iloc[0]) & (proventos["data_com"] < serie["data"].iloc[-1])
        assert proventos.loc[dentro, "listado"].sum() == (14 if ativo == "PETR4" else 0), ativo


@pytest.mark.rf("RF02", "RF03")
def test_o_6a_fecha_nos_sete_ativos(por_ativo, valores):
    # Crítica do 6a, A5: este teste é a definição de "6a fechado" (era xfail estrito até a conferência de 07/11/2026).
    for ativo, d in por_ativo.items():
        conc(d, valores["eventos"])
        assert pendentes(d["capital"]).empty, ativo
        fatores(d["serie"], d["proventos"], d["capital"])


@pytest.mark.rf("RF03")
def test_gerar_ouro_grava_a_mesma_conciliacao_sem_pendencia(por_ativo, valores, tmp_path):
    # Crítica do 6a, A7: a gravação reaproveita `situacoes`, a mesma função de `conciliar`. Este teste prova a gravação
    # sem pendência; a classificação em si é provada pelos testes de unidade e pelos descartes acima.
    from gerar_ouro import gravar_conciliacao

    gravadas = gravar_conciliacao(valores, tmp_path)
    for nome in [
        "mudancas.csv",
        "descartes.csv",
        "mudancas-sem-salto.csv",
        "listados.csv",
        "conciliacao-pendencias.txt",
    ]:
        assert (tmp_path / nome).is_file(), nome
    mud = gravadas["mudancas"]
    assert not (mud["situacao"] == "pendente").any() and gravadas["pendencias"] == []
    assert (mud["situacao"] == "documentada").sum() == sum(EVENTOS.values()) == 20
    for ativo, d in por_ativo.items():
        saida = conc(d, valores["eventos"])
        do_ativo = gravadas["descartes"][gravadas["descartes"]["ativo"] == ativo]
        assert do_ativo["data_com"].tolist() == saida["descartes"]["data_com"].tolist(), ativo
        sem = gravadas["sem_salto"][gravadas["sem_salto"]["ativo"] == ativo]
        assert sem["data_com"].tolist() == saida["sem_salto"]["data_com"].tolist(), ativo
    assert gravadas["listados"]["ativo"].eq("PETR4").all() and len(gravadas["listados"]) == 14
    assert (tmp_path / "mudancas-sem-salto.csv").read_text("utf-8").startswith("# Mudancas de DISMES")
    for nome in ("mudancas.csv", "descartes.csv", "mudancas-sem-salto.csv"):  # RNF3 (crítica do pacote 15, A1)
        cabecalho = next(lin for lin in (tmp_path / nome).read_text("utf-8").splitlines() if not lin.startswith("#"))
        assert not set(cabecalho.split(",")) & {"fechamento_com", "salto", "provento", "residuo", "referencia"}, nome
    assert "fechamento_com" in gravadas["mudancas"].columns  # a tabela devolvida aos testes segue com o preço
