"""Alarme de saltos (RF05, T11): abertura contra o fechamento anterior na série ajustada, com valores à mão.

Os limites dos testes de fronteira são potências de dois (0,25), para que o salto exato não dependa de arredondamento
binário; o limite do estudo (0,30) vem do manifesto e é usado nos testes de ouro.
"""

import pandas as pd
import pytest

from avaliacao.eventos import MOTIVO_NAO_REMOVE, MOTIVO_SEM_EVENTO, ajustar, fatores, saltos_marcados


def serie(*registros, ativo="TOTS3"):
    datas, aberturas, fechamentos = zip(*registros, strict=True)
    return pd.DataFrame(
        {"ativo": ativo, "data": pd.to_datetime(datas), "abertura": aberturas, "fechamento": fechamentos}
    )


def capital(*linhas):
    """Eventos de capital no formato de `ler_capital`: (data com, data ex, tipo, fator)."""
    tabela = pd.DataFrame(linhas, columns=["data_com", "data_ex", "tipo", "fator"])
    for coluna in ["data_com", "data_ex"]:
        tabela[coluna] = pd.to_datetime(tabela[coluna])
    return tabela


SEM_EVENTO = capital()
TOL = 0.03  # `[eventos] tolerancia_razao` do manifesto
SEM_PROVENTO = pd.DataFrame({"data_com": pd.to_datetime([]), "valor": []})


def ajustada(bruta, eventos):
    return ajustar(bruta, fatores(bruta, SEM_PROVENTO, eventos))


@pytest.mark.rf("RF05")
def test_salto_sem_evento_acima_do_limite_e_marcado():
    bruta = serie(("2020-01-02", 10.0, 10.0), ("2020-01-03", 14.0, 14.0), ("2020-01-06", 14.0, 14.0))
    marcados = saltos_marcados(bruta, SEM_EVENTO, 0.30, TOL, True)
    assert marcados["data"].tolist() == [pd.Timestamp("2020-01-03")]
    assert marcados["salto"].tolist() == pytest.approx([0.4])
    assert marcados["motivo"].tolist() == [MOTIVO_SEM_EVENTO]
    assert marcados["ativo"].tolist() == ["TOTS3"]


@pytest.mark.rf("RF05")
def test_desdobramento_com_fator_certo_some_do_alarme():
    # 1 para 5: o preço cai de 50 para 10 no dia ex; o fator 1/5 leva os 50 a 10 na série ajustada.
    bruta = serie(("2020-01-02", 50.0, 50.0), ("2020-01-03", 10.0, 10.0), ("2020-01-06", 10.0, 10.0))
    eventos = capital(("2020-01-02", "2020-01-03", "desdobramento", 1 / 5))
    assert saltos_marcados(bruta, eventos, 0.30, TOL, True).empty is False  # sem ajuste, o salto de -80% aparece
    assert saltos_marcados(ajustada(bruta, eventos), eventos, 0.30, TOL, True).empty


@pytest.mark.rf("RF05")
def test_evento_com_fator_errado_fica_marcado_no_dia_ex():
    # O arquivo diz 1 para 2, o preço caiu 1 para 5: na série ajustada sobra 10 / (50 x 0,5) - 1 = -60%.
    bruta = serie(("2020-01-02", 50.0, 50.0), ("2020-01-03", 10.0, 10.0), ("2020-01-06", 10.0, 10.0))
    eventos = capital(("2020-01-02", "2020-01-03", "desdobramento", 1 / 2))
    marcados = saltos_marcados(ajustada(bruta, eventos), eventos, 0.30, TOL, True)
    assert marcados["data"].tolist() == [pd.Timestamp("2020-01-03")]
    assert marcados["salto"].tolist() == pytest.approx([-0.6])
    assert marcados["motivo"].tolist() == [MOTIVO_NAO_REMOVE]


@pytest.mark.rf("RF05")
@pytest.mark.parametrize(
    ("abertura", "marcado"), [(1.25, False), (0.75, False), (1.25 + 2**-20, True), (0.75 - 2**-20, True)]
)
def test_fronteira_estritamente_acima_do_limite_em_modulo(abertura, marcado):
    # "mais de 30%" no texto: o salto igual ao limite não marca, nos dois sentidos.
    bruta = serie(("2020-01-02", 1.0, 1.0), ("2020-01-03", abertura, 1.0))
    assert saltos_marcados(bruta, SEM_EVENTO, 0.25, TOL, True).empty is not marcado


@pytest.mark.rf("RF05")
def test_salto_e_medido_contra_o_fechamento_anterior_nao_a_abertura():
    # Abertura de 10 para 14 (+40%), mas o fechamento anterior é 12: salto de +16,7%, sem alarme.
    bruta = serie(("2020-01-02", 10.0, 12.0), ("2020-01-03", 14.0, 14.0))
    assert saltos_marcados(bruta, SEM_EVENTO, 0.30, TOL, True).empty


@pytest.mark.rf("RF05")
def test_serie_com_dois_ativos_para():
    bruta = pd.concat([serie(("2020-01-02", 1.0, 1.0)), serie(("2020-01-02", 1.0, 1.0), ativo="LREN3")])
    with pytest.raises(ValueError, match="um só ativo"):
        saltos_marcados(bruta, SEM_EVENTO, 0.30, TOL, True)


@pytest.mark.rf("RF05")
def test_fator_errado_com_residuo_abaixo_do_limite_e_marcado_pela_tolerancia():
    # Crítica do resto do pacote 6, B2: o arquivo diz 1 para 4, o preço caiu 1 para 5. Na série ajustada sobra
    # 10 / (50 x 0,25) - 1 = -20%: abaixo dos 30% do limite, acima dos 3% da tolerância da razão.
    bruta = serie(("2020-01-02", 50.0, 50.0), ("2020-01-03", 10.0, 10.0), ("2020-01-06", 10.0, 10.0))
    eventos = capital(("2020-01-02", "2020-01-03", "desdobramento", 1 / 4))
    marcados = saltos_marcados(ajustada(bruta, eventos), eventos, 0.30, TOL, True)
    assert marcados["data"].tolist() == [pd.Timestamp("2020-01-03")]
    assert marcados["salto"].tolist() == pytest.approx([-0.2])
    assert marcados["motivo"].tolist() == [MOTIVO_NAO_REMOVE]


@pytest.mark.rf("RF05")
@pytest.mark.parametrize(("abertura", "marcado"), [(0.75 + 2**-20, False), (0.75, True), (1.25, True)])
def test_fronteira_da_tolerancia_no_dia_ex_e_igual_ou_acima(abertura, marcado):
    # Mesma regra de `conferir_razao` (desvio >= tolerância para). Tolerância 0,25, exata em binário: com fator 1 e
    # fechamento 1, o salto do dia ex é abertura - 1.
    bruta = serie(("2020-01-02", 1.0, 1.0), ("2020-01-03", abertura, 1.0))
    eventos = capital(("2020-01-02", "2020-01-03", "bonificacao", 1.0))
    assert saltos_marcados(bruta, eventos, 0.30, 0.25, True).empty is not marcado


@pytest.mark.rf("RF05")
def test_cisao_isenta_so_marca_acima_do_limite():
    # A cisão fura a tolerância da razão por construção (+6,57% na EQTL3); isenta, ela só marca acima de 30%.
    bruta = serie(
        ("2020-01-02", 1.0, 1.0), ("2020-01-03", 1.10, 1.0), ("2020-01-06", 1.0, 1.0), ("2020-01-07", 1.4, 1.0)
    )
    eventos = capital(("2020-01-02", "2020-01-03", "cisao", 1.0), ("2020-01-06", "2020-01-07", "cisao", 1.0))
    isenta = saltos_marcados(bruta, eventos, 0.30, TOL, True)
    assert isenta["data"].tolist() == [pd.Timestamp("2020-01-07")]
    sem_isencao = saltos_marcados(bruta, eventos, 0.30, TOL, False)
    assert sem_isencao["data"].tolist() == [pd.Timestamp("2020-01-03"), pd.Timestamp("2020-01-07")]
