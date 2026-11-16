"""Treino dos modelos (RF12, RF14, RF34): regressão logística, árvore, Random Forest e gradient boosting.

Uma função decide que linhas entram no treino e na avaliação (`linhas_elegiveis`); o treino recebe só essas linhas.
Treino vazio, valor ausente, uma só classe ou falta de convergência param a execução: nenhum deles vira previsão.
Os parâmetros fixos e a grade vêm de `[grade.<modelo>]` do manifesto; o parâmetro testado é o único campo com lista.

O scikit-learn só é importado quando um modelo é construído ou treinado (`_sklearn`; G5, decisão do autor de 13/11/2026,
pacote 16): o comando (`__main__`), `execucao` e este módulo carregam sem ele, e a etapa B, que não treina, roda num
ambiente sem o scikit-learn.
"""

import warnings
from types import SimpleNamespace

import numpy as np
import pandas as pd

from avaliacao.particao import conferir_sem_vazamento

MODELOS = ("logistica", "arvore", "random_forest", "hist_gradient_boosting")  # ordem das tabelas e da seleção
# Acima deste número de linhas, o HistGradientBoostingClassifier sorteia a amostra dos limiares das faixas
# (`subsample` de `_BinMapper`, 2 x 10^5 na 1.8.0). O texto diz que o GB não sorteia (Apêndice A); por isso, para.
LINHAS_SEM_SORTEIO_GB = 200_000
# A única regra de sementes por janela que o código executa (G1, decisão do autor de 13/11/2026, pacote 16). Até a
# `execucao-congelada-v1`, a semente da janela de teste j era a do manifesto mais j.
POR_JANELA = "as sementes do manifesto em toda janela, de validacao e de teste, sem somar o indice da janela"


def _sklearn() -> SimpleNamespace:
    """As classes do scikit-learn que o treino usa, importadas na hora (G5)."""
    from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.tree import DecisionTreeClassifier

    return SimpleNamespace(
        HistGradientBoostingClassifier=HistGradientBoostingClassifier,
        RandomForestClassifier=RandomForestClassifier,
        ConvergenceWarning=ConvergenceWarning,
        LogisticRegression=LogisticRegression,
        make_pipeline=make_pipeline,
        StandardScaler=StandardScaler,
        DecisionTreeClassifier=DecisionTreeClassifier,
    )


def linhas_elegiveis(painel: pd.DataFrame) -> pd.Series:
    """Linhas com rótulo e fora do aquecimento: a única regra de elegibilidade, para treino e avaliação.

    A partição só corta por data e purga; o dia sem rótulo e o de aquecimento saem aqui. O estado do dia não entra:
    ele não é atributo e só pesa na medida, que começa em 2015.
    """
    return painel["rotulo"].notna() & ~painel["aquecimento"].astype(bool)


def parametro_da_grade(grade_modelo: dict) -> str:
    """Nome do parâmetro testado: o único campo da grade do modelo cujo valor é uma lista."""
    listas = [nome for nome, valor in grade_modelo.items() if isinstance(valor, list)]
    if len(listas) != 1:
        raise ValueError(f"a grade precisa de exatamente um parâmetro com lista; veio {listas}")
    return listas[0]


def sementes_do_corte(modelo: str, manifesto: dict, indice_janela: int | None) -> list[int | None]:
    """Sementes de treino de um corte (`[sementes]`): dez para árvore e RF, nenhuma (`[None]`) para os outros dois.

    As mesmas sementes do manifesto em toda janela, de validação (`indice_janela` `None`) e de teste, sem somar o índice
    (`[sementes] por_janela`, G1). Para se `por_janela` trouxer outra regra: o código não executa regra que não conhece.
    """
    sementes = manifesto["sementes"]
    if modelo not in sementes["aplica_a"]:
        return [None]
    if sementes["por_janela"] != POR_JANELA:
        raise ValueError(f"[sementes] por_janela {sementes['por_janela']!r}: o código executa só {POR_JANELA!r}")
    return list(sementes["modelos"])


def _conferir_treino(X: pd.DataFrame, y: pd.Series, atributos: list[str]) -> None:
    if list(X.columns) != atributos:
        raise ValueError(f"colunas do treino {list(X.columns)}; esperado {atributos}")
    if X.empty:
        raise ValueError("treino vazio")
    if X.isna().any().any() or y.isna().any():
        raise ValueError("valor ausente no treino")
    if y.nunique() < 2:
        raise ValueError(f"treino com uma só classe: {sorted(y.unique())}")


def construir(modelo: str, valor, semente: int | None, manifesto: dict):
    """Estimador sem treino de um modelo, com o valor testado da grade, os fixos do manifesto e a semente.

    Pesos de classe de `[treino] pesos_classe` nos quatro; padronização só na logística (`[treino] padronizacao`).
    Árvore e RF recebem a semente (`random_state`); os outros dois não sorteiam e recebem `None`, conferido aqui.
    """
    if modelo not in MODELOS:
        raise ValueError(f"modelo fora da lista: {modelo}")
    grade = manifesto["grade"][modelo]
    if valor not in grade[parametro_da_grade(grade)]:
        raise ValueError(f"{modelo}: valor {valor!r} fora da grade {grade[parametro_da_grade(grade)]}")
    sorteia = modelo in manifesto["sementes"]["aplica_a"]
    if sorteia != (semente is not None):
        raise ValueError(f"{modelo}: semente {semente!r} incompatível com `[sementes] aplica_a`")
    pesos = manifesto["treino"]["pesos_classe"]
    sk = _sklearn()
    if modelo == "logistica":
        return sk.make_pipeline(
            sk.StandardScaler(),
            sk.LogisticRegression(
                C=valor,
                l1_ratio=grade["l1_ratio"],
                solver=grade["solver"],
                max_iter=grade["max_iter"],
                class_weight=pesos,
            ),
        )
    if modelo == "arvore":
        return sk.DecisionTreeClassifier(max_depth=valor, class_weight=pesos, random_state=semente)
    if modelo == "random_forest":
        return sk.RandomForestClassifier(
            n_estimators=grade["n_estimators"],
            max_features=grade["max_features"],
            min_samples_leaf=valor,
            class_weight=pesos,
            random_state=semente,
            n_jobs=-1,  # só no treino: com random_state fixo, as árvores não dependem do número de processos
        )
    return sk.HistGradientBoostingClassifier(
        max_iter=valor,
        learning_rate=grade["learning_rate"],
        max_leaf_nodes=grade["max_leaf_nodes"],
        min_samples_leaf=grade["min_samples_leaf"],
        early_stopping=grade["early_stopping"],
        class_weight=pesos,
    )


def treinar(modelo: str, X: pd.DataFrame, y: pd.Series, valor, semente: int | None, manifesto: dict, atributos):
    """Confere e treina um modelo nas linhas recebidas.

    Na logística, a falta de convergência dentro de `max_iter` para a execução (`nao_convergencia`), em vez de sair
    como aviso. No GB, treino com `LINHAS_SEM_SORTEIO_GB` linhas ou mais para: ali a biblioteca passaria a sortear.
    """
    _conferir_treino(X, y, atributos)
    if modelo == "hist_gradient_boosting" and len(X) >= LINHAS_SEM_SORTEIO_GB:
        raise RuntimeError(f"GB com {len(X)} linhas: a partir de {LINHAS_SEM_SORTEIO_GB} a biblioteca sorteia")
    estimador = construir(modelo, valor, semente, manifesto)
    convergencia = _sklearn().ConvergenceWarning
    with warnings.catch_warnings():
        warnings.simplefilter("error", convergencia)
        try:
            estimador.fit(X.to_numpy(), y.to_numpy())
        except convergencia as aviso:
            raise RuntimeError(f"a logística não convergiu (C = {valor}): {aviso}") from None
    if modelo == "random_forest":
        # A previsão em paralelo soma as árvores numa ordem que varia entre execuções (diferença de 1e-16 no escore,
        # medida no pacote 8); com um processo, a soma tem ordem fixa e o escore se repete bit a bit (RNF1).
        estimador.set_params(n_jobs=1)
    return estimador


def treinar_logistica(X: pd.DataFrame, y: pd.Series, C: float, logistica: dict, treino: dict, atributos: list[str]):
    """Padronização e regressão logística, ajustadas só no treino recebido (forma da fatia R1).

    `logistica` é `[grade.logistica]` do manifesto e `treino`, `[treino]`.
    """
    manifesto = {"grade": {"logistica": logistica}, "treino": treino, "sementes": {"aplica_a": []}}
    return treinar("logistica", X, y, C, None, manifesto, atributos)


def treinar_janela(
    painel: pd.DataFrame,
    treino_idx: pd.Index,
    inicio: pd.Timestamp,
    valor,
    manifesto: dict,
    atributos: list[str],
    *,
    modelo: str = "logistica",
    semente: int | None = None,
):
    """Treina um modelo nas linhas de `treino_idx` que `linhas_elegiveis` aceita; devolve o modelo e essas linhas.

    Antes do `fit`, confere de novo, sobre as linhas que vão de fato ao treino, que nenhum rótulo termina em `inicio`
    ou depois (RF12): a conferência da partição vale para o índice que ela devolveu; esta, para o que o `fit` recebe.
    """
    linhas = treino_idx[linhas_elegiveis(painel.loc[treino_idx]).to_numpy()]
    conferir_sem_vazamento(painel, linhas, inicio)
    X, y = painel.loc[linhas, atributos], painel.loc[linhas, "rotulo"]
    return treinar(modelo, X, y, valor, semente, manifesto, atributos), linhas


def prever(modelo, X: pd.DataFrame, limiar: float) -> tuple[np.ndarray, np.ndarray]:
    """Escore de "sobe" e previsão: "sobe" (1) quando o escore passa do limiar, estritamente.

    O escore é a coluna da classe 1 ("sobe"), achada em `classes_`, e não a segunda coluna por posição.
    """
    if X.isna().any().any():
        raise ValueError("valor ausente na avaliação")
    sobe = list(modelo.classes_).index(1)
    escore = modelo.predict_proba(X.to_numpy())[:, sobe]
    return escore, (escore > limiar).astype(int)
