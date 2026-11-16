"""Medida (RF15 a RF18, RF23, RF27, RF39, RF40) e escolha da configuração (RF13), a partir das previsões gravadas.

Etapa B: lê só previsões; não treina e não importa `modelos`. As acurácias ficam em fração (0 a 1); multiplicadas por
100, dão os pontos do texto. A desigualdade da regra de desfecho, em duas casas, mora em `desfecho.py`.
"""

import numpy as np
import pandas as pd

from avaliacao.estado import ALTA, BAIXA


class ClasseAusente(ValueError):
    """AB ou AUC indefinida porque falta uma das classes no recorte (crítica do pacote 11, A3: a tolerância do
    "não estimável" captura por tipo, não pela mensagem)."""


def acuracia_balanceada(rotulo, previsao) -> float:
    """Média do acerto em cada classe ("não sobe" = 0, "sobe" = 1). Para se faltar uma das classes no rótulo."""
    rotulo = np.asarray(rotulo, dtype=int)
    previsao = np.asarray(previsao, dtype=int)
    if rotulo.shape != previsao.shape:
        raise ValueError(f"rótulo com {rotulo.shape} e previsão com {previsao.shape}")
    presentes = set(np.unique(rotulo).tolist())
    if presentes != {0, 1}:
        raise ClasseAusente(f"acurácia balanceada indefinida: rótulos presentes {sorted(presentes)}")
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
    vazia (logística e GB); a coluna `semente` traz a semente do manifesto (`semente_manifesto`, quando existe), que
    identifica a execução entre as janelas. A AB de uma semente sai dessas contagens somadas (`ab_das_contagens`); a
    de árvore e RF é a média das AB por semente, e não a razão das somas (`[sementes] agregacao`).
    """
    previsoes = previsoes.assign(semente=_execucoes(previsoes))  # a do manifesto (crítica do pacote 9, A1)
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
            raise ClasseAusente(f"acurácia balanceada indefinida: {estado} sem uma das classes")
        taxas = [soma.loc[(estado, c), "acertos"] / soma.loc[(estado, c), "total"] for c in (0, 1)]
        linha[f"ab_{estado}"] = float(np.mean(taxas))
    linha["d"] = linha[f"ab_{BAIXA}"] - linha[f"ab_{ALTA}"]
    return linha


# Pacote 9 (Fase 2): medida das 22 janelas dos quatro modelos, sem intervalo. Árvore e RF entram com dez sementes; cada
# número é calculado semente a semente e depois promediado (`[sementes] agregacao`).
COLUNAS_DA_LINHA = ["janela", "data", "ativo", "rotulo"]


def _execucoes(previsoes: pd.DataFrame) -> pd.Series:
    """Identificador da execução de cada linha: a semente do manifesto (`semente_manifesto`), não a usada no treino.

    Até a -v1, a semente do treino no teste era a do manifesto mais o índice da janela: a execução k usava k na J00 e
    k + 21 na J21, e agrupar pela semente do treino misturaria execuções (crítica do pacote 9, A1). Desde o pacote 16
    (G1), as duas são iguais; o agrupamento segue pela do manifesto. Previsões
    sem a coluna (as da validação do pacote 8 e as dos testes sintéticos antigos) usam a própria semente, que na
    validação é a do manifesto.
    """
    if "semente_manifesto" in previsoes:
        return previsoes["semente_manifesto"]
    if "semente" in previsoes:
        return previsoes["semente"]
    return pd.Series(pd.NA, index=previsoes.index, dtype="Int64")


def _por_semente(previsoes: pd.DataFrame, onde: str, coluna_estado: str) -> list[pd.DataFrame]:
    """As previsões de um modelo, uma parte por execução (semente do manifesto); uma só parte se o modelo não sorteia.

    Para se a execução vier parcialmente vazia, se alguma janela não tiver o mesmo conjunto de execuções que as outras,
    ou se alguma execução tiver linhas diferentes das da primeira (`conferir_mesmas_linhas`, pendência P3 do pacote 8):
    só assim ativo-dias e taxa-base são os mesmos em toda execução.
    """
    execucao = _execucoes(previsoes)
    if execucao.isna().all():
        return [previsoes]
    if execucao.isna().any():
        raise ValueError(f"{onde}: coluna da semente parcialmente vazia")
    marcadas = previsoes.assign(semente=execucao)
    if "janela" in marcadas:
        conjuntos = marcadas.groupby("janela", sort=False)["semente"].agg(lambda c: tuple(sorted(set(c))))
        if conjuntos.nunique() != 1:
            raise ValueError(f"{onde}: janelas com conjuntos de sementes diferentes: {conjuntos.to_dict()}")
    conferir_mesmas_linhas(marcadas, [*COLUNAS_DA_LINHA, coluna_estado], onde)
    return [parte for _, parte in marcadas.groupby("semente", sort=True)]


def conferir_sementes_do_teste(previsoes: pd.DataFrame, valores: dict) -> None:
    """Para se algum modelo de `[sementes] aplica_a` não tiver, em cada janela, exatamente as sementes do manifesto
    (`semente_manifesto`), ou se a semente do treino não for a do manifesto (G1, pacote 16: sem somar o índice da
    janela); ou se outro modelo tiver semente (crítica do pacote 9, A1)."""
    sementes = sorted(valores["sementes"]["modelos"])
    for (modelo, janela), parte in previsoes.groupby(["modelo", "janela"], sort=False):
        manifesto_ = parte["semente_manifesto"]
        if modelo not in valores["sementes"]["aplica_a"]:
            if parte["semente"].notna().any() or manifesto_.notna().any():
                raise ValueError(f"{modelo} {janela}: semente num modelo que não sorteia")
            continue
        if manifesto_.isna().any() or sorted(set(manifesto_)) != sementes:
            raise ValueError(f"{modelo} {janela}: sementes do manifesto {sorted(set(manifesto_.dropna()))}")
        if not (parte["semente"] == manifesto_).all():
            raise ValueError(f"{modelo} {janela}: semente do treino diferente da do manifesto")


def _modelos_em_ordem(previsoes: pd.DataFrame) -> list[str]:
    return list(dict.fromkeys(previsoes["modelo"]))


def medida_do_modelo(previsoes: pd.DataFrame, coluna_estado: str) -> dict[str, float | int | str]:
    """Linha da tabela da medida (RF14, RF15, RF16) para as previsões de teste de um modelo.

    AB de cada tipo de dia e d: média dos valores por semente; a distância a 50% sai dessa média. Ativo-dias e
    taxa-base são os da primeira semente (iguais em todas, por `_por_semente`). Com sementes, a amplitude (máximo menos
    mínimo) e o desvio-padrão amostral de d entre elas (`ddof=1`, Apêndice A; crítica do pacote 9, A3). Os dois
    descrevem só essas dez execuções e não são erro-padrão (`3-1-desenho.tex`). Sem sementes, ficam vazios.
    """
    if previsoes["modelo"].nunique() != 1:
        raise ValueError(f"medida_do_modelo recebe um modelo; vieram {sorted(set(previsoes['modelo']))}")
    partes = _por_semente(previsoes, str(previsoes["modelo"].iloc[0]), coluna_estado)
    por_semente = [medida_por_estado(parte, coluna_estado) for parte in partes]
    linha: dict[str, float | int | str] = dict(por_semente[0])
    for chave in (f"ab_{ALTA}", f"ab_{BAIXA}", "d"):
        linha[chave] = float(np.mean([m[chave] for m in por_semente]))
    for estado in (ALTA, BAIXA):
        linha[f"distancia_50_{estado}"] = linha[f"ab_{estado}"] - 0.5
    ds = np.array([m["d"] for m in por_semente])
    com_sementes = len(partes) > 1
    linha["d_amplitude_sementes"] = float(ds.max() - ds.min()) if com_sementes else ""
    linha["d_dp_sementes"] = float(ds.std(ddof=1)) if com_sementes else ""
    return linha


def medida_nao_estimavel(previsoes: pd.DataFrame, coluna_estado: str) -> dict[str, float | int | str]:
    """Linha da tabela da medida de um modelo com um tipo de dia sem as duas classes no teste (pacote 11, passo 1).

    AB, distância a 50% e d ficam NaN (não há acurácia balanceada); ativo-dias e taxa-base saem da primeira execução,
    como em `medida_do_modelo`; amplitude e DP de d entre sementes ficam vazios.
    """
    if previsoes["modelo"].nunique() != 1:
        raise ValueError(f"medida_nao_estimavel recebe um modelo; vieram {sorted(set(previsoes['modelo']))}")
    primeira = _por_semente(previsoes, str(previsoes["modelo"].iloc[0]), coluna_estado)[0]
    linha: dict[str, float | int | str] = {}
    for estado in (ALTA, BAIXA):
        do_tipo = primeira[primeira[coluna_estado] == estado]
        linha[f"ab_{estado}"] = float("nan")
        linha[f"distancia_50_{estado}"] = float("nan")
        linha[f"ativo_dias_{estado}"] = len(do_tipo)
        linha[f"taxa_base_{estado}"] = float(do_tipo["rotulo"].mean()) if len(do_tipo) else float("nan")
    linha["d"] = float("nan")
    linha["d_amplitude_sementes"] = ""
    linha["d_dp_sementes"] = ""
    return linha


def _medida_ou_motivo(partes: list[pd.DataFrame], coluna_estado: str) -> dict[str, float | str]:
    """AB de cada tipo de dia e d, média das sementes; se um tipo de dia fica sem uma classe, NaN e o motivo."""
    try:
        por_semente = [medida_por_estado(parte, coluna_estado) for parte in partes]
    except ValueError as erro:
        vazio = {f"ab_{ALTA}": float("nan"), f"ab_{BAIXA}": float("nan"), "d": float("nan")}
        return {**vazio, "motivo": str(erro)}
    linha = {chave: float(np.mean([m[chave] for m in por_semente])) for chave in (f"ab_{ALTA}", f"ab_{BAIXA}", "d")}
    return {**linha, "motivo": ""}


def tabela_por_ativo(previsoes: pd.DataFrame, coluna_estado: str) -> pd.DataFrame:
    """Tabela por ativo (RF17): d e AB de cada tipo de dia de cada modelo em cada ativo, média das sementes.

    Descritiva: não muda o desfecho (`3-1-desenho.tex`). Ativo sem uma das classes num tipo de dia sai com NaN e o
    motivo, sem parar a execução. Traz os ativo-dias e a taxa-base de cada tipo de dia do ativo.
    """
    linhas = []
    for modelo in _modelos_em_ordem(previsoes):
        do_modelo = previsoes[previsoes["modelo"] == modelo]
        for ativo in dict.fromkeys(do_modelo["ativo"]):
            partes = _por_semente(do_modelo[do_modelo["ativo"] == ativo], f"{modelo} {ativo}", coluna_estado)
            primeira = partes[0]
            contagem = {}
            for estado in (ALTA, BAIXA):
                do_tipo = primeira[primeira[coluna_estado] == estado]
                contagem[f"ativo_dias_{estado}"] = len(do_tipo)
                contagem[f"taxa_base_{estado}"] = float(do_tipo["rotulo"].mean()) if len(do_tipo) else float("nan")
            linhas.append({"modelo": modelo, "ativo": ativo, **_medida_ou_motivo(partes, coluna_estado), **contagem})
    return pd.DataFrame(linhas)


def _ab_ou_motivo(partes: list[pd.DataFrame], rotulo_do_recorte: str) -> tuple[float, str]:
    """Média das AB por semente de um recorte; NaN e o motivo se o recorte ficar sem uma das classes."""
    try:
        return float(np.mean([acuracia_balanceada(p["rotulo"], p["previsao"]) for p in partes])), ""
    except ValueError as erro:
        return float("nan"), f"{rotulo_do_recorte}: {erro}"


def ab_por_janela(previsoes: pd.DataFrame, coluna_estado: str) -> pd.DataFrame:
    """AB por janela (RF27), só no repositório: AB global da janela e a de cada tipo de dia, média das sementes.

    Janela em que um recorte fica sem uma das classes (ou sem dias) sai com NaN nele e o motivo, sem parar.
    """
    linhas = []
    for modelo in _modelos_em_ordem(previsoes):
        do_modelo = previsoes[previsoes["modelo"] == modelo]
        for janela in dict.fromkeys(do_modelo["janela"]):
            partes = _por_semente(do_modelo[do_modelo["janela"] == janela], f"{modelo} {janela}", coluna_estado)
            linha: dict = {"modelo": modelo, "janela": janela, "ativo_dias": len(partes[0])}
            linha["ab"], motivo = _ab_ou_motivo(partes, "janela")
            motivos = [motivo] if motivo else []
            for estado in (ALTA, BAIXA):
                do_tipo = [p[p[coluna_estado] == estado] for p in partes]
                linha[f"ab_{estado}"], motivo = _ab_ou_motivo(do_tipo, estado)
                linha[f"ativo_dias_{estado}"] = len(do_tipo[0])
                motivos += [motivo] if motivo else []
            linha["motivo"] = "; ".join(motivos)
            linhas.append(linha)
    return pd.DataFrame(linhas)


def precisao_recall(rotulo, previsao) -> dict[str, float]:
    """Precisão e *recall* da classe "sobe" (1). Precisão sem nenhum "sobe" previsto, ou *recall* sem nenhum "sobe"
    verdadeiro, sai NaN (não para: é nota descritiva)."""
    rotulo = np.asarray(rotulo, dtype=int)
    previsao = np.asarray(previsao, dtype=int)
    acertos = int(((previsao == 1) & (rotulo == 1)).sum())
    previstos, verdadeiros = int((previsao == 1).sum()), int((rotulo == 1).sum())
    return {
        "precisao": acertos / previstos if previstos else float("nan"),
        "recall": acertos / verdadeiros if verdadeiros else float("nan"),
    }


def nota_precisao_recall(previsoes: pd.DataFrame, coluna_estado: str) -> pd.DataFrame:
    """Nota de precisão e *recall* de "sobe" (RF18), com a taxa-base ao lado, média das sementes.

    Linha `todos` (matriz conjunta de todos os ativo-dias de teste, a do texto) e uma por tipo de dia, que só
    descreve. A taxa-base é a fração de "sobe" verdadeiro, igual em todas as sementes.
    """
    linhas = []
    for modelo in _modelos_em_ordem(previsoes):
        partes = _por_semente(previsoes[previsoes["modelo"] == modelo], modelo, coluna_estado)
        for recorte in ("todos", ALTA, BAIXA):
            escolhidas = [p if recorte == "todos" else p[p[coluna_estado] == recorte] for p in partes]
            medidas = [precisao_recall(p["rotulo"], p["previsao"]) for p in escolhidas]
            linhas.append(
                {
                    "modelo": modelo,
                    "recorte": recorte,
                    "precisao": float(np.mean([m["precisao"] for m in medidas])),
                    "recall": float(np.mean([m["recall"] for m in medidas])),
                    "taxa_base": float(escolhidas[0]["rotulo"].mean()),
                    "ativo_dias": len(escolhidas[0]),
                }
            )
    return pd.DataFrame(linhas)


def auc(rotulo, escore) -> float:
    """Área sob a curva ROC pela estatística de Mann-Whitney, com postos médios nos empates (RF40).

    Feita com NumPy e pandas, para a etapa B não depender do scikit-learn. Para se faltar uma das classes.
    """
    rotulo = np.asarray(rotulo, dtype=int)
    escore = np.asarray(escore, dtype=float)
    if rotulo.shape != escore.shape:
        raise ValueError(f"rótulo com {rotulo.shape} e escore com {escore.shape}")
    positivos, negativos = int((rotulo == 1).sum()), int((rotulo == 0).sum())
    if not positivos or not negativos or positivos + negativos != len(rotulo):
        raise ClasseAusente(f"AUC indefinida: {positivos} 'sobe' e {negativos} 'não sobe'")
    if np.isnan(escore).any():
        raise ValueError("AUC com escore ausente")
    postos = pd.Series(escore).rank(method="average").to_numpy()
    return float((postos[rotulo == 1].sum() - positivos * (positivos + 1) / 2) / (positivos * negativos))


def _python(valor):
    """O valor da grade como tipo do Python (0.1, e não np.float64(0.1)), para o `repr` gravado."""
    return valor.item() if isinstance(valor, np.generic) else valor


def _indefinida(calculo, *argumentos):
    """O resultado de `calculo`, ou (None, motivo) se a AB ou a AUC ficam indefinidas por falta de uma classe.

    Só `ClasseAusente` vira motivo (pacote 11: o modelo "não estimável" segue até o desfecho); outro erro para.
    """
    try:
        return calculo(*argumentos), ""
    except ClasseAusente as erro:
        return None, str(erro)


def verificacoes(
    teste: pd.DataFrame,
    linha_de_base: pd.DataFrame,
    selecao: pd.DataFrame,
    coluna_estado: str,
    referencia: str,
) -> pd.DataFrame:
    """Leituras descritivas da Fase 2, fora dos 12 intervalos, em formato longo (`verificacoes.csv`).

    - RF23: AB de cada tipo de dia e d de cada modelo sem o ativo `referencia` (BOVA11).
    - RF24: a configuração que a média das AB de cada tipo de dia escolheria nas validações, ao lado da escolhida.
    - RF39: AB e d da linha de base que prevê pela taxa-base de cada ativo no treino da janela, nos dois cortes
      (`parametro`), e a AUC do escore dela por tipo de dia, que não depende do corte; não muda o N1.
    - RF40: taxa de "sobe" prevista e AUC de cada modelo em cada tipo de dia, das mesmas previsões.
    Valores numéricos em `valor`; a escolha do RF24 vai como texto (`repr` do valor da grade). Recorte sem uma das
    classes num tipo de dia sai com NaN e o motivo na `nota`, sem parar (pacote 11).
    """
    linhas = []

    def acrescentar(verificacao, modelo, medida, estado, valor, nota=""):
        linhas.append(
            {"verificacao": verificacao, "modelo": modelo, "medida": medida, "estado": estado, "valor": valor}
            | {"nota": nota}
        )

    modelos = _modelos_em_ordem(teste)
    for modelo in modelos:
        do_modelo = teste[teste["modelo"] == modelo]
        sem_referencia, motivo = _indefinida(
            medida_do_modelo, do_modelo[do_modelo["ativo"] != referencia], coluna_estado
        )
        nota = f"sem {referencia}" + (f"; {motivo}" if motivo else "")
        for estado in (ALTA, BAIXA):
            valor = sem_referencia[f"ab_{estado}"] if sem_referencia else float("nan")
            acrescentar("RF23", modelo, "ab", estado, valor, nota)
        acrescentar("RF23", modelo, "d", "", sem_referencia["d"] if sem_referencia else float("nan"), nota)
    for modelo, parte in selecao.groupby("modelo", sort=False):
        escolhida = _python(parte.loc[parte["escolhida"], "valor"].iloc[0])
        pelos_tipos = parte.loc[parte["escolhida_tipos"], "valor"]
        if len(pelos_tipos):
            texto = repr(_python(pelos_tipos.iloc[0]))
            nota = "mesma configuracao" if pelos_tipos.iloc[0] == escolhida else "outra configuracao"
        else:
            texto, nota = "indefinida", "; ".join(m for m in parte["motivo"] if isinstance(m, str) and m)
        acrescentar("RF24", modelo, "escolha_pelos_tipos", "", texto, f"escolhida {escolhida!r}; {nota}")
    if linha_de_base["modelo"].nunique() != 1:
        raise ValueError("a linha de base vem num só modelo")
    nome_base = str(linha_de_base["modelo"].iloc[0])
    for corte, base_do_corte in linha_de_base.groupby("parametro", sort=False):
        base, motivo = _indefinida(medida_do_modelo, base_do_corte, coluna_estado)
        nota = f"taxa-base de cada ativo no treino; corte {corte}" + (f"; {motivo}" if motivo else "")
        for estado in (ALTA, BAIXA):
            valor = base[f"ab_{estado}"] if base else float("nan")
            acrescentar("RF39", f"{nome_base}_{corte}", "ab", estado, valor, nota)
        acrescentar("RF39", f"{nome_base}_{corte}", "d", "", base["d"] if base else float("nan"), nota)
    primeiro = linha_de_base[linha_de_base["parametro"] == linha_de_base["parametro"].iloc[0]]
    for estado in (ALTA, BAIXA):
        do_tipo = primeiro[primeiro[coluna_estado] == estado]
        area, motivo = _indefinida(auc, do_tipo["rotulo"], do_tipo["escore"])
        nota = "não depende do corte" + (f"; {motivo}" if motivo else "")
        acrescentar("RF39", nome_base, "auc", estado, float("nan") if area is None else area, nota)
    for modelo in modelos:
        partes = _por_semente(teste[teste["modelo"] == modelo], modelo, coluna_estado)
        for estado in (ALTA, BAIXA):
            do_tipo = [p[p[coluna_estado] == estado] for p in partes]
            taxa = float(np.mean([p["previsao"].mean() for p in do_tipo]))
            areas = [_indefinida(auc, p["rotulo"], p["escore"]) for p in do_tipo]
            motivo = next((m for _, m in areas if m), "")
            area = float("nan") if motivo else float(np.mean([a for a, _ in areas]))
            acrescentar("RF40", modelo, "taxa_sobe_prevista", estado, taxa)
            acrescentar("RF40", modelo, "auc", estado, area, motivo)
    return pd.DataFrame(linhas)
