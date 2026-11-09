"""Pacote 10: intervalo por blocos de datas (RF19, RF20, RF35, RF38, RF42), média das sementes nas réplicas (RF14) e o
comando `--fase 3 --medida`.

T10: reprodução (mesmo manifesto, mesmos números; independe do tamanho do lote) e descarte contado. T10b: invariantes
dos blocos num painel de 30 datas x 7 ativos, contra uma recontagem por força bruta nas linhas das datas sorteadas.
T10c: média das AB por semente ≠ razão das somas num caso plantado de linhas diferentes; igualdade nas réplicas do
fluxo, com as mesmas linhas.
"""

import copy

import numpy as np
import pandas as pd
import pytest

from avaliacao import intervalo, manifesto
from avaliacao.medida import acuracia_balanceada, contagens_por_semente, medida_do_modelo

VALORES = manifesto.carregar()
ATIVOS = ["ABEV3", "EQTL3", "ITSA4", "TOTS3", "LREN3", "PETR4", "BOVA11"]


def _painel(n_datas=30, sementes=(None,), modelo="logistica", gerador_semente=7, acerto=0.6):
    """n_datas x 7 ativos; um tipo de dia por data (viaja com a data); rótulo e previsão sorteados por semente."""
    gerador = np.random.default_rng(gerador_semente)
    datas = pd.bdate_range("2015-01-02", periods=n_datas).strftime("%Y-%m-%d")
    estado = np.where(np.arange(n_datas) % 5 < 3, "alta", "baixa")  # sequências, como no mercado
    rotulo = gerador.integers(0, 2, size=(n_datas, len(ATIVOS)))
    partes = []
    for semente in sementes:
        certo = gerador.random((n_datas, len(ATIVOS))) < acerto
        previsao = np.where(certo, rotulo, 1 - rotulo)
        partes.append(
            pd.DataFrame(
                {
                    "data": np.repeat(datas, len(ATIVOS)),
                    "janela": "J00",
                    "ativo": np.tile(ATIVOS, n_datas),
                    "modelo": modelo,
                    "valor": 1,
                    "semente": pd.array([semente] * n_datas * len(ATIVOS), dtype="Int64"),
                    "semente_manifesto": pd.array([semente] * n_datas * len(ATIVOS), dtype="Int64"),
                    "rotulo": rotulo.ravel(),
                    "estado_200": np.repeat(estado, len(ATIVOS)),
                    "previsao": previsao.ravel(),
                }
            )
        )
    return pd.concat(partes, ignore_index=True)


def _valores(B=200, **intervalo_):
    valores = copy.deepcopy(VALORES)
    valores["intervalo"].update({"B": B, **intervalo_})
    return valores


def _forca_bruta(previsoes, datas_sorteadas):
    """AB-alta, AB-baixa e d recontadas nas linhas das datas sorteadas (com repetição), média das sementes."""
    linhas = pd.concat([previsoes[previsoes["data"] == data] for data in datas_sorteadas], ignore_index=True)
    valores_ = []
    for _, parte in linhas.groupby(linhas["semente"].fillna(-1)):
        ab = {
            e: acuracia_balanceada(*parte.loc[parte["estado_200"] == e, ["rotulo", "previsao"]].T.values)
            for e in ("alta", "baixa")
        }
        valores_.append([ab["alta"], ab["baixa"], ab["baixa"] - ab["alta"]])
    return np.mean(valores_, axis=0)


@pytest.mark.rf("RF19", "RF38")
def test_t10b_blocos_contiguos_ultimo_truncado_e_inicios_com_nove_datas_depois():
    assert list(intervalo.tamanhos_dos_blocos(30, 10)) == [10, 10, 10]
    assert list(intervalo.tamanhos_dos_blocos(27, 10)) == [10, 10, 7]  # só o último é truncado
    assert list(intervalo.tamanhos_dos_blocos(2729, 10))[-1] == 9
    with pytest.raises(ValueError, match="menos que um bloco"):
        intervalo.tamanhos_dos_blocos(9, 10)
    inicios = intervalo.sortear_inicios(np.random.default_rng(0), 27, 10, 20_000)
    assert inicios.min() == 0 and inicios.max() == 17  # 27 - 10: a data 17 ainda tem nove depois dela (RF38)
    tamanhos = intervalo.tamanhos_dos_blocos(27, 10)
    for linha in inicios[:50]:
        datas = intervalo.datas_da_replica(linha, tamanhos)
        assert len(datas) == 27 and datas.max() < 27
        for bloco, inicio in zip(np.split(datas, np.cumsum(tamanhos)[:-1]), linha, strict=True):
            assert list(bloco) == list(range(inicio, inicio + len(bloco)))  # ordem e contiguidade


@pytest.mark.rf("RF19", "RF14")
@pytest.mark.parametrize("sementes", [(None,), (0, 1, 2)])
def test_t10b_replica_por_somas_igual_a_recontagem_nas_linhas_das_datas_sorteadas(sementes):
    """Cada data sorteada entra com os sete ativos e o seu tipo de dia; nada fora das datas sorteadas entra."""
    modelo = "arvore" if sementes[0] is not None else "logistica"
    previsoes = _painel(sementes=sementes, modelo=modelo)
    contagens = contagens_por_semente(previsoes, "estado_200")
    datas = pd.Index(sorted(previsoes["data"].unique()))
    _, acertos, total = intervalo.matriz_por_data(contagens, datas)
    tamanhos = intervalo.tamanhos_dos_blocos(len(datas), 10)
    inicios = intervalo.sortear_inicios(np.random.default_rng(3), len(datas), 10, 25)
    a, t = intervalo.somas_das_replicas(intervalo.acumulado(acertos, total), acertos.shape[0], inicios, tamanhos)
    por_somas = intervalo.ab_das_execucoes(a, t)
    for b in range(25):
        if np.isnan(por_somas[b]).any():
            continue
        sorteadas = datas[intervalo.datas_da_replica(inicios[b], tamanhos)]
        assert por_somas[b] == pytest.approx(_forca_bruta(previsoes, sorteadas), abs=1e-12)
        assert t[b].sum() == len(sorteadas) * len(ATIVOS) * len(sementes)  # sete ativos por data sorteada


@pytest.mark.rf("RF19", "RF35")
def test_t10_intervalo_e_o_percentil_de_bonferroni_das_replicas_do_gerador_do_manifesto():
    previsoes = _painel()
    contagens = contagens_por_semente(previsoes, "estado_200")
    valores = _valores(B=300)
    tabela, replicas = intervalo.intervalos(contagens, valores)
    datas = pd.Index(sorted(previsoes["data"].unique()))
    gerador = np.random.default_rng(VALORES["intervalo"]["semente"])
    inicios = intervalo.sortear_inicios(gerador, len(datas), 10, 300)
    tamanhos = intervalo.tamanhos_dos_blocos(len(datas), 10)
    brutas = np.array([_forca_bruta(previsoes, datas[intervalo.datas_da_replica(i, tamanhos)]) for i in inicios])
    q = VALORES["intervalo"]["alfa_familiar"] / (2 * VALORES["intervalo"]["m"])
    assert q == pytest.approx(0.05 / 24)
    for i, medida in enumerate(intervalo.MEDIDAS):
        linha = tabela[tabela["medida"] == medida].iloc[0]
        esperado = np.quantile(brutas[:, i], [q, 1 - q], method="linear")
        assert [linha["inferior"], linha["superior"]] == pytest.approx(list(esperado), abs=1e-12)
        assert linha["validas"] == 300 and linha["B"] == 300 and linha["blocos"] == 10
    assert replicas.iloc[0]["descartadas"] == 0
    medida = medida_do_modelo(previsoes, "estado_200")
    assert list(tabela["estimativa"]) == pytest.approx([medida["ab_alta"], medida["ab_baixa"], medida["d"]])


@pytest.mark.rf("RF35", "RNF1")
def test_t10_reproducao_independe_do_lote_e_muda_com_a_semente_do_sorteio():
    contagens = contagens_por_semente(_painel(sementes=(0, 1)), "estado_200").assign(modelo="arvore")
    primeira = intervalo.intervalos(contagens, _valores(B=257))
    segunda = intervalo.intervalos(contagens, _valores(B=257), lote=10)  # 26 lotes, o último de 7
    pd.testing.assert_frame_equal(primeira[0], segunda[0])
    pd.testing.assert_frame_equal(primeira[1], segunda[1])
    outra = intervalo.intervalos(contagens, _valores(B=257, semente=1))
    assert not outra[0]["inferior"].equals(primeira[0]["inferior"])


@pytest.mark.rf("RF20", "RF42")
def test_t10_replica_sem_uma_classe_num_tipo_de_dia_e_descartada_e_contada():
    previsoes = _painel(n_datas=30)
    baixa = previsoes["estado_200"] == "baixa"
    previsoes.loc[baixa, "rotulo"] = 0  # "sobe" nos dias de baixa só numa data
    so_uma = previsoes.loc[baixa, "data"].unique()[0]
    previsoes.loc[baixa & (previsoes["data"] == so_uma) & (previsoes["ativo"] == "LREN3"), "rotulo"] = 1
    contagens = contagens_por_semente(previsoes, "estado_200")
    tabela, replicas = intervalo.intervalos(contagens, _valores(B=400))
    datas = pd.Index(sorted(previsoes["data"].unique()))
    inicios = intervalo.sortear_inicios(np.random.default_rng(VALORES["intervalo"]["semente"]), 30, 10, 400)
    tamanhos = intervalo.tamanhos_dos_blocos(30, 10)
    sem = sum(datas.get_loc(so_uma) not in intervalo.datas_da_replica(i, tamanhos) for i in inicios)
    assert 0 < sem < 400
    assert replicas.iloc[0]["descartadas"] == sem
    assert replicas.iloc[0]["taxa_descarte"] == sem / 400
    assert (tabela["validas"] == 400 - sem).all()
    assert replicas.iloc[0]["menor_baixa_1"] == 0  # RF42: a célula que some
    assert replicas.iloc[0]["menor_alta_0"] > 0


@pytest.mark.rf("RF14")
def test_t10c_media_das_ab_por_semente_nao_e_a_razao_das_somas_com_linhas_diferentes():
    # execução 0: alta 5/10 e 10/10, baixa 5/10 e 5/10; execução 1: alta 2/2 e 9/18, baixa 1/2 e 9/18
    acertos = np.array([[[5, 10, 5, 5], [2, 9, 1, 9]]], dtype=float)
    total = np.array([[[10, 10, 10, 10], [2, 18, 2, 18]]], dtype=float)
    media = intervalo.ab_das_execucoes(acertos, total)[0]
    ab0 = [(0.5 + 1.0) / 2, (0.5 + 0.5) / 2]
    ab1 = [(1.0 + 0.5) / 2, (0.5 + 0.5) / 2]
    assert media == pytest.approx([(ab0[0] + ab1[0]) / 2, (ab0[1] + ab1[1]) / 2, 0.5 - 0.75])
    razao = intervalo._razao_das_somas(acertos, total)[0]
    assert razao[0] == pytest.approx((7 / 12 + 19 / 28) / 2)
    assert abs(media[0] - razao[0]) > 0.05


@pytest.mark.rf("RF14")
def test_t10c_no_fluxo_com_as_mesmas_linhas_a_media_iguala_a_razao_nas_replicas():
    contagens = contagens_por_semente(_painel(sementes=tuple(range(10)), modelo="arvore"), "estado_200")
    _, replicas = intervalo.intervalos(contagens, _valores(B=500))
    assert replicas.iloc[0]["execucoes"] == 10
    assert replicas.iloc[0]["media_menos_razao_max"] <= intervalo.TOLERANCIA_T10C


@pytest.mark.rf("RF19")
def test_um_sorteio_comum_aos_modelos_e_guardas_de_entrada():
    logistica = contagens_por_semente(_painel(gerador_semente=1), "estado_200")
    arvore = contagens_por_semente(_painel(sementes=(0, 1), modelo="arvore", gerador_semente=2), "estado_200")
    juntos, _ = intervalo.intervalos(pd.concat([logistica, arvore]), _valores(B=100))
    so_arvore, _ = intervalo.intervalos(arvore, _valores(B=100))
    pd.testing.assert_frame_equal(
        juntos[juntos["modelo"] == "arvore"].reset_index(drop=True), so_arvore.reset_index(drop=True)
    )
    with pytest.raises(ValueError, match="datas de teste diferentes"):
        intervalo.intervalos(pd.concat([logistica, arvore[arvore["data"] != arvore["data"].min()]]), _valores(B=10))
    with pytest.raises(ValueError, match="um só valor por modelo"):
        intervalo.intervalos(pd.concat([logistica, logistica.assign(valor=2)]), _valores(B=10))
    with pytest.raises(ValueError, match="gerador"):
        intervalo.intervalos(logistica, _valores(B=10, gerador="random.Random"))


@pytest.mark.rf("RF16")
def test_colunas_da_tabela_levam_os_limites_sem_arredondar_e_a_taxa_de_descarte():
    contagens = contagens_por_semente(_painel(), "estado_200")
    tabela, replicas = intervalo.intervalos(contagens, _valores(B=50))
    colunas = intervalo.colunas_da_tabela(tabela, replicas, "logistica")
    inferior, superior = (float(x) for x in colunas["intervalo_d"].split(";"))
    linha = tabela[tabela["medida"] == "d"].iloc[0]
    assert (inferior, superior) == (linha["inferior"], linha["superior"])
    assert "np." not in colunas["intervalo_ab_alta"] and colunas["descarte"] == 0.0


@pytest.mark.rf("RF20")
def test_a4_todas_as_replicas_descartadas_dao_limites_vazios_com_motivo():
    previsoes = _painel()
    previsoes.loc[previsoes["estado_200"] == "baixa", "rotulo"] = 0  # baixa sem "sobe" em nenhuma data
    tabela, replicas = intervalo.intervalos(contagens_por_semente(previsoes, "estado_200"), _valores(B=50))
    assert (tabela["validas"] == 0).all() and tabela["inferior"].isna().all()
    assert set(tabela["motivo"]) == {"todas as réplicas descartadas"}
    assert replicas.iloc[0]["taxa_descarte"] == 1.0
    com_classes, _ = intervalo.intervalos(contagens_por_semente(_painel(), "estado_200"), _valores(B=50))
    assert set(com_classes["motivo"]) == {""}


@pytest.mark.rf("RF19")
def test_a5_estado_fora_de_alta_e_baixa_ou_misto_na_data_para():
    contagens = contagens_por_semente(_painel(), "estado_200")
    datas = pd.Index(sorted(contagens["data"].unique()))
    estranho = contagens.copy()
    estranho.loc[estranho.index[0], "estado"] = "lateral"
    with pytest.raises(ValueError, match="estado fora"):
        intervalo.matriz_por_data(estranho, datas)
    misto = contagens.copy()
    duas = misto.groupby("data").size().pipe(lambda c: c[c >= 2].index[0])  # data com as duas classes: duas linhas
    linha = misto.index[misto["data"] == duas][0]
    misto.loc[linha, "estado"] = "baixa" if misto.loc[linha, "estado"] == "alta" else "alta"
    with pytest.raises(ValueError, match="mais de um tipo de dia"):
        intervalo.matriz_por_data(misto, datas)


@pytest.mark.rf("RF35", "RNF1")
def test_a2_sorteio_so_com_a_versao_do_numpy_do_manifesto():
    intervalo.conferir_versao_do_gerador(VALORES)  # o ambiente de desenvolvimento é o do manifesto
    outro = copy.deepcopy(VALORES)
    outro["versoes"]["numpy"] = "0.0.0"
    with pytest.raises(RuntimeError, match="numpy"):
        intervalo.conferir_versao_do_gerador(outro)
