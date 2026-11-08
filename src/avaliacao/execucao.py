"""Peças da execução (comando: `python -m avaliacao`): painel ajustado, previsões no esquema do RF11 e registro em
`execucoes.tsv` (G2).

O painel é o da LREN3 na fatia R1 e o conjunto dos sete ativos na Fase 2 (pacote 7). A primeira rodada é o ensaio nas
validações de 2013 e 2014. A série é cortada antes de 2015 antes do ajuste por
eventos, do rótulo, dos atributos e do estado: nenhum número do ensaio é calculado com preço do período de teste.
"""

import csv
import hashlib
import platform
import re
import subprocess
from importlib import metadata
from pathlib import Path

import numpy as np
import pandas as pd

from avaliacao import manifesto
from avaliacao.alvo import fim_do_rotulo, rotular
from avaliacao.atributos import calcular, colunas
from avaliacao.dados import conferir, ler_zips
from avaliacao.estado import estado_do_dia
from avaliacao.eventos import (
    COLUNAS_AJUSTADAS,
    ajustar,
    conferir_regras,
    fatores,
    ler_capital,
    ler_proventos,
    pendentes,
    saltos_marcados,
)
from avaliacao.medida import ab_das_validacoes, escolher
from avaliacao.modelos import linhas_elegiveis, parametro_da_grade, prever, sementes_do_corte, treinar_janela
from avaliacao.particao import janelas_de_teste, origens_de_validacao, particionar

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


def _serie_ajustada(bruto: pd.DataFrame, ativo: str, valores: dict) -> pd.DataFrame:
    """Série de um ativo ajustada por proventos e eventos de capital; a referência do estado entra bruta.

    Para a execução se algum evento de capital do ativo ainda não foi conferido (RF03). O BOVA11 não tem evento de
    capital no período (regressão, saída de 28/09) e não é ação de emissora: não tem linha em `eventos.csv` nem na
    coleta de proventos. Se passar a ter, a execução para, em vez de ignorar o que chegou.
    """
    caminho_capital = manifesto.RAIZ / valores["eventos"]["capital"]
    caminho_proventos = manifesto.pasta_dados(valores) / valores["dados"]["proventos"]
    capital = ler_capital(caminho_capital, ativo, valores["eventos"]["cisao"])
    serie = bruto[bruto["ativo"] == ativo].reset_index(drop=True)
    if ativo == valores["ativos"]["referencia_estado"]:
        coleta = pd.read_csv(caminho_proventos, dtype=str, usecols=["ticker"])
        if not capital.empty or (coleta["ticker"] == ativo).any():
            raise RuntimeError(f"{ativo} entra sem ajuste, mas tem evento ou provento nos arquivos de ajuste")
        return serie[COLUNAS_AJUSTADAS]
    if not pendentes(capital).empty:
        datas = pendentes(capital)["data_com"].dt.date.tolist()
        raise RuntimeError(f"eventos de capital não conferidos em {ativo}: {datas}")
    proventos = ler_proventos(caminho_proventos, ativo, valores["eventos"])
    return ajustar(serie, fatores(serie, proventos, capital))


def montar_painel(valores: dict, ate: pd.Timestamp | None = None, ativos: list[str] | None = None) -> pd.DataFrame:
    """Painel dos `ativos` (a LREN3, se nenhum): preços ajustados, fim do rótulo, rótulo, atributos e os três estados.

    Com os sete códigos de `[ativos] codigos`, é o painel conjunto da Fase 2 (pacote 7): as séries ficam empilhadas na
    ordem pedida, e rótulo, atributos e aquecimento são calculados na série de cada ativo, contando os pregões dele (a
    ABEV3 começa em 11/11/2013). O estado do dia vem do BOVA11 bruto, por data, para todos os ativos.

    Para a execução se os dados diferem do manifesto, se o T0 falha ou se algum evento de capital ainda não foi
    conferido (RF03). Com `ate`, as séries são cortadas antes dessa data, antes do ajuste: os eventos e proventos
    de `ate` em diante não entram, e nenhum cálculo usa preço desse período.
    """
    codigos = list(ativos) if ativos is not None else [ATIVO]
    if not codigos or len(set(codigos)) != len(codigos) or not set(codigos) <= set(valores["ativos"]["codigos"]):
        raise ValueError(f"ativos vazios, repetidos ou fora do manifesto: {codigos}")
    manifesto.conferir_dados(valores)
    referencia = valores["ativos"]["referencia_estado"]
    bruto = ler_zips(
        manifesto.arquivos_cotahist(valores),
        list(dict.fromkeys([*codigos, referencia])),
        valores["ativos"]["mercado"],
        valores["dados"]["codificacao"],
    )
    conferir(bruto)
    if ate is not None:
        bruto = bruto[bruto["data"] < ate].reset_index(drop=True)
    conferir_regras(
        manifesto.pasta_dados(valores) / valores["dados"]["proventos"],
        manifesto.RAIZ / valores["eventos"]["capital"],
        valores["eventos"],
    )
    painel = pd.concat([_serie_ajustada(bruto, ativo, valores) for ativo in codigos], ignore_index=True)
    ref = bruto[bruto["ativo"] == referencia].reset_index(drop=True)

    alvo = valores["alvo"]
    painel["fim_rotulo"] = fim_do_rotulo(painel, alvo["horizonte_pregoes"])
    painel["rotulo"] = rotular(painel, alvo["horizonte_pregoes"], alvo["alta_minima"], alvo["tolerancia"])
    painel = painel.join(calcular(painel, valores["atributos"]))
    for nome in colunas_estado(valores):
        painel[nome] = painel["data"].map(estado_do_dia(ref, int(nome.split("_")[1])))
    return painel


def marcar_saltos(painel: pd.DataFrame, valores: dict) -> pd.DataFrame:
    """Alarme de saltos (RF05) na série ajustada do ativo do painel e no BOVA11, que define o estado do dia.

    Regras em `eventos.saltos_marcados`, com `limite_salto_alarme`, `tolerancia_razao` e `cisao_isenta_razao` do
    manifesto. O BOVA11 entra bruto e sem evento de capital, como em `montar_painel`. Só alarme: a lista vai para
    `saltos-marcados.csv` da execução e a contagem, para o relatório; o dia marcado é conferido à mão.
    """
    if set(painel["ativo"]) != {ATIVO}:  # crítica do pacote 7, A5: o painel conjunto empilharia séries de ativos
        raise ValueError(
            f"marcar_saltos só aceita o painel da {ATIVO} até a Fase 2 ligar o comando; "
            f"veio {sorted(set(painel['ativo']))}"
        )
    ev = valores["eventos"]
    ativos = valores["ativos"]
    referencia = ativos["referencia_estado"]
    bova = ler_zips(
        manifesto.arquivos_cotahist(valores), [referencia], ativos["mercado"], valores["dados"]["codificacao"]
    )
    bova = bova[bova["data"] <= painel["data"].max()].reset_index(drop=True)
    sem_capital = pd.DataFrame({"data_ex": pd.to_datetime([]), "tipo": pd.Series([], dtype=str)})
    capital = ler_capital(manifesto.RAIZ / ev["capital"], ATIVO, ev["cisao"])
    regras = (ev["limite_salto_alarme"], ev["tolerancia_razao"], ev["cisao_isenta_razao"])
    partes = [
        saltos_marcados(painel[COLUNAS_AJUSTADAS].reset_index(drop=True), capital, *regras),
        saltos_marcados(bova[COLUNAS_AJUSTADAS], sem_capital, *regras),
    ]
    return pd.concat(partes, ignore_index=True)


def limite_do_corte(janela: str, corte: tuple[pd.Timestamp, pd.Timestamp], valores: dict) -> pd.Timestamp | None:
    """Limite de fim de rótulo do corte, tirado do próprio corte e do manifesto (pacote 7, Codex §12; crítica, A1).

    Corte que termina antes de `[periodos] teste_inicio` é validação e recebe esse limite, para a seleção não ler preço
    do teste; corte que começa nele ou depois é janela de teste e não tem limite. O nome tem de bater com o corte:
    `V{ano}` só num corte de 1º de janeiro a 31 de dezembro de um ano de `[periodos] validacao`; `J{nn}` só num corte do
    teste. Corte que atravessa o início do teste, ou nome que não bate, para a execução: quem chama não escolhe o
    limite.
    """
    teste_inicio = pd.Timestamp(f"{valores['periodos']['teste_inicio']}-01-01")
    inicio, fim = corte
    if fim < teste_inicio:
        validacao = re.fullmatch(r"V(\d{4})", janela)
        anos = valores["periodos"]["validacao"]
        ano = int(validacao[1]) if validacao else None
        if ano not in anos or [(inicio, fim)] != origens_de_validacao([ano]):
            raise ValueError(f"corte de validação {inicio.date()}–{fim.date()} com nome {janela!r}")
        return teste_inicio
    if inicio >= teste_inicio:
        if not re.fullmatch(r"J\d{2}", janela):
            raise ValueError(f"corte de teste {inicio.date()}–{fim.date()} com nome {janela!r}")
        return None
    raise ValueError(f"corte {inicio.date()}–{fim.date()} atravessa o início do teste ({teste_inicio.date()})")


def prever_corte_modelo(
    painel: pd.DataFrame,
    corte: tuple[pd.Timestamp, pd.Timestamp],
    janela: str,
    modelo: str,
    valor,
    valores: dict,
    referencias: dict[str, str],
    contagem: list[dict] | None = None,
    indice_janela: int | None = None,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Previsões de um corte para um modelo e um valor da grade, uma por semente, no esquema do RF11.

    A partição corta por data e purga, com o limite de rótulo que `limite_do_corte` tira do corte e do manifesto;
    `linhas_elegiveis` decide o que entra, no treino (dentro de `treinar_janela`) e na avaliação (aqui). Árvore e RF
    treinam uma vez por semente (`sementes_do_corte`, com `indice_janela` nas janelas de teste) e cada linha avaliada
    sai uma vez por semente, com a coluna `semente`; nos outros dois, `semente` fica vazia (RF11, RF14). As linhas que
    entram no *fit* e na avaliação não dependem da semente. Com `contagem`, acrescenta a ela uma linha por ativo do
    painel: linhas no *fit*, linhas avaliadas e aquecimento fora (RF12; crítica do pacote 7, A3).
    """
    atributos = colunas(valores["atributos"])
    treino, avaliacao = particionar(painel, *corte, limite_rotulo=limite_do_corte(janela, corte, valores))
    aquecimento = painel["aquecimento"].astype(bool)
    fora = {"treino": int(aquecimento.loc[treino].sum()), "avaliacao": int(aquecimento.loc[avaliacao].sum())}
    elegiveis = avaliacao[linhas_elegiveis(painel.loc[avaliacao]).to_numpy()]
    linhas = painel.loc[elegiveis]
    base = {
        "data": linhas["data"].dt.strftime("%Y-%m-%d"),
        "fim_rotulo": linhas["fim_rotulo"].dt.strftime("%Y-%m-%d"),
        **referencias,
        "ativo": linhas["ativo"],
        "janela": janela,
        "modelo": modelo,
        "parametro": parametro_da_grade(valores["grade"][modelo]),
        "valor": pd.Series([valor] * len(linhas), index=linhas.index, dtype=object),  # 3 não vira 3.0 ao juntar
    }
    partes = []
    for semente in sementes_do_corte(modelo, valores, indice_janela):
        estimador, no_fit = treinar_janela(
            painel, treino, corte[0], valor, valores, atributos, modelo=modelo, semente=semente
        )
        escore, previsao = prever(estimador, linhas[atributos], valores["treino"]["limiar_decisao"])
        partes.append(
            pd.DataFrame(
                {
                    **base,
                    "semente": pd.array([semente] * len(linhas), dtype="Int64"),
                    "rotulo": linhas["rotulo"].astype(int),
                    **{nome: linhas[nome] for nome in colunas_estado(valores)},
                    "escore": escore,
                    "previsao": previsao,
                }
            )
        )
    if contagem is not None:
        ativo = painel["ativo"]
        for codigo in ativo.unique():
            contagem.append(
                {
                    "janela": janela,
                    "modelo": modelo,
                    "valor": valor,
                    "ativo": codigo,
                    "fit": int((ativo.loc[no_fit] == codigo).sum()),
                    "avaliadas": int((ativo.loc[elegiveis] == codigo).sum()),
                    "aquecimento_treino": int((aquecimento.loc[treino] & (ativo.loc[treino] == codigo)).sum()),
                    "aquecimento_avaliacao": int((aquecimento.loc[avaliacao] & (ativo.loc[avaliacao] == codigo)).sum()),
                }
            )
    return pd.concat(partes, ignore_index=True), fora


def prever_corte(
    painel: pd.DataFrame,
    corte: tuple[pd.Timestamp, pd.Timestamp],
    janela: str,
    C: float,
    valores: dict,
    referencias: dict[str, str],
    contagem: list[dict] | None = None,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Previsões da logística num corte, no esquema da fatia R1: a coluna `C` no lugar de `parametro`, `valor` e
    `semente`. A Fase 1 grava este esquema; a *tag* do manifesto guarda o SHA-256 da seleção feita com ele.
    """
    parcial = [] if contagem is not None else None
    previsoes, fora = prever_corte_modelo(painel, corte, janela, MODELO, C, valores, referencias, parcial)
    if contagem is not None:
        for linha in parcial:
            contagem.append(
                {"janela": linha["janela"], "C": linha["valor"]}
                | {k: v for k, v in linha.items() if k not in ("janela", "modelo", "valor")}
            )
    previsoes = previsoes.drop(columns=["parametro", "semente"]).rename(columns={"valor": "C"})
    return previsoes.astype({"C": float}), fora


def validacoes(painel: pd.DataFrame, valores: dict) -> tuple[pd.DataFrame, dict[str, dict[str, int]], pd.DataFrame]:
    """Previsões das três tentativas da logística nas validações de 2013 e 2014 de um painel.

    Devolve também, por validação, as linhas de aquecimento que ficaram fora do treino e da avaliação (RF12), e a
    contagem por ativo, validação e tentativa (`prever_corte`): é a prova, na execução, de que a ABEV3 fica fora da
    validação de 2013 e do *fit* da de 2014 (crítica do pacote 7, A3).
    """
    referencias = referencias_do_ajuste(valores)
    partes, aquecimento, contagem = [], {}, []
    for C in valores["grade"]["logistica"]["C"]:
        for corte in origens_de_validacao(valores["periodos"]["validacao"]):
            janela = f"V{corte[0].year}"
            previsoes, aquecimento[janela] = prever_corte(painel, corte, janela, C, valores, referencias, contagem)
            partes.append(previsoes)
    return pd.concat(partes, ignore_index=True), aquecimento, pd.DataFrame(contagem)


def ensaio_validacao(
    valores: dict, ativos: list[str] | None = None
) -> tuple[pd.DataFrame, dict[str, dict[str, int]], pd.DataFrame]:
    """Validações de 2013 e 2014 sem preço de 2015 em diante: o painel é cortado antes do ajuste.

    Sem `ativos`, é o ensaio da fatia R1 (LREN3). Com os sete códigos do manifesto, é o painel conjunto da Fase 2
    (pacote 7): um modelo por tentativa, treinado com todos os ativos juntos. A ABEV3 fica fora da validação de 2013
    e do treino da de 2014 sem regra própria: seus 32 pregões de 2013 são todos de aquecimento (R-9).
    """
    teste_inicio = pd.Timestamp(f"{valores['periodos']['teste_inicio']}-01-01")
    return validacoes(montar_painel(valores, ate=teste_inicio, ativos=ativos), valores)


def previsoes_de_teste(
    painel: pd.DataFrame, C: float, valores: dict, referencias: dict[str, str]
) -> tuple[pd.DataFrame, dict[str, dict[str, int]]]:
    """Previsões da logística nas 22 janelas de teste, com o C escolhido nas validações (`J00` a `J21`).

    Cada janela treina de novo, com todo o passado purgado (treino crescente), e a mesma configuração.
    """
    periodos = valores["periodos"]
    cortes = janelas_de_teste(periodos["teste_inicio"], periodos["ano_fim"], periodos["janela_meses"])
    partes, aquecimento = [], {}
    for indice, corte in enumerate(cortes):
        janela = f"J{indice:02d}"
        previsoes, aquecimento[janela] = prever_corte(painel, corte, janela, C, valores, referencias)
        partes.append(previsoes)
    return pd.concat(partes, ignore_index=True), aquecimento


def validacoes_dos_modelos(
    painel: pd.DataFrame, valores: dict, modelos: list[str] | None = None
) -> tuple[pd.DataFrame, dict[str, dict[str, int]], pd.DataFrame]:
    """Previsões das tentativas dos modelos nas validações de 2013 e 2014 de um painel (Fase 2, pacote 8; RF13).

    Um modelo por tentativa, semente e validação, treinado com os ativos do painel juntos (RF33). Sem `modelos`, os
    quatro, na ordem de `[grade.*]` do manifesto: 12 tentativas. Árvore e RF saem com uma linha por semente. Devolve
    também as linhas de aquecimento fora, por validação (iguais em todos os modelos), e a contagem por ativo.
    """
    referencias = referencias_do_ajuste(valores)
    partes, aquecimento, contagem = [], {}, []
    for modelo in modelos if modelos is not None else list(valores["grade"]):
        grade = valores["grade"][modelo]
        for valor in grade[parametro_da_grade(grade)]:
            for corte in origens_de_validacao(valores["periodos"]["validacao"]):
                janela = f"V{corte[0].year}"
                previsoes, aquecimento[janela] = prever_corte_modelo(
                    painel, corte, janela, modelo, valor, valores, referencias, contagem
                )
                partes.append(previsoes)
    return pd.concat(partes, ignore_index=True), aquecimento, pd.DataFrame(contagem)


def sha256_dos_atributos(painel: pd.DataFrame, valores: dict) -> str:
    """SHA-256 da matriz de atributos do painel, com ativo e data, bit a bit (crítica do pacote 8, A1).

    A escolha do GB muda com perturbação de 1e-14 nos atributos; o painel canônico da seleção é o cortado antes de
    `[periodos] teste_inicio`, antes do ajuste. Este SHA-256 vai na mensagem da *tag* da seleção e prova qual matriz
    escolheu.
    """
    atributos = colunas(valores["atributos"])
    soma = hashlib.sha256()
    soma.update("\n".join(painel["ativo"].astype(str) + " " + painel["data"].dt.strftime("%Y-%m-%d")).encode())
    soma.update(np.ascontiguousarray(painel[atributos].to_numpy(dtype="float64")).tobytes())
    return soma.hexdigest()


def ensaio_validacao_dos_modelos(
    valores: dict, modelos: list[str] | None = None
) -> tuple[pd.DataFrame, dict[str, dict[str, int]], pd.DataFrame, pd.DataFrame]:
    """Validações dos modelos no painel conjunto dos sete ativos, sem preço de 2015 em diante.

    O painel é cortado antes do ajuste, como em `ensaio_validacao`: é o painel canônico da seleção (crítica do pacote
    8, A1). Devolve as previsões, o aquecimento fora, a contagem por ativo e o próprio painel, para o SHA-256 dos
    atributos e a medida de estabilidade.
    """
    teste_inicio = pd.Timestamp(f"{valores['periodos']['teste_inicio']}-01-01")
    painel = montar_painel(valores, ate=teste_inicio, ativos=valores["ativos"]["codigos"])
    return (*validacoes_dos_modelos(painel, valores, modelos), painel)


def estabilidade_da_escolha(
    painel: pd.DataFrame, valores: dict, modelo: str, perturbacoes: int = 5, escala: float = 1e-14
) -> pd.DataFrame:
    """Escolha de um modelo sob perturbações relativas de `escala` nos atributos (crítica do pacote 8, A1).

    Na perturbação k (1 a `perturbacoes`), cada atributo é multiplicado por 1 + `escala` x u, com u uniforme em [-1, 1]
    de `numpy.random.default_rng(k)`; a perturbação 0 é o painel sem mudança. Uma linha por perturbação, com a AB média
    de cada valor da grade e o valor escolhido pela regra do RF13. Só modelo sem semente: a medida é do GB.
    """
    if modelo in valores["sementes"]["aplica_a"]:
        raise ValueError(f"{modelo} sorteia; a medida de estabilidade é para modelo sem semente")
    atributos = colunas(valores["atributos"])
    teste_inicio = pd.Timestamp(f"{valores['periodos']['teste_inicio']}-01-01")
    grade = valores["grade"][modelo][parametro_da_grade(valores["grade"][modelo])]
    linhas = []
    for k in range(perturbacoes + 1):
        alterado = painel.copy()
        if k:
            ruido = np.random.default_rng(k).uniform(-1, 1, size=(len(painel), len(atributos)))
            alterado[atributos] = painel[atributos].to_numpy() * (1 + escala * ruido)
        previsoes = validacoes_dos_modelos(alterado, valores, [modelo])[0]
        medias = ab_das_validacoes(previsoes, "valor", teste_inicio, valores["periodos"]["validacao"])
        linha = {"modelo": modelo, "perturbacao": k, "escala": escala if k else 0.0}
        linha |= {f"ab_{valor}": ab for valor, ab in zip(medias["valor"], medias["ab"], strict=True)}
        linhas.append(linha | {"escolhida": escolher(medias, "valor", grade)})
    return pd.DataFrame(linhas)


def previsoes_de_teste_do_modelo(
    painel: pd.DataFrame, modelo: str, valor, valores: dict, referencias: dict[str, str]
) -> tuple[pd.DataFrame, dict[str, dict[str, int]]]:
    """Previsões de um modelo nas 22 janelas de teste, com o valor escolhido nas validações (`J00` a `J21`).

    Cada janela treina de novo, com todo o passado purgado (treino crescente), e a mesma configuração; árvore e RF
    usam as sementes do manifesto mais o índice da janela (`[sementes] por_janela`).
    """
    periodos = valores["periodos"]
    cortes = janelas_de_teste(periodos["teste_inicio"], periodos["ano_fim"], periodos["janela_meses"])
    partes, aquecimento = [], {}
    for indice, corte in enumerate(cortes):
        janela = f"J{indice:02d}"
        previsoes, aquecimento[janela] = prever_corte_modelo(
            painel, corte, janela, modelo, valor, valores, referencias, indice_janela=indice
        )
        partes.append(previsoes)
    return pd.concat(partes, ignore_index=True), aquecimento


CAMPOS_FASE_2 = ("tentativas", "selecao_sha256", "atributos_sha256")


def mensagem_da_tag_dos_modelos(
    escolhas: dict[str, object],
    selecao_sha256: str,
    atributos_sha256: str,
    tentativas: int,
    C: float,
    selecao_fase_1_sha256: str,
) -> str:
    """Mensagem da *tag* `[estudo] tag` (ADR-0015): as duas seleções numa *tag* só.

    Campos da Fase 1 sem prefixo (`C`, `selecao_sha256`), que `ler_mensagem_da_tag` já lê; campos da Fase 2 com o
    prefixo `fase2.`: o valor escolhido de cada modelo, as tentativas que rodaram (crítica do pacote 8, A5), o SHA-256
    do `selecao.csv` e o da matriz de atributos do painel canônico (A1).
    O código junta as duas; o autor só cria a *tag*.
    """
    titulo = "Manifesto e selecoes das fases 1 e 2 antes de 2015 em diante (ADR-0013, §6e, f; ADR-0015)"
    linhas = [f"C = {C!r}", f"selecao_sha256 = {selecao_fase_1_sha256}"]
    linhas += [f"fase2.{modelo} = {valor!r}" for modelo, valor in escolhas.items()]
    linhas += [
        f"fase2.tentativas = {tentativas}",
        f"fase2.selecao_sha256 = {selecao_sha256}",
        f"fase2.atributos_sha256 = {atributos_sha256}",
    ]
    return f"{titulo}\n\n" + "\n".join(linhas) + "\n"


def ler_mensagem_da_tag_dos_modelos(mensagem: str, modelos: list[str]) -> dict[str, str]:
    """Campos `fase2.*` da mensagem: um por modelo e os três de `CAMPOS_FASE_2`; para se faltar, sobrar ou repetir."""
    pares = re.findall(r"^fase2\.(\w+) = (\S+)$", mensagem, flags=re.MULTILINE)
    campos = dict(pares)
    esperados = {*modelos, *CAMPOS_FASE_2}
    if len(pares) != len(campos) or set(campos) != esperados:
        raise RuntimeError(f"mensagem da tag com campos fase2 {sorted(campos)}; esperado {sorted(esperados)}")
    return campos


def mensagem_da_tag(C: float, selecao_sha256: str) -> str:
    """Mensagem da *tag* do manifesto: o C escolhido e o SHA-256 do `selecao.csv` que o escolheu (A3, pacote 5).

    A *tag* é criada depois da execução `--ate-selecao`, com esta mensagem; assim o git prova que o C existia antes
    das 22 janelas, e a execução completa para se recalcular outro C ou outra seleção.
    """
    titulo = "Manifesto congelado antes de 2015 em diante (ADR-0013, §6e, f)"
    return f"{titulo}\n\nC = {C!r}\nselecao_sha256 = {selecao_sha256}\n"


def ler_mensagem_da_tag(mensagem: str) -> dict[str, str]:
    """Os campos `C` e `selecao_sha256` da mensagem; para se faltar algum."""
    campos = dict(re.findall(r"^(C|selecao_sha256) = (\S+)$", mensagem, flags=re.MULTILINE))
    if set(campos) != {"C", "selecao_sha256"}:
        raise RuntimeError(f"mensagem da tag sem C e selecao_sha256: {mensagem!r}")
    return campos


def conferir_tag_do_manifesto(tag: str, raiz: Path = manifesto.RAIZ, remoto: str = "origin") -> dict[str, str]:
    """Para a execução sobre 2015 em diante sem a *tag* anotada do manifesto no servidor (ADR-0013, §6e, acréscimo f).

    Exige: a *tag* existe e é anotada; o servidor tem a mesma *tag*, com o mesmo objeto e o mesmo *commit* apontado;
    o `manifesto.toml` em uso é igual ao da *tag*; a mensagem traz o C e o SHA-256 da seleção. Devolve o objeto, o
    *commit* e esses dois campos, que vão para o relatório e para a conferência da escolha.
    """

    def git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(raiz), *args], capture_output=True, text=True, check=check)

    if git("cat-file", "-t", tag, check=False).stdout.strip() != "tag":
        raise RuntimeError(f"a tag anotada {tag} não existe; ela vem antes de rodar 2015 em diante (RNF7)")
    objeto = git("rev-parse", tag).stdout.strip()
    apontado = git("rev-parse", f"{tag}^{{}}").stdout.strip()
    saida = git("ls-remote", "--tags", remoto, f"refs/tags/{tag}", f"refs/tags/{tag}^{{}}").stdout
    remota = {ref: sha for sha, ref in (linha.split("\t") for linha in saida.splitlines())}
    if remota.get(f"refs/tags/{tag}") != objeto or remota.get(f"refs/tags/{tag}^{{}}") != apontado:
        raise RuntimeError(f"a tag {tag} não está no servidor ({remoto}) com o mesmo objeto e o mesmo commit")
    if git("diff", "--quiet", tag, "--", manifesto.CAMINHO.name, check=False).returncode != 0:
        raise RuntimeError(f"manifesto.toml difere do da tag {tag}")
    mensagem = git("tag", "-l", "--format=%(contents)", tag).stdout
    return {"objeto": objeto, "commit": apontado, **ler_mensagem_da_tag(mensagem), "mensagem": mensagem}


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
