"""Leitura dos registros de cotação do COTAHIST (B3) e conferência T0 dos dados."""

from collections.abc import Iterable

import pandas as pd

# Posições do layout da B3 (revisão de 05/10/2020, pp. 4-6), convertidas em fatias de Python.
_TIPREG = slice(0, 2)
_DATA = slice(2, 10)
_CODIGO = slice(12, 24)
_MERCADO = slice(24, 27)
_PRECOS = {
    "abertura": slice(56, 69),
    "maxima": slice(69, 82),
    "minima": slice(82, 95),
    "fechamento": slice(108, 121),
}
_FATCOT = slice(210, 217)

COLUNAS = ["ativo", "data", *_PRECOS]


def ler_cotahist(linhas: Iterable[str], ativos: Iterable[str], mercado: str = "010") -> pd.DataFrame:
    """Registros de cotação (tipo 01) dos ativos pedidos, no mercado pedido, na ordem do arquivo.

    Os preços vêm com duas casas implícitas e são divididos pelo fator de cotação.
    """
    procurados = set(ativos)
    registros = []
    for linha in linhas:
        if linha[_TIPREG] != "01" or linha[_MERCADO] != mercado:
            continue
        codigo = linha[_CODIGO].strip()
        if codigo not in procurados:
            continue
        fator = int(linha[_FATCOT])
        registro = {"ativo": codigo, "data": linha[_DATA]}
        for nome, campo in _PRECOS.items():
            registro[nome] = int(linha[campo]) / 100 / fator
        registros.append(registro)
    painel = pd.DataFrame(registros, columns=COLUNAS)
    painel["data"] = pd.to_datetime(painel["data"], format="%Y%m%d")
    return painel


def conferir(painel: pd.DataFrame) -> dict[str, int]:
    """T0: para a execução se os dados violam a chave, a ordem ou o sinal; devolve as ausências por ativo.

    Ausência continua ausência: nenhum pregão é preenchido. Para cada ativo, conta os pregões do calendário
    (datas em que algum ativo lido negociou), desde a primeira data do ativo, em que ele não tem registro.
    """
    if painel.duplicated(["ativo", "data"]).any():
        raise ValueError("chave (ativo, data) repetida")
    por_ativo = painel.groupby("ativo", sort=True)["data"]
    for ativo, datas in por_ativo:
        if not datas.is_monotonic_increasing:
            raise ValueError(f"datas não crescentes em {ativo}")
    if not (painel[list(_PRECOS)] > 0).all().all():
        raise ValueError("preço não positivo")
    calendario = pd.Index(painel["data"].unique())
    return {ativo: int((calendario >= datas.min()).sum()) - len(datas) for ativo, datas in por_ativo}
