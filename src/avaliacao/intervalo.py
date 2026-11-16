"""Intervalo por reamostragem em blocos de datas (RF19, RF20, RF35, RF38, RF42; RF14 nas réplicas). Pacote 10.

Etapa B: lê só as contagens por data (`medida.contagens_por_semente`); não treina e não importa `modelos`.
Ficam fixos os modelos de cada janela e as suas previsões; só as datas de teste são reamostradas (`3-1-desenho.tex`,
intervalo).

- Cada data vira, por execução (semente do manifesto em árvore e RF; uma só nos outros), os acertos e o total de cada
  célula (tipo de dia x classe verdadeira). Os sete ativos da data ficam juntos e o tipo do dia viaja com a data, porque
  a unidade sorteada é a data.
- Somas acumuladas por data dão a soma de cada bloco de uma vez; cada réplica não recalcula previsões (plano, §2).
- Blocos de `[intervalo] blocos` datas seguidas, começando em qualquer data com `blocos - 1` datas depois dela (RF38),
  sorteados com reposição até o número de datas de teste; o último bloco é truncado.
- Um sorteio por réplica, com o gerador `[intervalo] gerador` e a semente `[intervalo] semente`, separado do das
  sementes de treino (RF35). **Escolha deste pacote:** o mesmo sorteio serve às execuções de um modelo (a média das
  sementes exige as mesmas datas) e aos quatro modelos (as datas de teste são as mesmas; conferido).
- AB da réplica: a de cada execução, nas datas sorteadas; em árvore e RF, a média das AB por semente, e não a razão das
  somas (`[sementes] agregacao`; RF14; T10c).
- Réplica em que um tipo de dia fica sem uma das classes é descartada e contada (RF20); a menor contagem de cada célula
  nas réplicas sai ao lado (RF42).
- Intervalo percentil das réplicas válidas, de alfa/(2m) a 1 - alfa/(2m) (`[intervalo] alfa_familiar` e `m`,
  Bonferroni), com o método de quantil do manifesto.
- As réplicas rodam em lotes (emenda de 08/11 ao plano, §2): o gerador é consumido lote a lote, na ordem, e o resultado
  não depende do tamanho do lote (conferido em teste).

Teste de estabilidade no tempo (RF21, RF37; `[estabilidade]` do manifesto). Pacote 12.

- O intervalo de d de cada modelo é recalculado 11 vezes, cada vez sem as datas de um ano de 2015 a 2025, no mesmo
  nível dos 12 intervalos, com o mesmo B e o mesmo bloco, e com o gerador reiniciado na semente do intervalo a cada
  retirada (`intervalos` cria o gerador a cada chamada).
- As datas que ficam formam a série colada: dois segmentos, ou um quando o ano tirado é o primeiro ou o último. Os
  blocos **não cruzam a emenda**: só começam em datas com `blocos - 1` datas depois delas no mesmo segmento (RF38 por
  segmento; ADR-0013, §6e, auditoria externa de 03/11, item (a), que substitui o acréscimo M-4 de 02/11). O texto de
  `[estabilidade] emenda` ("blocos sorteados na serie colada") é o de M-4, congelado pela *tag* `manifesto-v3`; por
  decisão do autor de 09/11 (crítica do pacote 12, A1, registrada no ADR-0013, §6e), o texto fica e se lê como "blocos
  dentro de cada segmento". Sem retirada, o segmento é um só e o sorteio é o mesmo de antes, número a número.
- Retirada que deixa um tipo de dia sem uma das classes é ignorada e listada (RF37). **Extensão fora do texto:**
  retirada com as duas classes, mas com todas as réplicas descartadas, também é ignorada e listada, com o motivo.
- A categoria de cada intervalo e a comparação com o completo são de `desfecho.py`, que vem depois na regra de
  dependência; aqui saem só os limites em fração.
"""

import math

import numpy as np
import pandas as pd

from avaliacao.estado import ALTA, BAIXA

CELULAS = [(ALTA, 0), (ALTA, 1), (BAIXA, 0), (BAIXA, 1)]
MEDIDAS = ["ab_alta", "ab_baixa", "d"]
LOTE = 10_000
TOLERANCIA_T10C = 1e-12  # média das AB por semente x razão das somas, com as mesmas linhas em toda semente
# Pacote 12: a regra implementada abaixo depende destes textos de `[estabilidade]`; outro texto para a execução.
NIVEL_RETIRADAS = "o mesmo dos 12 intervalos"
SEMENTE_RETIRADAS = "a do intervalo, reiniciada a cada retirada"
RETIRADA_SEM_CLASSE = "ignorada e listada"
EMENDA = "datas do ano retiradas; blocos sorteados na serie colada"  # texto de M-4, lido como na docstring (A1)
# A regra que o código executa, numa frase, para o relatório (G13, decisão do autor de 13/11/2026, pacote 16).
REGRA_EXECUTADA_RETIRADAS = (
    "datas do ano retiradas; blocos dentro de cada segmento da série colada, sem cruzar a emenda"
)
VALIDA, IGNORADA = "valida", "ignorada"
SEM_LIMITES = "fora do texto: intervalo sem limites (todas as réplicas descartadas), com as duas classes sem o ano"


def conferir_versao_do_gerador(valores: dict) -> None:
    """Para se o NumPy instalado não for o de `[versoes] numpy`: o mesmo sorteio só se repete com a mesma versão
    (crítica do pacote 10, A2)."""
    instalado = np.__version__
    if instalado != valores["versoes"]["numpy"]:
        raise RuntimeError(
            f"numpy {instalado} instalado; o manifesto fixa {valores['versoes']['numpy']} para o sorteio"
        )


def nivel(valores: dict) -> tuple[float, float]:
    """Quantis inferior e superior de cada intervalo: alfa/(2m) e 1 - alfa/(2m)."""
    cauda = valores["intervalo"]["alfa_familiar"] / (2 * valores["intervalo"]["m"])
    return cauda, 1 - cauda


def tamanhos_dos_blocos(n: int, blocos: int) -> np.ndarray:
    """Tamanho de cada bloco de uma réplica de n datas: blocos de `blocos` datas, o último truncado."""
    if n < blocos:
        raise ValueError(f"{n} datas de teste, menos que um bloco de {blocos}")
    k = math.ceil(n / blocos)
    tamanhos = np.full(k, blocos, dtype=np.int64)
    tamanhos[-1] = n - blocos * (k - 1)
    return tamanhos


def inicios_validos(segmentos: list[int], blocos: int) -> np.ndarray:
    """Posições da série colada em que um bloco pode começar: em cada segmento, as datas com `blocos - 1` datas depois
    delas no mesmo segmento (RF38 por segmento). Sem retirada, um segmento só: de 0 a n - blocos."""
    if not segmentos or any(t < blocos for t in segmentos):
        raise ValueError(f"segmentos {segmentos}: cada um precisa de pelo menos um bloco de {blocos} datas")
    limites = np.cumsum([0, *segmentos])
    return np.concatenate([np.arange(a, b - blocos + 1) for a, b in zip(limites[:-1], limites[1:], strict=True)])


def sortear_inicios(
    gerador: np.random.Generator, n: int, blocos: int, quantidade: int, validos: np.ndarray | None = None
) -> np.ndarray:
    """Início de cada bloco de `quantidade` réplicas: qualquer data com `blocos - 1` datas depois dela (RF38), ou só as
    de `validos` (série colada, pacote 12). Com `validos` de 0 a n - blocos, o sorteio é o mesmo, número a número."""
    k = len(tamanhos_dos_blocos(n, blocos))
    if validos is None:
        return gerador.integers(0, n - blocos + 1, size=(quantidade, k))
    return validos[gerador.integers(0, len(validos), size=(quantidade, k))]


def datas_da_replica(inicios: np.ndarray, tamanhos: np.ndarray) -> np.ndarray:
    """Posições das datas sorteadas numa réplica, na ordem dos blocos (para conferência; o cálculo usa somas)."""
    return np.concatenate([np.arange(i, i + t) for i, t in zip(inicios, tamanhos, strict=True)])


def matriz_por_data(contagens: pd.DataFrame, datas: pd.Index) -> tuple[list, np.ndarray, np.ndarray]:
    """Acertos e total por execução, data e célula, de um modelo: (execuções, arrays E x n x 4 de acertos e de total).

    `contagens` vem de `medida.contagens_por_semente`, já de um só modelo e valor. A execução é a semente do manifesto
    (vazia nos modelos que não sorteiam). Data sem ativo-dia numa célula fica com zero nela.
    """
    if len(contagens[["modelo", "valor"]].drop_duplicates()) != 1:
        raise ValueError("matriz_por_data recebe as contagens de um só modelo e valor")
    estados = set(contagens["estado"])
    if not estados <= {ALTA, BAIXA}:  # crítica do pacote 10, A5: nada some em silêncio
        raise ValueError(f"estado fora de {{alta, baixa}}: {sorted(estados - {ALTA, BAIXA})}")
    mistos = contagens.groupby("data")["estado"].nunique()
    if (mistos > 1).any():  # o tipo do dia viaja com a data (A5)
        raise ValueError(f"datas com mais de um tipo de dia: {list(mistos[mistos > 1].index[:3])}")
    fora = set(contagens["data"]) - set(datas)
    if fora:
        raise ValueError(f"contagens com datas fora das datas de teste: {sorted(fora)[:3]}")
    semente = contagens["semente"]
    if semente.isna().all():
        partes = [(None, contagens)]
    elif semente.isna().any():
        raise ValueError("contagens com a semente parcialmente vazia")
    else:
        partes = [(int(s), parte) for s, parte in contagens.groupby("semente", sort=True)]
    execucoes = [s for s, _ in partes]
    posicao = pd.Series(np.arange(len(datas)), index=datas)
    acertos = np.zeros((len(execucoes), len(datas), len(CELULAS)))
    total = np.zeros_like(acertos)
    for e, (_, parte) in enumerate(partes):
        for c, (estado, rotulo) in enumerate(CELULAS):
            celula = parte[(parte["estado"] == estado) & (parte["rotulo"] == rotulo)]
            linhas = posicao.loc[celula["data"]].to_numpy()
            np.add.at(acertos[e, :, c], linhas, celula["acertos"].to_numpy())
            np.add.at(total[e, :, c], linhas, celula["total"].to_numpy())
    return execucoes, acertos, total


def ab_das_execucoes(acertos: np.ndarray, total: np.ndarray) -> np.ndarray:
    """AB-alta, AB-baixa e d de cada réplica (... x E x 4 -> ... x 3): média das AB por execução (RF14, T10c).

    Cada execução tem a sua matriz de confusão por tipo de dia; a AB dela é a média das taxas de acerto das duas
    classes; a da réplica é a média das execuções. Célula vazia dá NaN (réplica a descartar).
    """
    with np.errstate(divide="ignore", invalid="ignore"):
        taxa = acertos / total
    ab_alta = taxa[..., :2].mean(axis=-1).mean(axis=-1)
    ab_baixa = taxa[..., 2:].mean(axis=-1).mean(axis=-1)
    return np.stack([ab_alta, ab_baixa, ab_baixa - ab_alta], axis=-1)


def _razao_das_somas(acertos: np.ndarray, total: np.ndarray) -> np.ndarray:
    with np.errstate(divide="ignore", invalid="ignore"):
        taxa = acertos.sum(axis=-2) / total.sum(axis=-2)
    ab_alta, ab_baixa = taxa[..., :2].mean(axis=-1), taxa[..., 2:].mean(axis=-1)
    return np.stack([ab_alta, ab_baixa, ab_baixa - ab_alta], axis=-1)


def acumulado(acertos: np.ndarray, total: np.ndarray) -> np.ndarray:
    """Somas acumuladas por data (n + 1 linhas, a primeira de zeros) de acertos e total de todas as execuções juntos."""
    E, n, c = acertos.shape
    juntos = np.concatenate([acertos, total], axis=0).transpose(1, 0, 2).reshape(n, 2 * E * c)
    return np.vstack([np.zeros((1, juntos.shape[1])), np.cumsum(juntos, axis=0)])


def somas_das_replicas(
    acumulado_: np.ndarray, execucoes: int, inicios: np.ndarray, tamanhos: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Acertos e total das datas sorteadas de cada réplica (réplicas x E x 4 cada), bloco a bloco, sem materializar as
    datas: a soma de um bloco é a diferença de duas linhas do acumulado."""
    soma = np.zeros((len(inicios), acumulado_.shape[1]))
    for j, tamanho in enumerate(tamanhos):
        soma += acumulado_[inicios[:, j] + tamanho] - acumulado_[inicios[:, j]]
    soma = soma.reshape(len(inicios), 2 * execucoes, len(CELULAS))
    return soma[:, :execucoes], soma[:, execucoes:]


def intervalos(
    contagens: pd.DataFrame,
    valores: dict,
    *,
    blocos: int | None = None,
    B: int | None = None,
    lote: int = LOTE,
    segmentos: list[int] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Os intervalos de AB-alta, AB-baixa e d de cada modelo (RF19) e o diagnóstico das réplicas (RF20, RF42).

    `contagens` traz um valor por modelo (o escolhido). `blocos` e `B` vêm do manifesto; o argumento só existe para os
    testes e para a verificação com blocos de 20 (pacote 14). `segmentos`: tamanhos dos trechos da série colada, na
    ordem das datas (retiradas do pacote 12); sem ele, um trecho só. Devolve (intervalos, réplicas): uma linha por
    modelo e medida, com a estimativa no teste inteiro, os limites e o número de réplicas válidas; e uma linha por
    modelo, com descartadas, taxa de descarte, a menor contagem de cada célula e a maior diferença entre a média das
    AB por semente e a razão das somas nas réplicas (T10c no fluxo real; para se passar de `TOLERANCIA_T10C`).
    """
    blocos = valores["intervalo"]["blocos"] if blocos is None else blocos
    B = valores["intervalo"]["B"] if B is None else B
    if valores["intervalo"]["gerador"] != "numpy.random.default_rng":
        raise ValueError(f"gerador {valores['intervalo']['gerador']!r} fora do implementado")
    if len(contagens[["modelo", "valor"]].drop_duplicates()) != contagens["modelo"].nunique():
        raise ValueError("intervalos recebe um só valor por modelo")
    modelos = list(dict.fromkeys(contagens["modelo"]))
    datas_por_modelo = {m: tuple(sorted(set(contagens.loc[contagens["modelo"] == m, "data"]))) for m in modelos}
    if len(set(datas_por_modelo.values())) != 1:
        raise ValueError("modelos com datas de teste diferentes: o sorteio é um só para os quatro")
    datas = pd.Index(datas_por_modelo[modelos[0]])
    n = len(datas)
    tamanhos = tamanhos_dos_blocos(n, blocos)
    segmentos = [n] if segmentos is None else list(segmentos)
    if sum(segmentos) != n:
        raise ValueError(f"segmentos {segmentos} somam {sum(segmentos)}, não as {n} datas de teste")
    validos = inicios_validos(segmentos, blocos)
    q_inf, q_sup = nivel(valores)

    matrizes = {}
    for modelo in modelos:
        _, acertos, total = matriz_por_data(contagens[contagens["modelo"] == modelo], datas)
        estimativa = ab_das_execucoes(acertos.sum(axis=1), total.sum(axis=1))
        matrizes[modelo] = (acertos.shape[0], acumulado(acertos, total), estimativa)

    gerador = np.random.default_rng(valores["intervalo"]["semente"])  # RF35: um gerador, separado do dos modelos
    replicas = {m: [] for m in modelos}
    menores = {m: np.full(len(CELULAS), np.inf) for m in modelos}
    diferenca = dict.fromkeys(modelos, 0.0)
    feitas = 0
    while feitas < B:
        quantidade = min(lote, B - feitas)
        inicios = sortear_inicios(gerador, n, blocos, quantidade, validos)
        for modelo in modelos:
            E, acumulado_, _ = matrizes[modelo]
            acertos, total = somas_das_replicas(acumulado_, E, inicios, tamanhos)
            replicas[modelo].append(ab_das_execucoes(acertos, total))
            menores[modelo] = np.minimum(menores[modelo], total.min(axis=(0, 1)))
            completas = (total > 0).all(axis=(1, 2))
            if completas.any():
                media = ab_das_execucoes(acertos[completas], total[completas])
                razao = _razao_das_somas(acertos[completas], total[completas])
                diferenca[modelo] = max(diferenca[modelo], float(np.abs(media - razao).max()))
        feitas += quantidade

    linhas, diagnostico = [], []
    for modelo in modelos:
        E, _, estimativa = matrizes[modelo]
        valores_b = np.concatenate(replicas[modelo])
        validas = ~np.isnan(valores_b).any(axis=1)
        descartadas = int((~validas).sum())
        if diferenca[modelo] > TOLERANCIA_T10C:
            raise RuntimeError(
                f"{modelo}: média das AB por semente difere da razão das somas em {diferenca[modelo]:.3g} nas réplicas,"
                " com as mesmas linhas em toda semente (T10c)"
            )
        for i, medida in enumerate(MEDIDAS):
            if validas.any():
                inferior, superior = np.quantile(
                    valores_b[validas, i], [q_inf, q_sup], method=valores["intervalo"]["quantil"]
                )
            else:
                inferior = superior = np.nan  # o motivo vai na linha (A4); `desfecho.py` dá "não estimável"
            linhas.append(
                {
                    "modelo": modelo,
                    "medida": medida,
                    "estimativa": float(estimativa[i]),
                    "inferior": float(inferior),
                    "superior": float(superior),
                    "quantil_inferior": q_inf,
                    "quantil_superior": q_sup,
                    "blocos": blocos,
                    "B": B,
                    "validas": int(validas.sum()),
                    "motivo": "" if validas.any() else "todas as réplicas descartadas",
                }
            )
        diagnostico.append(
            {
                "modelo": modelo,
                "execucoes": E,
                "datas": n,
                "blocos": blocos,
                "B": B,
                "descartadas": descartadas,
                "taxa_descarte": descartadas / B,
                **{f"menor_{estado}_{rotulo}": int(menores[modelo][c]) for c, (estado, rotulo) in enumerate(CELULAS)},
                "media_menos_razao_max": diferenca[modelo],
            }
        )
    return pd.DataFrame(linhas), pd.DataFrame(diagnostico)


def anos_das_retiradas(valores: dict) -> list[int]:
    """Os anos retirados, um por vez: os do teste, de `[periodos] teste_inicio` a `ano_fim`."""
    return list(range(valores["periodos"]["teste_inicio"], valores["periodos"]["ano_fim"] + 1))


def conferir_estabilidade(valores: dict) -> None:
    """Para se `[estabilidade]` não descrever o teste implementado aqui: 11 retiradas de um ano do teste, no nível dos
    12 intervalos, com a semente do intervalo reiniciada, retirada sem classe ignorada e listada, série colada."""
    anos = anos_das_retiradas(valores)
    estabilidade = valores["estabilidade"]
    esperado = {
        "retiradas": f"um ano de {anos[0]} a {anos[-1]}, um por vez ({len(anos)})",
        "nivel": NIVEL_RETIRADAS,
        "semente": SEMENTE_RETIRADAS,
        "retirada_sem_classe": RETIRADA_SEM_CLASSE,
        "emenda": EMENDA,
    }
    for campo, texto in esperado.items():
        if estabilidade[campo] != texto:
            raise ValueError(f"[estabilidade] {campo} {estabilidade[campo]!r} fora do implementado ({texto!r})")


def _sem_classe(contagens: pd.DataFrame) -> str:
    """Tipos de dia sem as duas classes nas contagens de um modelo (RF37); vazio se os dois têm as duas."""
    soma = contagens.groupby(["estado", "rotulo"])["total"].sum()
    faltas = []
    for estado in (ALTA, BAIXA):
        presentes = [rotulo for rotulo in (0, 1) if soma.get((estado, rotulo), 0) > 0]
        if presentes != [0, 1]:
            faltas.append(f"{estado} com rótulos {presentes}")
    return "; ".join(faltas)


def retiradas(contagens: pd.DataFrame, valores: dict, *, B: int | None = None, lote: int = LOTE) -> pd.DataFrame:
    """Teste de estabilidade no tempo (RF21, RF37): o intervalo de d de cada modelo sem cada ano de 2015 a 2025.

    Cada retirada tira as datas do ano e chama `intervalos` sobre a série colada, com os segmentos de antes e de depois
    do ano: mesmo nível, mesmo bloco, mesmo B (o argumento só existe para os testes) e gerador novo na semente do
    intervalo. Para se houver data de teste fora dos anos retirados ou ano sem data. Devolve uma linha por modelo e ano,
    na ordem dos anos: datas e segmentos da série colada, situação (`valida` ou `ignorada`), motivo, a estimativa e os
    limites de d em fração, réplicas válidas e taxa de descarte.
    """
    conferir_estabilidade(valores)
    datas = pd.Index(sorted(set(contagens["data"])))
    anos_das_datas = pd.Series(pd.to_datetime(datas).year, index=datas)
    anos = anos_das_retiradas(valores)
    fora = sorted(set(anos_das_datas) - set(anos))
    if fora:
        raise ValueError(f"datas de teste fora dos anos retirados ({anos[0]} a {anos[-1]}): {fora}")
    ano_da_linha = contagens["data"].map(anos_das_datas)
    modelos = list(dict.fromkeys(contagens["modelo"]))
    linhas = []
    for ano in anos:
        if not (anos_das_datas == ano).any():
            raise ValueError(f"ano {ano} sem datas de teste: a retirada não tiraria nada")
        segmentos = [int(t) for t in ((anos_das_datas < ano).sum(), (anos_das_datas > ano).sum()) if t > 0]
        fica = contagens[ano_da_linha != ano]
        tabela, diagnostico = intervalos(fica, valores, B=B, lote=lote, segmentos=segmentos)
        for modelo in modelos:
            d = tabela[(tabela["modelo"] == modelo) & (tabela["medida"] == "d")].iloc[0]
            replicas = diagnostico[diagnostico["modelo"] == modelo].iloc[0]
            faltas = _sem_classe(fica[fica["modelo"] == modelo])
            if faltas:
                situacao, motivo = IGNORADA, f"tipo de dia sem as duas classes sem o ano: {faltas}"
            elif d["validas"] == 0:
                situacao, motivo = IGNORADA, SEM_LIMITES
            else:
                situacao, motivo = VALIDA, ""
            linhas.append(
                {
                    "modelo": modelo,
                    "ano_retirado": ano,
                    "datas": int(replicas["datas"]),
                    "segmentos": "+".join(map(str, segmentos)),
                    "situacao": situacao,
                    "motivo": motivo,
                    "estimativa_d": float(d["estimativa"]),
                    "inferior_d": float(d["inferior"]) if situacao == VALIDA else np.nan,
                    "superior_d": float(d["superior"]) if situacao == VALIDA else np.nan,
                    "blocos": int(d["blocos"]),
                    "B": int(d["B"]),
                    "validas": int(d["validas"]),
                    "taxa_descarte": float(replicas["taxa_descarte"]),
                }
            )
    return pd.DataFrame(linhas)
