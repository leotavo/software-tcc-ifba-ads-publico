"""Tabela de fatores 2010-2025 (V3) e a conferência de uma coleta do portal por ela (G4, pacote 18).

Decisões do autor de 13/11/2026 (ADR-0013, §6e, item (c) e V3; plano §13 do repositório do texto): a coleta do portal
passa a ser conferida pela tabela de fatores, e não só pelo SHA-256 dos dois arquivos; a tabela fica versionada no
software, com ativo, data "com", tipo e fator arredondado. O fator é série derivada de preço e provento, declarada no
ADR frente ao RNF3 e aos termos da B3; a tabela não leva preço nem valor de provento.

- `tabela` calcula os fatores de cada ativo ajustado, na série inteira lida do COTAHIST, com a mesma conta do ajuste
  (`eventos.fatores`): um fator por provento (somado por data "com" e classe) e por evento de capital. O fator sai
  arredondado a `[dados] fatores_algarismos_significativos` algarismos significativos, pela regra de
  `atributos.arredondar`.
- `diferencas` compara duas tabelas linha a linha (ativo, data "com", tipo e fator): o que sobra, o que falta e o fator
  que difere depois do arredondamento.
- `conferir_coleta` para se a coleta em `dados/` não der a tabela versionada nos ativos pedidos; a tabela versionada
  só é lida se tiver o SHA-256 de `[dados] fatores_sha256` (`registrada`; crítica do pacote 18, A4-B).

Quem chama decide quando conferir (decisão do autor de 16/11/2026, crítica do pacote 18, A2-A): `--coletar`, `--fatores`
e a história 6 (`execucao.montar_painel` com `aceitar_coleta`) conferem quando um arquivo do portal tem SHA-256
diferente do manifesto; as execuções registradas exigem os bytes do manifesto (RF28) e não passam por aqui. Com os
bytes do manifesto, a tabela sai igual por construção.
"""

import csv
import io
from pathlib import Path

import pandas as pd

from avaliacao import manifesto
from avaliacao.atributos import arredondar
from avaliacao.eventos import conferir_regras, fatores, ler_capital, ler_proventos

COLUNAS = ["ativo", "data_com", "tipo", "fator"]


def aviso(nomes: list[str]) -> str:
    """A linha impressa quando a coleta do portal tem outros bytes e passa pela tabela (crítica do pacote 18, A1, X de
    J2): o que foi conferido e o que não foi."""
    return (
        f"coleta conferida pela tabela de fatores: {', '.join(nomes)}; o arquivo de eventos do portal não é "
        "conferido; a história 6 confere proventos-listados.csv pela forma arredondada"
    )


def _arredondado(serie: pd.Series, algarismos: int) -> pd.Series:
    """`atributos.arredondar` numa coluna: a mesma regra dos atributos (V2), com o número de algarismos do fator."""
    return arredondar(serie.astype(float).to_frame(), algarismos).iloc[:, 0]


def arquivos_do_portal(valores: dict) -> tuple[str, str]:
    """Os dois arquivos da coleta do portal em `[dados]`: os que a tabela de fatores confere no lugar do SHA-256."""
    return valores["dados"]["proventos"], valores["dados"]["portal_eventos"]


def ativos_ajustados(valores: dict, codigos: list[str] | None = None) -> list[str]:
    """Os ativos com ajuste, na ordem do manifesto (ou de `codigos`): todos menos a referência do estado, que entra
    bruta (`execucao._serie_ajustada`)."""
    referencia = valores["ativos"]["referencia_estado"]
    return [c for c in (codigos if codigos is not None else valores["ativos"]["codigos"]) if c != referencia]


def tabela(
    bruto: pd.DataFrame, codigos: list[str], valores: dict, caminho_proventos: Path | None = None
) -> pd.DataFrame:
    """Tabela de fatores dos `codigos` (sem a referência do estado), na série inteira de cada um em `bruto`.

    `bruto` é o COTAHIST lido e conferido (T0), antes de qualquer corte: a tabela é a de 2010 a 2025. Os proventos vêm
    de `caminho_proventos` (padrão: `[dados] proventos` em `dados/`), com as regras do manifesto (`conferir_regras`
    antes: um grupo de linhas repetidas sem decisão para aqui, como na execução); os eventos de capital, de
    `eventos.csv`.
    Uma linha por fator, em ordem de ativo (a de `codigos`) e de data "com".
    """
    ev = valores["eventos"]
    caminho_proventos = caminho_proventos or manifesto.pasta_dados(valores) / valores["dados"]["proventos"]
    caminho_capital = manifesto.RAIZ / ev["capital"]
    conferir_regras(caminho_proventos, caminho_capital, ev)
    algarismos = valores["dados"]["fatores_algarismos_significativos"]
    # Painel 97, A3 (X de J4): a tabela confere a coleta do portal como veio, sem as correções da V1b; nas linhas
    # `corrige`, o fator aplicado no ajuste difere do da tabela.
    sem_correcoes = {k: v for k, v in ev.items() if k != "correcoes"}
    partes = []
    for codigo in ativos_ajustados(valores, codigos):
        serie = bruto[bruto["ativo"] == codigo].reset_index(drop=True)
        if serie.empty:
            raise ValueError(f"{codigo}: sem pregão no COTAHIST lido; a tabela de fatores pede a série inteira")
        do_ativo = fatores(
            serie,
            ler_proventos(caminho_proventos, codigo, sem_correcoes),
            ler_capital(caminho_capital, codigo, ev["cisao"]),
        )
        partes.append(
            pd.DataFrame(
                {
                    "ativo": codigo,
                    "data_com": do_ativo["data_com"].dt.strftime("%Y-%m-%d"),
                    "tipo": do_ativo["tipo"],
                    "fator": _arredondado(do_ativo["fator"], algarismos).to_numpy(),
                }
            )
        )
    if not partes:
        return pd.DataFrame(columns=COLUNAS)
    return pd.concat(partes, ignore_index=True)[COLUNAS]


def texto(tabela_: pd.DataFrame) -> str:
    """O CSV da tabela, como fica versionado: LF, sem índice, cada fator no `repr` do `float` já arredondado."""
    saida = io.StringIO()
    escritor = csv.writer(saida, lineterminator="\n")
    escritor.writerow(COLUNAS)
    for ativo, data_com, tipo, fator in tabela_[COLUNAS].itertuples(index=False):
        escritor.writerow([ativo, data_com, tipo, repr(float(fator))])
    return saida.getvalue()


def ler(caminho: Path) -> pd.DataFrame:
    """A tabela versionada; para se o cabeçalho não for o de `COLUNAS`."""
    lida = pd.read_csv(caminho, dtype=str, keep_default_na=False)
    if list(lida.columns) != COLUNAS:
        raise ValueError(f"{caminho}: cabeçalho {list(lida.columns)}; esperado {COLUNAS}")
    lida["fator"] = lida["fator"].map(float)  # `float` do texto: o leitor do pandas não volta sempre ao mesmo `float`
    return lida


def registrada(valores: dict) -> pd.DataFrame:
    """A tabela versionada de `[dados] fatores`, só se o arquivo tiver o SHA-256 de `[dados] fatores_sha256` (A4-B):
    depois da *tag* do manifesto, editar a tabela não muda que coleta passa."""
    caminho = manifesto.RAIZ / valores["dados"]["fatores"]
    obtido = manifesto.sha256(caminho)
    if obtido != valores["dados"]["fatores_sha256"]:
        raise ValueError(f"{caminho.name}: SHA-256 {obtido} difere de [dados] fatores_sha256 do manifesto")
    return ler(caminho)


def diferencas(obtida: pd.DataFrame, registrada: pd.DataFrame, algarismos: int) -> pd.DataFrame:
    """Linhas em que as duas tabelas diferem: `sobra` (só na obtida), `falta` (só na registrada) ou `fator` (o fator,
    arredondado a `algarismos`, difere). A chave é (ativo, data "com", tipo, ocorrência), para dois eventos do mesmo
    tipo na mesma data contarem duas vezes. Sem diferença, a tabela sai vazia."""

    def chaveada(t: pd.DataFrame) -> pd.DataFrame:
        t = t[COLUNAS].copy()
        t["fator"] = _arredondado(t["fator"], algarismos)
        t["ocorrencia"] = t.groupby(["ativo", "data_com", "tipo"]).cumcount()
        return t.set_index(["ativo", "data_com", "tipo", "ocorrencia"])["fator"]

    a, b = chaveada(obtida), chaveada(registrada)
    linhas = []
    for chave in sorted(set(a.index) | set(b.index)):
        if chave not in b.index:
            linhas.append((*chave[:3], "sobra", a[chave], None))
        elif chave not in a.index:
            linhas.append((*chave[:3], "falta", None, b[chave]))
        elif a[chave] != b[chave]:
            linhas.append((*chave[:3], "fator", a[chave], b[chave]))
    return pd.DataFrame(linhas, columns=["ativo", "data_com", "tipo", "diferenca", "obtido", "registrado"])


def conferir_coleta(
    bruto: pd.DataFrame, codigos: list[str], valores: dict, caminho_proventos: Path | None = None
) -> pd.DataFrame:
    """Para a execução se a tabela de fatores da coleta, nos ativos ajustados de `codigos`, não for a versionada em
    `[dados] fatores` (as linhas desses ativos). Devolve a tabela obtida.

    É a conferência da coleta do portal quando os bytes diferem do manifesto (G4, C; V3): o terceiro que coleta de novo
    passa se os fatores dele baterem com os registrados, com `fatores_algarismos_significativos` algarismos.
    """
    ajustados = ativos_ajustados(valores, codigos)
    obtida = tabela(bruto, ajustados, valores, caminho_proventos)
    versionada = registrada(valores)
    versionada = versionada[versionada["ativo"].isin(ajustados)]
    erradas = diferencas(obtida, versionada, valores["dados"]["fatores_algarismos_significativos"])
    if not erradas.empty:
        resumo = erradas.groupby("diferenca").size().to_dict()
        primeiras = erradas.head(10)[["ativo", "data_com", "tipo", "diferenca"]].to_string(index=False)
        raise ValueError(
            f"a coleta do portal não dá a tabela de fatores de {valores['dados']['fatores']} ({resumo}); "
            f"primeiras diferenças:\n{primeiras}"
        )
    return obtida
