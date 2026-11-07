"""Execução da fatia R1: painel da LREN3 ajustada, previsões no esquema do RF11 e registro em `execucoes.tsv` (G2).

A primeira rodada é o ensaio nas validações de 2013 e 2014. A série é cortada antes de 2015 antes do ajuste por
eventos, do rótulo, dos atributos e do estado: nenhum número do ensaio é calculado com preço do período de teste.
"""

import argparse
import csv
import hashlib
import platform
import subprocess
from datetime import datetime
from importlib import metadata
from pathlib import Path

import pandas as pd

from avaliacao import manifesto
from avaliacao.alvo import fim_do_rotulo, rotular
from avaliacao.atributos import calcular, colunas
from avaliacao.dados import conferir, ler_zips
from avaliacao.estado import estado_do_dia
from avaliacao.eventos import ajustar, fatores, ler_capital, ler_proventos, pendentes
from avaliacao.modelos import linhas_elegiveis, prever, treinar_janela
from avaliacao.particao import origens_de_validacao, particionar

ATIVO = "LREN3"  # fatia R1; os outros ativos entram na Fase 2
MODELO = "logistica"
SAIDAS = manifesto.RAIZ / "saidas"
REGISTRO = manifesto.RAIZ / "execucoes.tsv"
COLUNAS_REGISTRO = [
    "inicio",
    "fim",
    "commit",
    "comando",
    "cortes",
    "linhas",
    "aquecimento_fora",
    "eventos_sha256",
    "proventos_sha256",
    "saida",
    "saida_sha256",
    "versoes",
    "maquina",
]


def colunas_estado(valores: dict) -> list[str]:
    """Um estado por regra: a média do manifesto e as duas alternativas, nesta ordem."""
    estado = valores["estado"]
    return [f"estado_{n}" for n in [estado["media_pregoes"], *estado["alternativas"]]]


def referencias_do_ajuste(valores: dict) -> dict[str, str]:
    """SHA-256 dos dois arquivos que definem o ajuste (P1): eventos de capital e proventos."""
    return {
        "eventos_sha256": manifesto.sha256(manifesto.RAIZ / valores["eventos"]["capital"]),
        "proventos_sha256": manifesto.sha256(manifesto.pasta_dados(valores) / valores["dados"]["proventos"]),
    }


def montar_painel(valores: dict, ate: pd.Timestamp | None = None) -> pd.DataFrame:
    """Painel da LREN3: preços ajustados, fim do rótulo, rótulo, atributos e os três estados do BOVA11.

    Para a execução se os dados diferem do manifesto, se o T0 falha ou se algum evento de capital ainda não foi
    conferido (RF03). Com `ate`, as duas séries são cortadas antes dessa data, antes do ajuste: os eventos e proventos
    de `ate` em diante não entram, e nenhum cálculo usa preço desse período. O BOVA11 entra sem ajuste: não tem evento
    de capital no período (regressão, saída de 28/09).
    """
    manifesto.conferir_dados(valores)
    ativos = valores["ativos"]
    referencia = ativos["referencia_estado"]
    bruto = ler_zips(
        manifesto.arquivos_cotahist(valores), [ATIVO, referencia], ativos["mercado"], valores["dados"]["codificacao"]
    )
    conferir(bruto)
    if ate is not None:
        bruto = bruto[bruto["data"] < ate].reset_index(drop=True)
    capital = ler_capital(manifesto.RAIZ / valores["eventos"]["capital"], ATIVO)
    if not pendentes(capital).empty:
        raise RuntimeError(f"eventos de capital não conferidos: {pendentes(capital)['data_com'].dt.date.tolist()}")
    proventos = ler_proventos(manifesto.pasta_dados(valores) / valores["dados"]["proventos"], ATIVO)
    serie = bruto[bruto["ativo"] == ATIVO].reset_index(drop=True)
    painel = ajustar(serie, fatores(serie, proventos, capital))
    ref = bruto[bruto["ativo"] == referencia].reset_index(drop=True)

    alvo = valores["alvo"]
    painel["fim_rotulo"] = fim_do_rotulo(painel, alvo["horizonte_pregoes"])
    painel["rotulo"] = rotular(painel, alvo["horizonte_pregoes"], alvo["alta_minima"], alvo["tolerancia"])
    painel = painel.join(calcular(painel, valores["atributos"]))
    for nome in colunas_estado(valores):
        painel[nome] = painel["data"].map(estado_do_dia(ref, int(nome.split("_")[1])))
    return painel


def prever_corte(
    painel: pd.DataFrame,
    corte: tuple[pd.Timestamp, pd.Timestamp],
    limite: pd.Timestamp | None,
    janela: str,
    C: float,
    valores: dict,
    referencias: dict[str, str],
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Previsões de um corte no esquema do RF11 e as linhas de aquecimento que ficaram fora, no treino e na avaliação.

    A partição corta por data e purga; `linhas_elegiveis` decide o que entra, no treino (dentro de `treinar_janela`)
    e na avaliação (aqui).
    """
    atributos = colunas(valores["atributos"])
    treino, avaliacao = particionar(painel, *corte, limite_rotulo=limite)
    modelo, _ = treinar_janela(painel, treino, corte[0], C, valores, atributos)
    aquecimento = painel["aquecimento"].astype(bool)
    fora = {"treino": int(aquecimento.loc[treino].sum()), "avaliacao": int(aquecimento.loc[avaliacao].sum())}
    avaliacao = avaliacao[linhas_elegiveis(painel.loc[avaliacao]).to_numpy()]
    escore, previsao = prever(modelo, painel.loc[avaliacao, atributos], valores["treino"]["limiar_decisao"])
    linhas = painel.loc[avaliacao]
    previsoes = pd.DataFrame(
        {
            "data": linhas["data"].dt.strftime("%Y-%m-%d"),
            "fim_rotulo": linhas["fim_rotulo"].dt.strftime("%Y-%m-%d"),
            **referencias,
            "ativo": linhas["ativo"],
            "janela": janela,
            "modelo": MODELO,
            "C": C,
            "rotulo": linhas["rotulo"].astype(int),
            **{nome: linhas[nome] for nome in colunas_estado(valores)},
            "escore": escore,
            "previsao": previsao,
        }
    ).reset_index(drop=True)
    return previsoes, fora


def ensaio_validacao(valores: dict) -> tuple[pd.DataFrame, dict[str, dict[str, int]]]:
    """Previsões das três tentativas da logística nas validações de 2013 e 2014, sem preço de 2015 em diante.

    Devolve também, por validação, as linhas de aquecimento que ficaram fora do treino e da avaliação (RF12).
    """
    teste_inicio = pd.Timestamp(f"{valores['periodos']['teste_inicio']}-01-01")
    painel = montar_painel(valores, ate=teste_inicio)
    referencias = referencias_do_ajuste(valores)
    partes, aquecimento = [], {}
    for C in valores["grade"]["logistica"]["C"]:
        for corte in origens_de_validacao(valores["periodos"]["validacao"]):
            janela = f"V{corte[0].year}"
            previsoes, aquecimento[janela] = prever_corte(painel, corte, teste_inicio, janela, C, valores, referencias)
            partes.append(previsoes)
    return pd.concat(partes, ignore_index=True), aquecimento


def commit_limpo(raiz: Path = manifesto.RAIZ) -> str:
    """Hash curto do commit em uso; para a execução se há mudança fora de commit (G2).

    Conta arquivos alterados e novos fora do `.gitignore`, menos o próprio `execucoes.tsv`, que cada execução altera.
    Uma execução registrada tem de apontar para um código que existe no histórico.
    """

    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(raiz), *args], capture_output=True, text=True, check=True).stdout

    mudancas = [linha for linha in git("status", "--porcelain").splitlines() if linha[3:] != REGISTRO.name]
    if mudancas:
        raise RuntimeError(f"código fora de commit; faça o commit antes de rodar: {mudancas}")
    return git("rev-parse", "--short", "HEAD").strip()


def versoes() -> str:
    pacotes = ["numpy", "pandas", "scikit-learn"]
    return ";".join([f"python={platform.python_version()}", *(f"{p}={metadata.version(p)}" for p in pacotes)])


def registrar(linha: dict, caminho: Path = REGISTRO) -> None:
    """Acrescenta uma linha a `execucoes.tsv`; cria o arquivo com cabeçalho se não existe. Nada é apagado (G2)."""
    novo = not caminho.exists()
    with caminho.open("a", newline="", encoding="utf-8") as arquivo:
        escritor = csv.DictWriter(arquivo, COLUNAS_REGISTRO, delimiter="\t", lineterminator="\n")
        if novo:
            escritor.writeheader()
        escritor.writerow(linha)


def main(argumentos: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Execução da fatia R1 (LREN3 x logística).")
    parser.add_argument("--ensaio", action="store_true", required=True, help="validações de 2013 e 2014 (pacote 4)")
    parser.parse_args(argumentos)
    commit = commit_limpo()
    valores = manifesto.carregar()
    inicio = datetime.now().astimezone()
    previsoes, aquecimento = ensaio_validacao(valores)
    SAIDAS.mkdir(exist_ok=True)
    saida = SAIDAS / f"previsoes-ensaio-2013-2014-{inicio:%Y%m%dT%H%M%S}-{commit}.csv"
    previsoes.to_csv(saida, index=False, lineterminator="\n")
    registrar(
        {
            "inicio": inicio.isoformat(timespec="seconds"),
            "fim": datetime.now().astimezone().isoformat(timespec="seconds"),
            "commit": commit,
            "comando": "python -m avaliacao.execucao --ensaio",
            "cortes": ",".join(aquecimento),
            "linhas": len(previsoes),
            "aquecimento_fora": ";".join(f"{j}={n['treino']}/{n['avaliacao']}" for j, n in aquecimento.items()),
            "eventos_sha256": previsoes["eventos_sha256"].iloc[0],
            "proventos_sha256": previsoes["proventos_sha256"].iloc[0],
            "saida": saida.relative_to(manifesto.RAIZ).as_posix(),
            "saida_sha256": hashlib.sha256(saida.read_bytes()).hexdigest(),
            "versoes": versoes(),
            "maquina": f"{platform.node()}; {platform.platform()}; {platform.processor()}",
        }
    )
    print(f"{len(previsoes)} previsões em {saida.name}")


if __name__ == "__main__":
    main()
