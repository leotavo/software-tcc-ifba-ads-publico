"""Pacote 12: teste de estabilidade no tempo (RF21, RF37; RF38 por segmento) e o passo 4 do desfecho (RF22, RF36).

Série colada: os blocos só começam em datas com nove datas depois delas no mesmo segmento e nenhum bloco atravessa a
emenda; sem retirada, o sorteio é o mesmo de antes, número a número. Cada retirada é o intervalo da série colada,
recontado por força bruta, com o gerador reiniciado. Retirada sem uma classe num tipo de dia é ignorada e listada. A
categoria de cada retirada vem do valor publicado e só rebaixa o desfecho do passo 3; lista vazia mantém o passo 3 com a
marca de estabilidade não avaliável.
"""

import copy

import numpy as np
import pandas as pd
import pytest
from test_intervalo import ATIVOS, _forca_bruta

from avaliacao import desfecho, intervalo, manifesto
from avaliacao.medida import contagens_por_semente, medida_do_modelo

VALORES = manifesto.carregar()
NOMES = VALORES["desfecho"]["desfechos"]
CATEGORIAS = VALORES["estabilidade"]["categorias"]
ANOS = list(range(2015, 2026))


def _painel_anos(por_ano=12, sementes=(None,), modelo="logistica", gerador_semente=7, acerto=0.6, extra_2015=0):
    """`por_ano` datas em cada ano de 2015 a 2025 (mais `extra_2015` em 2015), x 7 ativos; um tipo de dia por data;
    rótulo e previsão sorteados."""
    gerador = np.random.default_rng(gerador_semente)
    quantas = {ano: por_ano + (extra_2015 if ano == 2015 else 0) for ano in ANOS}
    datas = np.concatenate([pd.bdate_range(f"{a}-01-02", periods=quantas[a]).strftime("%Y-%m-%d") for a in ANOS])
    n = len(datas)
    estado = np.where(np.arange(n) % 5 < 3, "alta", "baixa")
    rotulo = gerador.integers(0, 2, size=(n, len(ATIVOS)))
    partes = []
    for semente in sementes:
        certo = gerador.random((n, len(ATIVOS))) < acerto
        partes.append(
            pd.DataFrame(
                {
                    "data": np.repeat(datas, len(ATIVOS)),
                    "janela": "J00",
                    "ativo": np.tile(ATIVOS, n),
                    "modelo": modelo,
                    "valor": 1,
                    "semente": pd.array([semente] * n * len(ATIVOS), dtype="Int64"),
                    "semente_manifesto": pd.array([semente] * n * len(ATIVOS), dtype="Int64"),
                    "rotulo": rotulo.ravel(),
                    "estado_200": np.repeat(estado, len(ATIVOS)),
                    "previsao": np.where(certo, rotulo, 1 - rotulo).ravel(),
                }
            )
        )
    return pd.concat(partes, ignore_index=True)


def _valores(B=200):
    valores = copy.deepcopy(VALORES)
    valores["intervalo"]["B"] = B
    return valores


def _ano(previsoes):
    return previsoes["data"].str[:4].astype(int)


@pytest.mark.rf("RF21", "RF38")
def test_inicios_so_no_mesmo_segmento_e_nenhum_bloco_cruza_a_emenda():
    validos = intervalo.inicios_validos([27, 15], 10)
    assert list(validos) == list(range(0, 18)) + list(range(27, 33))  # 27 + 15 - 10 = 32 é o último
    inicios = intervalo.sortear_inicios(np.random.default_rng(0), 42, 10, 20_000, validos)
    assert set(inicios.ravel()) == set(validos)  # todos os válidos saem, e só eles
    tamanhos = intervalo.tamanhos_dos_blocos(42, 10)
    assert list(tamanhos) == [10, 10, 10, 10, 2]
    for linha in inicios[:500]:
        datas = intervalo.datas_da_replica(linha, tamanhos)
        for bloco in np.split(datas, np.cumsum(tamanhos)[:-1]):
            assert (bloco < 27).all() or (bloco >= 27).all()  # nem o último, truncado, atravessa a emenda
    um = intervalo.inicios_validos([42], 10)
    assert list(um) == list(range(33))
    sem = intervalo.sortear_inicios(np.random.default_rng(5), 42, 10, 300)
    com = intervalo.sortear_inicios(np.random.default_rng(5), 42, 10, 300, um)
    assert np.array_equal(sem, com)  # sem retirada, o mesmo sorteio, número a número
    for ruins in ([9, 33], [42, 0], []):
        with pytest.raises(ValueError, match="segmentos"):
            intervalo.inicios_validos(ruins, 10)


@pytest.mark.rf("RF19", "RF35")
def test_sem_retirada_o_intervalo_e_o_mesmo_de_antes():
    contagens = contagens_por_semente(_painel_anos(), "estado_200")
    n = contagens["data"].nunique()
    antes = intervalo.intervalos(contagens, _valores(B=150))
    um_segmento = intervalo.intervalos(contagens, _valores(B=150), segmentos=[n])
    pd.testing.assert_frame_equal(antes[0], um_segmento[0])
    pd.testing.assert_frame_equal(antes[1], um_segmento[1])
    with pytest.raises(ValueError, match="somam"):
        intervalo.intervalos(contagens, _valores(B=10), segmentos=[n - 12, 11])


@pytest.mark.rf("RF21", "RF38", "RF14")
@pytest.mark.parametrize(("ano", "sementes"), [(2019, (None,)), (2015, (None,)), (2025, (0, 1, 2))])
def test_retirada_e_o_intervalo_da_serie_colada_recontado_por_forca_bruta(ano, sementes):
    """Os inícios válidos e o sorteio são refeitos aqui, sem `inicios_validos` nem `sortear_inicios` (crítica do
    pacote 12, A5); com três datas a mais em 2015, a série colada sem 2019 ou sem 2025 tem bloco truncado."""
    modelo = "logistica" if sementes == (None,) else "arvore"
    previsoes = _painel_anos(sementes=sementes, modelo=modelo, extra_2015=3)
    B = 60  # a recontagem é lenta; o percentil de 0,05/24 cai entre as duas menores réplicas
    tabela = intervalo.retiradas(contagens_por_semente(previsoes, "estado_200"), _valores(B=B))
    assert list(tabela["ano_retirado"]) == ANOS and set(tabela["situacao"]) == {intervalo.VALIDA}
    linha = tabela[tabela["ano_retirado"] == ano].iloc[0]
    fica = previsoes[_ano(previsoes) != ano]
    datas = pd.Index(sorted(fica["data"].unique()))
    segmentos = [
        t for t in (int((datas.str[:4].astype(int) < ano).sum()), int((datas.str[:4].astype(int) > ano).sum())) if t
    ]
    n = len(datas)
    assert linha["segmentos"] == "+".join(map(str, segmentos)) and linha["datas"] == n == (120 if ano == 2015 else 123)
    assert len(segmentos) == (1 if ano in (2015, 2025) else 2)
    antes = np.asarray(datas.str[:4].astype(int) < ano)
    validos = np.array([p for p in range(n - 9) if antes[p] == antes[p + 9]])  # bloco inteiro de um lado da emenda
    assert np.array_equal(validos, intervalo.inicios_validos(segmentos, 10))
    k = -(-n // 10)
    tamanhos = [10] * (k - 1) + [n - 10 * (k - 1)]
    assert tamanhos[-1] == (10 if ano == 2015 else 3)
    gerador = np.random.default_rng(VALORES["intervalo"]["semente"])  # reiniciado na retirada
    inicios = validos[gerador.integers(0, len(validos), size=(B, k))]
    sorteadas = [np.concatenate([np.arange(i, i + t) for i, t in zip(fila, tamanhos, strict=True)]) for fila in inicios]
    brutas = np.array([_forca_bruta(fica, datas[posicoes]) for posicoes in sorteadas])
    q = VALORES["intervalo"]["alfa_familiar"] / (2 * VALORES["intervalo"]["m"])  # o mesmo nível dos 12
    esperado = np.quantile(brutas[:, 2], [q, 1 - q], method="linear")
    assert [linha["inferior_d"], linha["superior_d"]] == pytest.approx(list(esperado), abs=1e-12)
    assert linha["estimativa_d"] == pytest.approx(medida_do_modelo(fica, "estado_200")["d"], abs=1e-12)
    assert linha["validas"] == B and linha["B"] == B and linha["blocos"] == 10


@pytest.mark.rf("RF21", "RF35", "RNF1")
def test_semente_reiniciada_a_cada_retirada_e_resultado_independe_do_lote():
    contagens = contagens_por_semente(_painel_anos(gerador_semente=3), "estado_200")
    tabela = intervalo.retiradas(contagens, _valores(B=120))
    ano_da_linha = contagens["data"].str[:4].astype(int)
    for ano, segmentos in ((2020, [60, 60]), (2016, [12, 108])):
        direto, _ = intervalo.intervalos(contagens[ano_da_linha != ano], _valores(B=120), segmentos=segmentos)
        d = direto[direto["medida"] == "d"].iloc[0]
        linha = tabela[tabela["ano_retirado"] == ano].iloc[0]
        assert (linha["inferior_d"], linha["superior_d"]) == (d["inferior"], d["superior"])
    pd.testing.assert_frame_equal(tabela, intervalo.retiradas(contagens, _valores(B=120), lote=7))


@pytest.mark.rf("RF37", "RF21")
@pytest.mark.parametrize("estado", ["baixa", "alta"])  # crítica do pacote 12, A5: os dois tipos de dia
def test_retirada_que_deixa_um_tipo_de_dia_sem_uma_classe_e_ignorada_e_listada(estado):
    previsoes = _painel_anos()
    fora_de_2018 = (previsoes["estado_200"] == estado) & (_ano(previsoes) != 2018)
    previsoes.loc[fora_de_2018, "rotulo"] = 0  # "sobe" nesse tipo de dia só em 2018
    tabela = intervalo.retiradas(contagens_por_semente(previsoes, "estado_200"), _valores(B=100))
    ignorada = tabela[tabela["ano_retirado"] == 2018].iloc[0]
    assert ignorada["situacao"] == intervalo.IGNORADA and ignorada["motivo"].endswith(f"{estado} com rótulos [0]")
    assert np.isnan(ignorada["inferior_d"]) and np.isnan(ignorada["superior_d"])
    outras = tabela[tabela["ano_retirado"] != 2018]
    assert (outras["situacao"] == intervalo.VALIDA).all() and (outras["motivo"] == "").all()
    completo, _ = intervalo.intervalos(contagens_por_semente(previsoes, "estado_200"), _valores(B=100))
    retiradas = desfecho.retiradas_com_categoria(tabela, completo, VALORES)
    categorias, ignoradas = desfecho.categorias_por_modelo(retiradas)
    assert len(categorias["logistica"]) == 10 and ignoradas == {"logistica": 1}
    assert retiradas.loc[retiradas["ano_retirado"] == 2018, "categoria_d"].item() == ""


@pytest.mark.rf("RF21", "RF37")
def test_retirada_sem_limites_com_as_classes_e_ignorada_com_motivo_fora_do_texto(monkeypatch):
    original = intervalo.intervalos

    def sem_replicas_em_2020(contagens, valores, **kwargs):
        tabela, replicas = original(contagens, valores, **kwargs)
        if not contagens["data"].str.startswith("2020").any():
            tabela[["inferior", "superior"]] = np.nan
            tabela["validas"] = 0
        return tabela, replicas

    monkeypatch.setattr(intervalo, "intervalos", sem_replicas_em_2020)
    tabela = intervalo.retiradas(contagens_por_semente(_painel_anos(), "estado_200"), _valores(B=50))
    linha = tabela[tabela["ano_retirado"] == 2020].iloc[0]
    assert linha["situacao"] == intervalo.IGNORADA and linha["motivo"] == intervalo.SEM_LIMITES
    assert linha["motivo"].startswith("fora do texto")
    assert (tabela.loc[tabela["ano_retirado"] != 2020, "situacao"] == intervalo.VALIDA).all()


@pytest.mark.rf("RF21", "RF37")
def test_guardas_da_estabilidade_do_manifesto_e_dos_anos():
    intervalo.conferir_estabilidade(VALORES)
    desfecho.conferir_manifesto(VALORES)
    for campo in ("retiradas", "nivel", "semente", "retirada_sem_classe", "emenda"):
        outro = copy.deepcopy(VALORES)
        outro["estabilidade"][campo] = "outro texto"
        with pytest.raises(ValueError, match=f"\\[estabilidade\\] {campo}"):
            intervalo.conferir_estabilidade(outro)
    outro = copy.deepcopy(VALORES)
    outro["periodos"]["teste_inicio"] = 2016  # 10 retiradas: o texto diz 11, de 2015 a 2025
    with pytest.raises(ValueError, match="retiradas"):
        intervalo.conferir_estabilidade(outro)
    for campo in ("gatilho", "efeito"):
        outro = copy.deepcopy(VALORES)
        outro["estabilidade"][campo] = "outro texto"
        with pytest.raises(ValueError, match="gatilho e efeito"):
            desfecho.conferir_manifesto(outro)
    previsoes = _painel_anos()
    sem_2021 = contagens_por_semente(previsoes[_ano(previsoes) != 2021], "estado_200")
    with pytest.raises(ValueError, match="ano 2021 sem datas"):
        intervalo.retiradas(sem_2021, _valores(B=10))
    com_2014 = previsoes.assign(data=previsoes["data"].str.replace("2015-", "2014-", regex=False))
    with pytest.raises(ValueError, match="fora dos anos"):
        intervalo.retiradas(contagens_por_semente(com_2014, "estado_200"), _valores(B=10))
    outro = _valores(B=10)
    outro["estabilidade"]["emenda"] = "datas do ano retiradas; blocos atravessam a emenda"
    with pytest.raises(ValueError, match=r"\[estabilidade\] emenda"):  # a guarda também dentro de `retiradas`
        intervalo.retiradas(contagens_por_semente(previsoes, "estado_200"), outro)


def _completo(d=(-0.0656, 0.0223), modelo="m"):
    linhas = [
        {"modelo": modelo, "medida": "ab_alta", "inferior": 0.5092, "superior": 0.5531},
        {"modelo": modelo, "medida": "ab_baixa", "inferior": 0.4710, "superior": 0.5481},
        {"modelo": modelo, "medida": "d", "inferior": d[0], "superior": d[1]},
    ]
    return pd.DataFrame(linhas)


def _retirada(ano, d, modelo="m"):
    valida = not np.isnan(d[0])
    return {
        "modelo": modelo,
        "ano_retirado": ano,
        "situacao": intervalo.VALIDA if valida else intervalo.IGNORADA,
        "motivo": "" if valida else "tipo de dia sem as duas classes sem o ano: baixa com rótulos [0]",
        "inferior_d": d[0],
        "superior_d": d[1],
    }


NAN = (float("nan"), float("nan"))


def _limites_validos():
    return {"ab_alta": (0.52, 0.56), "ab_baixa": (0.47, 0.55), "d": (-0.06, 0.02)}


RETIRADAS = pd.DataFrame(
    [
        _retirada(2015, (-0.0700, 0.0200)),  # dentro; largura 9,00 contra 8,79
        _retirada(2016, (-0.10005, 0.0200)),  # -10,005 publica -10,00 (ao par): toca, muda
        _retirada(2017, (-0.0999, 0.0999)),  # dentro, sem tocar
        _retirada(2018, (-0.2500, -0.1001)),  # abaixo de -10: muda, com direção
        _retirada(2019, NAN),  # ignorada
        _retirada(2020, (0.1001, 0.2000)),  # acima de +10: muda
    ]
)


@pytest.mark.rf("RF21", "RF22", "RF36")
def test_categoria_publicada_muda_e_largura_contra_o_completo():
    tabela = desfecho.retiradas_com_categoria(RETIRADAS, _completo(), VALORES).set_index("ano_retirado")
    assert (tabela["categoria_completo"] == CATEGORIAS[2]).all() and (tabela["largura_completo_pp"] == "8.79").all()
    esperado = {
        2015: ("-7.00;2.00", CATEGORIAS[2], "nao", "9.00", "1.02"),
        2016: ("-10.00;2.00", CATEGORIAS[3], "sim", "12.00", "1.37"),
        2017: ("-9.99;9.99", CATEGORIAS[2], "nao", "19.98", "2.27"),
        2018: ("-25.00;-10.01", CATEGORIAS[0], "sim", "14.99", "1.71"),
        2019: ("", "", "", "", ""),
        2020: ("10.01;20.00", CATEGORIAS[1], "sim", "9.99", "1.14"),
    }
    colunas = ["d_publicado", "categoria_d", "muda_categoria", "largura_pp", "largura_razao"]
    for ano, valores_ in esperado.items():
        assert tuple(tabela.loc[ano, colunas]) == valores_, ano
    categorias, ignoradas = desfecho.categorias_por_modelo(tabela.reset_index())
    assert categorias == {"m": [CATEGORIAS[i] for i in (2, 3, 2, 0, 1)]} and ignoradas == {"m": 1}
    sem_completo = desfecho.retiradas_com_categoria(RETIRADAS, _completo(d=NAN), VALORES)
    assert (sem_completo["muda_categoria"] == "").all() and (sem_completo["categoria_completo"] == "").all()
    with pytest.raises(ValueError, match="situação"):
        desfecho.categorias_por_modelo(tabela.reset_index().assign(situacao="talvez"))


@pytest.mark.rf("RF21", "RF22", "RF36")
def test_passo_4_pela_tabela_de_retiradas_so_rebaixa_o_passo_3():
    retiradas = desfecho.retiradas_com_categoria(RETIRADAS, _completo(), VALORES)
    categorias, ignoradas = desfecho.categorias_por_modelo(retiradas)
    linha = desfecho.desfechos(_completo(), {"m": ""}, VALORES, categorias, ignoradas).iloc[0]
    assert linha["desfecho"] == NOMES[5] and linha["passo"] == "4" and linha["categoria_d"] == CATEGORIAS[2]
    assert linha["estabilidade"] == "3 de 5 retiradas mudam a categoria; 1 ignoradas"
    assert (linha["retiradas_validas"], linha["retiradas_ignoradas"]) == ("5", "1")
    assert desfecho.texto_da_tabela(linha) == NOMES[5] + " [5 de 6 retiradas válidas]"  # A3: alguma ignorada
    estaveis = retiradas[retiradas["muda_categoria"] != "sim"]
    categorias, ignoradas = desfecho.categorias_por_modelo(estaveis)
    linha = desfecho.desfechos(_completo(), {"m": ""}, VALORES, categorias, ignoradas).iloc[0]
    assert linha["desfecho"] == NOMES[3] and linha["passo"] == "3"
    assert linha["estabilidade"] == "nenhuma de 2 retiradas muda a categoria; 1 ignoradas"
    assert desfecho.texto_da_tabela(linha) == NOMES[3] + " [2 de 3 retiradas válidas]"
    todas = desfecho.decidir(_limites_validos(), VALORES, categorias_retiradas=[CATEGORIAS[2]] * 11)
    assert desfecho.texto_da_tabela(todas) == NOMES[3]  # nenhuma ignorada: sem marca
    acaso = _completo()
    acaso.loc[acaso["medida"] != "d", ["inferior", "superior"]] = (0.45, 0.55)
    categorias, ignoradas = desfecho.categorias_por_modelo(retiradas)
    linha = desfecho.desfechos(acaso, {"m": ""}, VALORES, categorias, ignoradas).iloc[0]
    assert linha["desfecho"] == NOMES[1] and linha["passo"] == "2" and linha["estabilidade"] == ""
    assert linha["retiradas_ignoradas"] == "" and desfecho.texto_da_tabela(linha) == NOMES[1]


@pytest.mark.rf("RF21", "RF37", "RF22")
def test_lista_vazia_mantem_o_passo_3_com_estabilidade_nao_avaliavel_e_marca():
    limites = {"ab_alta": (0.52, 0.56), "ab_baixa": (0.47, 0.55), "d": (-0.06, 0.02)}
    vazia = desfecho.decidir(limites, VALORES, categorias_retiradas=[], ignoradas=11)
    assert vazia["desfecho"] == NOMES[3] and vazia["passo"] == "3"
    assert vazia["estabilidade"] == "nao avaliavel: nenhuma retirada valida (11 ignoradas)"
    assert (vazia["retiradas_validas"], vazia["retiradas_ignoradas"]) == ("0", "11")
    assert desfecho.texto_da_tabela(vazia) == NOMES[3] + desfecho.MARCA_NAO_AVALIAVEL
    abaixo = desfecho.decidir({**limites, "d": (-0.3, -0.2)}, VALORES, categorias_retiradas=[], ignoradas=11)
    assert desfecho.texto_da_tabela(abaixo) == f"{NOMES[2]} ({CATEGORIAS[0]}){desfecho.MARCA_NAO_AVALIAVEL}"
    nao_rodou = desfecho.decidir(limites, VALORES)
    assert desfecho.texto_da_tabela(nao_rodou).endswith(desfecho.MARCA_SEM_ESTABILIDADE)


@pytest.mark.rf("RF21", "RF22", "RF36")
def test_a2_categoria_pelo_publicado_direcao_na_mudanca_e_largura_dos_publicados():
    """Crítica do pacote 12, A2: -0,09995 publica -10,00 e toca (pela fração, ficaria dentro); a troca de uma assimetria
    pela outra muda a categoria e rebaixa pela mesma tabela; a largura é a diferença dos publicados (8,79, não 8,80)."""
    fronteira = pd.DataFrame([_retirada(2015, (-0.09995, 0.02)), _retirada(2016, (-0.065649, 0.022349))])
    tabela = desfecho.retiradas_com_categoria(fronteira, _completo(), VALORES).set_index("ano_retirado")
    assert tuple(tabela.loc[2015, ["d_publicado", "categoria_d", "muda_categoria"]]) == (
        "-10.00;2.00",
        CATEGORIAS[3],
        "sim",
    )
    assert tabela.loc[2016, "largura_pp"] == "8.79" and tabela.loc[2016, "categoria_d"] == CATEGORIAS[2]
    abaixo = _completo(d=(-0.25, -0.12))
    trocada = pd.DataFrame([_retirada(2015, (0.11, 0.30)), _retirada(2016, (-0.30, -0.11))])
    tabela = desfecho.retiradas_com_categoria(trocada, abaixo, VALORES)
    assert list(tabela["muda_categoria"]) == ["sim", "nao"]  # acima de +10 contra abaixo de -10: muda
    categorias, ignoradas = desfecho.categorias_por_modelo(tabela)
    linha = desfecho.desfechos(abaixo, {"m": ""}, VALORES, categorias, ignoradas).iloc[0]
    assert (linha["passo"], linha["desfecho"]) == ("4", NOMES[5])  # a mesma tabela decide o rebaixamento
    so_abaixo = desfecho.categorias_por_modelo(tabela[tabela["muda_categoria"] == "nao"])
    linha = desfecho.desfechos(abaixo, {"m": ""}, VALORES, *so_abaixo).iloc[0]
    assert (linha["passo"], linha["direcao"]) == ("3", CATEGORIAS[0])
