"""Grava `diferenca-filtro.txt`: o filtro do produto contra o dos scripts de 28/09, sobre os arquivos reais.

Produto (`dados.py`): tipo 01, mercado 010, sem filtro de BDI, preço / 100 / FATCOT.
Scripts de 28/09 (cópia fixada em `original/`): tipo 01, mercado 010, BDI 02 e 14, preço / 100, sem FATCOT.
A contagem de FATCOT e de BDI é uma terceira leitura, direta pelas posições do layout, independente das duas.
Regra do filtro (plano de implementação, §3): diferença zero nos sete ativos, em registros, dias e preço, faz
valer `dados.py`.

Segunda execução (pacote 6a; crítica do 6a, A7): grava a conciliação de eventos dos sete ativos em `tests/ouro/`,
fora do produto: `mudancas.csv` (toda mudança de DISMES, com a situação), `descartes.csv`, `mudancas-sem-salto.csv` e
`listados.csv`, mais `conciliacao-pendencias.txt` com a mensagem da execução parada. Só os ativos de
`PENDENTES_CONCILIACAO` podem parar (vazio desde 07/11/2026); outro ativo que pare derruba o script.

Terceira parte (resto do pacote 6): `conta_saltos.saida.txt` (saída da cópia fixada do script de 22/10, oráculo do
R-6), `saltos-marcados.csv` (alarme do produto, RF05, sobre as sete séries ajustadas) e `taxa-sobe-por-regime.csv`
(R-5: a leitura de 28/09 sobre a série bruta, pela cópia fixada, e a recontagem do produto sobre a série ajustada).

Os CSV gravados aqui são versionados e não levam preço nem valor de provento (RNF3; crítica do pacote 15, A1): saem
sem `COLUNAS_FORA_DO_GIT` (`fechamento_com`, `salto`, `provento`, `residuo` e, desde o pacote 16, `referencia`); as
tabelas devolvidas aos testes, com elas.

Uso, na raiz do repositório: python tests/ouro/gerar_ouro.py
"""

import contextlib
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
from avaliacao.alvo import rotular  # noqa: E402
from avaliacao.dados import ler_zips  # noqa: E402
from avaliacao.estado import ALTA, estado_do_dia  # noqa: E402
from avaliacao.eventos import (  # noqa: E402
    COLUNAS_SALTOS,
    MOTIVO_DESCARTE,
    ajustar,
    conciliar,
    fatores,
    ler_capital,
    ler_portal,
    ler_proventos,
    mudancas,
    saltos_marcados,
    situacoes,
)

SAIDA = PASTA / "diferenca-filtro.txt"
ACOES = ["ABEV3", "EQTL3", "ITSA4", "LREN3", "PETR4", "TOTS3"]
PENDENTES_CONCILIACAO: set[str] = set()  # ativos que podem parar; vazio desde 07/11/2026 (crítica do 6a, A5)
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


# Preço e valores da B3 (RNF3); `referencia`, o retorno do BOVA11 entre "com" e "ex", desde o pacote 16 (G3).
COLUNAS_FORA_DO_GIT = ["fechamento_com", "salto", "provento", "residuo", "referencia"]


def _sem_preco(tabela: pd.DataFrame) -> pd.DataFrame:
    return tabela.drop(columns=[c for c in COLUNAS_FORA_DO_GIT if c in tabela.columns])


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
    _sem_preco(todas).to_csv(pasta / "mudancas.csv", index=False, lineterminator="\n")
    _sem_preco(descartes).to_csv(pasta / "descartes.csv", index=False, lineterminator="\n")
    with (pasta / "mudancas-sem-salto.csv").open("w", encoding="utf-8", newline="") as f:
        f.write(LIMITACAO_SEM_SALTO)
        _sem_preco(sem_salto).to_csv(f, index=False, lineterminator="\n")
    tabela_listados.to_csv(pasta / "listados.csv", index=False, lineterminator="\n")
    (pasta / "conciliacao-pendencias.txt").write_text("\n".join(pendencias) + "\n", encoding="utf-8", newline="\n")
    return {
        "mudancas": todas,
        "descartes": descartes,
        "sem_salto": sem_salto,
        "listados": tabela_listados,
        "pendencias": pendencias,
    }


INICIO_R5, FIM_R5 = "20150101", "20251231"  # período das contas de 28/09 (saída, linha 88)


def series_ajustadas(valores: dict, painel: pd.DataFrame) -> dict[str, tuple[pd.DataFrame, pd.DataFrame]]:
    """Por ativo dos sete: (série ajustada pelo produto, eventos de capital). O BOVA11 fica bruto, sem evento."""
    ev = valores["eventos"]
    dados = manifesto.pasta_dados(valores)
    sem_capital = pd.DataFrame({"data_com": pd.to_datetime([]), "data_ex": pd.to_datetime([]), "tipo": [], "fator": []})
    saida = {}
    for ativo in valores["ativos"]["codigos"]:
        serie = painel[painel["ativo"] == ativo].reset_index(drop=True)
        if ativo == "BOVA11":
            saida[ativo] = (serie[["ativo", "data", "abertura", "fechamento"]], sem_capital)
            continue
        proventos = ler_proventos(dados / valores["dados"]["proventos"], ativo, ev)
        capital = ler_capital(manifesto.RAIZ / ev["capital"], ativo, ev["cisao"])
        saida[ativo] = (ajustar(serie, fatores(serie, proventos, capital)), capital)
    return saida


def saltos_dos_sete(valores: dict, ajustadas: dict) -> pd.DataFrame:
    """Alarme do produto (RF05) nas sete séries ajustadas, com o limite do manifesto."""
    ev = valores["eventos"]
    regras = (ev["limite_salto_alarme"], ev["tolerancia_razao"], ev["cisao_isenta_razao"])
    partes = [saltos_marcados(serie, capital, *regras) for serie, capital in ajustadas.values()]
    return pd.concat(partes, ignore_index=True) if partes else pd.DataFrame(columns=COLUNAS_SALTOS)


def taxas_por_regime(valores: dict, painel: pd.DataFrame, ajustadas: dict, original) -> pd.DataFrame:
    """R-5: taxa de "sobe" (alvo em até cinco pregões) nos dias de alta e de baixa de 2015 a 2025, por ativo.

    `bruta_28_09`: a conta de 28/09 refeita pela cópia fixada (`ajusta`, `estados`, `taxa_base`) sobre o painel do
    leitor do produto, só com a reescala por salto da própria cópia. `ajustada_produto`: rótulo e estado do produto
    sobre a série ajustada por proventos e eventos (condição da recontagem na 3.3; grupo 2 do plano, §3).
    """
    referencia = valores["ativos"]["referencia_estado"]

    def para_oraculo(serie: pd.DataFrame) -> list[tuple[str, float, str]]:
        return list(zip(serie["data"].dt.strftime("%Y%m%d"), serie["fechamento"], ["02"] * len(serie), strict=True))

    brutas = {a: original.ajusta(para_oraculo(painel[painel["ativo"] == a])) for a in valores["ativos"]["codigos"]}
    est = original.estados(*brutas[referencia][:2])
    estado = estado_do_dia(ajustadas[referencia][0], valores["estado"]["media_pregoes"])
    alvo = valores["alvo"]
    linhas = []
    for ativo in valores["ativos"]["codigos"]:
        datas, precos, _ = brutas[ativo]
        na, _, alta = original.taxa_base(datas, precos, lambda d: INICIO_R5 <= d <= FIM_R5 and est.get(d) is True)
        nb, _, baixa = original.taxa_base(datas, precos, lambda d: INICIO_R5 <= d <= FIM_R5 and est.get(d) is False)
        linhas.append(("bruta_28_09", ativo, alta, baixa, na, nb))
        serie = ajustadas[ativo][0]
        rotulo = rotular(serie, alvo["horizonte_pregoes"], alvo["alta_minima"], alvo["tolerancia"])
        dias = pd.DataFrame({"data": serie["data"], "rotulo": rotulo, "estado": serie["data"].map(estado)}).dropna()
        dias = dias[(dias["data"] >= pd.Timestamp(INICIO_R5)) & (dias["data"] <= pd.Timestamp(FIM_R5))]
        em_alta = dias["estado"] == ALTA
        linhas.append(
            (
                "ajustada_produto",
                ativo,
                dias.loc[em_alta, "rotulo"].mean(),
                dias.loc[~em_alta, "rotulo"].mean(),
                int(em_alta.sum()),
                int((~em_alta).sum()),
            )
        )
    return pd.DataFrame(linhas, columns=["serie", "ativo", "taxa_alta", "taxa_baixa", "dias_alta", "dias_baixa"])


def gravar_saltos_e_taxas(valores: dict, pasta: Path) -> dict[str, pd.DataFrame | str]:
    """Grava a saída do oráculo do R-6, o alarme dos sete ativos e as taxas do R-5 em `pasta`."""
    ativos = valores["ativos"]
    painel = ler_zips(
        manifesto.arquivos_cotahist(valores), ativos["codigos"], ativos["mercado"], valores["dados"]["codificacao"]
    )
    texto = saida_do_conta_saltos(valores)  # G3 (pacote 16): não é mais gravada; o teste roda o oráculo na hora
    ajustadas = series_ajustadas(valores, painel)
    saltos = saltos_dos_sete(valores, ajustadas)
    _sem_preco(saltos).to_csv(pasta / "saltos-marcados.csv", index=False, lineterminator="\n", date_format="%Y-%m-%d")
    taxas = taxas_por_regime(valores, painel, ajustadas, carregar_original("conta_regime_e_alvo"))
    taxas.to_csv(pasta / "taxa-sobe-por-regime.csv", index=False, lineterminator="\n", float_format="%.6f")
    return {"conta_saltos": texto, "saltos": saltos, "taxas": taxas}


def saida_do_conta_saltos(valores: dict) -> str:
    """Saída da cópia fixada do script de 22/10 (oráculo do R-6) sobre `dados/`, em memória (G3, pacote 16)."""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        carregar_original("conta_saltos").main(str(manifesto.pasta_dados(valores)))
    return buffer.getvalue()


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
    SAIDA.write_text("\n".join(linhas) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(linhas))
    gravadas = gravar_conciliacao(valores, PASTA)
    print(gravadas["mudancas"]["situacao"].value_counts().to_string())
    print("\n".join(gravadas["pendencias"]))
    terceira = gravar_saltos_e_taxas(valores, PASTA)
    print(f"saltos marcados: {len(terceira['saltos'])}")
    print(terceira["taxas"].to_string(index=False))


if __name__ == "__main__":
    main()
