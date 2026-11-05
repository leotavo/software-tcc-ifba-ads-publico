"""Alvo do estudo (RF06): "sobe" se algum fechamento dos próximos pregões do próprio ativo alcança a alta mínima."""

import pandas as pd

from avaliacao.dados import conferir_series


def fim_do_rotulo(painel: pd.DataFrame, horizonte: int) -> pd.Series:
    """Data do `horizonte`-ésimo fechamento seguinte na série do próprio ativo; NaT se não houver.

    Para a execução se as datas de algum ativo não forem estritamente crescentes.
    """
    conferir_series(painel, [])
    return painel.groupby("ativo", sort=False)["data"].shift(-horizonte)


def rotular(painel: pd.DataFrame, horizonte: int, alta_minima: float, tolerancia: float) -> pd.Series:
    """1,0 para "sobe", 0,0 para "não sobe" e NaN para o dia sem `horizonte` fechamentos seguintes.

    Retorno do dia = maior fechamento dos `horizonte` pregões seguintes do próprio ativo / fechamento do dia - 1.
    "Sobe" se o retorno >= `alta_minima` - `tolerancia` (`[alvo]` do manifesto): a tolerância absoluta impede que
    um +2% exato vire "não sobe" por arredondamento. Falta de dado não vira "não sobe": fechamento ausente ou datas fora
    de ordem param a execução. Assim, o rótulo só falta onde falta o fim do rótulo, e as duas colunas concordam.
    """
    conferir_series(painel, ["fechamento"])
    fechamento = painel.groupby("ativo", sort=False)["fechamento"]
    seguintes = pd.concat([fechamento.shift(-k) for k in range(1, horizonte + 1)], axis=1)
    retorno = seguintes.max(axis=1, skipna=False) / painel["fechamento"] - 1
    rotulo = (retorno >= alta_minima - tolerancia).astype(float)
    return rotulo.where(retorno.notna())
