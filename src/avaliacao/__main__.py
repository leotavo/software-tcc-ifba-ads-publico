"""Comando único: `python -m avaliacao --fase 1` e `python -m avaliacao --fase 2 --ate-selecao`.

Fase 1 (fatia R1, LREN3 x logística), nesta ordem: validações de 2013 e 2014 sem preço de 2015 em diante; escolha de
C pela regra do RF13; 22 janelas de teste com o C escolhido; medida, tabela de uma linha e relatório.

`--ate-selecao` para depois da escolha, sem exigir a *tag*, e grava a mensagem da *tag* (C e SHA-256 do
`selecao.csv`). A execução completa confere a *tag* anotada do manifesto no servidor antes de qualquer cálculo e, depois
de refazer a escolha, para se o C ou o `selecao.csv` diferirem dos da mensagem: só então monta o painel inteiro.
Cada execução grava uma pasta em `saidas/` e uma linha em `execucoes.tsv`.

Fase 2 (pacote 8): validações de 2013 e 2014 dos quatro modelos no painel conjunto dos sete ativos, sem preço de 2015
em diante; escolha de cada modelo pela regra do RF13, árvore e RF pela média das dez sementes; 12 tentativas contadas
(RF30). `--ate-selecao` refaz também a seleção da Fase 1 e grava a mensagem da *tag* `[estudo] tag` com as duas
(ADR-0015). Sem `--ate-selecao` (pacote 9), confere essa *tag* antes de qualquer cálculo, refaz a seleção e para se
ela diferir da *tag*; depois, as 22 janelas dos quatro modelos e da linha de base, a tabela da medida sem intervalo, a
tabela por ativo, a nota de precisão e *recall*, a AB por janela e as verificações descritivas.
"""

import argparse
import csv
import hashlib
import json
import platform
from datetime import datetime
from pathlib import Path

import pandas as pd

from avaliacao import manifesto
from avaliacao.execucao import (
    ATIVO,
    MODELO,
    REGISTRO,
    SAIDAS,
    colunas_estado,
    commit_limpo,
    conferir_escolhas_da_tag,
    conferir_tag_do_manifesto,
    ensaio_validacao,
    ensaio_validacao_dos_modelos,
    estabilidade_da_escolha,
    ler_mensagem_da_tag_dos_modelos,
    marcar_saltos,
    mensagem_da_tag,
    mensagem_da_tag_dos_modelos,
    montar_painel,
    previsoes_da_linha_de_base,
    previsoes_de_teste,
    previsoes_de_teste_dos_modelos,
    proventos_listados,
    referencias_do_ajuste,
    registrar,
    sha256_dos_atributos,
    versoes,
)
from avaliacao.medida import (
    ab_das_validacoes,
    ab_por_janela,
    conferir_sementes_do_teste,
    escolher,
    media_dos_tipos,
    medida_do_modelo,
    medida_por_estado,
    nota_precisao_recall,
    selecionar_modelos,
    tabela_por_ativo,
    verificacoes,
)
from avaliacao.saidas import relatorio, relatorio_fase_2, sha256_dos_arquivos, tabela_medida

TAG_MANIFESTO = manifesto.carregar()["estudo"]["tag"]  # ADR-0013, §6e, acréscimo (f); nome só no manifesto (A10)
FORA_FASE_1 = [
    "seis dos sete ativos (Fase 2); a medida é só da LREN3",
    "árvore, Random Forest e gradient boosting (Fase 2)",
    "intervalos, réplicas descartadas e desfecho (Fase 3); as colunas saem vazias na tabela",
    "verificações: regras de estado de 100 e 250, blocos de 20, d sem o BOVA11, linha de base (Fases 2 e 3)",
]
FORA_FASE_2 = [
    "intervalos, réplicas descartadas e desfecho (Fase 3, pacotes 10 e 11); as colunas saem vazias na tabela",
    "teste de estabilidade (pacote 12), T9 e reprodução (pacote 13)",
    "verificações das regras de estado de 100 e 250 e dos blocos de 20 (pacote 14), sobre estas mesmas previsões",
    "tabelas em .tex (com as colunas da Fase 3)",
    "segunda fonte de proventos (RF04): limitação declarada (ADR-0014 do repositório do texto)",
]
VIESES_NAO_TESTADOS = [
    "a sobreposição dos rótulos de dias vizinhos dentro do treino não é corrigida (`3-1-desenho.tex`)",
    "a configuração escolhida em 2013 e 2014 pode envelhecer até 2025 (`3-1-desenho.tex`)",
    "a análise não é cega: houve contas preliminares sobre o período de teste (`[estudo] analise`)",
]


def _registrar(inicio: datetime, commit: str, comando: str, pasta, aquecimento: dict, linhas: int, refs: dict) -> None:
    somas = pasta / "SHA256SUMS"
    registrar(
        {
            "inicio": inicio.isoformat(timespec="seconds"),
            "fim": datetime.now().astimezone().isoformat(timespec="seconds"),
            "commit": commit,
            "comando": comando,
            "cortes": ",".join(aquecimento),
            "linhas": linhas,
            "aquecimento_fora": ";".join(f"{j}={n['treino']}/{n['avaliacao']}" for j, n in aquecimento.items()),
            **refs,
            "saida": _relativo(somas),
            "saida_sha256": hashlib.sha256(somas.read_bytes()).hexdigest(),
            "versoes": versoes(),
            "maquina": _maquina(),
        },
        REGISTRO,
    )


def _relativo(caminho: Path) -> str:
    """Caminho relativo à raiz do repositório, como vai para `execucoes.tsv`; absoluto se estiver fora dela."""
    return (caminho.relative_to(manifesto.RAIZ) if caminho.is_relative_to(manifesto.RAIZ) else caminho).as_posix()


def _maquina() -> str:
    return f"{platform.node()}; {platform.platform()}; {platform.processor()}"


def selecao_da_fase_1(valores: dict, pasta) -> tuple:
    """Validações da LREN3 x logística e escolha de C (RF13), com a verificação do RF24.

    Grava `previsoes-validacao.csv` e `selecao.csv` em `pasta`. Devolve as previsões, o aquecimento, o C, o C pelos
    tipos, a tabela, o SHA-256 dela e a tabela do RF24. Usada pela Fase 1 e pela seleção da Fase 2, que junta as duas
    na mensagem da *tag* (ADR-0015).
    """
    estado = colunas_estado(valores)[0]
    periodos = valores["periodos"]
    teste_inicio = pd.Timestamp(f"{periodos['teste_inicio']}-01-01")
    grade = valores["grade"]["logistica"]["C"]
    validacao, aquecimento, _ = ensaio_validacao(valores)  # contagem por ativo: Fase 2 (pacote 9)
    validacao.to_csv(pasta / "previsoes-validacao.csv", index=False, lineterminator="\n")
    medias = ab_das_validacoes(validacao, "C", teste_inicio, periodos["validacao"])
    C = escolher(medias, "C", grade)
    tipos = media_dos_tipos(validacao, "C", estado)  # RF24: depois da escolha, sem poder pará-la
    C_tipos = escolher(tipos, "C", grade, "ab_media_tipos")
    selecao = medias.merge(tipos, on="C").assign(modelo=MODELO, escolhida=lambda t: t["C"] == C)
    selecao.to_csv(pasta / "selecao.csv", index=False, lineterminator="\n")
    selecao_sha256 = hashlib.sha256((pasta / "selecao.csv").read_bytes()).hexdigest()
    return validacao, aquecimento, C, C_tipos, selecao, selecao_sha256, tipos


def fase_1(ate_selecao: bool) -> None:
    comando = "python -m avaliacao --fase 1" + (" --ate-selecao" if ate_selecao else "")
    commit = commit_limpo()
    tag = None if ate_selecao else conferir_tag_do_manifesto(TAG_MANIFESTO)  # antes de qualquer cálculo
    valores = manifesto.carregar()
    inicio = datetime.now().astimezone()
    pasta = SAIDAS / f"fase1-{inicio:%Y%m%dT%H%M%S}-{commit}"
    pasta.mkdir(parents=True)
    estado = colunas_estado(valores)[0]
    grade = valores["grade"]["logistica"]["C"]
    validacao, aquecimento, C, C_tipos, selecao, selecao_sha256, tipos = selecao_da_fase_1(valores, pasta)
    refs = {k: validacao[k].iloc[0] for k in ("eventos_sha256", "proventos_sha256")}
    print(f"C escolhido: {C} (pela média dos tipos de dia: {C_tipos})")
    if ate_selecao:
        (pasta / "mensagem-tag.txt").write_text(mensagem_da_tag(C, selecao_sha256), "utf-8", newline="\n")
        (pasta / "SHA256SUMS").write_text(sha256_dos_arquivos(pasta), "utf-8", newline="\n")
        _registrar(inicio, commit, comando, pasta, aquecimento, len(validacao), refs)
        print(f"mensagem da tag em {_relativo(pasta / 'mensagem-tag.txt')}")
        return
    if float(tag["C"]) != C or tag["selecao_sha256"] != selecao_sha256:
        raise RuntimeError(
            f"a escolha difere da registrada na tag {TAG_MANIFESTO}: C {C} contra {tag['C']}; "
            f"selecao.csv {selecao_sha256} contra {tag['selecao_sha256']}"
        )

    painel = montar_painel(valores)
    saltos = marcar_saltos(painel, valores)
    saltos.to_csv(pasta / "saltos-marcados.csv", index=False, lineterminator="\n", date_format="%Y-%m-%d")
    if not saltos.empty:
        print(f"alarme: {len(saltos)} salto(s) marcado(s) em saltos-marcados.csv; conferir à mão (RF05)")
    teste, aquecimento_teste = previsoes_de_teste(painel, C, valores, referencias_do_ajuste(valores))
    teste.to_csv(pasta / "previsoes-teste.csv", index=False, lineterminator="\n")
    medida = medida_por_estado(teste, estado)
    tabela_medida([{"modelo": MODELO, "ativos": ATIVO, "configuracao": f"C={C}", **medida}]).to_csv(
        pasta / "tabela-medida.csv", index=False, lineterminator="\n"
    )
    fim = datetime.now().astimezone()
    aquecimento_todo = {**aquecimento, **aquecimento_teste}
    motivos = "; ".join(m for m in tipos["motivo"] if m)
    texto = relatorio(
        {
            "fase": 1,
            "commit": commit,
            "tag": TAG_MANIFESTO,
            "tag_objeto": f"{tag['objeto']}, commit {tag['commit']}",
            "comando": comando,
            "inicio": inicio.isoformat(timespec="seconds"),
            "fim": fim.isoformat(timespec="seconds"),
            "duracao": str(fim - inicio).split(".")[0],
            "maquina": _maquina(),
            "versoes": versoes(),
            **refs,
            "tentativas": len(grade),
            "modelo": MODELO,
            "parametro": "C",
            "escolha": C,
            "escolha_tipos": C_tipos if C_tipos is not None else f"indefinida ({motivos})",
            "selecao_md": f"```\n{selecao.to_string(index=False)}\n```",
            "ativos": ATIVO,
            "janelas": len(aquecimento_teste),
            "linhas_teste": len(teste),
            "saltos_marcados": len(saltos),
            "medida": medida,
            "aquecimento": aquecimento_todo,
            "fora": FORA_FASE_1,
            "vieses": VIESES_NAO_TESTADOS,
        }
    )
    (pasta / "relatorio-execucao.md").write_text(texto, "utf-8", newline="\n")
    (pasta / "SHA256SUMS").write_text(sha256_dos_arquivos(pasta), "utf-8", newline="\n")
    _registrar(inicio, commit, comando, pasta, aquecimento_todo, len(validacao) + len(teste), refs)
    print(f"AB alta {medida['ab_alta']:.4f}; AB baixa {medida['ab_baixa']:.4f}; d {medida['d']:+.4f}; em {pasta.name}")


def fase_2(ate_selecao: bool, medida: Path | None = None) -> None:
    """Fase 2: seleção (`--ate-selecao`, pacote 8), execução completa (pacote 9) ou só a etapa B (`--medida`)."""
    if ate_selecao:
        selecao_da_fase_2()
    elif medida is not None:
        fase_2_medida(medida)
    else:
        fase_2_completa()


# Painel 92 (A5 da crítica do pacote 9, X**): a etapa A fica registrada antes da etapa B; a etapa B lê as previsões do
# disco, conferidas contra a linha da etapa A em `execucoes.tsv`, e grava numa pasta própria. O comando no registro vai
# na forma executável, com o marcador da etapa como comentário.
COMANDO_FASE_2 = "python -m avaliacao --fase 2"
MARCA_ETAPA_A = "  # etapa A"
MARCA_ETAPA_B = "  # etapa B"
LIDOS_PELA_ETAPA_B = (
    "etapa-a.json",
    "selecao.csv",
    "previsoes-teste.csv",
    "previsoes-linha-de-base.csv",
    "saltos-marcados.csv",
    "proventos-listados.csv",
)


def fase_2_completa() -> None:
    """Confere a *tag*, roda a etapa A (registrada) e, no mesmo processo, a etapa B na subpasta `medida/`.

    A etapa A não escreve mais nada no nível de cima da pasta depois de registrada: tabelas, relatório e o `SHA256SUMS`
    da etapa B ficam em `medida/`. Uma falha na etapa B deixa a etapa A registrada, e `--medida <pasta>` a refaz sem
    treinar de novo.
    """
    commit = commit_limpo()
    tag = conferir_tag_do_manifesto(TAG_MANIFESTO)  # antes de qualquer cálculo (RNF7; ADR-0015)
    valores = manifesto.carregar()
    campos = ler_mensagem_da_tag_dos_modelos(tag["mensagem"], list(valores["grade"]))
    inicio = datetime.now().astimezone()
    pasta = SAIDAS / f"fase2-{inicio:%Y%m%dT%H%M%S}-{commit}"
    pasta.mkdir(parents=True)
    etapa_a_fase_2(pasta, valores, campos, tag, commit, inicio)
    origem = conferir_origem_da_etapa_b(pasta)
    etapa_b_fase_2(origem, pasta / "medida", valores, commit, COMANDO_FASE_2 + MARCA_ETAPA_B)


def etapa_a_fase_2(pasta: Path, valores: dict, campos: dict, tag: dict, commit: str, inicio: datetime) -> None:
    """Etapa A da Fase 2: seleção refeita e conferida contra a *tag*; só então o painel inteiro e as previsões.

    Ordem: seleção no painel canônico cortado antes de 2015 e conferência de valor, `selecao.csv`, matriz de atributos e
    tentativas (`conferir_escolhas_da_tag`); painel inteiro dos sete ativos; alarme de saltos; proventos listados;
    previsões dos quatro (sementes conferidas) e da linha de base. Grava `etapa-a.json` com o que a etapa B precisa e
    não está nos CSV, o `SHA256SUMS` da pasta e uma linha em `execucoes.tsv`.
    """
    estado = colunas_estado(valores)[0]
    validacao, aquecimento, contagem, painel_cortado = ensaio_validacao_dos_modelos(valores)
    validacao.to_csv(pasta / "previsoes-validacao.csv", index=False, lineterminator="\n")
    contagem.to_csv(pasta / "contagem-por-ativo.csv", index=False, lineterminator="\n")
    selecao, por_semente = selecionar_modelos(validacao, valores, estado)
    selecao.to_csv(pasta / "selecao.csv", index=False, lineterminator="\n")
    por_semente.to_csv(pasta / "ab-validacao-por-semente.csv", index=False, lineterminator="\n")
    escolhas = dict(selecao.loc[selecao["escolhida"], ["modelo", "valor"]].itertuples(index=False))
    conferir_escolhas_da_tag(
        campos,
        escolhas,
        hashlib.sha256((pasta / "selecao.csv").read_bytes()).hexdigest(),
        sha256_dos_atributos(painel_cortado, valores),
        selecao.attrs["tentativas"],
    )

    painel = montar_painel(valores, ativos=valores["ativos"]["codigos"])
    saltos = marcar_saltos(painel, valores)
    saltos.to_csv(pasta / "saltos-marcados.csv", index=False, lineterminator="\n", date_format="%Y-%m-%d")
    listados = proventos_listados(painel, valores)  # crítica do pacote 9, A4: prometida pelo manifesto
    listados.to_csv(pasta / "proventos-listados.csv", index=False, lineterminator="\n")
    refs = referencias_do_ajuste(valores)
    teste, aquecimento_teste = previsoes_de_teste_dos_modelos(painel, escolhas, valores, refs)
    conferir_sementes_do_teste(teste, valores)  # crítica do pacote 9, A1
    teste.to_csv(pasta / "previsoes-teste.csv", index=False, lineterminator="\n")
    base = previsoes_da_linha_de_base(painel, valores, refs)
    base.to_csv(pasta / "previsoes-linha-de-base.csv", index=False, lineterminator="\n")

    fim = datetime.now().astimezone()
    aquecimento_todo = {**aquecimento, **aquecimento_teste}
    resumo = {
        "commit": commit,
        "tag": TAG_MANIFESTO,
        "tag_objeto": tag["objeto"],
        "tag_commit": tag["commit"],
        "inicio": inicio.isoformat(timespec="seconds"),
        "fim": fim.isoformat(timespec="seconds"),
        "tentativas": selecao.attrs["tentativas"],
        "escolhas": {modelo: repr(valor) for modelo, valor in escolhas.items()},
        "parametros": {modelo: _parametro_escolhido(selecao, modelo) for modelo in escolhas},
        "aquecimento": aquecimento_todo,
        **refs,
        "maquina": _maquina(),
        "versoes": versoes(),
    }
    (pasta / "etapa-a.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2) + "\n", "utf-8", newline="\n")
    (pasta / "SHA256SUMS").write_text(sha256_dos_arquivos(pasta), "utf-8", newline="\n")
    linhas = len(validacao) + len(teste) + len(base)
    _registrar(inicio, commit, COMANDO_FASE_2 + MARCA_ETAPA_A, pasta, aquecimento_todo, linhas, refs)


def _ler_registro() -> list[dict]:
    if not REGISTRO.exists():
        return []
    with REGISTRO.open(encoding="utf-8", newline="") as arquivo:
        return list(csv.DictReader(arquivo, delimiter="\t"))


def conferir_origem_da_etapa_b(pasta: Path) -> Path:
    """Para se a pasta não for de uma etapa A registrada e intacta; devolve a pasta (painel 92, X**).

    A âncora é a linha de etapa A em `execucoes.tsv` cujo `saida` é `<pasta>/SHA256SUMS`: o SHA-256 desse arquivo tem de
    ser o `saida_sha256` dela, e cada arquivo listado nele tem de ter o SHA-256 listado. Só os arquivos listados são
    conferidos, sem recalcular a pasta (que pode já ter `medida/`); cada arquivo que a etapa B lê tem de estar na lista.
    """
    somas = pasta / "SHA256SUMS"
    saida = _relativo(somas)
    linhas = [
        linha
        for linha in _ler_registro()
        if linha["saida"] == saida and linha["comando"] == COMANDO_FASE_2 + MARCA_ETAPA_A
    ]
    if not linhas:
        raise RuntimeError(f"{saida}: nenhuma etapa A da Fase 2 registrada em {REGISTRO.name} com esta saída")
    if not somas.exists() or hashlib.sha256(somas.read_bytes()).hexdigest() != linhas[-1]["saida_sha256"]:
        raise RuntimeError(f"{saida}: SHA256SUMS diferente do registrado na etapa A")
    listados = {}
    for linha in somas.read_text("utf-8").splitlines():
        soma, nome = linha.split("  ", 1)
        listados[nome] = soma
    faltam = [nome for nome in LIDOS_PELA_ETAPA_B if nome not in listados]
    if faltam:
        raise RuntimeError(f"{saida}: arquivos da etapa B fora do SHA256SUMS da etapa A: {faltam}")
    for nome, soma in listados.items():
        arquivo = pasta / nome
        if not arquivo.exists() or hashlib.sha256(arquivo.read_bytes()).hexdigest() != soma:
            raise RuntimeError(f"{saida}: {nome} difere do SHA256SUMS registrado na etapa A")
    return pasta


def _selecao_lida(caminho: Path, valores: dict) -> pd.DataFrame:
    """`selecao.csv` com cada valor de volta ao da grade (8, e não 8.0), como `selecionar_modelos` o devolve."""
    selecao = pd.read_csv(caminho, dtype={"valor": str, "motivo": str}, keep_default_na=False)
    selecao["motivo"] = selecao["motivo"].fillna("")
    for coluna in ("escolhida", "escolhida_tipos"):
        selecao[coluna] = selecao[coluna].astype(str) == "True"
    valores_grade = []
    for modelo, texto in zip(selecao["modelo"], selecao["valor"], strict=True):
        grade = valores["grade"][modelo][selecao.loc[selecao["modelo"] == modelo, "parametro"].iloc[0]]
        valores_grade.append(next(g for g in grade if float(g) == float(texto)))
    selecao["valor"] = pd.Series(valores_grade, dtype=object)
    return selecao


def _previsoes_lidas(caminho: Path) -> pd.DataFrame:
    tipos = {"semente": "Int64", "semente_manifesto": "Int64", "ativo": str, "janela": str, "modelo": str}
    return pd.read_csv(
        caminho, dtype=tipos, keep_default_na=False, na_values={"semente": [""], "semente_manifesto": [""]}
    )


def etapa_b_fase_2(origem: Path, saida: Path, valores: dict, commit: str, comando: str) -> None:
    """Etapa B da Fase 2 a partir das previsões gravadas e conferidas: tabelas sem intervalo, verificações e relatório.

    Lê só arquivos de `origem` listados no `SHA256SUMS` da etapa A (`conferir_origem_da_etapa_b` vem antes); não treina
    e não importa `modelos`. Grava em `saida`, nunca em `origem`: a tabela da medida, a tabela por ativo, a nota de
    precisão e *recall*, a AB por janela, as verificações, o relatório e o `SHA256SUMS` de `saida`, e uma linha em
    `execucoes.tsv`.
    """
    inicio = datetime.now().astimezone()
    saida.mkdir(parents=True)
    resumo = json.loads((origem / "etapa-a.json").read_text("utf-8"))
    estado = colunas_estado(valores)[0]
    referencia = valores["ativos"]["referencia_estado"]
    selecao = _selecao_lida(origem / "selecao.csv", valores)
    selecao.attrs["tentativas"] = resumo["tentativas"]
    teste = _previsoes_lidas(origem / "previsoes-teste.csv")
    base = _previsoes_lidas(origem / "previsoes-linha-de-base.csv")
    conferir_sementes_do_teste(teste, valores)
    saltos = pd.read_csv(origem / "saltos-marcados.csv")
    listados = pd.read_csv(origem / "proventos-listados.csv", dtype=str, keep_default_na=False)

    modelos = list(resumo["escolhas"])
    medidas = {modelo: medida_do_modelo(teste[teste["modelo"] == modelo], estado) for modelo in modelos}
    linhas_tabela = [
        {
            "modelo": modelo,
            "ativos": len(valores["ativos"]["codigos"]),
            "configuracao": f"{resumo['parametros'][modelo]}={resumo['escolhas'][modelo]}",
            **medida,
        }
        for modelo, medida in medidas.items()
    ]
    tabela = tabela_medida(linhas_tabela)
    tabela.to_csv(saida / "tabela-medida.csv", index=False, lineterminator="\n")
    tabela_por_ativo(teste, estado).to_csv(saida / "tabela-por-ativo.csv", index=False, lineterminator="\n")
    nota_precisao_recall(teste, estado).to_csv(saida / "nota-precisao-recall.csv", index=False, lineterminator="\n")
    ab_por_janela(teste, estado).to_csv(saida / "ab-por-janela.csv", index=False, lineterminator="\n")
    leituras = verificacoes(teste, base, selecao, estado, referencia)
    leituras.to_csv(saida / "verificacoes.csv", index=False, lineterminator="\n")

    fim = datetime.now().astimezone()
    refs = {k: resumo[k] for k in ("eventos_sha256", "proventos_sha256")}
    texto = relatorio_fase_2(
        {
            "commit": f"{commit} (etapa B); {resumo['commit']} (etapa A, em `{_relativo(origem)}`)",
            "tag": resumo["tag"],
            "tag_objeto": f"{resumo['tag_objeto']}, commit {resumo['tag_commit']}",
            "comando": comando,
            "inicio": f"{resumo['inicio']} (etapa A); {inicio.isoformat(timespec='seconds')} (etapa B)",
            "fim": fim.isoformat(timespec="seconds"),
            "duracao": str(fim - inicio).split(".")[0] + " (etapa B)",
            "maquina": _maquina(),
            "versoes": versoes(),
            **refs,
            "tentativas": resumo["tentativas"],
            "selecao_md": f"```\n{selecao.to_string(index=False)}\n```",
            "ativos": ", ".join(valores["ativos"]["codigos"]),
            "janelas": len(teste["janela"].unique()),
            "linhas_teste": {modelo: int((teste["modelo"] == modelo).sum()) for modelo in modelos},
            "tabela_md": f"```\n{tabela.to_string(index=False)}\n```",
            "verificacoes_md": f"```\n{leituras.to_string(index=False)}\n```",
            "saltos_marcados": len(saltos),
            "listados": len(listados),
            "listados_md": f"```\n{listados.to_string(index=False)}\n```" if len(listados) else "(nenhuma data)",
            "aquecimento": resumo["aquecimento"],
            "fora": FORA_FASE_2,
            "vieses": VIESES_NAO_TESTADOS,
        }
    )
    (saida / "relatorio-execucao.md").write_text(texto, "utf-8", newline="\n")
    (saida / "SHA256SUMS").write_text(sha256_dos_arquivos(saida), "utf-8", newline="\n")
    _registrar(inicio, commit, comando, saida, resumo["aquecimento"], len(teste) + len(base), refs)
    for modelo, medida in medidas.items():
        print(f"{modelo}: AB alta {medida['ab_alta']:.4f}; AB baixa {medida['ab_baixa']:.4f}; d {medida['d']:+.4f}")
    print(f"em {_relativo(saida)}")


def fase_2_medida(origem: Path) -> None:
    """`--fase 2 --medida <pasta>`: só a etapa B, a partir de uma etapa A registrada e intacta (painel 92, X**).

    Exige *commit* limpo e a *tag* do manifesto; confere a origem contra a linha da etapa A em `execucoes.tsv`; grava em
    `saidas/fase2-medida-<início>-<commit>/`, nunca na pasta de origem. É a demonstração da defesa.
    """
    commit = commit_limpo()
    conferir_tag_do_manifesto(TAG_MANIFESTO)
    valores = manifesto.carregar()
    origem = conferir_origem_da_etapa_b(Path(origem).resolve())
    saida = SAIDAS / f"fase2-medida-{datetime.now().astimezone():%Y%m%dT%H%M%S}-{commit}"
    etapa_b_fase_2(origem, saida, valores, commit, f"{COMANDO_FASE_2} --medida {_relativo(origem)}")


def _parametro_escolhido(selecao: pd.DataFrame, modelo: str) -> str:
    return str(selecao.loc[selecao["modelo"] == modelo, "parametro"].iloc[0])


def selecao_da_fase_2() -> None:
    """Seleção dos quatro modelos nas validações de 2013 e 2014, no painel conjunto (pacote 8)."""
    comando = "python -m avaliacao --fase 2 --ate-selecao"
    commit = commit_limpo()
    valores = manifesto.carregar()
    inicio = datetime.now().astimezone()
    pasta = SAIDAS / f"fase2-{inicio:%Y%m%dT%H%M%S}-{commit}"
    pasta.mkdir(parents=True)
    estado = colunas_estado(valores)[0]

    pasta_fase_1 = pasta / "fase1"
    pasta_fase_1.mkdir()
    _, _, C, _, _, selecao_fase_1_sha256, _ = selecao_da_fase_1(valores, pasta_fase_1)  # ADR-0015: as duas numa tag
    validacao, aquecimento, contagem, painel = ensaio_validacao_dos_modelos(valores)
    validacao.to_csv(pasta / "previsoes-validacao.csv", index=False, lineterminator="\n")
    contagem.to_csv(pasta / "contagem-por-ativo.csv", index=False, lineterminator="\n")
    selecao, por_semente = selecionar_modelos(validacao, valores, estado)
    selecao.to_csv(pasta / "selecao.csv", index=False, lineterminator="\n")
    por_semente.to_csv(pasta / "ab-validacao-por-semente.csv", index=False, lineterminator="\n")
    selecao_sha256 = hashlib.sha256((pasta / "selecao.csv").read_bytes()).hexdigest()
    escolhas = dict(selecao.loc[selecao["escolhida"], ["modelo", "valor"]].itertuples(index=False))
    estabilidade = estabilidade_da_escolha(painel, valores, "hist_gradient_boosting")  # crítica do pacote 8, A1
    estabilidade.to_csv(pasta / "estabilidade-gb.csv", index=False, lineterminator="\n")
    tentativas = selecao.attrs["tentativas"]
    (pasta / "mensagem-tag.txt").write_text(
        mensagem_da_tag_dos_modelos(
            escolhas, selecao_sha256, sha256_dos_atributos(painel, valores), tentativas, C, selecao_fase_1_sha256
        ),
        "utf-8",
        newline="\n",
    )
    (pasta / "SHA256SUMS").write_text(sha256_dos_arquivos(pasta), "utf-8", newline="\n")
    refs = {k: validacao[k].iloc[0] for k in ("eventos_sha256", "proventos_sha256")}
    _registrar(inicio, commit, comando, pasta, aquecimento, len(validacao), refs)
    vitorias = estabilidade["escolhida"].value_counts().to_dict()
    print(f"{tentativas} tentativas; escolhas: {escolhas}; GB sob perturbação de 1e-14: {vitorias}; em {pasta.name}")


def main(argumentos: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m avaliacao", description="Avaliação do TCC (comando único).")
    parser.add_argument("--fase", type=int, choices=[1, 2], required=True, help="a fase 3 entra nos pacotes 10 a 15")
    parser.add_argument("--ate-selecao", action="store_true", help="para depois da escolha, sem ler 2015+")
    parser.add_argument(
        "--medida", type=Path, metavar="PASTA", help="fase 2: só a etapa B, a partir da etapa A registrada em PASTA"
    )
    lidos = parser.parse_args(argumentos)
    if lidos.medida is not None and (lidos.fase != 2 or lidos.ate_selecao):
        parser.error("--medida só vale com --fase 2 e sem --ate-selecao")
    if lidos.fase == 1:
        fase_1(lidos.ate_selecao)
    else:
        fase_2(lidos.ate_selecao, lidos.medida)


if __name__ == "__main__":
    main()
