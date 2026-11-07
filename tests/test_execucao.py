"""G2 e RF12: o registro só aceita código em commit, e só linhas elegíveis chegam ao treino e à avaliação."""

import csv
import subprocess

import numpy as np
import pandas as pd
import pytest

from avaliacao import manifesto
from avaliacao.atributos import colunas
from avaliacao.execucao import COLUNAS_REGISTRO, colunas_estado, commit_limpo, prever_corte, registrar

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
