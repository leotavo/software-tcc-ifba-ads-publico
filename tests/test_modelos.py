"""RF12: ensaio dos modos de falha com dados sintéticos e A6 (nenhuma linha de aquecimento chega ao `fit`).

Classe ausente, treino vazio, valor ausente e falta de convergência param a execução. Nada aqui lê dado real.
"""

import numpy as np
import pandas as pd
import pytest

from avaliacao import manifesto
from avaliacao.atributos import colunas
from avaliacao.modelos import linhas_elegiveis, prever, treinar_janela, treinar_logistica

MANIFESTO = manifesto.carregar()
ATRIBUTOS = colunas(MANIFESTO["atributos"])
LOGISTICA, TREINO = MANIFESTO["grade"]["logistica"], MANIFESTO["treino"]


def _painel(n: int = 300, semente: int = 0) -> pd.DataFrame:
    gerador = np.random.default_rng(semente)
    painel = pd.DataFrame(gerador.normal(size=(n, len(ATRIBUTOS))), columns=ATRIBUTOS)
    painel["rotulo"] = (painel[ATRIBUTOS[0]] + gerador.normal(0, 1, n) > 0).astype(float)
    painel["aquecimento"] = False
    return painel


def _treinar(painel: pd.DataFrame, **mudancas):
    logistica = {**LOGISTICA, **mudancas}
    return treinar_logistica(painel[ATRIBUTOS], painel["rotulo"], 1.0, logistica, TREINO, ATRIBUTOS)


@pytest.mark.rf("RF12")
def test_linhas_elegiveis_tiram_aquecimento_e_dia_sem_rotulo():
    painel = _painel(6)
    painel.loc[[0, 1], "aquecimento"] = True
    painel.loc[5, "rotulo"] = np.nan
    assert linhas_elegiveis(painel).tolist() == [False, False, True, True, True, False]


@pytest.mark.rf("RF12")
def test_a6_nenhuma_linha_de_aquecimento_chega_ao_fit():
    painel = _painel()
    painel.loc[:33, "aquecimento"] = True
    painel.loc[:33, ATRIBUTOS] = 1e6  # valores absurdos: se entrassem, a média da padronização mudaria muito
    painel["fim_rotulo"] = pd.bdate_range("2012-01-09", periods=len(painel))
    inicio = painel.loc[250, "fim_rotulo"]
    modelo, linhas = treinar_janela(painel, painel.index[:250], inicio, 1.0, MANIFESTO, ATRIBUTOS)
    assert not painel.loc[linhas, "aquecimento"].any()
    assert list(linhas) == list(range(34, 250))
    padronizacao = modelo.named_steps["standardscaler"]
    assert padronizacao.n_samples_seen_ == len(linhas)
    np.testing.assert_allclose(padronizacao.mean_, painel.loc[linhas, ATRIBUTOS].mean(), rtol=1e-12)


@pytest.mark.rf("RF12")
def test_padronizacao_e_pesos_vem_do_treino_e_do_manifesto():
    painel = _painel()
    modelo = _treinar(painel.iloc[:200])
    np.testing.assert_allclose(modelo.named_steps["standardscaler"].mean_, painel.iloc[:200][ATRIBUTOS].mean())
    logistica = modelo.named_steps["logisticregression"]
    assert logistica.class_weight == TREINO["pesos_classe"] == "balanced"
    assert (logistica.C, logistica.max_iter, logistica.solver) == (1.0, LOGISTICA["max_iter"], LOGISTICA["solver"])


@pytest.mark.rf("RF12")
def test_ensaio_treino_vazio_para():
    with pytest.raises(ValueError, match="treino vazio"):
        _treinar(_painel().iloc[:0])


@pytest.mark.rf("RF12")
def test_ensaio_uma_so_classe_para():
    painel = _painel()
    painel["rotulo"] = 1.0
    with pytest.raises(ValueError, match="uma só classe"):
        _treinar(painel)


@pytest.mark.rf("RF12")
def test_ensaio_valor_ausente_para_no_treino_e_na_avaliacao():
    painel = _painel()
    painel.loc[10, ATRIBUTOS[2]] = np.nan
    with pytest.raises(ValueError, match="ausente"):
        _treinar(painel)
    modelo = _treinar(_painel())
    with pytest.raises(ValueError, match="ausente"):
        prever(modelo, painel[ATRIBUTOS], TREINO["limiar_decisao"])


@pytest.mark.rf("RF12")
def test_ensaio_falta_de_convergencia_para():
    assert LOGISTICA["nao_convergencia"] == "para a execucao"
    with pytest.raises(RuntimeError, match="não convergiu"):
        _treinar(_painel(), max_iter=1)


@pytest.mark.rf("RF12", "RF32")
def test_colunas_do_treino_sao_so_os_atributos():
    painel = _painel().assign(ativo="LREN3")
    with pytest.raises(ValueError, match="colunas"):
        treinar_logistica(painel[["ativo", *ATRIBUTOS]], painel["rotulo"], 1.0, LOGISTICA, TREINO, ATRIBUTOS)


@pytest.mark.rf("RF12")
def test_previsao_sobe_so_quando_o_escore_passa_do_limiar():
    painel = _painel()
    modelo = _treinar(painel)
    escore, previsao = prever(modelo, painel[ATRIBUTOS], TREINO["limiar_decisao"])
    assert ((previsao == 1) == (escore > 0.5)).all()
    assert previsao[escore == 0.5].sum() == 0


@pytest.mark.rf("RF12", "RNF2")
def test_a2_treino_com_rotulo_que_alcanca_a_avaliacao_para_antes_do_fit():
    painel = _painel()
    painel["fim_rotulo"] = pd.bdate_range("2012-01-09", periods=len(painel))
    inicio = painel.loc[250, "fim_rotulo"]
    misturado = painel.index[:280]  # 30 linhas de avaliação dentro do treino
    with pytest.raises(RuntimeError, match="vazamento"):
        treinar_janela(painel, misturado, inicio, 1.0, MANIFESTO, ATRIBUTOS)


class _ModeloFixo:
    """Modelo falso com escores fixos para "sobe" (classe 1), em `classes_` fora da ordem crescente."""

    classes_ = np.array([1.0, 0.0])

    def __init__(self, escores):
        self.escores = np.asarray(escores, dtype=float)

    def predict_proba(self, X):
        return np.column_stack([self.escores, 1 - self.escores])


@pytest.mark.rf("RF12")
def test_a3_limiar_estrito_e_escore_da_classe_sobe():
    X = pd.DataFrame(np.zeros((3, len(ATRIBUTOS))), columns=ATRIBUTOS)
    escore, previsao = prever(_ModeloFixo([0.5, 0.5 + 1e-12, 0.2]), X, TREINO["limiar_decisao"])
    assert escore.tolist() == [0.5, 0.5 + 1e-12, 0.2]  # a coluna de "sobe" vem de classes_, não da posição
    assert previsao.tolist() == [0, 1, 0]


@pytest.mark.rf("RF12", "RF13")
def test_a3_cada_tentativa_usa_o_seu_c():
    painel = _painel()
    coeficientes = []
    for C in LOGISTICA["C"]:
        modelo = treinar_logistica(painel[ATRIBUTOS], painel["rotulo"], C, LOGISTICA, TREINO, ATRIBUTOS)
        assert modelo.named_steps["logisticregression"].C == C
        coeficientes.append(modelo.named_steps["logisticregression"].coef_.ravel())
    assert all(not np.allclose(a, b) for a, b in zip(coeficientes, coeficientes[1:], strict=False))
