"""RF13, RF15, RF16 e RF24: acurácia balanceada, medida por tipo de dia e escolha da configuração."""

import pandas as pd
import pytest

from avaliacao.medida import ab_das_validacoes, acuracia_balanceada, escolher, media_dos_tipos, medida_por_estado

TESTE = pd.Timestamp("2015-01-01")
ANOS = [2013, 2014]
GRADE = [0.01, 0.1, 1.0]


@pytest.mark.rf("RF15")
def test_ab_valor_conhecido():
    # "não sobe": 1 de 2 certos; "sobe": 2 de 2; AB = (0,5 + 1) / 2
    assert acuracia_balanceada([0, 0, 1, 1], [0, 1, 1, 1]) == 0.75
    assert acuracia_balanceada([0, 1, 1, 1], [1, 0, 0, 0]) == 0.0
    # desbalanço: prever sempre "sobe" acerta 90% e tem AB de 50%
    assert acuracia_balanceada([0] + [1] * 9, [1] * 10) == 0.5


@pytest.mark.rf("RF15")
def test_ab_para_sem_uma_classe_ou_com_tamanhos_diferentes():
    with pytest.raises(ValueError, match="indefinida"):
        acuracia_balanceada([1, 1], [1, 0])
    with pytest.raises(ValueError, match="rótulo com"):
        acuracia_balanceada([0, 1], [0, 1, 1])


def _previsoes(estado, rotulo, previsao, **extra):
    return pd.DataFrame({"estado_200": estado, "rotulo": rotulo, "previsao": previsao, **extra})


@pytest.mark.rf("RF15", "RF16")
def test_medida_por_estado_na_matriz_conjunta():
    previsoes = _previsoes(
        ["alta"] * 4 + ["baixa"] * 4,
        [0, 0, 1, 1, 0, 1, 1, 1],
        [0, 1, 1, 1, 0, 1, 0, 1],
    )
    medida = medida_por_estado(previsoes, "estado_200")
    assert medida["ab_alta"] == 0.75
    assert medida["ab_baixa"] == pytest.approx((1 + 2 / 3) / 2)
    assert medida["d"] == pytest.approx(medida["ab_baixa"] - medida["ab_alta"])  # baixa menos alta
    assert medida["distancia_50_alta"] == 0.25
    assert (medida["ativo_dias_alta"], medida["ativo_dias_baixa"]) == (4, 4)
    assert (medida["taxa_base_alta"], medida["taxa_base_baixa"]) == (0.5, 0.75)


@pytest.mark.rf("RF15")
def test_medida_para_com_estado_desconhecido():
    with pytest.raises(ValueError, match="estado fora"):
        medida_por_estado(_previsoes(["alta", "neutro"], [0, 1], [0, 1]), "estado_200")


def _bloco(estado, n0, certos0, n1, certos1):
    """n0 dias "não sobe" (certos0 previstos certo) e n1 dias "sobe" (certos1 certos), todos do mesmo tipo de dia."""
    rotulo = [0] * n0 + [1] * n1
    previsao = [0] * certos0 + [1] * (n0 - certos0) + [1] * certos1 + [0] * (n1 - certos1)
    return _previsoes([estado] * (n0 + n1), rotulo, previsao)


def _tentativa(C, ano, alta, baixa):
    partes = pd.concat([_bloco("alta", *alta), _bloco("baixa", *baixa)], ignore_index=True)
    return partes.assign(C=C, janela=f"V{ano}", data=f"{ano}-06-02", fim_rotulo=f"{ano}-06-09")


def _discriminante() -> pd.DataFrame:
    """Três regras, três escolhas: média da AB global → 0,1; máximo dos anos → 1,0; média dos tipos de dia → 0,01.

    Contas à mão (AB global = média do acerto em "não sobe" e em "sobe", somando alta e baixa):
    - C = 0,1, nos dois anos: alta 1/2 e 1/2, baixa 7/10 e 7/10 → global (8/12 + 8/12) / 2 = 0,6667;
      tipos (0,5 + 0,7) / 2 = 0,6.
    - C = 1,0: 2013 tudo certo → 1,0; 2014 alta 0/2 e 0/2, baixa 2/10 e 2/10 → 2/12 = 0,1667. Média 0,5833; máximo 1,0;
      tipos (1,0 + 0,1) / 2 = 0,55.
    - C = 0,01, nos dois anos: alta 2/2 e 2/2, baixa 5/10 e 5/10 → global 7/12 = 0,5833; tipos (1,0 + 0,5) / 2 = 0,75.
    """
    return pd.concat(
        [
            *(_tentativa(0.1, ano, (2, 1, 2, 1), (10, 7, 10, 7)) for ano in ANOS),
            _tentativa(1.0, 2013, (2, 2, 2, 2), (10, 10, 10, 10)),
            _tentativa(1.0, 2014, (2, 0, 2, 0), (10, 2, 10, 2)),
            *(_tentativa(0.01, ano, (2, 2, 2, 2), (10, 5, 10, 5)) for ano in ANOS),
        ],
        ignore_index=True,
    )


@pytest.mark.rf("RF13")
def test_escolha_pela_media_simples_da_ab_global_e_nao_pelo_maximo_nem_pelos_tipos():
    medias = ab_das_validacoes(_discriminante(), "C", TESTE, ANOS).set_index("C")["ab"]
    assert medias[0.1] == pytest.approx(2 / 3)
    assert medias[1.0] == pytest.approx((1 + 1 / 6) / 2)
    assert medias[0.01] == pytest.approx(7 / 12)
    assert escolher(medias.reset_index(), "C", GRADE) == 0.1  # o máximo dos anos daria 1,0; os tipos, 0,01


@pytest.mark.rf("RF24")
def test_verificacao_dos_tipos_de_dia_escolheria_outra_configuracao():
    tipos = media_dos_tipos(_discriminante(), "C", "estado_200").set_index("C")
    assert tipos.loc[0.01, "ab_media_tipos"] == pytest.approx(0.75)
    assert tipos.loc[1.0, "ab_media_tipos"] == pytest.approx(0.55)
    assert escolher(tipos.reset_index(), "C", GRADE, "ab_media_tipos") == 0.01
    assert (tipos["motivo"] == "").all()


@pytest.mark.rf("RF13", "RF24")
def test_tipo_de_dia_sem_uma_classe_nao_para_a_escolha():
    previsoes = _discriminante()
    sem_sobe = (previsoes["C"] == 1.0) & (previsoes["janela"] == "V2013") & (previsoes["estado_200"] == "alta")
    previsoes = previsoes[~(sem_sobe & (previsoes["rotulo"] == 1))]
    assert escolher(ab_das_validacoes(previsoes, "C", TESTE, ANOS), "C", GRADE) == 0.1
    tipos = media_dos_tipos(previsoes, "C", "estado_200")
    assert escolher(tipos, "C", GRADE, "ab_media_tipos") is None
    assert "V2013" in tipos.set_index("C").loc[1.0, "motivo"]


@pytest.mark.rf("RF13")
def test_empate_exato_pela_ordem_da_grade():
    medias = pd.DataFrame({"C": GRADE, "ab": [0.5, 0.6, 0.6]})
    assert escolher(medias, "C", GRADE) == 0.1
    assert escolher(medias, "C", [1.0, 0.1, 0.01]) == 1.0


@pytest.mark.rf("RF13")
def test_escolha_para_se_as_tentativas_diferem_da_grade():
    previsoes = _discriminante()
    medias = ab_das_validacoes(previsoes[previsoes["C"] != 1.0], "C", TESTE, ANOS)
    with pytest.raises(ValueError, match="diferem da grade"):
        escolher(medias, "C", GRADE)


@pytest.mark.rf("RF13")
def test_t8_a_escolha_nao_le_2015_em_diante():
    previsoes = _discriminante()
    previsoes.loc[0, "fim_rotulo"] = "2015-01-05"
    with pytest.raises(RuntimeError, match="a partir de 2015-01-01"):
        ab_das_validacoes(previsoes, "C", TESTE, ANOS)


@pytest.mark.rf("RF10", "RF13")
def test_validacoes_conferidas_contra_os_anos_do_manifesto():
    previsoes = _discriminante()
    so_2013 = previsoes[previsoes["janela"] == "V2013"]
    with pytest.raises(ValueError, match="esperado"):
        ab_das_validacoes(so_2013, "C", TESTE, ANOS)  # todas as tentativas só com 2013: a trava antiga deixava passar
    sem_uma = previsoes[~((previsoes["C"] == 0.1) & (previsoes["janela"] == "V2014"))]
    with pytest.raises(ValueError, match="esperado"):
        ab_das_validacoes(sem_uma, "C", TESTE, ANOS)


@pytest.mark.rf("RF16")
def test_distancia_a_50_tem_sinal():
    previsoes = _previsoes(["alta"] * 4 + ["baixa"] * 4, [0, 0, 1, 1, 0, 0, 1, 1], [1, 1, 1, 0, 0, 0, 1, 1])
    medida = medida_por_estado(previsoes, "estado_200")
    assert medida["ab_alta"] == 0.25
    assert medida["distancia_50_alta"] == -0.25  # abaixo do acaso fica negativa
    assert medida["distancia_50_baixa"] == 0.5


@pytest.mark.rf("RF13")
def test_quase_empate_escolhe_o_maior_mesmo_depois_na_grade():
    # Painel 90, X* (A6 da crítica do pacote 8): o empate é por igualdade exata; 1e-12 a mais decide. O maior vem
    # depois na ordem da grade, senão uma regra com tolerância passaria por acaso.
    medias = pd.DataFrame({"C": GRADE, "ab": [0.5, 0.6, 0.6 + 1e-12]})
    assert escolher(medias, "C", GRADE) == 1.0


@pytest.mark.rf("RF14", "RF24")
def test_media_dos_tipos_e_a_media_por_semente_e_nao_a_das_sementes_juntadas():
    # Painel 90, X*: com linhas diferentes por semente, as duas contas divergem. Semente 0: alta 1,0, baixa 0,5 -> 0,75;
    # semente 1: alta 0,0, baixa 1,0 -> 0,5; média por semente 0,625. Juntadas: alta (2/10 + 2/10) / 2 = 0,2, baixa
    # (8/10 + 10/10) / 2 = 0,9 -> 0,55. No fluxo real as sementes têm as mesmas linhas e as duas coincidem.
    partes = [
        _bloco("alta", 2, 2, 2, 2).assign(semente=0),
        _bloco("baixa", 2, 0, 2, 2).assign(semente=0),
        _bloco("alta", 8, 0, 8, 0).assign(semente=1),
        _bloco("baixa", 8, 8, 8, 8).assign(semente=1),
    ]
    previsoes = pd.concat(partes, ignore_index=True).assign(valor=3, janela="V2013")
    tipos = media_dos_tipos(previsoes, "valor", "estado_200")
    assert tipos.loc[0, "ab_media_tipos"] == pytest.approx(0.625)
