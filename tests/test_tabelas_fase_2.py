"""Pacote 9: tabela da medida dos quatro modelos sem intervalo, tabela por ativo, nota de precisão e *recall*, AB por
janela, verificações descritivas (RF23, RF24, RF39, RF40) e a linha de base por ativo.

Previsões sintéticas com valores conhecidos por construção; a linha de base roda sobre um painel sintético de dois
ativos com taxa-base diferente no treino.
"""

import numpy as np
import pandas as pd
import pytest

from avaliacao import manifesto
from avaliacao.execucao import (
    LINHA_DE_BASE,
    conferir_escolhas_da_tag,
    previsoes_da_linha_de_base,
    previsoes_de_teste_dos_modelos,
)
from avaliacao.medida import (
    ab_por_janela,
    acuracia_balanceada,
    auc,
    medida_do_modelo,
    medida_por_estado,
    nota_precisao_recall,
    precisao_recall,
    tabela_por_ativo,
    verificacoes,
)
from avaliacao.saidas import COLUNAS_TABELA, tabela_medida

VALORES = manifesto.carregar()


def _bloco(modelo, janela, ativo, semente, certos_alta, certos_baixa, n=20, semente_manifesto="igual"):
    """2n linhas: n de alta e n de baixa, cada tipo com n/2 de cada classe; `certos_*` acertos por classe (de n/2)."""
    metade = n // 2
    partes = []
    for estado, certos in (("alta", certos_alta), ("baixa", certos_baixa)):
        rotulo = [0] * metade + [1] * metade
        previsao = [0] * certos + [1] * (metade - certos) + [1] * certos + [0] * (metade - certos)
        partes.append(
            pd.DataFrame(
                {
                    "data": [
                        f"2015-{1 if estado == 'alta' else 2:02d}-{2 + i:02d}" for i in range(n)
                    ],  # um tipo por data
                    "janela": janela,
                    "ativo": ativo,
                    "modelo": modelo,
                    "semente": pd.array([semente] * n, dtype="Int64"),
                    "semente_manifesto": pd.array(
                        [semente if semente_manifesto == "igual" else semente_manifesto] * n, dtype="Int64"
                    ),
                    "rotulo": rotulo,
                    "estado_200": estado,
                    "escore": np.linspace(0.1, 0.9, n),
                    "previsao": previsao,
                }
            )
        )
    return pd.concat(partes, ignore_index=True)


@pytest.mark.rf("RF14", "RF15", "RF16")
def test_medida_do_modelo_e_a_media_das_sementes_com_amplitude_e_dp_de_d():
    # semente 0: alta 6/10, baixa 8/10 -> d = 0,2; semente 1: alta 6/10, baixa 6/10 -> d = 0
    partes = [_bloco("arvore", "J00", "LREN3", 0, 6, 8), _bloco("arvore", "J00", "LREN3", 1, 6, 6)]
    linha = medida_do_modelo(pd.concat(partes, ignore_index=True), "estado_200")
    assert linha["ab_alta"] == pytest.approx(0.6)
    assert linha["ab_baixa"] == pytest.approx(0.7)
    assert linha["d"] == pytest.approx(0.1)
    assert linha["distancia_50_baixa"] == pytest.approx(0.2)
    assert linha["d_amplitude_sementes"] == pytest.approx(0.2)
    assert linha["d_dp_sementes"] == pytest.approx(0.02**0.5)  # amostral (A3): desvios de ±0,1, soma 0,02, n − 1 = 1
    assert linha["ativo_dias_alta"] == 20 and linha["taxa_base_baixa"] == 0.5


@pytest.mark.rf("RF14", "RF16")
def test_modelo_sem_semente_deixa_amplitude_e_dp_vazios_e_a_tabela_aceita_os_dois():
    sem = medida_do_modelo(_bloco("logistica", "J00", "LREN3", None, 7, 7), "estado_200")
    assert sem["d_amplitude_sementes"] == "" and sem["d_dp_sementes"] == ""
    com = medida_do_modelo(
        pd.concat([_bloco("arvore", "J00", "LREN3", s, 6, 8 - s) for s in (0, 1)], ignore_index=True), "estado_200"
    )
    tabela = tabela_medida(
        [
            {"modelo": "logistica", "ativos": 7, "configuracao": "C=0.01", **sem},
            {"modelo": "arvore", "ativos": 7, "configuracao": "max_depth=8", **com},
        ]
    )
    assert list(tabela.columns) == COLUNAS_TABELA
    assert tabela.loc[0, "d_dp_sementes"] == "" and tabela.loc[1, "d_dp_sementes"] == pytest.approx(0.005**0.5)


@pytest.mark.rf("RF14")
def test_sementes_com_linhas_diferentes_ou_semente_parcial_param():
    a = _bloco("arvore", "J00", "LREN3", 0, 6, 6)
    b = _bloco("arvore", "J00", "LREN3", 1, 6, 6)
    b.loc[0, "rotulo"] = 1
    with pytest.raises(ValueError, match="linhas diferentes"):
        medida_do_modelo(pd.concat([a, b], ignore_index=True), "estado_200")
    c = _bloco("arvore", "J00", "LREN3", 1, 6, 6)
    c["semente"] = c["semente_manifesto"] = pd.array([None] * len(c), dtype="Int64")
    with pytest.raises(ValueError, match="parcialmente vazia"):
        medida_do_modelo(pd.concat([a, c], ignore_index=True), "estado_200")


@pytest.mark.rf("RF17")
def test_tabela_por_ativo_da_d_de_cada_ativo_e_nan_com_motivo_quando_falta_classe():
    lren = _bloco("logistica", "J00", "LREN3", None, 8, 6)  # alta 0,8; baixa 0,6; d = -0,2
    petr = _bloco("logistica", "J00", "PETR4", None, 5, 5)
    petr.loc[petr["estado_200"] == "alta", "rotulo"] = 1  # alta só com "sobe": AB indefinida
    tabela = tabela_por_ativo(pd.concat([lren, petr], ignore_index=True), "estado_200").set_index("ativo")
    assert tabela.loc["LREN3", "d"] == pytest.approx(-0.2) and tabela.loc["LREN3", "motivo"] == ""
    assert np.isnan(tabela.loc["PETR4", "d"]) and "indefinida" in tabela.loc["PETR4", "motivo"]
    assert tabela.loc["PETR4", "taxa_base_alta"] == 1.0 and tabela.loc["PETR4", "ativo_dias_baixa"] == 20


@pytest.mark.rf("RF27")
def test_ab_por_janela_da_a_ab_global_e_a_de_cada_tipo_de_dia():
    j0 = _bloco("logistica", "J00", "LREN3", None, 8, 6)
    j1 = _bloco("logistica", "J01", "LREN3", None, 5, 9)
    j1.loc[j1["estado_200"] == "baixa", "rotulo"] = 0  # baixa só com "não sobe" na J01
    tabela = ab_por_janela(pd.concat([j0, j1], ignore_index=True), "estado_200").set_index("janela")
    assert tabela.loc["J00", "ab_alta"] == pytest.approx(0.8) and tabela.loc["J00", "ab_baixa"] == pytest.approx(0.6)
    assert tabela.loc["J00", "ab"] == pytest.approx(acuracia_balanceada(j0["rotulo"], j0["previsao"]))
    assert np.isnan(tabela.loc["J01", "ab_baixa"]) and tabela.loc["J01", "motivo"].startswith("baixa")
    assert tabela.loc["J01", "ab_alta"] == pytest.approx(0.5)


@pytest.mark.rf("RF18")
def test_precisao_e_recall_de_sobe_com_valores_conhecidos():
    assert precisao_recall([1, 1, 0, 0], [1, 0, 1, 0]) == {"precisao": 0.5, "recall": 0.5}
    assert precisao_recall([1, 1, 1, 0], [1, 1, 0, 0]) == {"precisao": 1.0, "recall": pytest.approx(2 / 3)}
    nenhum = precisao_recall([1, 0], [0, 0])
    assert np.isnan(nenhum["precisao"]) and nenhum["recall"] == 0.0


@pytest.mark.rf("RF18")
def test_nota_traz_todos_e_cada_tipo_de_dia_com_a_taxa_base():
    bloco = _bloco("logistica", "J00", "LREN3", None, 8, 6)
    nota = nota_precisao_recall(bloco, "estado_200").set_index("recorte")
    # alta: 8 de 10 "sobe" previstos certos, 2 "não sobe" previstos "sobe" -> precisão 0,8, recall 0,8
    assert nota.loc["alta", "precisao"] == pytest.approx(0.8) and nota.loc["alta", "recall"] == pytest.approx(0.8)
    assert nota.loc["todos", "recall"] == pytest.approx(0.7) and nota.loc["todos", "taxa_base"] == 0.5
    assert nota.loc["todos", "ativo_dias"] == 40


@pytest.mark.rf("RF40")
def test_auc_pela_estatistica_de_mann_whitney():
    assert auc([0, 0, 1, 1], [0.1, 0.4, 0.35, 0.8]) == pytest.approx(0.75)
    assert auc([0, 1], [0.5, 0.5]) == pytest.approx(0.5)  # empate vale meio
    assert auc([0, 0, 1], [0.9, 0.8, 0.1]) == 0.0
    with pytest.raises(ValueError, match="AUC indefinida"):
        auc([1, 1], [0.2, 0.3])


def _selecao():
    linhas = []
    for modelo, grade, escolhida, pelos_tipos in (
        ("logistica", [0.01, 0.1, 1.0], 0.01, 0.1),
        ("arvore", [3, 5, 8], 8, 8),
    ):
        for valor in grade:
            linhas.append(
                {
                    "modelo": modelo,
                    "valor": valor,
                    "escolhida": valor == escolhida,
                    "escolhida_tipos": valor == pelos_tipos,
                    "motivo": "",
                }
            )
    tabela = pd.DataFrame(linhas)
    tabela["valor"] = pd.Series([linha["valor"] for linha in linhas], dtype=object)  # como em selecionar_modelos
    return tabela


@pytest.mark.rf("RF23", "RF24", "RF39", "RF40")
def test_verificacoes_em_formato_longo():
    lren = _bloco("logistica", "J00", "LREN3", None, 8, 6)
    lren.loc[[0, 1], "previsao"] = 1  # dois "não sobe" de alta previstos "sobe": taxa prevista diferente da taxa-base
    bova = _bloco("logistica", "J00", "BOVA11", None, 2, 9)
    arvore = pd.concat([_bloco("arvore", "J00", a, s, 6, 6) for s in (0, 1) for a in ("LREN3", "BOVA11")])
    teste = pd.concat([lren, bova, arvore], ignore_index=True)
    limiar = _bloco(LINHA_DE_BASE, "J00", "LREN3", None, 5, 7).assign(parametro="limiar", valor=0.5)
    global_ = _bloco(LINHA_DE_BASE, "J00", "LREN3", None, 9, 4).assign(parametro="taxa_global", valor=0.44)
    base = pd.concat([limiar, global_], ignore_index=True)
    selecao = _selecao()
    selecao["valor"] = pd.Series([np.float64(v) for v in selecao["valor"]], dtype=object)  # A6: tipo do NumPy
    tabela = verificacoes(teste, base, selecao, "estado_200", "BOVA11")
    chave = tabela.set_index(["verificacao", "modelo", "medida", "estado"])["valor"]
    sem_bova = medida_por_estado(lren, "estado_200")
    assert chave[("RF23", "logistica", "d", "")] == pytest.approx(sem_bova["d"])  # só a LREN3
    assert chave[("RF23", "logistica", "ab", "alta")] == pytest.approx(0.7)
    assert chave[("RF24", "logistica", "escolha_pelos_tipos", "")] == "0.1"  # e não np.float64(0.1)
    notas = tabela[tabela["verificacao"] == "RF24"].set_index("modelo")["nota"]
    assert notas["logistica"] == "escolhida 0.01; outra configuracao"
    assert notas["arvore"] == "escolhida 8.0; mesma configuracao"  # np.float64(8) volta como 8.0 do Python
    assert chave[("RF39", f"{LINHA_DE_BASE}_limiar", "d", "")] == pytest.approx(0.2)
    assert chave[("RF39", f"{LINHA_DE_BASE}_taxa_global", "d", "")] == pytest.approx(-0.5)
    assert chave[("RF39", LINHA_DE_BASE, "auc", "alta")] == pytest.approx(
        auc(limiar.loc[limiar["estado_200"] == "alta", "rotulo"], limiar.loc[limiar["estado_200"] == "alta", "escore"])
    )
    alta = pd.concat([lren, bova])
    alta = alta[alta["estado_200"] == "alta"]
    taxa = chave[("RF40", "logistica", "taxa_sobe_prevista", "alta")]
    assert taxa == pytest.approx(alta["previsao"].mean()) and taxa != pytest.approx(alta["rotulo"].mean())
    assert chave[("RF40", "logistica", "auc", "alta")] == pytest.approx(auc(alta["rotulo"], alta["escore"]))
    assert set(tabela["verificacao"]) == {"RF23", "RF24", "RF39", "RF40"}


def _painel_dois_ativos():
    """Dois ativos de 2013 a 2015: A com "sobe" em 3 de 4 dias, B em 1 de 4; estado alternando por dia."""
    datas = pd.bdate_range("2013-01-01", "2015-12-31")
    partes = []
    for ativo, padrao in (("A", [1, 1, 1, 0]), ("B", [1, 0, 0, 0])):
        n = len(datas)
        partes.append(
            pd.DataFrame(
                {
                    "ativo": ativo,
                    "data": datas,
                    "fim_rotulo": datas + pd.Timedelta(days=7),
                    "rotulo": [float(padrao[i % 4]) for i in range(n)],
                    "aquecimento": False,
                    **{c: ["alta" if i % 2 else "baixa" for i in range(n)] for c in ("estado_200", "estado_100")},
                    "estado_250": "alta",
                }
            )
        )
    return pd.concat(partes, ignore_index=True)


def _valores_curtos():
    curtos = {**VALORES, "periodos": {**VALORES["periodos"], "ano_fim": 2015}}
    return curtos


@pytest.mark.rf("RF39")
def test_linha_de_base_preve_pela_taxa_do_ativo_no_treino_e_passa_de_50_na_matriz_conjunta():
    painel = _painel_dois_ativos()
    valores = _valores_curtos()
    base = previsoes_da_linha_de_base(painel, valores, {"eventos_sha256": "e"})
    assert set(base["janela"]) == {"J00", "J01"} and set(base["modelo"]) == {LINHA_DE_BASE}
    assert list(dict.fromkeys(base["parametro"])) == ["limiar", "taxa_global"]
    treino = painel[(painel["data"] < "2015-01-01") & (painel["fim_rotulo"] < "2015-01-01")]
    for corte, corte_esperado in (("limiar", 0.5), ("taxa_global", treino["rotulo"].mean())):
        j0 = base[(base["janela"] == "J00") & (base["parametro"] == corte)]
        assert (j0["valor"] == corte_esperado).all()
        for ativo in ("A", "B"):
            taxa = treino.loc[treino["ativo"] == ativo, "rotulo"].mean()
            do_ativo = j0[j0["ativo"] == ativo]
            assert (do_ativo["escore"] == taxa).all()
            assert (do_ativo["previsao"] == int(taxa > corte_esperado)).all()
    # Em cada ativo, previsão constante (AB 0,5); juntos, a diferença de taxa-base dá AB acima de 50%.
    limiar = base[base["parametro"] == "limiar"]
    assert acuracia_balanceada(limiar["rotulo"], limiar["previsao"]) > 0.7
    assert medida_por_estado(limiar, "estado_200")["ab_alta"] > 0.5


@pytest.mark.rf("RF39")
def test_a6_linha_de_base_corta_estrito_e_tira_o_aquecimento_do_treino():
    """Taxa exatamente 0,5 no treino não prevê "sobe" (corte estrito); linha de aquecimento do treino não conta."""
    painel = _painel_dois_ativos()
    treino_a = painel.index[
        (painel["ativo"] == "A") & (painel["data"] < "2015-01-01") & (painel["fim_rotulo"] < "2015-01-01")
    ]
    if len(treino_a) % 2:  # número par de linhas no treino, metade "sobe": taxa exatamente 0,5
        painel.loc[treino_a[0], "aquecimento"] = True
        treino_a = treino_a[1:]
    painel.loc[treino_a, "rotulo"] = [1.0] * (len(treino_a) // 2) + [0.0] * (len(treino_a) // 2)
    base = previsoes_da_linha_de_base(painel, _valores_curtos(), {})
    a = base[(base["ativo"] == "A") & (base["janela"] == "J00") & (base["parametro"] == "limiar")]
    assert (a["escore"] == 0.5).all() and (a["previsao"] == 0).all()
    # B com aquecimento nos primeiros 100 pregões, todos "sobe": fora do treino, a taxa de B não muda.
    com_aquecimento = _painel_dois_ativos()
    primeiros = com_aquecimento.index[com_aquecimento["ativo"] == "B"][:100]
    antes = previsoes_da_linha_de_base(com_aquecimento, _valores_curtos(), {})
    com_aquecimento.loc[primeiros, "aquecimento"] = True
    com_aquecimento.loc[primeiros, "rotulo"] = 1.0
    depois = previsoes_da_linha_de_base(com_aquecimento, _valores_curtos(), {})
    sem = _painel_dois_ativos().drop(index=primeiros)
    sem_aquecimento = previsoes_da_linha_de_base(sem.reset_index(drop=True), _valores_curtos(), {})
    escore_b = depois.loc[depois["ativo"] == "B", "escore"].reset_index(drop=True)
    assert escore_b.equals(sem_aquecimento.loc[sem_aquecimento["ativo"] == "B", "escore"].reset_index(drop=True))
    assert not escore_b.equals(antes.loc[antes["ativo"] == "B", "escore"].reset_index(drop=True))


@pytest.mark.rf("RF39")
def test_linha_de_base_purga_o_treino_e_para_com_ativo_sem_treino():
    painel = _painel_dois_ativos()
    # Linhas de A no fim de 2014 com fim de rótulo dentro da J00: a purga as tira; viradas para 0, não mudam a taxa.
    perto = (painel["ativo"] == "A") & (painel["data"] >= "2014-12-26") & (painel["data"] < "2015-01-01")
    antes = previsoes_da_linha_de_base(painel, _valores_curtos(), {})
    painel.loc[perto, "rotulo"] = 0.0
    depois = previsoes_da_linha_de_base(painel, _valores_curtos(), {})
    j0 = (antes["janela"] == "J00") & (antes["data"] < "2015-01-26")  # dias cujo rótulo não foi tocado
    assert antes.loc[j0, "escore"].equals(depois.loc[j0, "escore"])
    novo = painel[painel["ativo"] == "B"].assign(ativo="C")
    novo = novo[novo["data"] >= "2015-01-01"]
    with pytest.raises(RuntimeError, match="sem linha no treino"):
        previsoes_da_linha_de_base(pd.concat([painel, novo], ignore_index=True), _valores_curtos(), {})


@pytest.mark.rf("RF13", "RNF7")
def test_conferencia_das_escolhas_contra_a_tag():
    campos = {"logistica": "0.01", "arvore": "8", "selecao_sha256": "s", "atributos_sha256": "a", "tentativas": "12"}
    escolhas = {"logistica": 0.01, "arvore": 8}
    conferir_escolhas_da_tag(campos, escolhas, "s", "a", 12)
    for mudanca in (
        {"escolhas": {"logistica": 0.1, "arvore": 8}},
        {"escolhas": {"logistica": 0.01, "arvore": 8.0}},  # 8.0 não é o 8 da grade
        {"selecao": "x"},
        {"atributos": "x"},
        {"tentativas": 11},
    ):
        argumentos = {"escolhas": escolhas, "selecao": "s", "atributos": "a", "tentativas": 12} | mudanca
        with pytest.raises(RuntimeError, match="difere da registrada na tag"):
            conferir_escolhas_da_tag(campos, *argumentos.values())


@pytest.mark.rf("RF33")
def test_previsoes_dos_quatro_na_ordem_do_manifesto_e_com_o_mesmo_aquecimento(monkeypatch):
    from avaliacao import execucao

    chamadas = []

    def do_modelo(painel, modelo, valor, valores, referencias):
        chamadas.append((modelo, valor))
        return pd.DataFrame({"modelo": [modelo]}), {"J00": {"treino": 1, "avaliacao": 0}}

    monkeypatch.setattr(execucao, "previsoes_de_teste_do_modelo", do_modelo)
    escolhas = {"logistica": 0.01, "arvore": 8, "random_forest": 50, "hist_gradient_boosting": 50}
    previsoes, fora = previsoes_de_teste_dos_modelos("painel", escolhas, VALORES, {})
    assert chamadas == list(escolhas.items()) and list(previsoes["modelo"]) == list(escolhas)
    assert fora == {"J00": {"treino": 1, "avaliacao": 0}}
    with pytest.raises(ValueError, match="escolhas para"):
        previsoes_de_teste_dos_modelos("painel", dict(reversed(escolhas.items())), VALORES, {})


def _deslocado(modelo, janelas=("J00", "J01"), ativos=("LREN3",), certos=lambda k: 5 + k % 3, deslocadas=False):
    """Previsões de um modelo com sementes como no fluxo real (`sementes_do_corte`: desde o pacote 16, a execução k usa
    a semente k em toda janela, G1). Com `deslocadas`, a regra até a -v1 (k + índice da janela, A1): a medida segue
    agrupando pela semente do manifesto, e a conferência das sementes passa a recusar."""
    from avaliacao.modelos import sementes_do_corte

    partes = []
    for janela in janelas:
        indice = int(janela[1:])
        sementes = sementes_do_corte(modelo, VALORES, indice)
        if deslocadas:
            sementes = [k + indice for k in VALORES["sementes"]["modelos"]]
        for k, semente in zip(VALORES["sementes"]["modelos"], sementes, strict=True):
            for ativo in ativos:
                partes.append(_bloco(modelo, janela, ativo, semente, certos(k), 7, semente_manifesto=k))
    return pd.concat(partes, ignore_index=True)


@pytest.mark.rf("RF14", "RF16", "RF17", "RF27")
def test_a1_sementes_deslocadas_por_janela_agrupam_pela_do_manifesto():
    from avaliacao.medida import conferir_sementes_do_teste, contagens_por_semente

    previsoes = _deslocado("arvore", ativos=("LREN3", "PETR4"), deslocadas=True)
    linha = medida_do_modelo(previsoes, "estado_200")
    esperada = np.mean([(5 + k % 3) / 10 for k in VALORES["sementes"]["modelos"]])
    assert linha["ab_alta"] == pytest.approx(esperada) and linha["ativo_dias_alta"] == 80
    with pytest.raises(ValueError, match="diferente da do manifesto"):  # G1 (pacote 16): a regra deslocada saiu
        conferir_sementes_do_teste(previsoes, VALORES)
    conferir_sementes_do_teste(_deslocado("arvore", ativos=("LREN3", "PETR4")), VALORES)
    por_ativo = tabela_por_ativo(previsoes, "estado_200").set_index("ativo")
    assert por_ativo.loc["PETR4", "ab_alta"] == pytest.approx(esperada)  # média das dez, não a primeira (M05)
    janelas = ab_por_janela(previsoes, "estado_200").set_index("janela")
    assert janelas.loc["J01", "ab_alta"] == pytest.approx(esperada)
    global_ = np.mean([(5 + k % 3 + 7) / 20 for k in VALORES["sementes"]["modelos"]])  # alta e baixa juntas
    assert janelas.loc["J01", "ab"] == pytest.approx(global_)  # média das dez, não a primeira (M08)
    assert janelas.loc["J01", "ativo_dias"] == 80  # uma semente, não dez (M07)
    contagens = contagens_por_semente(previsoes.assign(valor=8), "estado_200")
    assert sorted(contagens["semente"].unique()) == VALORES["sementes"]["modelos"]
    # Pela semente do treino, as janelas não têm as mesmas execuções: é o defeito do A1.
    with pytest.raises(ValueError, match="sementes diferentes|linhas diferentes"):
        medida_do_modelo(previsoes.drop(columns="semente_manifesto"), "estado_200")


@pytest.mark.rf("RF14")
def test_a1_conferencia_das_sementes_do_teste_contra_o_manifesto():
    from avaliacao.medida import conferir_sementes_do_teste

    previsoes = _deslocado("random_forest")
    falta = previsoes[~((previsoes["janela"] == "J01") & (previsoes["semente_manifesto"] == 9))]
    with pytest.raises(ValueError, match="sementes do manifesto"):
        conferir_sementes_do_teste(falta, VALORES)
    errado = previsoes.copy()
    errado.loc[errado["janela"] == "J01", "semente"] -= 1
    with pytest.raises(ValueError, match="diferente da do manifesto"):
        conferir_sementes_do_teste(errado, VALORES)
    errado = previsoes.copy()
    errado.loc[errado["janela"] == "J01", "semente"] += 1  # a regra até a -v1 (semente + índice): G1, pacote 16
    with pytest.raises(ValueError, match="diferente da do manifesto"):
        conferir_sementes_do_teste(errado, VALORES)
    logistica = _bloco("logistica", "J00", "LREN3", 3, 5, 5)
    with pytest.raises(ValueError, match="não sorteia"):
        conferir_sementes_do_teste(logistica, VALORES)


@pytest.mark.rf("RF18")
def test_a6_taxa_base_da_nota_e_a_de_cada_tipo_de_dia():
    bloco = _bloco("logistica", "J00", "LREN3", None, 8, 6)
    bloco.loc[(bloco["estado_200"] == "baixa") & (bloco["rotulo"] == 0), "rotulo"] = [1] * 3 + [0] * 7
    nota = nota_precisao_recall(bloco, "estado_200").set_index("recorte")
    assert nota.loc["baixa", "taxa_base"] == pytest.approx(13 / 20)
    assert nota.loc["alta", "taxa_base"] == 0.5 and nota.loc["todos", "taxa_base"] == pytest.approx(23 / 40)


@pytest.mark.rf("RF33", "RF12")
def test_a6_aquecimento_diferente_entre_modelos_para(monkeypatch):
    from avaliacao import execucao

    def do_modelo(painel, modelo, valor, valores, referencias):
        fora = {"J00": {"treino": 1 if modelo == "arvore" else 2, "avaliacao": 0}}
        return pd.DataFrame({"modelo": [modelo]}), fora

    monkeypatch.setattr(execucao, "previsoes_de_teste_do_modelo", do_modelo)
    escolhas = {"logistica": 0.01, "arvore": 8, "random_forest": 50, "hist_gradient_boosting": 50}
    with pytest.raises(RuntimeError, match="aquecimento fora"):
        previsoes_de_teste_dos_modelos("painel", escolhas, VALORES, {})


@pytest.mark.rf("RF05")
def test_a6_saltos_do_painel_conjunto_usam_os_eventos_de_cada_ativo():
    """No dia "ex" de um evento da LREN3, um salto de 40% da ABEV3 é "sem evento": ela não tem evento nesse dia."""
    from avaliacao import manifesto as m
    from avaliacao.eventos import ler_capital
    from avaliacao.execucao import marcar_saltos

    capital = ler_capital(m.RAIZ / VALORES["eventos"]["capital"], "LREN3", VALORES["eventos"]["cisao"])
    ex = capital["data_ex"].iloc[0]
    datas = pd.bdate_range(end=ex, periods=4)
    abev = pd.DataFrame({"ativo": "ABEV3", "data": datas, "abertura": 10.0, "fechamento": 10.0})
    abev.loc[3, "abertura"] = 14.0
    bova = pd.DataFrame({"ativo": "BOVA11", "data": datas, "abertura": 100.0, "fechamento": 100.0})
    marcados = marcar_saltos(pd.concat([abev, bova], ignore_index=True), VALORES)
    assert marcados[["ativo", "motivo"]].values.tolist() == [["ABEV3", "sem evento"]]
