"""Ensaio da logística nas validações de 2013 e 2014 (pacote 4): esquema do RF11, sem preço de 2015 em diante."""

import shutil

import numpy as np
import pandas as pd
import pytest

from avaliacao import manifesto
from avaliacao.execucao import (
    colunas_estado,
    ensaio_validacao,
    montar_painel,
    prever_corte,
    referencias_do_ajuste,
)
from avaliacao.particao import origens_de_validacao

COLUNAS_RF11 = ["data", "fim_rotulo", "eventos_sha256", "proventos_sha256", "ativo", "janela", "modelo", "C", "rotulo"]


@pytest.fixture(scope="module")
def ensaio(valores, dados_conferidos):
    return ensaio_validacao(valores)


@pytest.fixture(scope="module")
def previsoes(ensaio):
    return ensaio[0]


@pytest.mark.rf("RF11")
def test_esquema_do_rf11(valores, previsoes):
    assert list(previsoes.columns) == [*COLUNAS_RF11, *colunas_estado(valores), "escore", "previsao"]
    assert colunas_estado(valores) == ["estado_200", "estado_100", "estado_250"]
    assert previsoes.notna().all().all()
    for coluna, sha in referencias_do_ajuste(valores).items():
        assert (previsoes[coluna] == sha).all()


@pytest.mark.rf("RF10", "RF12")
def test_tres_tentativas_nas_duas_validacoes_sem_datas_de_2015(valores, previsoes):
    assert sorted(previsoes["C"].unique()) == valores["grade"]["logistica"]["C"]
    assert sorted(previsoes["janela"].unique()) == ["V2013", "V2014"]
    teste_inicio = f"{valores['periodos']['teste_inicio']}-01-01"
    assert previsoes["data"].max() < teste_inicio
    assert previsoes["fim_rotulo"].max() < teste_inicio
    # Cada tentativa avalia os mesmos dias: a seleção compara configurações sobre o mesmo conjunto.
    dias = previsoes.groupby("C")["data"].apply(tuple)
    assert dias.nunique() == 1


@pytest.mark.rf("RF12")
def test_aquecimento_da_lren3_fica_fora_do_treino(ensaio):
    # A LREN3 começa em 2010: os 34 pregões de aquecimento caem só no treino das duas validações.
    assert ensaio[1] == {"V2013": {"treino": 34, "avaliacao": 0}, "V2014": {"treino": 34, "avaliacao": 0}}


@pytest.mark.rf("RNF1", "RF12")
def test_duas_execucoes_dao_as_mesmas_previsoes(valores, previsoes):
    pd.testing.assert_frame_equal(ensaio_validacao(valores)[0], previsoes, check_exact=True)


@pytest.mark.rf("RF10", "RF12")
def test_t8_preco_de_2015_em_diante_nao_muda_o_ensaio(valores, previsoes):
    # O ensaio corta a série antes do ajuste. Com o painel inteiro (ajuste com os eventos até 2025) e só o limite de
    # rótulo, as previsões são as mesmas: o ajuste é razão de preços e o fator se cancela (T6).
    teste_inicio = pd.Timestamp(f"{valores['periodos']['teste_inicio']}-01-01")
    completo = montar_painel(valores)
    referencias = referencias_do_ajuste(valores)
    partes = [
        prever_corte(completo, corte, teste_inicio, f"V{corte[0].year}", C, valores, referencias)[0]
        for C in valores["grade"]["logistica"]["C"]
        for corte in origens_de_validacao(valores["periodos"]["validacao"])
    ]
    outro = pd.concat(partes, ignore_index=True)
    sem_escore = [coluna for coluna in previsoes.columns if coluna != "escore"]
    pd.testing.assert_frame_equal(outro[sem_escore], previsoes[sem_escore])
    np.testing.assert_allclose(outro["escore"], previsoes["escore"], rtol=0, atol=1e-12)


@pytest.mark.rf("RF03")
def test_evento_nao_conferido_para_a_execucao(valores, dados_conferidos, tmp_path):
    copia = tmp_path / "eventos.csv"
    shutil.copy(manifesto.RAIZ / valores["eventos"]["capital"], copia)
    copia.write_text(copia.read_text("utf-8").replace(",sim\n", ",nao\n", 1), "utf-8")
    alterado = {**valores, "eventos": {**valores["eventos"], "capital": str(copia)}}
    with pytest.raises(RuntimeError, match="não conferidos"):
        montar_painel(alterado)
