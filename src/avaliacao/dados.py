"""Leitura dos registros de cotação do COTAHIST (B3) e conferência T0 dos dados."""

import io
import zipfile
from collections.abc import Iterable
from pathlib import Path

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
_ISIN = slice(230, 242)  # CODISI
_DISMES = slice(242, 245)  # número de sequência do papel no estado de direito vigente (layout, p. 6)

COLUNAS = ["ativo", "data", *_PRECOS]
COLUNAS_DIREITO = ["isin", "dismes"]  # só com `direito=True`: entrada da conciliação de eventos (pacote 6a)


def ler_cotahist(linhas: Iterable[str], ativos: Iterable[str], mercado: str, direito: bool = False) -> pd.DataFrame:
    """Registros de cotação (tipo 01) dos ativos pedidos, no mercado pedido, na ordem do arquivo.

    Os preços vêm com duas casas implícitas e são divididos pelo fator de cotação. O mercado vem do manifesto
    (`[ativos] mercado`), sem valor padrão aqui. Com `direito=True`, vêm também o ISIN e o DISMES, que muda a
    cada provento ou evento de capital; o DISMES fica como inteiro.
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
        if direito:
            registro["isin"] = linha[_ISIN]
            registro["dismes"] = int(linha[_DISMES])
        registros.append(registro)
    painel = pd.DataFrame(registros, columns=COLUNAS + (COLUNAS_DIREITO if direito else []))
    painel["data"] = pd.to_datetime(painel["data"], format="%Y%m%d")
    return painel


def ler_zips(
    caminhos: Iterable[Path], ativos: Iterable[str], mercado: str, codificacao: str, direito: bool = False
) -> pd.DataFrame:
    """Lê o único arquivo de texto de cada ZIP anual e devolve os registros em ordem de ativo e data.

    Mercado e codificação vêm do manifesto (`[ativos] mercado`, `[dados] codificacao`), sem valor padrão aqui.

    Os arquivos reais de 2021, 2022 e 2025 não vêm em ordem de data (lido em 03/11/2026); a ordenação é
    estável e não descarta nada, de modo que chave repetida continua visível ao T0.
    ZIP com mais de um arquivo para a execução: o layout da B3 prevê um arquivo por ano.
    """
    ativos = list(ativos)
    partes = []
    for caminho in caminhos:
        with zipfile.ZipFile(caminho) as pacote:
            nomes = pacote.namelist()
            if len(nomes) != 1:
                raise ValueError(f"{caminho} tem {len(nomes)} arquivos; esperado 1")
            with pacote.open(nomes[0]) as bruto:
                partes.append(ler_cotahist(io.TextIOWrapper(bruto, encoding=codificacao), ativos, mercado, direito))
    return pd.concat(partes).sort_values(["ativo", "data"], kind="stable", ignore_index=True)


def conferir_series(painel: pd.DataFrame, colunas: Iterable[str]) -> None:
    """Para a execução se, em algum ativo, as datas não são estritamente crescentes ou as `colunas` têm valor ausente.

    É a conferência que alvo, atributos e estado fazem na entrada, para não depender de quem os chama ter rodado o T0.
    """
    for ativo, datas in painel.groupby("ativo", sort=False)["data"]:
        if not datas.is_monotonic_increasing or datas.duplicated().any():
            raise ValueError(f"datas não estritamente crescentes em {ativo}")
    ausentes = [coluna for coluna in colunas if painel[coluna].isna().any()]
    if ausentes:
        raise ValueError(f"valor ausente em {ausentes}")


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
        raise ValueError("preço não positivo ou ausente")
    calendario = pd.Index(painel["data"].unique())
    return {ativo: int((calendario >= datas.min()).sum()) - len(datas) for ativo, datas in por_ativo}
