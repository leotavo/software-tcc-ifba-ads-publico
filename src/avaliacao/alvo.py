"""Alvo do estudo. Nesta fatia, só o fim do rótulo, que a partição usa."""

import pandas as pd


def fim_do_rotulo(painel: pd.DataFrame, horizonte: int) -> pd.Series:
    """Data do `horizonte`-ésimo fechamento seguinte na série do próprio ativo; NaT se não houver.

    O painel precisa estar em ordem de data dentro de cada ativo (conferido pelo T0).
    """
    return painel.groupby("ativo", sort=False)["data"].shift(-horizonte)
