"""T0: leitura do COTAHIST e conferência dos dados (chave única, datas crescentes, preço positivo).

As linhas de teste são montadas campo a campo pelas posições do layout da B3 (revisão de 05/10/2020, pp. 4-6),
sem usar o leitor: é o oráculo independente do código.
"""

import zipfile

import pandas as pd
import pytest

from avaliacao.dados import conferir, ler_cotahist, ler_zips

# O leitor não tem valor padrão para mercado e codificação; os testes passam os do layout (à vista, latin-1).
MERCADO = "010"
CODIFICACAO = "latin-1"

# (posição inicial, posição final), contadas a partir de 1, como no layout.
CAMPOS = {
    "TIPREG": (1, 2),
    "DATPRE": (3, 10),
    "CODBDI": (11, 12),
    "CODNEG": (13, 24),
    "TPMERC": (25, 27),
    "PREABE": (57, 69),
    "PREMAX": (70, 82),
    "PREMIN": (83, 95),
    "PREULT": (109, 121),
    "FATCOT": (211, 217),
    "CODISI": (231, 242),
    "DISMES": (243, 245),
}


def linha(
    data, codigo, fechamento, abertura=None, tipreg="01", mercado=MERCADO, fatcot=1, isin="BRLRENACNOR1", dismes=100
):
    """Monta um registro de 245 posições; preços em reais, gravados com duas casas implícitas."""
    abertura = fechamento if abertura is None else abertura
    valores = {
        "TIPREG": tipreg,
        "DATPRE": data.replace("-", ""),
        "CODBDI": "02",
        "CODNEG": codigo,
        "TPMERC": mercado,
        "FATCOT": str(fatcot).zfill(7),
        "CODISI": isin,
        "DISMES": str(dismes).zfill(3),
    }
    for campo, preco in [
        ("PREABE", abertura),
        ("PREMAX", max(abertura, fechamento)),
        ("PREMIN", min(abertura, fechamento)),
        ("PREULT", fechamento),
    ]:
        valores[campo] = str(round(preco * 100)).zfill(13)
    registro = [" "] * 245
    for campo, (ini, fim) in CAMPOS.items():
        texto = valores[campo].ljust(fim - ini + 1)
        registro[ini - 1 : fim] = texto
    return "".join(registro)


@pytest.mark.rf("RF01", "RF03")
def test_isin_e_dismes_so_com_direito():
    linhas = [
        linha("2015-01-02", "LREN3", 74.95, dismes=176),
        linha("2015-01-05", "LREN3", 15.00, dismes=177),
    ]
    sem = ler_cotahist(linhas, ativos=["LREN3"], mercado=MERCADO)
    assert "dismes" not in sem.columns and "isin" not in sem.columns
    com = ler_cotahist(linhas, ativos=["LREN3"], mercado=MERCADO, direito=True)
    assert com["dismes"].tolist() == [176, 177]
    assert com["isin"].tolist() == ["BRLRENACNOR1", "BRLRENACNOR1"]
    assert com[["abertura", "fechamento"]].equals(sem[["abertura", "fechamento"]])


@pytest.mark.rf("RF01")
def test_le_so_os_ativos_e_o_mercado_pedidos():
    linhas = [
        "00COTAHIST.2015BOVESPA 20160104".ljust(245),
        linha("2015-01-02", "LREN3", 74.95, abertura=75.10),
        linha("2015-01-02", "LREN3F", 74.90),  # fracionário: outro código
        linha("2015-01-02", "PETR4", 9.36),  # fora da lista
        linha("2015-01-02", "LREN3", 1.00, mercado="070"),  # opção: outro mercado
        "99COTAHIST.2015BOVESPA 20160104".ljust(245),
    ]
    painel = ler_cotahist(linhas, ativos=["LREN3"], mercado=MERCADO)
    assert len(painel) == 1
    registro = painel.iloc[0]
    assert registro["ativo"] == "LREN3"
    assert registro["data"] == pd.Timestamp("2015-01-02")
    assert registro["fechamento"] == pytest.approx(74.95)
    assert registro["abertura"] == pytest.approx(75.10)


@pytest.mark.rf("RF01")
def test_fator_de_cotacao_divide_o_preco():
    painel = ler_cotahist([linha("2010-01-04", "ITSA4", 12000.0, fatcot=1000)], ativos=["ITSA4"], mercado=MERCADO)
    assert painel.iloc[0]["fechamento"] == pytest.approx(12.0)


def _painel(registros):
    return ler_cotahist([linha(d, a, p) for d, a, p in registros], ativos=["LREN3", "EQTL3"], mercado=MERCADO)


@pytest.mark.rf("RF01")
def test_chave_repetida_para_a_execucao():
    painel = _painel([("2015-01-02", "LREN3", 10.0), ("2015-01-02", "LREN3", 10.1)])
    with pytest.raises(ValueError, match="repetida"):
        conferir(painel)


@pytest.mark.rf("RF01")
def test_datas_fora_de_ordem_param_a_execucao():
    painel = _painel([("2015-01-05", "LREN3", 10.0), ("2015-01-02", "LREN3", 10.1)])
    with pytest.raises(ValueError, match="crescentes"):
        conferir(painel)


@pytest.mark.rf("RF01")
def test_preco_nao_positivo_para_a_execucao():
    painel = _painel([("2015-01-02", "LREN3", 10.0), ("2015-01-05", "LREN3", 0.0)])
    with pytest.raises(ValueError, match="positivo"):
        conferir(painel)


@pytest.mark.rf("RF01")
def test_ausencia_e_contada_e_nao_preenchida():
    painel = _painel(
        [
            ("2015-01-02", "LREN3", 10.0),
            ("2015-01-02", "EQTL3", 20.0),
            ("2015-01-05", "EQTL3", 20.5),  # LREN3 sem registro neste pregão
            ("2015-01-06", "LREN3", 10.2),
            ("2015-01-06", "EQTL3", 20.4),
        ]
    )
    ausencias = conferir(painel)
    assert ausencias == {"EQTL3": 0, "LREN3": 1}
    assert len(painel) == 5  # nenhum registro inventado


@pytest.mark.rf("RF01")
def test_le_o_unico_arquivo_de_cada_zip_na_ordem(tmp_path):
    caminhos = []
    for ano, preco in [(2010, 10.0), (2011, 11.0)]:
        caminho = tmp_path / f"COTAHIST_A{ano}.ZIP"
        with zipfile.ZipFile(caminho, "w") as pacote:
            pacote.writestr(f"COTAHIST_A{ano}.TXT", linha(f"{ano}-01-04", "LREN3", preco) + "\r\n")
        caminhos.append(caminho)
    painel = ler_zips(caminhos, ["LREN3"], MERCADO, CODIFICACAO)
    assert painel["data"].dt.year.tolist() == [2010, 2011]
    assert painel["fechamento"].tolist() == pytest.approx([10.0, 11.0])


@pytest.mark.rf("RF01")
def test_zip_fora_de_ordem_sai_ordenado_sem_perder_registro(tmp_path):
    # Os arquivos reais de 2021, 2022 e 2025 trazem datas fora de ordem dentro do ano.
    caminho = tmp_path / "COTAHIST_A2021.ZIP"
    registros = [
        linha("2021-02-12", "LREN3", 12.0),
        linha("2021-01-04", "EQTL3", 20.0),
        linha("2021-01-04", "LREN3", 10.0),
        linha("2021-01-04", "LREN3", 10.5),  # chave repetida: o T0 ainda precisa vê-la
    ]
    with zipfile.ZipFile(caminho, "w") as pacote:
        pacote.writestr("COTAHIST_A2021.TXT", "\r\n".join(registros) + "\r\n")
    painel = ler_zips([caminho], ["LREN3", "EQTL3"], MERCADO, CODIFICACAO)
    assert painel["ativo"].tolist() == ["EQTL3", "LREN3", "LREN3", "LREN3"]
    assert painel["fechamento"].tolist() == pytest.approx([20.0, 10.0, 10.5, 12.0])
    with pytest.raises(ValueError, match="repetida"):
        conferir(painel)


@pytest.mark.rf("RF01")
def test_zip_com_dois_arquivos_para_a_execucao(tmp_path):
    caminho = tmp_path / "COTAHIST_A2010.ZIP"
    with zipfile.ZipFile(caminho, "w") as pacote:
        pacote.writestr("a.txt", "")
        pacote.writestr("b.txt", "")
    with pytest.raises(ValueError, match="esperado 1"):
        ler_zips([caminho], ["LREN3"], MERCADO, CODIFICACAO)
