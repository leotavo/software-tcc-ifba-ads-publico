"""Peças da execução da fatia R1 (comando: `python -m avaliacao`): painel da LREN3 ajustada, previsões no esquema
do RF11 e registro em `execucoes.tsv` (G2).

A primeira rodada é o ensaio nas validações de 2013 e 2014. A série é cortada antes de 2015 antes do ajuste por
eventos, do rótulo, dos atributos e do estado: nenhum número do ensaio é calculado com preço do período de teste.
"""

import csv
import platform
import re
import subprocess
from importlib import metadata
from pathlib import Path

import pandas as pd

from avaliacao import manifesto
from avaliacao.alvo import fim_do_rotulo, rotular
from avaliacao.atributos import calcular, colunas
from avaliacao.dados import conferir, ler_zips
from avaliacao.estado import estado_do_dia
from avaliacao.eventos import (
    COLUNAS_AJUSTADAS,
    ajustar,
    conferir_regras,
    fatores,
    ler_capital,
    ler_proventos,
    pendentes,
    saltos_marcados,
)
from avaliacao.modelos import linhas_elegiveis, prever, treinar_janela
from avaliacao.particao import janelas_de_teste, origens_de_validacao, particionar

ATIVO = "LREN3"  # fatia R1; os outros ativos entram na Fase 2
MODELO = "logistica"
SAIDAS = manifesto.RAIZ / "saidas"
REGISTRO = manifesto.RAIZ / "execucoes.tsv"
COLUNAS_REGISTRO = [
    "inicio",
    "fim",
    "commit",
    "comando",
    "cortes",
    "linhas",
    "aquecimento_fora",
    "eventos_sha256",
    "proventos_sha256",
    "saida",
    "saida_sha256",
    "versoes",
    "maquina",
]


def colunas_estado(valores: dict) -> list[str]:
    """Um estado por regra: a média do manifesto e as duas alternativas, nesta ordem."""
    estado = valores["estado"]
    return [f"estado_{n}" for n in [estado["media_pregoes"], *estado["alternativas"]]]


def referencias_do_ajuste(valores: dict) -> dict[str, str]:
    """SHA-256 dos dois arquivos que definem o ajuste (P1): eventos de capital e proventos."""
    return {
        "eventos_sha256": manifesto.sha256(manifesto.RAIZ / valores["eventos"]["capital"]),
        "proventos_sha256": manifesto.sha256(manifesto.pasta_dados(valores) / valores["dados"]["proventos"]),
    }


def montar_painel(valores: dict, ate: pd.Timestamp | None = None) -> pd.DataFrame:
    """Painel da LREN3: preços ajustados, fim do rótulo, rótulo, atributos e os três estados do BOVA11.

    Para a execução se os dados diferem do manifesto, se o T0 falha ou se algum evento de capital ainda não foi
    conferido (RF03). Com `ate`, as duas séries são cortadas antes dessa data, antes do ajuste: os eventos e proventos
    de `ate` em diante não entram, e nenhum cálculo usa preço desse período. O BOVA11 entra sem ajuste: não tem evento
    de capital no período (regressão, saída de 28/09).
    """
    manifesto.conferir_dados(valores)
    ativos = valores["ativos"]
    referencia = ativos["referencia_estado"]
    bruto = ler_zips(
        manifesto.arquivos_cotahist(valores), [ATIVO, referencia], ativos["mercado"], valores["dados"]["codificacao"]
    )
    conferir(bruto)
    if ate is not None:
        bruto = bruto[bruto["data"] < ate].reset_index(drop=True)
    conferir_regras(
        manifesto.pasta_dados(valores) / valores["dados"]["proventos"],
        manifesto.RAIZ / valores["eventos"]["capital"],
        valores["eventos"],
    )
    capital = ler_capital(manifesto.RAIZ / valores["eventos"]["capital"], ATIVO, valores["eventos"]["cisao"])
    if not pendentes(capital).empty:
        raise RuntimeError(f"eventos de capital não conferidos: {pendentes(capital)['data_com'].dt.date.tolist()}")
    proventos = ler_proventos(manifesto.pasta_dados(valores) / valores["dados"]["proventos"], ATIVO, valores["eventos"])
    serie = bruto[bruto["ativo"] == ATIVO].reset_index(drop=True)
    painel = ajustar(serie, fatores(serie, proventos, capital))
    ref = bruto[bruto["ativo"] == referencia].reset_index(drop=True)

    alvo = valores["alvo"]
    painel["fim_rotulo"] = fim_do_rotulo(painel, alvo["horizonte_pregoes"])
    painel["rotulo"] = rotular(painel, alvo["horizonte_pregoes"], alvo["alta_minima"], alvo["tolerancia"])
    painel = painel.join(calcular(painel, valores["atributos"]))
    for nome in colunas_estado(valores):
        painel[nome] = painel["data"].map(estado_do_dia(ref, int(nome.split("_")[1])))
    return painel


def marcar_saltos(painel: pd.DataFrame, valores: dict) -> pd.DataFrame:
    """Alarme de saltos (RF05) na série ajustada do ativo do painel e no BOVA11, que define o estado do dia.

    Regras em `eventos.saltos_marcados`, com `limite_salto_alarme`, `tolerancia_razao` e `cisao_isenta_razao` do
    manifesto. O BOVA11 entra bruto e sem evento de capital, como em `montar_painel`. Só alarme: a lista vai para
    `saltos-marcados.csv` da execução e a contagem, para o relatório; o dia marcado é conferido à mão.
    """
    ev = valores["eventos"]
    ativos = valores["ativos"]
    referencia = ativos["referencia_estado"]
    bova = ler_zips(
        manifesto.arquivos_cotahist(valores), [referencia], ativos["mercado"], valores["dados"]["codificacao"]
    )
    bova = bova[bova["data"] <= painel["data"].max()].reset_index(drop=True)
    sem_capital = pd.DataFrame({"data_ex": pd.to_datetime([]), "tipo": pd.Series([], dtype=str)})
    capital = ler_capital(manifesto.RAIZ / ev["capital"], ATIVO, ev["cisao"])
    regras = (ev["limite_salto_alarme"], ev["tolerancia_razao"], ev["cisao_isenta_razao"])
    partes = [
        saltos_marcados(painel[COLUNAS_AJUSTADAS].reset_index(drop=True), capital, *regras),
        saltos_marcados(bova[COLUNAS_AJUSTADAS], sem_capital, *regras),
    ]
    return pd.concat(partes, ignore_index=True)


def prever_corte(
    painel: pd.DataFrame,
    corte: tuple[pd.Timestamp, pd.Timestamp],
    limite: pd.Timestamp | None,
    janela: str,
    C: float,
    valores: dict,
    referencias: dict[str, str],
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Previsões de um corte no esquema do RF11 e as linhas de aquecimento que ficaram fora, no treino e na avaliação.

    A partição corta por data e purga; `linhas_elegiveis` decide o que entra, no treino (dentro de `treinar_janela`)
    e na avaliação (aqui).
    """
    atributos = colunas(valores["atributos"])
    treino, avaliacao = particionar(painel, *corte, limite_rotulo=limite)
    modelo, _ = treinar_janela(painel, treino, corte[0], C, valores, atributos)
    aquecimento = painel["aquecimento"].astype(bool)
    fora = {"treino": int(aquecimento.loc[treino].sum()), "avaliacao": int(aquecimento.loc[avaliacao].sum())}
    avaliacao = avaliacao[linhas_elegiveis(painel.loc[avaliacao]).to_numpy()]
    escore, previsao = prever(modelo, painel.loc[avaliacao, atributos], valores["treino"]["limiar_decisao"])
    linhas = painel.loc[avaliacao]
    previsoes = pd.DataFrame(
        {
            "data": linhas["data"].dt.strftime("%Y-%m-%d"),
            "fim_rotulo": linhas["fim_rotulo"].dt.strftime("%Y-%m-%d"),
            **referencias,
            "ativo": linhas["ativo"],
            "janela": janela,
            "modelo": MODELO,
            "C": C,
            "rotulo": linhas["rotulo"].astype(int),
            **{nome: linhas[nome] for nome in colunas_estado(valores)},
            "escore": escore,
            "previsao": previsao,
        }
    ).reset_index(drop=True)
    return previsoes, fora


def ensaio_validacao(valores: dict) -> tuple[pd.DataFrame, dict[str, dict[str, int]]]:
    """Previsões das três tentativas da logística nas validações de 2013 e 2014, sem preço de 2015 em diante.

    Devolve também, por validação, as linhas de aquecimento que ficaram fora do treino e da avaliação (RF12).
    """
    teste_inicio = pd.Timestamp(f"{valores['periodos']['teste_inicio']}-01-01")
    painel = montar_painel(valores, ate=teste_inicio)
    referencias = referencias_do_ajuste(valores)
    partes, aquecimento = [], {}
    for C in valores["grade"]["logistica"]["C"]:
        for corte in origens_de_validacao(valores["periodos"]["validacao"]):
            janela = f"V{corte[0].year}"
            previsoes, aquecimento[janela] = prever_corte(painel, corte, teste_inicio, janela, C, valores, referencias)
            partes.append(previsoes)
    return pd.concat(partes, ignore_index=True), aquecimento


def previsoes_de_teste(
    painel: pd.DataFrame, C: float, valores: dict, referencias: dict[str, str]
) -> tuple[pd.DataFrame, dict[str, dict[str, int]]]:
    """Previsões da logística nas 22 janelas de teste, com o C escolhido nas validações (`J00` a `J21`).

    Cada janela treina de novo, com todo o passado purgado (treino crescente), e a mesma configuração.
    """
    periodos = valores["periodos"]
    cortes = janelas_de_teste(periodos["teste_inicio"], periodos["ano_fim"], periodos["janela_meses"])
    partes, aquecimento = [], {}
    for indice, corte in enumerate(cortes):
        janela = f"J{indice:02d}"
        previsoes, aquecimento[janela] = prever_corte(painel, corte, None, janela, C, valores, referencias)
        partes.append(previsoes)
    return pd.concat(partes, ignore_index=True), aquecimento


def mensagem_da_tag(C: float, selecao_sha256: str) -> str:
    """Mensagem da *tag* do manifesto: o C escolhido e o SHA-256 do `selecao.csv` que o escolheu (A3, pacote 5).

    A *tag* é criada depois da execução `--ate-selecao`, com esta mensagem; assim o git prova que o C existia antes
    das 22 janelas, e a execução completa para se recalcular outro C ou outra seleção.
    """
    titulo = "Manifesto congelado antes de 2015 em diante (ADR-0013, §6e, f)"
    return f"{titulo}\n\nC = {C!r}\nselecao_sha256 = {selecao_sha256}\n"


def ler_mensagem_da_tag(mensagem: str) -> dict[str, str]:
    """Os campos `C` e `selecao_sha256` da mensagem; para se faltar algum."""
    campos = dict(re.findall(r"^(C|selecao_sha256) = (\S+)$", mensagem, flags=re.MULTILINE))
    if set(campos) != {"C", "selecao_sha256"}:
        raise RuntimeError(f"mensagem da tag sem C e selecao_sha256: {mensagem!r}")
    return campos


def conferir_tag_do_manifesto(tag: str, raiz: Path = manifesto.RAIZ, remoto: str = "origin") -> dict[str, str]:
    """Para a execução sobre 2015 em diante sem a *tag* anotada do manifesto no servidor (ADR-0013, §6e, acréscimo f).

    Exige: a *tag* existe e é anotada; o servidor tem a mesma *tag*, com o mesmo objeto e o mesmo *commit* apontado;
    o `manifesto.toml` em uso é igual ao da *tag*; a mensagem traz o C e o SHA-256 da seleção. Devolve o objeto, o
    *commit* e esses dois campos, que vão para o relatório e para a conferência da escolha.
    """

    def git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(raiz), *args], capture_output=True, text=True, check=check)

    if git("cat-file", "-t", tag, check=False).stdout.strip() != "tag":
        raise RuntimeError(f"a tag anotada {tag} não existe; ela vem antes de rodar 2015 em diante (RNF7)")
    objeto = git("rev-parse", tag).stdout.strip()
    apontado = git("rev-parse", f"{tag}^{{}}").stdout.strip()
    saida = git("ls-remote", "--tags", remoto, f"refs/tags/{tag}", f"refs/tags/{tag}^{{}}").stdout
    remota = {ref: sha for sha, ref in (linha.split("\t") for linha in saida.splitlines())}
    if remota.get(f"refs/tags/{tag}") != objeto or remota.get(f"refs/tags/{tag}^{{}}") != apontado:
        raise RuntimeError(f"a tag {tag} não está no servidor ({remoto}) com o mesmo objeto e o mesmo commit")
    if git("diff", "--quiet", tag, "--", manifesto.CAMINHO.name, check=False).returncode != 0:
        raise RuntimeError(f"manifesto.toml difere do da tag {tag}")
    campos = ler_mensagem_da_tag(git("tag", "-l", "--format=%(contents)", tag).stdout)
    return {"objeto": objeto, "commit": apontado, **campos}


def commit_limpo(raiz: Path = manifesto.RAIZ) -> str:
    """Hash curto do commit em uso; para a execução se há mudança fora de commit (G2).

    Conta arquivos alterados e novos fora do `.gitignore`, menos o próprio `execucoes.tsv`, que cada execução altera.
    Uma execução registrada tem de apontar para um código que existe no histórico.
    """

    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(raiz), *args], capture_output=True, text=True, check=True).stdout

    mudancas = [linha for linha in git("status", "--porcelain").splitlines() if linha[3:] != REGISTRO.name]
    if mudancas:
        raise RuntimeError(f"código fora de commit; faça o commit antes de rodar: {mudancas}")
    return git("rev-parse", "--short", "HEAD").strip()


def versoes() -> str:
    pacotes = ["numpy", "pandas", "scikit-learn"]
    return ";".join([f"python={platform.python_version()}", *(f"{p}={metadata.version(p)}" for p in pacotes)])


def registrar(linha: dict, caminho: Path = REGISTRO) -> None:
    """Acrescenta uma linha a `execucoes.tsv`; cria o arquivo com cabeçalho se não existe. Nada é apagado (G2)."""
    novo = not caminho.exists()
    with caminho.open("a", newline="", encoding="utf-8") as arquivo:
        escritor = csv.DictWriter(arquivo, COLUNAS_REGISTRO, delimiter="\t", lineterminator="\n")
        if novo:
            escritor.writeheader()
        escritor.writerow(linha)
