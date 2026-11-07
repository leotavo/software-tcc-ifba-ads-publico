"""Treino dos modelos (RF12). Nesta fatia, só a regressão logística, com as travas que param a execução.

Uma função decide que linhas entram no treino e na avaliação (`linhas_elegiveis`); o treino recebe só essas linhas.
Treino vazio, valor ausente, uma só classe ou falta de convergência param a execução: nenhum deles vira previsão.
"""

import warnings

import numpy as np
import pandas as pd
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler

from avaliacao.particao import conferir_sem_vazamento


def linhas_elegiveis(painel: pd.DataFrame) -> pd.Series:
    """Linhas com rótulo e fora do aquecimento: a única regra de elegibilidade, para treino e avaliação.

    A partição só corta por data e purga; o dia sem rótulo e o de aquecimento saem aqui. O estado do dia não entra:
    ele não é atributo e só pesa na medida, que começa em 2015.
    """
    return painel["rotulo"].notna() & ~painel["aquecimento"].astype(bool)


def _conferir_treino(X: pd.DataFrame, y: pd.Series, atributos: list[str]) -> None:
    if list(X.columns) != atributos:
        raise ValueError(f"colunas do treino {list(X.columns)}; esperado {atributos}")
    if X.empty:
        raise ValueError("treino vazio")
    if X.isna().any().any() or y.isna().any():
        raise ValueError("valor ausente no treino")
    if y.nunique() < 2:
        raise ValueError(f"treino com uma só classe: {sorted(y.unique())}")


def treinar_logistica(X: pd.DataFrame, y: pd.Series, C: float, logistica: dict, treino: dict, atributos: list[str]):
    """Padronização e regressão logística, ajustadas só no treino recebido.

    `logistica` é `[grade.logistica]` do manifesto e `treino`, `[treino]`. A falta de convergência dentro de `max_iter`
    para a execução (`nao_convergencia`), em vez de sair como aviso.
    """
    _conferir_treino(X, y, atributos)
    modelo = make_pipeline(
        StandardScaler(),
        LogisticRegression(
            C=C,
            l1_ratio=logistica["l1_ratio"],
            solver=logistica["solver"],
            max_iter=logistica["max_iter"],
            class_weight=treino["pesos_classe"],
        ),
    )
    with warnings.catch_warnings():
        warnings.simplefilter("error", ConvergenceWarning)
        try:
            modelo.fit(X.to_numpy(), y.to_numpy())
        except ConvergenceWarning as aviso:
            raise RuntimeError(f"a logística não convergiu (C = {C}): {aviso}") from None
    return modelo


def treinar_janela(
    painel: pd.DataFrame, treino_idx: pd.Index, inicio: pd.Timestamp, C: float, manifesto: dict, atributos: list[str]
):
    """Treina a logística nas linhas de `treino_idx` que `linhas_elegiveis` aceita; devolve o modelo e essas linhas.

    Antes do `fit`, confere de novo, sobre as linhas que vão de fato ao treino, que nenhum rótulo termina em `inicio`
    ou depois (RF12): a conferência da partição vale para o índice que ela devolveu; esta, para o que o `fit` recebe.
    """
    linhas = treino_idx[linhas_elegiveis(painel.loc[treino_idx]).to_numpy()]
    conferir_sem_vazamento(painel, linhas, inicio)
    X, y = painel.loc[linhas, atributos], painel.loc[linhas, "rotulo"]
    modelo = treinar_logistica(X, y, C, manifesto["grade"]["logistica"], manifesto["treino"], atributos)
    return modelo, linhas


def prever(modelo: Pipeline, X: pd.DataFrame, limiar: float) -> tuple[np.ndarray, np.ndarray]:
    """Escore de "sobe" e previsão: "sobe" (1) quando o escore passa do limiar, estritamente.

    O escore é a coluna da classe 1 ("sobe"), achada em `classes_`, e não a segunda coluna por posição.
    """
    if X.isna().any().any():
        raise ValueError("valor ausente na avaliação")
    sobe = list(modelo.classes_).index(1)
    escore = modelo.predict_proba(X.to_numpy())[:, sobe]
    return escore, (escore > limiar).astype(int)
