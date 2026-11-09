"""Pacote 14 sobre a etapa A registrada da Fase 2 (previsões reais; lento).

- Episódios: na regra de 200, os dias de baixa do teste dão 834 datas em 54 sequências, quatro com 60 ou mais e a maior
  com 154: os números do R-1 (`test_regressao.py`, contas de 28/09 sobre o BOVA11 bruto; o BOVA11 não tem evento), agora
  contados nas datas de teste das previsões; 17 têm 10 datas ou mais e 11 têm 20 ou mais (crítica do pacote 14, A7).
- RF25: a função de d das regras alternativas, aplicada à coluna da regra principal, dá o d da tabela da medida
  registrada, bit a bit; nas regras de 100 e 250, todo tipo de dia tem as duas classes (nenhum d indefinido).
- RF26: os blocos de 20 rodam nas previsões reais com B = 1.000, sem descarte, na ordem dos modelos da tabela.
Não confere os valores do RF25 nem do RF26: esses saem só do comando registrado.
"""

import math

import pandas as pd
import pytest

import avaliacao.__main__ as comando
from avaliacao import desfecho, manifesto, sensibilidade
from avaliacao.medida import contagens_por_semente

ORIGEM = manifesto.RAIZ / "saidas" / "fase2-20261108T120438-084def3"  # etapa A registrada (execucoes.tsv)
REGISTRADA = manifesto.RAIZ / "saidas" / "fase3-medida-20261109T165909-0dbfd8d"  # Fase 3 registrada, B = 100.000


@pytest.fixture(scope="module")
def teste():
    if not (ORIGEM / "previsoes-teste.csv").is_file() or not (REGISTRADA / "intervalos.csv").is_file():
        pytest.skip("execuções registradas ausentes em saidas/ (fora do git)")
    comando.conferir_origem_da_etapa_b(ORIGEM)  # a pasta é a da linha da etapa A em execucoes.tsv, intacta
    return comando._previsoes_lidas(ORIGEM / "previsoes-teste.csv")


@pytest.mark.rf("RF26")
def test_episodios_de_baixa_repetem_os_numeros_do_r1(teste, valores):
    tabela = sensibilidade.episodios(teste, f"estado_{valores['estado']['media_pregoes']}", valores).set_index("estado")
    assert tabela.loc["baixa"].tolist() == [54, 834, 154, 17, 11, 4]  # episódios, datas, maior, >= 10, >= 20, >= 60
    assert tabela.loc["alta", "datas"] + tabela.loc["baixa", "datas"] == teste["data"].nunique()
    assert abs(tabela.loc["alta", "episodios"] - tabela.loc["baixa", "episodios"]) <= 1  # os tipos se alternam


@pytest.mark.rf("RF25")
def test_d_da_regra_principal_pela_funcao_do_rf25_e_o_da_tabela_registrada(teste, valores):
    registrada = pd.read_csv(REGISTRADA / "tabela-medida.csv", float_precision="round_trip").set_index("modelo")
    for modelo in registrada.index:
        d, motivo = sensibilidade.d_da_regra(teste[teste["modelo"] == modelo], "estado_200")
        assert motivo == "" and d == registrada.loc[modelo, "d"], modelo


@pytest.mark.rf("RF25")
def test_regras_alternativas_nas_previsoes_reais_sem_d_indefinido(teste, valores):
    tabela = sensibilidade.regras_alternativas(teste, valores)
    d = tabela[tabela["medida"].str.startswith("d_media_")]
    assert len(d) == 8 and not any(math.isnan(float(x)) for x in d["valor"])
    mudam = tabela[tabela["medida"].str.startswith("datas_que_mudam")]
    assert all(0 < int(x) < teste["data"].nunique() for x in mudam["valor"])


@pytest.mark.rf("RF26", "RF20")
def test_blocos_de_20_rodam_nas_previsoes_reais_sem_descarte(teste, valores):
    contagens = contagens_por_semente(teste, "estado_200")
    principal = pd.read_csv(REGISTRADA / "intervalos.csv", float_precision="round_trip")
    modelos = list(dict.fromkeys(principal["modelo"]))
    sem_classe = {m: desfecho.sem_classe_no_teste(teste[teste["modelo"] == m], "estado_200") for m in modelos}
    tabela, comparacao = sensibilidade.blocos_de_sensibilidade(contagens, principal, sem_classe, valores, B=1_000)
    assert (tabela["blocos"] == valores["intervalo"]["blocos_sensibilidade"]).all() and (
        tabela["validas"] == 1_000
    ).all()
    assert list(comparacao["modelo"]) == modelos and (comparacao["taxa_descarte"] == 0).all()
    assert (tabela["inferior"] <= tabela["superior"]).all()
