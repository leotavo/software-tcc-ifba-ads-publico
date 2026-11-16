"""RF07, RF32, T3 e T6: atributos causais, sem unidade de preço e iguais depois de um evento posterior."""

import numpy as np
import pandas as pd
import pytest

from avaliacao import manifesto
from avaliacao.atributos import arredondar, calcular, colunas
from avaliacao.eventos import ajustar

ATRIBUTOS = manifesto.carregar()["atributos"]
COLUNAS = colunas(ATRIBUTOS)


def _serie(ativo: str, fechamento, inicio: str = "2010-01-04") -> pd.DataFrame:
    fechamento = np.asarray(fechamento, dtype=float)
    datas = pd.bdate_range(inicio, periods=len(fechamento))
    return pd.DataFrame({"ativo": ativo, "data": datas, "abertura": fechamento, "fechamento": fechamento})


def _passeio(n: int, semente: int) -> np.ndarray:
    gerador = np.random.default_rng(semente)
    return 20 * np.exp(np.cumsum(gerador.normal(0, 0.02, n)))


@pytest.fixture(scope="module")
def painel():
    """Dois ativos; o segundo começa 300 pregões depois, como a ABEV3."""
    lren = _serie("LREN3", _passeio(500, 1))
    abev = _serie("ABEV3", _passeio(200, 2), inicio=str(lren["data"].iloc[300].date()))
    return pd.concat([lren, abev], ignore_index=True)


@pytest.mark.rf("RF07", "RF32")
def test_sete_atributos_sem_o_codigo_do_ativo():
    assert COLUNAS == [
        "media_simples_5",
        "media_simples_20",
        "media_exponencial_5",
        "media_exponencial_20",
        "macd",
        "sinal",
        "rsi",
    ]
    assert "ativo" not in COLUNAS


@pytest.mark.rf("RF07")
def test_valores_conhecidos_de_media_simples_e_rsi():
    # Fechamentos 1 a 25: média simples de 5 no último dia = 23; todas as diferenças são altas, RSI = 100.
    matriz = calcular(_serie("LREN3", np.arange(1, 26)), ATRIBUTOS)
    assert matriz["media_simples_5"].iloc[-1] == pytest.approx(25 / 23 - 1, rel=1e-15)
    assert matriz["media_simples_20"].iloc[-1] == pytest.approx(25 / 15.5 - 1, rel=1e-15)
    assert matriz["rsi"].iloc[14:].eq(ATRIBUTOS["rsi_sem_baixa"]).all()
    # 14 diferenças alternando +1 e -0,5: média das altas 0,5, das baixas 0,25, RS = 2, RSI = 100 - 100 / 3.
    alternado = np.cumsum([10.0] + [1.0, -0.5] * 7)
    assert calcular(_serie("LREN3", alternado), ATRIBUTOS)["rsi"].iloc[-1] == pytest.approx(200 / 3, rel=1e-12)


@pytest.mark.rf("RF07")
def test_serie_parada_da_atributos_nulos_e_rsi_sem_movimento():
    matriz = calcular(_serie("LREN3", [10.0] * 40), ATRIBUTOS)
    depois = matriz[~matriz["aquecimento"]]
    assert (depois[COLUNAS[:-1]] == 0).all().all()
    assert depois["rsi"].eq(ATRIBUTOS["rsi_sem_movimento"]).all()


@pytest.mark.rf("RF07")
def test_media_exponencial_e_macd_pela_soma_ponderada_explicita():
    # Conferência independente do pandas: média com pesos (1 - alfa)^i sobre todos os fechamentos até o dia,
    # alfa = 2 / (span + 1), normalizada pela soma dos pesos (adjust=True).
    fechamento = _passeio(60, 3)

    def exponencial(x, span):
        pesos = (1 - 2 / (span + 1)) ** np.arange(len(x))[::-1]
        return (pesos * x).sum() / pesos.sum()

    matriz = calcular(_serie("LREN3", fechamento), ATRIBUTOS)
    ultimo = fechamento[-1]
    assert matriz["media_exponencial_20"].iloc[-1] == pytest.approx(ultimo / exponencial(fechamento, 20) - 1, rel=1e-12)
    curta, longa, sinal = ATRIBUTOS["macd"]
    macd = [exponencial(fechamento[: i + 1], curta) - exponencial(fechamento[: i + 1], longa) for i in range(60)]
    assert matriz["macd"].iloc[-1] == pytest.approx(macd[-1] / ultimo, rel=1e-12)
    assert matriz["sinal"].iloc[-1] == pytest.approx(exponencial(np.array(macd), sinal) / ultimo, rel=1e-12)


@pytest.mark.rf("RF07")
def test_nenhum_atributo_tem_unidade_de_preco(painel):
    escalado = painel.assign(fechamento=painel["fechamento"] * 37.5)
    # Tolerância absoluta para o MACD, diferença de duas médias quase iguais: o arredondamento fica perto de 1e-15.
    obtido, esperado = calcular(escalado, ATRIBUTOS)[COLUNAS], calcular(painel, ATRIBUTOS)[COLUNAS]
    np.testing.assert_allclose(obtido, esperado, rtol=1e-9, atol=1e-12)


@pytest.mark.rf("RF07", "RF12")
def test_aquecimento_de_34_pregoes_por_ativo_e_nada_vazio_depois(painel):
    matriz = calcular(painel, ATRIBUTOS)
    for _, linhas in matriz.groupby(painel["ativo"]):
        assert linhas["aquecimento"].tolist() == [True] * 34 + [False] * (len(linhas) - 34)
    assert matriz.loc[~matriz["aquecimento"], COLUNAS].notna().all().all()


@pytest.mark.rf("RF07")
def test_fechamento_ausente_ou_datas_fora_de_ordem_param_a_execucao(painel):
    with pytest.raises(ValueError, match="ausente"):
        calcular(painel.assign(fechamento=painel["fechamento"].where(painel.index != 40)), ATRIBUTOS)
    with pytest.raises(ValueError, match="crescentes"):
        calcular(painel.iloc[::-1], ATRIBUTOS)


@pytest.mark.rf("RF07")
def test_t3_truncar_em_t_nao_muda_os_atributos_de_t(painel):
    completa = calcular(painel, ATRIBUTOS)
    for corte in [0, 1, 19, 33, 34, 120, 299, 300, 301, 450]:
        data = painel.loc[corte, "data"]
        truncado = painel[painel["data"] <= data]
        pd.testing.assert_frame_equal(calcular(truncado, ATRIBUTOS), completa.loc[truncado.index], check_exact=True)


@pytest.mark.rf("RF02", "RF07")
def test_t6_evento_posterior_nao_muda_atributos_de_dias_anteriores():
    # Dois eventos plantados: um provento (fator 0,97) e um desdobramento de 1 para 5. Para cada evento, a série
    # ajustada por todos e a ajustada só pelos anteriores a ele dão os mesmos atributos até o último dia "com".
    serie = _serie("LREN3", _passeio(400, 4))
    tabela = pd.DataFrame({"data_com": serie["data"].iloc[[150, 260]].to_numpy(), "fator": [0.97, 0.2]})
    todos = calcular(ajustar(serie, tabela), ATRIBUTOS)[COLUNAS]
    for k, data_com in enumerate(tabela["data_com"]):
        anteriores = calcular(ajustar(serie, tabela.iloc[:k]), ATRIBUTOS)[COLUNAS]
        ate = serie["data"] <= data_com
        np.testing.assert_allclose(todos[ate], anteriores[ate], rtol=1e-9, atol=1e-12)
        assert not np.allclose(todos[~ate], anteriores[~ate], rtol=1e-9, atol=1e-12)  # depois do evento, muda


@pytest.mark.rf("RF07", "RNF1")
def test_v2_arredonda_cada_atributo_a_12_algarismos_significativos():
    # Pacote 16 (V2 e G9, decisão do autor de 13/11/2026): o decimal mais próximo com 12 algarismos significativos,
    # lido de volta como float; relativo, com o mesmo efeito nas razões (1e-3 a 1e-1) e no RSI (0 a 100).
    tabela = pd.DataFrame(
        {
            "razao": [0.123456789012345, -0.00123456789012345, 0.0, -0.0, np.nan],
            "rsi": [99.99999999999949, 50.0, 12.3456789012349, 1e-300, 100.0],
        },
        index=[10, 11, 12, 13, 14],
    )
    feito = arredondar(tabela, 12)
    assert list(feito.columns) == ["razao", "rsi"] and list(feito.index) == [10, 11, 12, 13, 14]
    assert feito["razao"].iloc[:4].tolist() == [0.123456789012, -0.00123456789012, 0.0, 0.0]
    assert np.signbit(feito["razao"].iloc[3]) and np.isnan(feito["razao"].iloc[4])  # -0,0 e NaN ficam
    assert feito["rsi"].tolist() == [100.0, 50.0, 12.3456789012, 1e-300, 100.0]
    gerador = np.random.default_rng(0)
    aleatoria = pd.DataFrame(gerador.normal(0, 1, (300, 3)) * 10.0 ** gerador.integers(-4, 3, (300, 3)))
    referencia = aleatoria.map(lambda x: float(f"{x:.11e}"))
    pd.testing.assert_frame_equal(arredondar(aleatoria, 12), referencia, check_exact=True)
    assert ((arredondar(aleatoria, 12) - aleatoria).abs() <= 5e-12 * aleatoria.abs()).all().all()
    pd.testing.assert_frame_equal(arredondar(arredondar(aleatoria, 12), 12), arredondar(aleatoria, 12))  # idempotente
    assert (arredondar(aleatoria, 12) != aleatoria).any().any()  # arredonda de fato
    for ruim in (0, 18, 12.0, True, "12"):
        with pytest.raises(ValueError, match="algarismos"):
            arredondar(tabela, ruim)


@pytest.mark.rf("RF07")
def test_v2_perturbacao_relativa_de_1e_14_some_no_arredondamento():
    # G9: a escolha do GB mudava com perturbação relativa de 1e-14 (crítica do pacote 8, A1). Longe da metade da
    # última casa, a perturbação some; perto dela, ainda pode virar (INFERÊNCIA do plano, §13.5): o teste conta.
    gerador = np.random.default_rng(1)
    base = pd.DataFrame(gerador.uniform(-0.1, 0.1, (2000, 4)))
    perturbada = base * (1 + 1e-14 * gerador.uniform(-1, 1, base.shape))
    mudaram = (arredondar(base, 12) != arredondar(perturbada, 12)).to_numpy().sum()
    assert mudaram < 0.01 * base.size  # cerca de 1e-14 / 1e-12 = 1% no pior caso; aqui, bem menos
    assert (base != perturbada).to_numpy().sum() > 0.9 * base.size
