"""O manifesto tem os valores que o ADR-0013 congela, e o carregador é o único caminho até eles."""

import platform
import re
import tomllib
from importlib import metadata

import pytest

from avaliacao import manifesto

MANIFESTO = manifesto.carregar()


@pytest.mark.rf("RF13", "RF30")
def test_grade_tem_12_tentativas():
    grade = MANIFESTO["grade"]
    testados = [v for modelo in grade.values() for v in modelo.values() if isinstance(v, list)]
    assert len(grade) == 4
    assert sum(len(v) for v in testados) == 12


@pytest.mark.rf("RF19")
def test_familia_de_12_intervalos_com_bonferroni():
    intervalo = MANIFESTO["intervalo"]
    assert intervalo["m"] == len(MANIFESTO["grade"]) * 3
    cauda = intervalo["alfa_familiar"] / intervalo["m"] / 2
    assert round(cauda, 8) == 0.00208333
    assert intervalo["tipo"] == "percentil"
    assert intervalo["B"] == 100_000


@pytest.mark.rf("RF10")
def test_selecao_nao_alcanca_o_teste():
    periodos = MANIFESTO["periodos"]
    assert max(periodos["validacao"]) < periodos["teste_inicio"]


@pytest.mark.rf("RNF7")
def test_estudo_descritivo_e_analise_nao_confirmatoria():
    estudo = MANIFESTO["estudo"]
    assert estudo["objetivo"] == "descritivo"
    assert estudo["analise"] == "nao confirmatoria"
    assert "estatuto" not in estudo


@pytest.mark.rf("RF07", "RF12")
def test_fixa_o_que_mudaria_os_numeros():
    atributos = MANIFESTO["atributos"]
    assert atributos["aquecimento_pregoes"] == 34
    assert atributos["macd_colunas"] == ["macd", "sinal"]
    assert atributos["rsi_media"] == "simples"
    assert atributos["rsi_formula"] == "100 - 100 / (1 + RS)"
    assert atributos["algarismos_significativos"] == 12  # V2 e G9 (13/11/2026, pacote 16)
    # V4 (coleta de 14/11/2026) e A2 da crítica do pacote 16 (alternativa C): o arquivo reconstruído na ordem das
    # listas, com os bytes da coleta de 10/10; o nome com a data pega a volta silenciosa ao arquivo da -v1 (A5, B).
    dados = MANIFESTO["dados"]
    assert dados["proventos"] == "proventos_b3-2026-11-14.csv"
    assert dados["portal_eventos"] == "eventos_portal_b3-2026-11-14.csv"
    assert dados["sha256"][dados["proventos"]] == "5f0c9152dab893de8644e57e53962ceb8d7fd79032b5cd6425b33ed40ece8b95"
    assert dados["sha256"][dados["portal_eventos"]] == (
        "a99c035d54d69de49c1b182a31b96dea6004542ee7f3babaaacf9d35727073a2"
    )
    assert "14/11/2026" in MANIFESTO["eventos"]["fonte_primaria"]
    assert "proventos_b3.csv" not in dados["sha256"] and "eventos_portal_b3.csv" not in dados["sha256"]
    assert MANIFESTO["treino"]["limiar_decisao"] == 0.5
    assert MANIFESTO["grade"]["logistica"]["solver"] == "lbfgs"
    assert MANIFESTO["intervalo"]["quantil"] == "linear"


@pytest.mark.rf("RF14")
def test_sementes_valem_na_validacao_e_nas_replicas():
    assert MANIFESTO["sementes"]["fases"] == ["validacao", "teste", "replicas"]
    assert MANIFESTO["sementes"]["agregacao"] == "media das AB por semente"
    por_janela = MANIFESTO["sementes"]["por_janela"]
    # G1 (decisão do autor de 13/11/2026, pacote 16): 0 a 9 em toda janela, sem somar o índice.
    assert por_janela == (
        "as sementes do manifesto em toda janela, de validacao e de teste, sem somar o indice da janela"
    )


@pytest.mark.rf("RF06", "RNF7")
def test_alvo_fixa_horizonte_alta_minima_e_tolerancia():
    alvo = MANIFESTO["alvo"]
    assert alvo["horizonte_pregoes"] == 5
    assert alvo["alta_minima"] == 0.02
    assert alvo["tolerancia"] == 1e-9


@pytest.mark.rf("RF02")
def test_fixa_o_fator_do_provento():
    eventos = MANIFESTO["eventos"]
    assert eventos["fator_provento"] == "1 - valor / fechamento com"
    assert eventos["soma_por_data"] == "com"
    assert eventos["jcp"] == "liquido"  # G11 (13/11/2026, pacote 16)
    assert eventos["jcp_fator"] == 0.85
    assert "9.249/1995" in eventos["jcp_fonte"] and "15%" in eventos["jcp_fonte"]
    assert eventos["classe_provento"] == "ON se o codigo termina em 3; PN se em 4"


@pytest.mark.rf("RF02", "RF21", "RF31")
def test_fixa_preco_t9_e_emenda_da_retirada():
    assert MANIFESTO["precos"]["escala"] == "PREULT / 100 / FATCOT"
    assert MANIFESTO["precos"]["ajuste"] == "abertura e fechamento pelo mesmo fator"
    assert MANIFESTO["t9"]["permuta"] == "rotulos do teste, em blocos, dentro de cada janela"
    assert MANIFESTO["estabilidade"]["emenda"] == "datas do ano retiradas; blocos sorteados na serie colada"


@pytest.mark.rf("RF21", "RF22")
def test_seis_desfechos_e_estabilidade_na_fatia_r3():
    assert len(MANIFESTO["desfecho"]["desfechos"]) == 6
    assert MANIFESTO["desfecho"]["desfechos"][-1] == "inconclusivo por instabilidade no tempo"
    estabilidade = MANIFESTO["estabilidade"]
    assert estabilidade["fatia"] == "R3"
    assert len(estabilidade["categorias"]) == 4
    assert "direcao da assimetria" in estabilidade["gatilho"]


@pytest.mark.rf("RF23", "RF24")
def test_leituras_descritivas_ficam_fora_dos_12_intervalos():
    assert "tipo de dia" in MANIFESTO["selecao"]["verificacao_tipo_de_dia"]
    assert "sem intervalo" in MANIFESTO["medida"]["d_sem_bova11"]


@pytest.mark.rf("RF39", "RF19")
def test_diferenca_da_linha_de_base_fora_da_familia_de_12():
    """Pacote 19 (V5, G10): o intervalo da diferença modelo - linha de base nos dois cortes do RF39, com as réplicas e
    o nível dos 12, fora da regra de decisão; `[intervalo] m` segue 12."""
    linha_de_base = MANIFESTO["linha_de_base"]
    assert linha_de_base["cortes"] == ["limiar", "taxa_global"]
    assert linha_de_base["nivel"] == "o mesmo dos 12 intervalos"
    assert linha_de_base["decisao"] == "fora da regra de decisao e da familia de 12"
    assert "mesmo sorteio de blocos" in linha_de_base["replicas"]
    assert MANIFESTO["intervalo"]["m"] == 12


@pytest.mark.rf("RF22")
def test_fronteira_converte_com_float_antes_do_repr():
    assert MANIFESTO["desfecho"]["fronteira"].startswith("Decimal(repr(float(x))) * 100")


@pytest.mark.rf("RF28")
def test_manifesto_lista_os_16_zips_os_proventos_e_o_portal():
    nomes = [caminho.name for caminho in manifesto.arquivos_cotahist(MANIFESTO)]
    assert nomes[0] == "COTAHIST_A2010.ZIP" and nomes[-1] == "COTAHIST_A2025.ZIP" and len(nomes) == 16
    esperados = {*nomes, MANIFESTO["dados"]["proventos"], MANIFESTO["dados"]["portal_eventos"]}
    assert set(MANIFESTO["dados"]["sha256"]) == esperados
    assert all(re.fullmatch("[0-9a-f]{64}", h) for h in MANIFESTO["dados"]["sha256"].values())


@pytest.mark.rf("RF28")
def test_hash_diferente_ou_arquivo_ausente_para_a_execucao(tmp_path):
    (tmp_path / "dados").mkdir()
    arquivo = tmp_path / "dados" / "a.zip"
    arquivo.write_bytes(b"conteudo")
    falso = {"dados": {"pasta": "dados", "sha256": {"a.zip": manifesto.sha256(arquivo)}}}
    manifesto.conferir_dados(falso, raiz=tmp_path)
    arquivo.write_bytes(b"outro conteudo")
    with pytest.raises(ValueError, match="difere"):
        manifesto.conferir_dados(falso, raiz=tmp_path)
    arquivo.unlink()
    with pytest.raises(FileNotFoundError):
        manifesto.conferir_dados(falso, raiz=tmp_path)


@pytest.mark.rf("RF41", "RNF4")
def test_lock_e_pyproject_seguem_as_versoes_do_manifesto():
    texto = (manifesto.RAIZ / "requirements.lock").read_text("utf-8")
    travadas = dict(re.findall(r"^([a-z0-9-]+)==(\S+)", texto, flags=re.MULTILINE))
    versoes = MANIFESTO["versoes"]
    for pacote in ["numpy", "pandas", "scikit-learn", "pytest"]:
        assert travadas[pacote] == versoes[pacote], pacote
    projeto = tomllib.loads((manifesto.RAIZ / "pyproject.toml").read_text("utf-8"))["project"]
    menor = versoes["python"].rsplit(".", 1)[0]
    assert projeto["requires-python"] == f">={menor},<3.{int(menor.split('.')[1]) + 1}"


@pytest.mark.rf("RNF4")
def test_ambiente_instalado_segue_as_versoes_do_manifesto():
    # O lock fixa o que se instala; este teste confere o que de fato roda.
    versoes = MANIFESTO["versoes"]
    assert platform.python_version() == versoes["python"]
    for pacote in ["numpy", "pandas", "scikit-learn", "pytest"]:
        assert metadata.version(pacote) == versoes[pacote], pacote


@pytest.mark.rf("RF04")
def test_cruzamento_e_cvm_presos_pelas_chaves_do_manifesto():
    """Painel 97, A2 (X de J2): o `[cvm]` do manifesto e o `cruzamento-proventos.csv` versionado são os das chaves
    `regra_sha256` e `cruzamento_sha256` (gravadas depois de um `--cvm --sem-rede` que reproduziu o arquivo)."""
    import hashlib

    from avaliacao import cvm, manifesto

    regra = MANIFESTO["cvm"]
    assert cvm.regra_sha256(regra) == regra["regra_sha256"]
    cruzamento = manifesto.RAIZ / regra["cruzamento"]
    if not cruzamento.exists():
        pytest.skip("cruzamento-proventos.csv ausente (derivado dos dados da B3): ver README, seção Dados")
    assert hashlib.sha256(cruzamento.read_bytes()).hexdigest() == regra["cruzamento_sha256"]
