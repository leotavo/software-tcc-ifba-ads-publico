"""Pacote 6a: proventos com lista fechada, cisão, portal, mudanças de DISMES, conciliação e razão de preço.

Valores calculados à mão. Convenção de datas: "com" é o último pregão com direito; "ex" é o pregão seguinte, em que
o DISMES muda (layout do COTAHIST, p. 6). Os testes de fronteira (crítica do 6a, A9) montam a tabela por literais,
sem passar por preços: preços dão 97/100 - 1 = -0,030000000000000027, que não separa `>=` de `>`.
"""

import math

import pandas as pd
import pytest

from avaliacao.eventos import (
    candidatas,
    conciliar,
    conferir_razao,
    conferir_regras,
    fatores,
    ler_capital,
    ler_portal,
    ler_proventos,
    mudancas,
)

CABECALHO_PROVENTOS = "ticker,typeStock,valueCash,quotedPerShares,lastDatePriorEx,corporateAction,dateApproval"
CABECALHO_CAPITAL = "ativo,tipo,data_com,data_ex,acoes_antes,acoes_depois,fonte,documento,conferido"
CABECALHO_PORTAL = "emissora,isinCode,label,factor,lastDatePrior,approvedOn,assetIssued,remarks"
CISOES = {"EQTL3": {"data_com": "06/01/2015", "fator": 0.591, "base": "EQTL3 ex / (EQTL3 ex + RDTR3 ex)"}}
REGRAS = {
    "tipos_provento": ["DIVIDENDO", "JRS CAP PROPRIO", "RENDIMENTO", "REST CAP DIN"],
    "tipos_listados": ["RENDIMENTO", "REST CAP DIN"],
    "jcp": "liquido",  # G11 (pacote 16)
    "jcp_fator": 0.85,
    "repetidos_somam": [],
    "repetidos_unicos": [],
    "emissoras_portal": ["ABEV", "EQTL", "ITSA", "LREN", "PETR", "TOTS"],
    "rotulos_portal": {
        "BONIFICACAO": "bonificacao",
        "DESDOBRAMENTO": "desdobramento",
        "GRUPAMENTO": "grupamento",
        "CIS RED CAP": "cisao",
    },
    "rotulos_percentuais": ["BONIFICACAO", "DESDOBRAMENTO"],
    "cisao": CISOES,
}
LIMITE = 0.03
TOL_PORTAL = 1e-6


def arquivo(tmp_path, nome, cabecalho, *linhas):
    caminho = tmp_path / nome
    caminho.write_text("\n".join([cabecalho, *linhas]) + "\n", "utf-8")
    return caminho


def proventos_de(tmp_path, *linhas, ativo="PETR4", regras=REGRAS):
    return ler_proventos(arquivo(tmp_path, "p.csv", CABECALHO_PROVENTOS, *linhas), ativo, regras)


def conc(tabela, datas, proventos, capital, portal, notas=None):
    return conciliar(tabela, datas, proventos, capital, portal, LIMITE, TOL_PORTAL, notas or {})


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
PORTAL_VAZIO = pd.DataFrame({"data_com": pd.to_datetime([]), "tipo": [], "razao_acoes": []})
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


def capital_de(data_com="2015-01-06", data_ex="2015-01-07", fator=10 / 11, tipo="bonificacao"):
    return pd.DataFrame(
        {"data_com": pd.to_datetime([data_com]), "data_ex": pd.to_datetime([data_ex]), "tipo": [tipo], "fator": [fator]}
    )


def portal_de(data_com, tipo, razao):
    return pd.DataFrame({"data_com": pd.to_datetime([data_com]), "tipo": [tipo], "razao_acoes": [razao]})


def literal(**colunas):
    """Tabela de mudanças montada por literais (uma linha), com as colunas que `conciliar` lê."""
    base = {
        "ativo": "ITSA4",
        "data_com": pd.Timestamp("2015-01-06"),
        "data_ex": pd.Timestamp("2015-01-07"),
        "passo": 1,
        "fechamento_com": 10.0,
        "provento": 0.0,
        "referencia": 0.0,
    }
    base.update(colunas)
    return pd.DataFrame([base])


DATAS_LITERAIS = pd.Series(pd.to_datetime(["2015-01-05", "2015-01-06", "2015-01-07", "2015-01-08"]))


# --- proventos -----------------------------------------------------------------------------------------------


@pytest.mark.rf("RF02")
def test_soma_por_classe_no_caso_da_petr4_em_11_08_2022(tmp_path):
    # Três linhas da PN na mesma data "com" (coleta de 10/10): 2,938861 + 3,366001 + 0,427141 = 6,732003 com o JCP
    # bruto; sobre o fechamento "com" de 36,25, o fator é 1 - 18,57%. Com o JCP líquido (G11, pacote 16), o JCP entra
    # como 0,427141 x 0,85, e a soma é 6,30486185.
    proventos = proventos_de(
        tmp_path,
        'PETR4,PN,"2,938861",1,11/08/2022,DIVIDENDO,28/07/2022',
        'PETR4,PN,"3,366001",1,11/08/2022,DIVIDENDO,28/07/2022',
        'PETR4,PN,"0,427141",1,11/08/2022,JRS CAP PROPRIO,28/07/2022',
        'PETR4,ON,"9,000000",1,11/08/2022,DIVIDENDO,28/07/2022',
    )
    assert proventos["valor"].tolist() == pytest.approx([2.938861 + 3.366001 + 0.427141 * 0.85], abs=1e-12)
    bruto = proventos_de(
        tmp_path,
        'PETR4,PN,"2,938861",1,11/08/2022,DIVIDENDO,28/07/2022',
        'PETR4,PN,"3,366001",1,11/08/2022,DIVIDENDO,28/07/2022',
        'PETR4,PN,"0,427141",1,11/08/2022,JRS CAP PROPRIO,28/07/2022',
        regras={**REGRAS, "jcp": "bruto"},
    )
    assert bruto["valor"].tolist() == pytest.approx([6.732003], abs=1e-12)
    assert round(100 * 6.732003 / 36.25, 2) == 18.57


@pytest.mark.rf("RF02")
def test_g11_jcp_liquido_multiplica_so_o_jcp_antes_da_soma_por_data(tmp_path):
    # Pacote 16 (G11, decisão do autor de 13/11/2026): `[eventos] jcp = "liquido"` multiplica o valor do JCP do portal
    # por `jcp_fator` (0,85: IRRF de 15%); dividendo, rendimento e restituição de capital ficam como vêm. O fator vale
    # por linha, antes da soma por data "com" e antes da divisão por lote de mil ações.
    linhas = [
        'PETR4,PN,"1,00",1,05/01/2015,JRS CAP PROPRIO,01/01/2015',
        'PETR4,PN,"1,00",1,05/01/2015,DIVIDENDO,01/01/2015',
        'PETR4,PN,"2000,00",1000,07/01/2015,JRS CAP PROPRIO,01/01/2015',
        'PETR4,PN,"1,00",1,09/01/2015,RENDIMENTO,01/01/2015',
        'PETR4,PN,"1,00",1,12/01/2015,REST CAP DIN,01/01/2015',
    ]
    liquido = proventos_de(tmp_path, *linhas)
    assert liquido["valor"].tolist() == pytest.approx([1.85, 1.70, 1.0, 1.0], abs=1e-12)
    bruto = proventos_de(tmp_path, *linhas, regras={**REGRAS, "jcp": "bruto"})
    assert bruto["valor"].tolist() == pytest.approx([2.0, 2.0, 1.0, 1.0], abs=1e-12)
    with pytest.raises(ValueError, match="jcp"):
        proventos_de(tmp_path, *linhas, regras={**REGRAS, "jcp": "liquido 15%"})
    for fator in (0.0, 1.0, 1.15, -0.85, "0,85"):
        with pytest.raises(ValueError, match="jcp_fator"):
            proventos_de(tmp_path, *linhas, regras={**REGRAS, "jcp_fator": fator})
    sem_fator = {k: v for k, v in REGRAS.items() if k != "jcp_fator"}
    with pytest.raises(ValueError, match="jcp_fator"):
        proventos_de(tmp_path, *linhas, regras=sem_fator)


@pytest.mark.rf("RF02")
def test_tipo_fora_da_lista_para_e_listados_ficam_marcados(tmp_path):
    with pytest.raises(ValueError, match="fora da lista"):
        proventos_de(tmp_path, 'PETR4,PN,"1,00",1,05/01/2015,BONUS EM DINHEIRO,01/01/2015')
    proventos = proventos_de(
        tmp_path,
        'PETR4,PN,"1,00",1,05/01/2015,RENDIMENTO,01/01/2015',
        'PETR4,PN,"1,00",1,07/01/2015,DIVIDENDO,01/01/2015',
    )
    assert proventos["listado"].tolist() == [True, False]
    sem = proventos_de(tmp_path, 'PETR4,PN,"1,00",1,05/01/2015,BONUS EM DINHEIRO,01/01/2015', regras=None)
    assert sem["valor"].tolist() == [1.0] and not sem["listado"].any()


@pytest.mark.rf("RF02")
def test_repetidos_somam_contam_uma_vez_ou_ficam_pendentes(tmp_path):
    linhas = ['PETR4,PN,"0,55",1,25/04/2024,DIVIDENDO,25/04/2024'] * 2 + [
        'PETR4,PN,"0,85",1,02/05/2024,DIVIDENDO,25/04/2024',
        'PETR4,PN,"0,85",1,02/05/2024,DIVIDENDO,01/03/2024',  # A1: outra data de aprovação, mesmo grupo
    ]
    pendente = proventos_de(tmp_path, *linhas)
    assert pendente["repetido_pendente"].tolist() == [True, True]
    assert pendente["valor"].tolist() == pytest.approx([1.10, 1.70])
    regras = {
        **REGRAS,
        "repetidos_somam": ["PETR4 25/04/2024 0,55 DIVIDENDO"],
        "repetidos_unicos": ["PETR4 02/05/2024 0,85 DIVIDENDO"],
    }
    decidido = proventos_de(tmp_path, *linhas, regras=regras)
    assert decidido["valor"].tolist() == pytest.approx([1.10, 0.85])
    assert not decidido["repetido_pendente"].any()


@pytest.mark.rf("RF02")
def test_mesmo_valor_com_outro_tipo_nao_e_repetido(tmp_path):
    proventos = proventos_de(
        tmp_path,
        'PETR4,PN,"0,55",1,25/04/2024,DIVIDENDO,25/04/2024',
        'PETR4,PN,"0,55",1,25/04/2024,JRS CAP PROPRIO,25/04/2024',
    )
    assert not proventos["repetido_pendente"].any() and proventos["valor"].tolist() == pytest.approx([0.55 * 1.85])


@pytest.mark.rf("RF02")
def test_fatores_para_com_repetido_pendente_dentro_da_serie(tmp_path):
    precos = serie([("2024-04-25", 40.0, 40.0, 1), ("2024-04-26", 39.0, 39.0, 2), ("2024-04-29", 39.0, 39.0, 2)])
    proventos = proventos_de(tmp_path, *['PETR4,PN,"0,55",1,25/04/2024,DIVIDENDO,25/04/2024'] * 2)
    capital = pd.DataFrame(columns=["data_com", "data_ex", "tipo", "fator"])
    with pytest.raises(ValueError, match="linhas idênticas"):
        fatores(precos, proventos, capital)
    fora = proventos_de(tmp_path, *['PETR4,PN,"0,55",1,25/04/2004,DIVIDENDO,25/04/2004'] * 2)
    assert fatores(precos, fora, capital).empty


@pytest.mark.rf("RF02", "RF03")
def test_regras_orfas_param(tmp_path):
    proventos = arquivo(
        tmp_path, "p.csv", CABECALHO_PROVENTOS, *['PETR4,PN,"0,55",1,25/04/2024,DIVIDENDO,25/04/2024'] * 2
    )
    capital = arquivo(tmp_path, "e.csv", CABECALHO_CAPITAL, "EQTL3,cisao,06/01/2015,07/01/2015,1,1,portal,CIS,nao")
    chave = "PETR4 25/04/2024 0,55 DIVIDENDO"
    conferir_regras(proventos, capital, {**REGRAS, "repetidos_somam": [chave]})
    with pytest.raises(ValueError, match="duas listas"):
        conferir_regras(proventos, capital, {**REGRAS, "repetidos_somam": [chave], "repetidos_unicos": [chave]})
    with pytest.raises(ValueError, match="sem grupo"):
        conferir_regras(proventos, capital, {**REGRAS, "repetidos_unicos": ["PETR4 25/04/2024 0,56 DIVIDENDO"]})
    sem_cisao = arquivo(
        tmp_path, "e2.csv", CABECALHO_CAPITAL, "LREN3,bonificacao,06/01/2015,07/01/2015,10,11,ri,AGE,sim"
    )
    with pytest.raises(ValueError, match="cisão de EQTL3"):
        conferir_regras(proventos, sem_cisao, REGRAS)


# --- capital e portal ----------------------------------------------------------------------------------------


@pytest.mark.rf("RF02", "RF03")
def test_cisao_leva_o_fator_do_manifesto(tmp_path):
    caminho = arquivo(tmp_path, "e.csv", CABECALHO_CAPITAL, "EQTL3,cisao,06/01/2015,07/01/2015,1,1,portal,CIS,nao")
    assert ler_capital(caminho, "EQTL3", CISOES)["fator"].tolist() == [0.591]
    with pytest.raises(ValueError, match="cisão"):
        ler_capital(caminho, "EQTL3")
    with pytest.raises(ValueError, match="cisão"):
        ler_capital(caminho, "EQTL3", {"EQTL3": {**CISOES["EQTL3"], "data_com": "05/01/2015"}})


PORTAL = [
    'EQTL,BREQTLACNOR0,DESDOBRAMENTO,"400,00000000000",27/11/2019,27/11/2019,BREQTLACNOR0,',
    'EQTL,BREQTLACNOR0,CIS RED CAP,"100,00000000000",24/08/2010,29/04/2010,BRRDTRACNOR7,',
    'EQTL,BREQTLACNOR0,CIS RED CAP,"100,00000000000",24/08/2010,29/04/2010,BREQTLACNOR0,',
    'ITSA,BRITSAACNPR7,BONIFICACAO,"2,00000000000",18/12/2025,15/12/2025,BRITSAACNPR7,',
    'ITSA,BRITSAR14PR5,RESG TOTAL RV,"100,00000000000",06/07/2012,06/07/2012,,',
]


@pytest.mark.rf("RF03")
def test_portal_filtra_isin_sem_repeticao_e_converte_percentual(tmp_path):
    caminho = arquivo(tmp_path, "portal.csv", CABECALHO_PORTAL, *PORTAL)
    eqtl = ler_portal(caminho, "BREQTLACNOR0", REGRAS)
    assert eqtl["tipo"].tolist() == ["cisao", "desdobramento"]
    assert math.isnan(eqtl["razao_acoes"].iloc[0]) and eqtl["razao_acoes"].iloc[1] == pytest.approx(5.0)
    assert ler_portal(caminho, "BRITSAACNPR7", REGRAS)["razao_acoes"].tolist() == pytest.approx([1.02])


@pytest.mark.rf("RF03")
def test_portal_para_com_emissora_nao_consultada_ou_rotulo_desconhecido(tmp_path):
    caminho = arquivo(tmp_path, "portal.csv", CABECALHO_PORTAL, *PORTAL)
    with pytest.raises(ValueError, match="emissora XXXX"):
        ler_portal(caminho, "BRXXXXACNOR0", REGRAS)
    with pytest.raises(ValueError, match="RESG TOTAL RV"):
        ler_portal(caminho, "BRITSAR14PR5", REGRAS)  # recibo da ITSA: emissora consultada, rótulo fora do mapa
    assert ler_portal(caminho, "BRABEVACNOR1", REGRAS).empty  # consultada, sem evento: o caso da ABEV3


# --- mudanças, candidatas e conciliação -------------------------------------------------------------------------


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
def test_mudancas_calculam_salto_residuo_passo_e_referencia():
    tabela, _, _ = tabela_basica()
    assert tabela["data_com"].tolist() == list(pd.to_datetime(["2015-01-06", "2015-01-07"]))
    assert tabela["data_ex"].tolist() == list(pd.to_datetime(["2015-01-07", "2015-01-08"]))
    assert tabela["salto"].tolist() == pytest.approx([-0.10, 44 / 45 - 1])
    assert tabela["provento"].tolist() == [0.0, 1.0]
    assert tabela["residuo"].tolist() == pytest.approx([-0.10, 44 / 45 - 1 + 1 / 45])
    assert tabela["referencia"].tolist() == pytest.approx([-0.02, 0.0])
    assert tabela["passo"].tolist() == [1, 1] and (tabela["ativo"] == "ITSA4").all()


@pytest.mark.rf("RF03")
def test_salto_e_pela_abertura_e_nao_pelo_fechamento():
    precos = serie([("2015-01-05", 50.0, 50.0, 1), ("2015-01-06", 45.0, 40.0, 2), ("2015-01-07", 40.0, 40.0, 2)])
    tabela = mudancas(precos, SEM_PROVENTO, BOVA)
    assert tabela["salto"].tolist() == pytest.approx([-0.10])  # 45 / 50 - 1; pelo fechamento seria -0,20


@pytest.mark.rf("RF03")
def test_candidata_pede_salto_e_provento_ausente_ou_residuo_grande():
    tabela = pd.DataFrame(
        {
            "salto": [-0.10, -0.05, -0.05, -0.02, -0.80],
            "provento": [0.0, 1.0, 1.0, 0.0, 1.0],
            "residuo": [-0.10, -0.01, -0.04, -0.02, -0.79],
        }
    )
    assert candidatas(tabela, LIMITE).tolist() == [True, False, True, False, True]


@pytest.mark.rf("RF03")
def test_fronteira_da_candidata_por_literais():
    # salto exatamente no limite conta (>=); resíduo exatamente no limite conta, com provento.
    tabela = pd.DataFrame(
        {"salto": [-0.03, -0.05, -0.02], "provento": [0.0, 1.0, 0.0], "residuo": [-0.03, -0.03, -0.02]}
    )
    assert candidatas(tabela, 0.03).tolist() == [True, True, False]


@pytest.mark.rf("RF03")
def test_fronteira_do_descarte_por_literais():
    # Distância |resíduo - BOVA11| exatamente igual ao limite não descarta: a execução para.
    no_limite = literal(salto=-0.03, residuo=-0.03, referencia=0.0)
    with pytest.raises(ValueError, match="candidata sem documento"):
        conc(no_limite, DATAS_LITERAIS, SEM_PROVENTO, capital_de().iloc[0:0], PORTAL_VAZIO)
    abaixo = literal(salto=-0.03, residuo=-0.03, referencia=-0.005)  # distância 0,025
    saida = conc(abaixo, DATAS_LITERAIS, SEM_PROVENTO, capital_de().iloc[0:0], PORTAL_VAZIO)
    assert saida["descartes"]["data_com"].tolist() == [pd.Timestamp("2015-01-06")]


@pytest.mark.rf("RF03")
def test_conciliacao_aceita_evento_documentado():
    tabela, datas, proventos = tabela_basica()
    saida = conc(tabela, datas, proventos, capital_de(), PORTAL_VAZIO)
    assert saida["descartes"].empty and saida["sem_salto"].empty


@pytest.mark.rf("RF03")
@pytest.mark.parametrize(
    ("caso", "motivo"),
    [
        ("sem_documento", "candidata sem documento em 2015-01-06"),
        ("provento_sem_mudanca", "provento sem mudança de DISMES em 2015-01-08"),
        ("evento_sem_mudanca", "sem mudança de DISMES com dia ex 2015-01-08"),
        ("portal_sem_linha", r"evento do portal \(desdobramento, 2015-01-07\) sem linha"),
        ("portal_mesmo_dia_outro_tipo", r"evento do portal \(desdobramento, 2015-01-06\) sem linha"),
        ("portal_razao_diferente", r"razão de ações do portal \(1.01\) difere"),
    ],
)
def test_conciliacao_para_com_a_lista(caso, motivo):
    tabela, datas, proventos = tabela_basica()
    capital, portal = capital_de(), PORTAL_VAZIO
    if caso == "sem_documento":
        capital = capital.iloc[0:0]  # salto -10% contra BOVA11 -2%: não é descartável
    elif caso == "provento_sem_mudanca":
        proventos = pd.concat([proventos, pd.DataFrame({"data_com": pd.to_datetime(["2015-01-08"]), "valor": [0.5]})])
    elif caso == "evento_sem_mudanca":
        capital = capital_de(data_ex="2015-01-08")
    elif caso == "portal_sem_linha":
        portal = portal_de("2015-01-07", "desdobramento", 5.0)
    elif caso == "portal_mesmo_dia_outro_tipo":
        portal = portal_de("2015-01-06", "desdobramento", 5.0)  # eventos.csv tem bonificação nessa data
    else:
        portal = portal_de("2015-01-06", "bonificacao", 1.01)  # documento diz 10%, portal diz 1%
    with pytest.raises(ValueError, match=motivo):
        conc(tabela, datas, proventos, capital, portal)


@pytest.mark.rf("RF03")
def test_razao_do_portal_igual_a_do_documento_passa():
    tabela, datas, proventos = tabela_basica()
    saida = conc(tabela, datas, proventos, capital_de(), portal_de("2015-01-06", "bonificacao", 1.1))
    assert saida["descartes"].empty


@pytest.mark.rf("RF03")
def test_dismes_que_pula_dois_pede_provento_e_evento_juntos_ou_nota():
    precos = serie(
        [
            ("2015-01-05", 50.0, 50.0, 10),
            ("2015-01-06", 50.0, 50.0, 10),
            ("2015-01-07", 45.0, 45.0, 12),  # pula 2: bonificação documentada, sem provento
            ("2015-01-08", 45.0, 45.0, 12),
        ]
    )
    tabela = mudancas(precos, SEM_PROVENTO, BOVA)
    with pytest.raises(ValueError, match="DISMES pula 2 em 2015-01-06"):
        conc(tabela, precos["data"], SEM_PROVENTO, capital_de(), PORTAL_VAZIO)
    conc(tabela, precos["data"], SEM_PROVENTO, capital_de(), PORTAL_VAZIO, {"ITSA4 06/01/2015": "dois direitos"})
    proventos = pd.DataFrame({"data_com": pd.to_datetime(["2015-01-06"]), "valor": [0.5]})
    tabela2 = mudancas(precos, proventos, BOVA)  # provento e evento na mesma data explicam os dois direitos
    conc(tabela2, precos["data"], proventos, capital_de(), PORTAL_VAZIO)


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
    saida = conc(tabela, precos["data"], SEM_PROVENTO, capital_de().iloc[0:0], PORTAL_VAZIO)
    assert saida["descartes"]["data_com"].tolist() == [pd.Timestamp("2015-01-06")]
    assert saida["descartes"]["motivo"].str.contains("BOVA11").all()
    assert saida["sem_salto"]["data_com"].tolist() == [pd.Timestamp("2015-01-07")]
    portal = portal_de("2015-01-06", "bonificacao", 1.1)  # no portal: não pode ser descartada
    with pytest.raises(ValueError, match="portal"):
        conc(tabela, precos["data"], SEM_PROVENTO, capital_de().iloc[0:0], portal)


# --- razão de preço ------------------------------------------------------------------------------------------


@pytest.mark.rf("RF03")
def test_razao_de_preco_contra_o_fator_com_cisao_isenta():
    tabela, _, _ = tabela_basica()
    ok = conferir_razao(tabela, capital_de(), 0.03, cisao_isenta=True)
    assert ok["desvio"].tolist() == pytest.approx([0.90 / (10 / 11) - 1])  # -1%, dentro de 3%
    with pytest.raises(ValueError, match="fora da tolerância"):
        conferir_razao(tabela, capital_de(fator=0.5), 0.03, cisao_isenta=True)
    cisao = capital_de(fator=0.5, tipo="cisao")
    assert conferir_razao(tabela, cisao, 0.03, cisao_isenta=True)["isento"].tolist() == [True]
    with pytest.raises(ValueError, match="fora da tolerância"):
        conferir_razao(tabela, cisao, 0.03, cisao_isenta=False)
    com_provento = capital_de("2015-01-07", "2015-01-08", fator=1.0, tipo="cisao")
    linha = conferir_razao(tabela, com_provento, 0.03, cisao_isenta=False)
    assert linha["desvio"].tolist() == pytest.approx([(44 / 45) / (1 - 1 / 45) - 1])


@pytest.mark.rf("RF03")
def test_fronteira_da_tolerancia_da_razao_exata_em_binario():
    # Tolerância 0,25 e salto 0,25 com fator 1: desvio exatamente 0,25, que para (>=). Desvio de 0,375, entre a
    # tolerância e o dobro dela, também para. Abaixo, 0,125, passa.
    capital = capital_de(fator=1.0)
    for salto in (0.25, 0.375):
        with pytest.raises(ValueError, match="fora da tolerância"):
            conferir_razao(literal(salto=salto), capital, 0.25, cisao_isenta=True)
    assert conferir_razao(literal(salto=0.125), capital, 0.25, cisao_isenta=True)["desvio"].tolist() == [0.125]
