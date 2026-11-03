"""Estado do dia (RF08): alta se o fechamento ajustado da referência fica acima da média dos seus últimos fechamentos.

A média conta o próprio dia (`[estado] inclui_o_dia`); a igualdade é baixa (`[estado] igualdade`). O estado fica
conhecido no fechamento do dia da previsão e não é atributo.
"""

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

ALTA, BAIXA = "alta", "baixa"


def estado_do_dia(referencia: pd.DataFrame, media_pregoes: int) -> pd.Series:
    """Estado por data da série de referência; NaN nos dias com menos de `media_pregoes` fechamentos até eles.

    `referencia` traz `data` e `fechamento` de um só ativo, em datas estritamente crescentes e sem fechamento ausente;
    senão, a execução para. Cada média soma a janela inteira, sem soma corrida, como em `atributos`.
    """
    if not referencia["data"].is_monotonic_increasing or referencia["data"].duplicated().any():
        raise ValueError("datas da referência não estritamente crescentes")
    if referencia["fechamento"].isna().any():
        raise ValueError("fechamento ausente na referência")  # NaN > média daria "baixa" sem aviso
    fechamento = referencia["fechamento"].to_numpy(dtype=float)
    estado = np.full(len(fechamento), np.nan, dtype=object)
    if len(fechamento) >= media_pregoes:
        media = sliding_window_view(fechamento, media_pregoes).mean(axis=1)
        estado[media_pregoes - 1 :] = np.where(fechamento[media_pregoes - 1 :] > media, ALTA, BAIXA)
    return pd.Series(estado, index=pd.DatetimeIndex(referencia["data"]), name="estado", dtype="str")
