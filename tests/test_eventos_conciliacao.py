"""Pacote 6a: proventos com lista fechada, cisão, portal, mudanças de DISMES, conciliação e razão de preço.

Valores calculados à mão. Convenção de datas: "com" é o último pregão com direito; "ex" é o pregão seguinte, em que
o DISMES muda (layout do COTAHIST, p. 6).
"""

import math

import pandas as pd
import pytest

from avaliacao.eventos import (
    candidatas,
    conciliar,
    conferir_razao,
    fatores,
    ler_capital,
    ler_portal,
    ler_proventos,
    mudancas,
)

CABECALHO_PROVENTOS = "ticker,typeStock,valueCash,quotedPerShares,lastDatePriorEx,corporateAction"
CABECALHO_CAPITAL = "ativo,tipo,data_com,data_ex,acoes_antes,acoes_depois,fonte,documento,conferido"
CABECALHO_PORTAL = "emissora,isinCode,label,factor,lastDatePrior,approvedOn,assetIssued,remarks"
REGRAS = {
    "tipos_provento": ["DIVIDENDO", "JRS CAP PROPRIO", "RENDIMENTO", "REST CAP DIN"],
    "tipos_listados": ["RENDIMENTO", "REST CAP DIN"],
    "repetidos_somam": [],
    "repetidos_unicos": [],
}
LIMITE = 0.03
CISOES = {"EQTL3": {"data_com": "06/01/2015", "fator": 0.591, "base": "fechamento ex / fechamento com"}}


def arquivo(tmp_path, nome, cabecalho, *linhas):
    caminho = tmp_path / nome
    caminho.write_text("\n".join([cabecalho, *linhas]) + "\n", "utf-8")
    return caminho


def proventos_de(tmp_path, *linhas, ativo="PETR4", regras=REGRAS):
    return ler_proventos(arquivo(tmp_path, "p.csv", CABECALHO_PROVENTOS, *linhas), ativo, regras)


def serie(registros, ativo="ITSA4"):
    """Série bruta com DISMES: (data, abertura, fechamento, dismes)."""
    datas, aberturas, fechamentos, dismes = zip(*registros, strict=True)
    return pd.DataFrame(
        {
            "ativo": ativo,
            "data": pd.to_datetime(datas),
            "abertura": aberturas,
            "fechamento": fechamentos,
            "dismes": dismes,
        }
    )


SEM_PROVENTO = pd.DataFrame({"data_com": pd.to_datetime([]), "valor": []})
BOVA = serie(
    [
        ("2015-01-05", 50.0, 50.0, 1),
        ("2015-01-06", 50.0, 50.0, 1),
        ("2015-01-07", 49.0, 50.0, 1),  # abertura -2% sobre o fechamento de 06/01
        ("2015-01-08", 50.0, 50.0, 1),
        ("2015-01-09", 50.0, 50.0, 1),
    ],
    ativo="BOVA11",
)


@pytest.mark.rf("RF02")
def test_soma_por_classe_no_caso_da_petr4_em_11_08_2022(tmp_path):
    # Três linhas da PN na mesma data "com" (coleta de 10/10): 2,938861 + 3,366001 + 0,427141 = 6,732003;
    # sobre o fechamento "com" de 36,25, o fator é 1 - 18,57%.
    proventos = proventos_de(
        tmp_path,
        'PETR4,PN,"2,938861",1,11/08/2022,DIVIDENDO',
        'PETR4,PN,"3,366001",1,11/08/2022,DIVIDENDO',
        'PETR4,PN,"0,427141",1,11/08/2022,JRS CAP PROPRIO',
        'PETR4,ON,"9,000000",1,11/08/2022,DIVIDENDO',
    )
    assert proventos["valor"].tolist() == pytest.approx([6.732003], abs=1e-12)
    assert round(100 * 6.732003 / 36.25, 2) == 18.57


@pytest.mark.rf("RF02")
def test_tipo_fora_da_lista_para_e_listados_ficam_marcados(tmp_path):
    with pytest.raises(ValueError, match="fora da lista"):
        proventos_de(tmp_path, 'PETR4,PN,"1,00",1,05/01/2015,BONUS EM DINHEIRO')
    proventos = proventos_de(
        tmp_path, 'PETR4,PN,"1,00",1,05/01/2015,RENDIMENTO', 'PETR4,PN,"1,00",1,07/01/2015,DIVIDENDO'
    )
    assert proventos["listado"].tolist() == [True, False]
    # Sem regras, o comportamento da fatia R1 fica: tudo entra, nada é marcado.
    sem = proventos_de(tmp_path, 'PETR4,PN,"1,00",1,05/01/2015,BONUS EM DINHEIRO', regras=None)
    assert sem["valor"].tolist() == [1.0] and not sem["listado"].any()


@pytest.mark.rf("RF02")
def test_linhas_identicas_somam_contam_uma_vez_ou_ficam_pendentes(tmp_path):
    linhas = ['PETR4,PN,"0,55",1,25/04/2024,DIVIDENDO'] * 2 + ['PETR4,PN,"0,85",1,02/05/2024,DIVIDENDO'] * 2
    pendente = proventos_de(tmp_path, *linhas)
    assert pendente["repetido_pendente"].tolist() == [True, True]
    assert pendente["valor"].tolist() == pytest.approx([1.10, 1.70])
    regras = {**REGRAS, "repetidos_somam": ["PETR4 25/04/2024 0,55"], "repetidos_unicos": ["PETR4 02/05/2024 0,85"]}
    decidido = proventos_de(tmp_path, *linhas, regras=regras)
    assert decidido["valor"].tolist() == pytest.approx([1.10, 0.85])
    assert not decidido["repetido_pendente"].any()


@pytest.mark.rf("RF02")
def test_fatores_para_com_repetido_pendente_dentro_da_serie(tmp_path):
    precos = serie([("2024-04-25", 40.0, 40.0, 1), ("2024-04-26", 39.0, 39.0, 2), ("2024-04-29", 39.0, 39.0, 2)])
    proventos = proventos_de(tmp_path, *['PETR4,PN,"0,55",1,25/04/2024,DIVIDENDO'] * 2)
    capital = pd.DataFrame(columns=["data_com", "data_ex", "tipo", "fator"])
    with pytest.raises(ValueError, match="linhas idênticas"):
        fatores(precos, proventos, capital)
    fora = proventos_de(tmp_path, *['PETR4,PN,"0,55",1,25/04/2004,DIVIDENDO'] * 2)  # antes da série: nada muda
    assert fatores(precos, fora, capital).empty


@pytest.mark.rf("RF02", "RF03")
def test_cisao_leva_o_fator_do_manifesto(tmp_path):
    caminho = arquivo(tmp_path, "e.csv", CABECALHO_CAPITAL, "EQTL3,cisao,06/01/2015,07/01/2015,1,1,portal,CIS,nao")
    capital = ler_capital(caminho, "EQTL3", CISOES)
    assert capital["fator"].tolist() == [0.591]
    with pytest.raises(ValueError, match="cisão"):
        ler_capital(caminho, "EQTL3")
    with pytest.raises(ValueError, match="cisão"):
        ler_capital(caminho, "EQTL3", {"EQTL3": {**CISOES["EQTL3"], "data_com": "05/01/2015"}})


@pytest.mark.rf("RF03")
def test_portal_filtra_isin_e_rotulo_sem_repeticao_e_converte_percentual(tmp_path):
    caminho = arquivo(
        tmp_path,
        "portal.csv",
        CABECALHO_PORTAL,
        'EQTL,BREQTLACNOR0,DESDOBRAMENTO,"400,00000000000",27/11/2019,27/11/2019,BREQTLACNOR0,',
        'EQTL,BREQTLACNOR0,CIS RED CAP,"100,00000000000",24/08/2010,29/04/2010,BRRDTRACNOR7,',
        'EQTL,BREQTLACNOR0,CIS RED CAP,"100,00000000000",24/08/2010,29/04/2010,BREQTLACNOR0,',
        'ITSA,BRITSAACNPR7,BONIFICACAO,"2,00000000000",18/12/2025,15/12/2025,BRITSAACNPR7,',
        'ITSA,BRITSAR14PR5,RESG TOTAL RV,"100,00000000000",06/07/2012,06/07/2012,,',
    )
    rotulos = ["BONIFICACAO", "DESDOBRAMENTO", "GRUPAMENTO", "CIS RED CAP"]
    eqtl = ler_portal(caminho, "BREQTLACNOR0", rotulos)
    assert eqtl["tipo"].tolist() == ["cisao", "desdobramento"]
    assert math.isnan(eqtl["razao_acoes"].iloc[0]) and eqtl["razao_acoes"].iloc[1] == pytest.approx(5.0)
    itsa = ler_portal(caminho, "BRITSAACNPR7", rotulos)
    assert itsa["razao_acoes"].tolist() == pytest.approx([1.02])
    assert ler_portal(caminho, "BRITSAR14PR5", rotulos).empty  # rótulo fora da lista


def tabela_basica():
    # 06/01 -> 07/01: DISMES 10 -> 11, abertura 45 sobre fechamento 50: salto -10%, sem provento (bonificação).
    # 07/01 -> 08/01: DISMES 11 -> 12, abertura 44 sobre 45: salto -2,22%, provento 1,00 (resíduo ~0).
    precos = serie(
        [
            ("2015-01-05", 50.0, 50.0, 10),
            ("2015-01-06", 50.0, 50.0, 10),
            ("2015-01-07", 45.0, 45.0, 11),
            ("2015-01-08", 44.0, 44.0, 12),
            ("2015-01-09", 44.0, 44.0, 12),
        ]
    )
    proventos = pd.DataFrame({"data_com": pd.to_datetime(["2015-01-07"]), "valor": [1.0]})
    return mudancas(precos, proventos, BOVA), precos["data"], proventos


@pytest.mark.rf("RF03")
def test_mudancas_calculam_salto_residuo_e_referencia():
    tabela, _, _ = tabela_basica()
    assert tabela["data_com"].tolist() == list(pd.to_datetime(["2015-01-06", "2015-01-07"]))
    assert tabela["data_ex"].tolist() == list(pd.to_datetime(["2015-01-07", "2015-01-08"]))
    assert tabela["salto"].tolist() == pytest.approx([-0.10, 44 / 45 - 1])
    assert tabela["provento"].tolist() == [0.0, 1.0]
    assert tabela["residuo"].tolist() == pytest.approx([-0.10, 44 / 45 - 1 + 1 / 45])
    assert tabela["referencia"].tolist() == pytest.approx([-0.02, 0.0])


@pytest.mark.rf("RF03")
def test_candidata_pede_salto_e_provento_ausente_ou_residuo_grande():
    tabela = pd.DataFrame(
        {
            "salto": [-0.10, -0.05, -0.05, -0.02, -0.80],
            "provento": [0.0, 1.0, 1.0, 0.0, 1.0],
            "residuo": [-0.10, -0.01, -0.04, -0.02, -0.79],
        }
    )
    # bonificação; salto explicado pelo provento; resíduo grande; salto pequeno; desdobramento mascarado por provento
    assert candidatas(tabela, LIMITE).tolist() == [True, False, True, False, True]


def capital_bonificacao(data_com="2015-01-06", data_ex="2015-01-07", fator=10 / 11, tipo="bonificacao"):
    return pd.DataFrame(
        {"data_com": pd.to_datetime([data_com]), "data_ex": pd.to_datetime([data_ex]), "tipo": [tipo], "fator": [fator]}
    )


PORTAL_VAZIO = pd.DataFrame({"data_com": pd.to_datetime([]), "tipo": [], "razao_acoes": []})


@pytest.mark.rf("RF03")
def test_conciliacao_aceita_evento_documentado():
    tabela, datas, proventos = tabela_basica()
    saida = conciliar(tabela, datas, proventos, capital_bonificacao(), PORTAL_VAZIO, LIMITE)
    assert saida["descartes"].empty and saida["sem_salto"].empty


@pytest.mark.rf("RF03")
@pytest.mark.parametrize(
    ("caso", "motivo"),
    [
        ("sem_documento", "candidata sem documento em 2015-01-06"),
        ("provento_sem_mudanca", "provento sem mudança de DISMES em 2015-01-08"),
        ("evento_sem_mudanca", "sem mudança de DISMES com dia ex 2015-01-08"),
        ("portal_sem_linha", r"evento do portal \(desdobramento, 2015-01-07\) sem linha"),
    ],
)
def test_conciliacao_para_com_a_lista(caso, motivo):
    tabela, datas, proventos = tabela_basica()
    capital, portal = capital_bonificacao(), PORTAL_VAZIO
    if caso == "sem_documento":
        capital = capital.iloc[0:0]  # salto -10% contra BOVA11 -2%: não é descartável
    elif caso == "provento_sem_mudanca":
        proventos = pd.concat([proventos, pd.DataFrame({"data_com": pd.to_datetime(["2015-01-08"]), "valor": [0.5]})])
    elif caso == "evento_sem_mudanca":
        capital = capital_bonificacao(data_ex="2015-01-08")
    else:
        portal = pd.DataFrame({"data_com": pd.to_datetime(["2015-01-07"]), "tipo": ["desdobramento"], "razao_acoes": 5})
    with pytest.raises(ValueError, match=motivo):
        conciliar(tabela, datas, proventos, capital, portal, LIMITE)


@pytest.mark.rf("RF03")
def test_candidata_que_acompanha_o_bova11_vira_descarte_e_mudanca_livre_vai_para_sem_salto():
    # 06/01 -> 07/01: salto -3,5%, sem provento, BOVA11 -2%: |resíduo - BOVA11| = 1,5% < 3%, descarte.
    # 07/01 -> 08/01: salto 0, sem provento, sem documento: mudança sem salto.
    precos = serie(
        [
            ("2015-01-05", 20.0, 20.0, 5),
            ("2015-01-06", 20.0, 20.0, 5),
            ("2015-01-07", 19.3, 19.3, 6),
            ("2015-01-08", 19.3, 19.3, 7),
            ("2015-01-09", 19.3, 19.3, 7),
        ]
    )
    tabela = mudancas(precos, SEM_PROVENTO, BOVA)
    saida = conciliar(tabela, precos["data"], SEM_PROVENTO, capital_bonificacao().iloc[0:0], PORTAL_VAZIO, LIMITE)
    assert saida["descartes"]["data_com"].tolist() == [pd.Timestamp("2015-01-06")]
    assert saida["descartes"]["motivo"].str.contains("BOVA11").all()
    assert saida["sem_salto"]["data_com"].tolist() == [pd.Timestamp("2015-01-07")]
    # A mesma candidata no portal não pode ser descartada: o portal documenta um evento.
    portal = pd.DataFrame({"data_com": pd.to_datetime(["2015-01-06"]), "tipo": ["bonificacao"], "razao_acoes": 1.1})
    with pytest.raises(ValueError, match="portal"):
        conciliar(tabela, precos["data"], SEM_PROVENTO, capital_bonificacao().iloc[0:0], portal, LIMITE)


@pytest.mark.rf("RF03")
def test_razao_de_preco_contra_o_fator_com_cisao_isenta():
    tabela, _, _ = tabela_basica()
    # Razão 0,90 contra 10/11 = 0,9091: desvio -1%, dentro de 3%.
    ok = conferir_razao(tabela, capital_bonificacao(), 0.03, cisao_isenta=True)
    assert ok["desvio"].tolist() == pytest.approx([0.90 / (10 / 11) - 1])
    with pytest.raises(ValueError, match="fora da tolerância"):
        conferir_razao(tabela, capital_bonificacao(fator=0.5), 0.03, cisao_isenta=True)
    cisao = capital_bonificacao(fator=0.5, tipo="cisao")
    assert conferir_razao(tabela, cisao, 0.03, cisao_isenta=True)["isento"].tolist() == [True]
    with pytest.raises(ValueError, match="fora da tolerância"):
        conferir_razao(tabela, cisao, 0.03, cisao_isenta=False)
    # O provento da mesma data entra no esperado: 07/01 tem provento de 1,00 sobre 45.
    com_provento = capital_bonificacao("2015-01-07", "2015-01-08", fator=1.0, tipo="cisao")
    linha = conferir_razao(tabela, com_provento, 0.03, cisao_isenta=False)
    assert linha["desvio"].tolist() == pytest.approx([(44 / 45) / (1 - 1 / 45) - 1])
