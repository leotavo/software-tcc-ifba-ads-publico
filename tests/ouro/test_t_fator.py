"""T-fator (conferência F-20): o fator do provento usa o fechamento "com" do portal da B3.

Para cada "último dia com" das datas da LREN3 (classe ON, 2010 a 2025), o `closingPricePriorExDate` da coleta de
10/10/2026 tem de bater com o PREULT / FATCOT do COTAHIST no mesmo pregão, com até um centavo de diferença.
Se não bater, a fórmula `1 - valor / fechamento com` (manifesto, `[eventos] fator_provento`) não vale como está.
"""

import pandas as pd
import pytest


@pytest.fixture(scope="module")
def datas_com(valores, dados_conferidos):
    proventos = pd.read_csv(dados_conferidos / valores["dados"]["proventos"], dtype=str)
    lren = proventos[(proventos["ticker"] == "LREN3") & (proventos["typeStock"] == "ON")].copy()
    lren["com"] = pd.to_datetime(lren["lastDatePriorEx"], format="%d/%m/%Y")
    periodos = valores["periodos"]
    lren = lren[lren["com"].dt.year.between(periodos["ano_inicio"], periodos["ano_fim"])]
    lren["fechamento_com"] = lren["closingPricePriorExDate"].str.replace(",", ".").astype(float)
    return lren


@pytest.mark.rf("RF02")
def test_t_fator_73_datas_da_lren3_batem_com_o_cotahist(datas_com, painel_bruto):
    assert datas_com["com"].nunique() == 73
    fechamento = painel_bruto[painel_bruto["ativo"] == "LREN3"].set_index("data")["fechamento"]
    por_data = datas_com.groupby("com")["fechamento_com"].agg(["min", "max"])
    assert (por_data["min"] == por_data["max"]).all()  # um só fechamento "com" por data
    ausentes = [d.date() for d in por_data.index if d not in fechamento.index]
    assert not ausentes, f"último dia com sem pregão no COTAHIST: {ausentes}"
    diferenca = (por_data["min"] - fechamento.loc[por_data.index]).abs()
    divergentes = diferenca[diferenca > 0.01 + 1e-9]
    assert divergentes.empty, f"divergem mais de um centavo: {divergentes.to_dict()}"
