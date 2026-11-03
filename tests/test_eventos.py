"""Ajuste por eventos (RF02): proventos e eventos de capital, com valores calculados à mão.

Convenção: o fator de um evento multiplica a abertura e o fechamento de todo pregão até o último dia "com",
inclusive; o primeiro pregão "ex" em diante fica como está. Assim, o último preço da série é sempre o bruto.
"""

import pandas as pd
import pytest

from avaliacao.eventos import ajustar, classe, fatores, ler_capital, ler_proventos, pendentes

CABECALHO_PROVENTOS = "ticker,typeStock,valueCash,quotedPerShares,lastDatePriorEx,corporateAction"
CABECALHO_CAPITAL = "ativo,tipo,data_com,data_ex,acoes_antes,acoes_depois,fonte,documento,conferido"
PROVENTO_ANTIGO = 'LREN3,ON,"1,00",1,02/01/2000,DIVIDENDO'  # antes de toda série dos testes: não muda nada


def serie(*registros, ativo="LREN3"):
    """Série de um ativo: (data, abertura, fechamento)."""
    datas, aberturas, fechamentos = zip(*registros, strict=True)
    return pd.DataFrame(
        {"ativo": ativo, "data": pd.to_datetime(datas), "abertura": aberturas, "fechamento": fechamentos}
    )


def arquivo(tmp_path, nome, cabecalho, *linhas):
    caminho = tmp_path / nome
    caminho.write_text("\n".join([cabecalho, *linhas]) + "\n", "utf-8")
    return caminho


def capital_de(tmp_path, *linhas, ativo="LREN3"):
    return ler_capital(arquivo(tmp_path, "eventos.csv", CABECALHO_CAPITAL, *linhas), ativo)


def proventos_de(tmp_path, *linhas, ativo="LREN3"):
    return ler_proventos(arquivo(tmp_path, "proventos.csv", CABECALHO_PROVENTOS, *linhas), ativo)


@pytest.mark.rf("RF02")
def test_classe_vem_do_final_do_codigo():
    assert classe("LREN3") == "ON"
    assert classe("ITSA4") == "PN"
    with pytest.raises(ValueError, match="classe"):
        classe("BOVA11")


@pytest.mark.rf("RF02")
def test_proventos_somam_por_data_com_so_na_classe_do_ativo(tmp_path):
    proventos = proventos_de(
        tmp_path,
        'LREN3,ON,"0,30",1,05/01/2015,DIVIDENDO',
        'LREN3,ON,"0,20",1,05/01/2015,JRS CAP PROPRIO',  # mesma data "com": soma
        'LREN3,PN,"9,00",1,05/01/2015,DIVIDENDO',  # outra classe: fora
        'LREN3,ON,"500,00",1000,07/01/2015,DIVIDENDO',  # cotado por mil ações: 0,50 por ação
        'PETR4,PN,"1,00",1,05/01/2015,DIVIDENDO',  # outro ativo
    )
    assert proventos["data_com"].tolist() == list(pd.to_datetime(["2015-01-05", "2015-01-07"]))
    assert proventos["valor"].tolist() == pytest.approx([0.50, 0.50])


@pytest.mark.rf("RF02")
def test_ativo_sem_nenhum_provento_na_coleta_para(tmp_path):
    # Código digitado errado, ou classe sem coleta, não pode virar "sem proventos" em silêncio.
    with pytest.raises(ValueError, match="nenhum provento"):
        proventos_de(tmp_path, 'LREN3,ON,"0,30",1,05/01/2015,DIVIDENDO', ativo="LREN4")


@pytest.mark.rf("RF02")
def test_provento_tira_o_salto_do_dia_ex(tmp_path):
    # Fechamento "com" 10,00; provento de 1,00; o preço cai para 9,00 no dia "ex" sem o valor da empresa mudar.
    precos = serie(("2015-01-02", 9.8, 10.0), ("2015-01-05", 10.1, 10.0), ("2015-01-06", 9.0, 9.0))
    proventos = proventos_de(tmp_path, 'LREN3,ON,"1,00",1,05/01/2015,DIVIDENDO')
    tabela = fatores(precos, proventos, capital_de(tmp_path))
    assert tabela["fator"].tolist() == pytest.approx([0.9])
    ajustada = ajustar(precos, tabela)
    assert ajustada["fechamento"].tolist() == pytest.approx([9.0, 9.0, 9.0])
    assert ajustada["abertura"].tolist() == pytest.approx([9.8 * 0.9, 10.1 * 0.9, 9.0])  # mesmo fator


@pytest.mark.rf("RF02")
def test_desdobramento_e_bonificacao_pela_razao_de_acoes(tmp_path):
    capital = capital_de(
        tmp_path,
        "LREN3,desdobramento,05/01/2015,06/01/2015,1,5,ri,AGE,nao",
        "LREN3,bonificacao,07/01/2015,08/01/2015,10,11,ri,AGE,sim",
        "PETR4,grupamento,05/01/2015,06/01/2015,10,1,ri,AGE,nao",  # outro ativo
    )
    assert capital["fator"].tolist() == pytest.approx([1 / 5, 10 / 11])
    precos = serie(
        ("2015-01-05", 50.0, 50.0), ("2015-01-06", 10.0, 11.0), ("2015-01-07", 11.0, 11.0), ("2015-01-08", 10.0, 10.0)
    )
    ajustada = ajustar(precos, fatores(precos, proventos_de(tmp_path, PROVENTO_ANTIGO), capital))
    assert ajustada["fechamento"].tolist() == pytest.approx([50 / 5 * 10 / 11, 11 * 10 / 11, 11 * 10 / 11, 10.0])


@pytest.mark.rf("RF02")
def test_grupamento_multiplica_os_precos_anteriores(tmp_path):
    # Grupamento de 10 para 1: o preço sobe de 1,00 para 10,00 no dia "ex"; os anteriores ficam 10 vezes maiores.
    capital = capital_de(tmp_path, "LREN3,grupamento,05/01/2015,06/01/2015,10,1,ri,AGE,nao")
    precos = serie(("2015-01-02", 0.9, 1.1), ("2015-01-05", 1.0, 1.0), ("2015-01-06", 10.0, 10.0))
    ajustada = ajustar(precos, fatores(precos, proventos_de(tmp_path, PROVENTO_ANTIGO), capital))
    assert ajustada["fechamento"].tolist() == pytest.approx([11.0, 10.0, 10.0])
    assert ajustada["abertura"].tolist() == pytest.approx([9.0, 10.0, 10.0])


@pytest.mark.rf("RF02")
def test_eventos_na_mesma_data_multiplicam(tmp_path):
    # LREN3, 23/09/2015: JCP e desdobramento com o mesmo último dia "com".
    precos = serie(("2015-09-23", 100.0, 100.0), ("2015-09-24", 19.0, 19.0))
    proventos = proventos_de(tmp_path, 'LREN3,ON,"5,00",1,23/09/2015,JRS CAP PROPRIO')
    capital = capital_de(tmp_path, "LREN3,desdobramento,23/09/2015,24/09/2015,1,5,ri,AGE,nao")
    ajustada = ajustar(precos, fatores(precos, proventos, capital))
    assert ajustada["fechamento"].iloc[0] == pytest.approx(100 * 0.95 / 5)


@pytest.mark.rf("RF02")
def test_provento_fora_da_serie_nao_entra_e_dentro_sem_pregao_para(tmp_path):
    precos = serie(("2015-01-02", 10.0, 10.0), ("2015-01-06", 10.0, 10.0))
    proventos = proventos_de(
        tmp_path,
        'LREN3,ON,"1,00",1,30/12/2014,DIVIDENDO',  # antes da série: não muda retorno algum
        'LREN3,ON,"1,00",1,06/01/2015,DIVIDENDO',  # último pregão: o "ex" fica fora da série
    )
    assert fatores(precos, proventos, capital_de(tmp_path)).empty
    proventos = proventos_de(tmp_path, 'LREN3,ON,"1,00",1,05/01/2015,DIVIDENDO')
    with pytest.raises(ValueError, match="sem pregão"):
        fatores(precos, proventos, capital_de(tmp_path))


@pytest.mark.rf("RF02")
def test_provento_maior_que_o_preco_para(tmp_path):
    precos = serie(("2015-01-05", 1.0, 1.0), ("2015-01-06", 1.0, 1.0))
    proventos = proventos_de(tmp_path, 'LREN3,ON,"1,00",1,05/01/2015,DIVIDENDO')
    with pytest.raises(ValueError, match="fator"):
        fatores(precos, proventos, capital_de(tmp_path))


@pytest.mark.rf("RF02")
def test_data_ex_que_nao_e_o_pregao_seguinte_para(tmp_path):
    precos = serie(("2015-01-05", 50.0, 50.0), ("2015-01-06", 10.0, 10.0), ("2015-01-07", 10.0, 10.0))
    capital = capital_de(tmp_path, "LREN3,desdobramento,05/01/2015,07/01/2015,1,5,ri,AGE,nao")
    with pytest.raises(ValueError, match="pregão seguinte"):
        fatores(precos, proventos_de(tmp_path, PROVENTO_ANTIGO), capital)


@pytest.mark.rf("RF02")
def test_serie_com_mais_de_um_ativo_ou_fora_de_ordem_para(tmp_path):
    lren = serie(("2015-01-05", 10.0, 10.0), ("2015-01-06", 10.0, 10.0))
    outro = serie(("2015-01-05", 20.0, 20.0), ("2015-01-06", 20.0, 20.0), ativo="TOTS3")
    proventos, capital = proventos_de(tmp_path, PROVENTO_ANTIGO), capital_de(tmp_path)
    vazia = fatores(lren, proventos, capital)
    for errada, motivo in [(pd.concat([lren, outro]), "um só ativo"), (lren.iloc[::-1], "crescentes")]:
        with pytest.raises(ValueError, match=motivo):
            fatores(errada, proventos, capital)
        with pytest.raises(ValueError, match=motivo):
            ajustar(errada, vazia)


@pytest.mark.rf("RF02", "RF03")
def test_arquivo_de_capital_sem_fonte_ou_com_tipo_estranho_para(tmp_path):
    with pytest.raises(ValueError, match="tipo"):
        capital_de(tmp_path, "LREN3,cisao,05/01/2015,06/01/2015,1,1,ri,AGE,nao")
    with pytest.raises(ValueError, match="fonte"):
        capital_de(tmp_path, "LREN3,bonificacao,05/01/2015,06/01/2015,10,11,,AGE,nao")
    with pytest.raises(ValueError, match="colunas"):
        ler_capital(arquivo(tmp_path, "e.csv", "ativo,tipo,data_com", "LREN3,bonificacao,05/01/2015"), "LREN3")


@pytest.mark.rf("RF02", "RF03")
@pytest.mark.parametrize(
    ("linhas", "motivo"),
    [
        (
            [
                "LREN3,desdobramento,05/01/2015,06/01/2015,1,5,ri,AGE,nao",
                "LREN3,desdobramento,05/01/2015,06/01/2015,1,5,ri,AGE,nao",
            ],
            "repetido",
        ),
        (["LREN3,desdobramento,05/01/2015,06/01/2015,5,1,ri,AGE,nao"], "direção"),
        (["LREN3,bonificacao,05/01/2015,06/01/2015,11,10,ri,AGE,nao"], "direção"),
        (["LREN3,grupamento,05/01/2015,06/01/2015,1,10,ri,AGE,nao"], "direção"),
        (["LREN3,desdobramento,05/01/2015,06/01/2015,1,0,ri,AGE,nao"], "positivas"),
        (["LREN3,desdobramento,05/01/2015,06/01/2015,0,5,ri,AGE,nao"], "positivas"),
        (["LREN3 ,desdobramento,05/01/2015,06/01/2015,1,5,ri,AGE,nao"], "espaço"),
        (["LREN3,desdobramento ,05/01/2015,06/01/2015,1,5,ri,AGE,nao"], "espaço"),
        (["LREN3,desdobramento,05/01/2015,06/01/2015,1,5,ri,,nao"], "documento"),
        (["LREN3,desdobramento,05/01/2015,06/01/2015,1,5,ri,AGE,a conferir"], "conferido"),
    ],
)
def test_linha_de_capital_que_corromperia_o_ajuste_para(tmp_path, linhas, motivo):
    # A conferência vale para o arquivo inteiro, não só para as linhas do ativo pedido.
    with pytest.raises(ValueError, match=motivo):
        capital_de(tmp_path, *linhas, ativo="TOTS3")


@pytest.mark.rf("RF03")
def test_pendentes_lista_os_eventos_nao_conferidos(tmp_path):
    capital = capital_de(
        tmp_path,
        "LREN3,desdobramento,05/01/2015,06/01/2015,1,5,ri,AGE,nao",
        "LREN3,bonificacao,07/01/2015,08/01/2015,10,11,ri,AGE,sim",
    )
    assert pendentes(capital)["data_com"].tolist() == [pd.Timestamp("2015-01-05")]
