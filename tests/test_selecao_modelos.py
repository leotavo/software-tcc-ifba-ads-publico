"""RF13, RF14, RF24 e RF30 (pacote 8): seleção dos quatro modelos, árvore e RF pela média das dez sementes.

Previsões sintéticas com AB conhecida por construção: 50 dias "não sobe" e 50 "sobe" por bloco, com `certos` acertos
em cada classe, o que dá AB = certos / 50. Os tipos de dia alternam, e cada um fica com as duas classes.
"""

import numpy as np
import pandas as pd
import pytest

from avaliacao import manifesto
from avaliacao.medida import (
    ab_das_contagens,
    ab_das_validacoes,
    acuracia_balanceada,
    contagens_por_semente,
    medida_por_estado,
    selecionar_modelos,
)

VALORES = manifesto.carregar()
TESTE = pd.Timestamp("2015-01-01")
ANOS = VALORES["periodos"]["validacao"]
SEMENTES = VALORES["sementes"]["modelos"]
PARAMETROS = {"logistica": "C", "arvore": "max_depth", "random_forest": "min_samples_leaf"}
PARAMETROS["hist_gradient_boosting"] = "max_iter"


def _bloco(modelo, valor, semente, ano, certos):
    rotulo = [0] * 50 + [1] * 50
    previsao = [0] * certos + [1] * (50 - certos) + [1] * certos + [0] * (50 - certos)
    return pd.DataFrame(
        {
            "data": f"{ano}-06-02",
            "fim_rotulo": f"{ano}-06-09",
            "janela": f"V{ano}",
            "modelo": modelo,
            "parametro": PARAMETROS[modelo],
            "valor": valor,
            "semente": pd.array([semente] * 100, dtype="Int64"),
            "rotulo": rotulo,
            "estado_200": ["alta", "baixa"] * 50,
            "previsao": previsao,
        }
    )


def _modelo(modelo, certos_por_valor):
    """`certos_por_valor`: valor -> acertos por classe (um número, ou uma função da semente)."""
    sementes = SEMENTES if modelo in VALORES["sementes"]["aplica_a"] else [None]
    partes = []
    for valor, certos in certos_por_valor.items():
        for semente in sementes:
            n = certos(semente) if callable(certos) else certos
            partes.extend(_bloco(modelo, valor, semente, ano, n) for ano in ANOS)
    return partes


def _quatro():
    """Logística 0,1; árvore 3 (média 0,6, contra 5, que tem a melhor semente, 0,9); RF 10; GB 50 por empate.

    Árvore: 3 → 30/50 = 0,6 em toda semente; 5 → sementes pares 45/50 = 0,9 e ímpares 10/50 = 0,2, média 0,55;
    8 → 29/50 = 0,58. Pela maior média, 3; pela melhor semente, 5.
    """
    partes = [
        *_modelo("logistica", {0.01: 26, 0.1: 31, 1.0: 30}),
        *_modelo("arvore", {3: 30, 5: lambda s: 45 if s % 2 == 0 else 10, 8: 29}),
        *_modelo("random_forest", {50: 27, 10: lambda s: 28 + (s % 3 == 0), 1: 26}),
        *_modelo("hist_gradient_boosting", {50: 30, 100: 30, 200: 29}),
    ]
    return pd.concat(partes, ignore_index=True)


@pytest.mark.rf("RF13", "RF14", "RF30")
def test_doze_tentativas_e_a_escolha_pela_media_das_sementes():
    selecao, por_semente = selecionar_modelos(_quatro(), VALORES, "estado_200")
    assert len(selecao) == 12  # RF30: a soma das grades
    assert selecao["modelo"].unique().tolist() == list(VALORES["grade"])
    escolhas = dict(selecao.loc[selecao["escolhida"], ["modelo", "valor"]].itertuples(index=False))
    assert escolhas == {"logistica": 0.1, "arvore": 3, "random_forest": 10, "hist_gradient_boosting": 50}
    arvore = selecao[selecao["modelo"] == "arvore"].set_index("valor")["ab"]
    assert arvore.to_dict() == pytest.approx({3: 0.6, 5: 0.55, 8: 0.58})
    rf = selecao[selecao["modelo"] == "random_forest"].set_index("valor")["ab"]
    assert rf[10] == pytest.approx((28 * 6 + 29 * 4) / 10 / 50)  # sementes 0, 3, 6 e 9 com 29 acertos
    sementes_arvore = por_semente[(por_semente["modelo"] == "arvore") & (por_semente["valor"] == 5)]
    assert sementes_arvore["semente"].tolist() == SEMENTES
    assert sementes_arvore["ab"].max() == pytest.approx(0.9)  # a melhor semente não decide
    assert por_semente[por_semente["modelo"] == "logistica"]["semente"].isna().all()
    assert selecao["escolhida_tipos"].sum() == 4


@pytest.mark.rf("RF14")
def test_falta_ou_sobra_de_semente_para():
    previsoes = _quatro()
    sem_uma = previsoes[~((previsoes["modelo"] == "arvore") & (previsoes["semente"] == 9))]
    with pytest.raises(ValueError, match="sementes"):
        selecionar_modelos(sem_uma, VALORES, "estado_200")
    meia = previsoes[
        ~((previsoes["modelo"] == "arvore") & (previsoes["semente"] == 4) & (previsoes["janela"] == "V2014"))
    ]
    with pytest.raises(ValueError, match="semente 4"):
        selecionar_modelos(meia, VALORES, "estado_200")
    com_semente = previsoes.copy()
    com_semente.loc[com_semente["modelo"] == "logistica", "semente"] = 0
    with pytest.raises(ValueError, match="não sorteia"):
        selecionar_modelos(com_semente, VALORES, "estado_200")


@pytest.mark.rf("RF13", "RF30")
def test_falta_de_modelo_ou_de_tentativa_para():
    previsoes = _quatro()
    with pytest.raises(ValueError, match="modelos"):
        selecionar_modelos(previsoes[previsoes["modelo"] != "random_forest"], VALORES, "estado_200")
    sem_tentativa = previsoes[~((previsoes["modelo"] == "hist_gradient_boosting") & (previsoes["valor"] == 200))]
    with pytest.raises(ValueError, match="diferem da grade"):
        selecionar_modelos(sem_tentativa, VALORES, "estado_200")


@pytest.mark.rf("RF13")
def test_t8_vale_para_os_quatro():
    previsoes = _quatro()
    previsoes.loc[previsoes["modelo"] == "random_forest", "fim_rotulo"] = "2015-01-05"
    with pytest.raises(RuntimeError, match="a partir de 2015-01-01"):
        selecionar_modelos(previsoes, VALORES, "estado_200")


@pytest.mark.rf("RF14")
def test_media_das_sementes_igual_a_media_dos_anos_da_media_das_sementes():
    arvore = _quatro().query("modelo == 'arvore'")
    medias = ab_das_validacoes(arvore, "valor", TESTE, ANOS, SEMENTES).set_index("valor")["ab"]
    por_ano = (
        arvore.groupby(["valor", "janela", "semente"])
        .apply(lambda p: acuracia_balanceada(p["rotulo"], p["previsao"]), include_groups=False)
        .groupby(level=[0, 1])
        .mean()
        .groupby(level=0)
        .mean()
    )
    pd.testing.assert_series_equal(medias.sort_index(), por_ano.sort_index(), check_names=False)


@pytest.mark.rf("RF14", "RF15")
def test_contagens_por_semente_reproduzem_a_medida():
    gerador = np.random.default_rng(11)
    n = 600
    previsoes = pd.DataFrame(
        {
            "modelo": "random_forest",
            "valor": 10,
            "semente": pd.array(np.repeat([0, 1, 2], n // 3), dtype="Int64"),
            "data": np.tile(pd.bdate_range("2015-01-01", periods=n // 6).strftime("%Y-%m-%d").repeat(2), 3),
            "estado_200": np.tile(gerador.choice(["alta", "baixa"], n // 3), 3),  # mesmas linhas em toda semente (P3)
            "rotulo": np.tile(gerador.integers(0, 2, n // 3), 3),
            "previsao": gerador.integers(0, 2, n),
        }
    )
    contagens = contagens_por_semente(previsoes, "estado_200")
    assert contagens["total"].sum() == n
    for semente, parte in previsoes.groupby("semente"):
        direto = medida_por_estado(parte, "estado_200")
        das_contagens = ab_das_contagens(contagens[contagens["semente"] == semente])
        assert das_contagens == pytest.approx({k: direto[k] for k in ("ab_alta", "ab_baixa", "d")}, abs=1e-15)
    with pytest.raises(ValueError, match="uma só combinação"):
        ab_das_contagens(contagens)
    gb = previsoes.assign(modelo="hist_gradient_boosting", semente=pd.array([None] * n, dtype="Int64"))
    assert contagens_por_semente(gb, "estado_200")["semente"].isna().all()  # semente vazia não some no groupby


@pytest.mark.rf("RF13")
def test_valor_inteiro_da_grade_continua_inteiro_na_selecao():
    selecao, por_semente = selecionar_modelos(_quatro(), VALORES, "estado_200")
    arvore = selecao[selecao["modelo"] == "arvore"]["valor"].tolist()
    assert arvore == [3, 5, 8] and all(type(v) is int for v in arvore)  # max_depth=3.0 a biblioteca recusa
    assert "3,max_depth" not in selecao.to_csv(index=False) and ",3.0," not in selecao.to_csv(index=False)
    assert all(type(v) is int for v in por_semente[por_semente["modelo"] == "arvore"]["valor"])


@pytest.mark.rf("RF14")
def test_p3_semente_com_linhas_diferentes_para():
    previsoes = _quatro()
    arvore_s3 = previsoes.index[(previsoes["modelo"] == "arvore") & (previsoes["semente"] == 3)]
    sem_linha = previsoes.drop(index=arvore_s3[0])
    with pytest.raises(ValueError, match="semente 3 com linhas diferentes"):
        selecionar_modelos(sem_linha, VALORES, "estado_200")
    trocado = previsoes.copy()
    trocado.loc[arvore_s3[0], "rotulo"] = 1 - trocado.loc[arvore_s3[0], "rotulo"]
    with pytest.raises(ValueError, match="semente 3 com linhas diferentes"):
        selecionar_modelos(trocado, VALORES, "estado_200")


@pytest.mark.rf("RF14")
def test_p3_contagens_param_com_sementes_desalinhadas():
    previsoes = _quatro().query("modelo == 'random_forest'")
    contagens_por_semente(previsoes, "estado_200")  # alinhadas: passa
    with pytest.raises(ValueError, match="linhas diferentes"):
        contagens_por_semente(previsoes.iloc[1:], "estado_200")
