"""G2 e RF12: o registro só aceita código em commit, e só linhas elegíveis chegam ao treino e à avaliação."""

import csv
import subprocess

import numpy as np
import pandas as pd
import pytest

from avaliacao import manifesto
from avaliacao.atributos import colunas
from avaliacao.execucao import (
    COLUNAS_REGISTRO,
    colunas_estado,
    commit_limpo,
    conferir_tag_do_manifesto,
    ler_mensagem_da_tag,
    mensagem_da_tag,
    prever_corte,
    previsoes_de_teste,
    registrar,
)

VALORES = manifesto.carregar()
ATRIBUTOS = colunas(VALORES["atributos"])


@pytest.mark.rf("RF29")
def test_registro_acrescenta_linhas_sem_apagar(tmp_path):
    caminho = tmp_path / "execucoes.tsv"
    for i in range(2):
        registrar({coluna: f"{coluna}-{i}" for coluna in COLUNAS_REGISTRO}, caminho)
    with caminho.open(encoding="utf-8") as arquivo:
        linhas = list(csv.DictReader(arquivo, delimiter="\t"))
    assert [linha["commit"] for linha in linhas] == ["commit-0", "commit-1"]
    assert caminho.read_text("utf-8").count("inicio\t") == 1
    assert {"versoes", "maquina", "proventos_sha256", "aquecimento_fora"} <= set(COLUNAS_REGISTRO)


def _git(raiz, *args):
    subprocess.run(["git", "-C", str(raiz), *args], check=True, capture_output=True)


@pytest.mark.rf("RF29")
def test_a1_execucao_registrada_exige_codigo_em_commit(tmp_path):
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "teste@exemplo")
    _git(tmp_path, "config", "user.name", "teste")
    (tmp_path / "a.py").write_text("x = 1\n")
    _git(tmp_path, "add", "a.py")
    _git(tmp_path, "commit", "-q", "-m", "inicio")
    assert len(commit_limpo(tmp_path)) >= 7
    (tmp_path / "execucoes.tsv").write_text("linha\n")  # o próprio registro não suja
    assert commit_limpo(tmp_path)
    (tmp_path / "novo.py").write_text("y = 2\n")  # arquivo novo, ainda fora do git
    with pytest.raises(RuntimeError, match="fora de commit"):
        commit_limpo(tmp_path)
    (tmp_path / "novo.py").unlink()
    (tmp_path / "a.py").write_text("x = 2\n")  # arquivo alterado
    with pytest.raises(RuntimeError, match="fora de commit"):
        commit_limpo(tmp_path)


@pytest.mark.rf("RF29")
def test_a1_pasta_sem_git_para_a_execucao(tmp_path):
    with pytest.raises(subprocess.CalledProcessError):
        commit_limpo(tmp_path)


def _painel_sintetico() -> pd.DataFrame:
    """Um ativo em dias úteis de 2012 a 2013, com aquecimento e dias sem rótulo plantados no treino e na avaliação."""
    gerador = np.random.default_rng(3)
    datas = pd.bdate_range("2012-01-02", "2013-12-31")
    painel = pd.DataFrame(gerador.normal(size=(len(datas), len(ATRIBUTOS))), columns=ATRIBUTOS)
    painel.insert(0, "ativo", "ABEV3")
    painel.insert(1, "data", datas)
    painel["fim_rotulo"] = painel["data"].shift(-5)
    painel["rotulo"] = (painel[ATRIBUTOS[0]] + gerador.normal(0, 1, len(datas)) > 0).astype(float)
    painel["aquecimento"] = False
    for nome in colunas_estado(VALORES):
        painel[nome] = "alta"
    em_2013 = painel.index[painel["data"].dt.year == 2013]
    painel.loc[:9, "aquecimento"] = True  # aquecimento no treino
    painel.loc[em_2013[:7], "aquecimento"] = True  # aquecimento na avaliação, como a ABEV3 em novembro de 2013
    painel.loc[[50, 51], "rotulo"] = np.nan  # dia sem rótulo no treino
    painel.loc[em_2013[20:23], "rotulo"] = np.nan  # e na avaliação
    painel.loc[painel["aquecimento"], ATRIBUTOS] = 1e6  # se entrassem, o modelo mudaria muito
    return painel


@pytest.mark.rf("RF12")
def test_g_so_linhas_elegiveis_chegam_ao_treino_e_a_avaliacao():
    painel = _painel_sintetico()
    corte = (pd.Timestamp("2013-01-01"), pd.Timestamp("2013-12-31"))
    previsoes, fora = prever_corte(painel, corte, None, "V2013", 1.0, VALORES, {"eventos_sha256": "x"})
    datas = set(previsoes["data"])
    em_2013 = painel[painel["data"].dt.year == 2013]
    plantados = em_2013[em_2013["aquecimento"] | em_2013["rotulo"].isna()]["data"].dt.strftime("%Y-%m-%d")
    assert datas.isdisjoint(plantados)
    assert len(previsoes) == (em_2013["rotulo"].notna() & ~em_2013["aquecimento"]).sum()
    assert fora == {"treino": 10, "avaliacao": 7}


def _repo_com_remoto(tmp_path):
    remoto, raiz = tmp_path / "remoto.git", tmp_path / "repo"
    subprocess.run(["git", "init", "-q", "--bare", str(remoto)], check=True)
    raiz.mkdir()
    _git(raiz, "init", "-q")
    _git(raiz, "config", "user.email", "teste@exemplo")
    _git(raiz, "config", "user.name", "teste")
    (raiz / "manifesto.toml").write_text("[a]\nx = 1\n")
    _git(raiz, "add", "manifesto.toml")
    _git(raiz, "commit", "-q", "-m", "manifesto")
    _git(raiz, "remote", "add", "origin", str(remoto))
    return raiz


@pytest.mark.rf("RNF7")
def test_tag_do_manifesto_anotada_no_servidor_e_igual_ao_em_uso(tmp_path):
    raiz = _repo_com_remoto(tmp_path)
    mensagem = mensagem_da_tag(0.1, "a" * 64)
    with pytest.raises(RuntimeError, match="não existe"):
        conferir_tag_do_manifesto("manifesto-v1", raiz)
    _git(raiz, "tag", "manifesto-v1")  # leve: não vale
    with pytest.raises(RuntimeError, match="não existe"):
        conferir_tag_do_manifesto("manifesto-v1", raiz)
    _git(raiz, "tag", "-d", "manifesto-v1")
    _git(raiz, "tag", "-a", "manifesto-v1", "-m", mensagem)
    with pytest.raises(RuntimeError, match="não está no servidor"):
        conferir_tag_do_manifesto("manifesto-v1", raiz)
    _git(raiz, "push", "-q", "origin", "manifesto-v1")
    tag = conferir_tag_do_manifesto("manifesto-v1", raiz)
    assert len(tag["objeto"]) == len(tag["commit"]) == 40 and tag["objeto"] != tag["commit"]
    assert (float(tag["C"]), tag["selecao_sha256"]) == (0.1, "a" * 64)
    (raiz / "manifesto.toml").write_text("[a]\nx = 2\n")
    with pytest.raises(RuntimeError, match="difere"):
        conferir_tag_do_manifesto("manifesto-v1", raiz)


@pytest.mark.rf("RNF7")
def test_a4_tag_recriada_no_local_depois_do_push_para(tmp_path):
    raiz = _repo_com_remoto(tmp_path)
    _git(raiz, "tag", "-a", "manifesto-v1", "-m", mensagem_da_tag(0.1, "a" * 64))
    _git(raiz, "push", "-q", "origin", "manifesto-v1")
    _git(raiz, "tag", "-f", "-a", "manifesto-v1", "-m", mensagem_da_tag(1.0, "b" * 64))  # mesmo commit, outro objeto
    with pytest.raises(RuntimeError, match="mesmo objeto"):
        conferir_tag_do_manifesto("manifesto-v1", raiz)
    _git(raiz, "commit", "-q", "--allow-empty", "-m", "outro")
    _git(raiz, "tag", "-f", "-a", "manifesto-v1", "-m", mensagem_da_tag(0.1, "a" * 64))  # outro commit
    with pytest.raises(RuntimeError, match="mesmo objeto"):
        conferir_tag_do_manifesto("manifesto-v1", raiz)


@pytest.mark.rf("RNF7")
def test_mensagem_da_tag_ida_e_volta_e_sem_campos_para():
    assert ler_mensagem_da_tag(mensagem_da_tag(0.01, "c" * 64)) == {"C": "0.01", "selecao_sha256": "c" * 64}
    with pytest.raises(RuntimeError, match="sem C"):
        ler_mensagem_da_tag("manifesto congelado\n")


@pytest.mark.rf("RF09", "RF11", "RF12")
def test_22_janelas_com_treino_crescente_e_a_mesma_configuracao():
    gerador = np.random.default_rng(5)
    datas = pd.bdate_range("2013-01-01", "2025-12-31")
    painel = pd.DataFrame(gerador.normal(size=(len(datas), len(ATRIBUTOS))), columns=ATRIBUTOS)
    painel.insert(0, "ativo", "LREN3")
    painel.insert(1, "data", datas)
    painel["fim_rotulo"] = painel["data"].shift(-5)
    painel["rotulo"] = (painel[ATRIBUTOS[0]] + gerador.normal(0, 1, len(datas)) > 0).astype(float)
    painel.loc[painel["fim_rotulo"].isna(), "rotulo"] = np.nan
    painel["aquecimento"] = False
    painel.loc[:33, "aquecimento"] = True
    for nome in colunas_estado(VALORES):
        painel[nome] = np.where(gerador.random(len(datas)) > 0.5, "alta", "baixa")
    previsoes, fora = previsoes_de_teste(painel, 0.1, VALORES, {"eventos_sha256": "x"})
    assert list(fora) == [f"J{i:02d}" for i in range(22)]
    assert all(n == {"treino": 34, "avaliacao": 0} for n in fora.values())
    assert set(previsoes["C"]) == {0.1}
    assert previsoes["data"].min() >= "2015-01-01" and previsoes["data"].max() <= "2025-12-31"
    assert previsoes["data"].is_unique  # cada dia de teste em uma janela só
    elegiveis = painel[(painel["data"] >= "2015-01-01") & painel["rotulo"].notna()]
    assert len(previsoes) == len(elegiveis)  # os cinco últimos dias, sem rótulo, ficam fora
