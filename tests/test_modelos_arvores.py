"""RF12, RF14 e RF34 (pacote 8): árvore, Random Forest e gradient boosting, com as sementes do manifesto.

Dados sintéticos; nada aqui lê dado real. A logística segue coberta em `test_modelos.py`.
"""

from importlib import metadata

import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.tree import DecisionTreeClassifier
from threadpoolctl import threadpool_limits

from avaliacao import manifesto, modelos
from avaliacao.atributos import colunas
from avaliacao.execucao import colunas_estado, prever_corte, prever_corte_modelo, previsoes_de_teste_do_modelo
from avaliacao.modelos import (
    MODELOS,
    construir,
    parametro_da_grade,
    prever,
    sementes_do_corte,
    treinar,
)

VALORES = manifesto.carregar()
ATRIBUTOS = colunas(VALORES["atributos"])
LIMIAR = VALORES["treino"]["limiar_decisao"]


def _dados(n: int = 400, semente: int = 0) -> tuple[pd.DataFrame, pd.Series]:
    gerador = np.random.default_rng(semente)
    X = pd.DataFrame(gerador.normal(size=(n, len(ATRIBUTOS))), columns=ATRIBUTOS)
    y = pd.Series((X[ATRIBUTOS[0]] * X[ATRIBUTOS[1]] + gerador.normal(0, 0.5, n) > 0).astype(float))
    return X, y


@pytest.mark.rf("RF12", "RF13")
def test_parametro_testado_e_o_unico_campo_com_lista_e_a_ordem_dos_modelos_e_a_do_manifesto():
    assert list(VALORES["grade"]) == list(MODELOS)
    assert [parametro_da_grade(VALORES["grade"][m]) for m in MODELOS] == [
        "C",
        "max_depth",
        "min_samples_leaf",
        "max_iter",
    ]
    with pytest.raises(ValueError, match="exatamente um"):
        parametro_da_grade({"a": [1], "b": [2]})


@pytest.mark.rf("RF12", "RF34")
def test_fixos_do_manifesto_chegam_a_cada_modelo():
    treino, grade = VALORES["treino"], VALORES["grade"]
    arvore = construir("arvore", 5, 3, VALORES)
    assert isinstance(arvore, DecisionTreeClassifier)
    assert (arvore.max_depth, arvore.class_weight, arvore.random_state) == (5, treino["pesos_classe"], 3)
    rf = construir("random_forest", 10, 7, VALORES)
    assert isinstance(rf, RandomForestClassifier)
    assert (rf.n_estimators, rf.max_features, rf.min_samples_leaf, rf.class_weight, rf.random_state) == (
        grade["random_forest"]["n_estimators"],
        grade["random_forest"]["max_features"],
        10,
        "balanced",
        7,
    )
    gb = construir("hist_gradient_boosting", 100, None, VALORES)
    assert isinstance(gb, HistGradientBoostingClassifier)
    fixos = grade["hist_gradient_boosting"]
    assert gb.early_stopping is False is fixos["early_stopping"]  # RF34: sem parada antecipada
    assert (gb.max_iter, gb.learning_rate, gb.max_leaf_nodes, gb.min_samples_leaf, gb.class_weight) == (
        100,
        fixos["learning_rate"],
        fixos["max_leaf_nodes"],
        fixos["min_samples_leaf"],
        "balanced",
    )


@pytest.mark.rf("RF12", "RF14")
def test_valor_fora_da_grade_ou_semente_trocada_para():
    with pytest.raises(ValueError, match="fora da grade"):
        construir("arvore", 4, 0, VALORES)
    with pytest.raises(ValueError, match="semente"):
        construir("arvore", 5, None, VALORES)  # árvore sorteia: sem semente, o resultado mudaria a cada execução
    with pytest.raises(ValueError, match="semente"):
        construir("hist_gradient_boosting", 50, 0, VALORES)  # GB não sorteia: semente seria número sem efeito
    with pytest.raises(ValueError, match="fora da lista"):
        construir("knn", 5, None, VALORES)


@pytest.mark.rf("RF14")
def test_sementes_da_validacao_e_de_cada_janela():
    assert sementes_do_corte("arvore", VALORES, None) == list(range(10))
    assert sementes_do_corte("random_forest", VALORES, 3) == list(range(10))  # G1: sem o índice da janela
    assert sementes_do_corte("random_forest", VALORES, 21) == list(range(10))
    assert sementes_do_corte("logistica", VALORES, 3) == [None]
    assert sementes_do_corte("hist_gradient_boosting", VALORES, None) == [None]


@pytest.mark.rf("RF14")
def test_g1_regra_das_sementes_por_janela_vem_do_manifesto():
    # Pacote 16: o código só executa a regra de `[sementes] por_janela` de 13/11; manifesto com a regra antiga
    # (semente + índice) ou outro texto para a execução, em vez de rodar uma regra que o manifesto não diz.
    antigo = {**VALORES, "sementes": {**VALORES["sementes"], "por_janela": "semente do manifesto + indice da janela"}}
    with pytest.raises(ValueError, match="por_janela"):
        sementes_do_corte("arvore", antigo, 3)
    with pytest.raises(ValueError, match="por_janela"):
        sementes_do_corte("arvore", antigo, None)
    assert sementes_do_corte("logistica", antigo, 3) == [None]  # modelo sem semente não lê a regra


@pytest.mark.rf("RF14", "RNF1")
def test_mesma_semente_mesmo_modelo_e_semente_diferente_outro():
    X, y = _dados()
    for modelo, valor in (("arvore", 8), ("random_forest", 1)):
        a = prever(treinar(modelo, X, y, valor, 0, VALORES, ATRIBUTOS), X, LIMIAR)[0]
        b = prever(treinar(modelo, X, y, valor, 0, VALORES, ATRIBUTOS), X, LIMIAR)[0]
        c = prever(treinar(modelo, X, y, valor, 1, VALORES, ATRIBUTOS), X, LIMIAR)[0]
        np.testing.assert_array_equal(a, b)
        assert not np.array_equal(a, c)


@pytest.mark.rf("RF14", "RNF1")
def test_rf_nao_depende_do_numero_de_processos():
    X, y = _dados()
    um = construir("random_forest", 10, 4, VALORES).set_params(n_jobs=1).fit(X.to_numpy(), y.to_numpy())
    todos = treinar("random_forest", X, y, 10, 4, VALORES, ATRIBUTOS)
    np.testing.assert_array_equal(um.predict_proba(X.to_numpy()), todos.predict_proba(X.to_numpy()))


@pytest.mark.rf("RF34", "RNF1")
def test_gb_reproduz_com_o_numero_de_threads_fixado_e_sem_ele():
    X, y = _dados(2000)
    with threadpool_limits(limits=1):
        um = prever(treinar("hist_gradient_boosting", X, y, 50, None, VALORES, ATRIBUTOS), X, LIMIAR)[0]
    todos = prever(treinar("hist_gradient_boosting", X, y, 50, None, VALORES, ATRIBUTOS), X, LIMIAR)[0]
    de_novo = prever(treinar("hist_gradient_boosting", X, y, 50, None, VALORES, ATRIBUTOS), X, LIMIAR)[0]
    np.testing.assert_array_equal(todos, de_novo)
    np.testing.assert_array_equal(um, todos)


@pytest.mark.rf("RF34")
def test_gb_com_linhas_em_que_a_biblioteca_sorteia_para(monkeypatch):
    X, y = _dados(300)
    monkeypatch.setattr(modelos, "LINHAS_SEM_SORTEIO_GB", 300)
    with pytest.raises(RuntimeError, match="sorteia"):
        treinar("hist_gradient_boosting", X, y, 50, None, VALORES, ATRIBUTOS)
    treinar("arvore", X, y, 3, 0, VALORES, ATRIBUTOS)  # a trava é só do GB


@pytest.mark.rf("RF12")
def test_travas_do_treino_valem_para_os_quatro():
    X, y = _dados()
    for modelo, valor, semente in (("arvore", 3, 0), ("random_forest", 50, 0), ("hist_gradient_boosting", 50, None)):
        with pytest.raises(ValueError, match="uma só classe"):
            treinar(modelo, X, y * 0, valor, semente, VALORES, ATRIBUTOS)
        ausente = X.copy()
        ausente.iloc[3, 2] = np.nan
        with pytest.raises(ValueError, match="ausente"):
            treinar(modelo, ausente, y, valor, semente, VALORES, ATRIBUTOS)
        with pytest.raises(ValueError, match="colunas"):
            treinar(modelo, X.assign(ativo=1), y, valor, semente, VALORES, ATRIBUTOS)


def _painel(inicio: str = "2012-01-02", fim: str = "2013-12-31", semente: int = 3) -> pd.DataFrame:
    gerador = np.random.default_rng(semente)
    datas = pd.bdate_range(inicio, fim)
    painel = pd.DataFrame(gerador.normal(size=(len(datas), len(ATRIBUTOS))), columns=ATRIBUTOS)
    painel.insert(0, "ativo", "ABEV3")
    painel.insert(1, "data", datas)
    painel["fim_rotulo"] = painel["data"].shift(-5)
    painel["rotulo"] = (painel[ATRIBUTOS[0]] + gerador.normal(0, 1, len(datas)) > 0).astype(float)
    painel.loc[painel["fim_rotulo"].isna(), "rotulo"] = np.nan
    painel["aquecimento"] = False
    painel.loc[:33, "aquecimento"] = True
    for nome in colunas_estado(VALORES):
        painel[nome] = np.where(gerador.random(len(datas)) > 0.5, "alta", "baixa")
    return painel


CORTE_2013 = (pd.Timestamp("2013-01-01"), pd.Timestamp("2013-12-31"))


@pytest.mark.rf("RF11", "RF14")
def test_uma_previsao_por_semente_nas_mesmas_linhas():
    painel = _painel()
    contagem = []
    previsoes, _ = prever_corte_modelo(painel, CORTE_2013, "V2013", "arvore", 8, VALORES, {"x": "y"}, contagem)
    assert previsoes["semente"].tolist() == [s for s in range(10) for _ in range(len(previsoes) // 10)]
    por_semente = [
        parte.drop(columns=["semente", "semente_manifesto", "escore", "previsao"])
        for _, parte in previsoes.groupby("semente")
    ]
    for parte in por_semente[1:]:
        pd.testing.assert_frame_equal(parte.reset_index(drop=True), por_semente[0].reset_index(drop=True))
    assert previsoes.groupby("semente")["previsao"].apply(tuple).nunique() > 1  # as sementes mudam a árvore
    assert len(contagem) == 1  # a contagem por ativo não se repete por semente
    assert contagem[0]["avaliadas"] == len(previsoes) // 10
    assert set(previsoes["parametro"]) == {"max_depth"} and set(previsoes["valor"]) == {8}


@pytest.mark.rf("RF11")
def test_esquema_das_previsoes_dos_quatro_e_o_da_fase_1():
    painel = _painel()
    gb, _ = prever_corte_modelo(painel, CORTE_2013, "V2013", "hist_gradient_boosting", 50, VALORES, {"x": "y"})
    assert gb["semente"].isna().all() and str(gb["semente"].dtype) == "Int64"
    estados = colunas_estado(VALORES)
    assert list(gb.columns) == [
        *[
            "data",
            "fim_rotulo",
            "x",
            "ativo",
            "janela",
            "modelo",
            "parametro",
            "valor",
            "semente",
            "semente_manifesto",
            "rotulo",
        ],
        *estados,
        *["escore", "previsao"],
    ]
    fase_1, _ = prever_corte(painel, CORTE_2013, "V2013", 0.1, VALORES, {"x": "y"})
    assert list(fase_1.columns) == [
        *["data", "fim_rotulo", "x", "ativo", "janela", "modelo", "C", "rotulo"],
        *estados,
        *["escore", "previsao"],
    ]


@pytest.mark.rf("RF09", "RF14")
def test_g1_sementes_0_a_9_em_toda_janela_de_teste():
    painel = _painel("2013-01-01", "2025-12-31", semente=5)
    previsoes, fora = previsoes_de_teste_do_modelo(painel, "arvore", 3, VALORES, {"x": "y"})
    assert list(fora) == [f"J{i:02d}" for i in range(22)]
    for indice, (janela, parte) in enumerate(previsoes.groupby("janela", sort=True)):
        assert janela == f"J{indice:02d}"
        assert sorted(set(parte["semente"])) == list(range(10))  # sem somar o índice (G1, pacote 16)
        assert (parte["semente"] == parte["semente_manifesto"]).all()


@pytest.mark.rf("RF11")
def test_valor_inteiro_nao_vira_float_ao_juntar_modelos():
    painel = _painel()
    arvore, _ = prever_corte_modelo(painel, CORTE_2013, "V2013", "arvore", 3, VALORES, {"x": "y"})
    gb, _ = prever_corte_modelo(painel, CORTE_2013, "V2013", "hist_gradient_boosting", 50, VALORES, {"x": "y"})
    juntos = pd.concat([arvore, gb], ignore_index=True)
    assert set(map(type, juntos["valor"])) == {int}
    assert ",max_depth,3,0," in juntos.to_csv(index=False, lineterminator="\n")


@pytest.mark.rf("RF34")
def test_trava_do_gb_na_fronteira_dos_200000_e_na_versao_conferida():
    # Painel 90, X* (A6 da crítica do pacote 8): o limite é o `subsample` de `_BinMapper` na scikit-learn 1.8.0
    # (Apêndice A, apendice-b.tex:105: "com menos de 200.000 linhas, também não [sorteia]"). Trocar a versão obriga a
    # rever a trava; o teste não lê o atributo privado da biblioteca.
    assert modelos.LINHAS_SEM_SORTEIO_GB == 200_000
    assert metadata.version("scikit-learn") == "1.8.0"
    X = pd.DataFrame(np.zeros((200_000, len(ATRIBUTOS))), columns=ATRIBUTOS)
    y = pd.Series(np.arange(200_000) % 2, dtype=float)
    with pytest.raises(RuntimeError, match="sorteia"):  # a trava roda antes do fit: o teste é barato
        treinar("hist_gradient_boosting", X, y, 50, None, VALORES, ATRIBUTOS)
