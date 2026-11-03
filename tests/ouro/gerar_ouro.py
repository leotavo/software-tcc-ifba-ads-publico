"""Grava `diferenca-filtro.txt`: o filtro do produto contra o dos scripts de 28/09, sobre os arquivos reais.

Produto (`dados.py`): tipo 01, mercado 010, sem filtro de BDI, preço / 100 / FATCOT.
Scripts de 28/09 (cópia fixada em `original/`): tipo 01, mercado 010, BDI 02 e 14, preço / 100, sem FATCOT.
A contagem de FATCOT e de BDI é uma terceira leitura, direta pelas posições do layout, independente das duas.
Regra do filtro (plano de implementação, §3): diferença zero nos sete ativos, em registros, dias e preço, faz
valer `dados.py`.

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

SAIDA = PASTA / "diferenca-filtro.txt"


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


if __name__ == "__main__":
    main()
