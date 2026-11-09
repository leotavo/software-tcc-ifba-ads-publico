"""Pacote 11: regra de decisão (RF22, RF36), fronteira em duas casas e "não estimável".

Casos dos seis desfechos da Tabela de casos do Apêndice A, a direção da assimetria, a fronteira em `Decimal` (tocar
nunca conta como ultrapassar; arredondamento ao par; `np.float64`), o rebaixamento pela estabilidade e as guardas do
manifesto. Os limites entram em fração, como em `intervalos.csv`.
"""

import copy
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

from avaliacao import desfecho, manifesto

VALORES = manifesto.carregar()
NOMES = VALORES["desfecho"]["desfechos"]
CATEGORIAS = VALORES["estabilidade"]["categorias"]


def _limites(ab_alta=(0.52, 0.56), ab_baixa=(0.47, 0.55), d=(-0.06, 0.02)):
    return {"ab_alta": ab_alta, "ab_baixa": ab_baixa, "d": d}


@pytest.mark.rf("RF22", "RF36")
@pytest.mark.parametrize(
    ("limites", "sem_classe", "esperado", "passo", "direcao"),
    [
        (_limites(), "baixa sem sobe", NOMES[0], "1", ""),
        (_limites(ab_alta=(0.49, 0.53), ab_baixa=(0.47, 0.55)), "", NOMES[1], "2", ""),
        (_limites(d=(-0.25, -0.12)), "", NOMES[2], "3", CATEGORIAS[0]),
        (_limites(d=(0.11, 0.30)), "", NOMES[2], "3", CATEGORIAS[1]),
        (_limites(), "", NOMES[3], "3", ""),
        (_limites(d=(-0.12, 0.02)), "", NOMES[4], "3", ""),
        (_limites(d=(-0.12, 0.12)), "", NOMES[4], "3", ""),
    ],
    ids=["nao-estimavel", "acaso", "assimetria-abaixo", "assimetria-acima", "equivalencia", "cruza", "cruza-os-dois"],
)
def test_casos_dos_desfechos_e_direcao(limites, sem_classe, esperado, passo, direcao):
    linha = desfecho.decidir(limites, VALORES, sem_classe=sem_classe)
    assert (linha["desfecho"], linha["passo"], linha["direcao"]) == (esperado, passo, direcao)


@pytest.mark.rf("RF22")
def test_passo_1_vem_antes_de_tudo_e_o_acaso_antes_de_d():
    assert desfecho.decidir(_limites(d=(-0.3, -0.2)), VALORES, sem_classe="x")["desfecho"] == NOMES[0]
    # d diria assimetria, mas nenhum intervalo de AB fica inteiro acima de 50%
    linha = desfecho.decidir(_limites(ab_alta=(0.45, 0.6), ab_baixa=(0.3, 0.49), d=(-0.3, -0.2)), VALORES)
    assert linha["desfecho"] == NOMES[1] and linha["categoria_d"] == ""
    # basta um dos dois tipos de dia acima de 50%
    assert desfecho.decidir(_limites(ab_alta=(0.45, 0.6), ab_baixa=(0.501, 0.6)), VALORES)["desfecho"] == NOMES[3]


@pytest.mark.rf("RF22")
@pytest.mark.parametrize(
    ("inferior_ab", "demonstrado"),
    [
        (0.5, False),  # toca 50,00: não ultrapassa
        (0.500049, False),  # 50,0049 -> 50,00
        (0.50005, False),  # 50,005 -> 50,00 (ao par)
        (0.50015, True),  # 50,015 -> 50,02 (ao par)
        (0.5001, True),  # 50,01
        (np.float64(0.5001), True),  # np.float64 passa por float antes do repr
    ],
)
def test_fronteira_do_acaso_em_duas_casas(inferior_ab, demonstrado):
    limites = _limites(ab_alta=(inferior_ab, 0.6), ab_baixa=(0.4, 0.6))
    assert (desfecho.decidir(limites, VALORES)["desfecho"] != NOMES[1]) is demonstrado
    limites = _limites(ab_alta=(0.4, 0.6), ab_baixa=(inferior_ab, 0.6))  # a mesma borda na baixa (A2, D10)
    assert (desfecho.decidir(limites, VALORES)["desfecho"] != NOMES[1]) is demonstrado


@pytest.mark.rf("RF22", "RF36")
@pytest.mark.parametrize(
    ("d", "esperado"),
    [
        ((-0.2, -0.1), NOMES[4]),  # toca -10,00
        ((-0.2, -0.100049), NOMES[4]),  # -10,0049 -> -10,00: toca
        ((-0.2, -0.100051), NOMES[2]),  # -10,01: inteiro abaixo
        ((0.1, 0.2), NOMES[4]),  # toca +10,00
        ((0.10005, 0.2), NOMES[4]),  # 10,005 -> 10,00 (ao par); em float, 0.10005 * 100 arredonda a 10,01
        ((0.10015, 0.2), NOMES[2]),  # 10,015 -> 10,02
        ((-0.0999, 0.0999), NOMES[3]),  # -9,99 e 9,99: sem tocar
        ((-0.099999, 0.05), NOMES[4]),  # -9,9999 -> -10,00: toca
        ((np.float64(-0.0999), np.float64(0.0999)), NOMES[3]),
        ((-0.05, 0.1), NOMES[4]),  # superior toca +10,00 com o inferior dentro (A2, D08)
        ((-0.05, 0.09995), NOMES[4]),  # 9,995 -> 10,00 ao par (metade para baixo daria 9,99; A2, D02)
        ((-0.05, 0.09985), NOMES[3]),  # 9,985 -> 9,98 ao par
    ],
)
def test_fronteira_da_margem_em_duas_casas(d, esperado):
    assert desfecho.decidir(_limites(d=d), VALORES)["desfecho"] == esperado


@pytest.mark.rf("RF22")
def test_valor_publicado_e_o_decimal_da_decisao():
    assert desfecho.publicado(0.10005) == Decimal("10.00")
    assert round(0.10005 * 100, 2) == 10.01  # o atalho em float daria outro número
    assert desfecho.publicado(np.float64(-0.065555)) == Decimal("-6.56")
    assert desfecho.publicado(0.5) == Decimal("50.00") and str(desfecho.publicado(0.5)) == "50.00"
    assert desfecho.publicado(0.52155) == Decimal("52.16")  # em float, 0.52155 * 100 dá 52,15 (A2, D04)
    assert desfecho.limites_publicados(-0.00004, 0.00004) == "0.00;0.00"  # sem "-0.00" (A5)
    assert desfecho.limites_publicados(np.float64(-0.0656), 0.02234) == "-6.56;2.23"
    assert desfecho.limites_publicados(float("nan"), 0.1) == "nan;nan"
    linha = desfecho.decidir(_limites(d=(np.float64(-0.0656), 0.02234)), VALORES)
    assert linha["d_publicado"] == "-6.56;2.23"
    with pytest.raises(ValueError, match="NaN"):
        desfecho.publicado(float("nan"))


@pytest.mark.rf("RF22")
def test_sem_limites_com_as_classes_no_teste_e_nao_estimavel_com_motivo():
    limites = _limites(d=(float("nan"), float("nan")))
    linha = desfecho.decidir(limites, VALORES)
    assert linha["desfecho"] == NOMES[0] and "réplicas descartadas" in linha["motivo"]
    assert linha["passo"] == desfecho.SEM_INTERVALO == "1b" and linha["motivo"].startswith("fora do texto")


@pytest.mark.rf("RF22", "RF36")
def test_estabilidade_so_rebaixa_o_passo_3_e_conta_a_direcao():
    base = desfecho.decidir(_limites(), VALORES)
    assert base["estabilidade"] == desfecho.SEM_ESTABILIDADE and base["desfecho"] == NOMES[3]
    iguais = desfecho.decidir(_limites(), VALORES, categorias_retiradas=[CATEGORIAS[2]] * 11)
    assert iguais["desfecho"] == NOMES[3] and iguais["passo"] == "3" and "nenhuma de 11" in iguais["estabilidade"]
    uma = desfecho.decidir(_limites(), VALORES, categorias_retiradas=[CATEGORIAS[2]] * 10 + [CATEGORIAS[3]])
    assert uma["desfecho"] == NOMES[5] and uma["passo"] == "4" and "1 de 11" in uma["estabilidade"]
    abaixo = _limites(d=(-0.3, -0.2))
    virou = desfecho.decidir(abaixo, VALORES, categorias_retiradas=[CATEGORIAS[0]] * 10 + [CATEGORIAS[1]])
    assert virou["desfecho"] == NOMES[5]  # abaixo de -10 e acima de +10 são categorias diferentes
    acaso = _limites(ab_alta=(0.4, 0.6), ab_baixa=(0.4, 0.6))
    assert desfecho.decidir(acaso, VALORES, categorias_retiradas=[CATEGORIAS[0]])["desfecho"] == NOMES[1]
    with pytest.raises(ValueError, match="categorias de retirada"):
        desfecho.decidir(_limites(), VALORES, categorias_retiradas=["outra"])


@pytest.mark.rf("RF22")
def test_guardas_do_manifesto_e_do_intervalo():
    desfecho.conferir_manifesto(VALORES)
    outro = copy.deepcopy(VALORES)
    outro["desfecho"]["fronteira"] = "round(x, 2)"
    with pytest.raises(ValueError, match="fronteira"):
        desfecho.conferir_manifesto(outro)
    outro = copy.deepcopy(VALORES)
    outro["estabilidade"]["categorias"] = CATEGORIAS[:3]
    with pytest.raises(ValueError, match="categorias"):
        desfecho.conferir_manifesto(outro)
    for secao, chave, valor in (
        ("desfecho", "desfechos", [NOMES[1], NOMES[0], *NOMES[2:]]),  # mesma contagem, outra ordem
        ("estabilidade", "categorias", [CATEGORIAS[1], CATEGORIAS[0], *CATEGORIAS[2:]]),
        ("desfecho", "acaso", 55.0),
        ("desfecho", "margem_pontos", 5.0),
    ):
        outro = copy.deepcopy(VALORES)
        outro[secao][chave] = valor
        with pytest.raises(ValueError, match=chave if chave != "margem_pontos" else "margem"):
            desfecho.conferir_manifesto(outro)
    with pytest.raises(ValueError, match="invertido"):
        desfecho.categoria_de_d(Decimal("1.00"), Decimal("-1.00"), VALORES)


@pytest.mark.rf("RF22")
def test_sem_classe_no_teste():
    previsoes = pd.DataFrame({"estado_200": ["alta", "alta", "baixa", "baixa"], "rotulo": [0, 1, 0, 1]})
    assert desfecho.sem_classe_no_teste(previsoes, "estado_200") == ""
    previsoes.loc[3, "rotulo"] = 0
    assert desfecho.sem_classe_no_teste(previsoes, "estado_200").endswith("baixa com rótulos [0]")
    previsoes = pd.DataFrame({"estado_200": ["alta", "alta", "baixa", "baixa"], "rotulo": [1, 1, 0, 1]})
    assert desfecho.sem_classe_no_teste(previsoes, "estado_200").endswith("alta com rótulos [1]")  # A6


@pytest.mark.rf("RF16", "RF22")
def test_tabela_de_desfechos_e_colunas_da_tabela_da_medida():
    linhas = []
    for modelo, d in (("logistica", (-0.0656, 0.0223)), ("arvore", (-0.25, -0.12))):
        for medida, (inf, sup) in {"ab_alta": (0.51, 0.55), "ab_baixa": (0.47, 0.55), "d": d}.items():
            linhas.append({"modelo": modelo, "medida": medida, "inferior": inf, "superior": sup})
    intervalos = pd.DataFrame(linhas)
    replicas = pd.DataFrame({"modelo": ["logistica", "arvore"], "taxa_descarte": [0.0, 0.25]})
    tabela = desfecho.desfechos(intervalos, {"logistica": "", "arvore": ""}, VALORES)
    assert list(tabela["modelo"]) == ["logistica", "arvore"]
    assert list(tabela["desfecho"]) == [NOMES[3], NOMES[2]]
    colunas = desfecho.colunas_da_tabela(intervalos, replicas, tabela, "arvore")
    assert colunas["intervalo_d"] == "-25.00;-12.00" and colunas["intervalo_ab_alta"] == "51.00;55.00"
    marca = desfecho.MARCA_SEM_ESTABILIDADE  # A1: o passo 4 não rodou
    assert colunas["descarte"] == 0.25 and colunas["desfecho"] == f"{NOMES[2]} ({CATEGORIAS[0]}){marca}"
    assert desfecho.colunas_da_tabela(intervalos, replicas, tabela, "logistica")["desfecho"] == NOMES[3] + marca
    avaliada = {"desfecho": NOMES[3], "direcao": "", "estabilidade": "nenhuma de 11 retiradas muda a categoria"}
    assert desfecho.texto_da_tabela(avaliada) == NOMES[3]
    acaso = {"desfecho": NOMES[1], "direcao": "", "estabilidade": ""}
    assert desfecho.texto_da_tabela(acaso) == NOMES[1]  # o passo 4 só toca o desfecho do passo 3


@pytest.mark.rf("RF23", "RF39", "RF40")
def test_a3_verificacoes_so_toleram_classe_ausente():
    """Crítica do pacote 11, A3: falta de classe vira NaN com motivo; outro `ValueError` continua parando."""
    from test_main import _linha_de_base, _teste_dos_quatro

    from avaliacao.medida import ClasseAusente, acuracia_balanceada, verificacoes

    assert issubclass(ClasseAusente, ValueError)
    with pytest.raises(ClasseAusente):
        acuracia_balanceada([0, 0], [0, 1])
    teste, base = _teste_dos_quatro(), _linha_de_base()
    selecao = pd.DataFrame(
        {"modelo": ["logistica"], "valor": [0.1], "escolhida": [True], "escolhida_tipos": [True], "motivo": [""]}
    )
    for previsoes in (teste, base):
        previsoes.loc[previsoes["estado_200"] == "baixa", "rotulo"] = 0
    leituras = verificacoes(teste, base, selecao, "estado_200", "BOVA11")
    rf39 = leituras[(leituras["verificacao"] == "RF39") & (leituras["estado"] == "baixa")]
    assert rf39["valor"].isna().all() and rf39["nota"].str.contains("indefinida").all()
    estranho = teste.copy()
    estranho.loc[estranho["data"] == estranho["data"].iloc[0], "estado_200"] = "lateral"  # a data inteira
    with pytest.raises(ValueError, match="estado fora") as erro:
        verificacoes(estranho, base, selecao, "estado_200", "BOVA11")
    assert not isinstance(erro.value, ClasseAusente)
