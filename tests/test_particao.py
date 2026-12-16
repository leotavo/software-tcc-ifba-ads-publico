"""T1 e T2: a partição no tempo não deixa rótulo do treino alcançar o teste.

T1: o maior fim de rótulo do treino vem antes do início do teste, em cada janela e em cada validação.
T2: os cinco pregões de cada ativo antes do teste não estão no treino. T2 conta pregões; a purga usa datas.
As duas regras chegam ao mesmo conjunto por caminhos diferentes, e uma confere a outra.
"""

import pandas as pd
import pytest

from avaliacao.alvo import fim_do_rotulo
from avaliacao.particao import (
    conferir_sem_vazamento,
    janelas_de_teste,
    origens_de_validacao,
    particionar,
)

TESTE_INICIO = pd.Timestamp("2015-01-01")


@pytest.fixture(scope="module")
def painel():
    """Dois ativos em dias úteis de 2012 a 2016; EQTL3 sem os últimos três pregões de cada semestre."""
    datas = pd.bdate_range("2012-01-02", "2016-12-30")
    lren = pd.DataFrame({"ativo": "LREN3", "data": datas})
    semestre = pd.Series(datas.year * 2 + (datas.month > 6), index=datas)
    lacunas = semestre.groupby(semestre).cumcount(ascending=False) < 3
    eqtl = pd.DataFrame({"ativo": "EQTL3", "data": datas[~lacunas.to_numpy()]})
    tabela = pd.concat([lren, eqtl], ignore_index=True)
    tabela["fim_rotulo"] = fim_do_rotulo(tabela, horizonte=5)
    return tabela


def _cortes(painel):
    cortes = [(i, f, None) for i, f in janelas_de_teste(2015, 2016, meses=6)]
    cortes += [(i, f, TESTE_INICIO) for i, f in origens_de_validacao([2013, 2014])]
    return cortes


@pytest.mark.rf("RF09")
def test_janelas_semestrais_cobrem_o_periodo_sem_sobra():
    janelas = janelas_de_teste(2015, 2025, meses=6)
    assert len(janelas) == 22
    assert janelas[0] == (pd.Timestamp("2015-01-01"), pd.Timestamp("2015-06-30"))
    assert janelas[-1] == (pd.Timestamp("2025-07-01"), pd.Timestamp("2025-12-31"))
    for (_, fim), (inicio, _) in zip(janelas, janelas[1:], strict=False):
        assert inicio == fim + pd.Timedelta(days=1)


@pytest.mark.rf("RF06", "RF09")
def test_fim_do_rotulo_e_o_quinto_fechamento_do_proprio_ativo(painel):
    eqtl = painel[painel["ativo"] == "EQTL3"].reset_index(drop=True)
    assert eqtl.loc[0, "fim_rotulo"] == eqtl.loc[5, "data"]
    assert eqtl["fim_rotulo"].tail(5).isna().all()  # sem cinco fechamentos: sem rótulo


@pytest.mark.rf("RF09")
def test_t1_maior_fim_de_rotulo_do_treino_antes_do_teste(painel):
    for inicio, fim, limite in _cortes(painel):
        treino, teste = particionar(painel, inicio, fim, limite_rotulo=limite)
        assert painel.loc[treino, "fim_rotulo"].max() < inicio
        assert painel.loc[treino, "data"].max() < inicio
        assert painel.loc[teste, "data"].between(inicio, fim).all()


@pytest.mark.rf("RF09")
def test_t1_validacao_nao_le_rotulo_de_2015(painel):
    for inicio, fim in origens_de_validacao([2013, 2014]):
        treino, teste = particionar(painel, inicio, fim, limite_rotulo=TESTE_INICIO)
        assert painel.loc[treino, "fim_rotulo"].max() < TESTE_INICIO
        assert painel.loc[teste, "fim_rotulo"].max() < TESTE_INICIO


@pytest.mark.rf("RF09")
def test_t2_cinco_pregoes_antes_do_teste_fora_do_treino(painel):
    for inicio, fim, limite in _cortes(painel):
        treino, _ = particionar(painel, inicio, fim, limite_rotulo=limite)
        no_treino = set(treino)
        for _, serie in painel[painel["data"] < inicio].groupby("ativo"):
            ultimos = serie.index[-5:]
            sexto = serie.index[-6]
            assert no_treino.isdisjoint(ultimos)
            assert sexto in no_treino  # a purga não tira mais do que precisa


@pytest.mark.rf("RF09", "RF12")
def test_treino_vazio_para_a_execucao(painel):
    with pytest.raises(ValueError, match="treino vazio"):
        particionar(painel, painel["data"].min(), pd.Timestamp("2012-06-30"), limite_rotulo=None)


@pytest.mark.rf("RF09", "RNF2")
def test_treino_contaminado_para_a_execucao(painel):
    inicio = pd.Timestamp("2016-01-01")
    contaminado = painel.index[painel["data"] < inicio]  # sem purga
    with pytest.raises(RuntimeError, match="vazamento"):
        conferir_sem_vazamento(painel, contaminado, inicio)


@pytest.mark.rf("RF10")
def test_pacote_7_chamada_sem_limite_de_rotulo_e_erro(painel):
    # Plano §12: o limite é obrigatório e nomeado; esquecê-lo numa validação não pode virar "sem limite".
    inicio, fim = origens_de_validacao([2014])[0]
    with pytest.raises(TypeError, match="limite_rotulo"):
        particionar(painel, inicio, fim)
    with pytest.raises(TypeError):
        particionar(painel, inicio, fim, TESTE_INICIO)  # posicional também é erro


@pytest.mark.rf("RF09", "RNF2")
def test_g12_borda_da_guarda_fim_de_rotulo_no_dia_do_inicio_para():
    # Pacote 16 (G12, decisão do autor de 13/11/2026): a guarda redundante de `particao.py` compara com `>=`. Um rótulo
    # do treino que termina no próprio dia em que a avaliação começa já vaza e para; um dia antes, não.
    inicio = pd.Timestamp("2016-01-04")
    painel = pd.DataFrame(
        {
            "data": pd.to_datetime(["2015-12-28", "2015-12-29", "2015-12-30"]),
            "fim_rotulo": pd.to_datetime(["2015-12-31", "2016-01-01", "2016-01-03"]),
        }
    )
    conferir_sem_vazamento(painel, painel.index, inicio)  # o maior fim de rótulo é a véspera do início
    no_dia = painel.assign(fim_rotulo=painel["fim_rotulo"].where(painel.index != 2, inicio))
    with pytest.raises(RuntimeError, match="vazamento"):
        conferir_sem_vazamento(no_dia, no_dia.index, inicio)
    sem_fim = painel.assign(fim_rotulo=pd.NaT)
    conferir_sem_vazamento(sem_fim, sem_fim.index, inicio)  # dia sem fim de rótulo não vaza (a purga já o tira)
