"""Atributos do dia (RF07, RF32): médias, MACD e RSI, só com fechamentos até o dia e sem unidade de preço.

Cada atributo é uma razão entre preços do mesmo ativo. O ajuste por um evento multiplica todos os preços até o último
dia "com" pelo mesmo fator, que se cancela na razão: os atributos desses dias não mudam (T6). O código do ativo não
entra como atributo.
"""

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from avaliacao.dados import conferir_series


def colunas(atributos: dict) -> list[str]:
    """Nomes dos atributos, na ordem da matriz, a partir de `[atributos]` do manifesto."""
    medias = [f"media_{tipo}_{n}" for tipo in ["simples", "exponencial"] for n in atributos["medias"]]
    return [*medias, *atributos["macd_colunas"], "rsi"]


def arredondar(tabela: pd.DataFrame, algarismos: int) -> pd.DataFrame:
    """Cada valor como o decimal mais próximo com `algarismos` algarismos significativos, lido de volta como float.

    Pacote 16 (V2 e G9, decisão do autor de 13/11/2026; `[atributos] algarismos_significativos`): a conta é
    `float(format(x, ".{algarismos - 1}e"))`, que arredonda o valor binário exato (ao par no empate) e não depende de
    escala, como pedem as razões (1e-3 a 1e-1) e o RSI (0 a 100). NaN e -0,0 ficam como estão. Tira do treino a
    diferença de ordem 1e-14 que mudava a escolha do GB; um valor perto da metade da última casa ainda pode virar.
    """
    if type(algarismos) is not int or not 1 <= algarismos <= 17:
        raise ValueError(f"algarismos significativos {algarismos!r}: inteiro de 1 a 17")
    formato = f".{algarismos - 1}e"
    valores = tabela.to_numpy(dtype=float)
    feitos = np.array([float(format(x, formato)) for x in valores.ravel()], dtype=float).reshape(valores.shape)
    return pd.DataFrame(feitos, index=tabela.index, columns=tabela.columns)


def _media_simples(valores: np.ndarray, n: int) -> np.ndarray:
    """Média de cada janela de `n` valores terminada no dia; NaN antes da primeira janela completa.

    Cada janela é somada por inteiro, sem soma corrida: o valor de um dia não carrega erro de arredondamento dos
    dias anteriores à janela.
    """
    media = np.full(len(valores), np.nan)
    if len(valores) >= n:
        media[n - 1 :] = sliding_window_view(valores, n).mean(axis=1)
    return media


def _rsi(fechamento: np.ndarray, n: int, sem_baixa: float, sem_movimento: float) -> np.ndarray:
    """RSI de `n` diferenças, com média simples das altas e das baixas; `100 - 100 / (1 + RS)`."""
    diferencas = np.diff(fechamento)
    altas = np.concatenate([[np.nan], _media_simples(np.maximum(diferencas, 0.0), n)])
    baixas = np.concatenate([[np.nan], _media_simples(np.maximum(-diferencas, 0.0), n)])
    with np.errstate(divide="ignore", invalid="ignore"):
        rsi = 100 - 100 / (1 + altas / baixas)
    rsi[(baixas == 0) & (altas > 0)] = sem_baixa
    rsi[(baixas == 0) & (altas == 0)] = sem_movimento
    return rsi


def _de_um_ativo(fechamento: pd.Series, atributos: dict) -> pd.DataFrame:
    valores = fechamento.to_numpy(dtype=float)
    tabela = {}
    for n in atributos["medias"]:
        tabela[f"media_simples_{n}"] = valores / _media_simples(valores, n) - 1
    for n in atributos["medias"]:
        tabela[f"media_exponencial_{n}"] = fechamento / fechamento.ewm(span=n, adjust=True).mean() - 1
    curta, longa, sinal = atributos["macd"]
    macd = fechamento.ewm(span=curta, adjust=True).mean() - fechamento.ewm(span=longa, adjust=True).mean()
    nome_macd, nome_sinal = atributos["macd_colunas"]
    tabela[nome_macd] = macd / fechamento
    tabela[nome_sinal] = macd.ewm(span=sinal, adjust=True).mean() / fechamento
    tabela["rsi"] = _rsi(valores, atributos["rsi"], atributos["rsi_sem_baixa"], atributos["rsi_sem_movimento"])
    return pd.DataFrame(tabela, index=fechamento.index)[colunas(atributos)]


def calcular(painel: pd.DataFrame, atributos: dict) -> pd.DataFrame:
    """Matriz de atributos com o índice do painel, mais a coluna `aquecimento` (fora do treino).

    `atributos` é a seção `[atributos]` do manifesto. `aquecimento` marca os primeiros `aquecimento_pregoes` pregões
    de cada ativo, que o MACD com a linha de sinal precisa. Os pregões são contados na série do próprio ativo.
    Fechamento ausente ou datas fora de ordem param a execução.
    """
    conferir_series(painel, ["fechamento"])
    partes = [_de_um_ativo(serie["fechamento"], atributos) for _, serie in painel.groupby("ativo", sort=False)]
    matriz = pd.concat(partes).reindex(painel.index)
    matriz["aquecimento"] = painel.groupby("ativo", sort=False).cumcount() < atributos["aquecimento_pregoes"]
    return matriz
