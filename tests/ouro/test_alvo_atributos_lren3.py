"""Alvo, atributos e estado sobre a LREN3 real (pacote 3 da fatia R1): R-4, T3 e T6 com os 78 eventos do pacote 2."""

import numpy as np
import pandas as pd
import pytest

from avaliacao.alvo import rotular
from avaliacao.atributos import calcular, colunas
from avaliacao.estado import estado_do_dia
from avaliacao.eventos import ajustar


@pytest.fixture(scope="module")
def alvo(valores):
    return valores["alvo"]


@pytest.mark.rf("RF06")
def test_r4_condicao_de_origem_na_serie_bruta(alvo, lren3_bruta, original_28_09):
    # Grupo 2: o número do texto (D:34-37) é da série bruta; depois do ajuste ele muda por construção e é recontado
    # na 3.3. Saída de 28/09: 306 dias, 38,6% "no 5º dia" e 55,9% "em até 5 dias".
    rotulo = rotular(lren3_bruta, alvo["horizonte_pregoes"], alvo["alta_minima"], alvo["tolerancia"])
    periodo = lren3_bruta["data"].between("2018-10-02", "2019-12-31")
    assert periodo.sum() == 306 and rotulo[periodo].notna().all()
    assert round(100 * rotulo[periodo].mean(), 1) == 55.9
    fechamento = lren3_bruta["fechamento"]
    no_quinto = fechamento.shift(-alvo["horizonte_pregoes"]) / fechamento - 1 >= alvo["alta_minima"]
    assert round(100 * no_quinto[periodo].mean(), 1) == 38.6
    # Mesma contagem do oráculo, que lê o mesmo fechamento bruto (diferenca-filtro.txt: 0 de diferença na LREN3).
    datas = lren3_bruta["data"].dt.strftime("%Y%m%d").tolist()
    n, _, taxa = original_28_09.taxa_base(datas, fechamento.tolist(), lambda d: "20181002" <= d <= "20191231")
    assert (n, int(rotulo[periodo].sum())) == (306, round(taxa * n))


@pytest.mark.rf("RF07")
def test_t3_truncar_em_t_nao_muda_os_atributos_de_t_na_serie_real(valores, lren3_ajustada):
    completa = calcular(lren3_ajustada, valores["atributos"])
    for corte in [33, 34, 1000, 1438, 2500, len(lren3_ajustada) - 2]:
        truncada = lren3_ajustada.iloc[: corte + 1]
        pd.testing.assert_frame_equal(
            calcular(truncada, valores["atributos"]), completa.iloc[: corte + 1], check_exact=True
        )


@pytest.mark.rf("RF02", "RF07")
def test_t6_nenhum_dos_78_eventos_muda_atributos_de_dias_anteriores(valores, lren3_bruta, lren3_tabela, lren3_ajustada):
    # Para cada último dia "com", a série ajustada por todos os eventos e a ajustada só pelos de antes dele dão os
    # mesmos atributos até esse dia. As diferenças ficam na ordem do arredondamento (1e-15).
    nomes = colunas(valores["atributos"])
    todos = calcular(lren3_ajustada, valores["atributos"])[nomes]
    for data_com in lren3_tabela["data_com"].unique():
        parcial = ajustar(lren3_bruta, lren3_tabela[lren3_tabela["data_com"] < data_com])
        anteriores = calcular(parcial, valores["atributos"])[nomes]
        ate = (lren3_bruta["data"] <= data_com).to_numpy()
        np.testing.assert_allclose(todos[ate], anteriores[ate], rtol=1e-9, atol=1e-12, err_msg=str(data_com))


@pytest.mark.rf("RF07", "RF08")
def test_todo_dia_de_teste_tem_estado_e_atributos(valores, painel_bruto, lren3_ajustada):
    # D:61-63: o estado exige 200 fechamentos do BOVA11, mas a medida começa em 2015, quando todo dia já tem estado.
    referencia = painel_bruto[painel_bruto["ativo"] == valores["ativos"]["referencia_estado"]]
    estado = estado_do_dia(referencia, valores["estado"]["media_pregoes"])
    teste = lren3_ajustada[lren3_ajustada["data"].dt.year >= valores["periodos"]["teste_inicio"]]
    assert teste["data"].map(estado).notna().all()
    matriz = calcular(lren3_ajustada, valores["atributos"])
    assert not matriz.loc[teste.index, "aquecimento"].any()
    assert matriz.loc[teste.index, colunas(valores["atributos"])].notna().all().all()
