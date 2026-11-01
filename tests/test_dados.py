"""T0: leitura do COTAHIST e conferência dos dados (chave única, datas crescentes, preço positivo).

As linhas de teste são montadas campo a campo pelas posições do layout da B3 (revisão de 05/10/2020, pp. 4-6),
sem usar o leitor: é o oráculo independente do código.
"""

import pandas as pd
import pytest

from avaliacao.dados import conferir, ler_cotahist

# (posição inicial, posição final), contadas a partir de 1, como no layout.
CAMPOS = {
    "TIPREG": (1, 2),
    "DATPRE": (3, 10),
    "CODBDI": (11, 12),
    "CODNEG": (13, 24),
    "TPMERC": (25, 27),
    "PREABE": (57, 69),
    "PREMAX": (70, 82),
    "PREMIN": (83, 95),
    "PREULT": (109, 121),
    "FATCOT": (211, 217),
}


def linha(data, codigo, fechamento, abertura=None, tipreg="01", mercado="010", fatcot=1):
    """Monta um registro de 245 posições; preços em reais, gravados com duas casas implícitas."""
    abertura = fechamento if abertura is None else abertura
    valores = {
        "TIPREG": tipreg,
        "DATPRE": data.replace("-", ""),
        "CODBDI": "02",
        "CODNEG": codigo,
        "TPMERC": mercado,
        "FATCOT": str(fatcot).zfill(7),
    }
    for campo, preco in [
        ("PREABE", abertura),
        ("PREMAX", max(abertura, fechamento)),
        ("PREMIN", min(abertura, fechamento)),
        ("PREULT", fechamento),
    ]:
        valores[campo] = str(round(preco * 100)).zfill(13)
    registro = [" "] * 245
    for campo, (ini, fim) in CAMPOS.items():
        texto = valores[campo].ljust(fim - ini + 1)
        registro[ini - 1 : fim] = texto
    return "".join(registro)


def test_le_so_os_ativos_e_o_mercado_pedidos():
    linhas = [
        "00COTAHIST.2015BOVESPA 20160104".ljust(245),
        linha("2015-01-02", "LREN3", 74.95, abertura=75.10),
        linha("2015-01-02", "LREN3F", 74.90),  # fracionário: outro código
        linha("2015-01-02", "PETR4", 9.36),  # fora da lista
        linha("2015-01-02", "LREN3", 1.00, mercado="070"),  # opção: outro mercado
        "99COTAHIST.2015BOVESPA 20160104".ljust(245),
    ]
    painel = ler_cotahist(linhas, ativos=["LREN3"])
    assert len(painel) == 1
    registro = painel.iloc[0]
    assert registro["ativo"] == "LREN3"
    assert registro["data"] == pd.Timestamp("2015-01-02")
    assert registro["fechamento"] == pytest.approx(74.95)
    assert registro["abertura"] == pytest.approx(75.10)


def test_fator_de_cotacao_divide_o_preco():
    painel = ler_cotahist([linha("2010-01-04", "ITSA4", 12000.0, fatcot=1000)], ativos=["ITSA4"])
    assert painel.iloc[0]["fechamento"] == pytest.approx(12.0)


def _painel(registros):
    return ler_cotahist([linha(d, a, p) for d, a, p in registros], ativos=["LREN3", "EQTL3"])


def test_chave_repetida_para_a_execucao():
    painel = _painel([("2015-01-02", "LREN3", 10.0), ("2015-01-02", "LREN3", 10.1)])
    with pytest.raises(ValueError, match="repetida"):
        conferir(painel)


def test_datas_fora_de_ordem_param_a_execucao():
    painel = _painel([("2015-01-05", "LREN3", 10.0), ("2015-01-02", "LREN3", 10.1)])
    with pytest.raises(ValueError, match="crescentes"):
        conferir(painel)


def test_preco_nao_positivo_para_a_execucao():
    painel = _painel([("2015-01-02", "LREN3", 10.0), ("2015-01-05", "LREN3", 0.0)])
    with pytest.raises(ValueError, match="positivo"):
        conferir(painel)


def test_ausencia_e_contada_e_nao_preenchida():
    painel = _painel(
        [
            ("2015-01-02", "LREN3", 10.0),
            ("2015-01-02", "EQTL3", 20.0),
            ("2015-01-05", "EQTL3", 20.5),  # LREN3 sem registro neste pregão
            ("2015-01-06", "LREN3", 10.2),
            ("2015-01-06", "EQTL3", 20.4),
        ]
    )
    ausencias = conferir(painel)
    assert ausencias == {"EQTL3": 0, "LREN3": 1}
    assert len(painel) == 5  # nenhum registro inventado
