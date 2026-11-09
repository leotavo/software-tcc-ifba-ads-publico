"""Regra de decisão: um dos seis desfechos por modelo (RF22, RF36). Pacote 11.

Etapa B: lê só os intervalos já calculados (`intervalo.py`) e a presença das classes no teste; não treina e não
importa `modelos`. A regra é a de `3-1-desenho.tex` (decisão) e da Tabela de casos do Apêndice A, nesta ordem; entre
os passos que decidem, vale o primeiro:

1. um tipo de dia sem as duas classes no teste: "não estimável";
2. nenhum dos dois intervalos de AB inteiro acima de 50%: "acerto acima do acaso não demonstrado";
3. o intervalo de d decide: inteiro abaixo de -10 ou inteiro acima de +10 pontos, "assimetria acima de 10 pontos", com
   a direção; inteiro entre -10 e +10, sem tocá-los, "equivalência dentro da margem"; se tocar ou cruzar -10 ou +10,
   "inconclusivo frente à margem";
4. o teste de estabilidade só rebaixa o desfecho do passo 3: se alguma retirada de um ano mudar a categoria do
   intervalo de d, contando a direção da assimetria, "inconclusivo por instabilidade no tempo". Os intervalos das
   retiradas vêm de `intervalo.retiradas` (pacote 12); aqui saem a categoria de cada um, pelo valor publicado, e a
   comparação com o intervalo completo (`retiradas_com_categoria`, `retiradas.csv`). Retirada ignorada (RF37) não
   conta. **Lista vazia** (todas as retiradas ignoradas; decisão do autor, crítica do pacote 12, A3): o texto só rebaixa
   quando uma retirada muda a categoria, então o desfecho do passo 3 fica, com a estabilidade "nao avaliavel" e a marca
   "[estabilidade não avaliável]" na célula da tabela; com alguma retirada ignorada, mas não todas, a célula diz quantas
   ficaram válidas. O RF37 sozinho ignora no máximo 3 das 11 retiradas (se as quatro células tipo de dia x classe
   estivessem cada uma num ano só, o teste teria no máximo quatro anos com datas); a lista vazia só vem da extensão
   "sem réplica válida" de `intervalo.retiradas`.

**Fronteira** (`[desfecho] fronteira`; ADR-0013, item 13): cada limite vira `Decimal(repr(float(x))) * 100`,
arredondado a duas casas, ao par, e é comparado com desigualdade estrita: tocar um limite nunca conta como
ultrapassá-lo. O `float(x)` vem antes do `repr` porque `repr(np.float64(x))` não é um número. A tabela da medida
imprime esse mesmo `Decimal` (`limites_publicados`), com "-0.00" escrito "0.00".

**Extensão fora do texto** (crítica do pacote 11, A4): se o teste tem as duas classes, mas todas as réplicas foram
descartadas, não há intervalo para decidir; o desfecho é "não estimável", no passo próprio `1b`, com o motivo.
"""

import math
from decimal import ROUND_HALF_EVEN, Decimal

import pandas as pd

from avaliacao.estado import ALTA, BAIXA
from avaliacao.intervalo import IGNORADA, VALIDA

FRONTEIRA = "Decimal(repr(float(x))) * 100, quantize(0.01, ROUND_HALF_EVEN), desigualdade estrita"
DUAS_CASAS = Decimal("0.01")
NAO_ESTIMAVEL, NAO_DEMONSTRADO, ASSIMETRIA, EQUIVALENCIA, INCONCLUSIVO, INSTABILIDADE = range(6)
ABAIXO, ACIMA, DENTRO, TOCA = range(4)  # índices de `[estabilidade] categorias`
SEM_ESTABILIDADE = "nao avaliada"  # sem as retiradas: só fora do comando, que sempre as passa (pacote 12)
MARCA_SEM_ESTABILIDADE = " [estabilidade não avaliada]"  # crítica do pacote 11, A1
NAO_AVALIAVEL = "nao avaliavel"  # todas as retiradas ignoradas (lista vazia)
MARCA_NAO_AVALIAVEL = " [estabilidade não avaliável]"
MARCA_VALIDAS = " [{validas} de {total} retiradas válidas]"  # crítica do pacote 12, A3: alguma ignorada, nem todas
SEM_INTERVALO = "1b"  # crítica do pacote 11, A4: passo fora do texto
# Guardas (crítica do pacote 11, A6): a regra codificada acima depende da ordem e do conteúdo destas listas e números.
DESFECHOS = [
    "nao estimavel",
    "acerto acima do acaso nao demonstrado",
    "assimetria acima de 10 pontos",
    "equivalencia dentro da margem",
    "inconclusivo frente a margem",
    "inconclusivo por instabilidade no tempo",
]
CATEGORIAS = [
    "assimetria abaixo de -10",
    "assimetria acima de +10",
    "equivalencia dentro da margem",
    "inconclusivo frente a margem",
]
ACASO, MARGEM = 50.0, 10.0
GATILHO = "alguma retirada muda a categoria do intervalo de d, contando a direcao da assimetria"
EFEITO = "so rebaixa o desfecho dado pelo intervalo de d"


def conferir_manifesto(valores: dict) -> None:
    """Para se a fronteira, os seis desfechos, as quatro categorias (com a ordem), o acaso, a margem, o gatilho ou o
    efeito da estabilidade do manifesto não forem os implementados aqui."""
    desfecho, estabilidade = valores["desfecho"], valores["estabilidade"]
    if desfecho["fronteira"] != FRONTEIRA:
        raise ValueError(f"[desfecho] fronteira {desfecho['fronteira']!r} fora da implementada ({FRONTEIRA!r})")
    if list(desfecho["desfechos"]) != DESFECHOS:
        raise ValueError(f"[desfecho] desfechos {desfecho['desfechos']} fora dos implementados {DESFECHOS}")
    if list(estabilidade["categorias"]) != CATEGORIAS:
        raise ValueError(f"[estabilidade] categorias {estabilidade['categorias']} fora das implementadas {CATEGORIAS}")
    if (desfecho["acaso"], desfecho["margem_pontos"]) != (ACASO, MARGEM):
        raise ValueError(f"[desfecho] acaso {desfecho['acaso']} e margem {desfecho['margem_pontos']} fora de 50 e 10")
    if (estabilidade["gatilho"], estabilidade["efeito"]) != (GATILHO, EFEITO):
        raise ValueError(f"[estabilidade] gatilho e efeito fora dos implementados ({GATILHO!r}; {EFEITO!r})")


def publicado(x) -> Decimal:
    """O valor publicado de um limite em fração: pontos percentuais, duas casas, arredondamento ao par."""
    valor = float(x)
    if math.isnan(valor):
        raise ValueError("limite NaN não tem valor publicado")
    return (Decimal(repr(valor)) * 100).quantize(DUAS_CASAS, rounding=ROUND_HALF_EVEN)


def _impresso(valor: Decimal) -> str:
    """O `Decimal` publicado como texto; "-0.00" sai "0.00" (mesmo valor; crítica do pacote 11, A5)."""
    return str(abs(valor)) if valor == 0 else str(valor)


def _ponto(valor: float) -> Decimal:
    return Decimal(repr(float(valor)))


def categoria_de_d(inferior: Decimal, superior: Decimal, valores: dict) -> str:
    """Categoria do intervalo de d (passo 3), já em valores publicados: um nome de `[estabilidade] categorias`."""
    margem = _ponto(valores["desfecho"]["margem_pontos"])
    categorias = valores["estabilidade"]["categorias"]
    if inferior > superior:
        raise ValueError(f"intervalo de d invertido: [{inferior}; {superior}]")
    if superior < -margem:
        return categorias[ABAIXO]
    if inferior > margem:
        return categorias[ACIMA]
    if inferior > -margem and superior < margem:
        return categorias[DENTRO]
    return categorias[TOCA]


def decidir(
    limites: dict[str, tuple[float, float]] | None,
    valores: dict,
    *,
    sem_classe: str = "",
    categorias_retiradas: list[str] | None = None,
    ignoradas: int = 0,
) -> dict[str, str]:
    """Desfecho de um modelo pela regra do texto.

    `limites`: medida (`ab_alta`, `ab_baixa`, `d`) -> (inferior, superior), em fração, como em `intervalos.csv`.
    `sem_classe`: o motivo, se algum tipo de dia não tem as duas classes no teste (passo 1); vazio se tem.
    `categorias_retiradas`: a categoria do intervalo de d em cada retirada válida (pacote 12); `None` se o teste de
    estabilidade não rodou. `ignoradas`: quantas retiradas foram ignoradas (RF37), só para o texto. Devolve o
    desfecho (nome do manifesto), o passo que decidiu, a categoria de d, a direção da assimetria, o estado da
    estabilidade e os limites publicados.
    """
    nomes = valores["desfecho"]["desfechos"]
    linha = {"desfecho": "", "passo": "", "categoria_d": "", "direcao": "", "estabilidade": "", "motivo": ""}
    linha |= {"retiradas_validas": "", "retiradas_ignoradas": ""}
    if sem_classe:
        return {**linha, "desfecho": nomes[NAO_ESTIMAVEL], "passo": "1", "motivo": sem_classe}
    if limites is None or any(math.isnan(float(x)) for par in limites.values() for x in par):
        # Extensão fora do texto (crítica do pacote 11, A4): o teste tem as duas classes, mas nenhuma réplica as teve;
        # sem intervalo não há como decidir. Passo próprio, para não se confundir com o passo 1 do texto.
        motivo = "fora do texto: intervalo sem limites (todas as réplicas descartadas), com as duas classes no teste"
        return {**linha, "desfecho": nomes[NAO_ESTIMAVEL], "passo": SEM_INTERVALO, "motivo": motivo}
    pub = {medida: (publicado(inf), publicado(sup)) for medida, (inf, sup) in limites.items()}
    linha.update({f"{m}_publicado": f"{_impresso(inf)};{_impresso(sup)}" for m, (inf, sup) in pub.items()})
    acaso = _ponto(valores["desfecho"]["acaso"])
    if not (pub[f"ab_{ALTA}"][0] > acaso or pub[f"ab_{BAIXA}"][0] > acaso):
        return {**linha, "desfecho": nomes[NAO_DEMONSTRADO], "passo": "2"}
    categoria = categoria_de_d(*pub["d"], valores)
    categorias = valores["estabilidade"]["categorias"]
    linha["categoria_d"] = categoria
    if categoria in (categorias[ABAIXO], categorias[ACIMA]):
        desfecho, linha["direcao"] = nomes[ASSIMETRIA], categoria
    elif categoria == categorias[DENTRO]:
        desfecho = nomes[EQUIVALENCIA]
    else:
        desfecho = nomes[INCONCLUSIVO]
    if categorias_retiradas is None:
        return {**linha, "desfecho": desfecho, "passo": "3", "estabilidade": SEM_ESTABILIDADE}
    fora = sorted(set(categorias_retiradas) - set(categorias))
    if fora:
        raise ValueError(f"categorias de retirada fora de [estabilidade] categorias: {fora}")
    linha |= {"retiradas_validas": str(len(categorias_retiradas)), "retiradas_ignoradas": str(ignoradas)}
    if not categorias_retiradas:  # lista vazia: nenhuma retirada válida; o texto só rebaixa por mudança de categoria
        estabilidade = f"{NAO_AVALIAVEL}: nenhuma retirada valida ({ignoradas} ignoradas)"
        return {**linha, "desfecho": desfecho, "passo": "3", "estabilidade": estabilidade}
    ignoradas_ = f"; {ignoradas} ignoradas" if ignoradas else ""
    mudou = [c for c in categorias_retiradas if c != categoria]
    if mudou:
        estabilidade = f"{len(mudou)} de {len(categorias_retiradas)} retiradas mudam a categoria{ignoradas_}"
        return {**linha, "desfecho": nomes[INSTABILIDADE], "passo": "4", "estabilidade": estabilidade}
    estabilidade = f"nenhuma de {len(categorias_retiradas)} retiradas muda a categoria{ignoradas_}"
    return {**linha, "desfecho": desfecho, "passo": "3", "estabilidade": estabilidade}


def sem_classe_no_teste(previsoes: pd.DataFrame, coluna_estado: str) -> str:
    """Motivo do passo 1, se algum tipo de dia não tem as duas classes no teste de um modelo; vazio se tem as duas."""
    faltas = []
    for estado in (ALTA, BAIXA):
        presentes = set(previsoes.loc[previsoes[coluna_estado] == estado, "rotulo"].astype(int))
        if presentes != {0, 1}:
            faltas.append(f"{estado} com rótulos {sorted(presentes)}")
    return "tipo de dia sem as duas classes no teste: " + "; ".join(faltas) if faltas else ""


def desfechos(
    tabela_intervalos: pd.DataFrame,
    sem_classe: dict[str, str],
    valores: dict,
    categorias_retiradas: dict[str, list[str]] | None = None,
    ignoradas: dict[str, int] | None = None,
) -> pd.DataFrame:
    """Uma linha por modelo, na ordem de `tabela_intervalos`: o desfecho e o que o decidiu (`desfechos.csv`).

    `categorias_retiradas` e `ignoradas` saem de `categorias_por_modelo(retiradas_com_categoria(...))`."""
    conferir_manifesto(valores)
    linhas = []
    for modelo, parte in tabela_intervalos.groupby("modelo", sort=False):
        por_medida = parte.set_index("medida")
        limites = {
            m: (por_medida.loc[m, "inferior"], por_medida.loc[m, "superior"]) for m in ("ab_alta", "ab_baixa", "d")
        }
        retiradas = None if categorias_retiradas is None else categorias_retiradas[modelo]
        quantas = 0 if ignoradas is None else ignoradas[modelo]
        decisao = decidir(
            limites, valores, sem_classe=sem_classe[modelo], categorias_retiradas=retiradas, ignoradas=quantas
        )
        linhas.append({"modelo": modelo, **decisao})
    colunas = ["modelo", "desfecho", "passo", "categoria_d", "direcao", "estabilidade", "retiradas_validas"]
    colunas += ["retiradas_ignoradas", "motivo"]
    colunas += [f"{m}_publicado" for m in ("ab_alta", "ab_baixa", "d")]
    return pd.DataFrame(linhas).reindex(columns=colunas).fillna("")


def texto_da_tabela(linha: dict | pd.Series) -> str:
    """A célula `desfecho` da tabela da medida: o nome, com a direção quando é assimetria, e a marca quando o passo 4
    não rodou (crítica do pacote 11, A1), não teve retirada válida (lista vazia) ou teve alguma retirada ignorada
    (quantas ficaram válidas; crítica do pacote 12, A3)."""
    texto = f"{linha['desfecho']} ({linha['direcao']})" if linha["direcao"] else str(linha["desfecho"])
    if linha["estabilidade"] == SEM_ESTABILIDADE:
        return texto + MARCA_SEM_ESTABILIDADE
    if str(linha["estabilidade"]).startswith(NAO_AVALIAVEL):
        return texto + MARCA_NAO_AVALIAVEL
    ignoradas = int(linha.get("retiradas_ignoradas") or 0)
    if ignoradas:
        validas = int(linha["retiradas_validas"])
        return texto + MARCA_VALIDAS.format(validas=validas, total=validas + ignoradas)
    return texto


def limites_publicados(inferior, superior) -> str:
    """`inferior;superior` como a tabela imprime: o mesmo `Decimal` que a decisão compara; `nan;nan` sem limites."""
    if math.isnan(float(inferior)) or math.isnan(float(superior)):
        return "nan;nan"
    return f"{_impresso(publicado(inferior))};{_impresso(publicado(superior))}"


def colunas_da_tabela(
    tabela_intervalos: pd.DataFrame, replicas: pd.DataFrame, tabela_desfechos: pd.DataFrame, modelo: str
) -> dict[str, str | float]:
    """As colunas da Fase 3 na tabela da medida (RF16, RF22): os três intervalos como `inferior;superior` em pontos
    percentuais, duas casas (o `Decimal` que a decisão compara), a taxa de descarte e o desfecho. Os limites em fração,
    sem arredondar, ficam em `intervalos.csv`."""
    parte = tabela_intervalos[tabela_intervalos["modelo"] == modelo].set_index("medida")
    colunas: dict[str, str | float] = {
        f"intervalo_{medida}": limites_publicados(parte.loc[medida, "inferior"], parte.loc[medida, "superior"])
        for medida in ("ab_alta", "ab_baixa", "d")
    }
    colunas["descarte"] = float(replicas.loc[replicas["modelo"] == modelo, "taxa_descarte"].iloc[0])
    colunas["desfecho"] = texto_da_tabela(tabela_desfechos.set_index("modelo").loc[modelo])
    return colunas


def _par_publicado(inferior, superior) -> tuple[Decimal, Decimal] | None:
    """Os limites publicados de um intervalo, ou `None` se ele não tem limites."""
    if math.isnan(float(inferior)) or math.isnan(float(superior)):
        return None
    return publicado(inferior), publicado(superior)


def retiradas_com_categoria(
    tabela_retiradas: pd.DataFrame, tabela_intervalos: pd.DataFrame, valores: dict
) -> pd.DataFrame:
    """`retiradas.csv` (RF21, RF37): cada retirada de `intervalo.retiradas` com o intervalo de d publicado, a categoria
    dele e a do intervalo completo (as quatro de `[estabilidade] categorias`, contando a direção), se mudou, e a largura
    em pontos contra a do completo (ADR-0013, §6e, acréscimo d). Retirada ignorada fica sem categoria. A mudança só
    rebaixa o desfecho do passo 3 (`decidir`); nos outros passos, a linha é leitura."""
    completo = tabela_intervalos[tabela_intervalos["medida"] == "d"].set_index("modelo")
    linhas = []
    for linha in tabela_retiradas.to_dict("records"):
        par_completo = _par_publicado(*completo.loc[linha["modelo"], ["inferior", "superior"]])
        extra = dict.fromkeys(
            [
                "d_publicado",
                "categoria_d",
                "categoria_completo",
                "muda_categoria",
                "largura_pp",
                "largura_completo_pp",
                "largura_razao",
            ],
            "",
        )
        if par_completo is not None:
            extra["categoria_completo"] = categoria_de_d(*par_completo, valores)
            extra["largura_completo_pp"] = _impresso(par_completo[1] - par_completo[0])
        par = _par_publicado(linha["inferior_d"], linha["superior_d"]) if linha["situacao"] == VALIDA else None
        if par is not None:
            largura = par[1] - par[0]
            extra.update(
                {
                    "d_publicado": f"{_impresso(par[0])};{_impresso(par[1])}",
                    "categoria_d": categoria_de_d(*par, valores),
                    "largura_pp": _impresso(largura),
                }
            )
            if par_completo is not None:
                extra["muda_categoria"] = "sim" if extra["categoria_d"] != extra["categoria_completo"] else "nao"
                largura_completo = par_completo[1] - par_completo[0]
                if largura_completo > 0:
                    razao = (largura / largura_completo).quantize(DUAS_CASAS, rounding=ROUND_HALF_EVEN)
                    extra["largura_razao"] = str(razao)
        linhas.append({**linha, **extra})
    return pd.DataFrame(linhas)


def categorias_por_modelo(retiradas: pd.DataFrame) -> tuple[dict[str, list[str]], dict[str, int]]:
    """As categorias das retiradas válidas de cada modelo, na ordem dos anos, e quantas foram ignoradas (RF37): o que
    `desfechos` recebe."""
    categorias, ignoradas = {}, {}
    for modelo, parte in retiradas.groupby("modelo", sort=False):
        situacoes = set(parte["situacao"])
        if not situacoes <= {VALIDA, IGNORADA}:
            raise ValueError(f"{modelo}: situação de retirada fora de {{{VALIDA}, {IGNORADA}}}: {situacoes}")
        validas = parte[parte["situacao"] == VALIDA]
        if (validas["categoria_d"] == "").any():
            raise ValueError(f"{modelo}: retirada válida sem categoria")
        categorias[modelo] = list(validas.sort_values("ano_retirado")["categoria_d"])
        ignoradas[modelo] = int((parte["situacao"] == IGNORADA).sum())
    return categorias, ignoradas
