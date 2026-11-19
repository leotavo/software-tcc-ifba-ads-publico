"""Intervalo da diferença modelo − linha de base (V5, G10; decisões do autor de 13/11/2026). Pacote 19.

Etapa B: lê só as previsões gravadas dos modelos e da linha de base (RF39); não treina e não importa `modelos` nem
`execucao`. É leitura: fica fora da regra de decisão e da família de 12 intervalos (`[intervalo] m` não muda), como os
blocos de 20 (`[linha_de_base]` do manifesto; ADR-0013, §6e, 13/11, item (h) e V5).

- **Diferença:** em cada réplica, a AB-alta, a AB-baixa e o d de cada modelo menos os da linha de base, em cada corte de
  `[linha_de_base] cortes` (os dois do RF39: `limiar` e `taxa_global`). A estimativa é a diferença no teste inteiro.
- **Réplicas:** as dos 12 intervalos (`intervalo.intervalos`): o gerador `[intervalo] gerador`, novo na semente
  `[intervalo] semente`, consumido lote a lote, com o mesmo B e o mesmo bloco, sobre as mesmas datas de teste. O sorteio
  é o mesmo, número a número, e por isso a diferença é pareada: modelo e linha de base são recontados nas **mesmas**
  datas sorteadas de cada réplica (sem o pareamento, o intervalo da diferença sairia da soma das duas larguras). O
  limite do modelo refeito aqui é o de `intervalos.csv`, bit a bit (teste).
- **Em árvore e RF**, a AB do modelo na réplica é a média das AB por semente (RF14), como nos 12; a linha de base não
  sorteia (uma execução).
- **Nível:** o dos 12 (`intervalo.nivel`: alfa/(2m) e 1 − alfa/(2m), Bonferroni dos 12), com o quantil do manifesto;
  o intervalo não entra em `m`. **Decisão do autor de 19/11/2026** (crítica do pacote 19, A1; painel 98, X de J3): os 24
  intervalos (4 modelos × 2 cortes × 3 medidas) ficam, no nível dos 12, como os blocos de 20 do RF26; o texto lê só a
  diferença de AB-alta e AB-baixa nos dois cortes (16), e a de d fica na *tag* e em `verificacoes.csv`, sem leitura.
- **Descarte:** réplica em que um tipo de dia fica sem uma das classes não tem AB; é descartada inteira (as três
  medidas) e contada (RF20), como nos 12. Como modelo e linha de base têm os mesmos ativo-dias (guarda abaixo), a
  réplica sem classe é a mesma nos dois.
- **Guarda do pareamento:** para se a linha de base não tiver, em cada data e célula (tipo de dia × classe verdadeira),
  o mesmo número de ativo-dias de cada execução de cada modelo. O treino e as linhas avaliadas da linha de base são os
  dos modelos (`execucao.previsoes_da_linha_de_base`); sem isso, a diferença misturaria amostras. Ela conta; não confere
  as chaves (janela, data, ativo), e roda no fim da etapa B: dois ativos com o mesmo rótulo trocados numa data
  passariam (crítica do pacote 19, A2; decisão do autor de 19/11: fica assim, com teste por modelo; nas previsões da
  `-v1`, as linhas são as mesmas, uma a uma).
- A estimativa da linha de base é conferida contra `medida.medida_do_modelo` (a mesma do RF39 em `verificacoes.csv`).
"""

import numpy as np
import pandas as pd

from avaliacao import desfecho, intervalo
from avaliacao.estado import ALTA, BAIXA
from avaliacao.medida import ClasseAusente, contagens_por_semente, medida_do_modelo

# Os cortes que a etapa A grava na coluna `parametro` da linha de base (`execucao.CORTES_DA_LINHA_DE_BASE`; a etapa B
# não importa `execucao`, e um teste confere que são os mesmos).
CORTES = ("limiar", "taxa_global")
LINHA_DE_BASE = "linha_base"
# Pacote 19: a regra implementada abaixo depende destes textos de `[linha_de_base]`; outro texto para a execução.
DIFERENCA = "AB-alta, AB-baixa e d de cada modelo menos os da linha de base, em cada replica"
REPLICAS = "as dos 12 intervalos: mesmo sorteio de blocos, mesmo B, mesma semente, mesmas datas"
NIVEL = "o mesmo dos 12 intervalos"
DECISAO = "fora da regra de decisao e da familia de 12"
ARQUIVO = "diferencas-linha-de-base.csv"
VERIFICACAO = "RF39"  # extensão da leitura da linha de base (V5): as linhas vão no fim de `verificacoes.csv`
SEM_LIMITES = "todas as réplicas descartadas"


def conferir_linha_de_base(valores: dict) -> None:
    """Para se `[linha_de_base]` não descrever o intervalo implementado aqui: os quatro textos e os cortes (lista não
    vazia, sem repetição, só com cortes que a etapa A grava)."""
    secao = valores["linha_de_base"]
    esperado = {"diferenca": DIFERENCA, "replicas": REPLICAS, "nivel": NIVEL, "decisao": DECISAO}
    for campo, texto in esperado.items():
        if secao[campo] != texto:
            raise ValueError(f"[linha_de_base] {campo} {secao[campo]!r} fora do implementado ({texto!r})")
    cortes = secao["cortes"]
    if not isinstance(cortes, list) or not cortes or len(set(cortes)) != len(cortes) or not set(cortes) <= set(CORTES):
        raise ValueError(f"[linha_de_base] cortes {cortes!r}: lista sem repetição de {list(CORTES)}")


def nome_da_base(corte: str) -> str:
    """O nome da linha de base de um corte, como o RF39 o escreve em `verificacoes.csv` (`linha_base_taxa_global`)."""
    return f"{LINHA_DE_BASE}_{corte}"


def contagens_da_linha_de_base(base: pd.DataFrame, cortes: list[str], coluna_estado: str) -> pd.DataFrame:
    """As contagens por data da linha de base, uma "série" por corte: `modelo` vira `linha_base_<corte>` e `valor` vira
    o corte (no corte `taxa_global`, o valor muda de janela para janela, e a máquina pede um valor por série). Para se
    faltar um corte nas previsões ou se a linha de base vier com sementes."""
    if set(base["modelo"]) != {LINHA_DE_BASE}:
        raise ValueError(f"previsões da linha de base com modelos {sorted(set(base['modelo']))}")
    presentes = set(base["parametro"])
    faltam = [corte for corte in cortes if corte not in presentes]
    if faltam:
        raise ValueError(f"linha de base sem os cortes {faltam} (gravados: {sorted(presentes)})")
    if base["semente"].notna().any() or base["semente_manifesto"].notna().any():
        raise ValueError("linha de base com semente: ela não sorteia")
    partes = [
        base[base["parametro"] == corte].assign(modelo=nome_da_base(corte), valor=corte).drop(columns="parametro")
        for corte in cortes
    ]
    return contagens_por_semente(pd.concat(partes, ignore_index=True), coluna_estado)


def _series(contagens: pd.DataFrame, datas: pd.Index) -> dict[str, tuple[int, np.ndarray, np.ndarray]]:
    """Por série (modelo ou linha de base de um corte): execuções, acumulado por data e total por execução, data e
    célula."""
    series = {}
    for nome in dict.fromkeys(contagens["modelo"]):
        _, acertos, total = intervalo.matriz_por_data(contagens[contagens["modelo"] == nome], datas)
        series[nome] = (acertos.shape[0], intervalo.acumulado(acertos, total), total)
    return series


def replicas_das_series(
    contagens: pd.DataFrame, valores: dict, *, B: int | None = None, lote: int = intervalo.LOTE
) -> tuple[pd.Index, dict[str, np.ndarray]]:
    """AB-alta, AB-baixa e d de cada série em cada réplica (B x 3), com o sorteio dos 12 intervalos.

    `contagens` traz um valor por série (`modelo`), todas com as mesmas datas de teste. O gerador nasce na semente de
    `[intervalo] semente` e é consumido lote a lote, como em `intervalo.intervalos`, com um segmento só: as mesmas
    réplicas, número a número. `B` só existe para os testes. Devolve (datas de teste, réplicas por série)."""
    blocos, B = valores["intervalo"]["blocos"], valores["intervalo"]["B"] if B is None else B
    if valores["intervalo"]["gerador"] != "numpy.random.default_rng":
        raise ValueError(f"gerador {valores['intervalo']['gerador']!r} fora do implementado")
    if len(contagens[["modelo", "valor"]].drop_duplicates()) != contagens["modelo"].nunique():
        raise ValueError("replicas_das_series recebe um só valor por série")
    nomes = list(dict.fromkeys(contagens["modelo"]))
    datas_por_serie = {m: tuple(sorted(set(contagens.loc[contagens["modelo"] == m, "data"]))) for m in nomes}
    if len(set(datas_por_serie.values())) != 1:
        raise ValueError("séries com datas de teste diferentes: o sorteio é um só")
    datas = pd.Index(datas_por_serie[nomes[0]])
    n = len(datas)
    tamanhos = intervalo.tamanhos_dos_blocos(n, blocos)
    validos = intervalo.inicios_validos([n], blocos)
    series = _series(contagens, datas)
    gerador = np.random.default_rng(valores["intervalo"]["semente"])  # o dos 12: RF35, separado do dos modelos
    replicas = {nome: [] for nome in nomes}
    feitas = 0
    while feitas < B:
        quantidade = min(lote, B - feitas)
        inicios = intervalo.sortear_inicios(gerador, n, blocos, quantidade, validos)
        for nome, (E, acumulado_, _) in series.items():
            acertos, total = intervalo.somas_das_replicas(acumulado_, E, inicios, tamanhos)
            replicas[nome].append(intervalo.ab_das_execucoes(acertos, total))
        feitas += quantidade
    return datas, {nome: np.concatenate(partes) for nome, partes in replicas.items()}


def _conferir_pareamento(contagens: pd.DataFrame, datas: pd.Index, modelo: str, base: str) -> None:
    """Para se a linha de base não tiver, em cada data e célula, os ativo-dias de cada execução do modelo."""
    _, _, total_modelo = intervalo.matriz_por_data(contagens[contagens["modelo"] == modelo], datas)
    _, _, total_base = intervalo.matriz_por_data(contagens[contagens["modelo"] == base], datas)
    if not all(np.array_equal(execucao, total_base[0]) for execucao in total_modelo):
        raise ValueError(f"{base} sem os ativo-dias de {modelo} em cada data e célula: a diferença não seria pareada")


def _estimativa(contagens: pd.DataFrame, datas: pd.Index, nome: str) -> np.ndarray:
    _, acertos, total = intervalo.matriz_por_data(contagens[contagens["modelo"] == nome], datas)
    return intervalo.ab_das_execucoes(acertos.sum(axis=1), total.sum(axis=1))


def intervalos_das_diferencas(
    teste: pd.DataFrame,
    base: pd.DataFrame,
    modelos: list[str],
    coluna_estado: str,
    valores: dict,
    *,
    B: int | None = None,
    lote: int = intervalo.LOTE,
) -> pd.DataFrame:
    """O intervalo de cada medida de cada modelo menos a linha de base de cada corte (V5).

    `teste`: previsões de teste dos modelos (um valor por modelo); `base`: as da linha de base, com os cortes na coluna
    `parametro`. Devolve uma linha por modelo, corte e medida, na ordem de `modelos`, dos cortes de `[linha_de_base]` e
    de `intervalo.MEDIDAS`: as estimativas do modelo, da linha de base e da diferença no teste inteiro, os limites da
    diferença em fração (sem arredondar), os quantis, o bloco, o B, as réplicas válidas, a taxa de descarte e o motivo
    (`todas as réplicas descartadas`, sem limites). Para se a linha de base não for pareada com o modelo, ou se a
    estimativa dela diferir da do RF39 em mais de `intervalo.TOLERANCIA_T10C`."""
    cortes = list(valores["linha_de_base"]["cortes"])
    modelos_ = contagens_por_semente(teste[teste["modelo"].isin(modelos)], coluna_estado)
    if set(modelos_["modelo"]) != set(modelos):
        raise ValueError(f"previsões de teste sem os modelos {sorted(set(modelos) - set(modelos_['modelo']))}")
    bases = contagens_da_linha_de_base(base, cortes, coluna_estado)
    contagens = pd.concat([modelos_, bases], ignore_index=True)
    datas = pd.Index(sorted(set(modelos_["data"])))
    for corte in cortes:  # antes das réplicas: as guardas baratas primeiro
        nome = nome_da_base(corte)
        for modelo in modelos:
            _conferir_pareamento(contagens, datas, modelo, nome)
        estimada = _estimativa(contagens, datas, nome)
        try:
            conferida = medida_do_modelo(base[base["parametro"] == corte], coluna_estado)
        except ClasseAusente:  # tipo de dia sem uma das classes no teste: sem AB nos dois lados (pacote 11)
            continue
        for i, medida in enumerate(intervalo.MEDIDAS):
            if abs(conferida[medida] - estimada[i]) > intervalo.TOLERANCIA_T10C:
                raise RuntimeError(f"{nome} {medida}: estimativa das contagens {estimada[i]!r} difere do RF39")
    datas_, replicas = replicas_das_series(contagens, valores, B=B, lote=lote)
    if not datas_.equals(datas):
        raise ValueError("as datas das réplicas não são as datas de teste dos modelos")
    B_ = len(next(iter(replicas.values())))
    q_inf, q_sup = intervalo.nivel(valores)
    linhas = []
    for modelo in modelos:
        estimativa_modelo = _estimativa(contagens, datas, modelo)
        for corte in cortes:
            nome = nome_da_base(corte)
            estimativa_base = _estimativa(contagens, datas, nome)
            diferencas = replicas[modelo] - replicas[nome]
            validas = ~np.isnan(diferencas).any(axis=1)
            for i, medida in enumerate(intervalo.MEDIDAS):
                if validas.any():
                    inferior, superior = np.quantile(
                        diferencas[validas, i], [q_inf, q_sup], method=valores["intervalo"]["quantil"]
                    )
                else:
                    inferior = superior = np.nan
                linhas.append(
                    {
                        "modelo": modelo,
                        "linha_de_base": nome,
                        "medida": medida,
                        "estimativa_modelo": float(estimativa_modelo[i]),
                        "estimativa_linha_de_base": float(estimativa_base[i]),
                        "estimativa": float(estimativa_modelo[i] - estimativa_base[i]),
                        "inferior": float(inferior),
                        "superior": float(superior),
                        "quantil_inferior": q_inf,
                        "quantil_superior": q_sup,
                        "blocos": valores["intervalo"]["blocos"],
                        "B": B_,
                        "validas": int(validas.sum()),
                        "taxa_descarte": float((~validas).sum() / B_),
                        "motivo": "" if validas.any() else SEM_LIMITES,
                    }
                )
    return pd.DataFrame(linhas)


def linhas_de_verificacao(tabela: pd.DataFrame) -> pd.DataFrame:
    """As diferenças em formato longo, no fim de `verificacoes.csv` (verificação `RF39`): por modelo e corte, o
    intervalo publicado (`inferior;superior`, pontos percentuais, duas casas, o `Decimal` da regra do desfecho) de
    cada medida, com a unidade ("em pp"), a estimativa publicada e as réplicas válidas na nota (as linhas antigas do
    RF39 trazem AB e d em fração; crítica do pacote 19, A3). `modelo` traz `<modelo>-<linha de base>`."""
    linhas = []
    for linha in tabela.to_dict("records"):
        estado = {"ab_alta": ALTA, "ab_baixa": BAIXA, "d": ""}[linha["medida"]]
        medida = "intervalo_diferenca_d" if linha["medida"] == "d" else "intervalo_diferenca_ab"
        estimativa = (
            "nan" if np.isnan(linha["estimativa"]) else desfecho.impresso(desfecho.publicado(linha["estimativa"]))
        )
        nota = f"em pp; estimativa {estimativa}; {linha['validas']} replicas validas; mesmas replicas dos 12; {DECISAO}"
        if linha["motivo"]:
            nota += f"; {linha['motivo']}"
        linhas.append(
            {
                "verificacao": VERIFICACAO,
                "modelo": f"{linha['modelo']}-{linha['linha_de_base']}",
                "medida": medida,
                "estado": estado,
                "valor": desfecho.limites_publicados(linha["inferior"], linha["superior"]),
                "nota": nota,
            }
        )
    return pd.DataFrame(linhas, columns=["verificacao", "modelo", "medida", "estado", "valor", "nota"])
