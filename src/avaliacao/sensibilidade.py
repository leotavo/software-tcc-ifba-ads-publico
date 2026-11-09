"""Verificações fora dos 12 intervalos: regras alternativas de estado (RF25) e blocos de 20 datas (RF26). Pacote 14.

Etapa B: lê as previsões gravadas da etapa A e os intervalos já calculados; não treina e não importa `modelos`. As duas
verificações são leituras: não mudam os 12 intervalos, o desfecho nem o N1 (ADR-0013, itens 9 e 19; §6e, acréscimo
"auditoria cega", item c).

Regras alternativas de estado (RF25; `[estado] alternativas`; `3-1-desenho.tex`, estado do mercado):

- As mesmas previsões, reclassificadas pelas colunas `estado_<n>` que a etapa A já gravou, uma por regra (RF11). Só o
  número de fechamentos da média muda. Sem novo treino: o estado não é atributo (ADR-0013, item 19).
- Dá só o valor de d em cada regra, sem intervalo, com o sinal dele e o da regra principal ("as variantes dizem se o
  sinal de d se mantém"). O sinal é o do valor sem arredondar, como a tabela da medida imprime d; d indefinido em
  qualquer das duas regras dá "sinal indefinido", sem "mesmo" nem "outro" (crítica do pacote 14, A4). Em árvore e RF, d
  é a média das sementes, como na tabela da medida. Ao lado, por regra, as datas e os ativo-dias de cada tipo e as
  datas de teste que mudam de tipo frente à regra principal.
- Regra que deixa um tipo de dia sem uma das classes: d NaN e o motivo na nota, sem parar (como no RF23).

Blocos de 20 (RF26; `[intervalo] blocos_sensibilidade`; `3-1-desenho.tex` e `apendice-b.tex`, reamostragem):

- Os intervalos de AB-alta, AB-baixa e d de cada modelo com a mesma máquina dos 12 (`intervalo.intervalos`: mesmo B,
  nível, quantil, gerador e semente, reiniciado), só com o bloco trocado. O desfecho segue os blocos de 10.
- **"A categoria" (decisão do autor de 09/11, crítica do pacote 14, A2; ADR-0013, §6e):** o desfecho dos passos 1 a 3
  da regra, com a direção da assimetria. A categoria do intervalo de d só conta quando o passo 3 decide; um intervalo
  de AB que, com 20, deixa de ficar inteiro acima de 50% conta (passo 2). O teste de estabilidade (passo 4) é dos
  blocos de 10 e não se refaz aqui. Os dois lados são comparados pelo valor publicado (`desfecho.publicado`). A
  categoria do intervalo de d nos dois blocos sai como leitura, qualquer que seja o passo que decide.
- Se mudar, a nota obrigatória vai na tabela da medida: a marca `MARCA_BLOCOS`, com o desfecho dos passos 1 a 3 nos
  blocos de 20, na célula do desfecho, antes da marca do T9. A largura do intervalo de d nos dois blocos mostra "quanto
  o intervalo depende do tamanho do bloco" (largura em pontos, pela diferença dos limites publicados, e a razão, duas
  casas, ao par).
- Episódios (painel 87, tema 3; plano §11): por tipo de dia na regra principal, quantas sequências de datas de teste
  seguidas ficam no mesmo tipo, na ordem das datas de teste (a mesma série que os blocos sorteiam; uma lacuna de
  calendário entre duas datas de teste não separa sequências), com o número de datas, a maior sequência, quantas têm
  pelo menos `[intervalo] blocos` e pelo menos `blocos_sensibilidade` datas (as que um bloco cobre inteiras; crítica do
  pacote 14, A7) e quantas têm pelo menos `EPISODIO_LONGO` (a conta da limitação "poucos dias de baixa" de
  `3-2-metodologia.tex`).
- Guardas: `conferir_sensibilidade` antes de ler a origem; `conferir_datas` (bloco de sensibilidade contra o número de
  datas de teste), o RF25 e os episódios logo depois de ler as previsões, antes de criar a pasta de saída (crítica do
  pacote 14, A5).
"""

import math
from decimal import ROUND_HALF_EVEN, Decimal

import numpy as np
import pandas as pd

from avaliacao import desfecho, intervalo
from avaliacao.estado import ALTA, BAIXA
from avaliacao.medida import ClasseAusente, medida_do_modelo

RF25, RF26 = "RF25", "RF26"
MUDA, FICA = "sim", "nao"
MARCA_BLOCOS = " [blocos de {blocos}: {desfecho}]"  # o desfecho dos passos 1 a 3 com os blocos de 20 (A2)
EPISODIO_LONGO = 60  # `3-2-metodologia.tex`, limitações: sequências de baixa "de 60 pregões ou mais"
COLUNAS_COMPARACAO = [
    "modelo",
    "blocos",
    "blocos_principal",
    "ab_alta_publicado",
    "ab_alta_publicado_principal",
    "ab_baixa_publicado",
    "ab_baixa_publicado_principal",
    "d_publicado",
    "d_publicado_principal",
    "categoria_d",
    "categoria_d_principal",
    "desfecho_passos_1_3",
    "desfecho_passos_1_3_principal",
    "direcao",
    "direcao_principal",
    "muda_categoria",
    "largura_d_pp",
    "largura_d_principal_pp",
    "largura_razao",
    "validas",
    "taxa_descarte",
]


def conferir_sensibilidade(valores: dict) -> None:
    """Para se `[estado] alternativas` não for uma lista de inteiros positivos, distintos e diferentes da média
    principal, ou se `[intervalo] blocos_sensibilidade` não for um inteiro positivo diferente de `blocos`."""
    estado, config = valores["estado"], valores["intervalo"]
    alternativas = estado["alternativas"]
    if not isinstance(alternativas, list) or not alternativas or any(type(n) is not int or n < 1 for n in alternativas):
        raise ValueError(f"[estado] alternativas {alternativas!r}: lista de inteiros positivos")
    if len(set(alternativas)) != len(alternativas) or estado["media_pregoes"] in alternativas:
        raise ValueError(
            f"[estado] alternativas {alternativas}: repetidas ou com a média principal ({estado['media_pregoes']})"
        )
    blocos = config["blocos_sensibilidade"]
    if type(blocos) is not int or blocos < 1 or blocos == config["blocos"]:
        raise ValueError(
            f"[intervalo] blocos_sensibilidade {blocos!r}: inteiro positivo diferente de blocos ({config['blocos']})"
        )


def conferir_datas(teste: pd.DataFrame, valores: dict) -> None:
    """Para se `[intervalo] blocos_sensibilidade` passar do número de datas de teste (crítica do pacote 14, A5): roda
    logo depois de ler as previsões, antes do T9 e da pasta de saída."""
    blocos, n = valores["intervalo"]["blocos_sensibilidade"], teste["data"].nunique()
    if blocos > n:
        raise ValueError(f"[intervalo] blocos_sensibilidade {blocos} maior que as {n} datas de teste")


def tipo_por_data(previsoes: pd.DataFrame, coluna: str) -> pd.Series:
    """O tipo de dia de cada data de teste numa regra, na ordem das datas. Para sem a coluna, com tipo fora de
    {alta, baixa} ou com data em mais de um tipo (o tipo do dia viaja com a data)."""
    if coluna not in previsoes:
        raise ValueError(f"previsões sem a coluna {coluna}: a etapa A grava um estado por regra (RF11)")
    pares = previsoes[["data", coluna]].drop_duplicates()
    fora = set(pares[coluna]) - {ALTA, BAIXA}
    if fora:
        raise ValueError(f"{coluna}: tipo de dia fora de {{alta, baixa}}: {sorted(map(str, fora))}")
    repetidas = pares["data"][pares["data"].duplicated()]
    if len(repetidas):
        raise ValueError(f"{coluna}: datas com mais de um tipo de dia: {sorted(repetidas)[:3]}")
    return pares.set_index("data")[coluna].sort_index()


def _sinal(valor: float) -> str:
    if math.isnan(valor):
        return "indefinido"
    return "+" if valor > 0 else "-" if valor < 0 else "0"


def d_da_regra(previsoes: pd.DataFrame, coluna: str) -> tuple[float, str]:
    """d de um modelo numa regra (média das sementes), ou NaN e o motivo se um tipo de dia fica sem uma das classes."""
    try:
        return float(medida_do_modelo(previsoes, coluna)["d"]), ""
    except ClasseAusente as erro:
        return float("nan"), str(erro)


def _linha(verificacao: str, modelo: str, medida: str, estado: str, valor, nota: str = "") -> dict:
    return {"verificacao": verificacao, "modelo": modelo, "medida": medida, "estado": estado, "valor": valor} | {
        "nota": nota
    }


def _longa(linhas: list[dict]) -> pd.DataFrame:
    """As linhas no formato de `verificacoes.csv`, com `valor` como objeto: contagens ficam inteiras (sem ".0") ao lado
    de frações e de texto."""
    tabela = pd.DataFrame(linhas, columns=["verificacao", "modelo", "medida", "estado", "valor", "nota"])
    tabela["valor"] = pd.Series([linha["valor"] for linha in linhas], dtype=object)
    return tabela


def regras_alternativas(teste: pd.DataFrame, valores: dict) -> pd.DataFrame:
    """RF25 em formato longo (as colunas de `verificacoes.csv`): por regra alternativa, as datas e os ativo-dias de
    cada tipo e as datas que mudam de tipo frente à regra principal; por modelo e regra, d e o sinal dele."""
    principal = valores["estado"]["media_pregoes"]
    coluna_principal = f"estado_{principal}"
    tipos_principal = tipo_por_data(teste, coluna_principal)
    pares = teste.drop_duplicates(["data", "ativo"])  # um ativo-dia por linha, em qualquer modelo e semente
    linhas = []
    for n in valores["estado"]["alternativas"]:
        coluna = f"estado_{n}"
        tipos = tipo_por_data(teste, coluna)
        regra = f"media de {n} fechamentos"
        for estado in (ALTA, BAIXA):
            linhas.append(_linha(RF25, "", f"datas_media_{n}", estado, int((tipos == estado).sum()), regra))
            ativo_dias = int((pares[coluna] == estado).sum())
            linhas.append(_linha(RF25, "", f"ativo_dias_media_{n}", estado, ativo_dias, regra))
        mudam = int((tipos != tipos_principal).sum())
        nota = f"{regra}; de {len(tipos)} datas de teste, tipo de dia diferente do da media de {principal}"
        linhas.append(_linha(RF25, "", f"datas_que_mudam_media_{n}", "", mudam, nota))
    for modelo in dict.fromkeys(teste["modelo"]):
        do_modelo = teste[teste["modelo"] == modelo]
        d_principal, _ = d_da_regra(do_modelo, coluna_principal)
        for n in valores["estado"]["alternativas"]:
            d, motivo = d_da_regra(do_modelo, f"estado_{n}")
            if math.isnan(d) or math.isnan(d_principal):
                comparacao = "sinal indefinido"  # A4: sem "mesmo" nem "outro" quando um dos dois não existe
            else:
                comparacao = "mesmo sinal" if _sinal(d) == _sinal(d_principal) else "outro sinal"
            nota = f"media de {n} fechamentos; sinal {_sinal(d)}; na media de {principal}, {_sinal(d_principal)}"
            nota += f" ({comparacao})"
            linhas.append(_linha(RF25, modelo, f"d_media_{n}", "", d, nota + (f"; {motivo}" if motivo else "")))
    return _longa(linhas)


def episodios(teste: pd.DataFrame, coluna: str, valores: dict) -> pd.DataFrame:
    """Sequências de datas de teste seguidas no mesmo tipo de dia, na ordem das datas de teste: uma linha por tipo,
    com o número de sequências, de datas, a maior sequência, quantas têm pelo menos `[intervalo] blocos`
    (`com_bloco`) e pelo menos `blocos_sensibilidade` datas (`com_bloco_sensibilidade`; A7) e quantas têm pelo menos
    `EPISODIO_LONGO` datas (`longos`)."""
    blocos, blocos_s = valores["intervalo"]["blocos"], valores["intervalo"]["blocos_sensibilidade"]
    tipos = tipo_por_data(teste, coluna).to_numpy()
    if not len(tipos):
        raise ValueError("episódios sem datas de teste")
    inicio = np.r_[True, tipos[1:] != tipos[:-1]]
    sequencia = np.cumsum(inicio)
    tamanhos = (
        pd.DataFrame({"tipo": tipos, "sequencia": sequencia})
        .groupby("sequencia")
        .agg(tipo=("tipo", "first"), datas=("tipo", "size"))
    )
    linhas = []
    for estado in (ALTA, BAIXA):
        do_tipo = tamanhos.loc[tamanhos["tipo"] == estado, "datas"]
        linhas.append(
            {
                "estado": estado,
                "episodios": len(do_tipo),
                "datas": int(do_tipo.sum()),
                "maior": int(do_tipo.max()) if len(do_tipo) else 0,
                "com_bloco": int((do_tipo >= blocos).sum()),
                "com_bloco_sensibilidade": int((do_tipo >= blocos_s).sum()),
                "longos": int((do_tipo >= EPISODIO_LONGO).sum()),
            }
        )
    return pd.DataFrame(linhas)


def _limites(tabela: pd.DataFrame, modelo: str) -> dict[str, tuple[float, float]]:
    parte = tabela[tabela["modelo"] == modelo].set_index("medida")
    return {m: (parte.loc[m, "inferior"], parte.loc[m, "superior"]) for m in intervalo.MEDIDAS}


def _categoria(par: tuple[float, float], valores: dict) -> str:
    """Categoria do intervalo de d pelo valor publicado; vazia sem limites (todas as réplicas descartadas)."""
    if any(math.isnan(float(x)) for x in par):
        return ""
    return desfecho.categoria_de_d(desfecho.publicado(par[0]), desfecho.publicado(par[1]), valores)


def _largura(par: tuple[float, float]) -> Decimal | None:
    if any(math.isnan(float(x)) for x in par):
        return None
    return desfecho.publicado(par[1]) - desfecho.publicado(par[0])


def comparar_blocos(
    principal: pd.DataFrame,
    sensibilidade: pd.DataFrame,
    replicas: pd.DataFrame,
    sem_classe: dict[str, str],
    valores: dict,
) -> pd.DataFrame:
    """Uma linha por modelo, na ordem de `principal`: os intervalos dos blocos de sensibilidade publicados, a categoria
    de d (leitura), o desfecho dos passos 1 a 3 e a direção nos dois blocos, se a categoria muda (o desfecho dos passos
    1 a 3 ou a direção; A2), as larguras de d e o descarte."""
    blocos, blocos_principal = int(sensibilidade["blocos"].iloc[0]), int(principal["blocos"].iloc[0])
    linhas = []
    for modelo in dict.fromkeys(principal["modelo"]):
        lado = {"": _limites(principal, modelo), "s": _limites(sensibilidade, modelo)}
        decisao = {k: desfecho.decidir(lim, valores, sem_classe=sem_classe[modelo]) for k, lim in lado.items()}
        categoria = {k: _categoria(lim["d"], valores) for k, lim in lado.items()}
        largura = {k: _largura(lim["d"]) for k, lim in lado.items()}
        muda = (decisao["s"]["desfecho"], decisao["s"]["direcao"]) != (decisao[""]["desfecho"], decisao[""]["direcao"])
        razao = ""
        if largura["s"] is not None and largura[""]:
            razao = str((largura["s"] / largura[""]).quantize(desfecho.DUAS_CASAS, rounding=ROUND_HALF_EVEN))
        d = sensibilidade[(sensibilidade["modelo"] == modelo) & (sensibilidade["medida"] == "d")].iloc[0]
        linhas.append(
            {
                "modelo": modelo,
                "blocos": blocos,
                "blocos_principal": blocos_principal,
                **{f"{m}_publicado": desfecho.limites_publicados(*lado["s"][m]) for m in intervalo.MEDIDAS},
                **{f"{m}_publicado_principal": desfecho.limites_publicados(*lado[""][m]) for m in intervalo.MEDIDAS},
                "categoria_d": categoria["s"],
                "categoria_d_principal": categoria[""],
                "desfecho_passos_1_3": decisao["s"]["desfecho"],
                "desfecho_passos_1_3_principal": decisao[""]["desfecho"],
                "direcao": decisao["s"]["direcao"],
                "direcao_principal": decisao[""]["direcao"],
                "muda_categoria": MUDA if muda else FICA,
                "largura_d_pp": "" if largura["s"] is None else desfecho.impresso(largura["s"]),
                "largura_d_principal_pp": "" if largura[""] is None else desfecho.impresso(largura[""]),
                "largura_razao": razao,
                "validas": int(d["validas"]),
                "taxa_descarte": float(replicas.loc[replicas["modelo"] == modelo, "taxa_descarte"].iloc[0]),
            }
        )
    return pd.DataFrame(linhas, columns=COLUNAS_COMPARACAO)


def blocos_de_sensibilidade(
    contagens: pd.DataFrame,
    principal: pd.DataFrame,
    sem_classe: dict[str, str],
    valores: dict,
    *,
    B: int | None = None,
    lote: int = intervalo.LOTE,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """RF26: os intervalos com `[intervalo] blocos_sensibilidade` (a mesma máquina dos 12, só o bloco trocado) e a
    comparação com os de `principal` (`comparar_blocos`). `B` só existe para os testes. Devolve (intervalos,
    comparação), os intervalos na ordem dos modelos de `principal`."""
    tabela, replicas = intervalo.intervalos(
        contagens, valores, blocos=valores["intervalo"]["blocos_sensibilidade"], B=B, lote=lote
    )
    ordem = {modelo: i for i, modelo in enumerate(dict.fromkeys(principal["modelo"]))}
    tabela = tabela.sort_values("modelo", key=lambda c: c.map(ordem), kind="stable").reset_index(drop=True)
    return tabela, comparar_blocos(principal, tabela, replicas, sem_classe, valores)


def _com_direcao(desfecho_: str, direcao: str) -> str:
    return f"{desfecho_} ({direcao})" if direcao else desfecho_


def linhas_dos_blocos(
    comparacao: pd.DataFrame, tabela_episodios: pd.DataFrame, coluna: str, valores: dict
) -> pd.DataFrame:
    """RF26 em formato longo (as colunas de `verificacoes.csv`): por modelo, os três intervalos publicados, a categoria
    de d, o desfecho dos passos 1 a 3 com a direção, se a categoria muda, a largura de d e o descarte, cada um com o
    valor dos blocos principais na nota; por tipo de dia, os episódios na regra principal."""
    linhas = []
    for linha in comparacao.to_dict("records"):
        blocos, principal = f"blocos de {linha['blocos']}", f"blocos de {linha['blocos_principal']}"
        modelo = linha["modelo"]
        for medida in intervalo.MEDIDAS:
            nota = f"{blocos}; {principal}: {linha[f'{medida}_publicado_principal']}"
            linhas.append(_linha(RF26, modelo, f"intervalo_{medida}", "", linha[f"{medida}_publicado"], nota))
        nota = f"{blocos}; {principal}: {linha['categoria_d_principal']}; leitura (decide so no passo 3)"
        linhas.append(_linha(RF26, modelo, "categoria_d", "", linha["categoria_d"], nota))
        texto = _com_direcao(linha["desfecho_passos_1_3"], linha["direcao"])
        texto_principal = _com_direcao(linha["desfecho_passos_1_3_principal"], linha["direcao_principal"])
        linhas.append(
            _linha(RF26, modelo, "desfecho_passos_1_3", "", texto, f"{blocos}; {principal}: {texto_principal}")
        )
        nota = f"{blocos}; nota obrigatoria na tabela da medida" if linha["muda_categoria"] == MUDA else blocos
        linhas.append(_linha(RF26, modelo, "muda_categoria", "", linha["muda_categoria"], nota))
        nota = f"{blocos}; {principal}: {linha['largura_d_principal_pp']}; razao {linha['largura_razao']}"
        linhas.append(_linha(RF26, modelo, "largura_d_pp", "", linha["largura_d_pp"], nota))
        linhas.append(_linha(RF26, modelo, "taxa_descarte", "", linha["taxa_descarte"], blocos))
    blocos_p, blocos_s = valores["intervalo"]["blocos"], valores["intervalo"]["blocos_sensibilidade"]
    for linha in tabela_episodios.to_dict("records"):
        nota = (
            f"{coluna}; {linha['datas']} datas de teste; maior sequencia {linha['maior']}; "
            f"{linha['com_bloco']} com {blocos_p} datas ou mais; {linha['com_bloco_sensibilidade']} com {blocos_s} "
            f"datas ou mais; {linha['longos']} com {EPISODIO_LONGO} datas ou mais"
        )
        linhas.append(_linha(RF26, "", "episodios", linha["estado"], linha["episodios"], nota))
    return _longa(linhas)


def marcas(comparacao: pd.DataFrame) -> dict[str, str]:
    """A marca de cada modelo na célula do desfecho: `MARCA_BLOCOS`, com o desfecho dos passos 1 a 3 nos blocos de
    sensibilidade, se a categoria muda; vazia se não."""
    return {
        linha["modelo"]: MARCA_BLOCOS.format(
            blocos=linha["blocos"], desfecho=_com_direcao(linha["desfecho_passos_1_3"], linha["direcao"])
        )
        if linha["muda_categoria"] == MUDA
        else ""
        for linha in comparacao.to_dict("records")
    }
