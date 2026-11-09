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
   intervalo de d, contando a direção da assimetria, "inconclusivo por instabilidade no tempo". As retiradas são do
   pacote 12; aqui a regra recebe as categorias delas, ou nada, e então diz que a estabilidade não foi avaliada.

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

FRONTEIRA = "Decimal(repr(float(x))) * 100, quantize(0.01, ROUND_HALF_EVEN), desigualdade estrita"
DUAS_CASAS = Decimal("0.01")
NAO_ESTIMAVEL, NAO_DEMONSTRADO, ASSIMETRIA, EQUIVALENCIA, INCONCLUSIVO, INSTABILIDADE = range(6)
ABAIXO, ACIMA, DENTRO, TOCA = range(4)  # índices de `[estabilidade] categorias`
SEM_ESTABILIDADE = "nao avaliada (pacote 12)"
MARCA_SEM_ESTABILIDADE = " [estabilidade não avaliada]"  # crítica do pacote 11, A1; sai quando o pacote 12 rodar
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


def conferir_manifesto(valores: dict) -> None:
    """Para se a fronteira, os seis desfechos, as quatro categorias (com a ordem), o acaso ou a margem do manifesto não
    forem os implementados aqui."""
    desfecho, estabilidade = valores["desfecho"], valores["estabilidade"]
    if desfecho["fronteira"] != FRONTEIRA:
        raise ValueError(f"[desfecho] fronteira {desfecho['fronteira']!r} fora da implementada ({FRONTEIRA!r})")
    if list(desfecho["desfechos"]) != DESFECHOS:
        raise ValueError(f"[desfecho] desfechos {desfecho['desfechos']} fora dos implementados {DESFECHOS}")
    if list(estabilidade["categorias"]) != CATEGORIAS:
        raise ValueError(f"[estabilidade] categorias {estabilidade['categorias']} fora das implementadas {CATEGORIAS}")
    if (desfecho["acaso"], desfecho["margem_pontos"]) != (ACASO, MARGEM):
        raise ValueError(f"[desfecho] acaso {desfecho['acaso']} e margem {desfecho['margem_pontos']} fora de 50 e 10")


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
) -> dict[str, str]:
    """Desfecho de um modelo pela regra do texto.

    `limites`: medida (`ab_alta`, `ab_baixa`, `d`) -> (inferior, superior), em fração, como em `intervalos.csv`.
    `sem_classe`: o motivo, se algum tipo de dia não tem as duas classes no teste (passo 1); vazio se tem.
    `categorias_retiradas`: a categoria do intervalo de d em cada retirada válida (pacote 12); `None` se o teste de
    estabilidade ainda não rodou. Devolve o desfecho (nome do manifesto), o passo que decidiu, a categoria de d, a
    direção da assimetria, o estado da estabilidade e os limites publicados.
    """
    nomes = valores["desfecho"]["desfechos"]
    linha = {"desfecho": "", "passo": "", "categoria_d": "", "direcao": "", "estabilidade": "", "motivo": ""}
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
    mudou = [c for c in categorias_retiradas if c != categoria]
    if mudou:
        estabilidade = f"{len(mudou)} de {len(categorias_retiradas)} retiradas mudam a categoria"
        return {**linha, "desfecho": nomes[INSTABILIDADE], "passo": "4", "estabilidade": estabilidade}
    estabilidade = f"nenhuma de {len(categorias_retiradas)} retiradas muda a categoria"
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
) -> pd.DataFrame:
    """Uma linha por modelo, na ordem de `tabela_intervalos`: o desfecho e o que o decidiu (`desfechos.csv`)."""
    conferir_manifesto(valores)
    linhas = []
    for modelo, parte in tabela_intervalos.groupby("modelo", sort=False):
        por_medida = parte.set_index("medida")
        limites = {
            m: (por_medida.loc[m, "inferior"], por_medida.loc[m, "superior"]) for m in ("ab_alta", "ab_baixa", "d")
        }
        retiradas = None if categorias_retiradas is None else categorias_retiradas[modelo]
        decisao = decidir(limites, valores, sem_classe=sem_classe[modelo], categorias_retiradas=retiradas)
        linhas.append({"modelo": modelo, **decisao})
    colunas = ["modelo", "desfecho", "passo", "categoria_d", "direcao", "estabilidade", "motivo"]
    colunas += [f"{m}_publicado" for m in ("ab_alta", "ab_baixa", "d")]
    return pd.DataFrame(linhas).reindex(columns=colunas).fillna("")


def texto_da_tabela(linha: dict | pd.Series) -> str:
    """A célula `desfecho` da tabela da medida: o nome, com a direção quando é assimetria, e a marca de que o passo 4
    não rodou quando é o caso (crítica do pacote 11, A1)."""
    texto = f"{linha['desfecho']} ({linha['direcao']})" if linha["direcao"] else str(linha["desfecho"])
    return texto + MARCA_SEM_ESTABILIDADE if linha["estabilidade"] == SEM_ESTABILIDADE else texto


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
