"""Pacote 19 (V5, G10): o intervalo da diferença modelo − linha de base, com as réplicas dos 12 intervalos.

As diferenças esperadas são recontadas por força bruta nas linhas das datas sorteadas, sem as funções da máquina de
blocos; o pareamento se prova pelos limites do modelo, iguais bit a bit aos de `intervalo.intervalos`, e pela diferença
nula quando o modelo prevê o mesmo que a linha de base.
"""

import copy

import numpy as np
import pandas as pd
import pytest

from avaliacao import desfecho, diferenca, execucao, intervalo, manifesto
from avaliacao.medida import acuracia_balanceada, contagens_por_semente, medida_do_modelo

VALORES = manifesto.carregar()
ATIVOS = ["ABEV3", "EQTL3", "ITSA4", "TOTS3", "LREN3", "PETR4", "BOVA11"]
ESTADO = "estado_200"


def _valores(B=200, **intervalo_):
    valores = copy.deepcopy(VALORES)
    valores["intervalo"].update({"B": B, **intervalo_})
    return valores


def _linhas(n_datas=30, gerador_semente=7):
    """n_datas x 7 ativos, em duas janelas; um tipo de dia por data (viaja com a data); rótulo sorteado."""
    gerador = np.random.default_rng(gerador_semente)
    datas = pd.bdate_range("2015-01-02", periods=n_datas).strftime("%Y-%m-%d")
    estado = np.where(np.arange(n_datas) % 5 < 3, "alta", "baixa")
    janela = np.where(np.arange(n_datas) < n_datas // 2, "J00", "J01")
    linhas = pd.DataFrame(
        {
            "data": np.repeat(datas, len(ATIVOS)),
            "janela": np.repeat(janela, len(ATIVOS)),
            "ativo": np.tile(ATIVOS, n_datas),
            "rotulo": gerador.integers(0, 2, size=n_datas * len(ATIVOS)),
            ESTADO: np.repeat(estado, len(ATIVOS)),
        }
    )
    return linhas, gerador


def _modelo(linhas, gerador, modelo="logistica", sementes=(None,), acerto=0.6, previsao=None):
    partes = []
    for semente in sementes:
        certo = gerador.random(len(linhas)) < acerto
        prevista = np.where(certo, linhas["rotulo"], 1 - linhas["rotulo"]) if previsao is None else previsao
        partes.append(
            linhas.assign(
                modelo=modelo,
                parametro="p",
                valor=1,
                semente=pd.array([semente] * len(linhas), dtype="Int64"),
                semente_manifesto=pd.array([semente] * len(linhas), dtype="Int64"),
                previsao=prevista,
            )
        )
    return pd.concat(partes, ignore_index=True)


def _linha_de_base(linhas, gerador, cortes=("limiar", "taxa_global")):
    """Escore constante por ativo e janela; `limiar` corta em 0,5 e `taxa_global` num valor por janela (como a etapa A,
    em que a taxa global muda de janela para janela)."""
    taxas = {(j, a): gerador.uniform(0.3, 0.7) for j in ("J00", "J01") for a in ATIVOS}
    escore = np.array([taxas[(j, a)] for j, a in zip(linhas["janela"], linhas["ativo"], strict=True)])
    globais = linhas["janela"].map({"J00": 0.45, "J01": 0.55}).to_numpy()
    partes = []
    for corte in cortes:
        valor = np.full(len(linhas), 0.5) if corte == "limiar" else globais
        partes.append(
            linhas.assign(
                modelo=diferenca.LINHA_DE_BASE,
                parametro=corte,
                valor=valor,
                semente=pd.array([None] * len(linhas), dtype="Int64"),
                semente_manifesto=pd.array([None] * len(linhas), dtype="Int64"),
                escore=escore,
                previsao=(escore > valor).astype(int),
            )
        )
    return pd.concat(partes, ignore_index=True)


def _caso(sementes_arvore=(0, 1, 2)):
    linhas, gerador = _linhas()
    teste = pd.concat(
        [_modelo(linhas, gerador), _modelo(linhas, gerador, "arvore", sementes_arvore)], ignore_index=True
    )
    return linhas, teste, _linha_de_base(linhas, gerador)


def _ab(parte):
    alta, baixa = (
        acuracia_balanceada(*parte.loc[parte[ESTADO] == e, ["rotulo", "previsao"]].T.values) for e in ("alta", "baixa")
    )
    return np.array([alta, baixa, baixa - alta])


def _forca_bruta(por_data, datas_sorteadas):
    """AB-alta, AB-baixa e d recontadas nas linhas das datas sorteadas (com repetição), média das sementes.
    `por_data`: as previsões de um modelo, separadas por data."""
    linhas = pd.concat([por_data[data] for data in datas_sorteadas], ignore_index=True)
    return np.mean([_ab(parte) for _, parte in linhas.groupby(linhas["semente"].fillna(-1))], axis=0)


@pytest.mark.rf("RF39", "RF19", "RF35")
def test_replicas_do_modelo_sao_as_dos_12_intervalos_bit_a_bit():
    """Pareamento, parte 1: o sorteio é o dos 12. Os limites de cada modelo refeitos das réplicas daqui são os de
    `intervalo.intervalos`, número a número, com as linhas de base no mesmo sorteio."""
    _, teste, base = _caso()
    valores = _valores(B=300)
    contagens = contagens_por_semente(teste, ESTADO)
    tabela, _ = intervalo.intervalos(contagens, valores)
    juntas = pd.concat([contagens, diferenca.contagens_da_linha_de_base(base, ["limiar", "taxa_global"], ESTADO)])
    _, replicas = diferenca.replicas_das_series(juntas, valores)
    q = intervalo.nivel(valores)
    for modelo in ("logistica", "arvore"):
        validas = ~np.isnan(replicas[modelo]).any(axis=1)
        for i, medida in enumerate(intervalo.MEDIDAS):
            linha = tabela[(tabela["modelo"] == modelo) & (tabela["medida"] == medida)].iloc[0]
            limites = np.quantile(replicas[modelo][validas, i], q, method="linear")
            assert [linha["inferior"], linha["superior"]] == list(limites)  # igualdade exata, sem tolerância


@pytest.mark.rf("RF39", "RF19", "RF14")
def test_diferenca_pareada_igual_a_recontagem_nas_mesmas_datas_sorteadas():
    """Cada réplica: modelo (média das sementes) e linha de base recontados nas mesmas datas sorteadas, com os sete
    ativos de cada data; o intervalo é o percentil de Bonferroni dos 12 sobre as diferenças."""
    _, teste, base = _caso()
    B = 60
    tabela = diferenca.intervalos_das_diferencas(teste, base, ["logistica", "arvore"], ESTADO, _valores(B=B))
    datas = pd.Index(sorted(teste["data"].unique()))
    inicios = intervalo.sortear_inicios(np.random.default_rng(VALORES["intervalo"]["semente"]), len(datas), 10, B)
    tamanhos = intervalo.tamanhos_dos_blocos(len(datas), 10)
    q = intervalo.nivel(VALORES)
    for modelo in ("logistica", "arvore"):
        do_modelo = dict(tuple(teste[teste["modelo"] == modelo].groupby("data")))
        for corte in ("limiar", "taxa_global"):
            da_base = dict(tuple(base[base["parametro"] == corte].groupby("data")))
            brutas = []
            for linha_inicios in inicios:
                sorteadas = datas[intervalo.datas_da_replica(linha_inicios, tamanhos)]
                brutas.append(_forca_bruta(do_modelo, sorteadas) - _forca_bruta(da_base, sorteadas))
            brutas = np.array(brutas)
            parte = tabela[(tabela["modelo"] == modelo) & (tabela["linha_de_base"] == f"linha_base_{corte}")]
            for i, medida in enumerate(intervalo.MEDIDAS):
                linha = parte[parte["medida"] == medida].iloc[0]
                esperado = np.quantile(brutas[:, i], q, method="linear")
                assert [linha["inferior"], linha["superior"]] == pytest.approx(list(esperado), abs=1e-12)
                assert linha["validas"] == B and linha["taxa_descarte"] == 0 and linha["motivo"] == ""


@pytest.mark.rf("RF39", "RF19")
def test_modelo_que_preve_como_a_linha_de_base_tem_diferenca_nula_em_toda_replica():
    """Pareamento, parte 2: sem parear (réplicas do modelo e da base de sorteios diferentes), o intervalo de uma
    diferença nula teria largura; pareado, é [0; 0]."""
    linhas, gerador = _linhas()
    base = _linha_de_base(linhas, gerador, cortes=("limiar",))
    igual = _modelo(linhas, gerador, previsao=base["previsao"].to_numpy())
    valores = _valores(B=150)
    valores["linha_de_base"]["cortes"] = ["limiar"]
    tabela = diferenca.intervalos_das_diferencas(igual, base, ["logistica"], ESTADO, valores)
    assert (tabela["inferior"] == 0).all() and (tabela["superior"] == 0).all() and (tabela["estimativa"] == 0).all()
    linhas_ = diferenca.linhas_de_verificacao(tabela)
    assert set(linhas_["valor"]) == {"0.00;0.00"}  # "-0.00" sai "0.00"


@pytest.mark.rf("RF39", "RF14")
def test_estimativa_e_a_diferenca_no_teste_inteiro_com_as_do_rf39():
    _, teste, base = _caso()
    tabela = diferenca.intervalos_das_diferencas(teste, base, ["logistica", "arvore"], ESTADO, _valores(B=50))
    for modelo in ("logistica", "arvore"):
        medida_modelo = medida_do_modelo(teste[teste["modelo"] == modelo], ESTADO)
        for corte in ("limiar", "taxa_global"):
            medida_base = medida_do_modelo(base[base["parametro"] == corte], ESTADO)
            parte = tabela[(tabela["modelo"] == modelo) & (tabela["linha_de_base"] == f"linha_base_{corte}")]
            for medida in intervalo.MEDIDAS:
                linha = parte[parte["medida"] == medida].iloc[0]
                assert linha["estimativa_modelo"] == pytest.approx(medida_modelo[medida], abs=1e-12)
                assert linha["estimativa_linha_de_base"] == pytest.approx(medida_base[medida], abs=1e-12)
                assert linha["estimativa"] == linha["estimativa_modelo"] - linha["estimativa_linha_de_base"]


@pytest.mark.rf("RF39", "RF19")
def test_ordem_das_linhas_nivel_dos_12_e_mesmo_bloco_e_b():
    _, teste, base = _caso()
    valores = _valores(B=40)
    tabela = diferenca.intervalos_das_diferencas(teste, base, ["arvore", "logistica"], ESTADO, valores)
    esperado = [
        (m, f"linha_base_{c}", medida)
        for m in ("arvore", "logistica")
        for c in ("limiar", "taxa_global")
        for medida in intervalo.MEDIDAS
    ]
    assert list(tabela[["modelo", "linha_de_base", "medida"]].itertuples(index=False, name=None)) == esperado
    assert (tabela["quantil_inferior"] == 0.05 / 24).all() and (tabela["quantil_superior"] == 1 - 0.05 / 24).all()
    assert (tabela["blocos"] == 10).all() and (tabela["B"] == 40).all()
    assert (tabela["inferior"] <= tabela["superior"]).all()


@pytest.mark.rf("RF39", "RF35", "RNF1")
def test_resultado_independe_do_lote_e_um_corte_so_pelo_manifesto():
    _, teste, base = _caso()
    valores = _valores(B=257)
    a = diferenca.intervalos_das_diferencas(teste, base, ["logistica", "arvore"], ESTADO, valores)
    b = diferenca.intervalos_das_diferencas(teste, base, ["logistica", "arvore"], ESTADO, valores, lote=7)
    pd.testing.assert_frame_equal(a, b)
    valores["linha_de_base"]["cortes"] = ["taxa_global"]
    so_um = diferenca.intervalos_das_diferencas(teste, base, ["logistica", "arvore"], ESTADO, valores)
    assert set(so_um["linha_de_base"]) == {"linha_base_taxa_global"}
    pd.testing.assert_frame_equal(
        so_um.reset_index(drop=True),
        a[a["linha_de_base"] == "linha_base_taxa_global"].reset_index(drop=True),
    )


@pytest.mark.rf("RF39", "RF20")
def test_replica_sem_classe_descartada_nos_dois_lados_e_sem_replica_valida_sem_limites():
    linhas, gerador = _linhas()
    # Só um "sobe" nos dias de baixa: réplicas que não sorteiam a data dele ficam sem a classe e são descartadas.
    baixa = linhas[ESTADO] == "baixa"
    linhas.loc[baixa, "rotulo"] = 0
    linhas.loc[baixa[baixa].index[0], "rotulo"] = 1
    teste, base = _modelo(linhas, gerador), _linha_de_base(linhas, gerador)
    tabela = diferenca.intervalos_das_diferencas(teste, base, ["logistica"], ESTADO, _valores(B=200))
    assert (tabela["validas"] < 200).all() and (tabela["validas"] > 0).all()
    assert tabela["taxa_descarte"].tolist() == pytest.approx(((200 - tabela["validas"]) / 200).tolist())
    # Sem nenhum "sobe" nos dias de baixa: tipo de dia sem a classe no teste inteiro (o "não estimável" do pacote 11).
    linhas.loc[baixa, "rotulo"] = 0
    teste, base = _modelo(linhas, gerador), _linha_de_base(linhas, gerador)
    vazia = diferenca.intervalos_das_diferencas(teste, base, ["logistica"], ESTADO, _valores(B=30))
    assert (vazia["validas"] == 0).all() and vazia["inferior"].isna().all() and vazia["superior"].isna().all()
    assert set(vazia["motivo"]) == {diferenca.SEM_LIMITES}
    longas = diferenca.linhas_de_verificacao(vazia)
    assert set(longas["valor"]) == {"nan;nan"} and longas["nota"].str.endswith(diferenca.SEM_LIMITES).all()


@pytest.mark.rf("RF39")
def test_linhas_de_verificacao_no_formato_de_verificacoes_csv():
    _, teste, base = _caso()
    tabela = diferenca.intervalos_das_diferencas(teste, base, ["logistica", "arvore"], ESTADO, _valores(B=50))
    longas = diferenca.linhas_de_verificacao(tabela)
    assert list(longas.columns) == ["verificacao", "modelo", "medida", "estado", "valor", "nota"]
    assert set(longas["verificacao"]) == {"RF39"} and len(longas) == len(tabela) == 2 * 2 * 3
    primeira = tabela.iloc[0]
    assert longas.iloc[0]["modelo"] == "logistica-linha_base_limiar"
    assert list(longas["medida"][:3]) == ["intervalo_diferenca_ab", "intervalo_diferenca_ab", "intervalo_diferenca_d"]
    assert list(longas["estado"][:3]) == ["alta", "baixa", ""]
    assert longas.iloc[0]["valor"] == desfecho.limites_publicados(primeira["inferior"], primeira["superior"])
    estimativa = desfecho.impresso(desfecho.publicado(primeira["estimativa"]))
    assert longas.iloc[0]["nota"].startswith(
        f"em pp; estimativa {estimativa}; 50 replicas validas; mesmas replicas dos 12"
    )  # a unidade abre a nota: as linhas antigas do RF39 estão em fração (crítica do pacote 19, A3)
    assert diferenca.DECISAO in longas.iloc[0]["nota"]


@pytest.mark.rf("RF39", "RF11")
def test_guardas_da_linha_de_base():
    linhas, teste, base = _caso()
    valores = _valores(B=10)
    modelos = ["logistica", "arvore"]
    with pytest.raises(ValueError, match="sem os cortes"):
        diferenca.intervalos_das_diferencas(teste, base[base["parametro"] == "limiar"], modelos, ESTADO, valores)
    com_semente = base.assign(semente=pd.array([0] * len(base), dtype="Int64"))
    with pytest.raises(ValueError, match="não sorteia"):
        diferenca.intervalos_das_diferencas(teste, com_semente, modelos, ESTADO, valores)
    with pytest.raises(ValueError, match="modelos"):
        diferenca.intervalos_das_diferencas(teste, base.assign(modelo="outro"), modelos, ESTADO, valores)
    sem_um = base.drop(index=base.index[3])  # um ativo-dia a menos numa data: a diferença não seria pareada
    with pytest.raises(ValueError, match="não seria pareada"):
        diferenca.intervalos_das_diferencas(teste, sem_um, modelos, ESTADO, valores)
    trocado = base.copy()
    trocado.loc[trocado.index[0], "rotulo"] = 1 - trocado.loc[trocado.index[0], "rotulo"]  # outra célula na data
    with pytest.raises(ValueError, match="não seria pareada"):
        diferenca.intervalos_das_diferencas(teste, trocado, modelos, ESTADO, valores)
    data_a_mais = pd.concat([base, base.iloc[:2].assign(data="2016-06-01")], ignore_index=True)
    with pytest.raises(ValueError, match="datas fora das datas de teste"):
        diferenca.intervalos_das_diferencas(teste, data_a_mais, modelos, ESTADO, valores)
    with pytest.raises(ValueError, match="sem os modelos"):
        diferenca.intervalos_das_diferencas(teste, base, [*modelos, "random_forest"], ESTADO, valores)


@pytest.mark.rf("RF39")
def test_estimativa_da_linha_de_base_conferida_contra_o_rf39(monkeypatch):
    _, teste, base = _caso()
    original = diferenca.medida_do_modelo
    monkeypatch.setattr(
        diferenca, "medida_do_modelo", lambda p, c: {k: v + 1e-9 if k == "d" else v for k, v in original(p, c).items()}
    )
    with pytest.raises(RuntimeError, match="difere do RF39"):
        diferenca.intervalos_das_diferencas(teste, base, ["logistica"], ESTADO, _valores(B=10))


@pytest.mark.rf("RF39", "RF19")
def test_guarda_de_linha_de_base_do_manifesto_e_cortes_da_etapa_a():
    assert diferenca.CORTES == execucao.CORTES_DA_LINHA_DE_BASE
    assert diferenca.LINHA_DE_BASE == execucao.LINHA_DE_BASE
    diferenca.conferir_linha_de_base(VALORES)
    for campo in ("diferenca", "replicas", "nivel", "decisao"):
        valores = copy.deepcopy(VALORES)
        valores["linha_de_base"][campo] += " "
        with pytest.raises(ValueError, match=f"\\[linha_de_base\\] {campo}"):
            diferenca.conferir_linha_de_base(valores)
    for cortes in ([], ["limiar", "limiar"], ["mediana"], "limiar"):
        valores = copy.deepcopy(VALORES)
        valores["linha_de_base"]["cortes"] = cortes
        with pytest.raises(ValueError, match="cortes"):
            diferenca.conferir_linha_de_base(valores)
    valores = copy.deepcopy(VALORES)
    valores["intervalo"]["gerador"] = "random.Random"
    _, teste, base = _caso()
    with pytest.raises(ValueError, match="gerador"):
        diferenca.intervalos_das_diferencas(teste, base, ["logistica"], ESTADO, valores)


# Decisões do autor de 19/11/2026 sobre a crítica do pacote 19 (painel 98): A2 (X de J2/J3), A4 (X de J2).


@pytest.mark.rf("RF39", "RF11")
def test_a2_guarda_do_pareamento_em_cada_modelo_e_nao_so_no_primeiro():
    """Crítica 19, D19: a linha de base e o primeiro modelo pareados; só o segundo fora (um rótulo trocado nas linhas
    dele, as mesmas em toda semente). A guarda para nele."""
    linhas, gerador = _linhas()
    base = _linha_de_base(linhas, gerador)
    primeiro = _modelo(linhas, gerador)
    outras = linhas.copy()
    outras.loc[outras.index[5], "rotulo"] = 1 - outras.loc[outras.index[5], "rotulo"]
    segundo = _modelo(outras, gerador, "arvore", sementes=(0, 1, 2))
    teste = pd.concat([primeiro, segundo], ignore_index=True)
    with pytest.raises(ValueError, match="sem os ativo-dias de arvore"):
        diferenca.intervalos_das_diferencas(teste, base, ["logistica", "arvore"], ESTADO, _valores(B=10))


@pytest.mark.rf("RF39", "RF20")
def test_a4_descarte_da_replica_inteira_como_nos_12():
    """Crítica 19, D44: réplica sem uma classe só nos dias de baixa sai das três medidas, também da AB-alta, como nos
    12. Com a linha de base que prevê sempre "não sobe" (AB = 50% em toda réplica com as duas classes), a diferença é a
    medida do modelo menos 0,5 (no d, menos 0): os limites são os de `intervalo.intervalos` deslocados."""
    linhas, gerador = _linhas()
    baixa = linhas[ESTADO] == "baixa"
    linhas.loc[baixa, "rotulo"] = 0
    linhas.loc[baixa[baixa].index[0], "rotulo"] = 1  # um só "sobe" nos dias de baixa
    teste = _modelo(linhas, gerador)
    base = _linha_de_base(linhas, gerador)
    base["escore"] = 0.2
    base["previsao"] = 0
    valores = _valores(B=200)
    tabela = diferenca.intervalos_das_diferencas(teste, base, ["logistica"], ESTADO, valores)
    doze, replicas = intervalo.intervalos(contagens_por_semente(teste, ESTADO), valores)
    assert 0 < replicas.iloc[0]["descartadas"] < 200  # há réplicas sem a classe só nos dias de baixa
    for corte in ("limiar", "taxa_global"):
        parte = tabela[tabela["linha_de_base"] == f"linha_base_{corte}"].set_index("medida")
        for medida, deslocamento in (("ab_alta", 0.5), ("ab_baixa", 0.5), ("d", 0.0)):
            linha = doze[doze["medida"] == medida].iloc[0]
            esperado = [linha["inferior"] - deslocamento, linha["superior"] - deslocamento]
            assert [parte.loc[medida, "inferior"], parte.loc[medida, "superior"]] == pytest.approx(esperado, abs=1e-12)
            assert parte.loc[medida, "validas"] == linha["validas"]


@pytest.mark.rf("RF39")
def test_a4_a_diferenca_nao_altera_as_previsoes_que_recebe():
    """Crítica 19, A4: os 12 e o desfecho vêm antes e não leem a diferença; e ela não muda `teste` nem `base`."""
    _, teste, base = _caso()
    antes_teste, antes_base = teste.copy(deep=True), base.copy(deep=True)
    diferenca.intervalos_das_diferencas(teste, base, ["logistica", "arvore"], ESTADO, _valores(B=20))
    pd.testing.assert_frame_equal(teste, antes_teste)
    pd.testing.assert_frame_equal(base, antes_base)
