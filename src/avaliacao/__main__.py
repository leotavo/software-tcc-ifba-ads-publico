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
(ADR-0015). Sem `--ate-selecao`, confere essa *tag* antes de qualquer cálculo; as 22 janelas dos quatro modelos e as
tabelas são do pacote 9.
"""

import argparse
import hashlib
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
    conferir_tag_do_manifesto,
    ensaio_validacao,
    ensaio_validacao_dos_modelos,
    estabilidade_da_escolha,
    ler_mensagem_da_tag_dos_modelos,
    marcar_saltos,
    mensagem_da_tag,
    mensagem_da_tag_dos_modelos,
    montar_painel,
    previsoes_de_teste,
    referencias_do_ajuste,
    registrar,
    sha256_dos_atributos,
    versoes,
)
from avaliacao.medida import ab_das_validacoes, escolher, media_dos_tipos, medida_por_estado, selecionar_modelos
from avaliacao.saidas import relatorio, sha256_dos_arquivos, tabela_medida

TAG_MANIFESTO = manifesto.carregar()["estudo"]["tag"]  # ADR-0013, §6e, acréscimo (f); nome só no manifesto (A10)
FORA_FASE_1 = [
    "seis dos sete ativos (Fase 2); a medida é só da LREN3",
    "árvore, Random Forest e gradient boosting (Fase 2)",
    "intervalos, réplicas descartadas e desfecho (Fase 3); as colunas saem vazias na tabela",
    "verificações: regras de estado de 100 e 250, blocos de 20, d sem o BOVA11, linha de base (Fases 2 e 3)",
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


def fase_2(ate_selecao: bool) -> None:
    """Seleção dos quatro modelos nas validações de 2013 e 2014, no painel conjunto (pacote 8)."""
    if not ate_selecao:
        commit_limpo()
        tag = conferir_tag_do_manifesto(TAG_MANIFESTO)  # antes de qualquer cálculo (RNF7; ADR-0015)
        ler_mensagem_da_tag_dos_modelos(tag["mensagem"], list(manifesto.carregar()["grade"]))
        raise SystemExit(
            f"tag {TAG_MANIFESTO} conferida ({tag['commit'][:7]}); as 22 janelas da Fase 2 são do pacote 9"
        )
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
    argumentos_lidos = parser.parse_args(argumentos)
    if argumentos_lidos.fase == 1:
        fase_1(argumentos_lidos.ate_selecao)
    else:
        fase_2(argumentos_lidos.ate_selecao)


if __name__ == "__main__":
    main()
