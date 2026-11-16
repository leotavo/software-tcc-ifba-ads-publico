"""Painel conjunto dos sete ativos e validações de 2013 e 2014 (pacote 7), sem preço de 2015 em diante.

Aquecimento contado na série de cada ativo; a ABEV3 fica fora da validação de 2013 e do treino da de 2014 por
consequência da contagem de pregões (R-9: 32 pregões em 2013 contra 34 de aquecimento), sem regra própria no código.
"""

import numpy as np
import pandas as pd
import pytest

from avaliacao.execucao import (
    colunas_estado,
    ensaio_validacao,
    montar_painel,
    prever_corte,
    referencias_do_ajuste,
    validacoes,
)
from avaliacao.modelos import linhas_elegiveis
from avaliacao.particao import origens_de_validacao, particionar


@pytest.fixture(scope="module", autouse=True)
def bruto_da_sessao(painel_bruto):
    """Serve o painel bruto da sessão no lugar de `ler_zips` (crítica do pacote 7, A2; painel 89, alternativa A).

    O painel bruto sai do mesmo `ler_zips`, com os sete códigos; cada `montar_painel` filtra os seus. Assim o arquivo
    não relê os 16 ZIPs a cada montagem (~45 s cada). `conferir_dados` segue real (0,5 s): o SHA-256 dos arquivos
    continua conferido em cada montagem. A leitura real dos ZIPs fica provada pelo `painel_bruto` e pelo ouro da LREN3.
    """
    from avaliacao import execucao

    with pytest.MonkeyPatch.context() as troca:
        troca.setattr(
            execucao, "ler_zips", lambda arquivos, codigos, *_: painel_bruto[painel_bruto["ativo"].isin(codigos)]
        )
        yield


@pytest.fixture(scope="module")
def teste_inicio(valores):
    return pd.Timestamp(f"{valores['periodos']['teste_inicio']}-01-01")


@pytest.fixture(scope="module")
def painel(valores, dados_conferidos, teste_inicio):
    return montar_painel(valores, ate=teste_inicio, ativos=valores["ativos"]["codigos"])


@pytest.fixture(scope="module")
def ensaio(valores, painel):
    return validacoes(painel, valores)


@pytest.fixture(scope="module")
def previsoes(ensaio):
    return ensaio[0]


@pytest.mark.rf("RF10", "RF12")
def test_sete_ativos_na_ordem_do_manifesto_e_nada_de_2015(valores, painel, teste_inicio):
    assert list(painel["ativo"].unique()) == valores["ativos"]["codigos"]
    assert painel["data"].max() < teste_inicio
    assert painel.groupby("ativo")["data"].min().to_dict() == {
        **{a: pd.Timestamp("2010-01-04") for a in valores["ativos"]["codigos"] if a != "ABEV3"},
        "ABEV3": pd.Timestamp("2013-11-11"),
    }


@pytest.mark.rf("RF12")
def test_aquecimento_contado_na_serie_de_cada_ativo(valores, painel):
    n = valores["atributos"]["aquecimento_pregoes"]
    for ativo, serie in painel.groupby("ativo", sort=False):
        assert serie["aquecimento"].sum() == n, ativo
        assert serie["aquecimento"].iloc[:n].all() and not serie["aquecimento"].iloc[n:].any(), ativo
    abev3 = painel[painel["ativo"] == "ABEV3"]
    assert abev3.loc[abev3["data"].dt.year == 2013, "aquecimento"].all()  # R-9: 32 pregões, todos de aquecimento
    assert abev3.loc[~abev3["aquecimento"], "data"].iloc[0] == pd.Timestamp("2014-01-06")


@pytest.mark.rf("RF02", "RF07")
def test_cada_ativo_do_painel_conjunto_e_igual_ao_painel_dele_sozinho(valores, painel, teste_inicio):
    # Empilhar não mistura séries: rótulo, fim do rótulo, atributos e estado de cada ativo são os do painel só dele.
    for ativo in ["LREN3", "ABEV3", "BOVA11"]:
        sozinho = montar_painel(valores, ate=teste_inicio, ativos=[ativo])
        junto = painel[painel["ativo"] == ativo].reset_index(drop=True)
        pd.testing.assert_frame_equal(junto, sozinho, check_exact=True)


@pytest.mark.rf("RF02", "RF08")
def test_bova11_entra_bruto(painel_bruto, painel, teste_inicio):
    bruto = painel_bruto[(painel_bruto["ativo"] == "BOVA11") & (painel_bruto["data"] < teste_inicio)]
    junto = painel[painel["ativo"] == "BOVA11"]
    np.testing.assert_array_equal(junto["fechamento"].to_numpy(), bruto["fechamento"].to_numpy())
    np.testing.assert_array_equal(junto["abertura"].to_numpy(), bruto["abertura"].to_numpy())


@pytest.mark.rf("RF10", "RF11", "RF12")
def test_tres_tentativas_nas_duas_validacoes_com_os_mesmos_dias(valores, previsoes, teste_inicio):
    assert sorted(previsoes["C"].unique()) == valores["grade"]["logistica"]["C"]
    assert sorted(previsoes["janela"].unique()) == ["V2013", "V2014"]
    assert previsoes["fim_rotulo"].max() < teste_inicio.strftime("%Y-%m-%d")
    assert previsoes[colunas_estado(valores)].notna().all().all()
    dias = previsoes.groupby("C")[["janela", "data", "ativo"]].apply(lambda t: tuple(map(tuple, t.to_numpy())))
    assert dias.nunique() == 1


@pytest.mark.rf("RF10")
def test_abev3_fora_de_2013_e_prevista_em_2014(previsoes):
    por_janela = previsoes.groupby("janela")["ativo"].unique().apply(sorted).to_dict()
    assert "ABEV3" not in por_janela["V2013"]
    assert len(por_janela["V2013"]) == 6
    assert len(por_janela["V2014"]) == 7
    abev3 = previsoes[(previsoes["ativo"] == "ABEV3") & (previsoes["janela"] == "V2014")]
    assert abev3["data"].min() == "2014-01-06"


@pytest.mark.rf("RF10", "RF12")
def test_abev3_fora_do_treino_da_validacao_de_2014(valores, painel, teste_inicio):
    # O texto (3.1): "na de 2014, ela é prevista por um modelo treinado só com os outros seis ativos".
    inicio, fim = origens_de_validacao([2014])[0]
    treino, _ = particionar(painel, inicio, fim, limite_rotulo=teste_inicio)
    no_fit = painel.loc[treino][linhas_elegiveis(painel.loc[treino]).to_numpy()]
    assert set(no_fit["ativo"]) == set(valores["ativos"]["codigos"]) - {"ABEV3"}


@pytest.mark.rf("RF10", "RF12")
def test_a3_contagem_por_ativo_prova_a_frase_da_abev3(valores, ensaio):
    contagem = ensaio[2].set_index(["janela", "C", "ativo"])
    for C in valores["grade"]["logistica"]["C"]:
        assert contagem.loc[("V2013", C, "ABEV3"), "avaliadas"] == 0
        assert contagem.loc[("V2013", C, "ABEV3"), "aquecimento_avaliacao"] == 32
        assert contagem.loc[("V2014", C, "ABEV3"), "fit"] == 0
        assert contagem.loc[("V2014", C, "ABEV3"), "avaliadas"] > 0
    por_janela = ensaio[2].groupby(["janela", "C"])[["avaliadas"]].sum()["avaliadas"]
    assert (por_janela == ensaio[0].groupby(["janela", "C"]).size()).all()


@pytest.mark.rf("RF12", "RF29")
def test_linhas_de_aquecimento_fora_por_validacao(ensaio):
    # 6 ativos x 34 no treino das duas. Os 32 pregões da ABEV3 em 2013 caem na avaliação da V2013; no treino da V2014
    # entram 27, porque os 5 últimos têm fim de rótulo em 2014 e saem pela purga. Os 2 restantes (02 e 03/01/2014),
    # na avaliação da V2014.
    assert ensaio[1] == {"V2013": {"treino": 204, "avaliacao": 32}, "V2014": {"treino": 231, "avaliacao": 2}}


@pytest.mark.rf("RNF1", "RF10")
def test_ensaio_conjunto_pelo_orquestrador_e_igual_e_reproduz(valores, previsoes):
    outro = ensaio_validacao(valores, ativos=valores["ativos"]["codigos"])[0]
    pd.testing.assert_frame_equal(outro, previsoes, check_exact=True)


@pytest.mark.rf("RF10", "RF12")
def test_t8_preco_de_2015_em_diante_nao_muda_as_validacoes_conjuntas(valores, previsoes):
    completo = montar_painel(valores, ativos=valores["ativos"]["codigos"])
    referencias = referencias_do_ajuste(valores)
    partes = [
        prever_corte(completo, corte, f"V{corte[0].year}", C, valores, referencias)[0]
        for C in valores["grade"]["logistica"]["C"]
        for corte in origens_de_validacao(valores["periodos"]["validacao"])
    ]
    outro = pd.concat(partes, ignore_index=True)
    sem_escore = [coluna for coluna in previsoes.columns if coluna != "escore"]
    pd.testing.assert_frame_equal(outro[sem_escore], previsoes[sem_escore])
    # Pacote 16 (V2): o arredondamento a 12 algarismos leva o ruído de 1e-16 do ajuste (painel cortado x inteiro) a um
    # salto de até 1e-12 nos atributos perto da metade da 12ª casa; no escore da logística, até 6,7e-12 (14/11/2026,
    # 1.028 de 9.561 linhas; nenhuma previsão muda). A tolerância 1e-10 é consequência permanente da V2 (O1, painel 94).
    np.testing.assert_allclose(outro["escore"], previsoes["escore"], rtol=0, atol=1e-10)
