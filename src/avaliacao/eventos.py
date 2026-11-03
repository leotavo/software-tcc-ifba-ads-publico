"""Ajuste dos preços por proventos e por eventos de capital (RF02).

O fator de um evento multiplica a abertura e o fechamento de todo pregão até o último dia "com", inclusive
(manifesto, `[precos] ajuste`). O último preço da série fica igual ao bruto; os anteriores passam a ser comparáveis
com ele, de modo que o retorno entre dois pregões não carrega o salto do evento.
"""

from pathlib import Path

import pandas as pd

TIPOS_CAPITAL = {"desdobramento", "grupamento", "bonificacao"}
COLUNAS_CAPITAL = [
    "ativo",
    "tipo",
    "data_com",
    "data_ex",
    "acoes_antes",
    "acoes_depois",
    "fonte",
    "documento",
    "conferido",
]
CONFERIDO = {"sim", "nao"}  # "nao": o autor ainda não abriu o documento; a execução congelada para com algum
COLUNAS_AJUSTADAS = ["ativo", "data", "abertura", "fechamento"]  # máxima e mínima ficam de fora: o estudo não as usa

# Manifesto, `[eventos] classe_provento`: "ON se o codigo termina em 3; PN se em 4".
_CLASSES = {"3": "ON", "4": "PN"}


def _data(coluna: pd.Series) -> pd.Series:
    return pd.to_datetime(coluna, format="%d/%m/%Y")


def classe(codigo: str) -> str:
    """Classe da ação pelo último caractere do código de negociação."""
    try:
        return _CLASSES[codigo[-1]]
    except KeyError:
        raise ValueError(f"{codigo}: classe da ação não definida no manifesto") from None


def ler_proventos(caminho: Path, ativo: str) -> pd.DataFrame:
    """Proventos em dinheiro da classe do ativo, somados por último dia "com"; valor bruto por ação.

    Lê a coleta do portal da B3 (`[dados] proventos`). Dividendo, JCP e os demais tipos entram todos; o JCP fica
    bruto (`[eventos] jcp`). O portal dá alguns valores por lote de mil ações (`quotedPerShares`); aqui eles viram
    valor por ação. Ativo sem nenhuma linha na coleta para a execução: código errado não vira "sem proventos".
    """
    bruto = pd.read_csv(caminho, dtype=str)
    linhas = bruto[(bruto["ticker"] == ativo) & (bruto["typeStock"] == classe(ativo))]
    if linhas.empty:
        raise ValueError(f"{caminho}: nenhum provento de {ativo} na classe {classe(ativo)}")
    valor = linhas["valueCash"].str.replace(",", ".").astype(float) / linhas["quotedPerShares"].astype(int)
    proventos = pd.DataFrame({"data_com": _data(linhas["lastDatePriorEx"]), "valor": valor})
    return proventos.groupby("data_com", as_index=False)["valor"].sum()


def ler_capital(caminho: Path, ativo: str) -> pd.DataFrame:
    """Desdobramentos, grupamentos e bonificações do ativo, com o fator tirado da razão de ações.

    Fator = ações antes / ações depois: 1 para 5 dá 0,2; bonificação de 10% (10 para 11) dá 10/11; grupamento de
    10 para 1 dá 10. Toda linha precisa de fonte e documento (RF03); `conferido` diz se o autor abriu o documento.
    O arquivo inteiro é conferido, não só as linhas do ativo pedido: a execução para com linha repetida, ações não
    positivas, fator na direção errada para o tipo, espaço no ativo ou no tipo, ou `conferido` fora de sim/nao.
    """
    bruto = pd.read_csv(caminho, dtype=str, keep_default_na=False)
    if list(bruto.columns) != COLUNAS_CAPITAL:
        raise ValueError(f"{caminho}: colunas {list(bruto.columns)}; esperado {COLUNAS_CAPITAL}")
    for coluna in ["ativo", "tipo"]:
        if (bruto[coluna] != bruto[coluna].str.strip()).any():
            raise ValueError(f"{caminho}: espaço sobrando na coluna {coluna}")
    estranhos = set(bruto["tipo"]) - TIPOS_CAPITAL
    if estranhos:
        raise ValueError(f"{caminho}: tipo de evento fora da lista: {sorted(estranhos)}")
    for coluna in ["fonte", "documento"]:
        if (bruto[coluna].str.strip() == "").any():
            raise ValueError(f"{caminho}: evento sem {coluna}")
    if not set(bruto["conferido"]) <= CONFERIDO:
        raise ValueError(f"{caminho}: conferido fora de {sorted(CONFERIDO)}: {sorted(set(bruto['conferido']))}")
    repetidos = bruto.duplicated(["ativo", "data_com", "tipo"], keep=False)
    if repetidos.any():
        raise ValueError(f"{caminho}: evento repetido: {bruto.loc[repetidos, ['ativo', 'data_com', 'tipo']].values}")
    antes, depois = bruto["acoes_antes"].astype(int), bruto["acoes_depois"].astype(int)
    if ((antes <= 0) | (depois <= 0)).any():
        raise ValueError(f"{caminho}: quantidades de ações têm de ser positivas")
    fator = antes / depois
    sobe = bruto["tipo"] == "grupamento"  # grupamento junta ações: o preço sobe e o fator passa de 1
    errados = (sobe & (fator <= 1)) | (~sobe & (fator >= 1))
    if errados.any():
        raise ValueError(f"{caminho}: fator na direção errada para o tipo: {bruto.loc[errados, 'data_com'].tolist()}")

    linhas = bruto["ativo"] == ativo
    capital = bruto.loc[linhas, ["tipo", "fonte", "documento", "conferido"]].copy()
    capital.insert(0, "data_com", _data(bruto.loc[linhas, "data_com"]))
    capital.insert(1, "data_ex", _data(bruto.loc[linhas, "data_ex"]))
    capital["fator"] = fator[linhas]
    return capital.reset_index(drop=True)


def pendentes(capital: pd.DataFrame) -> pd.DataFrame:
    """Eventos de capital cujo documento o autor ainda não abriu (RF03); a execução congelada exige lista vazia."""
    return capital[capital["conferido"] == "nao"]


def _conferir_serie(serie: pd.DataFrame) -> None:
    """Para a execução se a série não for de um só ativo, com datas estritamente crescentes."""
    if serie["ativo"].nunique() != 1:
        raise ValueError(f"o ajuste recebe um só ativo; vieram {sorted(serie['ativo'].unique())}")
    if not serie["data"].is_monotonic_increasing or serie["data"].duplicated().any():
        raise ValueError("datas da série não estritamente crescentes")


def fatores(serie: pd.DataFrame, proventos: pd.DataFrame, capital: pd.DataFrame) -> pd.DataFrame:
    """Um fator por evento que cai dentro da série de um ativo, em ordem de último dia "com".

    Provento: `1 - valor / fechamento com` (`[eventos] fator_provento`), com o fechamento do próprio COTAHIST,
    que o T-fator conferiu contra o do portal. Evento com último dia "com" antes do primeiro pregão, ou no último,
    não muda retorno algum dentro da série e fica de fora. Para a execução se um último dia "com" dentro da série
    não tem pregão, se o fator do provento sai de (0, 1) ou se o dia "ex" de um evento de capital não é o pregão
    seguinte ao último dia "com".
    """
    _conferir_serie(serie)
    fechamento = serie.set_index("data")["fechamento"]
    datas = fechamento.index

    def dentro(tabela: pd.DataFrame) -> pd.DataFrame:
        return tabela[(tabela["data_com"] >= datas[0]) & (tabela["data_com"] < datas[-1])]

    proventos, capital = dentro(proventos), dentro(capital)
    for data in pd.concat([proventos["data_com"], capital["data_com"]]):
        if data not in datas:
            raise ValueError(f"último dia com {data.date()} sem pregão na série")

    fator_provento = 1 - proventos["valor"].to_numpy() / fechamento.loc[proventos["data_com"]].to_numpy()
    if not ((fator_provento > 0) & (fator_provento < 1)).all():
        raise ValueError(f"fator de provento fora de (0, 1): {fator_provento}")

    seguinte = pd.Series(datas[1:], index=datas[:-1])
    errados = capital[capital["data_ex"].to_numpy() != seguinte.loc[capital["data_com"]].to_numpy()]
    if not errados.empty:
        raise ValueError(f"dia ex não é o pregão seguinte ao último dia com: {errados['data_com'].dt.date.tolist()}")

    tabela = pd.concat(
        [
            pd.DataFrame({"data_com": proventos["data_com"], "tipo": "provento", "fator": fator_provento}),
            capital[["data_com", "tipo", "fator"]],
        ],
        ignore_index=True,
    )
    return tabela.sort_values("data_com", kind="stable", ignore_index=True)


def ajustar(serie: pd.DataFrame, tabela: pd.DataFrame) -> pd.DataFrame:
    """Série de um ativo com abertura e fechamento multiplicados pelo produto dos fatores dos eventos seguintes."""
    _conferir_serie(serie)
    ajustada = serie[COLUNAS_AJUSTADAS].copy()
    acumulado = pd.Series(1.0, index=ajustada.index)
    for data_com, fator in zip(tabela["data_com"], tabela["fator"], strict=True):
        acumulado[ajustada["data"] <= data_com] *= fator
    for coluna in ["abertura", "fechamento"]:
        ajustada[coluna] = ajustada[coluna] * acumulado
    return ajustada
