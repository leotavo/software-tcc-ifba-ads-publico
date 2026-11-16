"""LREN3 ajustada pelos 73 proventos e pelos cinco eventos de capital (pacote 2 da fatia R1).

Os eventos de capital estão em `eventos.csv`, com o documento de cada um (Fato Relevante e atas de AGE da companhia):
desdobramento de 1 para 5 em 2015 e bonificações de 10% em 2017, 2019, 2021 e 2024, cada um com salto bruto de 8% a
80% na abertura do dia "ex".
"""

import pandas as pd
import pytest

DATAS_EX = pd.to_datetime(["2015-09-24", "2017-05-04", "2019-05-02", "2021-11-05", "2024-12-12"])


def salto_de_abertura(serie: pd.DataFrame) -> pd.Series:
    """Abertura do dia sobre o fechamento do pregão anterior, menos 1, indexado pela data."""
    indexada = serie.set_index("data")
    return indexada["abertura"] / indexada["fechamento"].shift(1) - 1


@pytest.mark.rf("RF02")
def test_73_proventos_e_5_eventos_de_capital(lren3_tabela):
    assert (lren3_tabela["tipo"] == "provento").sum() == 73
    capital = lren3_tabela[lren3_tabela["tipo"] != "provento"]
    assert capital["tipo"].tolist() == ["desdobramento"] + ["bonificacao"] * 4
    assert capital["fator"].tolist() == pytest.approx([1 / 5] + [10 / 11] * 4)
    proventos = lren3_tabela.loc[lren3_tabela["tipo"] == "provento", "fator"]
    assert proventos.between(0, 1, inclusive="neither").all()


@pytest.mark.rf("RF02")
def test_razao_de_preco_confere_com_o_fator_nos_cinco_eventos_de_capital(
    valores, lren3_bruta, lren3_tabela, lren3_ajustada
):
    # Razão abertura "ex" / fechamento "com" bruto contra o fator do dia (eventos de capital e provento da mesma data),
    # com a tolerância do manifesto. Depois do ajuste, o salto que sobra é o mesmo desvio: só mercado.
    tolerancia = valores["eventos"]["tolerancia_razao"]
    fator_do_dia = lren3_tabela.groupby("data_com")["fator"].prod()
    datas = lren3_bruta["data"]
    com = datas.shift(1)[datas.isin(DATAS_EX)]
    razao = (1 + salto_de_abertura(lren3_bruta)).loc[DATAS_EX].to_numpy()
    desvio = razao / fator_do_dia.loc[com].to_numpy() - 1
    assert (abs(desvio) < tolerancia).all(), dict(zip(DATAS_EX.date, desvio, strict=True))
    depois = salto_de_abertura(lren3_ajustada).loc[DATAS_EX].to_numpy()
    assert depois == pytest.approx(desvio, abs=1e-12)


@pytest.mark.rf("RF02", "RF05")
def test_serie_ajustada_sem_salto_acima_do_alarme(valores, lren3_ajustada):
    alarme = valores["eventos"]["limite_salto_alarme"]
    saltos = salto_de_abertura(lren3_ajustada).dropna()
    assert (saltos.abs() < alarme).all(), saltos[saltos.abs() >= alarme].to_dict()


@pytest.mark.rf("RF02")
def test_valor_conhecido_no_desdobramento_de_2015(lren3_bruta, lren3_ajustada):
    # Razão ajustado / bruto em 22/09 sobre a mesma razão em 24/09: só os eventos de 23/09 ficam entre as duas datas,
    # o JCP de 0,2333 sobre o fechamento "com" de 94,74 e o desdobramento de 1 para 5. Desde o pacote 16 (G11), o JCP
    # entra líquido, x 0,85: o valor esperado sai da regra, sem ler a saída (O1 do painel 94, decisão de 14/11/2026).
    razao = lren3_ajustada.set_index("data")["fechamento"] / lren3_bruta.set_index("data")["fechamento"]
    obtido = razao.loc[pd.Timestamp("2015-09-22")] / razao.loc[pd.Timestamp("2015-09-24")]
    assert obtido == pytest.approx((1 - 0.85 * 0.2333 / 94.74) / 5, rel=1e-12)
    assert lren3_ajustada["fechamento"].iloc[-1] == lren3_bruta["fechamento"].iloc[-1]


@pytest.mark.rf("RF02")
def test_valor_conhecido_de_provento_sem_evento_de_capital(lren3_bruta, lren3_ajustada):
    # Dividendo de 0,8001 com último dia "com" em 22/04/2010 e fechamento "com" de 42,22 (coleta do portal, conferida
    # pelo T-fator). Entre o pregão anterior e o seguinte, só esse provento muda a razão ajustado / bruto.
    razao = (lren3_ajustada.set_index("data")["fechamento"] / lren3_bruta.set_index("data")["fechamento"]).reset_index(
        drop=True
    )
    com = lren3_bruta.index[lren3_bruta["data"] == pd.Timestamp("2010-04-22")][0]
    assert razao[com - 1] / razao[com + 1] == pytest.approx(1 - 0.8001 / 42.22, rel=1e-12)
