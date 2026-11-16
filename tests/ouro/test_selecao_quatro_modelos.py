"""Seleção dos quatro modelos nas validações de 2013 e 2014, no painel conjunto real (pacote 8), sem 2015 em diante.

O painel bruto vem da sessão (mesma troca de `ler_zips` do `test_painel_conjunto.py`); as 12 tentativas rodam uma vez
por módulo (~75 s, quase tudo da Random Forest).
"""

import numpy as np
import pandas as pd
import pytest

from avaliacao.execucao import (
    colunas_estado,
    ensaio_validacao_dos_modelos,
    estabilidade_da_escolha,
    montar_painel,
    prever_corte_modelo,
    referencias_do_ajuste,
    sha256_dos_atributos,
)
from avaliacao.execucao import validacoes_dos_modelos as validacoes
from avaliacao.medida import selecionar_modelos
from avaliacao.particao import origens_de_validacao

# Escolhas medidas em 08/11/2026 (pacote 8), sobre o painel cortado antes de 2015; regressão, não expectativa.
ESCOLHAS = {"logistica": 0.01, "arvore": 8, "random_forest": 50, "hist_gradient_boosting": 50}


@pytest.fixture(scope="module", autouse=True)
def bruto_da_sessao(painel_bruto):
    from avaliacao import execucao

    with pytest.MonkeyPatch.context() as troca:
        troca.setattr(
            execucao, "ler_zips", lambda arquivos, codigos, *_: painel_bruto[painel_bruto["ativo"].isin(codigos)]
        )
        yield


@pytest.fixture(scope="module")
def teste_inicio(valores):
    return pd.Timestamp(f"{valores['periodos']['teste_inicio']}-01-01")


@pytest.fixture(scope="module")
def painel(valores, dados_conferidos, teste_inicio):
    return montar_painel(valores, ate=teste_inicio, ativos=valores["ativos"]["codigos"])


@pytest.fixture(scope="module")
def ensaio(valores, painel):
    # Crítica do pacote 8, A4: o ouro passa pela função do produto, que corta o painel antes de 2015; o painel que ela
    # monta tem de ser igual ao da fixture, que os outros testes usam.
    previsoes, aquecimento, contagem, montado = ensaio_validacao_dos_modelos(valores)
    pd.testing.assert_frame_equal(montado, painel, check_exact=True)
    return previsoes, aquecimento, contagem


@pytest.fixture(scope="module")
def selecao(valores, ensaio):
    return selecionar_modelos(ensaio[0], valores, colunas_estado(valores)[0])


@pytest.mark.rf("RF13", "RF30")
def test_doze_tentativas_e_as_escolhas(selecao):
    tabela, _ = selecao
    assert len(tabela) == 12
    assert dict(tabela.loc[tabela["escolhida"], ["modelo", "valor"]].itertuples(index=False)) == ESCOLHAS


@pytest.mark.rf("RF14")
def test_arvore_e_rf_com_dez_sementes_nas_mesmas_linhas(valores, ensaio):
    previsoes = ensaio[0]
    for modelo in valores["sementes"]["aplica_a"]:
        parte = previsoes[previsoes["modelo"] == modelo]
        assert sorted(set(parte["semente"])) == valores["sementes"]["modelos"]
        linhas = parte.groupby("semente").size()
        assert linhas.nunique() == 1
    sem = previsoes[~previsoes["modelo"].isin(valores["sementes"]["aplica_a"])]
    assert sem["semente"].isna().all()
    logistica = previsoes[previsoes["modelo"] == "logistica"]
    for modelo in ("arvore", "random_forest", "hist_gradient_boosting"):
        parte = previsoes[(previsoes["modelo"] == modelo)]
        um = parte[parte["semente"].isna() | (parte["semente"] == 0)]
        assert len(um) == len(logistica)  # as mesmas linhas avaliadas nos quatro modelos


@pytest.mark.rf("RF10", "RF12")
def test_abev3_fora_de_2013_e_do_fit_de_2014_nos_quatro(ensaio):
    contagem = ensaio[2]
    abev3 = contagem[contagem["ativo"] == "ABEV3"]
    assert len(abev3) == 12 * 2
    assert (abev3.loc[abev3["janela"] == "V2013", "avaliadas"] == 0).all()
    assert (abev3.loc[abev3["janela"] == "V2014", "fit"] == 0).all()
    assert ensaio[1] == {"V2013": {"treino": 204, "avaliacao": 32}, "V2014": {"treino": 231, "avaliacao": 2}}


@pytest.mark.rf("RNF1", "RF14")
def test_rf_reproduz_bit_a_bit(valores, painel, ensaio):
    corte = origens_de_validacao([2014])[0]
    de_novo, _ = prever_corte_modelo(
        painel, corte, "V2014", "random_forest", 50, valores, referencias_do_ajuste(valores)
    )
    previsoes = ensaio[0]
    antes = previsoes[
        (previsoes["modelo"] == "random_forest") & (previsoes["valor"] == 50) & (previsoes["janela"] == "V2014")
    ].reset_index(drop=True)
    pd.testing.assert_frame_equal(de_novo, antes, check_exact=True)


@pytest.fixture(scope="module")
def completo(valores, dados_conferidos):
    return montar_painel(valores, ativos=valores["ativos"]["codigos"])


def _t8(valores, ensaio, completo, modelo):
    outro = validacoes(completo, valores, [modelo])[0]
    previsoes = ensaio[0]
    antes = previsoes[previsoes["modelo"] == modelo].reset_index(drop=True)
    sem_escore = [coluna for coluna in antes.columns if coluna != "escore"]
    pd.testing.assert_frame_equal(outro[sem_escore], antes[sem_escore])
    assert (outro["escore"] - antes["escore"]).abs().max() <= 1e-12


@pytest.mark.rf("RF10", "RF13")
def test_t8_preco_de_2015_em_diante_nao_muda_a_arvore(valores, ensaio, completo):
    _t8(valores, ensaio, completo, "arvore")


@pytest.mark.rf("RF10", "RF13")
@pytest.mark.xfail(
    strict=True,
    reason="pacote 8, medido: com o painel ajustado até 2025, os atributos de antes de 2015 mudam até 7,9e-13 (RSI) "
    "pelo ajuste retroativo, e o GB muda 1.148 de 9.561 previsões das validações (AB até 0,006). A seleção usa o "
    "painel cortado antes do ajuste. Pacote 16 (V2, G9), medido em 16/11/2026: sem arredondamento, 996 previsões "
    "mudam (JCP líquido); com 12 algarismos, 686 de 53.697 células ainda cruzam a fronteira do arredondamento (até "
    "1e-13) e o GB muda 97 previsões, com a mesma escolha nos dois painéis (ADR-0013, §6e)",
)
def test_t8_preco_de_2015_em_diante_nao_muda_o_gb(valores, ensaio, completo):
    _t8(valores, ensaio, completo, "hist_gradient_boosting")


@pytest.mark.rf("RF13", "RNF1")
def test_a1_estabilidade_do_gb_e_sha256_dos_atributos(valores, painel, ensaio):
    estabilidade = estabilidade_da_escolha(painel, valores, "hist_gradient_boosting", perturbacoes=2)
    assert estabilidade["perturbacao"].tolist() == [0, 1, 2]
    assert estabilidade.loc[0, "escolhida"] == ESCOLHAS["hist_gradient_boosting"]  # sem perturbação, a escolha oficial
    assert set(estabilidade["escolhida"]) <= set(valores["grade"]["hist_gradient_boosting"]["max_iter"])
    assert sha256_dos_atributos(painel, valores) == sha256_dos_atributos(painel.copy(), valores)
    alterado = painel.copy()
    alterado.loc[alterado.index[-1], "rsi"] = np.nextafter(alterado["rsi"].iloc[-1], np.inf)
    assert sha256_dos_atributos(alterado, valores) != sha256_dos_atributos(painel, valores)  # um bit muda o SHA-256
