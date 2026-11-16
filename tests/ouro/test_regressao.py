"""Regressão do grupo 1 (R-1, R-2, R-3, R-7, R-8, R-9): números do texto contra as saídas gravadas de 28/09 e 02/10.

O painel vem do leitor do produto (`dados.py`) e o estado do dia vem de `estado.py` (pacote 3). O oráculo é a função
`estados` da cópia fixada do script de 28/09; um teste compara as duas data a data. O BOVA11 não tem evento no período
(saída de 28/09, linha 3), então a série bruta basta. Divergência aqui é erro de código ou do texto, explicada antes da
Fase 2.
"""

import contextlib
import io

import pandas as pd
import pytest
from conftest import ler_original

from avaliacao import manifesto
from avaliacao.atributos import calcular
from avaliacao.dados import conferir
from avaliacao.estado import ALTA, estado_do_dia


@pytest.fixture(scope="module")
def referencia(painel_bruto, valores):
    return painel_bruto[painel_bruto["ativo"] == valores["ativos"]["referencia_estado"]]


@pytest.fixture(scope="module")
def estado(referencia, valores):
    """Estado do produto no formato do oráculo: {"aaaammdd": True se alta}, só nos dias com média completa."""
    serie = estado_do_dia(referencia, valores["estado"]["media_pregoes"]).dropna()
    return dict(zip(serie.index.strftime("%Y%m%d"), serie == ALTA, strict=True))


def _dias(estado, inicio, fim):
    """Estados (True = alta) das datas entre `inicio` e `fim`, em ordem."""
    return [estado[d] for d in sorted(estado) if inicio <= d <= fim]


def _sequencias_de_baixa(alta):
    sequencias, atual = [], 0
    for dia in alta:
        if dia:
            if atual:
                sequencias.append(atual)
            atual = 0
        else:
            atual += 1
    return sequencias + ([atual] if atual else [])


@pytest.mark.rf("RF28")
def test_dados_conferem_com_o_manifesto(valores, dados_conferidos):
    manifesto.conferir_dados(valores)  # a fixture já conferiu; aqui a conferência fica nomeada na matriz


@pytest.mark.rf("RF01")
def test_r7_seis_ativos_desde_2010_e_abev3_desde_novembro_de_2013(painel_bruto):
    # Saída de 28/09, linhas 2-8: primeiro e último pregão e contagem por ativo; texto M:19.
    resumo = painel_bruto.groupby("ativo")["data"].agg(["min", "max", "count"])
    for ativo in ["BOVA11", "EQTL3", "ITSA4", "LREN3", "PETR4", "TOTS3"]:
        assert resumo.loc[ativo, "min"] == pd.Timestamp("2010-01-04"), ativo
        assert resumo.loc[ativo, "count"] == 3967, ativo
    assert resumo.loc["ABEV3", "min"] == pd.Timestamp("2013-11-11")
    assert resumo.loc["ABEV3", "count"] == 3009
    assert (resumo["max"] == pd.Timestamp("2025-12-30")).all()


@pytest.mark.rf("RF01")
def test_t0_passa_nos_arquivos_reais_sem_ausencias(painel_bruto):
    # Chave única, datas crescentes e preço positivo; desde a primeira data de cada ativo, nenhum pregão faltando.
    assert conferir(painel_bruto) == dict.fromkeys(sorted(painel_bruto["ativo"].unique()), 0)


@pytest.mark.rf("RF01")
def test_datas_unicas_por_ativo_no_leitor_do_produto(painel_bruto):
    for ativo, datas in painel_bruto.groupby("ativo")["data"]:
        assert datas.is_unique, ativo


@pytest.mark.rf("RF08")
def test_estado_do_produto_igual_ao_do_oraculo_data_a_data(referencia, valores, estado, original_28_09):
    assert original_28_09.JANELA_MEDIA == valores["estado"]["media_pregoes"]
    datas = referencia["data"].dt.strftime("%Y%m%d").tolist()
    oraculo = original_28_09.estados(datas, referencia["fechamento"].tolist())
    assert len(estado) == len(oraculo) == len(datas) - valores["estado"]["media_pregoes"] + 1
    assert estado == oraculo


@pytest.mark.rf("RF08")
def test_r1_regime_de_2015_a_2025(estado):
    # Saída de 28/09, linhas 10-11; texto M:87-89.
    alta = _dias(estado, "20150101", "20251231")
    sequencias = _sequencias_de_baixa(alta)
    assert len(alta) == 2729
    assert alta.count(False) == 834
    assert round(100 * alta.count(False) / len(alta), 1) == 30.6
    assert len(sequencias) == 54
    assert sum(s >= 60 for s in sequencias) == 4
    assert max(sequencias) == 154


@pytest.mark.rf("RF08")
def test_r2_regime_com_o_teste_comecando_em_2017(estado):
    # Saída de 28/09, linha 62; texto D:122.
    alta = _dias(estado, "20170101", "20251231")
    assert len(alta) == 2234
    assert alta.count(False) == 608


@pytest.mark.rf("RF08")
def test_r3_teste_de_araujo_todo_em_alta(estado):
    # Saída de 02/10 (regime_teste_r017), linhas 1-2; texto I:79-80.
    alta = _dias(estado, "20181002", "20191231")
    assert len(alta) == 306
    assert all(alta)
    semestre = _dias(estado, "20180701", "20181231")
    assert len(semestre) == 122
    assert round(100 * semestre.count(False) / len(semestre), 1) == 44.3


@pytest.mark.rf("RF08")
def test_r8_semestres_pela_copia_de_28_09_sobre_o_estado_do_produto(estado, original_28_09):
    # Crítica do resto do pacote 6, B6: a conta é a da cópia fixada (`conta_regime`), rodada sobre o estado do produto,
    # e a saída é comparada texto a texto com a de 28/09, linhas 9 a 83: as três janelas (2015, 2016 e 2017), com
    # totais, sequências, semestres com maioria de baixa e a fração de baixa e as trocas de cada semestre.
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        for inicio in ["20150101", "20160101", "20170101"]:
            original_28_09.conta_regime(estado, inicio, "20251231")
    # Desde o pacote 16 (crítica, A3), a cópia guarda só as linhas 9 a 83 da saída de 28/09 (ORIGEM.md).
    assert buffer.getvalue().splitlines() == ler_original("conta_regime_e_alvo.saida.txt").splitlines()


@pytest.mark.rf("RF08")
def test_r8_lista_do_texto_e_a_da_janela_de_2017(estado, original_28_09):
    # Texto M:88-92 ("depois de 2017 ... entre 2020 e 2023"); saída de 28/09, linha 64. Começando de 2016 a 2019 a lista
    # é a mesma (os semestres desses anos têm no máximo 44,3% de baixa); a de 2015 tem mais dois.
    def lista(inicio):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            original_28_09.conta_regime(estado, inicio, "20251231")
        (linha,) = [x for x in buffer.getvalue().splitlines() if "maioria baixa" in x]
        return linha.split("maioria baixa: ")[1]

    assert lista("20170101") == "4 ['2020H1', '2021H2', '2022H1', '2023H1']"
    assert lista("20150101") == "6 ['2015H1', '2015H2', '2020H1', '2021H2', '2022H1', '2023H1']"


@pytest.mark.rf("RF07", "RF10")
def test_r9_abev3_tem_menos_pregoes_em_2013_que_o_aquecimento(painel_bruto, valores):
    # Texto D:61 e D:129-130 (crítica M-7): a contagem não existia; este teste a publica ao lado do aquecimento.
    # 32 pregões de 11/11 a 30/12/2013 contra 34 de aquecimento: a ABEV3 não tem atributo algum em 2013, e a validação
    # de 2013 fica sem ela por consequência da contagem, não por regra.
    abev3 = painel_bruto[painel_bruto["ativo"] == "ABEV3"].reset_index(drop=True)
    em_2013 = abev3["data"].dt.year == 2013
    aquecimento = valores["atributos"]["aquecimento_pregoes"]
    assert int(em_2013.sum()) == 32
    assert aquecimento == 34
    marcados = calcular(abev3, valores["atributos"])["aquecimento"]
    assert marcados[em_2013].all()
    assert abev3.loc[~marcados, "data"].iloc[0] == pd.Timestamp("2014-01-06")
