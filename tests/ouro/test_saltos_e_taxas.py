"""Resto do pacote 6 sobre os arquivos reais: alarme de saltos (RF05, T11), R-6 e R-5.

R-6 (grupo 1): maior salto sem evento e menor salto de evento nos preços brutos, contra a saída da cópia fixada do
script de 22/10 (`conta_saltos.saida.txt`, gravada pelo `gerar_ouro.py`). R-5 (grupo 2): a taxa de "sobe" de 28/09
na série bruta, refeita pela cópia fixada, e a recontagem do produto na série ajustada, condição da 3.3.
"""

import re

import pandas as pd
import pytest
from gerar_ouro import PASTA, saida_do_conta_saltos, saltos_dos_sete, series_ajustadas, taxas_por_regime

from avaliacao.eventos import MOTIVO_NAO_REMOVE, MOTIVO_SEM_EVENTO, ajustar, fatores, ler_proventos, saltos_marcados

SEM_EVENTO_MAIOR = ("PETR4", "2020-03-09", -0.2199)  # texto M:28-29: "22%"; ASK de 21/10: +20,2% / -22,0%
CISAO_EQTL3 = ("EQTL3", "2010-08-25", -0.3702)  # o "37%" do texto: é a cisão, não um desdobramento
MENOR_DESDOBRAMENTO = ("TOTS3", "2020-05-04", -0.6664)


@pytest.fixture(scope="module")
def ajustadas(valores, painel_bruto):
    return series_ajustadas(valores, painel_bruto)


@pytest.fixture(scope="module")
def saltos_brutos(valores, painel_bruto, ajustadas):
    """Salto de abertura nos preços brutos, por ativo e data, com o tipo do evento de capital do dia ex, se houver."""
    partes = []
    for ativo, (_, capital) in ajustadas.items():
        serie = painel_bruto[painel_bruto["ativo"] == ativo].reset_index(drop=True)
        tipo = dict(zip(capital["data_ex"], capital["tipo"], strict=True))
        partes.append(
            pd.DataFrame(
                {
                    "ativo": ativo,
                    "data": serie["data"],
                    "salto": serie["abertura"] / serie["fechamento"].shift(1) - 1,
                    "evento": serie["data"].map(tipo),
                }
            ).dropna(subset=["salto"])
        )
    return pd.concat(partes, ignore_index=True)


def _linha(tabela, ativo, data):
    (salto,) = tabela.loc[(tabela["ativo"] == ativo) & (tabela["data"] == pd.Timestamp(data)), "salto"]
    return salto


@pytest.mark.rf("RF05")
def test_r6_maior_salto_sem_evento_e_menores_saltos_de_evento(saltos_brutos, valores):
    sem = saltos_brutos[saltos_brutos["evento"].isna()]
    maior = sem.loc[sem["salto"].abs().idxmax()]
    assert (maior["ativo"], maior["data"]) == (SEM_EVENTO_MAIOR[0], pd.Timestamp(SEM_EVENTO_MAIOR[1]))
    assert maior["salto"] == pytest.approx(SEM_EVENTO_MAIOR[2], abs=5e-5)
    assert _linha(saltos_brutos, *CISAO_EQTL3[:2]) == pytest.approx(CISAO_EQTL3[2], abs=5e-5)
    desdobramentos = saltos_brutos[saltos_brutos["evento"] == "desdobramento"]
    menor = desdobramentos.loc[desdobramentos["salto"].abs().idxmin()]
    assert (menor["ativo"], menor["data"]) == (MENOR_DESDOBRAMENTO[0], pd.Timestamp(MENOR_DESDOBRAMENTO[1]))
    assert menor["salto"] == pytest.approx(MENOR_DESDOBRAMENTO[2], abs=5e-5)
    # Entre 22% e 37% não há dia algum, com ou sem evento (ASK de 21/10): o limite de 30% cai no vão.
    cisao = abs(_linha(saltos_brutos, *CISAO_EQTL3[:2]))
    assert not saltos_brutos["salto"].abs().between(abs(maior["salto"]), cisao, inclusive="neither").any()
    assert abs(maior["salto"]) < valores["eventos"]["limite_salto_alarme"] < cisao


@pytest.mark.rf("RF05")
def test_r6_produto_confere_com_a_saida_do_script_de_22_10(saltos_brutos, valores):
    # Tabela da saída, linha inteira: "| ATIVO | dias | >5% ... >40% | maior salto | menor salto |", com as contagens
    # por limite (|salto| > limite) e os extremos em porcentagem com uma casa; depois, a lista de |salto| >= 15%.
    # Crítica do resto do pacote 6, B5: as contagens >30% e >40% sustentam o limite do alarme.
    # G3 (pacote 16): a saída do oráculo não fica mais no git (saltos datados); roda aqui, sobre os mesmos `dados/`.
    assert not (PASTA / "conta_saltos.saida.txt").exists()
    texto = saida_do_conta_saltos(valores)
    (cabecalho,) = [linha for linha in texto.splitlines() if linha.startswith("| Ativo |")]
    limites = [int(c.strip()[1:-1]) / 100 for c in cabecalho.strip("|").split("|")[2:-2]]
    assert limites == [0.05, 0.08, 0.10, 0.12, 0.15, 0.20, 0.30, 0.40]
    linhas = [linha for linha in texto.splitlines() if re.match(r"^\| [A-Z]{4}\d{1,2} \|", linha)]
    assert len(linhas) == 7
    for linha in linhas:
        ativo, dias, *contagens, maior, menor = (c.strip() for c in linha.strip("|").split("|"))
        do_ativo = saltos_brutos.loc[saltos_brutos["ativo"] == ativo, "salto"]
        esperado = [str(len(do_ativo)), *(str(int((do_ativo.abs() > lim).sum())) for lim in limites)]
        assert [dias, *contagens] == esperado, ativo
        assert (maior, menor) == (f"{do_ativo.max():+.1%}", f"{do_ativo.min():+.1%}"), ativo
    grandes = saltos_brutos[saltos_brutos["salto"].abs() >= 0.15].sort_values(["ativo", "data"])
    lista = [
        f"- {a} {d:%Y%m%d} {s:+.1%}"
        for a, d, s in zip(grandes["ativo"], grandes["data"], grandes["salto"], strict=True)
    ]
    assert [linha for linha in texto.splitlines() if linha.startswith("- ")] == lista
    assert len(lista) == 20


@pytest.mark.rf("RF05")
def test_t11_alarme_vazio_nas_sete_series_ajustadas(valores, ajustadas):
    # Com os 20 eventos conferidos e os proventos, nenhum dia passa de 30%; o maior que sobra é o de -22% da PETR4.
    assert valores["eventos"]["limite_salto_alarme"] == 0.30
    assert saltos_dos_sete(valores, ajustadas).empty
    assert (PASTA / "saltos-marcados.csv").read_text("utf-8").splitlines() == ["ativo,data,motivo"]  # RNF3
    saltos = pd.concat(
        serie.assign(salto=serie["abertura"] / serie["fechamento"].shift(1) - 1) for serie, _ in ajustadas.values()
    ).dropna(subset=["salto"])
    maior = saltos.iloc[saltos["salto"].abs().to_numpy().argmax()]
    assert (maior["ativo"], maior["data"]) == (SEM_EVENTO_MAIOR[0], pd.Timestamp(SEM_EVENTO_MAIOR[1]))
    assert maior["salto"] == pytest.approx(SEM_EVENTO_MAIOR[2], abs=5e-5)


@pytest.mark.rf("RF05")
def test_b1_alarme_da_execucao_sobre_o_painel_real(valores, dados_conferidos, painel_bruto, ajustadas, monkeypatch):
    # Crítica do resto do pacote 6, B1: `marcar_saltos` roda de verdade sobre `montar_painel`, com o manifesto e o
    # `eventos.csv` reais. Vazio no painel conferido, como o dos sete filtrado na LREN3 e no BOVA11; com o desdobramento
    # da LREN3 de 2015 lido como 1 para 4, marca o dia ex: -20,9%, abaixo do limite e acima da tolerância.
    from avaliacao import execucao

    ATE_B1 = pd.Timestamp("2016-01-01")  # corte antes do ajuste: cobre o evento de 2015 e encurta o teste
    # O painel bruto da sessão sai do mesmo `ler_zips`; servi-lo poupa quatro leituras dos 16 ZIPs.
    monkeypatch.setattr(
        execucao, "ler_zips", lambda arquivos, codigos, *_: painel_bruto[painel_bruto["ativo"].isin(codigos)]
    )

    vistos = []
    real_marcados = execucao.saltos_marcados

    def espiao(serie, *args):
        vistos.append(serie["ativo"].iloc[0])
        return real_marcados(serie, *args)

    monkeypatch.setattr(execucao, "saltos_marcados", espiao)
    marcados = execucao.marcar_saltos(execucao.montar_painel(valores, ATE_B1), valores)
    assert vistos == [execucao.ATIVO, "BOVA11"]  # B4: o BOVA11, que define o estado, também passa pelo alarme
    dos_sete = saltos_dos_sete(valores, ajustadas)
    assert marcados.empty and dos_sete[dos_sete["ativo"].isin([execucao.ATIVO, "BOVA11"])].empty

    real = execucao.ler_capital

    def um_para_quatro(caminho, ativo, cisoes=None):
        capital = real(caminho, ativo, cisoes)
        capital.loc[capital["data_com"] == pd.Timestamp("2015-09-23"), "fator"] = 1 / 4
        return capital

    monkeypatch.setattr(execucao, "ler_capital", um_para_quatro)
    errado = execucao.marcar_saltos(execucao.montar_painel(valores, ATE_B1), valores)
    assert errado["ativo"].tolist() == ["LREN3"]
    assert errado["data"].tolist() == [pd.Timestamp("2015-09-24")]
    assert errado["motivo"].tolist() == [MOTIVO_NAO_REMOVE]
    assert errado["salto"].iloc[0] == pytest.approx(-0.2085, abs=5e-4)


@pytest.mark.rf("RF05")
def test_t11_alarme_acusa_evento_retirado_e_fator_errado(valores, painel_bruto, dados_conferidos, ajustadas):
    # Mutação nos dados reais: sem o desdobramento de 2011, a TOTS3 marca -79,8% "sem evento"; com 1 para 2 no lugar de
    # 1 para 5 no desdobramento da EQTL3 de 2019, sobra 0,2013 / 0,5 - 1 = -59,7% "evento nao remove o salto".
    limite = valores["eventos"]["limite_salto_alarme"]
    ev = valores["eventos"]

    def marcados(ativo, capital):
        serie = painel_bruto[painel_bruto["ativo"] == ativo].reset_index(drop=True)
        proventos = ler_proventos(dados_conferidos / valores["dados"]["proventos"], ativo, ev)
        regras = (limite, ev["tolerancia_razao"], ev["cisao_isenta_razao"])
        return saltos_marcados(ajustar(serie, fatores(serie, proventos, capital)), capital, *regras)

    tots3 = ajustadas["TOTS3"][1]
    sem_2011 = marcados("TOTS3", tots3[tots3["data_com"] != pd.Timestamp("2011-03-21")])
    assert sem_2011["data"].tolist() == [pd.Timestamp("2011-03-22")]
    assert sem_2011["motivo"].tolist() == [MOTIVO_SEM_EVENTO]
    assert sem_2011["salto"].iloc[0] == pytest.approx(-0.798, abs=5e-4)

    eqtl3 = ajustadas["EQTL3"][1].copy()
    eqtl3.loc[eqtl3["data_com"] == pd.Timestamp("2019-11-27"), "fator"] = 1 / 2
    errado = marcados("EQTL3", eqtl3)
    assert errado["data"].tolist() == [pd.Timestamp("2019-11-28")]
    assert errado["motivo"].tolist() == [MOTIVO_NAO_REMOVE]
    assert errado["salto"].iloc[0] == pytest.approx(-0.597, abs=5e-3)


@pytest.fixture(scope="module")
def taxas(valores, painel_bruto, ajustadas, original_28_09):
    return taxas_por_regime(valores, painel_bruto, ajustadas, original_28_09)


# Saída de 28/09, linhas 89-95: "em ate 5 dias", alta x baixa, em porcentagem com uma casa.
SAIDA_28_09 = {
    "ABEV3": (30.8, 40.4),
    "BOVA11": (31.5, 47.2),
    "EQTL3": (39.6, 52.5),
    "ITSA4": (38.3, 47.6),
    "LREN3": (50.8, 54.8),
    "PETR4": (48.7, 60.3),
    "TOTS3": (46.9, 54.7),
}


@pytest.mark.rf("RF06")
def test_r5_conta_de_28_09_refeita_sobre_o_leitor_do_produto(taxas):
    # Grupo 2, condição de origem: série bruta com a reescala por salto da própria cópia. Texto D:200-202: "entre 31%
    # e 51% nos dias de alta e entre 40% e 60% nos de baixa".
    bruta = taxas[taxas["serie"] == "bruta_28_09"].set_index("ativo")
    for ativo, (alta, baixa) in SAIDA_28_09.items():
        assert round(100 * bruta.loc[ativo, "taxa_alta"], 1) == alta, ativo
        assert round(100 * bruta.loc[ativo, "taxa_baixa"], 1) == baixa, ativo
    assert (bruta["dias_alta"] == 1890).all() and (bruta["dias_baixa"] == 834).all()
    assert (round(100 * bruta["taxa_alta"].min()), round(100 * bruta["taxa_alta"].max())) == (31, 51)
    assert (round(100 * bruta["taxa_baixa"].min()), round(100 * bruta["taxa_baixa"].max())) == (40, 60)


@pytest.mark.rf("RF06")
def test_r5_recontagem_na_serie_ajustada_muda_a_faixa_dos_dias_de_baixa(taxas):
    # Condição para a 3.3 (grupo 2): com proventos e eventos, a faixa de baixa vai de 40-60% para 41-61% (ABEV3 40,65%;
    # PETR4 61,39%); a de alta fica em 31-51%. O texto cita a série sem ajuste e diz isso; a recontagem é do autor.
    # Pacote 16 (G11, JCP líquido): até a -v1 era 41-62% (PETR4 61,51%). A faixa e `taxa-sobe-por-regime.csv`
    # (regenerado em 14/11/2026, só ele) são saída observada da -v2, registrada como tal (O1 do painel 94).
    ajustada = taxas[taxas["serie"] == "ajustada_produto"].set_index("ativo")
    assert (ajustada["dias_alta"] == 1890).all() and (ajustada["dias_baixa"] == 834).all()
    assert (round(100 * ajustada["taxa_alta"].min()), round(100 * ajustada["taxa_alta"].max())) == (31, 51)
    assert (round(100 * ajustada["taxa_baixa"].min()), round(100 * ajustada["taxa_baixa"].max())) == (41, 61)
    # BOVA11, sem evento: rótulo do produto contra a conta da cópia, nos dois tipos de dia (B5).
    bruta_bova = taxas.set_index(["serie", "ativo"]).loc[("bruta_28_09", "BOVA11")]
    for coluna in ["taxa_alta", "taxa_baixa"]:
        assert ajustada.loc["BOVA11", coluna] == pytest.approx(bruta_bova[coluna], abs=1e-3), coluna
    gravada = pd.read_csv(PASTA / "taxa-sobe-por-regime.csv")
    pd.testing.assert_frame_equal(gravada, taxas.round(6), check_dtype=False)
