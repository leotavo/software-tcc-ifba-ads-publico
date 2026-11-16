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
    limite_do_corte,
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
    previsoes, fora = prever_corte(painel, corte, "V2013", 1.0, VALORES, {"eventos_sha256": "x"})
    datas = set(previsoes["data"])
    em_2013 = painel[painel["data"].dt.year == 2013]
    plantados = em_2013[em_2013["aquecimento"] | em_2013["rotulo"].isna()]["data"].dt.strftime("%Y-%m-%d")
    assert datas.isdisjoint(plantados)
    # Os cinco últimos dias da série sintética não têm fim de rótulo; a V2013 tem limite (pacote 7) e os deixa fora.
    elegiveis = em_2013["rotulo"].notna() & ~em_2013["aquecimento"] & em_2013["fim_rotulo"].notna()
    assert len(previsoes) == elegiveis.sum()
    assert fora == {"treino": 10, "avaliacao": 7}


@pytest.mark.rf("RF10")
def _corte(inicio: str, fim: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    return pd.Timestamp(inicio), pd.Timestamp(fim)


@pytest.mark.rf("RF10")
def test_pacote_7_limite_de_rotulo_vem_do_corte_e_do_manifesto():
    inicio_teste = pd.Timestamp(f"{VALORES['periodos']['teste_inicio']}-01-01")
    v2013, v2014 = _corte("2013-01-01", "2013-12-31"), _corte("2014-01-01", "2014-12-31")
    j00, j21 = _corte("2015-01-01", "2015-06-30"), _corte("2025-07-01", "2025-12-31")
    assert limite_do_corte("V2013", v2013, VALORES) == inicio_teste
    assert limite_do_corte("V2014", v2014, VALORES) == inicio_teste
    assert limite_do_corte("J00", j00, VALORES) is None
    assert limite_do_corte("J21", j21, VALORES) is None
    outro = {**VALORES, "periodos": {**VALORES["periodos"], "teste_inicio": 2017}}
    assert limite_do_corte("V2014", v2014, outro) == pd.Timestamp("2017-01-01")  # do manifesto, não fixo no código


@pytest.mark.rf("RF10")
def test_a1_nome_que_nao_bate_com_o_corte_para_a_execucao():
    # Crítica do pacote 7, A1: o corte de 2014 chamado "J05" lia 35 ativo-dias com rótulo de 2015, sem erro.
    v2014 = _corte("2014-01-01", "2014-12-31")
    casos = [
        ("J05", v2014),  # validação com nome de teste
        ("V2013", v2014),  # ano do nome diferente do corte
        ("V2012", _corte("2012-01-01", "2012-12-31")),  # ano fora de [periodos] validacao
        ("V2014", _corte("2014-01-01", "2014-06-30")),  # não é o ano inteiro
        ("V2015", _corte("2015-01-01", "2015-06-30")),  # corte do teste com nome de validação
        ("V2099", v2014),
        ("teste", v2014),
        ("J00", _corte("2014-07-01", "2015-06-30")),  # atravessa o início do teste
    ]
    for nome, corte in casos:
        with pytest.raises(ValueError):
            limite_do_corte(nome, corte, VALORES)
    painel = _painel_sintetico()
    with pytest.raises(ValueError, match="nome 'J05'"):
        prever_corte(painel, _corte("2013-01-01", "2013-12-31"), "J05", 1.0, VALORES, {"eventos_sha256": "x"})


@pytest.mark.rf("RF10")
def test_pacote_7_validacao_nao_avalia_dia_com_rotulo_no_teste():
    # Fim de rótulo de dezembro de 2013 empurrado para 2015: a V2013 deixa esses dias fora, porque o limite sai do corte
    # e do manifesto, e não de quem chama.
    painel = _painel_sintetico()
    painel.loc[painel["data"] >= "2013-12-20", "fim_rotulo"] = pd.Timestamp("2015-01-02")
    previsoes, _ = prever_corte(
        painel, _corte("2013-01-01", "2013-12-31"), "V2013", 1.0, VALORES, {"eventos_sha256": "x"}
    )
    assert previsoes["data"].max() < "2013-12-20"


@pytest.mark.rf("RF12")
def test_a3_contagem_por_ativo_no_fit_e_na_avaliacao():
    painel = _painel_sintetico()
    contagem = []
    corte = _corte("2013-01-01", "2013-12-31")
    previsoes, fora = prever_corte(painel, corte, "V2013", 1.0, VALORES, {"eventos_sha256": "x"}, contagem)
    assert contagem == [
        {
            "janela": "V2013",
            "C": 1.0,
            "ativo": "ABEV3",
            "fit": contagem[0]["fit"],
            "avaliadas": len(previsoes),
            "aquecimento_treino": fora["treino"],
            "aquecimento_avaliacao": fora["avaliacao"],
        }
    ]
    em_2012 = painel[painel["data"].dt.year == 2012]
    assert (
        contagem[0]["fit"]
        == (em_2012["rotulo"].notna() & ~em_2012["aquecimento"] & (em_2012["fim_rotulo"] < "2013")).sum()
    )


@pytest.mark.rf("RF05")
def test_a5_marcar_saltos_recusa_painel_conjunto_sem_a_referencia():
    from avaliacao.execucao import marcar_saltos

    for ativos in (["LREN3", "ABEV3"], ["ABEV3"]):
        painel = pd.DataFrame({"ativo": ativos, "data": pd.Timestamp("2014-01-02")})
        with pytest.raises(ValueError, match="aceita o painel da LREN3 ou um painel com BOVA11"):
            marcar_saltos(painel, VALORES)


@pytest.mark.rf("RF05")
def test_pacote_9_marcar_saltos_no_painel_conjunto_marca_cada_ativo_na_propria_serie():
    """Empilhadas, a passagem da LREN3 (preço 10) ao BOVA11 (preço 100) seria um salto de +900%; ninguém o marca."""
    from avaliacao.execucao import marcar_saltos

    datas = pd.bdate_range("2014-01-02", periods=6)
    lren = pd.DataFrame({"ativo": "LREN3", "data": datas, "abertura": 10.0, "fechamento": 10.0})
    bova = pd.DataFrame({"ativo": "BOVA11", "data": datas, "abertura": 100.0, "fechamento": 100.0})
    bova.loc[4, "abertura"] = 140.0  # +40% sem evento: o único marcado
    marcados = marcar_saltos(pd.concat([lren, bova], ignore_index=True), VALORES)
    assert marcados[["ativo", "data"]].values.tolist() == [["BOVA11", datas[4]]]
    assert marcados["salto"].iloc[0] == pytest.approx(0.4)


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


@pytest.mark.rf("RF10")
def test_a4_montar_painel_recusa_ativos_repetidos_vazios_ou_fora_do_manifesto():
    from avaliacao.execucao import montar_painel

    for ativos in (["LREN3", "LREN3"], ["XXXX3"], []):
        with pytest.raises(ValueError, match="fora do manifesto"):
            montar_painel(VALORES, ativos=ativos)  # para antes de abrir dados/


def _arquivos_de_ajuste(tmp_path, linha_capital: str = "", linha_provento: str = ""):
    capital = tmp_path / "eventos.csv"
    capital.write_text(
        "ativo,tipo,data_com,data_ex,acoes_antes,acoes_depois,fonte,documento,conferido\n" + linha_capital, "utf-8"
    )
    (tmp_path / "proventos.csv").write_text("ticker,typeStock\nLREN3,ON\n" + linha_provento, "utf-8")
    eventos = {**VALORES["eventos"], "capital": str(capital)}
    dados = {**VALORES["dados"], "pasta": str(tmp_path), "proventos": "proventos.csv"}
    return {**VALORES, "eventos": eventos, "dados": dados}


@pytest.mark.rf("RF02", "RF08")
def test_a4_bova11_com_evento_ou_provento_para_a_execucao(tmp_path):
    from avaliacao.execucao import _serie_ajustada

    bruto = pd.DataFrame(
        {"ativo": "BOVA11", "data": pd.bdate_range("2014-01-02", periods=3), "abertura": 1.0, "fechamento": 1.0}
    )
    limpo = _arquivos_de_ajuste(tmp_path)
    assert list(_serie_ajustada(bruto, "BOVA11", limpo)["fechamento"]) == [1.0, 1.0, 1.0]
    com_evento = _arquivos_de_ajuste(tmp_path, linha_capital="BOVA11,desdobramento,02/01/2014,03/01/2014,1,2,f,d,sim\n")
    with pytest.raises(RuntimeError, match="entra sem ajuste"):
        _serie_ajustada(bruto, "BOVA11", com_evento)
    com_provento = _arquivos_de_ajuste(tmp_path, linha_provento="BOVA11,UNT\n")
    with pytest.raises(RuntimeError, match="entra sem ajuste"):
        _serie_ajustada(bruto, "BOVA11", com_provento)


def _repositorio(raiz):
    _git(raiz, "init", "-q")
    _git(raiz, "config", "user.email", "teste@exemplo")
    _git(raiz, "config", "user.name", "teste")
    (raiz / "src").mkdir()
    (raiz / "src" / "a.py").write_text("x = 1\n")
    (raiz / "README.md").write_text("leia\n")
    _git(raiz, "add", ".")
    _git(raiz, "commit", "-q", "-m", "execucao")
    return subprocess.run(["git", "-C", str(raiz), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()


@pytest.mark.rf("RF29", "RNF1")
def test_pacote_15_codigo_da_execucao_exige_ancestral_sem_mudanca_no_codigo(tmp_path):
    """Crítica do pacote 15, A3: a tag fica num commit posterior ao da execução, com o mesmo código."""
    from avaliacao.execucao import codigo_da_execucao

    completo = _repositorio(tmp_path)
    assert codigo_da_execucao(completo[:7], tmp_path) == completo
    (tmp_path / "README.md").write_text("leia de novo\n")  # fora do código: passa
    _git(tmp_path, "commit", "-q", "-am", "docs")
    assert codigo_da_execucao(completo[:7], tmp_path) == completo
    with pytest.raises(RuntimeError, match="não existe"):
        codigo_da_execucao("0" * 7, tmp_path)
    (tmp_path / "src" / "a.py").write_text("x = 2\n")
    _git(tmp_path, "commit", "-q", "-am", "conserto")
    with pytest.raises(RuntimeError, match="o código mudou"):
        codigo_da_execucao(completo[:7], tmp_path)
    _git(tmp_path, "checkout", "-q", "-b", "outra", completo)
    (tmp_path / "b.txt").write_text("b\n")
    _git(tmp_path, "add", "b.txt")
    _git(tmp_path, "commit", "-q", "-m", "ramo")
    lateral = subprocess.run(["git", "-C", str(tmp_path), "rev-parse", "HEAD"], capture_output=True, text=True)
    _git(tmp_path, "checkout", "-q", "-")
    with pytest.raises(RuntimeError, match="não é ancestral"):
        codigo_da_execucao(lateral.stdout.strip()[:7], tmp_path)


@pytest.mark.rf("RF29")
def test_pacote_15_registro_no_commit_para_com_execucoes_tsv_alterado(tmp_path):
    from avaliacao.execucao import registro_no_commit

    _repositorio(tmp_path)
    registro_no_commit(tmp_path)  # sem execucoes.tsv: nada a commitar
    (tmp_path / "execucoes.tsv").write_text("linha\n")
    with pytest.raises(RuntimeError, match="fora de commit"):
        registro_no_commit(tmp_path)
    _git(tmp_path, "add", "execucoes.tsv")
    _git(tmp_path, "commit", "-q", "-m", "registro")
    registro_no_commit(tmp_path)


@pytest.mark.rf("RF07", "RF12")
def test_v2_montar_painel_arredonda_a_matriz_unica_antes_do_treino(monkeypatch):
    # Pacote 16 (V2 e G9): a matriz de atributos do painel, a única que os quatro modelos (e a Fase 1) leem, sai com
    # `[atributos] algarismos_significativos`; os preços, o rótulo e o estado ficam sem arredondar.
    from avaliacao import execucao
    from avaliacao.atributos import arredondar, calcular

    datas = pd.bdate_range("2010-01-04", periods=320)
    gerador = np.random.default_rng(3)
    precos = {a: 20 * np.exp(np.cumsum(gerador.normal(0, 0.02, len(datas)))) for a in ("LREN3", "BOVA11")}
    bruto = pd.concat(
        [
            pd.DataFrame({"ativo": a, "data": datas, "abertura": p, "maxima": p, "minima": p, "fechamento": p})
            for a, p in precos.items()
        ],
        ignore_index=True,
    )
    monkeypatch.setattr(execucao.manifesto, "conferir_dados", lambda valores, aceitar=(): [])
    monkeypatch.setattr(execucao, "ler_zips", lambda *args, **kwargs: bruto)
    monkeypatch.setattr(execucao, "conferir_regras", lambda *args: None)
    monkeypatch.setattr(execucao, "_serie_ajustada", lambda b, ativo, v: b[b["ativo"] == ativo].reset_index(drop=True))
    painel = execucao.montar_painel(VALORES)
    sem = calcular(painel[["ativo", "data", "abertura", "fechamento"]], VALORES["atributos"])
    pd.testing.assert_frame_equal(painel[ATRIBUTOS], arredondar(sem[ATRIBUTOS], 12), check_exact=True)
    assert (painel[ATRIBUTOS].fillna(0) != sem[ATRIBUTOS].fillna(0)).any().any()
    assert painel["aquecimento"].dtype == bool and painel["aquecimento"].tolist() == sem["aquecimento"].tolist()
    assert painel["fechamento"].tolist() == precos["LREN3"].tolist()
    # Crítica do pacote 16, A5 (R05): os algarismos vêm do manifesto, não de um 12 fixo no código.
    onze = {**VALORES, "atributos": {**VALORES["atributos"], "algarismos_significativos": 11}}
    com_onze = execucao.montar_painel(onze)
    pd.testing.assert_frame_equal(com_onze[ATRIBUTOS], arredondar(sem[ATRIBUTOS], 11), check_exact=True)
    assert (com_onze[ATRIBUTOS].fillna(0) != painel[ATRIBUTOS].fillna(0)).any().any()


@pytest.mark.rf("RF13", "RNF1")
def test_a1_estabilidade_do_gb_perturba_os_atributos_crus_e_so_entao_arredonda(monkeypatch):
    # Crítica do pacote 16, A1 (decisão do autor de 14/11/2026, alternativa X do painel 94): a perturbação de 1e-14
    # entra nos atributos sem arredondamento (recalculados dos preços do painel) e só depois vem o arredondamento do
    # manifesto; perturbar o painel já arredondado e arredondar de novo mediria zero. Conta células e previsões.
    from avaliacao import execucao
    from avaliacao.atributos import arredondar, calcular

    datas = pd.bdate_range("2010-01-04", periods=700)
    gerador = np.random.default_rng(5)
    painel = pd.concat(
        [
            pd.DataFrame({"ativo": a, "data": datas, "abertura": 1.0, "fechamento": 20 * np.exp(np.cumsum(r))})
            for a, r in (("LREN3", gerador.normal(0, 0.02, 700)), ("PETR4", gerador.normal(0, 0.02, 700)))
        ],
        ignore_index=True,
    )
    crus = calcular(painel, VALORES["atributos"])
    painel[ATRIBUTOS] = arredondar(crus[ATRIBUTOS], 12)  # como `montar_painel` entrega
    recebidos = []

    def validacoes(alterado, valores, modelos):
        recebidos.append(alterado[ATRIBUTOS].copy())
        previsao = (alterado[ATRIBUTOS[0]].fillna(0) > 0).astype(int)  # previsão que lê a matriz recebida
        return pd.DataFrame({"previsao": previsao}), None, None

    monkeypatch.setattr(execucao, "validacoes_dos_modelos", validacoes)
    monkeypatch.setattr(execucao, "ab_das_validacoes", lambda p, *a: pd.DataFrame({"valor": [50], "ab": [0.5]}))
    monkeypatch.setattr(execucao, "escolher", lambda medias, parametro, grade: 50)
    tabela = execucao.estabilidade_da_escolha(painel, VALORES, "hist_gradient_boosting", perturbacoes=3)
    pd.testing.assert_frame_equal(recebidos[0], painel[ATRIBUTOS])  # perturbação 0: a matriz do estudo
    mudaram = []
    for k in (1, 2, 3):
        ruido = np.random.default_rng(k).uniform(-1, 1, size=(len(painel), len(ATRIBUTOS)))
        esperado = arredondar(crus[ATRIBUTOS] * (1 + 1e-14 * ruido), 12)
        np.testing.assert_array_equal(recebidos[k].to_numpy(), esperado.to_numpy())
        diferentes = (recebidos[k].to_numpy() != painel[ATRIBUTOS].to_numpy()) & ~np.isnan(painel[ATRIBUTOS].to_numpy())
        mudaram.append(int(diferentes.sum()))
    assert all(n > 0 for n in mudaram)  # sobre o painel já arredondado, seriam zero
    assert tabela["celulas_mudam"].tolist() == [0, *mudaram]
    assert tabela["previsoes_mudam"].iloc[0] == 0 and (tabela["previsoes_mudam"] >= 0).all()
    errado = painel.copy()
    errado[ATRIBUTOS[0]] = errado[ATRIBUTOS[0]] + 1e-3  # matriz que não é a dos preços: para
    with pytest.raises(ValueError, match="não é a dos preços"):
        execucao.estabilidade_da_escolha(errado, VALORES, "hist_gradient_boosting", perturbacoes=1)
