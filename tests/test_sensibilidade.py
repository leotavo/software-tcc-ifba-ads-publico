"""Verificações fora dos 12 intervalos: regras de estado alternativas (RF25) e blocos de 20 (RF26). Pacote 14.

Os valores esperados de d e dos episódios são contas à mão, sem as funções do produto."""

import math

import numpy as np
import pandas as pd
import pytest

from avaliacao import intervalo, manifesto, sensibilidade
from avaliacao.medida import contagens_por_semente

NOMES = manifesto.carregar()["desfecho"]["desfechos"]
CATEGORIAS = manifesto.carregar()["estabilidade"]["categorias"]


def _valores(B=200, blocos=5, blocos_sensibilidade=10):
    valores = manifesto.carregar()
    valores["intervalo"].update({"B": B, "blocos": blocos, "blocos_sensibilidade": blocos_sensibilidade})
    return valores


# Oito datas de um ativo. Acerto por data: d1 sim, d2 sim, d3 não, d4 não, d5 sim, d6 não, d7 sim, d8 sim.
ROTULO = [0, 1, 0, 1, 0, 1, 0, 1]
PREVISAO = [0, 1, 1, 0, 0, 0, 0, 1]
ESTADO_200 = ["alta"] * 4 + ["baixa"] * 4
ESTADO_100 = ["alta"] * 3 + ["baixa"] * 5  # d4 vai para baixa
ESTADO_250 = ["alta"] * 5 + ["baixa"] * 3  # d5 vai para alta
# À mão: regra de 200, AB alta (1/2 + 1/2)/2 = 0,5 e baixa (1 + 1/2)/2 = 0,75, d = +0,25; regra de 100, alta
# (1/2 + 1)/2 = 0,75 e baixa (1 + 1/3)/2 = 2/3, d = -1/12; regra de 250, alta (2/3 + 1/2)/2 = 7/12 e baixa
# (1 + 1/2)/2 = 0,75, d = +1/6.
D_100, D_250 = -1 / 12, 1 / 6


def _previsoes(
    modelo="logistica", previsao=PREVISAO, semente=None, ativos=("LREN3", "PETR4"), estado_250=ESTADO_250, rotulo=ROTULO
):
    """Os oito ativo-dias repetidos em cada ativo (os ativo-dias dobram; as AB não mudam)."""
    partes = []
    for ativo in ativos:
        partes.append(
            pd.DataFrame(
                {
                    "data": pd.bdate_range("2015-03-02", periods=8).strftime("%Y-%m-%d"),
                    "janela": "J00",
                    "ativo": ativo,
                    "modelo": modelo,
                    "semente": pd.array([semente] * 8, dtype="Int64"),
                    "semente_manifesto": pd.array([semente] * 8, dtype="Int64"),
                    "rotulo": rotulo,
                    "estado_200": ESTADO_200,
                    "estado_100": ESTADO_100,
                    "estado_250": estado_250,
                    "escore": np.linspace(0.1, 0.9, 8),
                    "previsao": previsao,
                }
            )
        )
    return pd.concat(partes, ignore_index=True)


def _uma(tabela, modelo, medida, estado=""):
    linha = tabela[(tabela["modelo"] == modelo) & (tabela["medida"] == medida) & (tabela["estado"] == estado)]
    assert len(linha) == 1, (modelo, medida, estado)
    return linha.iloc[0]


@pytest.mark.rf("RF25")
def test_d_nas_regras_alternativas_bate_com_a_conta_a_mao_e_diz_o_sinal():
    tabela = sensibilidade.regras_alternativas(_previsoes(), _valores())
    assert set(tabela["verificacao"]) == {"RF25"}
    assert _uma(tabela, "logistica", "d_media_100")["valor"] == pytest.approx(D_100, abs=1e-15)
    assert _uma(tabela, "logistica", "d_media_250")["valor"] == pytest.approx(D_250, abs=1e-15)
    assert "sinal -; na media de 200, + (outro sinal)" in _uma(tabela, "logistica", "d_media_100")["nota"]
    assert "sinal +; na media de 200, + (mesmo sinal)" in _uma(tabela, "logistica", "d_media_250")["nota"]
    for n, (alta, baixa) in {100: (3, 5), 250: (5, 3)}.items():
        assert (
            _uma(tabela, "", f"datas_media_{n}", "alta")["valor"],
            _uma(tabela, "", f"datas_media_{n}", "baixa")["valor"],
        ) == (alta, baixa)
        assert _uma(tabela, "", f"ativo_dias_media_{n}", "alta")["valor"] == 2 * alta  # dois ativos por data
        assert _uma(tabela, "", f"datas_que_mudam_media_{n}")["valor"] == 1
    assert list(tabela.loc[tabela["modelo"] != "", "medida"]) == ["d_media_100", "d_media_250"]  # a ordem do manifesto


@pytest.mark.rf("RF25", "RF14")
def test_d_das_alternativas_e_a_media_das_sementes():
    """Árvore com duas sementes: a 0 erra como acima, a 1 acerta tudo (d = 0 em toda regra); d é a média."""
    arvore = pd.concat(
        [_previsoes("arvore", semente=0), _previsoes("arvore", previsao=ROTULO, semente=1)], ignore_index=True
    )
    tabela = sensibilidade.regras_alternativas(arvore, _valores())
    assert _uma(tabela, "arvore", "d_media_100")["valor"] == pytest.approx(D_100 / 2, abs=1e-15)
    assert _uma(tabela, "arvore", "d_media_250")["valor"] == pytest.approx(D_250 / 2, abs=1e-15)
    assert _uma(tabela, "", "datas_media_100", "baixa")["valor"] == 5  # datas, não linhas de semente
    assert _uma(tabela, "", "ativo_dias_media_100", "baixa")["valor"] == 10


@pytest.mark.rf("RF25")
def test_regra_que_deixa_um_tipo_sem_uma_classe_da_nan_com_o_motivo_sem_parar():
    sem_sobe_na_baixa = ["alta"] * 4 + ["baixa", "alta", "baixa", "alta"]  # d6 e d8, os "sobe" da baixa, vão para alta
    tabela = sensibilidade.regras_alternativas(_previsoes(estado_250=sem_sobe_na_baixa), _valores())
    linha = _uma(tabela, "logistica", "d_media_250")
    assert math.isnan(linha["valor"]) and "indefinida" in linha["nota"] and "sinal indefinido" in linha["nota"]
    assert _uma(tabela, "logistica", "d_media_100")["valor"] == pytest.approx(D_100, abs=1e-15)


@pytest.mark.rf("RF25")
def test_d_zero_tem_sinal_zero_e_nao_mais():
    """Crítica do pacote 14, A3 (S07): previsões perfeitas dão d = 0 nas três regras; o sinal é "0", não "+"."""
    tabela = sensibilidade.regras_alternativas(_previsoes(previsao=ROTULO), _valores())
    for n in (100, 250):
        linha = _uma(tabela, "logistica", f"d_media_{n}")
        assert linha["valor"] == 0.0 and "sinal 0; na media de 200, 0 (mesmo sinal)" in linha["nota"]


@pytest.mark.rf("RF25")
def test_d_indefinido_em_qualquer_lado_da_sinal_indefinido():
    """Crítica do pacote 14, A4: sem "sobe" na baixa da regra de 200 e da de 250, d é NaN nas duas; a de 100 leva d4
    ("sobe") para a baixa e tem d, mas a principal não: as duas notas dizem "sinal indefinido", sem "mesmo"/"outro"."""
    rotulo = [0, 1, 0, 1, 0, 0, 0, 0]  # d6 e d8 deixam de ser "sobe"
    tabela = sensibilidade.regras_alternativas(_previsoes(estado_250=ESTADO_200, rotulo=rotulo), _valores())
    d_250, d_100 = _uma(tabela, "logistica", "d_media_250"), _uma(tabela, "logistica", "d_media_100")
    assert math.isnan(d_250["valor"]) and not math.isnan(d_100["valor"])
    for linha in (d_250, d_100):
        assert "(sinal indefinido)" in linha["nota"] and "mesmo sinal" not in linha["nota"]
        assert "outro sinal" not in linha["nota"]


@pytest.mark.rf("RF25", "RF14")
def test_erro_que_nao_e_classe_ausente_para():
    """Crítica do pacote 14, A3 (S08): sementes com linhas diferentes param (`conferir_mesmas_linhas`), em vez de virar
    d NaN com nota."""
    arvore = pd.concat([_previsoes("arvore", semente=0), _previsoes("arvore", semente=1).iloc[1:]], ignore_index=True)
    with pytest.raises(ValueError) as erro:
        sensibilidade.regras_alternativas(arvore, _valores())
    assert not isinstance(erro.value, sensibilidade.ClasseAusente)


@pytest.mark.rf("RF25", "RF11")
def test_sem_a_coluna_da_regra_ou_com_data_em_dois_tipos_para():
    with pytest.raises(ValueError, match="sem a coluna estado_250"):
        sensibilidade.regras_alternativas(_previsoes().drop(columns="estado_250"), _valores())
    misturado = _previsoes()
    misturado.loc[(misturado["ativo"] == "PETR4") & (misturado["data"] == misturado["data"].iloc[0]), "estado_100"] = (
        "baixa"
    )
    with pytest.raises(ValueError, match="mais de um tipo de dia"):
        sensibilidade.regras_alternativas(misturado, _valores())
    fora = _previsoes()
    fora.loc[0, "estado_100"] = "lateral"
    with pytest.raises(ValueError, match="fora de"):
        sensibilidade.regras_alternativas(fora, _valores())


@pytest.mark.rf("RF26")
def test_episodios_contam_sequencias_na_ordem_das_datas_de_teste():
    """3 de alta, 60 de baixa, 5 de alta e 2 de baixa: alta 2 episódios (3 e 5), baixa 2 (60 e 2), um longo."""
    tipos = ["alta"] * 3 + ["baixa"] * 60 + ["alta"] * 5 + ["baixa"] * 2
    datas = pd.bdate_range("2016-01-04", periods=len(tipos)).strftime("%Y-%m-%d")
    um = pd.DataFrame({"data": datas, "estado_200": tipos, "ativo": "LREN3", "modelo": "logistica"})
    previsoes = pd.concat([um, um.assign(ativo="PETR4"), um.assign(modelo="arvore")]).sample(frac=1, random_state=3)
    tabela = sensibilidade.episodios(previsoes, "estado_200", _valores(blocos=5, blocos_sensibilidade=10))
    tabela = tabela.set_index("estado")
    assert list(tabela.columns) == ["episodios", "datas", "maior", "com_bloco", "com_bloco_sensibilidade", "longos"]
    assert tabela.loc["alta"].tolist() == [2, 8, 5, 1, 0, 0]  # a de 5 tem um bloco de 5 inteiro (A7)
    assert tabela.loc["baixa"].tolist() == [2, 62, 60, 1, 1, 1]


@pytest.mark.rf("RF26")
def test_episodios_de_um_tipo_so():
    datas = pd.bdate_range("2016-01-04", periods=4).strftime("%Y-%m-%d")
    tabela = sensibilidade.episodios(pd.DataFrame({"data": datas, "estado_200": "alta"}), "estado_200", _valores())
    assert tabela.set_index("estado").loc["baixa"].tolist() == [0, 0, 0, 0, 0, 0]
    assert tabela.set_index("estado").loc["alta"].tolist() == [1, 4, 4, 0, 0, 0]


def _tabela(
    limites: dict[str, dict[str, tuple[float, float]]], blocos: int, validas: int = 9
) -> tuple[pd.DataFrame, pd.DataFrame]:
    linhas = [
        {
            "modelo": m,
            "medida": medida,
            "estimativa": 0.0,
            "inferior": i,
            "superior": s,
            "blocos": blocos,
            "validas": validas,
        }
        for m, por_medida in limites.items()
        for medida, (i, s) in por_medida.items()
    ]
    replicas = pd.DataFrame({"modelo": list(limites), "taxa_descarte": 0.25})
    return pd.DataFrame(linhas), replicas


BASE = {"ab_alta": (0.51, 0.55), "ab_baixa": (0.47, 0.55), "d": (-0.065, 0.022)}  # passo 3: equivalência


@pytest.mark.rf("RF26", "RF22", "RF36")
@pytest.mark.parametrize(
    "troca, muda, desfecho_s, categoria_s",
    [
        ({}, "nao", NOMES[3], CATEGORIAS[2]),
        ({"ab_alta": (0.4999, 0.56)}, "sim", NOMES[1], CATEGORIAS[2]),  # passo 2: 49,99 não passa de 50
        ({"d": (-0.10, 0.03)}, "sim", NOMES[4], CATEGORIAS[3]),  # toca -10,00
        ({"d": (-0.0999, 0.03)}, "nao", NOMES[3], CATEGORIAS[2]),  # -9,99 fica dentro
        ({"d": (float("nan"), float("nan"))}, "sim", NOMES[0], ""),  # passo 1b, sem limites
        ({"d": (-0.099995, 0.03)}, "sim", NOMES[4], CATEGORIAS[3]),  # -9,9995 publica -10,00 (ao par): toca (S17)
    ],
    ids=["igual", "passo-2", "toca-margem", "dentro", "sem-limites", "arredonda-para-a-margem"],
)
def test_a_categoria_muda_pelo_valor_publicado(troca, muda, desfecho_s, categoria_s):
    principal, _ = _tabela({"logistica": BASE}, 10)
    sens, replicas = _tabela({"logistica": BASE | troca}, 20, validas=7)
    linha = sensibilidade.comparar_blocos(principal, sens, replicas, {"logistica": ""}, _valores()).iloc[0]
    assert linha["validas"] == 7  # as réplicas válidas dos blocos de sensibilidade (S24)
    assert (linha["muda_categoria"], linha["desfecho_passos_1_3"], linha["categoria_d"]) == (
        muda,
        desfecho_s,
        categoria_s,
    )
    assert (linha["desfecho_passos_1_3_principal"], linha["categoria_d_principal"]) == (NOMES[3], CATEGORIAS[2])
    assert (linha["blocos"], linha["blocos_principal"], linha["d_publicado_principal"]) == (20, 10, "-6.50;2.20")
    assert linha["largura_d_principal_pp"] == "8.70" and linha["taxa_descarte"] == 0.25


@pytest.mark.rf("RF26", "RF22")
def test_passo_2_nos_dois_blocos_nao_marca_mesmo_com_a_categoria_de_d_mudando():
    """Decisão do autor de 09/11 (crítica do pacote 14, A2): com o passo 2 nos dois blocos, o intervalo de d não decide;
    a categoria dele muda (dentro -> abaixo de -10), sai como leitura, e não há nota."""
    sem_acaso = BASE | {"ab_alta": (0.49, 0.55)}  # nenhum intervalo de AB inteiro acima de 50%
    principal, _ = _tabela({"logistica": sem_acaso}, 10)
    sens, replicas = _tabela({"logistica": sem_acaso | {"d": (-0.30, -0.20)}}, 20)
    linha = sensibilidade.comparar_blocos(principal, sens, replicas, {"logistica": ""}, _valores()).iloc[0]
    assert linha["desfecho_passos_1_3"] == linha["desfecho_passos_1_3_principal"] == NOMES[1]
    assert (linha["categoria_d"], linha["categoria_d_principal"]) == (CATEGORIAS[0], CATEGORIAS[2])
    assert linha["muda_categoria"] == "nao" and sensibilidade.marcas(pd.DataFrame([linha])) == {"logistica": ""}


@pytest.mark.rf("RF26", "RF36")
def test_a_direcao_da_assimetria_conta_na_categoria():
    """Os dois lados dão "assimetria acima de 10 pontos", mas em direções opostas: a categoria muda."""
    acima = BASE | {"d": (0.11, 0.2)}
    principal, _ = _tabela({"arvore": acima}, 10)
    sens, replicas = _tabela({"arvore": acima | {"d": (-0.2, -0.11)}}, 20)
    linha = sensibilidade.comparar_blocos(principal, sens, replicas, {"arvore": ""}, _valores()).iloc[0]
    assert linha["desfecho_passos_1_3"] == linha["desfecho_passos_1_3_principal"] == NOMES[2]
    assert (linha["categoria_d"], linha["categoria_d_principal"], linha["muda_categoria"]) == (
        CATEGORIAS[0],
        CATEGORIAS[1],
        "sim",
    )
    assert (linha["direcao"], linha["direcao_principal"]) == (CATEGORIAS[0], CATEGORIAS[1])
    assert sensibilidade.marcas(pd.DataFrame([linha])) == {"arvore": f" [blocos de 20: {NOMES[2]} ({CATEGORIAS[0]})]"}


@pytest.mark.rf("RF26")
def test_largura_e_razao_em_pontos_publicados():
    principal, _ = _tabela({"logistica": BASE}, 10)
    sens, replicas = _tabela({"logistica": BASE | {"d": (-0.08, 0.04)}}, 20)
    linha = sensibilidade.comparar_blocos(principal, sens, replicas, {"logistica": ""}, _valores()).iloc[0]
    assert (linha["d_publicado"], linha["largura_d_pp"], linha["largura_razao"]) == ("-8.00;4.00", "12.00", "1.38")
    assert (linha["ab_alta_publicado"], linha["ab_alta_publicado_principal"]) == ("51.00;55.00", "51.00;55.00")
    vazia = sensibilidade.comparar_blocos(
        principal,
        _tabela({"logistica": BASE | {"d": (float("nan"),) * 2}}, 20)[0],
        replicas,
        {"logistica": ""},
        _valores(),
    ).iloc[0]
    assert (vazia["largura_d_pp"], vazia["largura_razao"], vazia["d_publicado"]) == ("", "", "nan;nan")


@pytest.mark.rf("RF26")
def test_razao_ao_par_e_largura_pela_diferenca_dos_publicados():
    """Crítica do pacote 14, A3 (S22, S23): 9,00 / 8,00 = 1,125 vai a 1,12 (ao par); -6,504 e 2,204 publicam -6,50 e
    2,20, e a largura é 8,70 (a diferença dos publicados), não 8,71 (a diferença em fração, 8,708, publicada)."""
    principal, _ = _tabela({"logistica": BASE | {"d": (-0.04, 0.04)}}, 10)
    sens, replicas = _tabela({"logistica": BASE | {"d": (-0.045, 0.045)}}, 20)
    linha = sensibilidade.comparar_blocos(principal, sens, replicas, {"logistica": ""}, _valores()).iloc[0]
    assert (linha["largura_d_pp"], linha["largura_d_principal_pp"], linha["largura_razao"]) == ("9.00", "8.00", "1.12")
    sens, replicas = _tabela({"logistica": BASE | {"d": (-0.06504, 0.02204)}}, 20)
    linha = sensibilidade.comparar_blocos(principal, sens, replicas, {"logistica": ""}, _valores()).iloc[0]
    assert (linha["d_publicado"], linha["largura_d_pp"]) == ("-6.50;2.20", "8.70")


@pytest.mark.rf("RF26", "RF22")
def test_tipo_de_dia_sem_classe_da_nao_estimavel_nos_dois_blocos():
    principal, _ = _tabela({"logistica": BASE}, 10)
    sens, replicas = _tabela({"logistica": BASE}, 20)
    sem = {"logistica": "tipo de dia sem as duas classes no teste: baixa com rótulos [0]"}
    linha = sensibilidade.comparar_blocos(principal, sens, replicas, sem, _valores()).iloc[0]
    assert linha["desfecho_passos_1_3"] == linha["desfecho_passos_1_3_principal"] == NOMES[0]
    assert linha["muda_categoria"] == "nao"


def _previsoes_aleatorias(n=60, semente=7):
    rng = np.random.default_rng(semente)
    datas = pd.bdate_range("2015-01-02", periods=n).strftime("%Y-%m-%d")
    estado = np.where((np.arange(n) // 6) % 3 == 0, "baixa", "alta")
    partes = []
    for modelo in ("logistica", "hist_gradient_boosting"):
        for ativo in ("LREN3", "PETR4"):
            rotulo = rng.integers(0, 2, n)
            partes.append(
                pd.DataFrame(
                    {
                        "data": datas,
                        "janela": "J00",
                        "ativo": ativo,
                        "modelo": modelo,
                        "valor": 1,
                        "semente": pd.array([pd.NA] * n, dtype="Int64"),
                        "semente_manifesto": pd.array([pd.NA] * n, dtype="Int64"),
                        "rotulo": rotulo,
                        "estado_200": estado,
                        "previsao": np.where(rng.random(n) < 0.7, rotulo, 1 - rotulo),
                    }
                )
            )
    return pd.concat(partes, ignore_index=True)


@pytest.mark.rf("RF26", "RF35")
def test_blocos_de_sensibilidade_sao_a_mesma_maquina_so_com_o_bloco_trocado():
    valores = _valores(B=300, blocos=5, blocos_sensibilidade=10)
    contagens = contagens_por_semente(_previsoes_aleatorias(), "estado_200")
    principal, _ = intervalo.intervalos(contagens, valores)
    assert list(dict.fromkeys(principal["modelo"])) == ["hist_gradient_boosting", "logistica"]  # a das contagens
    principal = pd.concat(
        [principal[principal["modelo"] == "logistica"], principal[principal["modelo"] != "logistica"]]
    )
    copia = principal.copy()
    tabela, comparacao = sensibilidade.blocos_de_sensibilidade(
        contagens, principal, dict.fromkeys(["logistica", "hist_gradient_boosting"], ""), valores
    )
    direto, _ = intervalo.intervalos(contagens, valores, blocos=10)  # gerador novo na semente do [intervalo]
    assert list(dict.fromkeys(tabela["modelo"])) == ["logistica", "hist_gradient_boosting"]  # a da tabela (S28)
    ordenado = pd.concat([direto[direto["modelo"] == "logistica"], direto[direto["modelo"] != "logistica"]])
    pd.testing.assert_frame_equal(tabela, ordenado.reset_index(drop=True))
    pd.testing.assert_frame_equal(principal, copia)  # os 12 não mudam
    assert (tabela["blocos"] == 10).all() and (tabela["B"] == 300).all()
    assert list(comparacao["modelo"]) == list(dict.fromkeys(principal["modelo"]))
    assert set(comparacao["blocos"]) == {10} and set(comparacao["blocos_principal"]) == {5}


@pytest.mark.rf("RF26")
def test_bloco_do_tamanho_do_teste_da_intervalo_de_um_ponto():
    """Oráculo independente: com um bloco de n datas, toda réplica é a série inteira e o intervalo é a estimativa."""
    previsoes = _previsoes_aleatorias(n=40)
    valores = _valores(B=50, blocos=5, blocos_sensibilidade=40)
    contagens = contagens_por_semente(previsoes, "estado_200")
    principal, _ = intervalo.intervalos(contagens, valores)
    tabela, comparacao = sensibilidade.blocos_de_sensibilidade(
        contagens, principal, dict.fromkeys(["logistica", "hist_gradient_boosting"], ""), valores
    )
    assert (tabela["inferior"] == tabela["estimativa"]).all() and (tabela["superior"] == tabela["estimativa"]).all()
    assert set(comparacao["largura_d_pp"]) == {"0.00"}


@pytest.mark.rf("RF26", "RF16")
def test_linhas_e_marcas_dos_blocos():
    principal, _ = _tabela({"logistica": BASE, "arvore": BASE}, 10)
    sens, replicas = _tabela({"logistica": BASE | {"d": (-0.10, 0.03)}, "arvore": BASE}, 20)
    comparacao = sensibilidade.comparar_blocos(
        principal, sens, replicas, dict.fromkeys(["logistica", "arvore"], ""), _valores()
    )
    episodios = pd.DataFrame(
        [
            {"estado": "alta", "episodios": 5, "datas": 90, "maior": 40, "com_bloco": 3, "com_bloco_sensibilidade": 2}
            | {"longos": 0},
            {"estado": "baixa", "episodios": 4, "datas": 30, "maior": 61, "com_bloco": 2, "com_bloco_sensibilidade": 1}
            | {"longos": 1},
        ]
    )
    valores = _valores(blocos=10, blocos_sensibilidade=20)
    linhas = sensibilidade.linhas_dos_blocos(comparacao, episodios, "estado_200", valores)
    assert set(linhas["verificacao"]) == {"RF26"}
    assert list(linhas.columns) == ["verificacao", "modelo", "medida", "estado", "valor", "nota"]
    muda = linhas[linhas["medida"] == "muda_categoria"].set_index("modelo")
    assert muda.loc["logistica", "valor"] == "sim" and "nota obrigatoria" in muda.loc["logistica", "nota"]
    assert muda.loc["arvore", "valor"] == "nao" and "nota obrigatoria" not in muda.loc["arvore", "nota"]
    d = linhas[(linhas["modelo"] == "logistica") & (linhas["medida"] == "intervalo_d")].iloc[0]
    assert (d["valor"], d["nota"]) == ("-10.00;3.00", "blocos de 20; blocos de 10: -6.50;2.20")
    baixa = linhas[(linhas["medida"] == "episodios") & (linhas["estado"] == "baixa")].iloc[0]
    assert baixa["valor"] == 4 and "maior sequencia 61" in baixa["nota"] and "1 com 60 datas ou mais" in baixa["nota"]
    assert "2 com 10 datas ou mais; 1 com 20 datas ou mais" in baixa["nota"]  # A7
    desfecho_ = linhas[(linhas["modelo"] == "logistica") & (linhas["medida"] == "desfecho_passos_1_3")].iloc[0]
    assert (desfecho_["valor"], desfecho_["nota"]) == (NOMES[4], f"blocos de 20; blocos de 10: {NOMES[3]}")
    assert sensibilidade.marcas(comparacao) == {"logistica": f" [blocos de 20: {NOMES[4]}]", "arvore": ""}


@pytest.mark.rf("RF26")
def test_bloco_de_sensibilidade_maior_que_o_teste_para():
    """Crítica do pacote 14, A5: 41 datas de bloco para 40 datas de teste param na conferência barata."""
    previsoes = _previsoes_aleatorias(n=40)
    sensibilidade.conferir_datas(previsoes, _valores(blocos_sensibilidade=40))  # um bloco do tamanho do teste passa
    with pytest.raises(ValueError, match=r"\[intervalo\] blocos_sensibilidade 41 maior que as 40 datas"):
        sensibilidade.conferir_datas(previsoes, _valores(blocos_sensibilidade=41))


@pytest.mark.rf("RF25", "RF26")
@pytest.mark.parametrize(
    "secao, campo, valor",
    [
        ("estado", "alternativas", [100, 200]),
        ("estado", "alternativas", [100, 100]),
        ("estado", "alternativas", [100, 0]),
        ("estado", "alternativas", [100.0, 250]),
        ("estado", "alternativas", []),
        ("estado", "alternativas", 100),
        ("intervalo", "blocos_sensibilidade", 10),  # igual ao bloco principal
        ("intervalo", "blocos_sensibilidade", 0),
        ("intervalo", "blocos_sensibilidade", 20.0),
    ],
)
def test_guarda_do_manifesto(secao, campo, valor):
    valores = manifesto.carregar()
    sensibilidade.conferir_sensibilidade(valores)  # o manifesto da tag passa
    valores[secao][campo] = valor
    with pytest.raises(ValueError, match=rf"\[{secao}\] {campo}"):
        sensibilidade.conferir_sensibilidade(valores)
