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

Fase 3 (pacote 10): `--fase 3 --medida <pasta>` parte da etapa A registrada da Fase 2 (as mesmas previsões; a Fase 3
não treina) e acrescenta à etapa B os 12 intervalos por blocos de datas, a taxa de descarte e a menor contagem por
célula nas réplicas (`intervalo.py`). Pacote 11: o desfecho de cada modelo pela regra do texto (`desfecho.py`), com
a fronteira em duas casas; um tipo de dia sem as duas classes no teste dá "não estimável" sem parar a etapa B.
Pacote 12: o teste de estabilidade no tempo (11 retiradas de um ano, `retiradas.csv`) e o rebaixamento do passo 4.
Pacote 13: o T9 (centragem da máquina de medida, `t9.csv`; `centragem.py`) e a reprodução (RNF1: duas execuções da
etapa B dão os mesmos arquivos, salvo o relatório, que traz horários, duração e máquina). Pacote 14: as verificações
fora dos 12 intervalos (`sensibilidade.py`): d nas regras de estado alternativas (RF25) e os intervalos com blocos de
20, com os episódios de cada tipo de dia (RF26), em `verificacoes.csv` e `intervalos-blocos-<n>.csv`; se a categoria
muda com os blocos de 20, a célula do desfecho na tabela da medida leva a marca.

Pacote 15: `--fase 3` sem `--medida` é a execução congelada, o estudo num comando (RNF1, história 1): as guardas da
Fase 3 antes de qualquer cálculo, a etapa A (registrada) e a etapa B da Fase 3 na subpasta `medida/`, cada uma com a sua
linha em `execucoes.tsv`; a Fase 3 grava também as duas tabelas do texto em LaTeX (RF16, RF17). `--comparar A B`
confere duas execuções congeladas pelos `SHA256SUMS` (só o relatório pode diferir; `congelada.py`), e `--congelar A B`
grava em `congelada/` o conteúdo da *tag* (previsões sem rótulo, G4) e a mensagem dela.

Pacote 18 (G4, alternativa C, e V3; decisões do autor de 13/11/2026): a reprodução por terceiro. `--baixar` traz os
ZIPs do COTAHIST e confere cada um pelo SHA-256 do manifesto; `--coletar` roda a coleta do portal (os *scripts* de
`coleta/`) e grava em `dados/` os dois arquivos, pelos bytes do manifesto ou, se o portal mudou uma linha, pela tabela
de fatores versionada; `--fatores` confere a coleta em `dados/` contra essa tabela; `--historia-6` recoloca o rótulo nas
previsões da *tag* com os dados da B3 e refaz só a etapa B, sem treinar e sem registro, comparando com a *tag*.
"""

import argparse
import csv
import gzip
import hashlib
import json
import platform
import shutil
import time
import tracemalloc
from datetime import datetime
from pathlib import Path

import pandas as pd

from avaliacao import (
    centragem,
    congelada,
    cvm,
    desfecho,
    diferenca,
    fatores,
    intervalo,
    manifesto,
    obtencao,
    sensibilidade,
)
from avaliacao.cvm import conferir_segunda_fonte, divergencias_da_execucao
from avaliacao.dados import conferir, ler_zips
from avaliacao.execucao import (
    ATIVO,
    MODELO,
    REGISTRO,
    SAIDAS,
    codigo_da_execucao,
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
    registro_no_commit,
    sha256_dos_atributos,
    versoes,
)
from avaliacao.medida import (
    ab_das_validacoes,
    ab_por_janela,
    conferir_sementes_do_teste,
    contagens_por_semente,
    escolher,
    media_dos_tipos,
    medida_do_modelo,
    medida_nao_estimavel,
    medida_por_estado,
    nota_precisao_recall,
    selecionar_modelos,
    tabela_por_ativo,
    verificacoes,
)
from avaliacao.saidas import (
    relatorio,
    relatorio_fase_2,
    sha256_dos_arquivos,
    tabela_medida,
    tex_tabela_medida,
    tex_tabela_por_ativo,
)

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
    "tabelas em .tex (Fase 3)",
    "intervalo da diferença modelo − linha de base (V5, pacote 19; Fase 3)",
    "segunda fonte de proventos (RF04, pacote 17): as linhas sem documento selecionado no IPE ficam com o valor"
    " do portal, sem segunda fonte; contadas no relatório e listadas em cruzamento-proventos.csv",
]
FORA_FASE_3 = [
    "segunda fonte de proventos (RF04, pacote 17): as linhas sem documento selecionado no IPE ficam com o valor"
    " do portal, sem segunda fonte; contadas no relatório e listadas em cruzamento-proventos.csv",
]
COLUNAS_RETIRADAS_MD = [
    "modelo",
    "ano_retirado",
    "segmentos",
    "situacao",
    "d_publicado",
    "categoria_d",
    "muda_categoria",
    "largura_pp",
    "largura_completo_pp",
    "largura_razao",
    "validas",
    "taxa_descarte",
    "motivo",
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


PARCIAL = ".parcial"  # G7 (pacote 16): sufixo da pasta enquanto a etapa grava
TENTATIVAS_RENAME = 5  # crítica do pacote 16, A4: o Windows pode negar o rename logo depois de gravar


def _pasta_parcial(final: Path) -> Path:
    """Cria e devolve `<final>.parcial`, onde a etapa grava (G7, decisão do autor de 13/11/2026, pacote 16).

    Só `_concluir`, depois do `SHA256SUMS` e antes da linha em `execucoes.tsv`, a renomeia para `final`: pasta sem o
    sufixo é etapa completa, e o registro vem logo depois (crítica do pacote 16, A4). A parcial é por etapa: na
    congelada, se a etapa B falhar, fica `fase3-…/` sem sufixo (etapa A completa e registrada) com `medida.parcial/`
    dentro, e `--fase 3 --medida` refaz a etapa B. Para se `final` ou a parcial já existirem (sobra de tentativa
    interrompida fica para quem a abrir, sem nada gravado por cima).
    """
    parcial = final.with_name(final.name + PARCIAL)
    if final.exists() or parcial.exists():
        raise RuntimeError(f"{_relativo(final)}: a pasta ou a parcial já existe")
    parcial.mkdir(parents=True)
    return parcial


def _concluir(parcial: Path) -> Path:
    """Renomeia a pasta parcial para o nome final e o devolve (G7). Rename negado pelo sistema (`PermissionError`, que o
    Windows dá quando outro processo ainda segura um arquivo recém-gravado) tenta de novo, com espera crescente, até
    `TENTATIVAS_RENAME` vezes; depois, para com a parcial no lugar (crítica do pacote 16, A4)."""
    final = parcial.with_name(parcial.name.removesuffix(PARCIAL))
    for tentativa in range(1, TENTATIVAS_RENAME + 1):
        try:
            parcial.rename(final)
            return final
        except PermissionError:
            if tentativa == TENTATIVAS_RENAME:
                raise
            time.sleep(0.2 * tentativa)
    raise AssertionError("inalcançável")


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


def _conferir_v1b(valores: dict) -> dict[str, int]:
    """A regra V1b cumprida (pacote 17, §5) antes de qualquer cálculo de uma execução registrada: a Fase 1, a seleção da
    Fase 2 (painel 97, A3) e a etapa A."""
    proventos = manifesto.pasta_dados(valores) / valores["dados"]["proventos"]
    return conferir_segunda_fonte(valores, manifesto.RAIZ, proventos)


def fase_1(ate_selecao: bool) -> None:
    comando = "python -m avaliacao --fase 1" + (" --ate-selecao" if ate_selecao else "")
    commit = commit_limpo()
    tag = None if ate_selecao else conferir_tag_do_manifesto(TAG_MANIFESTO)  # antes de qualquer cálculo
    valores = manifesto.carregar()
    _conferir_v1b(valores)  # painel 97, A3 (X de J4): a Fase 1 também registra e lê os proventos com as correções
    inicio = datetime.now().astimezone()
    pasta = _pasta_parcial(SAIDAS / f"fase1-{inicio:%Y%m%dT%H%M%S}-{commit}")
    estado = colunas_estado(valores)[0]
    grade = valores["grade"]["logistica"]["C"]
    validacao, aquecimento, C, C_tipos, selecao, selecao_sha256, tipos = selecao_da_fase_1(valores, pasta)
    refs = {k: validacao[k].iloc[0] for k in ("eventos_sha256", "proventos_sha256")}
    print(f"C escolhido: {C} (pela média dos tipos de dia: {C_tipos})")
    if ate_selecao:
        (pasta / "mensagem-tag.txt").write_text(mensagem_da_tag(C, selecao_sha256), "utf-8", newline="\n")
        (pasta / "SHA256SUMS").write_text(sha256_dos_arquivos(pasta), "utf-8", newline="\n")
        pasta = _concluir(pasta)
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
            "proventos_arquivo": valores["dados"]["proventos"],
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
    pasta = _concluir(pasta)
    _registrar(inicio, commit, comando, pasta, aquecimento_todo, len(validacao) + len(teste), refs)
    print(f"AB alta {medida['ab_alta']:.4f}; AB baixa {medida['ab_baixa']:.4f}; d {medida['d']:+.4f}; em {pasta.name}")


def fase_3(medida: Path | None) -> None:
    """Fase 3: só a etapa B a partir de uma etapa A registrada (`--medida`, pacotes 10 a 14) ou a execução congelada,
    etapa A e etapa B (pacote 15)."""
    if medida is None:
        fase_3_congelada()
    else:
        fase_3_medida(medida)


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
COMANDO_FASE_3 = "python -m avaliacao --fase 3"  # a execução congelada (pacote 15)
MARCA_ETAPA_A = "  # etapa A"
MARCA_ETAPA_B = "  # etapa B"
ETAPAS_A = (COMANDO_FASE_2 + MARCA_ETAPA_A, COMANDO_FASE_3 + MARCA_ETAPA_A)  # origens aceitas pela etapa B
PASTA_DA_TAG = manifesto.RAIZ / "congelada"  # o que vai para a tag da execução congelada (pacote 15)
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
    parcial = _pasta_parcial(SAIDAS / f"fase2-{inicio:%Y%m%dT%H%M%S}-{commit}")
    pasta = etapa_a_fase_2(parcial, valores, campos, tag, commit, inicio)
    origem = conferir_origem_da_etapa_b(pasta)
    etapa_b_fase_2(origem, pasta / "medida", valores, commit, COMANDO_FASE_2 + MARCA_ETAPA_B)


def fase_3_congelada() -> None:
    """`--fase 3` sem `--medida` (pacote 15): a execução congelada, o estudo num comando (RNF1, história 1).

    *Commit* limpo, *tag* do manifesto e as guardas da Fase 3 (gerador, regra de decisão, estabilidade, T9 e
    verificações) antes de qualquer cálculo; depois, a etapa A da Fase 2, registrada com o comando da Fase 3, e, no
    mesmo processo, a etapa B da Fase 3 em `medida/`. Grava em `saidas/fase3-<início>-<commit>/`.
    """
    commit = commit_limpo()
    tag = conferir_tag_do_manifesto(TAG_MANIFESTO)  # antes de qualquer cálculo (RNF7; ADR-0015)
    valores = manifesto.carregar()
    _conferencias_da_fase_3(valores)  # antes de treinar: manifesto errado não gasta a etapa A
    campos = ler_mensagem_da_tag_dos_modelos(tag["mensagem"], list(valores["grade"]))
    inicio = datetime.now().astimezone()
    parcial = _pasta_parcial(SAIDAS / f"fase3-{inicio:%Y%m%dT%H%M%S}-{commit}")
    pasta = etapa_a_fase_2(parcial, valores, campos, tag, commit, inicio, COMANDO_FASE_3 + MARCA_ETAPA_A)
    origem = conferir_origem_da_etapa_b(pasta)
    etapa_b_fase_2(
        origem,
        pasta / "medida",
        valores,
        commit,
        COMANDO_FASE_3 + MARCA_ETAPA_B,
        fase=3,
        tag_execucao=congelada.TAG_CONGELADA,
    )


def etapa_a_fase_2(
    pasta: Path,
    valores: dict,
    campos: dict,
    tag: dict,
    commit: str,
    inicio: datetime,
    comando: str = COMANDO_FASE_2 + MARCA_ETAPA_A,
) -> Path:
    """Etapa A da Fase 2: seleção refeita e conferida contra a *tag*; só então o painel inteiro e as previsões.

    Ordem: seleção no painel canônico cortado antes de 2015 e conferência de valor, `selecao.csv`, matriz de atributos e
    tentativas (`conferir_escolhas_da_tag`); painel inteiro dos sete ativos; alarme de saltos; proventos listados;
    previsões dos quatro (sementes conferidas) e da linha de base. Grava `etapa-a.json` com o que a etapa B precisa e
    não está nos CSV, o `SHA256SUMS` da pasta e uma linha em `execucoes.tsv` com `comando` (o da Fase 2 ou, na execução
    congelada, o da Fase 3; pacote 15). `pasta` é a parcial (`_pasta_parcial`, G7): renomeada depois do `SHA256SUMS` e
    antes do registro; devolve a pasta final.
    """
    estado = colunas_estado(valores)[0]
    proventos_do_manifesto = manifesto.pasta_dados(valores) / valores["dados"]["proventos"]
    segunda_fonte = conferir_segunda_fonte(valores, manifesto.RAIZ, proventos_do_manifesto)  # pacote 17, V1b (§5)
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
    # Pacote 17 (V1b, §6): com o valor do portal; fora da tag, que leva só os arquivos de DA_ETAPA_A
    divergencias = divergencias_da_execucao(valores, manifesto.RAIZ, proventos_do_manifesto)
    divergencias.to_csv(pasta / "divergencias-proventos.csv", index=False, lineterminator="\n")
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
        "segunda_fonte": segunda_fonte,
        **refs,
        "maquina": _maquina(),
        "versoes": versoes(),
    }
    (pasta / "etapa-a.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2) + "\n", "utf-8", newline="\n")
    (pasta / "SHA256SUMS").write_text(sha256_dos_arquivos(pasta), "utf-8", newline="\n")
    pasta = _concluir(pasta)
    linhas = len(validacao) + len(teste) + len(base)
    _registrar(inicio, commit, comando, pasta, aquecimento_todo, linhas, refs)
    return pasta


def _ler_registro() -> list[dict]:
    if not REGISTRO.exists():
        return []
    with REGISTRO.open(encoding="utf-8", newline="") as arquivo:
        return list(csv.DictReader(arquivo, delimiter="\t"))


def conferir_origem_da_etapa_b(pasta: Path) -> Path:
    """Para se a pasta não for de uma etapa A registrada e intacta; devolve a pasta (painel 92, X**).

    A âncora é a linha de etapa A (da Fase 2 ou da execução congelada, `ETAPAS_A`; pacote 15) em `execucoes.tsv` cujo
    `saida` é `<pasta>/SHA256SUMS`: o SHA-256 desse arquivo tem de
    ser o `saida_sha256` dela, e cada arquivo listado nele tem de ter o SHA-256 listado. Só os arquivos listados são
    conferidos, sem recalcular a pasta (que pode já ter `medida/`); cada arquivo que a etapa B lê tem de estar na lista.
    """
    somas = pasta / "SHA256SUMS"
    saida = _relativo(somas)
    linhas = [linha for linha in _ler_registro() if linha["saida"] == saida and linha["comando"] in ETAPAS_A]
    if not linhas:
        raise RuntimeError(
            f"{saida}: nenhuma etapa A (Fase 2 ou congelada) registrada em {REGISTRO.name} com esta saída"
        )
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


def etapa_b_fase_2(
    origem: Path,
    saida: Path,
    valores: dict,
    commit: str,
    comando: str,
    fase: int = 2,
    tag_execucao: str = "",
    registrar_etapa: bool = True,
) -> Path:
    """Etapa B da Fase 2 a partir das previsões gravadas e conferidas: tabelas sem intervalo, verificações e relatório.

    Com `fase=3` (pacote 10), acrescenta os intervalos.

    Lê só arquivos de `origem` listados no `SHA256SUMS` da etapa A (`conferir_origem_da_etapa_b` vem antes); não treina
    e não importa `modelos`. Grava em `saida`, nunca em `origem`: a tabela da medida, a tabela por ativo, a nota de
    precisão e *recall*, a AB por janela, as verificações, o relatório e o `SHA256SUMS` de `saida`, e uma linha em
    `execucoes.tsv`. Na Fase 3, também `intervalos.csv`, `replicas.csv`, `retiradas.csv`, `desfechos.csv`, `t9.csv`,
    `intervalos-blocos-<n>.csv` e `diferencas-linha-de-base.csv` (pacote 19, V5), as colunas de intervalo, descarte e
    desfecho da tabela preenchidas e as linhas do RF25, do RF26 e das diferenças (RF39) no fim de `verificacoes.csv`; a
    saída da Fase 2 não muda. Pacote 15: na Fase 3, as duas tabelas em LaTeX, que citam `tag_execucao` quando a etapa
    B é a da execução congelada. Pacote 18: com `registrar_etapa=False` (a história 6), nenhuma linha vai para
    `execucoes.tsv`. Devolve a pasta gravada.
    """
    inicio = datetime.now().astimezone()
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
    # Pacote 11: na Fase 3, um tipo de dia sem as duas classes no teste dá "não estimável" (passo 1 da regra) em vez de
    # parar a etapa B; a Fase 2, sem desfecho, continua parando (crítica do pacote 10, A4).
    sem_classe = dict.fromkeys(modelos, "")
    if fase == 3:
        sem_classe = {m: desfecho.sem_classe_no_teste(teste[teste["modelo"] == m], estado) for m in modelos}
    medidas = {
        modelo: (medida_nao_estimavel if sem_classe[modelo] else medida_do_modelo)(
            teste[teste["modelo"] == modelo], estado
        )
        for modelo in modelos
    }
    linhas_tabela = [
        {
            "modelo": modelo,
            "ativos": len(valores["ativos"]["codigos"]),
            "configuracao": f"{resumo['parametros'][modelo]}={resumo['escolhas'][modelo]}",
            **medida,
        }
        for modelo, medida in medidas.items()
    ]
    extras, leituras_fase_3 = {}, []
    if fase == 3:
        # Pacote 14: as conferências baratas antes da pasta e do T9; param cedo sem as colunas de estado ou com bloco de
        # sensibilidade maior que o teste (crítica do pacote 14, A5).
        sensibilidade.conferir_datas(teste, valores)
        alternativas = sensibilidade.regras_alternativas(teste[teste["modelo"].isin(modelos)], valores)
        tabela_episodios = sensibilidade.episodios(teste, estado, valores)
    # Depois de ler a origem e das conferências baratas: erro de configuração não deixa pasta. Grava na parcial (G7).
    saida = _pasta_parcial(saida)
    if fase == 3:
        extras_t9 = _t9_da_fase_3(teste, valores, estado, saida)  # pacote 13; antes dos intervalos (crítica, A5)
        tabela_intervalos, replicas, tabela_retiradas, extras, blocos_s = _intervalos_da_fase_3(
            teste, modelos, estado, valores, sem_classe
        )
        extras.update(extras_t9)
        tabela_intervalos.to_csv(saida / "intervalos.csv", index=False, lineterminator="\n")
        replicas.to_csv(saida / "replicas.csv", index=False, lineterminator="\n")
        tabela_blocos, comparacao, segundos_blocos = blocos_s
        tabela_blocos.to_csv(saida / _arquivo_dos_blocos(valores), index=False, lineterminator="\n")
        leituras_fase_3 = [alternativas, sensibilidade.linhas_dos_blocos(comparacao, tabela_episodios, estado, valores)]
        extras.update(_extras_da_sensibilidade(alternativas, tabela_episodios, comparacao, segundos_blocos, valores))
        tabela_diferencas, extras_diferencas = _diferencas_da_fase_3(teste, base, modelos, estado, valores)  # V5
        tabela_diferencas.to_csv(saida / diferenca.ARQUIVO, index=False, lineterminator="\n")
        leituras_fase_3.append(diferenca.linhas_de_verificacao(tabela_diferencas))
        extras.update(extras_diferencas)
        marcas_blocos = sensibilidade.marcas(comparacao)
        retiradas = desfecho.retiradas_com_categoria(tabela_retiradas, tabela_intervalos, valores)  # pacote 12
        retiradas.to_csv(saida / "retiradas.csv", index=False, lineterminator="\n")
        extras["retiradas_md"] = f"```\n{retiradas[COLUNAS_RETIRADAS_MD].to_string(index=False)}\n```"
        categorias, ignoradas = desfecho.categorias_por_modelo(retiradas)
        tabela_desfechos = desfecho.desfechos(tabela_intervalos, sem_classe, valores, categorias, ignoradas)
        tabela_desfechos.to_csv(saida / "desfechos.csv", index=False, lineterminator="\n")
        extras["desfechos_md"] = f"```\n{tabela_desfechos.to_string(index=False)}\n```"
        marca_t9 = centragem.MARCAS.get(extras["t9_resultado"], "")  # crítica do pacote 13, A4
        for linha in linhas_tabela:
            linha.update(desfecho.colunas_da_tabela(tabela_intervalos, replicas, tabela_desfechos, linha["modelo"]))
            linha["desfecho"] += marcas_blocos[linha["modelo"]] + marca_t9  # pacote 14: nota obrigatória (RF26)
    tabela = tabela_medida(linhas_tabela)
    tabela.to_csv(saida / "tabela-medida.csv", index=False, lineterminator="\n")
    por_ativo = tabela_por_ativo(teste, estado)
    por_ativo.to_csv(saida / "tabela-por-ativo.csv", index=False, lineterminator="\n")
    if fase == 3:  # pacote 15: as duas tabelas do texto em LaTeX, com o commit e a tag da execução (RF16, RF17)
        fonte = _fonte_das_tabelas(commit, resumo, tag_execucao)
        (saida / "tabela-medida.tex").write_text(tex_tabela_medida(tabela, fonte), "utf-8", newline="\n")
        (saida / "tabela-por-ativo.tex").write_text(tex_tabela_por_ativo(por_ativo, fonte), "utf-8", newline="\n")
    nota_precisao_recall(teste, estado).to_csv(saida / "nota-precisao-recall.csv", index=False, lineterminator="\n")
    ab_por_janela(teste, estado).to_csv(saida / "ab-por-janela.csv", index=False, lineterminator="\n")
    leituras = pd.concat([verificacoes(teste, base, selecao, estado, referencia), *leituras_fase_3], ignore_index=True)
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
            "proventos_arquivo": valores["dados"]["proventos"],
            "tentativas": resumo["tentativas"],
            "selecao_md": f"```\n{selecao.to_string(index=False)}\n```",
            "ativos": ", ".join(valores["ativos"]["codigos"]),
            "janelas": len(teste["janela"].unique()),
            "linhas_teste": {modelo: int((teste["modelo"] == modelo).sum()) for modelo in modelos},
            "tabela_md": f"```\n{tabela.to_string(index=False)}\n```",
            "verificacoes_md": f"```\n{leituras.to_string(index=False)}\n```",
            "saltos_marcados": len(saltos),
            "listados": len(listados),
            "listados_md": _listados_sem_valor(listados),
            "segunda_fonte_md": _segunda_fonte_md(resumo.get("segunda_fonte"), valores),
            "aquecimento": resumo["aquecimento"],
            "fora": FORA_FASE_3 if fase == 3 else FORA_FASE_2,
            "vieses": VIESES_NAO_TESTADOS,
            **extras,
        }
    )
    (saida / "relatorio-execucao.md").write_text(texto, "utf-8", newline="\n")
    (saida / "SHA256SUMS").write_text(sha256_dos_arquivos(saida), "utf-8", newline="\n")
    saida = _concluir(saida)
    if registrar_etapa:
        _registrar(inicio, commit, comando, saida, resumo["aquecimento"], len(teste) + len(base), refs)
    desfechos_ = dict(zip(tabela["modelo"], tabela["desfecho"], strict=True))
    for modelo, medida in medidas.items():
        fim_linha = f"; {desfechos_[modelo]}" if fase == 3 else ""
        print(
            f"{modelo}: AB alta {medida['ab_alta']:.4f}; AB baixa {medida['ab_baixa']:.4f}; d {medida['d']:+.4f}"
            + fim_linha
        )
    if fase == 3:
        print(f"T9 ({extras['t9_rotulo']}): {extras['t9_resultado']}")
        print(extras["sensibilidade_saida"])
    print(f"em {_relativo(saida)}")
    return saida


def _segunda_fonte_md(contagem: dict | None, valores: dict) -> str:
    """As contagens da regra V1b (pacote 17, §6) no relatório; uma etapa A de antes do pacote 17 não as tem."""
    if contagem is None:
        return "A etapa A é de antes do pacote 17: sem cruzamento com a segunda fonte."
    distintas = contagem.get("linhas_distintas", contagem["linhas"])
    return (
        f"Linhas do portal no universo da regra: {contagem['linhas']} físicas, {distintas} distintas (as idênticas "
        "byte a byte são uma linha do cruzamento). Por linha distinta: conferem com o documento da emissora no IPE da "
        f"CVM: {contagem['confere']}; divergem: {contagem['diverge']}; sem texto: {contagem['sem_texto']}; sem "
        f"documento selecionado: {contagem['sem_documento']}. Conferidas à mão (vale o documento): "
        f"{contagem['corrigidas']} corrigidas e {contagem['confirmadas']} confirmadas"
        + (
            f"; {contagem['sem_valor']} sem o valor em nenhum documento da busca (ficam com o valor do portal)"
            if "sem_valor" in contagem
            else ""
        )
        + f" em `{valores['eventos']['correcoes']}`. Linha a linha em "
        f"`{valores['cvm']['cruzamento']}`; as que não conferem, com o valor do portal, em "
        "`divergencias-proventos.csv` da etapa A (fora da *tag*)." + _estratos_e_acaso(contagem)
    )


LEITURA_DO_ACASO = (
    "As medidas de acaso só se relatam, por estrato, sem limiar: são indicador de especificidade, não taxa de erro"
    " (tabelas de histórico, ON e PN e parcelas põem números vizinhos legítimos nos documentos; regra V1b, §5b)"
)


def _estratos_e_acaso(contagem: dict) -> str:
    """Estratos por degrau, "desceu do aviso" e medidas de acaso do painel 96, quando o cruzamento as tem; por estrato e
    com a frase de leitura da regra §5b (painel 97, A6)."""
    partes = []
    if contagem.get("por_degrau"):
        degraus = sorted(contagem["por_degrau"].items())
        partes.append("Conferem por degrau: " + "; ".join(f"{d}: {n}" for d, n in degraus))
    if "desceu_do_aviso" in contagem:
        partes.append(
            f"Das que conferem depois do degrau 1, {contagem['desceu_do_aviso']} tinham aviso na janela que não"
            " conferiu (desceram do aviso; não vão à conferência manual)"
        )
    for coluna, frase in (
        ("acaso_vizinho", "o valor com uma unidade a mais ou a menos na última casa também confere"),
        ("acaso_anterior", "o valor confere nos documentos do anúncio anterior da emissora"),
    ):
        if contagem.get(f"{coluna}_medidas"):
            partes.append(f"Acaso: {frase} em {contagem[f'{coluna}_sim']} de {contagem[f'{coluna}_medidas']} linhas")
    if contagem.get("acaso_por_estrato"):
        rotulo = {"1": "degrau 1", "2": "degrau 2"}
        estratos = [
            f"{rotulo.get(nome, nome)}: vizinho {m['vizinho'][0]} de {m['vizinho'][1]}, anterior {m['anterior'][0]} de"
            f" {m['anterior'][1]}"
            for nome, m in contagem["acaso_por_estrato"].items()
        ]
        partes.append("Acaso por estrato: " + "; ".join(estratos))
    if "acaso_anterior_repete" in contagem:
        partes.append(
            f"O próprio portal repete o valor do anúncio anterior em {contagem['acaso_anterior_repete']} linhas (fora"
            " da medida)"
        )
    if contagem.get("acaso_vizinho_medidas") or contagem.get("acaso_anterior_medidas"):
        partes.append(LEITURA_DO_ACASO)
    return "".join(f" {p}." for p in partes)


def _listados_sem_valor(listados: pd.DataFrame) -> str:
    """Os proventos listados no relatório com ativo, data "com" e tipos, sem o valor (dado do portal da B3): o relatório
    vai para a *tag* da execução congelada (crítica do pacote 15, A4). O valor fica em `proventos-listados.csv`."""
    if not len(listados):
        return "(nenhuma data)"
    colunas = [c for c in listados.columns if c != "valor"]
    return f"```\n{listados[colunas].to_string(index=False)}\n```"


def _fonte_das_tabelas(commit: str, resumo: dict, tag_execucao: str = "") -> str:
    """O que as tabelas citam (`3-1-desenho.tex`; ADR-0013, item 4: "o commit e a tag da execução"): o *commit* das duas
    etapas (um só, se for o mesmo), a *tag* da execução, na congelada, e a *tag* do manifesto (crítica do pacote 15,
    A5). A *tag* da execução é criada depois, sobre o *commit* que leva `congelada/`. Sem pasta nem horário: duas
    execuções do mesmo *commit* dão as mesmas tabelas."""
    commits = commit if commit == resumo["commit"] else f"{commit} (etapa B), {resumo['commit']} (etapa A)"
    execucao = f"; tag da execução {tag_execucao}" if tag_execucao else ""
    return f"commit {commits}{execucao}; tag do manifesto {resumo['tag']}"


COLUNAS_T9_MD = [
    "medida",
    "estimativa",
    "publicado",
    "referencia_pp",
    "contem_referencia",
    "no_criterio",
    "folga_inferior_pp",
    "folga_superior_pp",
    "centro_nulo",
    "validas",
    "taxa_descarte",
]


def _t9_da_fase_3(teste: pd.DataFrame, valores: dict, estado: str, saida: Path) -> dict:
    """T9 (RF31; pacote 13): grava `t9.csv` e devolve os campos do relatório. Não para a etapa B se falhar."""
    relogio = time.perf_counter()
    tabela_t9, resultado = centragem.t9(teste, valores, estado)
    segundos = time.perf_counter() - relogio
    tabela_t9.to_csv(saida / "t9.csv", index=False, lineterminator="\n")
    config = valores["t9"]
    ab = tabela_t9[tabela_t9["no_criterio"] == "sim"]
    centro = "; ".join(f"{m} {c * 100:.2f}" for m, c in zip(ab["medida"], ab["centro_nulo"], strict=True))
    folgas = "; ".join(
        f"{m}: para cima {i}, para baixo {s}"
        for m, i, s in ab[["medida", "folga_inferior_pp", "folga_superior_pp"]].itertuples(index=False)
    )
    return {
        "t9_resultado": resultado,
        "t9_centro": f"{centro} (pontos percentuais; {int(tabela_t9['sorteios_nulo'].iloc[0])} sorteios)",
        "t9_folgas": folgas,
        "t9_rotulo": f"{config['ativo']} x {config['modelo']}, rótulos permutados em blocos",
        "t9_config": config,
        "t9_md": f"```\n{tabela_t9[COLUNAS_T9_MD].to_string(index=False)}\n```",
        "t9_execucao": f"{segundos:.1f} s",
    }


def _intervalos_da_fase_3(
    teste: pd.DataFrame, modelos: list[str], estado: str, valores: dict, sem_classe: dict[str, str]
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict, tuple]:
    """Os 12 intervalos (RF19), descarte (RF20) e menor contagem (RF42), com tempo e pico de memória das réplicas; os
    intervalos com os blocos de sensibilidade e a comparação com os 12 (RF26; pacote 14), antes das retiradas, que são
    as mais demoradas; e os intervalos de d das 11 retiradas (RF21, RF37; pacote 12), com o tempo delas.

    A estimativa das contagens é conferida contra a medida da tabela, salvo no modelo sem as duas classes num tipo de
    dia, que não tem medida (NaN nas duas; passo 1 do desfecho)."""
    contagens = contagens_por_semente(teste[teste["modelo"].isin(modelos)], estado)
    tracemalloc.start()
    relogio = time.perf_counter()
    tabela_intervalos, replicas = intervalo.intervalos(contagens, valores)
    segundos = time.perf_counter() - relogio
    pico = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    ordem = {modelo: i for i, modelo in enumerate(modelos)}  # a ordem da tabela da medida
    tabela_intervalos = tabela_intervalos.sort_values("modelo", key=lambda c: c.map(ordem), kind="stable")
    replicas = replicas.sort_values("modelo", key=lambda c: c.map(ordem), kind="stable").reset_index(drop=True)
    tabela_intervalos = tabela_intervalos.reset_index(drop=True)
    relogio = time.perf_counter()
    tabela_blocos, comparacao = sensibilidade.blocos_de_sensibilidade(contagens, tabela_intervalos, sem_classe, valores)
    blocos_s = (tabela_blocos, comparacao, time.perf_counter() - relogio)
    relogio = time.perf_counter()
    tabela_retiradas = intervalo.retiradas(contagens, valores)
    segundos_retiradas = time.perf_counter() - relogio
    tabela_retiradas = tabela_retiradas.sort_values(
        ["ano_retirado", "modelo"], key=lambda c: c.map(ordem) if c.name == "modelo" else c, kind="stable"
    ).reset_index(drop=True)
    for modelo, medida, estimada in tabela_intervalos[["modelo", "medida", "estimativa"]].itertuples(index=False):
        if sem_classe[modelo]:
            continue
        conferida = medida_do_modelo(teste[teste["modelo"] == modelo], estado)[medida]
        if abs(conferida - estimada) > intervalo.TOLERANCIA_T10C:
            raise RuntimeError(
                f"{modelo} {medida}: estimativa das contagens {estimada!r} difere da medida {conferida!r}"
            )
    q_inf, q_sup = intervalo.nivel(valores)
    extras = {
        "fase": 3,
        "intervalos_md": f"```\n{tabela_intervalos.to_string(index=False)}\n```",
        "replicas_md": f"```\n{replicas.to_string(index=False)}\n```",
        "intervalo_nivel": f"quantis {q_inf:.6f} e {q_sup:.6f} (alfa {valores['intervalo']['alfa_familiar']} / "
        f"(2 x {valores['intervalo']['m']}))",
        "intervalo_execucao": f"{segundos:.1f} s; pico de memória rastreado {pico / 2**20:.1f} MiB; lotes de "
        f"{intervalo.LOTE} réplicas",
        "retiradas_execucao": f"{segundos_retiradas:.1f} s para as {len(intervalo.anos_das_retiradas(valores))} "
        "retiradas",
        "blocos": valores["intervalo"]["blocos"],
    }
    return tabela_intervalos, replicas, tabela_retiradas, extras, blocos_s


COLUNAS_DIFERENCAS_MD = [
    "modelo",
    "linha_de_base",
    "medida",
    "estimativa",
    "inferior",
    "superior",
    "validas",
    "taxa_descarte",
    "motivo",
]


def _diferencas_da_fase_3(
    teste: pd.DataFrame, base: pd.DataFrame, modelos: list[str], estado: str, valores: dict
) -> tuple[pd.DataFrame, dict]:
    """O intervalo da diferença modelo − linha de base (V5, G10; pacote 19), com o tempo, e os campos do relatório."""
    relogio = time.perf_counter()
    tabela = diferenca.intervalos_das_diferencas(teste, base, modelos, estado, valores)
    segundos = time.perf_counter() - relogio
    cortes = valores["linha_de_base"]["cortes"]
    return tabela, {
        "diferenca_cortes": " e ".join(f"`{corte}`" for corte in cortes),
        "diferencas_md": f"```\n{tabela[COLUNAS_DIFERENCAS_MD].to_string(index=False)}\n```",
        "diferencas_execucao": f"{segundos:.1f} s",
        "diferencas_arquivo": diferenca.ARQUIVO,
    }


def _arquivo_dos_blocos(valores: dict) -> str:
    return f"intervalos-blocos-{valores['intervalo']['blocos_sensibilidade']}.csv"


def _extras_da_sensibilidade(
    alternativas: pd.DataFrame, tabela_episodios: pd.DataFrame, comparacao: pd.DataFrame, segundos: float, valores: dict
) -> dict:
    """Os campos do relatório e a linha da saída do comando para as verificações do pacote 14 (RF25, RF26)."""
    blocos = valores["intervalo"]["blocos_sensibilidade"]
    mudam = list(comparacao.loc[comparacao["muda_categoria"] == sensibilidade.MUDA, "modelo"])
    d = alternativas[alternativas["modelo"] != ""]
    return {
        "sensibilidade_blocos": blocos,
        "sensibilidade_arquivo": _arquivo_dos_blocos(valores),
        "sensibilidade_alternativas": valores["estado"]["alternativas"],
        "sensibilidade_media": valores["estado"]["media_pregoes"],
        "sensibilidade_longo": sensibilidade.EPISODIO_LONGO,
        "sensibilidade_blocos_principal": valores["intervalo"]["blocos"],
        "sensibilidade_rf25_md": f"```\n{d[['modelo', 'medida', 'valor', 'nota']].to_string(index=False)}\n```",
        "sensibilidade_episodios_md": f"```\n{tabela_episodios.to_string(index=False)}\n```",
        "sensibilidade_comparacao_md": f"```\n{comparacao.to_string(index=False)}\n```",
        "sensibilidade_execucao": f"{segundos:.1f} s",
        "sensibilidade_saida": f"Blocos de {blocos}: "
        + (f"categoria muda em {', '.join(mudam)}" if mudam else "nenhuma categoria muda"),
    }


def fase_3_medida(origem: Path) -> None:
    """`--fase 3 --medida <pasta>`: etapa B com os intervalos, as retiradas, o desfecho, o T9 e as verificações dos
    blocos de 20 e das regras de estado alternativas, a partir da etapa A registrada da Fase 2 (pacotes 10 a 14).

    Mesmas guardas do `--fase 2 --medida`: *commit* limpo, *tag* do manifesto e origem conferida contra a linha da etapa
    A em `execucoes.tsv`. Grava em `saidas/fase3-medida-<início>-<commit>/`, nunca na pasta de origem.
    """
    commit = commit_limpo()
    conferir_tag_do_manifesto(TAG_MANIFESTO)
    valores = manifesto.carregar()
    _conferencias_da_fase_3(valores)
    origem = conferir_origem_da_etapa_b(Path(origem).resolve())
    saida = SAIDAS / f"fase3-medida-{datetime.now().astimezone():%Y%m%dT%H%M%S}-{commit}"
    comando = f"python -m avaliacao --fase 3 --medida {_relativo(origem)}"
    etapa_b_fase_2(origem, saida, valores, commit, comando, fase=3)


def _conferencias_da_fase_3(valores: dict) -> None:
    """As guardas da Fase 3, antes de ler a origem (`--medida`) ou de treinar (congelada; pacote 15)."""
    intervalo.conferir_versao_do_gerador(valores)  # crítica do pacote 10, A2
    desfecho.conferir_manifesto(valores)  # pacote 11: a regra implementada é a do manifesto, antes de ler a origem
    intervalo.conferir_estabilidade(valores)  # pacote 12: idem para as retiradas
    centragem.conferir_t9(valores)  # pacote 13: idem para o T9
    sensibilidade.conferir_sensibilidade(valores)  # pacote 14: idem para as verificações
    diferenca.conferir_linha_de_base(valores)  # pacote 19 (V5): idem para a diferença modelo − linha de base


def _linha_registrada(somas: Path, comando: str) -> dict:
    """A última linha de `execucoes.tsv` com este `comando` e `saida` = `somas`, cujo `saida_sha256` é o do arquivo."""
    saida = _relativo(somas)
    linhas = [linha for linha in _ler_registro() if linha["saida"] == saida and linha["comando"] == comando]
    if not linhas:
        raise RuntimeError(f"{saida}: nenhuma linha {comando!r} em {REGISTRO.name}")
    if not somas.is_file() or hashlib.sha256(somas.read_bytes()).hexdigest() != linhas[-1]["saida_sha256"]:
        raise RuntimeError(f"{saida}: SHA256SUMS diferente do registrado")
    return linhas[-1]


def conferir_execucao_congelada(pasta: Path) -> tuple[dict, dict]:
    """As linhas da etapa A e da etapa B de uma execução congelada (pacote 15), com os dois `SHA256SUMS` iguais aos
    registrados, cada arquivo listado neles intacto e nenhum arquivo fora das listas (crítica do pacote 15, A2).
    Devolve as duas linhas."""
    conferir_origem_da_etapa_b(pasta)
    linha_a = _linha_registrada(pasta / "SHA256SUMS", COMANDO_FASE_3 + MARCA_ETAPA_A)
    linha_b = _linha_registrada(pasta / "medida" / "SHA256SUMS", COMANDO_FASE_3 + MARCA_ETAPA_B)
    congelada.conferir_arquivos(pasta)
    return linha_a, linha_b


def comparar_congeladas(a: Path, b: Path) -> pd.DataFrame:
    """`--comparar A B` (pacote 15): confere cada pasta contra os próprios `SHA256SUMS` (arquivo ausente, adulterado ou
    fora da lista para; A2) e compara as duas, arquivo a arquivo; para se forem a mesma pasta ou se diferirem além do
    relatório. Não confere o registro (`--congelar` confere) e não grava nada."""
    a, b = Path(a).resolve(), Path(b).resolve()
    if a == b:
        raise RuntimeError(f"{a.name}: a repetição tem de ser outra execução, em outra pasta")
    congelada.conferir_arquivos(a)
    congelada.conferir_arquivos(b)
    tabela = congelada.comparar(a, b)
    print(tabela[["arquivo", "igual", "aceito", "nota"]].to_string(index=False))
    congelada.conferir_comparacao(tabela)
    print(f"{len(tabela)} arquivos; iguais byte a byte salvo os aceitos acima")
    return tabela


def _previsoes_contra_a_ultima_fase_2(pasta: Path) -> dict[str, str]:
    """As três previsões da congelada contra as da última etapa A da Fase 2 registrada (crítica do pacote 15, A9): diz
    se algum número já circulado mudou. Sem a pasta dela no disco, diz que não há referência."""
    linhas = [linha for linha in _ler_registro() if linha["comando"] == COMANDO_FASE_2 + MARCA_ETAPA_A]
    if not linhas:
        return {"previsoes_comparadas_com": "nenhuma etapa A da Fase 2 registrada", "previsoes_iguais": ""}
    somas = manifesto.RAIZ / linhas[-1]["saida"]
    referencia = _relativo(somas.parent)
    if not somas.is_file():
        return {"previsoes_comparadas_com": f"{referencia} (ausente do disco)", "previsoes_iguais": ""}
    pares = (linha.split("  ", 1) for linha in somas.read_text("utf-8").splitlines())
    deles = {nome: soma for soma, nome in pares}
    nossos = congelada.somas_da_execucao(pasta)
    diferentes = [nome for nome in congelada.PREVISOES if deles.get(nome) != nossos[nome]]
    iguais = "sim" if not diferentes else f"nao ({', '.join(diferentes)})"
    return {"previsoes_comparadas_com": referencia, "previsoes_iguais": iguais}


def congelar(pasta: Path, repetida: Path) -> None:
    """`--congelar A B` (pacote 15): confere as duas execuções congeladas contra `execucoes.tsv`, compara e grava em
    `congelada/` o conteúdo da *tag* e a mensagem dela; o *commit* e a *tag* ficam com o autor (instruções na saída).

    Guardas (crítica do pacote 15, A2 e A3): pastas e linhas de etapa A diferentes; o *commit* das execuções ancestral
    de HEAD, sem mudança no código entre eles (`codigo_da_execucao`); `execucoes.tsv` sem mudança fora de commit, com as
    quatro linhas (ADR-0015: o registro entra antes da *tag*); *commit* completo na mensagem.
    """
    commit_limpo()  # a pasta da tag entra num commit só dela
    if not manifesto.carregar()["eventos"].get("correcoes_sha256"):  # painel 97, A2 (X de J2)
        raise RuntimeError("[eventos] correcoes_sha256 ausente: a tag leva as correções da V1b presas no manifesto")
    pasta, repetida = Path(pasta).resolve(), Path(repetida).resolve()
    if pasta == repetida:
        raise RuntimeError(f"{pasta.name}: a repetição tem de ser outra execução, em outra pasta")
    registro_no_commit()
    linha_a, linha_b = conferir_execucao_congelada(pasta)
    repetida_a, _ = conferir_execucao_congelada(repetida)
    if linha_a["inicio"] == repetida_a["inicio"]:
        raise RuntimeError("as duas pastas apontam para a mesma etapa A registrada; a repetição é outra execução")
    commit = json.loads((pasta / congelada.ETAPA_A_JSON).read_text("utf-8"))["commit"]
    completo = codigo_da_execucao(commit)
    tabela = comparar_congeladas(pasta, repetida)
    referencia = _previsoes_contra_a_ultima_fase_2(pasta)
    campos = {
        "commit": completo,
        "tag_manifesto": TAG_MANIFESTO,
        "execucao": _relativo(pasta),
        "etapa_a_sha256sums": linha_a["saida_sha256"],
        "etapa_b_sha256sums": linha_b["saida_sha256"],
        **referencia,
    }
    arquivos_b = congelada.arquivos_da_etapa_b(manifesto.carregar()["intervalo"]["blocos_sensibilidade"])
    algarismos = manifesto.carregar()["dados"]["fatores_algarismos_significativos"]
    congelada.conteudo_da_tag(pasta, repetida, PASTA_DA_TAG, tabela, arquivos_b, campos, algarismos)
    nome = congelada.TAG_CONGELADA
    destino = _relativo(PASTA_DA_TAG)
    print(f"previsões iguais às de {referencia['previsoes_comparadas_com']}: {referencia['previsoes_iguais'] or '--'}")
    print(f"conteúdo da tag em {destino}; depois de conferir:")
    print(f"  git add {destino} && git commit -m 'docs: previsoes e resultados da execucao congelada'")
    print(f"  git tag -a {nome} -F {destino}/mensagem-tag.txt")
    print(f"  git push origin HEAD && git push origin {nome}")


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
    _conferir_v1b(valores)  # painel 97, A3 (X de J4): antes da seleção da Fase 1 e dos modelos
    inicio = datetime.now().astimezone()
    pasta = _pasta_parcial(SAIDAS / f"fase2-{inicio:%Y%m%dT%H%M%S}-{commit}")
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
    pasta = _concluir(pasta)
    refs = {k: validacao[k].iloc[0] for k in ("eventos_sha256", "proventos_sha256")}
    _registrar(inicio, commit, comando, pasta, aquecimento, len(validacao), refs)
    vitorias = estabilidade["escolhida"].value_counts().to_dict()
    print(f"{tentativas} tentativas; escolhas: {escolhas}; GB sob perturbação de 1e-14: {vitorias}; em {pasta.name}")


COMANDO_HISTORIA_6 = "python -m avaliacao --historia-6"
COLETA_PADRAO = Path("<padrao>")  # `--coletar` sem PASTA: dados/recoleta-<hoje>
OPCOES_AVULSAS = ("comparar", "congelar", "baixar", "coletar", "fatores", "historia-6", "cvm")
REFEITOS_DA_ETAPA_A = ("previsoes-teste.csv", "previsoes-linha-de-base.csv")  # o rótulo volta nestas duas
COPIADOS_DA_TAG = ("etapa-a.json", "selecao.csv")  # escolha e resumo da etapa A, como a tag os leva


def baixar() -> None:
    """`--baixar` (pacote 18): os ZIPs do COTAHIST que faltam em `dados/`, cada um conferido pelo SHA-256 do
    manifesto."""
    obtencao.baixar_zips(manifesto.carregar())


def coletar(saida: Path | None, consultar: bool = True) -> None:
    """`--coletar [PASTA]` (pacote 18): a coleta do portal dentro do software e os dois arquivos em `dados/`."""
    valores = manifesto.carregar()
    if saida is None:
        saida = manifesto.pasta_dados(valores) / f"recoleta-{datetime.now():%Y-%m-%d}"
    for nome, como in obtencao.coletar_portal(valores, Path(saida).resolve(), consultar).items():
        print(f"{nome}: {como}")


def segunda_fonte(consultar: bool = True) -> dict[str, int]:
    """`--cvm` (pacote 17, RF04; V1a e V1b): a segunda fonte de proventos.

    Baixa (com `consultar`) o índice IPE de `[cvm] anos_indice` e os documentos das emissoras que a regra V1b procura
    para alguma linha do universo, em `dados/<[cvm] pasta>/` (fora do git); extrai o texto, cruza com a coleta do
    portal do manifesto e grava `[cvm] cruzamento` (versionado, sem coluna de valor; com o documento público, a linha
    do portal se recupera por enumeração, painel 97, A5: todas as linhas, com o documento que conferiu cada uma).
    Não é execução registrada.
    A coleta de proventos tem de ter os bytes do manifesto: o SHA-256 de cada linha é a chave dos dois arquivos.
    """
    valores = manifesto.carregar()
    regra = valores["cvm"]
    pasta = manifesto.pasta_dados(valores) / regra["pasta"]
    caminho_proventos = manifesto.pasta_dados(valores) / valores["dados"]["proventos"]
    if manifesto.sha256(caminho_proventos) != valores["dados"]["sha256"][valores["dados"]["proventos"]]:
        raise RuntimeError(f"{caminho_proventos}: bytes diferentes dos do manifesto")
    if consultar:
        cvm.baixar_indices(valores, pasta, obtencao._abrir)
    for ano in range(regra["anos_indice"][0], regra["anos_indice"][1] + 1):
        arquivo = pasta / regra["indice"].format(ano=ano)
        print(f"{arquivo.name}: {manifesto.sha256(arquivo)}")
    indice = cvm.ler_indices(pasta, regra)
    linhas = cvm.universo(caminho_proventos, valores)
    procurados = {}
    for linha in linhas.itertuples(index=False):
        docs = pd.concat(cvm.candidatos_da_linha(indice, linha, regra))
        for protocolo, versao, endereco in zip(docs["protocolo"], docs["versao"], docs["Link_Download"], strict=True):
            procurados[cvm.nome_do_documento(protocolo, versao)] = endereco
    documentos = pasta / "documentos"
    documentos.mkdir(parents=True, exist_ok=True)
    falhas = []
    for nome, endereco in sorted(procurados.items()):
        destino = documentos / nome
        if not destino.exists() and consultar:
            if not cvm.baixar_documento(endereco, destino, obtencao._abrir, regra["tentativas"], regra["espera_s"]):
                falhas.append(nome)
    textos = {nome: cvm.texto(documentos / nome) if (documentos / nome).exists() else None for nome in procurados}
    resultado = cvm.cruzar(linhas, indice, textos, regra)
    resultado.to_csv(manifesto.RAIZ / regra["cruzamento"], index=False, lineterminator="\n")
    # Painel 97, A2 (X de J2): as duas chaves de [cvm] que prendem o cruzamento e os parâmetros com que ele saiu.
    print(f"cruzamento_sha256 = {manifesto.sha256(manifesto.RAIZ / regra['cruzamento'])}")
    print(f"regra_sha256 = {cvm.regra_sha256(regra)}")
    contagem = {"linhas": len(resultado), **resultado["situacao"].value_counts().to_dict()}
    print(f"documentos procurados: {len(procurados)}; sem o arquivo depois das tentativas: {len(falhas)}")
    print(f"situações (regra V1b): {contagem}; em {regra['cruzamento']}")
    return contagem


def conferir_fatores() -> pd.DataFrame:
    """`--fatores` (pacote 18): a tabela de fatores da coleta em `dados/` contra a versionada (V3). Para se diferir;
    não grava nada. Os ZIPs têm de conferir pelo SHA-256; os arquivos do portal, não (é o que esta conferência faz)."""
    valores = manifesto.carregar()
    diferentes = manifesto.conferir_dados(valores, aceitar=fatores.arquivos_do_portal(valores))
    codigos = fatores.ativos_ajustados(valores)
    dados = valores["dados"]
    bruto = ler_zips(manifesto.arquivos_cotahist(valores), codigos, valores["ativos"]["mercado"], dados["codificacao"])
    conferir(bruto)
    obtida = fatores.conferir_coleta(bruto, codigos, valores)
    como = f"com outros bytes: {diferentes}" if diferentes else "com os bytes do manifesto"
    if diferentes:
        print(fatores.aviso(diferentes))
    print(f"{len(obtida)} fatores iguais aos de {dados['fatores']}; coleta do portal {como}")
    return obtida


def _rotulos_do_painel(painel: pd.DataFrame) -> dict[tuple[str, str], int]:
    """{(ativo, data): rótulo} das linhas do painel que têm rótulo."""
    linhas = painel.dropna(subset=["rotulo"])
    chaves = zip(linhas["ativo"], linhas["data"].dt.strftime("%Y-%m-%d"), strict=True)
    return dict(zip(chaves, linhas["rotulo"].astype(int), strict=True))


def _coleta_lida(valores: dict, pela_forma: bool) -> str:
    """O rastro da coleta que a história 6 leu (crítica do pacote 18, A1, X de J2): o SHA-256 de cada arquivo do
    portal em `dados/`, se entrou pelos bytes do manifesto ou pela tabela de fatores, e como `proventos-listados.csv`
    foi conferido. Vai na raiz da pasta da história 6, fora de `medida/`."""
    pasta, linhas, outros = manifesto.pasta_dados(valores), [], []
    for nome in fatores.arquivos_do_portal(valores):
        lido = manifesto.sha256(pasta / nome)
        igual = lido == valores["dados"]["sha256"][nome]
        outros += [] if igual else [nome]
        linhas.append(f"{nome}: SHA-256 {lido}; {'bytes do manifesto' if igual else 'tabela de fatores'}")
    if outros:
        linhas.append(fatores.aviso(outros))
    forma = "forma arredondada (SHA-256 da mensagem da tag)" if pela_forma else "bytes (SHA256SUMS-etapa-a)"
    linhas.append(
        f"{congelada.LISTADOS}: conferido pela {forma}"
        if pela_forma
        else f"{congelada.LISTADOS}: conferido pelos {forma}; a tag não tem {congelada.CAMPO_LISTADOS}"
    )
    return "\n".join(linhas) + "\n"


def historia_6(pasta_tag: Path) -> Path:
    """`--historia-6 [PASTA]` (história 6; G4, alternativa C; pacote 18): reconfere a *tag* da execução congelada com
    os dados da B3, sem treinar.

    Guardas, antes de qualquer cálculo: *commit* limpo, *tag* do manifesto (RNF7), as da Fase 3, a pasta da *tag*
    conferida pelo `SHA256SUMS` dela e o código de HEAD igual ao do *commit* da execução (`codigo_da_execucao`), que tem
    de ser o da mensagem. Depois: o painel dos sete ativos (os dados conferidos pelo manifesto ou, só aqui, pela tabela
    de fatores; A2-A); o rótulo recolocado nas previsões de teste e da linha de base; o alarme de saltos e os proventos
    listados refeitos; os seis arquivos que a etapa B lê conferidos contra o `SHA256SUMS` registrado da etapa A (as
    previsões com rótulo têm de dar o SHA-256 do original); a etapa B da Fase 3, sem linha em `execucoes.tsv`; e a
    comparação com a etapa B da *tag* (só o relatório difere, nos horários, na máquina e na procedência). Grava em
    `saidas/historia6-<início>-<commit>/` (`etapa-a/`, `medida/` e `comparacao-com-a-tag.csv`); para se algum passo não
    conferir.
    """
    commit = commit_limpo()
    conferir_tag_do_manifesto(TAG_MANIFESTO)
    valores = manifesto.carregar()
    _conferencias_da_fase_3(valores)
    pasta_tag = Path(pasta_tag).resolve()
    congelada.conferir_pasta_da_tag(pasta_tag)
    mensagem = congelada.ler_mensagem((pasta_tag / congelada.MENSAGEM).read_text("utf-8"))
    resumo = json.loads((pasta_tag / congelada.ETAPA_A_JSON).read_text("utf-8"))
    completo = codigo_da_execucao(resumo["commit"])  # a etapa B refeita roda o código da execução
    if mensagem.get("commit") != completo:
        raise RuntimeError(f"a mensagem da tag cita o commit {mensagem.get('commit')}; etapa-a.json, {completo}")
    somas_a = congelada.ler_somas(pasta_tag / congelada.SOMAS_ETAPA_A)

    inicio = datetime.now().astimezone()
    parcial = _pasta_parcial(SAIDAS / f"historia6-{inicio:%Y%m%dT%H%M%S}-{commit}")
    origem = parcial / "etapa-a"
    origem.mkdir()
    # A2-A (16/11/2026): só aqui a coleta do portal com outros bytes passa pela tabela de fatores; a execução, não.
    painel = montar_painel(valores, ativos=valores["ativos"]["codigos"], aceitar_coleta=True)
    rotulos = _rotulos_do_painel(painel)
    for nome in REFEITOS_DA_ETAPA_A:
        sem = gzip.decompress((pasta_tag / f"{nome}.gz").read_bytes())
        if hashlib.sha256(sem).hexdigest() != mensagem[f"{nome}.sem_rotulo_sha256"]:
            raise RuntimeError(f"{nome}.gz: o conteúdo sem rótulo difere do SHA-256 registrado na mensagem da tag")
        (origem / nome).write_bytes(congelada.com_rotulo(sem, rotulos))
    saltos = marcar_saltos(painel, valores)
    saltos.to_csv(origem / "saltos-marcados.csv", index=False, lineterminator="\n", date_format="%Y-%m-%d")
    proventos_listados(painel, valores).to_csv(origem / "proventos-listados.csv", index=False, lineterminator="\n")
    for nome in COPIADOS_DA_TAG:
        shutil.copyfile(pasta_tag / nome, origem / nome)
    # Crítica do pacote 18, A1 (X de J2): com o campo na mensagem (tag -v2 em diante), proventos-listados.csv se confere
    # pela forma arredondada; os outros cinco, e todos numa tag sem o campo (a -v1), pelos bytes da etapa A registrada.
    pelos_bytes = [
        n for n in LIDOS_PELA_ETAPA_B if not (n == congelada.LISTADOS and congelada.CAMPO_LISTADOS in mensagem)
    ]
    diferem = [n for n in pelos_bytes if hashlib.sha256((origem / n).read_bytes()).hexdigest() != somas_a[n]]
    algarismos = valores["dados"]["fatores_algarismos_significativos"]
    if congelada.CAMPO_LISTADOS in mensagem:
        forma = congelada.listados_arredondados((origem / congelada.LISTADOS).read_bytes(), algarismos)
        if hashlib.sha256(forma).hexdigest() != mensagem[congelada.CAMPO_LISTADOS]:
            diferem.append(f"{congelada.LISTADOS} (forma arredondada)")
    lida = _coleta_lida(valores, congelada.CAMPO_LISTADOS in mensagem)
    (parcial / "coleta-lida.txt").write_text(lida, "utf-8", newline="\n")
    if diferem:
        raise RuntimeError(
            f"com os dados deste computador, {diferem} diferem do SHA256SUMS registrado da etapa A da tag; "
            f"a etapa B não roda (pasta parcial em {_relativo(parcial)})"
        )
    (origem / "SHA256SUMS").write_text(sha256_dos_arquivos(origem), "utf-8", newline="\n")

    medida = etapa_b_fase_2(
        origem,
        parcial / "medida",
        valores,
        resumo["commit"],  # o mesmo código (conferido acima): as tabelas citam o commit da execução, como na tag
        COMANDO_HISTORIA_6,
        fase=3,
        tag_execucao=congelada.TAG_CONGELADA,
        registrar_etapa=False,
    )
    arquivos_b = congelada.arquivos_da_etapa_b(valores["intervalo"]["blocos_sensibilidade"])
    tabela = congelada.comparar_com_a_tag(medida, pasta_tag, arquivos_b)
    tabela.to_csv(parcial / "comparacao-com-a-tag.csv", index=False, lineterminator="\n")
    pasta = _concluir(parcial)
    print(tabela.to_string(index=False))
    print(f"commit em uso {commit}; código igual ao do commit da execução {completo}; em {_relativo(pasta)}")
    if (tabela["aceito"] != "sim").any():
        erradas = tabela.loc[tabela["aceito"] != "sim", "arquivo"].tolist()
        raise RuntimeError(f"a etapa B refeita difere da tag em {erradas}")
    return pasta


def main(argumentos: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m avaliacao", description="Avaliação do TCC (comando único).")
    parser.add_argument(
        "--fase",
        type=int,
        choices=[1, 2, 3],
        help="fase 3 sem --medida: a execução congelada, etapa A e etapa B (pacote 15)",
    )
    parser.add_argument("--ate-selecao", action="store_true", help="para depois da escolha, sem ler 2015+")
    parser.add_argument(
        "--medida",
        type=Path,
        metavar="PASTA",
        help="fases 2 e 3: só a etapa B, a partir da etapa A registrada da Fase 2 em PASTA",
    )
    parser.add_argument(
        "--comparar", nargs=2, type=Path, metavar="PASTA", help="compara duas execuções congeladas (pacote 15)"
    )
    parser.add_argument(
        "--congelar",
        nargs=2,
        type=Path,
        metavar="PASTA",
        help="grava em congelada/ o conteúdo da tag da execução congelada e da repetição (pacote 15)",
    )
    parser.add_argument("--baixar", action="store_true", help="baixa os ZIPs do COTAHIST que faltam em dados/")
    parser.add_argument(
        "--coletar",
        nargs="?",
        const=COLETA_PADRAO,
        type=Path,
        metavar="PASTA",
        help="coleta o portal da B3 em PASTA (padrão: dados/recoleta-<hoje>) e grava os dois arquivos em dados/",
    )
    parser.add_argument(
        "--sem-rede", action="store_true", help="com --coletar: sem consultar o portal, a partir de PASTA"
    )
    parser.add_argument("--fatores", action="store_true", help="confere a coleta em dados/ pela tabela de fatores (V3)")
    parser.add_argument(
        "--cvm", action="store_true", help="segunda fonte de proventos: IPE da CVM e divergencias-proventos.csv (RF04)"
    )
    parser.add_argument(
        "--historia-6",
        nargs="?",
        const=PASTA_DA_TAG,
        type=Path,
        metavar="PASTA",
        help="recoloca o rótulo nas previsões da tag (padrão: congelada/) e refaz só a etapa B (história 6)",
    )
    lidos = parser.parse_args(argumentos)
    if lidos.sem_rede and lidos.coletar is None and not lidos.cvm:
        parser.error("--sem-rede só vale com --coletar ou --cvm")
    marcados = {
        "comparar": lidos.comparar is not None,
        "congelar": lidos.congelar is not None,
        "baixar": lidos.baixar,
        "coletar": lidos.coletar is not None,
        "fatores": lidos.fatores,
        "historia_6": lidos.historia_6 is not None,
        "cvm": lidos.cvm,
    }
    avulsos = [opcao for opcao, marcado in marcados.items() if marcado]
    if avulsos:
        if len(avulsos) > 1 or lidos.fase is not None or lidos.medida is not None or lidos.ate_selecao:
            parser.error(f"--{'/--'.join(OPCOES_AVULSAS)} vão sozinhos, sem --fase, --medida ou --ate-selecao")
        if lidos.comparar is not None:
            comparar_congeladas(*lidos.comparar)
        elif lidos.congelar is not None:
            congelar(*lidos.congelar)
        elif lidos.baixar:
            baixar()
        elif lidos.coletar is not None:
            coletar(None if lidos.coletar == COLETA_PADRAO else lidos.coletar, consultar=not lidos.sem_rede)
        elif lidos.fatores:
            conferir_fatores()
        elif lidos.cvm:
            segunda_fonte(consultar=not lidos.sem_rede)
        else:
            historia_6(lidos.historia_6)
        return
    if lidos.fase is None:
        parser.error(f"--fase é obrigatório (salvo com --{', --'.join(OPCOES_AVULSAS)})")
    if lidos.medida is not None and (lidos.fase == 1 or lidos.ate_selecao):
        parser.error("--medida só vale com --fase 2 ou 3 e sem --ate-selecao")
    if lidos.fase == 3 and lidos.ate_selecao:
        parser.error("--ate-selecao só vale com --fase 1 ou 2")
    if lidos.fase == 1:
        fase_1(lidos.ate_selecao)
    elif lidos.fase == 2:
        fase_2(lidos.ate_selecao, lidos.medida)
    else:
        fase_3(lidos.medida)


if __name__ == "__main__":
    main()
