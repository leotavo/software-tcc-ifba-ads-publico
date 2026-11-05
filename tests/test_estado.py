"""RF08 e T4: o estado do dia conta o próprio dia, a igualdade é baixa e um evento posterior não muda o passado."""

import numpy as np
import pandas as pd
import pytest

from avaliacao import manifesto
from avaliacao.estado import ALTA, BAIXA, estado_do_dia
from avaliacao.eventos import ajustar

ESTADO = manifesto.carregar()["estado"]
MEDIA = ESTADO["media_pregoes"]


def _referencia(fechamento) -> pd.DataFrame:
    fechamento = np.asarray(fechamento, dtype=float)
    datas = pd.bdate_range("2010-01-04", periods=len(fechamento))
    return pd.DataFrame({"ativo": "BOVA11", "data": datas, "abertura": fechamento, "fechamento": fechamento})


def _passeio(n: int, semente: int) -> np.ndarray:
    return 60 * np.exp(np.cumsum(np.random.default_rng(semente).normal(0, 0.012, n)))


@pytest.mark.rf("RF08")
def test_manifesto_fixa_dia_incluso_e_igualdade_como_baixa():
    assert ESTADO["inclui_o_dia"] is True
    assert ESTADO["igualdade"] == "baixa"
    assert ESTADO["serie"] == "fechamento ajustado do BOVA11"


@pytest.mark.rf("RF08")
def test_valores_conhecidos_com_media_de_tres():
    # Médias de 3: 2 (3 > 2, alta); 2,33 (2 < 2,33, baixa); 2,33 (baixa).
    assert estado_do_dia(_referencia([1, 2, 3, 2, 2]), 3).tolist()[2:] == [ALTA, BAIXA, BAIXA]


@pytest.mark.rf("RF08")
def test_media_conta_o_proprio_dia():
    # Com o dia: média(3; 2,2) = 2,6 e 2,2 < 2,6, baixa. Sem o dia, a média seria (1 + 3) / 2 = 2 e daria alta.
    assert estado_do_dia(_referencia([1, 3, 2.2]), 2).iloc[-1] == BAIXA


@pytest.mark.rf("RF08")
def test_igualdade_e_baixa_e_sem_media_completa_fica_sem_estado():
    estado = estado_do_dia(_referencia([50.0] * (MEDIA + 10)), MEDIA)
    assert estado.iloc[: MEDIA - 1].isna().all()
    assert (estado.iloc[MEDIA - 1 :] == BAIXA).all()


@pytest.mark.rf("RF08")
def test_datas_fora_de_ordem_param_a_execucao():
    referencia = _referencia([1.0, 2.0, 3.0]).iloc[[0, 2, 1]]
    with pytest.raises(ValueError, match="crescentes"):
        estado_do_dia(referencia, 2)


@pytest.mark.rf("RF08")
def test_fechamento_ausente_na_referencia_para_a_execucao():
    with pytest.raises(ValueError, match="ausente"):
        estado_do_dia(_referencia([1.0, 2.0, np.nan, 2.0]), 2)


@pytest.mark.rf("RF08")
def test_t4_truncar_em_t_nao_muda_o_estado_de_t():
    referencia = _referencia(_passeio(600, 5))
    completo = estado_do_dia(referencia, MEDIA)
    for corte in [0, MEDIA - 2, MEDIA - 1, MEDIA, 401, 599]:
        parcial = estado_do_dia(referencia.iloc[: corte + 1], MEDIA)
        pd.testing.assert_series_equal(parcial, completo.iloc[: corte + 1])


@pytest.mark.rf("RF02", "RF08")
def test_t4_evento_plantado_no_bova11_nao_muda_o_estado_anterior():
    # Desdobramento de 1 para 10 plantado no pregão 450: até o último dia "com", o estado da série ajustada é o
    # da bruta. Na bruta, o salto derruba o estado para baixa; na ajustada, não.
    fechamento = _passeio(600, 6)
    fechamento[451:] /= 10
    referencia = _referencia(fechamento)
    data_com = referencia["data"].iloc[450]
    ajustada = ajustar(referencia, pd.DataFrame({"data_com": [data_com], "fator": [0.1]}))
    bruto, corrigido = estado_do_dia(referencia, MEDIA), estado_do_dia(ajustada, MEDIA)
    pd.testing.assert_series_equal(corrigido[:data_com], bruto[:data_com])
    assert (bruto.iloc[451:460] == BAIXA).all()
    assert not corrigido.iloc[451:].equals(bruto.iloc[451:])
