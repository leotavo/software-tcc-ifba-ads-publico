"""O manifesto tem os valores que o ADR-0013 congela."""

import tomllib
from pathlib import Path

MANIFESTO = tomllib.loads((Path(__file__).parents[1] / "manifesto.toml").read_text("utf-8"))


def test_grade_tem_12_tentativas():
    grade = MANIFESTO["grade"]
    testados = [v for modelo in grade.values() for v in modelo.values() if isinstance(v, list)]
    assert len(grade) == 4
    assert sum(len(v) for v in testados) == 12


def test_familia_de_12_intervalos_com_bonferroni():
    intervalo = MANIFESTO["intervalo"]
    assert intervalo["m"] == len(MANIFESTO["grade"]) * 3
    cauda = intervalo["alfa_familiar"] / intervalo["m"] / 2
    assert round(cauda, 8) == 0.00208333
    assert intervalo["tipo"] == "percentil"
    assert intervalo["B"] == 100_000


def test_selecao_nao_alcanca_o_teste():
    periodos = MANIFESTO["periodos"]
    assert max(periodos["validacao"]) < periodos["teste_inicio"]


def test_estudo_descritivo_e_analise_nao_confirmatoria():
    estudo = MANIFESTO["estudo"]
    assert estudo["objetivo"] == "descritivo"
    assert estudo["analise"] == "nao confirmatoria"
    assert "estatuto" not in estudo


def test_fixa_o_que_mudaria_os_numeros():
    atributos = MANIFESTO["atributos"]
    assert atributos["aquecimento_pregoes"] == 34
    assert atributos["macd_colunas"] == ["macd", "sinal"]
    assert atributos["rsi_media"] == "simples"
    assert atributos["rsi_formula"] == "100 - 100 / (1 + RS)"
    assert MANIFESTO["treino"]["limiar_decisao"] == 0.5
    assert MANIFESTO["grade"]["logistica"]["solver"] == "lbfgs"
    assert MANIFESTO["intervalo"]["quantil"] == "linear"


def test_sementes_valem_na_validacao_e_nas_replicas():
    assert MANIFESTO["sementes"]["fases"] == ["validacao", "teste", "replicas"]
    assert MANIFESTO["sementes"]["agregacao"] == "media das AB por semente"


def test_fixa_o_fator_do_provento():
    eventos = MANIFESTO["eventos"]
    assert eventos["fator_provento"] == "1 - valor / fechamento com"
    assert eventos["soma_por_data"] == "com"
    assert eventos["jcp"] == "bruto"
    assert eventos["classe_provento"] == "ON se o codigo termina em 3; PN se em 4"


def test_fixa_preco_t9_e_emenda_da_retirada():
    assert MANIFESTO["precos"]["escala"] == "PREULT / 100 / FATCOT"
    assert MANIFESTO["precos"]["ajuste"] == "abertura e fechamento pelo mesmo fator"
    assert MANIFESTO["t9"]["permuta"] == "rotulos do teste, em blocos, dentro de cada janela"
    assert MANIFESTO["estabilidade"]["emenda"] == "datas do ano retiradas; blocos sorteados na serie colada"


def test_seis_desfechos_e_estabilidade_na_fatia_r3():
    assert len(MANIFESTO["desfecho"]["desfechos"]) == 6
    assert MANIFESTO["desfecho"]["desfechos"][-1] == "inconclusivo por instabilidade no tempo"
    estabilidade = MANIFESTO["estabilidade"]
    assert estabilidade["fatia"] == "R3"
    assert len(estabilidade["categorias"]) == 4
    assert "direcao da assimetria" in estabilidade["gatilho"]


def test_leituras_descritivas_ficam_fora_dos_12_intervalos():
    assert "tipo de dia" in MANIFESTO["selecao"]["verificacao_tipo_de_dia"]
    assert "sem intervalo" in MANIFESTO["medida"]["d_sem_bova11"]
