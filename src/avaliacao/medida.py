"""Medida (RF15, RF16) e escolha da configuração (RF13), a partir das previsões gravadas.

Etapa B: lê só previsões; não treina e não importa `modelos`. As acurácias ficam em fração (0 a 1); multiplicadas por
100, dão os pontos do texto. A desigualdade da regra de desfecho, em duas casas, é do pacote 11.
"""

import numpy as np
import pandas as pd

from avaliacao.estado import ALTA, BAIXA


def acuracia_balanceada(rotulo, previsao) -> float:
    """Média do acerto em cada classe ("não sobe" = 0, "sobe" = 1). Para se faltar uma das classes no rótulo."""
    rotulo = np.asarray(rotulo, dtype=int)
    previsao = np.asarray(previsao, dtype=int)
    if rotulo.shape != previsao.shape:
        raise ValueError(f"rótulo com {rotulo.shape} e previsão com {previsao.shape}")
    presentes = set(np.unique(rotulo).tolist())
    if presentes != {0, 1}:
        raise ValueError(f"acurácia balanceada indefinida: rótulos presentes {sorted(presentes)}")
    return float(np.mean([(previsao[rotulo == classe] == classe).mean() for classe in (0, 1)]))


def medida_por_estado(previsoes: pd.DataFrame, coluna_estado: str) -> dict[str, float | int]:
    """AB nos dias de alta e nos de baixa, cada uma na matriz conjunta de todos os ativo-dias do tipo, e d.

    d = AB nos dias de baixa menos AB nos dias de alta (`[medida] d`). Traz também a distância de cada AB a 50%, o
    número de ativo-dias e a taxa-base ("sobe") de cada tipo de dia, que a tabela da medida publica (RF16).
    """
    estados = set(previsoes[coluna_estado].unique())
    if not estados <= {ALTA, BAIXA}:
        raise ValueError(f"estado fora de {{alta, baixa}}: {sorted(estados - {ALTA, BAIXA})}")
    linha: dict[str, float | int] = {}
    for estado in (ALTA, BAIXA):
        parte = previsoes[previsoes[coluna_estado] == estado]
        linha[f"ab_{estado}"] = acuracia_balanceada(parte["rotulo"], parte["previsao"])
        linha[f"distancia_50_{estado}"] = linha[f"ab_{estado}"] - 0.5
        linha[f"ativo_dias_{estado}"] = len(parte)
        linha[f"taxa_base_{estado}"] = float(parte["rotulo"].mean())
    linha["d"] = linha[f"ab_{BAIXA}"] - linha[f"ab_{ALTA}"]
    return linha


def _conferir_validacoes(
    previsoes: pd.DataFrame, parametro: str, teste_inicio: pd.Timestamp, anos: list[int], sementes=None
) -> None:
    """T8 e forma: nenhuma data ou fim de rótulo no teste; cada tentativa com exatamente as validações do manifesto.

    Com `sementes`, cada tentativa tem exatamente essas sementes, cada uma com as validações; sem elas, nenhuma linha
    tem semente."""
    datas = pd.to_datetime(previsoes["data"])
    fins = pd.to_datetime(previsoes["fim_rotulo"])
    if (datas >= teste_inicio).any() or (fins >= teste_inicio).any():
        raise RuntimeError(f"previsão de validação com data ou fim de rótulo a partir de {teste_inicio.date()}")
    esperadas = {f"V{ano}" for ano in anos}
    for valor, parte in previsoes.groupby(parametro, sort=False):
        if set(parte["janela"]) != esperadas:
            raise ValueError(
                f"tentativa {valor} com validações {sorted(set(parte['janela']))}; esperado {sorted(esperadas)}"
            )
        if sementes is None:
            if "semente" in parte and parte["semente"].notna().any():
                raise ValueError(f"tentativa {valor} com sementes, num modelo que não sorteia")
            continue
        if parte["semente"].isna().any() or set(parte["semente"]) != set(sementes):
            raise ValueError(f"tentativa {valor} com sementes {sorted(set(parte['semente']))}; esperado {sementes}")
        for semente, da_semente in parte.groupby("semente", sort=False):
            if set(da_semente["janela"]) != esperadas:
                raise ValueError(f"tentativa {valor}, semente {semente}, sem as validações {sorted(esperadas)}")
        conferir_mesmas_linhas(parte, ["janela", "data", "ativo", "rotulo"], f"tentativa {valor}")


def conferir_mesmas_linhas(previsoes: pd.DataFrame, colunas: list[str], onde: str) -> None:
    """Para se alguma semente não tem o mesmo multiconjunto de linhas (`colunas`) que a primeira (pendência P3).

    Todas as sementes saem das mesmas linhas do painel; só a previsão muda. Com as mesmas linhas, a média das AB por
    semente é igual à razão das somas, porque cada classe tem o mesmo tamanho em todas as sementes. Semente com linha a
    menos ou rótulo trocado quebraria essa igualdade sem aviso.
    """
    colunas = [
        coluna for coluna in colunas if coluna in previsoes
    ]  # previsões sintéticas dos testes podem não ter `ativo`
    referencia = None
    for semente, parte in previsoes.groupby("semente", sort=True):
        linhas = parte[colunas].astype(str).value_counts().sort_index()
        if referencia is None:
            referencia = linhas
        elif not linhas.equals(referencia):
            raise ValueError(f"{onde}: semente {semente} com linhas diferentes das da primeira semente")


def ab_das_validacoes_por_semente(
    previsoes: pd.DataFrame, parametro: str, teste_inicio: pd.Timestamp, anos: list[int], sementes=None
) -> pd.DataFrame:
    """AB global de cada tentativa em cada validação, média simples dos anos, uma linha por semente (RF13, RF14).

    Sem `sementes` (logística e GB), uma linha por tentativa, com `semente` vazia. Para nos mesmos casos que
    `ab_das_validacoes`.
    """
    _conferir_validacoes(previsoes, parametro, teste_inicio, anos, sementes)
    chaves = [parametro] if sementes is None else [parametro, "semente"]
    por_ano = previsoes.groupby([*chaves, "janela"], sort=False).apply(
        lambda parte: acuracia_balanceada(parte["rotulo"], parte["previsao"]), include_groups=False
    )
    tabela = por_ano.groupby(level=list(range(len(chaves))), sort=False).mean().rename("ab").reset_index()
    if sementes is None:
        tabela.insert(1, "semente", pd.array([None] * len(tabela), dtype="Int64"))
    return tabela


def ab_das_validacoes(
    previsoes: pd.DataFrame, parametro: str, teste_inicio: pd.Timestamp, anos: list[int], sementes=None
) -> pd.DataFrame:
    """AB global de cada tentativa em cada validação e a média simples delas (`[selecao] ab`, RF13).

    A AB é a do ano, sobre todos os dias juntos; a média é simples entre os anos de `[periodos] validacao`. Com
    `sementes` (árvore e RF), o valor da tentativa é a média das AB por semente (`[sementes] agregacao`): como cada
    semente tem os mesmos anos, a média das sementes e a dos anos comutam. Para se alguma previsão ou fim de rótulo
    cai no período de teste (T8), se falta ou sobra validação, ou se falta ou sobra semente.
    """
    por_semente = ab_das_validacoes_por_semente(previsoes, parametro, teste_inicio, anos, sementes)
    return por_semente.groupby(parametro, sort=False)["ab"].mean().reset_index()


def media_dos_tipos(previsoes: pd.DataFrame, parametro: str, coluna_estado: str) -> pd.DataFrame:
    """Verificação do RF24: média das AB dos dois tipos de dia, por tentativa, na média das validações.

    Com a coluna `semente` preenchida (árvore e RF), a média corre sobre sementes e validações juntas, o que dá a média
    das sementes, porque cada semente tem as mesmas validações. Roda depois da escolha e nunca a para: se um tipo de
    dia fica sem uma das classes numa validação, a média dessa tentativa sai NaN e o motivo vai na coluna `motivo`.
    """
    chaves = ["janela"]
    if "semente" in previsoes and previsoes["semente"].notna().any():
        chaves = ["semente", "janela"]
    linhas = []
    for valor, tentativa in previsoes.groupby(parametro, sort=False):
        medias, motivos = [], []
        for chave, parte in tentativa.groupby(chaves, sort=False):
            try:
                tipos = medida_por_estado(parte, coluna_estado)
            except ValueError as erro:
                motivos.append(f"{'/'.join(map(str, chave))}: {erro}")
                continue
            medias.append((tipos[f"ab_{ALTA}"] + tipos[f"ab_{BAIXA}"]) / 2)
        linhas.append(
            {
                parametro: valor,
                "ab_media_tipos": float(np.mean(medias)) if not motivos else float("nan"),
                "motivo": "; ".join(motivos),
            }
        )
    return pd.DataFrame(linhas)


def escolher(medias: pd.DataFrame, parametro: str, grade: list, coluna: str = "ab") -> float | None:
    """Configuração de maior média; em empate exato, a primeira na ordem da grade (`[selecao] criterio`).

    Devolve None se alguma média é NaN (só ocorre na verificação do RF24, que não decide nada).
    """
    if sorted(medias[parametro].tolist()) != sorted(grade):
        raise ValueError(f"tentativas {medias[parametro].tolist()} diferem da grade {grade}")
    ordem = medias.set_index(parametro).loc[grade, coluna]
    if ordem.isna().any():
        return None
    return grade[int(np.flatnonzero(ordem.to_numpy() == ordem.max())[0])]


def _parametro(grade_modelo: dict) -> str:
    """O único campo da grade com lista: a regra de `modelos.parametro_da_grade`, repetida porque a etapa B não
    importa `modelos`."""
    listas = [nome for nome, valor in grade_modelo.items() if isinstance(valor, list)]
    if len(listas) != 1:
        raise ValueError(f"a grade precisa de exatamente um parâmetro com lista; veio {listas}")
    return listas[0]


def selecionar_modelos(previsoes: pd.DataFrame, valores: dict, coluna_estado: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Escolha da configuração de cada um dos quatro modelos (RF13) e a verificação do RF24, modelo a modelo.

    Devolve a tabela da seleção, uma linha por tentativa (modelo, parâmetro, valor, AB média, média dos tipos, motivo,
    escolhida e escolhida pelos tipos), e a AB das validações por semente. O número de linhas da seleção é o de
    tentativas (RF30); para se diferir da soma das grades. A ordem dos modelos é a de `[grade.*]` no manifesto.
    """
    teste_inicio = pd.Timestamp(f"{valores['periodos']['teste_inicio']}-01-01")
    anos = valores["periodos"]["validacao"]
    modelos = list(valores["grade"])
    if set(previsoes["modelo"]) != set(modelos):
        raise ValueError(f"modelos {sorted(set(previsoes['modelo']))}; esperado {modelos}")
    tabelas, por_semente = [], []
    for modelo in modelos:
        parametro = _parametro(valores["grade"][modelo])
        grade = valores["grade"][modelo][parametro]
        parte = previsoes[previsoes["modelo"] == modelo]
        if not all(any(v == g for g in grade) for v in parte["valor"].unique()):
            raise ValueError(f"{modelo}: tentativas {sorted(parte['valor'].unique())} diferem da grade {grade}")
        # O valor volta ao da grade (3, e não 3.0, se a coluna veio de um CSV ou de modelos juntos).
        parte = parte.assign(
            valor=parte["valor"]
            .map({v: next(g for g in grade if g == v) for v in parte["valor"].unique()})
            .astype(object)
        )
        if set(parte["parametro"]) != {parametro}:
            raise ValueError(f"{modelo}: parâmetro {sorted(set(parte['parametro']))}; esperado {parametro}")
        sementes = valores["sementes"]["modelos"] if modelo in valores["sementes"]["aplica_a"] else None
        semente = ab_das_validacoes_por_semente(parte, "valor", teste_inicio, anos, sementes)
        medias = semente.groupby("valor", sort=False)["ab"].mean().reset_index()
        escolha = escolher(medias, "valor", grade)
        tipos = media_dos_tipos(parte, "valor", coluna_estado)
        escolha_tipos = escolher(tipos, "valor", grade, "ab_media_tipos")
        tabela = medias.merge(tipos, on="valor").set_index("valor").loc[grade].reset_index()
        tabela["valor"] = tabela["valor"].astype(object)  # a profundidade 3 não vira 3.0 ao juntar com o C
        tabela.insert(0, "modelo", modelo)
        tabela.insert(1, "parametro", parametro)
        tabela["escolhida"] = [valor == escolha for valor in tabela["valor"]]
        tabela["escolhida_tipos"] = [escolha_tipos is not None and valor == escolha_tipos for valor in tabela["valor"]]
        tabelas.append(tabela)
        por_semente.append(
            semente.assign(modelo=modelo, valor=semente["valor"].astype(object))[["modelo", "valor", "semente", "ab"]]
        )
    selecao = pd.concat(tabelas, ignore_index=True)
    # RF30 (crítica do pacote 8, A5): conta os pares (modelo, valor) que de fato têm previsões, e não as linhas da
    # tabela, que saem da grade. Os dois números têm de bater; o contado vai para a mensagem da tag.
    rodaram = len(previsoes[["modelo", "valor"]].astype(str).drop_duplicates())
    total = sum(len(valores["grade"][m][_parametro(valores["grade"][m])]) for m in modelos)
    if rodaram != total:
        raise RuntimeError(f"{rodaram} tentativas com previsões; a soma das grades dá {total}")
    selecao.attrs["tentativas"] = rodaram
    return selecao, pd.concat(por_semente, ignore_index=True)


def contagens_por_semente(previsoes: pd.DataFrame, coluna_estado: str) -> pd.DataFrame:
    """Acertos e total por modelo, valor, semente, data, tipo de dia e classe verdadeira (insumo do pacote 10).

    Cada data vira as contagens da matriz de confusão de cada tipo de dia, por semente (árvore e RF) ou com a semente
    vazia (logística e GB). A AB de uma semente sai dessas contagens somadas (`ab_das_contagens`); a de árvore e RF é a
    média das AB por semente, e não a razão das somas (`[sementes] agregacao`).
    """
    chaves = ["modelo", "valor", "semente", "data", coluna_estado, "rotulo"]
    for (modelo, valor), parte in previsoes.groupby(["modelo", "valor"], sort=False):
        if parte["semente"].notna().any():
            conferir_mesmas_linhas(parte, ["janela", "data", "ativo", "rotulo", coluna_estado], f"{modelo} {valor}")
    acerto = (previsoes["previsao"] == previsoes["rotulo"]).astype(int)
    agrupado = previsoes.assign(acerto=acerto).groupby(chaves, sort=True, dropna=False)["acerto"]
    return agrupado.agg(acertos="sum", total="size").reset_index().rename(columns={coluna_estado: "estado"})


def ab_das_contagens(contagens: pd.DataFrame) -> dict[str, float]:
    """AB de cada tipo de dia a partir das contagens de uma só semente (ou de um modelo sem semente), e d."""
    if len(contagens[["modelo", "valor", "semente"]].drop_duplicates()) != 1:
        raise ValueError("ab_das_contagens recebe as contagens de uma só combinação de modelo, valor e semente")
    soma = contagens.groupby(["estado", "rotulo"])[["acertos", "total"]].sum()
    linha = {}
    for estado in (ALTA, BAIXA):
        if not {(estado, 0), (estado, 1)} <= set(soma.index):
            raise ValueError(f"acurácia balanceada indefinida: {estado} sem uma das classes")
        taxas = [soma.loc[(estado, c), "acertos"] / soma.loc[(estado, c), "total"] for c in (0, 1)]
        linha[f"ab_{estado}"] = float(np.mean(taxas))
    linha["d"] = linha[f"ab_{BAIXA}"] - linha[f"ab_{ALTA}"]
    return linha
