"""Pacote 12 sobre a etapa A registrada da Fase 2 (previsões reais; lento).

Nas previsões reais: cada ano de 2015 a 2025 tem datas de teste, e a série colada de cada retirada tem pelo menos um
bloco em cada segmento; nenhuma retirada deixa um tipo de dia sem uma das classes (RF37: a lista de ignoradas é vazia);
e o sorteio refeito para a série colada reproduz, número a número, os 12 intervalos da execução registrada da Fase 3.
Não confere categorias nem desfechos das retiradas: esses saem só do comando registrado.
"""

import pandas as pd
import pytest

import avaliacao.__main__ as comando
from avaliacao import intervalo, manifesto
from avaliacao.medida import contagens_por_semente

ORIGEM = manifesto.RAIZ / "saidas" / "fase2-20261108T120438-084def3"  # etapa A registrada (execucoes.tsv)
REGISTRADA = manifesto.RAIZ / "saidas" / "fase3-medida-20261109T012519-fd0e9a5"  # Fase 3 registrada, B = 100.000


@pytest.fixture(scope="module")
def contagens():
    if not (ORIGEM / "previsoes-teste.csv").is_file() or not (REGISTRADA / "intervalos.csv").is_file():
        pytest.skip("execuções registradas ausentes em saidas/ (fora do git)")
    comando.conferir_origem_da_etapa_b(ORIGEM)  # a pasta é a da linha da etapa A em execucoes.tsv, intacta
    teste = comando._previsoes_lidas(ORIGEM / "previsoes-teste.csv")
    return contagens_por_semente(teste, "estado_200")


def _anos(contagens):
    return contagens["data"].str[:4].astype(int)


@pytest.mark.rf("RF21", "RF38")
def test_cada_ano_tem_datas_e_cada_segmento_da_serie_colada_tem_um_bloco(contagens, valores):
    datas = pd.Series(sorted(contagens["data"].unique()))
    anos = datas.str[:4].astype(int)
    assert sorted(anos.unique()) == intervalo.anos_das_retiradas(valores)
    blocos = valores["intervalo"]["blocos"]
    for ano in intervalo.anos_das_retiradas(valores):
        segmentos = [int(t) for t in ((anos < ano).sum(), (anos > ano).sum()) if t > 0]
        assert len(intervalo.inicios_validos(segmentos, blocos)) == sum(segmentos) - len(segmentos) * (blocos - 1)


@pytest.mark.rf("RF37")
def test_nenhuma_retirada_deixa_um_tipo_de_dia_sem_uma_das_classes(contagens, valores):
    anos = _anos(contagens)
    for ano in intervalo.anos_das_retiradas(valores):
        fica = contagens[anos != ano]
        for modelo, parte in fica.groupby("modelo"):
            assert intervalo._sem_classe(parte) == "", (ano, modelo)


@pytest.mark.rf("RF19", "RF35", "RNF1")
def test_sorteio_da_serie_colada_reproduz_os_12_intervalos_registrados(contagens, valores):
    tabela, _ = intervalo.intervalos(contagens, valores)  # um segmento só: o mesmo sorteio do pacote 10
    registrada = pd.read_csv(REGISTRADA / "intervalos.csv", float_precision="round_trip")  # sem perder o último bit
    chave = ["modelo", "medida"]
    junto = tabela.merge(registrada, on=chave, suffixes=("", "_registrada"), validate="one_to_one")
    assert len(junto) == 12
    for coluna in ("estimativa", "inferior", "superior", "validas"):
        assert (junto[coluna] == junto[f"{coluna}_registrada"]).all(), coluna


@pytest.mark.rf("RF21", "RF37")
def test_retiradas_rodam_nas_previsoes_reais_sem_ignoradas(contagens, valores):
    tabela = intervalo.retiradas(contagens, valores, B=1_000)
    assert len(tabela) == 44 and (tabela["situacao"] == intervalo.VALIDA).all()
    assert set(tabela.loc[tabela["ano_retirado"].isin([2015, 2025]), "segmentos"].str.count(r"\+")) == {0}
    assert set(tabela.loc[~tabela["ano_retirado"].isin([2015, 2025]), "segmentos"].str.count(r"\+")) == {1}
    assert tabela["inferior_d"].notna().all() and (tabela["inferior_d"] <= tabela["superior_d"]).all()
