"""Grava `diferenca-filtro.txt`: o filtro do produto contra o dos scripts de 28/09, sobre os arquivos reais.

Produto (`dados.py`): tipo 01, mercado 010, sem filtro de BDI, preço / 100 / FATCOT.
Scripts de 28/09 (cópia fixada em `original/`): tipo 01, mercado 010, BDI 02 e 14, preço / 100, sem FATCOT.
A contagem de FATCOT e de BDI é uma terceira leitura, direta pelas posições do layout, independente das duas.
Regra do filtro (plano de implementação, §3): diferença zero nos sete ativos, em registros, dias e preço, faz
valer `dados.py`.

Segunda execução (pacote 6a; crítica do 6a, A7): grava a conciliação de eventos dos sete ativos em `tests/ouro/`,
fora do produto: `mudancas.csv` (toda mudança de DISMES, com a situação), `descartes.csv`, `mudancas-sem-salto.csv` e
`listados.csv`, mais `conciliacao-pendencias.txt` com a mensagem da execução parada. Só a ITSA4 pode parar
(`PENDENTES_CONCILIACAO`, a pendência registrada no A5); outro ativo que pare derruba o script.

Uso, na raiz do repositório: python tests/ouro/gerar_ouro.py
"""

import io
import platform
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

PASTA = Path(__file__).resolve().parent
sys.path[:0] = [str(PASTA.parents[1] / "src"), str(PASTA)]

import pandas as pd  # noqa: E402
from conftest import carregar_original  # noqa: E402

from avaliacao import manifesto  # noqa: E402
from avaliacao.dados import ler_zips  # noqa: E402
from avaliacao.eventos import (  # noqa: E402
    MOTIVO_DESCARTE,
    conciliar,
    ler_capital,
    ler_portal,
    ler_proventos,
    mudancas,
    situacoes,
)

SAIDA = PASTA / "diferenca-filtro.txt"
ACOES = ["ABEV3", "EQTL3", "ITSA4", "LREN3", "PETR4", "TOTS3"]
PENDENTES_CONCILIACAO = {"ITSA4"}  # pendências do autor de 07/11/2026 (ITSA4 2012 e 2018); crítica do 6a, A5
LIMITACAO_SEM_SALTO = (
    "# Mudancas de DISMES com salto abaixo de 3%, sem provento e sem documento, nao lidas uma a uma (B2, item 6).\n"
    "# Limite do salto, tolerancia e criterio de descarte foram escolhidos depois de ver estes dados (painel 86).\n"
)


def contar_fatcot_e_bdi(caminhos, ativos, mercado, codificacao):
    """Por ativo: registros com FATCOT diferente de 1 e códigos BDI vistos (tipo 01, mercado pedido)."""
    fatcot = Counter()
    bdis = defaultdict(set)
    for caminho in caminhos:
        with zipfile.ZipFile(caminho) as pacote, pacote.open(pacote.namelist()[0]) as bruto:
            for linha in io.TextIOWrapper(bruto, encoding=codificacao):
                codigo = linha[12:24].strip()
                if linha[:2] != "01" or linha[24:27] != mercado or codigo not in ativos:
                    continue
                bdis[codigo].add(linha[10:12])
                fatcot[codigo] += int(linha[210:217]) != 1
    return fatcot, bdis


def _recorte(tabela: pd.DataFrame, inicio, fim) -> pd.DataFrame:
    return tabela[(tabela["data_com"] >= inicio) & (tabela["data_com"] < fim)]


def gravar_conciliacao(valores: dict, pasta: Path) -> dict[str, pd.DataFrame]:
    """Concilia os sete ativos e grava os quatro CSV e as pendências em `pasta`; devolve as tabelas gravadas."""
    ev = valores["eventos"]
    dados = manifesto.pasta_dados(valores)
    ativos = valores["ativos"]
    painel = ler_zips(
        manifesto.arquivos_cotahist(valores),
        ativos["codigos"],
        ativos["mercado"],
        valores["dados"]["codificacao"],
        True,
    )
    bova = painel[painel["ativo"] == "BOVA11"].reset_index(drop=True)
    vazio = pd.DataFrame({"data_com": pd.to_datetime([]), "valor": []})
    sem_capital = pd.DataFrame({"data_com": pd.to_datetime([]), "tipo": [], "fator": []})
    sem_portal = pd.DataFrame({"data_com": pd.to_datetime([]), "tipo": [], "razao_acoes": []})
    partes, listados, pendencias = [], [], []
    for ativo in [*ACOES, "BOVA11"]:
        serie = painel[painel["ativo"] == ativo].reset_index(drop=True)
        if ativo == "BOVA11":  # sem coleta de proventos nem portal: declarado vazio
            proventos, capital, portal = vazio, sem_capital, sem_portal
        else:
            proventos = ler_proventos(dados / valores["dados"]["proventos"], ativo, ev)
            capital = ler_capital(manifesto.RAIZ / ev["capital"], ativo, ev["cisao"])
            portal = ler_portal(dados / valores["dados"]["portal_eventos"], serie["isin"].iloc[0], ev)
            dentro = (proventos["data_com"] >= serie["data"].iloc[0]) & (proventos["data_com"] < serie["data"].iloc[-1])
            listados += [(ativo, d.date()) for d in proventos.loc[dentro & proventos["listado"], "data_com"]]
        tabela = mudancas(serie, proventos, bova)
        if ativo != "BOVA11":
            try:
                conciliar(
                    tabela,
                    serie["data"],
                    proventos,
                    capital,
                    portal,
                    ev["limite_salto"],
                    ev["tolerancia_portal"],
                    ev["notas_dismes"],
                )
            except ValueError as erro:
                if ativo not in PENDENTES_CONCILIACAO:
                    raise
                pendencias.append(f"{ativo}: {erro}")
        inicio, fim = serie["data"].iloc[0], serie["data"].iloc[-1]
        partes.append(
            tabela.assign(
                situacao=situacoes(
                    tabela, _recorte(capital, inicio, fim), _recorte(portal, inicio, fim), ev["limite_salto"]
                )
            )
        )
    todas = pd.concat(partes, ignore_index=True)
    colunas = [
        "ativo",
        "data_com",
        "data_ex",
        "dismes_com",
        "dismes_ex",
        "passo",
        "fechamento_com",
        "salto",
        "provento",
        "residuo",
        "referencia",
        "situacao",
    ]
    todas = todas[colunas]
    descartes = todas[todas["situacao"] == "descarte"].assign(motivo=MOTIVO_DESCARTE)
    sem_salto = todas[todas["situacao"] == "sem_salto"]
    tabela_listados = pd.DataFrame(listados, columns=["ativo", "data_com"])
    todas.to_csv(pasta / "mudancas.csv", index=False, lineterminator="\n")
    descartes.to_csv(pasta / "descartes.csv", index=False, lineterminator="\n")
    with (pasta / "mudancas-sem-salto.csv").open("w", encoding="utf-8", newline="") as f:
        f.write(LIMITACAO_SEM_SALTO)
        sem_salto.to_csv(f, index=False, lineterminator="\n")
    tabela_listados.to_csv(pasta / "listados.csv", index=False, lineterminator="\n")
    (pasta / "conciliacao-pendencias.txt").write_text("\n".join(pendencias) + "\n", encoding="utf-8")
    return {
        "mudancas": todas,
        "descartes": descartes,
        "sem_salto": sem_salto,
        "listados": tabela_listados,
        "pendencias": pendencias,
    }


def main() -> None:
    valores = manifesto.carregar()
    manifesto.conferir_dados(valores)
    ativos = valores["ativos"]["codigos"]
    mercado = valores["ativos"]["mercado"]
    codificacao = valores["dados"]["codificacao"]
    caminhos = manifesto.arquivos_cotahist(valores)

    produto = ler_zips(caminhos, ativos, mercado, codificacao)
    original = carregar_original("conta_regime_e_alvo")
    assert sorted(original.ATIVOS) == sorted(ativos)
    scripts = original.carrega(str(manifesto.pasta_dados(valores)))
    fatcot, bdis = contar_fatcot_e_bdi(caminhos, set(ativos), mercado, codificacao)

    linhas = [
        "# Diferença de filtro: produto (dados.py) x scripts de 28/09 (regra do filtro, plano de implementação, §3)",
        f"Python {platform.python_version()}; pandas {pd.__version__}",
        "produto: tipo 01, mercado 010, sem filtro de BDI, preço / 100 / FATCOT",
        "scripts: tipo 01, mercado 010, BDI 02 e 14, preço / 100, sem FATCOT",
        "",
        "## SHA-256 dos arquivos lidos (conferidos contra o manifesto)",
        *(f"{nome}  {h}" for nome, h in valores["dados"]["sha256"].items() if nome.endswith(".ZIP")),
        "",
        "## Por ativo",
        "ativo\tregistros_produto\tregistros_scripts\tdias_so_produto\tdias_so_scripts\tfatcot_dif_1\tbdi_vistos"
        "\tmaior_dif_fechamento_reais",
    ]
    total = 0
    for ativo in sorted(ativos):
        serie_produto = produto.loc[produto["ativo"] == ativo].set_index("data")["fechamento"]
        serie_scripts = pd.Series({pd.Timestamp(d): preco for d, preco, _ in scripts[ativo]}, dtype=float)
        so_produto = serie_produto.index.difference(serie_scripts.index)
        so_scripts = serie_scripts.index.difference(serie_produto.index)
        comuns = serie_produto.index.intersection(serie_scripts.index)
        maior = float((serie_produto.loc[comuns] - serie_scripts.loc[comuns]).abs().max())
        linhas.append(
            f"{ativo}\t{len(serie_produto)}\t{len(serie_scripts)}\t{len(so_produto)}\t{len(so_scripts)}"
            f"\t{fatcot[ativo]}\t{','.join(sorted(bdis[ativo]))}\t{maior:.6f}"
        )
        diferenca = len(serie_produto) - len(serie_scripts)
        total += abs(diferenca) + len(so_produto) + len(so_scripts) + fatcot[ativo] + (maior > 0)

    linhas += ["", "## Conclusão"]
    if total == 0:
        linhas.append(
            "Diferença zero nos sete ativos (registros, dias, FATCOT e preço): vale dados.py, sem filtro de BDI; "
            "as funções de teste do filtro BDI saem (plano, §3)."
        )
    else:
        linhas.append("Há diferença: o autor decide em uma linha no ADR antes do pacote 3 (plano, §3).")
    SAIDA.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    print("\n".join(linhas))
    gravadas = gravar_conciliacao(valores, PASTA)
    print(gravadas["mudancas"]["situacao"].value_counts().to_string())
    print("\n".join(gravadas["pendencias"]))


if __name__ == "__main__":
    main()
