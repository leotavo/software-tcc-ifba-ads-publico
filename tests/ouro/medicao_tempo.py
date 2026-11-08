"""Medição de tempo em duas partes e persistência dos acertos (pacote 8; plano §2, decisão 2 e painel 87). Fora do
produto: nada daqui é importado por `src/avaliacao`.

Uso: `python tests/ouro/medicao_tempo.py [--registrar]`. Grava `tests/ouro/medicao-tempo.txt` e
`tests/ouro/persistencia-acertos.txt`; com `--registrar`, exige código em *commit* e acrescenta uma linha a
`execucoes.tsv`.

(i) Treino da Random Forest por semente na primeira e na última janela de teste, nos três valores da grade. A primeira
(J00) treina com o painel real cortado antes de 2015. A última (J21) treinaria com dados até junho de 2025; para não
treinar com preço do teste antes da *tag* da seleção, o treino da J21 usa linhas de antes de 2015 sorteadas com
reposição até o número de linhas que a J21 teria. Esse número sai da contagem de pregões dos ZIPs, sem ler preço. O
tempo de treino da RF depende do número de linhas e de atributos, não dos valores; é aproximação declarada.

(ii) Microprova de reamostragem por blocos (B0 = 1.000, blocos de 10) sobre contagens sintéticas por data, com o número
de datas do teste: cada réplica soma blocos de contagens acumuladas e dá a AB de cada tipo de dia e *d*. O ciclo
completo conta 22 combinações de modelo e semente (1 + 10 + 10 + 1) no intervalo principal, outras 22 no bloco de 20,
11 x 22 nas retiradas e 1 no T9: 287 intervalos. A extrapolação é linear em B (100.000) e no número de intervalos. O
pico de memória é o de um intervalo em B0, medido com `tracemalloc`.

Persistência: autocorrelação, da defasagem 1 à 10, da taxa de acerto diária de cada tipo de dia, nas previsões das
validações de 2013 e 2014 (configuração escolhida de cada modelo; árvore e RF pela média das sementes por data). Não
toca 2015 em diante. O bloco de 10 continua decidindo (painel 87); o número é só publicado.
"""

import argparse
import hashlib
import math
import os
import platform
import time
import tracemalloc
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from avaliacao import manifesto
from avaliacao.atributos import colunas
from avaliacao.dados import ler_zips
from avaliacao.execucao import (
    colunas_estado,
    commit_limpo,
    montar_painel,
    registrar,
    validacoes_dos_modelos,
    versoes,
)
from avaliacao.medida import selecionar_modelos
from avaliacao.modelos import linhas_elegiveis, treinar
from avaliacao.particao import janelas_de_teste, particionar

PASTA = Path(__file__).parent
SAIDA_TEMPO = PASTA / "medicao-tempo.txt"
SAIDA_PERSISTENCIA = PASTA / "persistencia-acertos.txt"
B0 = 1_000
SEMENTES_MEDIDAS = [0, 1]
DEFASAGENS = range(1, 11)
COMBINACOES = 22 * (1 + 1 + 11) + 1  # principal, bloco de 20, 11 retiradas, T9


def _linhas_da_ultima_janela(valores: dict, inicio_j21: pd.Timestamp) -> int:
    """Linhas que o treino da J21 teria: pregões antes do início dela, menos aquecimento e os 5 purgados, por ativo.

    Conta datas nos ZIPs; nenhum preço é usado.
    """
    ativos = valores["ativos"]
    bruto = ler_zips(
        manifesto.arquivos_cotahist(valores), ativos["codigos"], ativos["mercado"], valores["dados"]["codificacao"]
    )
    por_ativo = bruto[bruto["data"] < inicio_j21].groupby("ativo").size()
    descontos = valores["atributos"]["aquecimento_pregoes"] + valores["alvo"]["horizonte_pregoes"]
    return int((por_ativo - descontos).clip(lower=0).sum()), int(
        bruto.loc[bruto["data"] >= "2015-01-01", "data"].nunique()
    )


def _tempo_rf(X: pd.DataFrame, y: pd.Series, valor: int, semente: int, valores: dict, atributos: list[str]) -> float:
    inicio = time.perf_counter()
    treinar("random_forest", X, y, valor, semente, valores, atributos)
    return time.perf_counter() - inicio


def parte_i(valores: dict, painel: pd.DataFrame) -> tuple[list[str], dict]:
    atributos = colunas(valores["atributos"])
    periodos = valores["periodos"]
    cortes = janelas_de_teste(periodos["teste_inicio"], periodos["ano_fim"], periodos["janela_meses"])
    treino, _ = particionar(painel, *cortes[0], limite_rotulo=None)
    linhas = treino[linhas_elegiveis(painel.loc[treino]).to_numpy()]
    X0, y0 = painel.loc[linhas, atributos], painel.loc[linhas, "rotulo"]
    n21, datas_teste = _linhas_da_ultima_janela(valores, cortes[-1][0])
    gerador = np.random.default_rng(0)
    sorteio = gerador.integers(0, len(X0), n21)
    # Crítica do pacote 8, A2: linhas repetidas param a árvore mais cedo e subestimam o tempo; um ruído de 1% do
    # desvio-padrão de cada coluna deixa todas as linhas distintas, sem preço de 2015 em diante.
    ruido = gerador.normal(0, 1, (n21, len(atributos))) * 0.01 * X0.std().to_numpy()
    X21 = pd.DataFrame(X0.to_numpy()[sorteio] + ruido, columns=atributos)
    y21 = y0.iloc[sorteio].reset_index(drop=True)
    texto = [
        "## (i) Treino da Random Forest por semente",
        "",
        f"Linhas no treino: J00 {len(X0)} (reais, antes de 2015); J21 {n21} (de antes de 2015, distintas por ruído).",
        "",
        "| folha mínima | semente | J00 (s) | J21 (s) |",
        "|---|---|---|---|",
    ]
    maiores, medias = [], []
    for valor in valores["grade"]["random_forest"]["min_samples_leaf"]:
        for semente in SEMENTES_MEDIDAS:
            t0 = _tempo_rf(X0, y0, valor, semente, valores, atributos)
            t21 = _tempo_rf(X21, y21, valor, semente, valores, atributos)
            maiores.append(max(t0, t21))
            medias.append((t0 + t21) / 2)
            texto.append(f"| {valor} | {semente} | {t0:.2f} | {t21:.2f} |")
    janelas, sementes = len(cortes), len(valores["sementes"]["modelos"])
    limite = max(maiores) * janelas * sementes
    estimativa = float(np.mean(medias)) * janelas * sementes
    texto += [
        "",
        f"Uma configuração, {janelas} janelas e {sementes} sementes: limite (maior x {janelas} x {sementes}) "
        f"{limite / 60:.1f} min; estimativa (média das duas x {janelas} x {sementes}) {estimativa / 60:.1f} min.",
        "",
    ]
    return texto, {"rf_limite_s": limite, "rf_estimativa_s": estimativa, "datas_teste": datas_teste, "n21": n21}


def _intervalo(contagens: np.ndarray, B: int, blocos: int, gerador: np.random.Generator) -> np.ndarray:
    """AB-alta, AB-baixa e d de B réplicas por blocos sobre contagens por data (datas x [acertos e total por tipo e
    classe]). Blocos começam em qualquer data com `blocos - 1` datas depois; o último é truncado."""
    n = len(contagens)
    acumulado = np.vstack([np.zeros((1, contagens.shape[1])), np.cumsum(contagens, axis=0)])
    k = math.ceil(n / blocos)
    tamanhos = np.full(k, blocos)
    tamanhos[-1] = n - blocos * (k - 1)
    inicios = gerador.integers(0, n - blocos + 1, size=(B, k))
    somas = (acumulado[inicios + tamanhos] - acumulado[inicios]).sum(axis=1)  # B x 8
    acertos, total = somas[:, 0::2], somas[:, 1::2]  # colunas: alta-0, alta-1, baixa-0, baixa-1
    with np.errstate(divide="ignore", invalid="ignore"):
        taxa = acertos / total
    ab_alta, ab_baixa = taxa[:, :2].mean(axis=1), taxa[:, 2:].mean(axis=1)
    return np.column_stack([ab_alta, ab_baixa, ab_baixa - ab_alta])


def parte_ii(valores: dict, datas_teste: int) -> tuple[list[str], dict]:
    gerador = np.random.default_rng(valores["intervalo"]["semente"])
    total = gerador.integers(1, 6, size=(datas_teste, 4))  # 7 ativos por data, repartidos entre tipo e classe
    contagens = np.empty((datas_teste, 8))
    contagens[:, 1::2] = total
    contagens[:, 0::2] = gerador.binomial(total, 0.53)
    blocos = valores["intervalo"]["blocos"]
    _intervalo(contagens, 50, blocos, gerador)  # aquecimento do numpy, fora da medida
    inicio = time.perf_counter()
    replicas = _intervalo(contagens, B0, blocos, gerador)
    um = time.perf_counter() - inicio
    np.quantile(replicas, [0.002, 0.998], axis=0)
    tracemalloc.start()
    _intervalo(contagens, B0, blocos, gerador)
    pico = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    B = valores["intervalo"]["B"]
    ciclo = um * (B / B0) * COMBINACOES
    texto = [
        "## (ii) Microprova de reamostragem sobre contagens",
        "",
        f"Datas do teste: {datas_teste}; blocos de {blocos}; B0 = {B0}.",
        f"Um intervalo em B0: {um * 1000:.1f} ms; pico de memória {pico / 2**20:.1f} MiB.",
        f"Ciclo completo ({COMBINACOES} intervalos) em B = {B}: {ciclo / 60:.1f} min "
        f"(pico de memória de um intervalo em B, sem dividir em lotes: {pico * B / B0 / 2**30:.2f} GiB).",
        "",
    ]
    return texto, {"ciclo_s": ciclo, "pico_b0": pico}


def persistencia(valores: dict, painel: pd.DataFrame, cabecalho: list[str]) -> tuple[list[str], float]:
    inicio = time.perf_counter()
    previsoes, _, _ = validacoes_dos_modelos(painel, valores)
    validacao_s = time.perf_counter() - inicio
    estado = colunas_estado(valores)[0]
    selecao, _ = selecionar_modelos(previsoes, valores, estado)
    texto = [
        "# Persistência dos acertos nas validações de 2013 e 2014",
        "",
        *cabecalho,
        "Autocorrelação da taxa de acerto diária de cada tipo de dia, dentro de cada validação (média das duas).",
        "Configuração escolhida de cada modelo; árvore e RF pela média das sementes por data. Duas sequências",
        "(crítica do pacote 8, A7): `encostada` = só as datas do tipo, uma depois da outra; `calendario` = todas as",
        "datas, com lacuna nas do outro tipo (cada par conta só se as duas datas são do tipo), como nos blocos.",
        "Não toca 2015 em diante. O bloco de 10 continua decidindo (painel 87); este número é só publicado.",
        "",
        "| modelo | tipo de dia | sequência | " + " | ".join(f"r{k}" for k in DEFASAGENS) + " |",
        "|---|---|---|" + "---|" * len(DEFASAGENS),
    ]
    for _, linha in selecao[selecao["escolhida"]].iterrows():
        parte = previsoes[(previsoes["modelo"] == linha["modelo"]) & (previsoes["valor"] == linha["valor"])]
        parte = parte.assign(acerto=(parte["previsao"] == parte["rotulo"]).astype(float))
        for tipo in ("alta", "baixa"):
            encostada, calendario = [], []
            for _, ano in parte.groupby("janela"):
                todas = ano.groupby("data")["acerto"].mean().sort_index()
                do_tipo = ano.groupby("data")[estado].first().sort_index() == tipo
                encostada.append([todas[do_tipo].autocorr(k) for k in DEFASAGENS])
                calendario.append([todas.where(do_tipo).autocorr(k) for k in DEFASAGENS])
            for nome, por_ano in (("encostada", encostada), ("calendario", calendario)):
                valores_r = np.nanmean(np.array(por_ano, dtype=float), axis=0)
                celulas = " | ".join(f"{r:+.3f}" for r in valores_r)
                texto.append(f"| {linha['modelo']} | {tipo} | {nome} | {celulas} |")
    return [*texto, ""], validacao_s


def main(argumentos: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--registrar", action="store_true", help="exige commit e grava uma linha em execucoes.tsv")
    lidos = parser.parse_args(argumentos)
    commit = commit_limpo() if lidos.registrar else "sem-registro"
    valores = manifesto.carregar()
    inicio = datetime.now().astimezone()
    teste_inicio = pd.Timestamp(f"{valores['periodos']['teste_inicio']}-01-01")
    painel = montar_painel(valores, ate=teste_inicio, ativos=valores["ativos"]["codigos"])

    rastro = [f"Início {inicio.isoformat(timespec='seconds')}; commit {commit}; {versoes()}.", ""]
    texto_p, validacao_s = persistencia(valores, painel, rastro)
    texto_i, numeros_i = parte_i(valores, painel)
    texto_ii, numeros_ii = parte_ii(valores, numeros_i["datas_teste"])
    fase_2 = validacao_s + 4 * numeros_i["rf_limite_s"] / 3  # 22 janelas da RF, folgadas para os outros três
    total = fase_2 + numeros_ii["ciclo_s"]
    prazo = pd.Timestamp("2026-11-15 23:59", tz=inicio.tzinfo)
    horas = (prazo - pd.Timestamp(inicio)).total_seconds() / 3600
    regra = "dispara" if total / 3600 > horas else "não dispara"
    cabecalho = [
        "# Medição de tempo (pacote 8)",
        "",
        f"Início {inicio.isoformat(timespec='seconds')}; commit {commit}; {versoes()}.",
        f"Máquina: {platform.node()}; {platform.platform()}; processadores lógicos: {os.cpu_count()}.",
        "",
    ]
    fecho = [
        "## Regra de orçamento (plano §2)",
        "",
        f"Validações dos quatro modelos (medido): {validacao_s / 60:.1f} min.",
        f"22 janelas dos quatro modelos (limite: RF x 4/3): {4 * numeros_i['rf_limite_s'] / 3 / 60:.1f} min.",
        f"Ciclo da Fase 3 em B = {valores['intervalo']['B']}: {numeros_ii['ciclo_s'] / 60:.1f} min.",
        f"Total estimado {total / 3600:.2f} h contra {horas:.0f} h até 15/11: a regra {regra} "
        "(B de desenvolvimento = 1.000 e cache só se disparar).",
        "",
    ]
    SAIDA_TEMPO.write_text("\n".join(cabecalho + texto_i + texto_ii + fecho), "utf-8", newline="\n")
    SAIDA_PERSISTENCIA.write_text("\n".join(texto_p), "utf-8", newline="\n")
    print(SAIDA_TEMPO.read_text("utf-8"))
    print(SAIDA_PERSISTENCIA.read_text("utf-8"))
    if lidos.registrar:
        registrar(
            {
                "inicio": inicio.isoformat(timespec="seconds"),
                "fim": datetime.now().astimezone().isoformat(timespec="seconds"),
                "commit": commit,
                "comando": "python tests/ouro/medicao_tempo.py --registrar",
                "cortes": "V2013,V2014,J00,J21",
                "linhas": numeros_i["n21"],
                "aquecimento_fora": "",
                "eventos_sha256": "",
                "proventos_sha256": "",
                "saida": SAIDA_TEMPO.relative_to(manifesto.RAIZ).as_posix(),
                "saida_sha256": hashlib.sha256(SAIDA_TEMPO.read_bytes()).hexdigest(),
                "versoes": versoes(),
                "maquina": f"{platform.node()}; {platform.platform()}; {platform.processor()}",
            }
        )


if __name__ == "__main__":
    main()
