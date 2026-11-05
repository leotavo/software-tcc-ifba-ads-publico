"""RF06 e T5: o rótulo olha só os cinco fechamentos seguintes do próprio ativo, e falta de dado fica sem rótulo."""

import numpy as np
import pandas as pd
import pytest

from avaliacao import manifesto
from avaliacao.alvo import fim_do_rotulo, rotular

ALVO = manifesto.carregar()["alvo"]


def _painel(fechamentos: dict[str, list[float]]) -> pd.DataFrame:
    partes = [
        pd.DataFrame({"ativo": ativo, "data": pd.bdate_range("2020-01-01", periods=len(f)), "fechamento": f})
        for ativo, f in fechamentos.items()
    ]
    return pd.concat(partes, ignore_index=True)


def _rotular(painel: pd.DataFrame, tolerancia: float = ALVO["tolerancia"]) -> list[float]:
    return rotular(painel, ALVO["horizonte_pregoes"], ALVO["alta_minima"], tolerancia).tolist()


@pytest.mark.rf("RF06")
def test_valor_conhecido_em_ate_cinco_pregoes():
    # Dia 0: o máximo dos cinco seguintes é 102 (+2%). Dia 1: 102 / 101 - 1 < 2%. Dia 2: 102 / 99 - 1 > 2%.
    rotulos = _rotular(_painel({"LREN3": [100, 101, 99, 102, 100, 100, 100, 100]}))
    assert rotulos[:3] == [1.0, 0.0, 1.0]
    assert np.isnan(rotulos[3:]).all()


@pytest.mark.rf("RF06")
def test_fronteira_de_2_por_cento_conta_como_sobe():
    # 16,50 -> 16,83 é +2% exato, mas em ponto flutuante dá 0,0199999999999998: sem a tolerância, viraria "não sobe".
    subida = [16.50, 16.83, 16.0, 16.0, 16.0, 16.0]
    assert _rotular(_painel({"LREN3": subida}))[0] == 1.0
    assert _rotular(_painel({"LREN3": subida}), tolerancia=0.0)[0] == 0.0
    assert _rotular(_painel({"LREN3": [16.50, 16.82, 16.0, 16.0, 16.0, 16.0]}))[0] == 0.0


@pytest.mark.rf("RF06")
def test_os_cinco_pregoes_sao_do_proprio_ativo():
    # A alta da EQTL3 não rotula a LREN3, embora as duas estejam no mesmo painel.
    painel = _painel({"LREN3": [100.0] * 7, "EQTL3": [50.0, 60.0, 60.0, 60.0, 60.0, 60.0, 60.0]})
    rotulos = _rotular(painel)
    assert rotulos[:2] == [0.0, 0.0]
    assert np.isnan(rotulos[2:7]).all()  # sem o agrupamento por ativo, a LREN3 leria fechamentos da EQTL3
    assert rotulos[7:9] == [1.0, 0.0]


@pytest.mark.rf("RF06")
def test_t5_dia_sem_cinco_fechamentos_fica_sem_rotulo():
    painel = _painel({"LREN3": [100.0, 110.0, 100.0, 100.0, 100.0, 100.0, 100.0]})
    rotulos = rotular(painel, ALVO["horizonte_pregoes"], ALVO["alta_minima"], ALVO["tolerancia"])
    assert rotulos.notna().tolist() == [True, True] + [False] * 5
    # O rótulo e o fim do rótulo concordam: rótulo existe se e só se há o quinto fechamento seguinte.
    assert (rotulos.notna() == fim_do_rotulo(painel, ALVO["horizonte_pregoes"]).notna()).all()


@pytest.mark.rf("RF06")
def test_t5_falta_de_dado_para_a_execucao_em_vez_de_virar_nao_sobe():
    fechamentos = [100.0, 100.0, 100.0, np.nan, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0]
    with pytest.raises(ValueError, match="ausente"):
        _rotular(_painel({"LREN3": fechamentos}))


@pytest.mark.rf("RF06", "RF09")
def test_datas_fora_de_ordem_param_rotulo_e_fim_do_rotulo():
    painel = _painel({"LREN3": [100.0] * 7}).iloc[[0, 2, 1, 3, 4, 5, 6]]
    with pytest.raises(ValueError, match="crescentes"):
        _rotular(painel)
    with pytest.raises(ValueError, match="crescentes"):
        fim_do_rotulo(painel, ALVO["horizonte_pregoes"])


@pytest.mark.rf("RF06")
def test_t5_rotulo_nao_le_alem_do_quinto_fechamento():
    base = [100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0]
    alterado = base[:6] + [150.0, 150.0]  # muda só o sexto fechamento em diante
    assert _rotular(_painel({"LREN3": base}))[0] == _rotular(_painel({"LREN3": alterado}))[0] == 0.0
