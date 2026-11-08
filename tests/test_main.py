"""A1 do pacote 5: o comando único na ordem certa, com o C escolhido, e parado sem a *tag* ou com outra escolha.

As etapas caras (dados, treino) são trocadas por espiões que anotam a ordem das chamadas; a escolha e a medida rodam
de verdade sobre previsões sintéticas em que três regras diferentes dariam três C diferentes.
"""

import hashlib

import pandas as pd
import pytest
from test_medida import _discriminante

import avaliacao.__main__ as comando
from avaliacao.execucao import ler_mensagem_da_tag, ler_mensagem_da_tag_dos_modelos

C_CERTO = 0.1  # média simples da AB global; o máximo dos anos daria 1,0 e a média dos tipos de dia, 0,01


@pytest.fixture
def espioes(tmp_path, monkeypatch):
    chamadas, registros = [], []
    tag = {}

    def conferir_tag(nome):
        chamadas.append("tag")
        if not tag:
            raise RuntimeError(f"a tag anotada {nome} não existe")
        return {"objeto": "o" * 40, "commit": "c" * 40, **tag}

    def ensaio(valores):
        chamadas.append("ensaio")
        validacao = _discriminante().assign(eventos_sha256="e" * 64, proventos_sha256="p" * 64)
        aquecimento = {"V2013": {"treino": 34, "avaliacao": 0}, "V2014": {"treino": 34, "avaliacao": 0}}
        return validacao, aquecimento, pd.DataFrame()

    def painel(valores, ate=None):
        chamadas.append(("painel", ate))
        return "painel inteiro"

    def saltos(painel_recebido, valores):
        chamadas.append("saltos")
        return pd.DataFrame(
            {"ativo": ["LREN3"], "data": [pd.Timestamp("2016-03-04")], "salto": [0.31], "motivo": ["sem evento"]}
        )

    def teste(painel_recebido, C, valores, referencias):
        chamadas.append(("teste", C))
        previsoes = pd.DataFrame(
            {"estado_200": ["alta"] * 4 + ["baixa"] * 4, "rotulo": [0, 0, 1, 1] * 2, "previsao": [0, 1, 1, 1] * 2}
        )
        return previsoes, {f"J{i:02d}": {"treino": 34, "avaliacao": 0} for i in range(22)}

    monkeypatch.setattr(comando, "commit_limpo", lambda: "abc1234")
    monkeypatch.setattr(comando, "conferir_tag_do_manifesto", conferir_tag)
    monkeypatch.setattr(comando, "ensaio_validacao", ensaio)
    monkeypatch.setattr(comando, "montar_painel", painel)
    monkeypatch.setattr(comando, "marcar_saltos", saltos)
    monkeypatch.setattr(comando, "previsoes_de_teste", teste)
    monkeypatch.setattr(comando, "referencias_do_ajuste", lambda valores: {})
    monkeypatch.setattr(comando, "registrar", lambda linha, caminho: registros.append(linha))
    monkeypatch.setattr(comando, "SAIDAS", tmp_path)
    return chamadas, registros, tag, tmp_path


def _selecionar(espioes) -> dict:
    """Roda `--ate-selecao` e devolve os campos da mensagem da *tag* que ele grava."""
    _, _, _, pasta = espioes
    comando.fase_1(ate_selecao=True)
    (mensagem,) = pasta.glob("fase1-*/mensagem-tag.txt")
    campos = ler_mensagem_da_tag(mensagem.read_text("utf-8"))
    mensagem.parent.rename(pasta / f"selecao-{mensagem.parent.name}")  # a próxima execução pode cair no mesmo segundo
    return campos


@pytest.mark.rf("RF13", "RNF7")
def test_ate_selecao_escolhe_sem_tag_e_sem_ler_o_teste(espioes):
    chamadas, registros, _, _ = espioes
    campos = _selecionar(espioes)
    assert chamadas == ["ensaio"]  # nem tag, nem painel inteiro, nem teste
    assert float(campos["C"]) == C_CERTO
    assert len(registros) == 1 and registros[0]["comando"].endswith("--ate-selecao")


@pytest.mark.rf("RF13", "RNF7", "RNF1")
def test_execucao_completa_confere_a_tag_antes_e_usa_o_C_escolhido(espioes):
    chamadas, registros, tag, pasta = espioes
    tag.update(_selecionar(espioes))
    chamadas.clear()
    comando.fase_1(ate_selecao=False)
    assert chamadas == ["tag", "ensaio", ("painel", None), "saltos", ("teste", C_CERTO)]
    (marcados,) = pasta.glob("fase1-*/saltos-marcados.csv")  # RF05: a lista do alarme sai com a execução
    assert marcados.read_text("utf-8").splitlines() == ["ativo,data,salto,motivo", "LREN3,2016-03-04,0.31,sem evento"]
    (tabela,) = pasta.glob("fase1-*/tabela-medida.csv")
    assert pd.read_csv(tabela)["configuracao"].tolist() == [f"C={C_CERTO}"]
    (relatorio,) = pasta.glob("fase1-*/relatorio-execucao.md")
    assert "o" * 40 in relatorio.read_text("utf-8")
    assert "Dias marcados em `saltos-marcados.csv`: 1" in relatorio.read_text("utf-8")
    assert len(registros) == 2


@pytest.mark.rf("RNF7")
def test_sem_tag_para_antes_de_qualquer_calculo(espioes):
    chamadas, registros, _, pasta = espioes
    with pytest.raises(RuntimeError, match="não existe"):
        comando.fase_1(ate_selecao=False)
    assert chamadas == ["tag"]
    assert registros == [] and not list(pasta.iterdir())


@pytest.mark.rf("RF13", "RNF7")
@pytest.mark.parametrize("campo, valor", [("C", "1.0"), ("selecao_sha256", "0" * 64)])
def test_escolha_diferente_da_registrada_na_tag_para_antes_do_painel(espioes, campo, valor):
    chamadas, registros, tag, _ = espioes
    tag.update(_selecionar(espioes), **{campo: valor})
    chamadas.clear()
    with pytest.raises(RuntimeError, match="difere da registrada"):
        comando.fase_1(ate_selecao=False)
    assert chamadas == ["tag", "ensaio"]
    assert len(registros) == 1  # só a do --ate-selecao


@pytest.fixture
def espioes_fase_2(tmp_path, monkeypatch):
    from test_selecao_modelos import _quatro

    chamadas, registros = [], []

    def ensaio(valores):
        chamadas.append("ensaio dos modelos")
        validacao = _quatro().assign(eventos_sha256="e" * 64, proventos_sha256="p" * 64)
        aquecimento = {"V2013": {"treino": 204, "avaliacao": 32}, "V2014": {"treino": 231, "avaliacao": 2}}
        contagem = pd.DataFrame({"janela": ["V2013"], "modelo": ["arvore"], "valor": [3], "ativo": ["ABEV3"]})
        return validacao, aquecimento, contagem, "painel cortado"

    def ensaio_fase_1(valores):
        chamadas.append("ensaio da fase 1")
        validacao = _discriminante().assign(eventos_sha256="e" * 64, proventos_sha256="p" * 64)
        return validacao, {"V2013": {"treino": 34, "avaliacao": 0}}, pd.DataFrame()

    def estabilidade(painel, valores, modelo):
        chamadas.append(("estabilidade", painel, modelo))
        return pd.DataFrame({"modelo": [modelo] * 2, "perturbacao": [0, 1], "escolhida": [50, 100]})

    def proibido(*args, **kwargs):
        chamadas.append("proibido")
        raise AssertionError("a Fase 2 com --ate-selecao não monta o painel inteiro nem confere a tag")

    monkeypatch.setattr(comando, "commit_limpo", lambda: "abc1234")
    monkeypatch.setattr(comando, "ensaio_validacao_dos_modelos", ensaio)
    monkeypatch.setattr(comando, "ensaio_validacao", ensaio_fase_1)
    monkeypatch.setattr(comando, "estabilidade_da_escolha", estabilidade)
    monkeypatch.setattr(comando, "sha256_dos_atributos", lambda painel, valores: "a" * 64)
    monkeypatch.setattr(comando, "montar_painel", proibido)
    monkeypatch.setattr(comando, "conferir_tag_do_manifesto", proibido)
    monkeypatch.setattr(comando, "registrar", lambda linha, caminho: registros.append(linha))
    monkeypatch.setattr(comando, "SAIDAS", tmp_path)
    return chamadas, registros, tmp_path


@pytest.mark.rf("RF13", "RF14", "RF30", "RNF7")
def test_fase_2_ate_selecao_escolhe_os_quatro_sem_ler_o_teste(espioes_fase_2):
    chamadas, registros, pasta = espioes_fase_2
    comando.main(["--fase", "2", "--ate-selecao"])
    assert chamadas == [
        "ensaio da fase 1",
        "ensaio dos modelos",
        ("estabilidade", "painel cortado", "hist_gradient_boosting"),
    ]
    (saida,) = pasta.glob("fase2-*")
    nomes = {p.relative_to(saida).as_posix() for p in saida.rglob("*") if p.is_file()}
    assert nomes == {
        "fase1/previsoes-validacao.csv",
        "fase1/selecao.csv",
        "previsoes-validacao.csv",
        "contagem-por-ativo.csv",
        "selecao.csv",
        "ab-validacao-por-semente.csv",
        "mensagem-tag.txt",
        "estabilidade-gb.csv",
        "SHA256SUMS",
    }
    selecao = pd.read_csv(saida / "selecao.csv")
    assert len(selecao) == 12 and selecao["escolhida"].sum() == 4
    mensagem = (saida / "mensagem-tag.txt").read_text("utf-8")
    fase_1 = ler_mensagem_da_tag(mensagem)  # ADR-0015: a Fase 1 lê a mesma tag, sem prefixo
    assert float(fase_1["C"]) == C_CERTO
    assert fase_1["selecao_sha256"] == hashlib.sha256((saida / "fase1" / "selecao.csv").read_bytes()).hexdigest()
    campos = ler_mensagem_da_tag_dos_modelos(mensagem, list(comando.manifesto.carregar()["grade"]))
    assert campos["arvore"] == "3" and campos["logistica"] == "0.1" and campos["tentativas"] == "12"  # A5
    assert campos["atributos_sha256"] == "a" * 64  # A1
    assert campos["selecao_sha256"] == hashlib.sha256((saida / "selecao.csv").read_bytes()).hexdigest()
    assert "fase1/selecao.csv" in (saida / "SHA256SUMS").read_text("utf-8")
    assert len(registros) == 1 and registros[0]["comando"] == "python -m avaliacao --fase 2 --ate-selecao"
    assert registros[0]["aquecimento_fora"] == "V2013=204/32;V2014=231/2"


@pytest.mark.rf("RNF7")
def test_fase_2_completa_confere_a_tag_antes_de_qualquer_calculo(espioes_fase_2):
    chamadas, registros, pasta = espioes_fase_2
    with pytest.raises(AssertionError, match="não monta o painel"):  # o espião da tag é o primeiro a ser chamado
        comando.main(["--fase", "2"])
    assert chamadas == ["proibido"] and registros == [] and not list(pasta.iterdir())


@pytest.mark.rf("RNF7")
def test_fase_2_completa_para_sem_os_campos_fase2_na_tag(espioes_fase_2, monkeypatch):
    _, registros, pasta = espioes_fase_2
    tag = {"objeto": "o" * 40, "commit": "c" * 40, "C": "0.1", "selecao_sha256": "s" * 64}

    def com(mensagem):
        monkeypatch.setattr(comando, "conferir_tag_do_manifesto", lambda nome: {**tag, "mensagem": mensagem})

    modelos = list(comando.manifesto.carregar()["grade"])
    incompleta = "".join(f"fase2.{m} = 1\n" for m in modelos) + "fase2.tentativas = 12\nfase2.selecao_sha256 = x\n"
    completa = incompleta + "fase2.atributos_sha256 = y\n"
    for mensagem in ("C = 0.1\n", incompleta, completa + "fase2.arvore = 5\n"):  # sem fase2, faltando, repetido
        com(mensagem)
        with pytest.raises(RuntimeError, match="campos fase2"):
            comando.main(["--fase", "2"])
    com(completa)
    with pytest.raises(SystemExit, match="pacote 9"):
        comando.main(["--fase", "2"])
    assert registros == [] and not list(pasta.iterdir())


@pytest.mark.rf("RF13", "RNF7")
def test_a4_validacoes_dos_modelos_cortam_o_painel_antes_de_2015(monkeypatch):
    from avaliacao import execucao

    vistos = []

    def painel(valores, ate=None, ativos=None):
        vistos.append((ate, ativos))
        return "painel"

    monkeypatch.setattr(execucao, "montar_painel", painel)
    monkeypatch.setattr(execucao, "validacoes_dos_modelos", lambda p, valores, modelos: ("prev", {}, "cont"))
    valores = comando.manifesto.carregar()
    assert execucao.ensaio_validacao_dos_modelos(valores) == ("prev", {}, "cont", "painel")
    assert vistos == [(pd.Timestamp("2015-01-01"), valores["ativos"]["codigos"])]
