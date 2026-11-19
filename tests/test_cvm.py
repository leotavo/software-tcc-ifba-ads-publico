"""Pacote 17 (RF04; V1a e V1b, decisões do autor de 13/11/2026): a segunda fonte de proventos no IPE da CVM.

Regra escrita antes do cruzamento (`docs/pesquisa/regra-v1b-pacote-17-2026-11-16.md` do repositório do texto):
universo (§1), documento da linha (§2), tolerância de meia unidade na última casa do portal (§3), situações (§4),
correção com o documento da emissora e parada da execução (§5). Nenhum dado da B3 nem da CVM: tudo sintético, e nenhum
teste vai à rede.
"""

import copy
import hashlib
import io
import zipfile
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from avaliacao import cvm, manifesto
from avaliacao.eventos import ler_coleta, ler_proventos

pytestmark = pytest.mark.rf("RF04")  # segunda fonte de proventos, com divergência plantada (plano §13.3)

CABECALHO = (
    "ticker,chave,estado_chave,codeCVM,typeStock,dateApproval,valueCash,ratio,corporateAction,lastDatePriorEx,"
    "closingPricePriorExDate,quotedPerShares,relatedTo,label,remarks\n"
)


def _linha(ticker, tipo_acao, aprovacao, valor, tipo, data_com, lote="1"):
    return f'{ticker},X,atual,1,{tipo_acao},{aprovacao},"{valor}",1,{tipo},{data_com},"10,00",{lote},,,\n'


LINHAS = [
    _linha("ABEV3", "ON", "01/03/2015", "0,0713", "DIVIDENDO", "10/03/2015"),  # confere
    _linha("ABEV3", "ON", "01/06/2016", "0,0713", "JRS CAP PROPRIO", "10/06/2016"),  # divergência plantada
    _linha("ABEV3", "ON", "01/09/2017", "0,5", "DIVIDENDO", "10/09/2017"),  # sem documento
    _linha("ABEV3", "ON", "01/12/2018", "0,25", "DIVIDENDO", "10/12/2018"),  # sem texto
    _linha("ABEV3", "PN", "01/03/2015", "0,10", "DIVIDENDO", "10/03/2015"),  # outra classe: fora
    _linha("ABEV3", "ON", "01/03/2009", "0,10", "DIVIDENDO", "10/03/2009"),  # antes do período: fora
    _linha("BOVA11", "CI", "01/03/2015", "0,10", "RENDIMENTO", "10/03/2015"),  # referência do estado: fora
]


@pytest.fixture
def valores():
    v = copy.deepcopy(manifesto.carregar())
    v["ativos"]["codigos"] = ["ABEV3", "BOVA11"]
    v["cvm"]["codigos"] = {"ABEV3": ["111", "222"]}
    v["eventos"].pop("correcoes_sha256", None)  # painel 97, A2: os testes prendem os seus arquivos sintéticos
    return v


def _prender(valores, caminho):
    """Painel 97, A2: o cruzamento sintético preso como o versionado, com o SHA-256 dele e o da seção [cvm]."""
    valores["cvm"]["cruzamento"] = str(caminho)
    valores["cvm"]["cruzamento_sha256"] = hashlib.sha256(caminho.read_bytes()).hexdigest()
    valores["cvm"]["regra_sha256"] = cvm.regra_sha256(valores["cvm"])


def _prender_correcoes(valores, caminho):
    valores["eventos"]["correcoes"] = str(caminho)
    valores["eventos"]["correcoes_sha256"] = hashlib.sha256(caminho.read_bytes()).hexdigest()


def _regra_presa(caminho):
    regra = {"cruzamento_sha256": hashlib.sha256(caminho.read_bytes()).hexdigest()}
    return regra | {"regra_sha256": cvm.regra_sha256(regra)}


@pytest.fixture
def coleta(tmp_path):
    caminho = tmp_path / "proventos.csv"
    caminho.write_bytes((CABECALHO + "".join(LINHAS)).encode("utf-8"))
    return caminho


def _indice():
    return pd.DataFrame(
        {
            "Codigo_CVM": ["222", "222", "222", "333"],
            "Categoria": ["Aviso aos Acionistas", "Comunicado ao Mercado", "Fato Relevante", "Aviso aos Acionistas"],
            "protocolo": ["P1", "P2", "P4", "P9"],
            "Assunto": ["Dividendos", "Juros sobre Capital Próprio", "", "Dividendos"],
            "versao": [1, 2, 1, 1],
            "data_referencia": pd.to_datetime(["2015-03-05", "2016-06-03", "2018-12-01", "2017-09-01"]),
        }
    )


def test_decimal_br_e_numeros_do_texto():
    assert cvm.decimal_br("1.234,5678") == Decimal("1234.5678")
    assert cvm.decimal_br("0,0713") == Decimal("0.0713")
    for ruim in ("0.0713", "1,2,3", "abc", "1.23,4"):
        with pytest.raises(ValueError):
            cvm.decimal_br(ruim)
    achados = cvm.numeros("R$ 0,0713 por ação em 18.12.2015; total de R$ 1.234.567,89 e 15,00% de IRRF.")
    assert achados == {Decimal("0.0713"), Decimal("1234567.89"), Decimal("15.00")}


@pytest.mark.parametrize(
    ("portal", "lote", "documento", "esperado"),
    [
        ("0,0713", 1, "0.071284", True),  # o portal arredonda o documento (meia unidade na 4ª casa)
        ("0,0713", 1, "0.07135", False),  # empate: vai à mão (emenda de 16/11 à regra §3)
        ("0,0713", 1, "0.0713499", True),
        ("0,2", 1, "0.25", False),  # o empate que o painel 96 apontou (J4)
        ("0,0713", 1, "0.071351", False),
        ("0,0713", 1, "0.07", False),  # documento mais curto que o portal
        ("1,1", 1, "1.10", True),
        ("0,1234567891", 1, "0.12345678910", True),  # sintético, 10 casas
        ("0,1234567891", 1, "0.1235", False),
        ("15,3", 1000, "0.0153", True),  # o portal dá o valor por lote de mil
        ("15,3", 1000, "0.0154", False),
    ],
)
def test_tolerancia_da_regra(portal, lote, documento, esperado):
    assert cvm.confere(portal, lote, {Decimal(documento)}) is esperado


def test_universo_e_sha256_da_linha(coleta, valores):
    linhas = cvm.universo(coleta, valores)
    assert list(linhas["data_com"].dt.strftime("%Y-%m-%d")) == ["2015-03-10", "2016-06-10", "2017-09-10", "2018-12-10"]
    assert list(linhas["linha_sha256"]) == [hashlib.sha256(x.encode()).hexdigest() for x in LINHAS[:4]]
    assert set(ler_coleta(coleta)["linha_sha256"]) >= set(linhas["linha_sha256"])


def test_coleta_com_quebra_dentro_de_campo_para(tmp_path):
    caminho = tmp_path / "p.csv"
    caminho.write_bytes((CABECALHO + LINHAS[0].replace('"0,0713"', '"0,\n0713"')).encode())
    with pytest.raises(ValueError, match="linhas físicas"):
        ler_coleta(caminho)


def test_cruzamento_acha_a_divergencia_plantada(coleta, valores):
    textos = {
        "P1_v1.bin": "Aviso: dividendo de R$ 0,0713 por ação.",
        "P2_v2.bin": "Comunicado: JCP de R$ 0,0800 por ação.",  # o portal diz 0,0713: divergência plantada
        "P4_v1.bin": None,  # documento sem texto
    }
    resultado = cvm.cruzar(cvm.universo(coleta, valores), _indice(), textos, valores["cvm"] | {"janela_dias": 10})
    assert list(resultado["situacao"]) == ["confere", "diverge", "sem_documento", "sem_texto"]
    assert list(resultado["conferiu"]) == ["AA:P1:v1", "", "", ""]  # prova por linha (painel 96)
    assert resultado.loc[1, "documentos"] == "CM:P2:v2"
    assert list(resultado.columns) == cvm.COLUNAS_CRUZAMENTO


def test_janela_de_dez_dias(coleta, valores):
    indice = _indice()
    indice.loc[0, "data_referencia"] = pd.Timestamp("2015-03-12")  # 11 dias depois da aprovação
    resultado = cvm.cruzar(
        cvm.universo(coleta, valores), indice, {"P1_v1.bin": "R$ 0,0713"}, valores["cvm"] | {"janela_dias": 10}
    )
    assert resultado.loc[0, "situacao"] == "sem_documento"


def test_texto_dos_formatos(tmp_path):
    ole = tmp_path / "a.doc"
    ole.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + "dividendo de R$ 0,45 por ação".encode("cp1252"))
    assert "0,45" in cvm.texto(ole)
    html = tmp_path / "b.bin"
    html.write_bytes(b"\r\n<!DOCTYPE html><html></html>")
    assert cvm.texto(html) is None


def test_texto_de_pdf_quebrado(tmp_path):
    """Só o `--cvm` importa o `pypdf`, fora do `requirements.lock` (painel 97, A8): sem ele, o teste é pulado."""
    pytest.importorskip("pypdf")
    quebrado = tmp_path / "c.pdf"
    quebrado.write_bytes(b"%PDF-1.4 lixo")
    assert cvm.texto(quebrado) is None


class _Resposta(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_baixar_documento_tenta_de_novo_quando_o_enet_devolve_html(tmp_path):
    respostas = iter([b"\r\n\r\n<!DOCTYPE html>", b"\r\n<html>", b"%PDF-1.4 conteudo"])
    destino = tmp_path / "d.bin"
    assert cvm.baixar_documento("x", destino, lambda _: _Resposta(next(respostas)), tentativas=3, espera=0)
    assert destino.read_bytes() == b"%PDF-1.4 conteudo"
    sempre_html = tmp_path / "e.bin"
    assert not cvm.baixar_documento("x", sempre_html, lambda _: _Resposta(b"<html>"), tentativas=2, espera=0)
    assert not sempre_html.exists() and not list(tmp_path.glob("*.baixando"))


def _correcoes(tmp_path, linhas):
    caminho = tmp_path / "correcoes.csv"
    pd.DataFrame(linhas, columns=cvm.COLUNAS_CORRECOES).to_csv(caminho, index=False, lineterminator="\n")
    return caminho


def _sha(i):
    return hashlib.sha256(LINHAS[i].encode()).hexdigest()


def test_ler_correcoes_recusa_o_que_a_regra_nao_aceita(tmp_path):
    base = [
        _sha(1),
        "ABEV3",
        "JRS CAP PROPRIO",
        "2016-06-10",
        "corrige",
        "0,08",
        "bruto",
        "https://ipe/P2",
        "CM P2",
        "sim",
    ]
    cvm.ler_correcoes(_correcoes(tmp_path, [base]))
    # A4 (painel 97): JCP sem base, base fora das duas, e base num dividendo param
    for i, ruim in ((4, "troca"), (5, "0.08"), (6, ""), (6, "meio"), (7, " "), (9, "talvez"), (0, "abc")):
        linha = list(base)
        linha[i] = ruim
        with pytest.raises(ValueError):
            cvm.ler_correcoes(_correcoes(tmp_path, [linha]))
    with pytest.raises(ValueError, match="repetida"):
        cvm.ler_correcoes(_correcoes(tmp_path, [base, base]))
    dividendo = [_sha(3), "ABEV3", "DIVIDENDO", "2018-12-10", "confirma", "0,25", "bruto", "f", "d", "sim"]
    with pytest.raises(ValueError, match="esperado vazia"):
        cvm.ler_correcoes(_correcoes(tmp_path, [dividendo]))


def test_correcao_vale_o_documento_em_ler_proventos(tmp_path, coleta, valores):
    regras = copy.deepcopy(valores["eventos"])
    regras["repetidos_somam"], regras["repetidos_unicos"] = [], []
    linha = [
        _sha(1),
        "ABEV3",
        "JRS CAP PROPRIO",
        "2016-06-10",
        "corrige",
        "0,08",
        "bruto",
        "https://ipe/P2",
        "CM",
        "sim",
    ]
    regras["correcoes"] = str(_correcoes(tmp_path, [linha]))
    proventos = ler_proventos(coleta, "ABEV3", regras).set_index("data_com")["valor"]
    assert proventos[pd.Timestamp("2016-06-10")] == pytest.approx(0.08 * regras["jcp_fator"])
    assert proventos[pd.Timestamp("2015-03-10")] == pytest.approx(0.0713)
    # A4 (painel 97, X de J2): o JCP líquido do documento não leva o jcp_fator de novo; com "bruto", volta ao bruto
    linha[6] = "liquido"
    regras["correcoes"] = str(_correcoes(tmp_path, [linha]))
    proventos = ler_proventos(coleta, "ABEV3", regras).set_index("data_com")["valor"]
    assert proventos[pd.Timestamp("2016-06-10")] == 0.08
    bruto = regras | {"jcp": "bruto"}
    proventos = ler_proventos(coleta, "ABEV3", bruto).set_index("data_com")["valor"]
    assert proventos[pd.Timestamp("2016-06-10")] == pytest.approx(0.08 / regras["jcp_fator"])
    linha[6] = "bruto"
    linha[4] = "confirma"
    regras["correcoes"] = str(_correcoes(tmp_path, [linha]))
    proventos = ler_proventos(coleta, "ABEV3", regras).set_index("data_com")["valor"]
    assert proventos[pd.Timestamp("2016-06-10")] == pytest.approx(0.0713 * regras["jcp_fator"])
    linha[4], linha[9] = "corrige", "nao"
    regras["correcoes"] = str(_correcoes(tmp_path, [linha]))
    with pytest.raises(RuntimeError, match="não conferidas"):
        ler_proventos(coleta, "ABEV3", regras)


def _cruzamento(tmp_path, situacoes):
    caminho = tmp_path / "cruzamento.csv"
    linhas = [
        [
            _sha(i),
            "ABEV3",
            "X",
            "2016-06-10",
            "2016-06-01",
            s,
            "1" if s == "confere" else "",
            "AA:P1:v1" if s == "confere" else "",
            "1",
            "",
            "",
            "CM:P2:v2",
        ]
        for i, s in situacoes
    ]
    pd.DataFrame(linhas, columns=cvm.COLUNAS_CRUZAMENTO).to_csv(caminho, index=False, lineterminator="\n")
    return caminho


def test_execucao_para_com_divergencia_sem_correcao(tmp_path, coleta, valores):
    situacoes = [(0, "confere"), (1, "diverge"), (2, "sem_documento"), (3, "sem_texto")]
    _prender(valores, _cruzamento(tmp_path, situacoes[1:]))
    _prender_correcoes(valores, _correcoes(tmp_path, []))
    with pytest.raises(RuntimeError, match=r"cruzamento sem 1 linha"):  # prova por linha: todo o universo
        cvm.conferir_segunda_fonte(valores, tmp_path, coleta)
    _prender(valores, _cruzamento(tmp_path, situacoes))
    corrige = [
        _sha(1),
        "ABEV3",
        "JRS CAP PROPRIO",
        "2016-06-10",
        "corrige",
        "0,08",
        "bruto",
        "https://ipe/P2",
        "CM",
        "sim",
    ]
    _prender_correcoes(valores, _correcoes(tmp_path, [corrige]))
    with pytest.raises(RuntimeError, match=r"sem_texto\) sem correção conferida"):
        cvm.conferir_segunda_fonte(valores, tmp_path, coleta)
    confirma = [_sha(3), "ABEV3", "DIVIDENDO", "2018-12-10", "confirma", "0,25", "", "https://ipe/P4", "FR P4", "sim"]
    _prender_correcoes(valores, _correcoes(tmp_path, [corrige, confirma]))
    contagem = cvm.conferir_segunda_fonte(valores, tmp_path, coleta)
    assert contagem.pop("por_degrau") == {"1": 1}
    assert contagem.pop("acaso_por_estrato") == {}  # painel 97, A6: sem medida de acaso neste cruzamento
    assert {k: contagem.pop(k) for k in list(contagem) if k.startswith(("acaso_", "desceu"))} == dict.fromkeys(
        (
            "desceu_do_aviso",
            "acaso_anterior_repete",
            "acaso_vizinho_sim",
            "acaso_vizinho_medidas",
            "acaso_anterior_sim",
            "acaso_anterior_medidas",
        ),
        0,
    )
    assert contagem == {
        "linhas": 4,
        "linhas_distintas": 4,
        "confere": 1,
        "diverge": 1,
        "sem_texto": 1,
        "sem_documento": 1,
        "corrigidas": 1,
        "confirmadas": 1,
        "sem_valor": 0,
    }
    tabela = cvm.divergencias_da_execucao(valores, tmp_path, coleta)
    assert list(tabela["valor_portal"]) == ["0,0713", "0,5", "0,25"]
    assert list(tabela["decisao"]) == ["corrige", "", "confirma"]
    fora = [
        hashlib.sha256(b"outra linha\n").hexdigest(),
        "ABEV3",
        "X",
        "2016-06-10",
        "corrige",
        "0,08",
        "",
        "f",
        "d",
        "sim",
    ]
    _prender_correcoes(valores, _correcoes(tmp_path, [corrige, confirma, fora]))
    with pytest.raises(RuntimeError, match="fora da coleta"):
        cvm.conferir_segunda_fonte(valores, tmp_path, coleta)


def test_cruzamento_versionado_exige_o_documento_de_cada_confere(tmp_path):
    caminho = _cruzamento(tmp_path, [(0, "confere"), (1, "diverge")])
    cvm.ler_cruzamento(caminho, _regra_presa(caminho))
    tabela = pd.read_csv(caminho, dtype=str, keep_default_na=False)
    tabela.loc[0, "conferiu"] = ""
    tabela.to_csv(caminho, index=False, lineterminator="\n")
    with pytest.raises(ValueError, match="andam juntos"):
        cvm.ler_cruzamento(caminho, _regra_presa(caminho))


def test_protocolo_e_versao_saem_do_endereco(tmp_path, valores):
    """O índice de 2010 a 2014 vem com `Protocolo_Entrega` e `Versao` vazios (painel 96, rodada 2, J1)."""
    cabecalho = "CNPJ_Companhia;Nome_Companhia;Codigo_CVM;Data_Referencia;Categoria;Tipo;Especie;Assunto;Data_Entrega;"
    cabecalho += "Tipo_Apresentacao;Protocolo_Entrega;Versao;Link_Download\n"
    base = "https://www.rad.cvm.gov.br/ENET/frmDownloadDocumento.aspx?Tela=ext&descTipo=IPE&CodigoInstituicao=1"
    linhas = [
        f"x;X;222;2012-03-01;Aviso aos Acionistas;;;D;2012-03-01;;;;{base}&numProtocolo=10&numSequencia=0&numVersao=0",
        f"x;X;222;2012-03-02;Fato Relevante;;;Outro;2012-03-02;;;;{base}&numProtocolo=11&numSequencia=0&numVersao=0",
        f"x;X;222;2012-03-02;Fato Relevante;;;Outro;2012-03-05;;;;{base}&numProtocolo=11&numSequencia=4&numVersao=2",
        f"x;X;999;2012-03-02;Fato Relevante;;;Outro;2012-03-02;;;;{base}&numProtocolo=12&numSequencia=0&numVersao=0",
    ]
    regra = valores["cvm"] | {"anos_indice": [2012, 2012]}
    with zipfile.ZipFile(tmp_path / regra["indice"].format(ano=2012), "w") as arquivo:
        arquivo.writestr("ipe_cia_aberta_2012.csv", (cabecalho + "\n".join(linhas) + "\n").encode("cp1252"))
    indice = cvm.ler_indices(tmp_path, regra)
    assert list(zip(indice["protocolo"], indice["versao"], strict=True)) == [("10", 0), ("11", 2)]


def test_degraus_leem_o_comunicado_so_se_o_aviso_nao_confere(coleta, valores):
    """Seleção do painel 96: aviso primeiro; depois comunicado ou fato com assunto de provento (ou vazio)."""
    regra = valores["cvm"] | {
        "janela_dias": 10,
        "degraus": [
            {"categorias": ["Aviso aos Acionistas"], "assunto": False},
            {"categorias": ["Comunicado ao Mercado", "Fato Relevante"], "assunto": True},
        ],
        "assunto_provento": "divid|juros|jcp|provent",
        "assunto_vazio_conta": True,
    }
    indice = _indice()
    indice.loc[1, "data_referencia"] = pd.Timestamp("2015-03-04")  # o comunicado de JCP vai para o anúncio de 2015
    textos = {"P1_v1.bin": "Aviso: dividendo de R$ 0,0700.", "P2_v2.bin": "Comunicado: R$ 0,0713 por ação."}
    resultado = cvm.cruzar(cvm.universo(coleta, valores), indice, textos, regra)
    assert list(resultado.loc[0, ["situacao", "degrau", "conferiu"]]) == ["confere", "2", "CM:P2:v2"]
    assert resultado.loc[0, "documentos"] == "AA:P1:v1 CM:P2:v2"
    indice.loc[1, "Assunto"] = "Eleição de conselheiros"  # fora da expressão: o degrau 2 não lê
    resultado = cvm.cruzar(cvm.universo(coleta, valores), indice, textos, regra)
    assert list(resultado.loc[0, ["situacao", "degrau"]]) == ["diverge", ""]


def test_medidas_de_acaso(coleta, valores):
    """Painel 96: o valor vizinho (uma unidade na última casa) e o anúncio anterior da emissora."""
    regra = valores["cvm"] | {"janela_dias": 10, "medidas_de_acaso": True}
    textos = {
        "P1_v1.bin": "Aviso: R$ 0,0713 e, noutro quadro, R$ 0,0714.",  # o vizinho também aparece
        "P2_v2.bin": "Comunicado: JCP de R$ 0,0800; o anterior foi de R$ 0,0713; capital de R$ 0,5000.",
        "P4_v1.bin": "Fato: dividendo de R$ 0,25.",
    }
    resultado = cvm.cruzar(cvm.universo(coleta, valores), _indice(), textos, regra)
    assert list(resultado["acaso_vizinho"]) == ["sim", "nao", "", "nao"]
    assert list(resultado["acaso_anterior"]) == [
        "",
        "repete",
        "sim",
        "",
    ]  # 2016 repete o valor de 2015 no portal  # 2018: anterior sem documento
    assert cvm._vizinhos("0,1") == ["0,2"] and cvm._vizinhos("1,25") == ["1,26", "1,24"]


def test_linhas_identicas_viram_uma_linha_do_cruzamento(tmp_path, valores):
    """Os repetidos da coleta têm os mesmos bytes e o mesmo SHA-256: uma linha, com a contagem em repeticoes."""
    caminho = tmp_path / "p.csv"
    caminho.write_bytes((CABECALHO + LINHAS[0] + LINHAS[0] + LINHAS[1]).encode())
    resultado = cvm.cruzar(cvm.universo(caminho, valores), _indice(), {"P1_v1.bin": "R$ 0,0713"}, valores["cvm"])
    assert list(resultado["repeticoes"]) == ["2", "1"] or list(resultado["repeticoes"]) == [2, 1]
    assert resultado["linha_sha256"].is_unique


def test_correcao_coerente_com_o_portal(tmp_path, coleta, valores):
    """Painel 97, A4 (X de J2): `confirma` dá o valor do portal pela §3, pelas casas do documento ou, com o JCP líquido,
    por portal × jcp_fator nas casas do documento; `corrige` não dá por nenhum; ativo, tipo e data são os da linha."""
    fator = valores["eventos"]["jcp_fator"]
    assert cvm.coerente_com_o_portal("0,0713", 1, Decimal("0.0713"), "", fator)  # (i) a §3
    assert cvm.coerente_com_o_portal("0,07132", 1, Decimal("0.0713"), "", fator)  # (ii) o documento arredonda
    assert not cvm.coerente_com_o_portal("0,07135", 1, Decimal("0.0713"), "", fator)  # empate nas casas do documento
    assert cvm.coerente_com_o_portal("0,0713", 1, Decimal("0.07"), "bruto", fator)  # (ii) documento com 2 casas
    assert not cvm.coerente_com_o_portal("0,0713", 1, Decimal("0.08"), "", fator)
    assert cvm.coerente_com_o_portal("0,10", 1, Decimal("0.085"), "liquido", fator)  # (iii) 0,10 × 0,85
    assert not cvm.coerente_com_o_portal("0,10", 1, Decimal("0.085"), "bruto", fator)
    assert cvm.coerente_com_o_portal("15,3", 1000, Decimal("0.0153"), "", fator)  # por ação, com lote de mil
    situacoes = [(0, "confere"), (1, "diverge"), (2, "sem_documento"), (3, "sem_texto")]
    _prender(valores, _cruzamento(tmp_path, situacoes))
    confirma = [_sha(3), "ABEV3", "DIVIDENDO", "2018-12-10", "confirma", "0,25", "", "https://ipe/P4", "FR P4", "sim"]
    casos = {
        "'confirma' com valor do documento que não dá": ["confirma", "0,08", "bruto"],
        "'corrige' com valor do documento que dá": ["corrige", "0,0713", "bruto"],
    }
    for erro, (decisao, valor, base) in casos.items():
        linha = [_sha(1), "ABEV3", "JRS CAP PROPRIO", "2016-06-10", decisao, valor, base, "https://ipe/P2", "CM", "sim"]
        _prender_correcoes(valores, _correcoes(tmp_path, [linha, confirma]))
        with pytest.raises(RuntimeError, match=erro):
            cvm.conferir_segunda_fonte(valores, tmp_path, coleta)
    # o JCP líquido do documento confirma o bruto do portal (0,0713 × 0,85 = 0,060605 → 0,0606 nas casas do documento)
    liquido = [
        _sha(1),
        "ABEV3",
        "JRS CAP PROPRIO",
        "2016-06-10",
        "confirma",
        "0,0606",
        "liquido",
        "https://ipe/P2",
        "CM",
        "sim",
    ]
    _prender_correcoes(valores, _correcoes(tmp_path, [liquido, confirma]))
    assert cvm.conferir_segunda_fonte(valores, tmp_path, coleta)["confirmadas"] == 2
    trocada = [_sha(1), "ABEV3", "DIVIDENDO", "2016-06-10", "corrige", "0,08", "", "https://ipe/P2", "CM", "sim"]
    _prender_correcoes(valores, _correcoes(tmp_path, [trocada, confirma]))
    with pytest.raises(RuntimeError, match="não é a linha"):
        cvm.conferir_segunda_fonte(valores, tmp_path, coleta)


def _cruzamento_de(tmp_path, linhas):
    caminho = tmp_path / "cruzamento.csv"
    pd.DataFrame(linhas, columns=cvm.COLUNAS_CRUZAMENTO).to_csv(caminho, index=False, lineterminator="\n")
    return caminho


def test_paragrafo_do_relatorio_traz_o_que_a_regra_pede(tmp_path, valores):
    """Painel 97, A6 (regra §5b e §6): físicas e distintas, "desceu do aviso", `repete`, acaso por estrato e a frase de
    leitura; o parágrafo é lido com as contagens de `conferir_segunda_fonte` de verdade."""
    from avaliacao import __main__ as comando

    coleta = tmp_path / "proventos.csv"
    coleta.write_bytes((CABECALHO + LINHAS[0] + LINHAS[0] + "".join(LINHAS[1:4])).encode())
    linhas = [  # sha, ativo, tipo, data_com, aprovação, situação, degrau, conferiu, repetições, vizinho, anterior, docs
        [
            _sha(0),
            "ABEV3",
            "DIVIDENDO",
            "2015-03-10",
            "2015-03-01",
            "confere",
            "2",
            "FR:P2:v1",
            "2",
            "sim",
            "",
            "AA:P1:v1 FR:P2:v1",
        ],
        [
            _sha(1),
            "ABEV3",
            "JRS CAP PROPRIO",
            "2016-06-10",
            "2016-06-01",
            "diverge",
            "",
            "",
            "1",
            "nao",
            "repete",
            "CM:P3:v1",
        ],
        [_sha(2), "ABEV3", "DIVIDENDO", "2017-09-10", "2017-09-01", "sem_documento", "", "", "1", "", "nao", ""],
        [
            _sha(3),
            "ABEV3",
            "DIVIDENDO",
            "2018-12-10",
            "2018-12-01",
            "confere",
            "1",
            "AA:P4:v1",
            "1",
            "nao",
            "sim",
            "AA:P4:v1 CM:P5:v1",
        ],
    ]
    _prender(valores, _cruzamento_de(tmp_path, linhas))
    confirma = [
        _sha(1),
        "ABEV3",
        "JRS CAP PROPRIO",
        "2016-06-10",
        "confirma",
        "0,0713",
        "bruto",
        "https://ipe/P3",
        "CM",
        "sim",
    ]
    _prender_correcoes(valores, _correcoes(tmp_path, [confirma]))
    contagem = cvm.conferir_segunda_fonte(valores, tmp_path, coleta)
    assert (contagem["linhas"], contagem["linhas_distintas"], contagem["desceu_do_aviso"]) == (5, 4, 1)
    assert contagem["acaso_por_estrato"] == {
        "1": {"vizinho": [0, 1], "anterior": [1, 1]},
        "2": {"vizinho": [1, 1], "anterior": [0, 0]},
        "diverge": {"vizinho": [0, 1], "anterior": [0, 0]},
        "sem_documento": {"vizinho": [0, 0], "anterior": [0, 1]},
    }
    texto = comando._segunda_fonte_md(contagem, valores)
    for trecho in (
        "Linhas do portal no universo da regra: 5 físicas, 4 distintas",
        "no IPE da CVM: 2; divergem: 1; sem texto: 0; sem documento selecionado: 1",
        "0 corrigidas e 1 confirmadas",
        "Conferem por degrau: 1: 1; 2: 1.",
        "1 tinham aviso na janela que não conferiu",
        "degrau 1: vizinho 0 de 1, anterior 1 de 1; degrau 2: vizinho 1 de 1, anterior 0 de 0; diverge: vizinho 0 de 1",
        "repete o valor do anúncio anterior em 1 linhas",
        "indicador de especificidade, não taxa de erro",
    ):
        assert trecho in texto, trecho
    assert comando._segunda_fonte_md(None, valores).startswith("A etapa A é de antes do pacote 17")


def test_o_primeiro_degrau_que_confere_vence_e_a_janela_inclui_dez_dias(coleta, valores):
    """Painel 97, A7 (X de J2): fixam o código de hoje (C21 e C14 da crítica 17)."""
    regra = valores["cvm"] | {
        "janela_dias": 10,
        "degraus": [
            {"categorias": ["Aviso aos Acionistas"], "assunto": False},
            {"categorias": ["Comunicado ao Mercado", "Fato Relevante"], "assunto": True},
        ],
        "assunto_provento": "divid|juros|jcp|provent",
        "assunto_vazio_conta": True,
    }
    indice = _indice()
    indice.loc[1, "data_referencia"] = pd.Timestamp("2015-03-04")
    textos = {"P1_v1.bin": "Aviso: R$ 0,0713.", "P2_v2.bin": "Comunicado: R$ 0,0713."}  # os dois degraus conferem
    resultado = cvm.cruzar(cvm.universo(coleta, valores), indice, textos, regra)
    assert list(resultado.loc[0, ["situacao", "degrau", "conferiu"]]) == ["confere", "1", "AA:P1:v1"]
    indice.loc[0, "data_referencia"] = pd.Timestamp("2015-03-11")  # exatamente 10 dias depois da aprovação
    resultado = cvm.cruzar(cvm.universo(coleta, valores), indice, {"P1_v1.bin": "R$ 0,0713"}, regra)
    assert list(resultado.loc[0, ["situacao", "conferiu"]]) == ["confere", "AA:P1:v1"]


def test_indice_de_ano_ausente_para_e_situacao_fora_das_quatro_para(tmp_path, valores):
    """Painel 97, A9 (C12 e C32 da crítica 17)."""
    regra = valores["cvm"] | {"anos_indice": [2012, 2013]}
    with pytest.raises(FileNotFoundError, match="2012 ausente"):
        cvm.ler_indices(tmp_path, regra)
    caminho = _cruzamento(tmp_path, [(0, "confere"), (1, "diverge")])
    tabela = pd.read_csv(caminho, dtype=str, keep_default_na=False)
    tabela.loc[1, "situacao"] = "talvez"
    tabela.to_csv(caminho, index=False, lineterminator="\n")
    with pytest.raises(ValueError, match="situação 'talvez'"):
        cvm.ler_cruzamento(caminho, _regra_presa(caminho))


def test_baixar_indices_mantem_o_que_ja_existe(tmp_path, valores):
    """Painel 97, A9 (C30 da crítica 17): o índice que já está na pasta não é baixado de novo."""
    regra = {"cvm": valores["cvm"] | {"anos_indice": [2012, 2013]}}
    existente = tmp_path / regra["cvm"]["indice"].format(ano=2012)
    existente.write_bytes(b"de antes")
    pedidos = []

    def abrir(endereco):
        pedidos.append(endereco)
        return _Resposta(b"novo")

    baixados = cvm.baixar_indices(regra, tmp_path, abrir)
    assert (
        existente.read_bytes() == b"de antes"
        and len(pedidos) == 1
        and [p.name for p in baixados] == [regra["cvm"]["indice"].format(ano=2013)]
    )


def _dados_do_cvm(tmp_path, valores, monkeypatch):
    """Uma pasta de dados sintética para o `--cvm`: coleta, um índice de 2015 a 2018 e os documentos em Word 97."""
    from avaliacao import __main__ as comando

    dados = tmp_path / "dados"
    pasta = dados / valores["cvm"]["pasta"]
    (pasta / "documentos").mkdir(parents=True)
    coleta = dados / valores["dados"]["proventos"]
    coleta.write_bytes((CABECALHO + "".join(LINHAS)).encode())
    valores["dados"]["pasta"] = str(dados)
    valores["dados"]["sha256"] = {valores["dados"]["proventos"]: hashlib.sha256(coleta.read_bytes()).hexdigest()}
    valores["cvm"] |= {"anos_indice": [2015, 2018], "codigos": {"ABEV3": ["222"]}, "cruzamento": "cruzamento.csv"}
    cabecalho = "Codigo_CVM;Data_Referencia;Categoria;Assunto;Protocolo_Entrega;Versao;Link_Download\n"
    base = "https://x/frmDownloadDocumento.aspx?numProtocolo={}&numSequencia=0&numVersao=1"
    for ano in range(2015, 2019):
        linha = f"222;{ano}-03-05;Aviso aos Acionistas;Dividendos;;;{base.format(ano)}\n"
        with zipfile.ZipFile(pasta / valores["cvm"]["indice"].format(ano=ano), "w") as arquivo:
            arquivo.writestr(f"ipe_cia_aberta_{ano}.csv", (cabecalho + linha).encode("cp1252"))
    ole = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
    (pasta / "documentos" / "2015_v1.bin").write_bytes(ole + "dividendo de R$ 0,0713".encode("cp1252"))
    monkeypatch.setattr(comando.manifesto, "carregar", lambda: valores)
    monkeypatch.setattr(comando.manifesto, "RAIZ", tmp_path)
    return coleta


def test_cvm_sem_rede_nao_consulta_confere_a_coleta_e_grava_com_lf(tmp_path, valores, monkeypatch):
    """Painel 97, A9 (M07, M08 e M10 da crítica 17): `--cvm --sem-rede` não vai à rede; a coleta tem de ter os bytes
    do manifesto; o cruzamento sai com fim de linha LF em qualquer sistema."""
    from avaliacao import __main__ as comando

    coleta = _dados_do_cvm(tmp_path, valores, monkeypatch)
    monkeypatch.setattr(comando.obtencao, "_abrir", lambda *a: pytest.fail("--sem-rede foi à rede"))
    comando.main(["--cvm", "--sem-rede"])
    gravado = (tmp_path / "cruzamento.csv").read_bytes()
    assert b"\r\n" not in gravado
    situacoes = list(pd.read_csv(tmp_path / "cruzamento.csv", dtype=str)["situacao"])
    assert situacoes[0] == "confere" and len(situacoes) == 4
    coleta.write_bytes(coleta.read_bytes() + b"\n")
    with pytest.raises(RuntimeError, match="bytes diferentes"):
        comando.main(["--cvm", "--sem-rede"])


def test_sem_valor_formato_e_proposta(tmp_path, coleta, valores):
    """Painel 97, A1 (X de J4; regra §5c): `sem_valor` sem valor do documento, contado à parte; ponto sem vírgula para;
    a decisão proposta é a da guarda de coerência de A4."""
    fator = valores["eventos"]["jcp_fator"]
    assert cvm.propor_decisao("0,0713", 1, "", "", fator) == "sem_valor"
    assert cvm.propor_decisao("0,0713", 1, "0,07", "", fator) == "confirma"
    assert cvm.propor_decisao("0,0713", 1, "0,08", "bruto", fator) == "corrige"
    assert cvm.propor_decisao("0,10", 1, "0,085", "liquido", fator) == "confirma"
    sem = [
        _sha(1),
        "ABEV3",
        "JRS CAP PROPRIO",
        "2016-06-10",
        "sem_valor",
        "",
        "",
        "https://ipe/P2 https://ipe/P3",
        "CM P2; CM P3",
        "sim",
    ]
    cvm.ler_correcoes(_correcoes(tmp_path, [sem]))
    for i, ruim in ((5, "0,08"), (6, "bruto")):
        linha = list(sem)
        linha[i] = ruim
        with pytest.raises(ValueError):
            cvm.ler_correcoes(_correcoes(tmp_path, [linha]))
    ponto = [_sha(3), "ABEV3", "DIVIDENDO", "2018-12-10", "corrige", "0.125", "", "f", "d", "sim"]
    with pytest.raises(ValueError, match="ponto e sem vírgula"):
        cvm.ler_correcoes(_correcoes(tmp_path, [ponto]))
    situacoes = [(0, "confere"), (1, "diverge"), (2, "sem_documento"), (3, "sem_texto")]
    _prender(valores, _cruzamento(tmp_path, situacoes))
    confirma = [_sha(3), "ABEV3", "DIVIDENDO", "2018-12-10", "confirma", "0,25", "", "https://ipe/P4", "FR P4", "sim"]
    _prender_correcoes(valores, _correcoes(tmp_path, [sem, confirma]))
    contagem = cvm.conferir_segunda_fonte(valores, tmp_path, coleta)
    assert (contagem["corrigidas"], contagem["confirmadas"], contagem["sem_valor"]) == (0, 1, 1)
    regras = copy.deepcopy(valores["eventos"]) | {"repetidos_somam": [], "repetidos_unicos": []}
    proventos = ler_proventos(coleta, "ABEV3", regras).set_index("data_com")["valor"]
    assert proventos[pd.Timestamp("2016-06-10")] == pytest.approx(0.0713 * fator)  # fica o valor do portal


def test_correcao_sem_a_sua_linha_na_coleta_para(tmp_path, coleta, valores):
    """Painel 97, A3 (X de J4): uma correção do ativo cujo SHA-256 não está na coleta lida (a de um terceiro com outros
    bytes) para, em vez de sumir em silêncio; a de outro ativo não conta."""
    regras = copy.deepcopy(valores["eventos"]) | {"repetidos_somam": [], "repetidos_unicos": []}
    outra = hashlib.sha256(b"linha de outra coleta\n").hexdigest()
    linha = [outra, "ABEV3", "DIVIDENDO", "2016-06-10", "corrige", "0,08", "", "https://ipe/P2", "CM", "sim"]
    regras["correcoes"] = str(_correcoes(tmp_path, [linha]))
    with pytest.raises(RuntimeError, match="sem a sua linha na coleta lida"):
        ler_proventos(coleta, "ABEV3", regras)
    linha[1] = "ITSA4"
    regras["correcoes"] = str(_correcoes(tmp_path, [linha]))
    assert not ler_proventos(coleta, "ABEV3", regras).empty


def test_tabela_de_fatores_le_os_proventos_sem_as_correcoes(monkeypatch):
    """Painel 97, A3 (X de J4): `fatores.tabela` chama `ler_proventos` com `[eventos]` sem a chave `correcoes`."""
    from pathlib import Path

    from avaliacao import fatores

    lidas = []

    def ler(caminho, codigo, regras):
        lidas.append(regras)
        raise StopIteration

    monkeypatch.setattr(fatores, "ler_proventos", ler)
    monkeypatch.setattr(fatores, "conferir_regras", lambda *a: None)
    valores = manifesto.carregar()
    assert valores["eventos"].get("correcoes")
    bruto = pd.DataFrame({"ativo": [valores["ativos"]["codigos"][0]], "data": [pd.Timestamp("2015-01-02")]})
    with pytest.raises(StopIteration):
        fatores.tabela(bruto, valores["ativos"]["codigos"][:1], valores, Path("coleta.csv"))
    assert lidas and "correcoes" not in lidas[0]


def test_cruzamento_e_regra_presos_e_correcoes_conferidas_quando_ha_a_chave(tmp_path, coleta, valores):
    """Painel 97, A2 (X de J2): o cruzamento e a seção [cvm] presos sempre pelo SHA-256; as correções, pelo SHA-256
    quando a chave existe, e a execução registrada exige a chave."""
    caminho = _cruzamento(tmp_path, [(0, "confere"), (1, "diverge"), (2, "sem_documento"), (3, "sem_texto")])
    _prender(valores, caminho)
    cvm.ler_cruzamento(caminho, valores["cvm"])
    for chave in cvm.CHAVES_DE_SHA:
        with pytest.raises(ValueError, match=f"{chave} ausente"):
            cvm.ler_cruzamento(caminho, {k: v for k, v in valores["cvm"].items() if k != chave})
    with pytest.raises(ValueError, match="regra_sha256"):
        cvm.ler_cruzamento(caminho, valores["cvm"] | {"janela_dias": 3})  # o [cvm] mudou sem refazer o cruzamento
    caminho.write_bytes(caminho.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="cruzamento_sha256"):
        cvm.ler_cruzamento(caminho, valores["cvm"])
    _prender(valores, _cruzamento(tmp_path, [(0, "confere"), (1, "diverge"), (2, "sem_documento"), (3, "sem_texto")]))
    corrige = [
        _sha(1),
        "ABEV3",
        "JRS CAP PROPRIO",
        "2016-06-10",
        "corrige",
        "0,08",
        "bruto",
        "https://ipe/P2",
        "CM",
        "sim",
    ]
    confirma = [_sha(3), "ABEV3", "DIVIDENDO", "2018-12-10", "confirma", "0,25", "", "https://ipe/P4", "FR P4", "sim"]
    valores["eventos"]["correcoes"] = str(_correcoes(tmp_path, [corrige, confirma]))
    with pytest.raises(RuntimeError, match="correcoes_sha256 ausente"):
        cvm.conferir_segunda_fonte(valores, tmp_path, coleta)
    _prender_correcoes(valores, Path(valores["eventos"]["correcoes"]))
    assert cvm.conferir_segunda_fonte(valores, tmp_path, coleta)["corrigidas"] == 1
    regras = copy.deepcopy(valores["eventos"]) | {"repetidos_somam": [], "repetidos_unicos": []}
    regras["correcoes_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="correcoes_sha256"):
        ler_proventos(coleta, "ABEV3", regras)
