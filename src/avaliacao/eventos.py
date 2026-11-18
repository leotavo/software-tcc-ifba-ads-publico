"""Ajuste dos preços por proventos e por eventos de capital (RF02).

O fator de um evento multiplica a abertura e o fechamento de todo pregão até o último dia "com", inclusive
(manifesto, `[precos] ajuste`). O último preço da série fica igual ao bruto; os anteriores passam a ser comparáveis
com ele, de modo que o retorno entre dois pregões não carrega o salto do evento.
"""

import hashlib
import io
from pathlib import Path

import pandas as pd

from avaliacao import manifesto

TIPOS_CAPITAL = {"desdobramento", "grupamento", "bonificacao", "cisao"}  # cisão: fator do manifesto (pacote 6a)
# Colunas que definem um grupo de linhas repetidas da coleta de proventos (crítica do 6a, A1): a data de aprovação
# e as demais colunas não contam, porque o portal repete o mesmo provento com outra data de aprovação.
CHAVE_GRUPO = ["ticker", "typeStock", "lastDatePriorEx", "valueCash", "corporateAction"]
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


def chave_repetido(ativo: str, data_com: str, valor: str, tipo: str) -> str:
    """Nome de um grupo de linhas repetidas da coleta, como o manifesto o escreve: "ATIVO dd/mm/aaaa valor TIPO"."""
    return f"{ativo} {data_com} {valor} {tipo}"


def _chaves(linhas: pd.DataFrame) -> pd.Series:
    return pd.Series(
        [
            chave_repetido(a, d, v, t)
            for a, d, v, t in zip(
                linhas["ticker"], linhas["lastDatePriorEx"], linhas["valueCash"], linhas["corporateAction"], strict=True
            )
        ],
        index=linhas.index,
        dtype=object,
    )


def conferir_regras(caminho_proventos: Path, caminho_capital: Path, regras: dict) -> None:
    """Para a execução se uma regra do manifesto não aponta para nada (crítica do 6a, A11).

    Confere: toda chave de `repetidos_somam` e `repetidos_unicos` é um grupo de linhas repetidas da coleta (na classe
    do ativo); nenhuma chave está nas duas listas; toda cisão de `[eventos.cisao]` tem linha de cisão em `eventos.csv`
    com o mesmo último dia "com".
    """
    bruto = pd.read_csv(caminho_proventos, dtype=str, keep_default_na=False)
    da_classe = bruto[[tp == classe(tk) for tk, tp in zip(bruto["ticker"], bruto["typeStock"], strict=True)]]
    grupos = set(_chaves(da_classe[da_classe.duplicated(CHAVE_GRUPO, keep=False)]))
    somam, unicos = set(regras["repetidos_somam"]), set(regras["repetidos_unicos"])
    problemas = [f"chave nas duas listas de repetidos: {c}" for c in sorted(somam & unicos)]
    problemas += [f"chave de repetido sem grupo na coleta: {c}" for c in sorted((somam | unicos) - grupos)]
    capital = pd.read_csv(caminho_capital, dtype=str, keep_default_na=False)
    for ativo, regra in regras["cisao"].items():
        linha = capital[(capital["ativo"] == ativo) & (capital["tipo"] == "cisao")]
        if (linha["data_com"] != regra["data_com"]).all():
            problemas.append(f"cisão de {ativo} em {regra['data_com']} no manifesto sem linha em eventos.csv")
    if problemas:
        raise ValueError("regras do manifesto sem correspondência:\n  " + "\n  ".join(problemas))


JCP = "JRS CAP PROPRIO"  # rótulo do juro sobre capital próprio na coleta do portal
REGRAS_JCP = ("bruto", "liquido")


def fator_do_jcp(regras: dict) -> float:
    """O fator do JCP pela seção `[eventos]` (pacote 16, G11): 1 se "bruto"; `jcp_fator` se "liquido", estritamente
    entre 0 e 1. Outra regra, fator ausente ou fora do intervalo para a execução."""
    if regras.get("jcp") not in REGRAS_JCP:
        raise ValueError(f"[eventos] jcp {regras.get('jcp')!r}: esperado um de {REGRAS_JCP}")
    if regras["jcp"] == "bruto":
        return 1.0
    fator = regras.get("jcp_fator")
    if type(fator) is not float or not 0.0 < fator < 1.0:
        raise ValueError(f"[eventos] jcp_fator {fator!r}: número estritamente entre 0 e 1 com o JCP líquido")
    return fator


def ler_coleta(caminho: Path) -> pd.DataFrame:
    """A coleta do portal como texto, com o SHA-256 de cada linha física em `linha_sha256`, como nas listas de
    `coleta/`.

    Pacote 17 (V1b): é por esse SHA-256 que `correcoes-proventos.csv` e `divergencias-proventos.csv` apontam a linha do
    portal, sem coluna de valor (com o documento público, a linha se recupera por enumeração do SHA-256; painel 97,
    A5). Registro com quebra de linha dentro de um campo para a execução.
    """
    dados = caminho.read_bytes()
    partes = dados.split(b"\n")
    resto = partes.pop()
    fisicas = [parte + b"\n" for parte in partes] + ([resto] if resto else [])
    tabela = pd.read_csv(io.BytesIO(dados), dtype=str, keep_default_na=False)
    if len(tabela) != len(fisicas) - 1:
        raise ValueError(f"{caminho}: {len(tabela)} registros em {len(fisicas) - 1} linhas físicas")
    tabela["linha_sha256"] = [hashlib.sha256(linha).hexdigest() for linha in fisicas[1:]]
    return tabela


def corrigir(
    linhas: pd.DataFrame, caminho: Path, ativo: str = "", da_coleta: set | None = None, sha256: str | None = None
) -> pd.DataFrame:
    """V1b (pacote 17): a linha com decisão `corrige` em `correcoes-proventos.csv` passa a ter o valor do documento da
    emissora ("vale o documento"); `confirma` não muda nada. Correção não conferida de uma destas linhas para a
    execução.
    O valor corrigido entra na unidade do portal (por ação, ou por lote de `quotedPerShares`). Painel 97, A4 (X de
    J2): numa linha de JCP, a coluna `base` diz se o valor do documento é o bruto ou o líquido; `ja_liquido` marca as
    corrigidas com o líquido, que não levam o `jcp_fator` de novo em `ler_proventos`."""
    from avaliacao.cvm import decimal_br, ler_correcoes  # o módulo cvm importa este

    correcoes = ler_correcoes(caminho, sha256)  # painel 97, A2
    if da_coleta is not None:  # painel 97, A3 (X de J4): correção do ativo sem a sua linha na coleta lida para
        faltam = correcoes[(correcoes["ativo"] == ativo) & ~correcoes["linha_sha256"].isin(da_coleta)]
        if not faltam.empty:
            pares = list(zip(faltam["data_com"], faltam["tipo"], strict=True))
            raise RuntimeError(f"correções de {ativo} sem a sua linha na coleta lida: {pares}")
    daqui = correcoes[correcoes["linha_sha256"].isin(linhas["linha_sha256"])]
    if (daqui["conferido"] != "sim").any():
        nao = daqui[daqui["conferido"] != "sim"]
        pares = list(zip(nao["ativo"], nao["data_com"], strict=True))
        raise RuntimeError(f"correções de provento não conferidas: {pares}")
    trocas = daqui[daqui["decisao"] == "corrige"]
    novos = {
        s: format(decimal_br(v), "f").replace(".", ",")
        for s, v in zip(trocas["linha_sha256"], trocas["valor_documento"], strict=True)
    }
    liquidas = set(trocas.loc[trocas["base"] == "liquido", "linha_sha256"])
    linhas = linhas.copy()
    trocar = linhas["linha_sha256"].isin(novos)
    linhas.loc[trocar, "valueCash"] = linhas.loc[trocar, "linha_sha256"].map(novos)
    linhas["ja_liquido"] = linhas["linha_sha256"].isin(liquidas)
    return linhas


def ler_proventos(caminho: Path, ativo: str, regras: dict | None = None) -> pd.DataFrame:
    """Proventos em dinheiro da classe do ativo, somados por último dia "com"; valor por ação.

    Lê a coleta do portal da B3 (`[dados] proventos`). O portal dá alguns valores por lote de mil ações
    (`quotedPerShares`); aqui eles viram valor por ação. Ativo sem nenhuma linha na coleta para a execução: código
    errado não vira "sem proventos".

    Com `regras` (a seção `[eventos]` do manifesto, pacote 6a): o JCP segue `jcp` (pacote 16, G11): "liquido" multiplica
    o valor de cada linha `JRS CAP PROPRIO` por `jcp_fator` antes da soma por data; "bruto" deixa como vem; outro valor,
    ou fator fora de (0, 1), para a execução. Sem `regras` (só os testes de unidade), os valores vêm como no portal.
    Com `regras` e `correcoes` (pacote 17, V1b), a linha corrigida em `correcoes-proventos.csv` usa o valor do
    documento da emissora antes da soma (`corrigir`).
    Tipo fora de `tipos_provento` para a execução; a
    coluna `listado` marca as datas com tipo de `tipos_listados`; um grupo de linhas idênticas soma tudo se está em
    `repetidos_somam`, conta uma vez se está em `repetidos_unicos` e, fora das duas listas, marca a data em
    `repetido_pendente` (o `fatores` para a execução se a data cai dentro da série). Grupo = mesmas colunas de
    `CHAVE_GRUPO`, qualquer que seja o resto da linha.
    """
    bruto = ler_coleta(caminho)
    linhas = bruto[(bruto["ticker"] == ativo) & (bruto["typeStock"] == classe(ativo))]
    da_coleta = set(linhas["linha_sha256"])  # antes da retirada dos repetidos (painel 97, A3)
    if linhas.empty:
        raise ValueError(f"{caminho}: nenhum provento de {ativo} na classe {classe(ativo)}")
    pendente = pd.Series(False, index=linhas.index)
    if regras is not None:
        fora = set(linhas["corporateAction"]) - set(regras["tipos_provento"])
        if fora:
            raise ValueError(f"{caminho}: tipo de provento fora da lista do manifesto em {ativo}: {sorted(fora)}")
        repetida = linhas.duplicated(CHAVE_GRUPO, keep=False)
        chaves = _chaves(linhas)
        unicos = chaves.isin(regras["repetidos_unicos"])
        somam = chaves.isin(regras["repetidos_somam"])
        sobra = repetida & unicos & linhas.duplicated(CHAVE_GRUPO, keep="first")
        pendente = repetida & ~unicos & ~somam
        linhas, pendente = linhas[~sobra], pendente[~sobra]
    if regras is not None and regras.get("correcoes"):
        linhas = corrigir(
            linhas, manifesto.RAIZ / regras["correcoes"], ativo, da_coleta, regras.get("correcoes_sha256")
        )
    valor = linhas["valueCash"].str.replace(",", ".").astype(float) / linhas["quotedPerShares"].astype(int)
    if regras is not None:
        fator = fator_do_jcp(regras)
        jcp = linhas["corporateAction"] == JCP
        # Painel 97, A4: o JCP corrigido com o líquido do documento já está na base líquida (não leva o fator de novo);
        # com `jcp = "bruto"`, volta ao bruto (÷ `jcp_fator`).
        ja_liquido = linhas["ja_liquido"] if "ja_liquido" in linhas else pd.Series(False, index=linhas.index)
        valor = valor.where(~jcp | ja_liquido, valor * fator)
        if fator == 1.0:
            valor = valor.where(~(jcp & ja_liquido), valor / regras["jcp_fator"])
    listados = set(regras["tipos_listados"]) if regras is not None else set()
    proventos = pd.DataFrame(
        {
            "data_com": _data(linhas["lastDatePriorEx"]),
            "valor": valor,
            "listado": linhas["corporateAction"].isin(listados),
            "repetido_pendente": pendente,
        }
    )
    return proventos.groupby("data_com", as_index=False).agg(
        valor=("valor", "sum"), listado=("listado", "any"), repetido_pendente=("repetido_pendente", "any")
    )


def ler_capital(caminho: Path, ativo: str, cisoes: dict | None = None) -> pd.DataFrame:
    """Desdobramentos, grupamentos e bonificações do ativo, com o fator tirado da razão de ações.

    Fator = ações antes / ações depois: 1 para 5 dá 0,2; bonificação de 10% (10 para 11) dá 10/11; grupamento de
    10 para 1 dá 10. Toda linha precisa de fonte e documento (RF03); `conferido` diz se o autor abriu o documento.
    O arquivo inteiro é conferido, não só as linhas do ativo pedido: a execução para com linha repetida, ações não
    positivas, fator na direção errada para o tipo, espaço no ativo ou no tipo, ou `conferido` fora de sim/nao.
    A cisão não tem fator na razão de ações: ele vem de `cisoes` (`[eventos.cisao]` do manifesto), com o mesmo último
    dia "com"; cisão sem a linha do manifesto, ou com outra data, para a execução.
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
    for i in bruto.index[bruto["tipo"] == "cisao"]:
        regra = (cisoes or {}).get(bruto.at[i, "ativo"])
        if regra is None or regra["data_com"] != bruto.at[i, "data_com"]:
            raise ValueError(f"{caminho}: cisão de {bruto.at[i, 'ativo']} sem fator no manifesto ([eventos.cisao])")
        fator[i] = regra["fator"]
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
    if "repetido_pendente" in proventos and proventos["repetido_pendente"].any():
        datas_pendentes = proventos.loc[proventos["repetido_pendente"], "data_com"].dt.date.tolist()
        raise ValueError(f"linhas idênticas na coleta sem decisão do autor ([eventos] repetidos_*): {datas_pendentes}")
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


MOTIVO_SEM_EVENTO = "sem evento"
MOTIVO_NAO_REMOVE = "evento nao remove o salto"
COLUNAS_SALTOS = ["ativo", "data", "salto", "motivo"]


def saltos_marcados(
    ajustada: pd.DataFrame, capital: pd.DataFrame, limite: float, tolerancia: float, cisao_isenta: bool
) -> pd.DataFrame:
    """Alarme de saltos (RF05, T11) na série ajustada de um ativo; só alarme, não para a execução.

    Salto do dia = abertura / fechamento anterior - 1. Marca dois casos (D-SW10):
    - `sem evento`: |salto| estritamente acima de `limite` (`[eventos] limite_salto_alarme`) num dia que não é "ex"
      de evento de capital;
    - `evento nao remove o salto`: no dia "ex" de um evento de capital, |salto| igual ou acima de `tolerancia`
      (`[eventos] tolerancia_razao`), ou acima de `limite` numa cisão isenta (`cisao_isenta`, `[eventos]
      cisao_isenta_razao`). Na série ajustada, esse salto é o desvio da razão de preço contra o fator do evento e o do
      provento da mesma data, a conta de `conferir_razao`; um fator errado aparece aqui mesmo quando sobra menos que o
      limite (crítica do resto do pacote 6, B2).
    `capital` é a saída de `ler_capital` para o mesmo ativo. Devolve uma linha por dia marcado, em ordem de data.
    """
    _conferir_serie(ajustada)
    salto = ajustada["abertura"] / ajustada["fechamento"].shift(1) - 1
    isentos = set(capital.loc[capital["tipo"] == "cisao", "data_ex"]) if cisao_isenta else set()
    eventos = set(capital["data_ex"])
    conferido = ajustada["data"].isin(eventos - isentos)  # dia ex com razão conferida pela tolerância
    marca = (~conferido & (salto.abs() > limite)) | (conferido & (salto.abs() >= tolerancia))
    marcados = ajustada.loc[marca, ["ativo", "data"]].copy()
    marcados["salto"] = salto[marcados.index]
    marcados["motivo"] = [MOTIVO_NAO_REMOVE if data in eventos else MOTIVO_SEM_EVENTO for data in marcados["data"]]
    return marcados[COLUNAS_SALTOS].reset_index(drop=True)


def ler_portal(caminho: Path, isin: str, regras: dict) -> pd.DataFrame:
    """Eventos em ações do portal da B3 (`stockDividends`) de um ISIN de ação, sem repetição.

    `regras` é a seção `[eventos]` do manifesto. Para a execução se a emissora do ISIN (`isin[2:6]`) não está em
    `emissoras_portal`: sem isso, emissora não coletada ou ISIN errado virariam "nenhum evento" (crítica do 6a, A6).
    Emissora consultada e sem linha devolve vazio. Rótulo do ISIN fora de `[eventos.rotulos_portal]` também para.
    O portal repete a cisão uma vez por ativo emitido (`assetIssued`); fica uma linha por ISIN, rótulo e data.
    `razao_acoes` = ações depois / antes: os rótulos de `rotulos_percentuais` vêm em percentual acrescido (400 dá 5,
    10 dá 1,1); os outros ficam sem razão (NaN): o grupamento não ocorre na série e a cisão tem fator no manifesto.
    Não vale para o BOVA11, que não é ação de emissora do portal.
    """
    if isin[2:6] not in regras["emissoras_portal"]:
        raise ValueError(f"{isin}: emissora {isin[2:6]} fora das consultadas no portal ([eventos] emissoras_portal)")
    mapa = regras["rotulos_portal"]
    bruto = pd.read_csv(caminho, dtype=str, keep_default_na=False)
    linhas = bruto[bruto["isinCode"] == isin]
    estranhos = set(linhas["label"]) - set(mapa)
    if estranhos:
        raise ValueError(f"{caminho}: rótulo fora de [eventos.rotulos_portal] no ISIN {isin}: {sorted(estranhos)}")
    linhas = linhas.drop_duplicates(["isinCode", "label", "lastDatePrior"])
    fator = linhas["factor"].str.replace(",", ".").astype(float)
    percentual = linhas["label"].isin(regras["rotulos_percentuais"])
    portal = pd.DataFrame(
        {
            "data_com": _data(linhas["lastDatePrior"]),
            "tipo": linhas["label"].map(mapa),
            "razao_acoes": (1 + fator / 100).where(percentual),
        }
    )
    return portal.sort_values("data_com", kind="stable", ignore_index=True)


def mudancas(serie: pd.DataFrame, proventos: pd.DataFrame, referencia: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por mudança de DISMES na série bruta de um ativo, com o salto, o provento e o resíduo.

    `serie` vem de `ler_zips(..., direito=True)`, só um ativo; `referencia` é a série bruta do BOVA11.
    Salto = abertura do primeiro pregão "ex" / fechamento do último dia "com" - 1; resíduo = salto + provento da
    data / fechamento "com"; `referencia` = a mesma conta no BOVA11, no mesmo par de pregões (NaN se ele não negociou).
    """
    _conferir_serie(serie)
    s = serie.reset_index(drop=True)
    ex = s.index[(s["dismes"] != s["dismes"].shift()) & (s.index > 0)]
    com = ex - 1
    tabela = pd.DataFrame(
        {
            "ativo": s.loc[com, "ativo"].to_numpy(),
            "data_com": s.loc[com, "data"].to_numpy(),
            "data_ex": s.loc[ex, "data"].to_numpy(),
            "dismes_com": s.loc[com, "dismes"].to_numpy(),
            "dismes_ex": s.loc[ex, "dismes"].to_numpy(),
            "fechamento_com": s.loc[com, "fechamento"].to_numpy(),
            "salto": s.loc[ex, "abertura"].to_numpy() / s.loc[com, "fechamento"].to_numpy() - 1,
        }
    )
    valor = proventos.set_index("data_com")["valor"]
    tabela["passo"] = tabela["dismes_ex"] - tabela["dismes_com"]
    tabela["provento"] = tabela["data_com"].map(valor).fillna(0.0)
    tabela["residuo"] = tabela["salto"] + tabela["provento"] / tabela["fechamento_com"]
    ref = referencia.set_index("data")
    tabela["referencia"] = tabela["data_ex"].map(ref["abertura"]) / tabela["data_com"].map(ref["fechamento"]) - 1
    return tabela


def candidatas(tabela: pd.DataFrame, limite: float) -> pd.Series:
    """`[eventos] candidata`: |salto| >= limite E (sem provento no último dia "com" OU |resíduo| >= limite)."""
    return (tabela["salto"].abs() >= limite) & ((tabela["provento"] == 0) | (tabela["residuo"].abs() >= limite))


def conciliar(
    tabela: pd.DataFrame,
    datas: pd.Series,
    proventos: pd.DataFrame,
    capital: pd.DataFrame,
    portal: pd.DataFrame,
    limite: float,
    tolerancia_portal: float,
    notas_dismes: dict[str, str],
) -> dict[str, pd.DataFrame]:
    """Concilia as mudanças de DISMES de um ativo com os proventos, `eventos.csv` e o portal (pacote 6a).

    Para a execução, com a lista inteira, quando: (i) um último dia "com" de provento dentro da série não tem mudança
    de DISMES no pregão seguinte; (ii) uma linha de `eventos.csv` dentro da série não aponta para uma mudança com o
    mesmo dia "ex"; (iii) uma linha do portal dentro da série não tem linha em `eventos.csv` com a mesma data e o
    mesmo tipo; (iv) uma candidata sem linha em `eventos.csv` não cumpre o critério de descarte (`[eventos]
    descarte`); (v) a razão de ações do portal difere da de `eventos.csv` em mais que `tolerancia_portal` (A2);
    (vi) o DISMES pula mais de um número sem provento e evento documentado na mesma data, nem nota em `notas_dismes`
    ("ATIVO dd/mm/aaaa"; A8). Devolve os descartes, com o motivo, e as mudanças sem salto, sem provento e sem documento.
    "Dentro da série" é a mesma regra do `fatores`: do primeiro pregão (`datas`) ao penúltimo, inclusive.
    """
    inicio, fim = datas.min(), datas.max()

    def dentro(datas: pd.Series) -> pd.Series:
        return (datas >= inicio) & (datas < fim)

    problemas = []
    sem_mudanca = proventos.loc[dentro(proventos["data_com"]) & ~proventos["data_com"].isin(tabela["data_com"])]
    problemas += [f"provento sem mudança de DISMES em {d.date()}" for d in sem_mudanca["data_com"]]

    cap = capital[dentro(capital["data_com"])]
    pares = set(zip(tabela["data_com"], tabela["data_ex"], strict=True))
    problemas += [
        f"evento de {r.tipo} em {r.data_com.date()} sem mudança de DISMES com dia ex {r.data_ex.date()}"
        for r in cap.itertuples()
        if (r.data_com, r.data_ex) not in pares
    ]
    documentados = set(zip(cap["data_com"], cap["tipo"], strict=True))
    por = portal[dentro(portal["data_com"])]
    problemas += [
        f"evento do portal ({r.tipo}, {r.data_com.date()}) sem linha em eventos.csv"
        for r in por.itertuples()
        if (r.data_com, r.tipo) not in documentados
    ]

    fator_doc = {(r.data_com, r.tipo): r.fator for r in cap.itertuples()}
    for r in por[por["razao_acoes"].notna()].itertuples():
        fator = fator_doc.get((r.data_com, r.tipo))
        if fator is not None and abs(r.razao_acoes * fator - 1) >= tolerancia_portal:
            problemas.append(
                f"razão de ações do portal ({r.razao_acoes:.6g}) difere da de eventos.csv ({1 / fator:.6g}) "
                f"em {r.data_com.date()}"
            )
    duas = tabela["data_com"].isin(cap["data_com"]) & (tabela["provento"] > 0)
    for r in tabela[(tabela["passo"] > 1) & ~duas].itertuples():
        if f"{r.ativo} {r.data_com:%d/%m/%Y}" not in notas_dismes:
            problemas.append(f"DISMES pula {r.passo} em {r.data_com.date()} sem provento e evento juntos, nem nota")

    situacao = situacoes(tabela, cap, por, limite)
    problemas += [
        f"candidata sem documento em {r.data_com.date()}: salto {r.salto:+.4f}, resíduo {r.residuo:+.4f}, "
        f"BOVA11 {r.referencia:+.4f}"
        for r in tabela[situacao == "pendente"].itertuples()
    ]
    if problemas:
        raise ValueError("conciliação de eventos:\n  " + "\n  ".join(problemas))

    descartes = tabela[situacao == "descarte"].assign(motivo=MOTIVO_DESCARTE)
    sem_salto = tabela[situacao == "sem_salto"]
    return {"descartes": descartes.reset_index(drop=True), "sem_salto": sem_salto.reset_index(drop=True)}


MOTIVO_DESCARTE = "fora do portal; |resíduo - BOVA11| abaixo do limite"


def situacoes(tabela: pd.DataFrame, capital: pd.DataFrame, portal: pd.DataFrame, limite: float) -> pd.Series:
    """Situação de cada mudança de DISMES, a mesma que `conciliar` usa (crítica do 6a, A7).

    `capital` e `portal` já recortados à série. "documentada": tem linha em `eventos.csv`; "descarte": candidata fora
    do portal que acompanha o BOVA11 (`[eventos] descarte`); "pendente": candidata sem documento que não é descarte
    (`conciliar` para); "provento": explicada pelo provento da data; "sem_salto": nenhuma das anteriores.
    """
    documentada = tabela["data_com"].isin(capital["data_com"])
    candidata = candidatas(tabela, limite) & ~documentada
    distancia = (tabela["residuo"] - tabela["referencia"]).abs()
    descarte = candidata & ~tabela["data_com"].isin(portal["data_com"]) & (distancia < limite)
    situacao = pd.Series("sem_salto", index=tabela.index, dtype=object)
    situacao[tabela["provento"] > 0] = "provento"
    situacao[candidata & ~descarte] = "pendente"
    situacao[descarte] = "descarte"
    situacao[documentada] = "documentada"
    return situacao


def conferir_razao(tabela: pd.DataFrame, capital: pd.DataFrame, tolerancia: float, cisao_isenta: bool) -> pd.DataFrame:
    """Razão de preço contra o fator de cada evento de capital (`[eventos] tolerancia_razao`).

    Razão = abertura "ex" / fechamento "com" (1 + salto da mudança de DISMES); esperado = fator do evento vezes o
    fator do provento da mesma data, se houver. Para a execução se algum desvio relativo passa da tolerância; a cisão
    fica de fora com `cisao_isenta` (`[eventos] cisao_isenta_razao`). Devolve uma linha por evento, com o desvio.
    """
    mud = tabela.set_index("data_com")
    linhas = capital[capital["data_com"].isin(mud.index)].copy()
    linhas["razao"] = 1 + linhas["data_com"].map(mud["salto"])
    fator_provento = 1 - linhas["data_com"].map(mud["provento"]) / linhas["data_com"].map(mud["fechamento_com"])
    linhas["desvio"] = linhas["razao"] / (linhas["fator"] * fator_provento) - 1
    linhas["isento"] = (linhas["tipo"] == "cisao") & cisao_isenta
    fora = linhas[~linhas["isento"] & (linhas["desvio"].abs() >= tolerancia)]
    if not fora.empty:
        detalhe = dict(zip(fora["data_com"].dt.date, fora["desvio"].round(4), strict=True))
        raise ValueError(f"razão de preço fora da tolerância de {tolerancia}: {detalhe}")
    return linhas.reset_index(drop=True)
