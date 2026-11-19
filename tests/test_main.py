"""A1 do pacote 5: o comando único na ordem certa, com o C escolhido, e parado sem a *tag* ou com outra escolha.

As etapas caras (dados, treino) são trocadas por espiões que anotam a ordem das chamadas; a escolha e a medida rodam
de verdade sobre previsões sintéticas em que três regras diferentes dariam três C diferentes.
"""

import hashlib
import re
from decimal import Decimal

import pandas as pd
import pytest
from apoio_reproducao import etapa_b_em_outro_processo, sem_tempos, somas
from test_medida import _discriminante

import avaliacao.__main__ as comando
from avaliacao.execucao import ler_mensagem_da_tag, ler_mensagem_da_tag_dos_modelos

C_CERTO = 0.1  # média simples da AB global; o máximo dos anos daria 1,0 e a média dos tipos de dia, 0,01

CONTAGEM_V1B = ("linhas", "confere", "diverge", "sem_texto", "sem_documento", "corrigidas", "confirmadas")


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
    monkeypatch.setattr(comando, "conferir_segunda_fonte", lambda v, r, c: dict.fromkeys(CONTAGEM_V1B, 0))  # A3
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
    monkeypatch.setattr(comando, "conferir_segunda_fonte", lambda v, r, c: dict.fromkeys(CONTAGEM_V1B, 0))  # pacote 17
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
    with pytest.raises(RuntimeError, match="difere da registrada na tag"):  # pacote 9: para antes do painel inteiro
        comando.main(["--fase", "2"])
    assert registros == [] and not list(pasta.glob("*/previsoes-teste.csv"))


def _teste_dos_quatro():
    """Previsões dos quatro em J00 e J01; árvore e RF com as dez sementes em cada janela (G1, pacote 16)."""
    from test_tabelas_fase_2 import _bloco, _deslocado

    partes = [_deslocado(modelo, ativos=("LREN3", "BOVA11")) for modelo in ("arvore", "random_forest")]
    for modelo in ("logistica", "hist_gradient_boosting"):
        partes += [_bloco(modelo, j, a, None, 6, 7) for j in ("J00", "J01") for a in ("LREN3", "BOVA11")]
    teste = pd.concat(partes, ignore_index=True)
    valor = {"logistica": 0.1, "arvore": 3, "random_forest": 10, "hist_gradient_boosting": 50}  # como no esquema real
    teste["valor"] = pd.Series([valor[m] for m in teste["modelo"]], dtype=object)
    teste["data"] = teste["data"].map(_espalhadas(sorted(teste["data"].unique())))
    tipo = teste.groupby("data")["estado_200"].first()
    para_baixa = tipo[tipo == "alta"].index[:3]  # pacote 14: a média de 100 leva três datas de alta para baixa
    para_alta = tipo[tipo == "baixa"].index[-3:]  # e a de 250, três de baixa para alta
    teste["estado_100"] = teste["estado_200"].mask(teste["data"].isin(para_baixa), "baixa")
    teste["estado_250"] = teste["estado_200"].mask(teste["data"].isin(para_alta), "alta")
    fim_rotulo = (pd.to_datetime(teste["data"]) + pd.Timedelta(days=7)).dt.strftime("%Y-%m-%d")
    return teste.assign(fim_rotulo=fim_rotulo, eventos_sha256="e" * 64, proventos_sha256="p" * 64)


def _espalhadas(datas: list[str]) -> dict[str, str]:
    """As 40 datas sintéticas espalhadas pelos anos de 2015 a 2025, na mesma ordem (pacote 12: cada retirada tira um
    ano com datas); 2015 e 2025 com 5 datas, para que a série colada tenha um bloco de 5 em cada segmento."""
    por_ano = [5, 4, 4, 4, 3, 3, 3, 3, 3, 3, 5]
    novas = [
        d for ano, k in zip(range(2015, 2026), por_ano, strict=True) for d in pd.bdate_range(f"{ano}-03-02", periods=k)
    ]
    assert len(datas) == len(novas) == 40
    return dict(zip(datas, (d.strftime("%Y-%m-%d") for d in novas), strict=True))


def _linha_de_base():
    """Nas linhas dos modelos (como no fluxo real: mesmo treino, mesmas linhas avaliadas; pacote 19, V5 pareada), um
    escore constante por ativo e janela; `limiar` corta em 0,5 e `taxa_global` num valor por janela. As colunas na ordem
    das previsões de teste, com `parametro` no fim (`_tag_gravada` lê as duas com o mesmo cabeçalho)."""
    teste = _teste_dos_quatro()
    colunas = [*teste.columns, "parametro"]
    linhas = teste.query("modelo == 'logistica'").drop(columns=["modelo", "valor", "escore", "previsao"])
    taxas = {("J00", "LREN3"): 0.42, ("J01", "LREN3"): 0.47, ("J00", "BOVA11"): 0.53, ("J01", "BOVA11"): 0.58}
    escore = [taxas[(j, a)] for j, a in zip(linhas["janela"], linhas["ativo"], strict=True)]
    partes = []
    for corte, valor in (
        ("limiar", [0.5] * len(linhas)),
        ("taxa_global", linhas["janela"].map({"J00": 0.44, "J01": 0.5})),
    ):
        valor = pd.Series(list(valor), index=linhas.index, dtype=float)
        partes.append(
            linhas.assign(
                modelo="linha_base",
                parametro=corte,
                valor=valor,
                escore=escore,
                previsao=(pd.Series(escore, index=linhas.index) > valor).astype(int),
            )[colunas]
        )
    return pd.concat(partes, ignore_index=True)


@pytest.fixture
def fase_2_registrada(espioes_fase_2, monkeypatch, tmp_path):
    """Fase 2 completa com espiões nas etapas caras e o registro de verdade, num `execucoes.tsv` temporário."""
    from avaliacao.execucao import registrar

    chamadas, registros, pasta = espioes_fase_2
    tag = {"objeto": "o" * 40, "commit": "c" * 40, "C": "0.1", "selecao_sha256": "s" * 64, "mensagem": "m"}

    def conferir_tag(nome):
        chamadas.append("tag")
        return tag

    def conferir_escolhas(campos, escolhas, selecao_sha256, atributos_sha256, tentativas):
        chamadas.append(("conferir", tuple(escolhas.items()), atributos_sha256, tentativas))

    def painel(valores, ativos=None, ate=None):
        chamadas.append(("painel", ate, tuple(ativos)))
        return "painel inteiro"

    def teste(painel_recebido, escolhas, valores, referencias):
        chamadas.append(("teste", painel_recebido))
        return _teste_dos_quatro(), {f"J{i:02d}": {"treino": 34, "avaliacao": 0} for i in range(2)}

    def base(painel_recebido, valores, referencias):
        chamadas.append(("base", painel_recebido))
        return _linha_de_base()

    def listados(painel_recebido, valores):
        chamadas.append("listados")
        return pd.DataFrame({"ativo": ["PETR4"], "data_com": ["2016-03-01"], "tipos": ["RENDIMENTO"], "valor": [0.1]})

    def registrar_de_verdade(linha, caminho):
        registros.append(linha)
        registrar(linha, caminho)

    monkeypatch.setattr(comando, "REGISTRO", tmp_path / "execucoes.tsv")
    monkeypatch.setattr(comando, "registrar", registrar_de_verdade)
    monkeypatch.setattr(comando, "conferir_tag_do_manifesto", conferir_tag)
    monkeypatch.setattr(comando, "ler_mensagem_da_tag_dos_modelos", lambda mensagem, modelos: {})
    monkeypatch.setattr(comando, "conferir_escolhas_da_tag", conferir_escolhas)
    monkeypatch.setattr(comando, "montar_painel", painel)
    monkeypatch.setattr(comando, "marcar_saltos", lambda p, v: chamadas.append("saltos") or pd.DataFrame({"x": []}))
    monkeypatch.setattr(comando, "proventos_listados", listados)
    monkeypatch.setattr(comando, "conferir_segunda_fonte", lambda v, r, c: dict.fromkeys(CONTAGEM_V1B, 0))  # pacote 17
    monkeypatch.setattr(comando, "divergencias_da_execucao", lambda v, r, c: pd.DataFrame({"x": []}))
    monkeypatch.setattr(comando, "referencias_do_ajuste", lambda v: {"eventos_sha256": "e", "proventos_sha256": "p"})
    monkeypatch.setattr(comando, "previsoes_de_teste_dos_modelos", teste)
    monkeypatch.setattr(comando, "previsoes_da_linha_de_base", base)
    comando.main(["--fase", "2"])
    (saida,) = pasta.glob("fase2-2*")
    return chamadas, registros, saida


@pytest.mark.rf("RF13", "RF16", "RF17", "RF18", "RF23", "RF27", "RF29", "RF30", "RF39", "RF40", "RNF7")
def test_pacote_9_fase_2_completa_registra_a_etapa_a_antes_da_etapa_b(fase_2_registrada):
    chamadas, registros, saida = fase_2_registrada
    escolhas = (("logistica", 0.1), ("arvore", 3), ("random_forest", 10), ("hist_gradient_boosting", 50))
    codigos = tuple(comando.manifesto.carregar()["ativos"]["codigos"])
    assert chamadas == [
        "tag",
        "ensaio dos modelos",
        ("conferir", escolhas, "a" * 64, 12),
        ("painel", None, codigos),
        "saltos",
        "listados",
        ("teste", "painel inteiro"),
        ("base", "painel inteiro"),
    ]
    assert {p.name for p in saida.iterdir()} == {
        "previsoes-validacao.csv",
        "contagem-por-ativo.csv",
        "selecao.csv",
        "ab-validacao-por-semente.csv",
        "saltos-marcados.csv",
        "proventos-listados.csv",
        "divergencias-proventos.csv",  # pacote 17 (V1b, §6): fora da tag
        "previsoes-teste.csv",
        "previsoes-linha-de-base.csv",
        "etapa-a.json",
        "SHA256SUMS",
        "medida",
    }
    assert {p.name for p in (saida / "medida").iterdir()} == {
        "tabela-medida.csv",
        "tabela-por-ativo.csv",
        "nota-precisao-recall.csv",
        "ab-por-janela.csv",
        "verificacoes.csv",
        "relatorio-execucao.md",
        "SHA256SUMS",
    }
    # Duas linhas: a etapa A antes da etapa B, com o comando executável e a etapa como comentário.
    assert [r["comando"] for r in registros] == [
        "python -m avaliacao --fase 2  # etapa A",
        "python -m avaliacao --fase 2  # etapa B",
    ]
    assert registros[0]["cortes"] == "V2013,V2014,J00,J01"
    # Depois da etapa A, nada muda no nível de cima: o SHA256SUMS ainda é o registrado (X**, emenda de J4).
    assert hashlib.sha256((saida / "SHA256SUMS").read_bytes()).hexdigest() == registros[0]["saida_sha256"]
    tabela = pd.read_csv(saida / "medida" / "tabela-medida.csv", keep_default_na=False)
    assert tabela["modelo"].tolist() == [m for m, _ in escolhas]
    assert tabela["configuracao"].tolist() == ["C=0.1", "max_depth=3", "min_samples_leaf=10", "max_iter=50"]
    assert tabela.loc[0, "d_dp_sementes"] == "" and float(tabela.loc[1, "d_amplitude_sementes"]) == pytest.approx(0.2)
    relatorio = (saida / "medida" / "relatorio-execucao.md").read_text("utf-8")
    assert "Tentativas avaliadas: 12" in relatorio and "PETR4" in relatorio and "(etapa A" in relatorio


@pytest.mark.rf("RF29", "RNF1")
def test_pacote_9_medida_refaz_a_etapa_b_a_partir_da_etapa_a_registrada(fase_2_registrada):
    _, registros, saida = fase_2_registrada
    comando.main(["--fase", "2", "--medida", str(saida)])  # a pasta já tem medida/ (X**, emenda de J1)
    (refeita,) = saida.parent.glob("fase2-medida-*")
    for nome in ("tabela-medida.csv", "tabela-por-ativo.csv", "verificacoes.csv", "ab-por-janela.csv"):
        assert (refeita / nome).read_bytes() == (saida / "medida" / nome).read_bytes()
    assert registros[-1]["comando"] == f"python -m avaliacao --fase 2 --medida {saida.as_posix()}"
    assert hashlib.sha256((saida / "SHA256SUMS").read_bytes()).hexdigest() == registros[0]["saida_sha256"]


@pytest.mark.rf("RF29", "RNF1")
@pytest.mark.parametrize("fase", ["2", "3"])  # crítica do pacote 10, A1: a Fase 3 usa as mesmas guardas
def test_pacote_9_medida_para_com_origem_adulterada_ou_sem_registro(fase_2_registrada, monkeypatch, tmp_path, fase):
    _, _, saida = fase_2_registrada
    original = (saida / "previsoes-teste.csv").read_bytes()
    (saida / "previsoes-teste.csv").write_bytes(original.replace(b",1,", b",0,", 1))  # CSV adulterado
    with pytest.raises(RuntimeError, match="previsoes-teste.csv difere"):
        comando.main(["--fase", fase, "--medida", str(saida)])
    somas = (saida / "SHA256SUMS").read_bytes()
    (saida / "SHA256SUMS").write_text(comando.sha256_dos_arquivos(saida), "utf-8", newline="\n")  # regravado
    with pytest.raises(RuntimeError, match="SHA256SUMS diferente do registrado"):
        comando.main(["--fase", fase, "--medida", str(saida)])
    (saida / "previsoes-teste.csv").write_bytes(original)
    (saida / "SHA256SUMS").write_bytes(somas)
    monkeypatch.setattr(comando, "REGISTRO", tmp_path / "outro.tsv")  # pasta sem linha no registro
    with pytest.raises(RuntimeError, match="nenhuma etapa A"):
        comando.main(["--fase", fase, "--medida", str(saida)])
    assert not list(saida.parent.glob(f"fase{fase}-medida-*"))


@pytest.mark.rf("RF29")
def test_pacote_9_medida_so_com_fase_2():
    with pytest.raises(SystemExit):
        comando.main(["--fase", "1", "--medida", "x"])
    with pytest.raises(SystemExit):
        comando.main(["--fase", "2", "--ate-selecao", "--medida", "x"])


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


@pytest.mark.rf("RF19", "RF20", "RF29")
def test_pacote_10_fase_3_medida_acrescenta_os_intervalos_sem_mudar_as_tabelas_da_fase_2(
    fase_2_registrada, monkeypatch
):
    _, registros, saida = fase_2_registrada
    valores = comando.manifesto.carregar()
    valores["intervalo"]["B"] = 300  # o comando lê o B do manifesto; aqui, menor para o teste
    valores["intervalo"]["blocos"] = 5  # e o tamanho do bloco (A6)
    valores["intervalo"]["blocos_sensibilidade"] = 10  # pacote 14, A3
    monkeypatch.setattr(comando.manifesto, "carregar", lambda: valores)
    comando.main(["--fase", "3", "--medida", str(saida)])
    (fase_3,) = saida.parent.glob("fase3-medida-*")
    intervalos = pd.read_csv(fase_3 / "intervalos.csv")
    assert len(intervalos) == 12 and set(intervalos["medida"]) == {"ab_alta", "ab_baixa", "d"}
    assert (intervalos["B"] == 300).all() and (intervalos["inferior"] <= intervalos["superior"]).all()
    assert (intervalos["blocos"] == 5).all()
    replicas = pd.read_csv(fase_3 / "replicas.csv")
    assert list(replicas["execucoes"]) == [1, 10, 10, 1]
    tabela = pd.read_csv(fase_3 / "tabela-medida.csv", keep_default_na=False)
    assert all(";" in x for x in tabela["intervalo_d"]) and (tabela["desfecho"] != "").all()  # pacote 11
    desfechos = pd.read_csv(fase_3 / "desfechos.csv", keep_default_na=False, dtype=str)
    assert list(desfechos["modelo"]) == list(tabela["modelo"])
    assert list(desfechos["d_publicado"]) == list(tabela["intervalo_d"])  # a tabela imprime o Decimal da decisão
    por_d = desfechos["passo"].isin(["3", "4"])  # pacote 12: o passo 4 rodou para todo desfecho dado por d
    assert desfechos.loc[por_d, "estabilidade"].str.contains("retiradas mud").all()
    assert (desfechos.loc[~por_d, "estabilidade"] == "").all()
    assert not tabela["desfecho"].str.contains(r"\[estabilidade").any()  # a marca do pacote 11 saiu
    for nome in ("tabela-por-ativo.csv", "ab-por-janela.csv"):
        assert (fase_3 / nome).read_bytes() == (saida / "medida" / nome).read_bytes()
    # pacote 14: as linhas da Fase 2 ficam iguais, e as do RF25 e do RF26 vêm depois
    assert (fase_3 / "verificacoes.csv").read_bytes().startswith((saida / "medida" / "verificacoes.csv").read_bytes())
    antes = pd.read_csv(saida / "medida" / "tabela-medida.csv", keep_default_na=False)
    pd.testing.assert_frame_equal(tabela[["modelo", "ab_alta", "d"]], antes[["modelo", "ab_alta", "d"]])
    relatorio = (fase_3 / "relatorio-execucao.md").read_text("utf-8")
    assert "fase 3" in relatorio and "Intervalos por blocos" in relatorio and "pico de memória" in relatorio
    assert "com intervalo (RF14" in relatorio and "sem intervalo (RF14" not in relatorio
    assert all(item in relatorio for item in comando.FORA_FASE_3) and comando.FORA_FASE_2[0] not in relatorio
    assert "Intervalos por blocos" not in (saida / "medida" / "relatorio-execucao.md").read_text("utf-8")
    assert registros[-1]["comando"] == f"python -m avaliacao --fase 3 --medida {saida.as_posix()}"


@pytest.mark.rf("RF21", "RF37", "RF16", "RF22", "RF29")
def test_pacote_12_fase_3_publica_as_retiradas_e_o_passo_4_decide_pela_tabela(fase_2_registrada, monkeypatch):
    _, _, saida = fase_2_registrada
    valores = comando.manifesto.carregar()
    valores["intervalo"]["B"] = 100
    valores["intervalo"]["blocos"] = 5
    valores["intervalo"]["blocos_sensibilidade"] = 10  # pacote 14, A3
    monkeypatch.setattr(comando.manifesto, "carregar", lambda: valores)
    comando.main(["--fase", "3", "--medida", str(saida)])
    (fase_3,) = saida.parent.glob("fase3-medida-*")
    retiradas = pd.read_csv(fase_3 / "retiradas.csv", keep_default_na=False, dtype=str)
    modelos = ["logistica", "arvore", "random_forest", "hist_gradient_boosting"]
    assert list(retiradas["modelo"]) == modelos * 11  # na ordem da tabela da medida, ano a ano
    assert list(retiradas["ano_retirado"]) == [str(a) for a in range(2015, 2026) for _ in modelos]
    assert (retiradas["situacao"] == "valida").all() and (retiradas["B"] == "100").all()
    segmentos = retiradas["segmentos"].str.split("+").map(lambda partes: sum(map(int, partes)))
    assert (segmentos == retiradas["datas"].astype(int)).all()
    assert set(retiradas.loc[retiradas["ano_retirado"].isin(["2015", "2025"]), "segmentos"].str.count(r"\+")) == {0}
    assert set(retiradas.loc[~retiradas["ano_retirado"].isin(["2015", "2025"]), "segmentos"].str.count(r"\+")) == {1}
    desfechos = pd.read_csv(fase_3 / "desfechos.csv", keep_default_na=False, dtype=str).set_index("modelo")
    tabela = pd.read_csv(fase_3 / "tabela-medida.csv", keep_default_na=False).set_index("modelo")
    marcas = _marcas_esperadas(fase_3, valores)  # pacote 14: a nota dos blocos de sensibilidade, refeita (A3)
    assert _muda_lida(fase_3) == {m: "sim" if marca else "nao" for m, marca in marcas.items()}
    for modelo in modelos:  # nos dados sintéticos, os quatro param no passo 2: as retiradas ficam como leitura
        parte = retiradas[retiradas["modelo"] == modelo]
        assert desfechos.loc[modelo, "passo"] == "2" and desfechos.loc[modelo, "estabilidade"] == ""
        inferior, superior = (Decimal(x) for x in desfechos.loc[modelo, "d_publicado"].split(";"))
        assert (parte["categoria_completo"] == comando.desfecho.categoria_de_d(inferior, superior, valores)).all()
        assert set(parte["muda_categoria"]) <= {"sim", "nao"} and (parte["categoria_d"] != "").all()
        assert (
            tabela.loc[modelo, "desfecho"] == desfechos.loc[modelo, "desfecho"] + marcas[modelo]
        )  # sem a da estabilidade
    relatorio = (fase_3 / "relatorio-execucao.md").read_text("utf-8")
    assert "Teste de estabilidade no tempo (RF21, RF37)" in relatorio and "para as 11 retiradas" in relatorio
    assert "com 4 datas depois delas" in relatorio  # blocos - 1 do manifesto, aqui 5 - 1 (A4)
    # G13 (pacote 16): a regra executada das retiradas numa frase própria, ao lado do texto congelado do manifesto.
    assert (
        "**Regra executada das retiradas:** datas do ano retiradas; blocos dentro de cada segmento da série colada, "
        "sem cruzar a emenda." in relatorio
    )
    assert "`datas do ano retiradas; blocos sorteados na serie colada`" in relatorio
    # Pacote 16: o relatório não cita o nome do arquivo de proventos da -v1; o nome vem de `[dados] proventos`.
    assert "proventos_b3.csv" not in relatorio
    assert f"SHA-256 de `{comando.manifesto.carregar()['dados']['proventos']}`" in relatorio
    cabecalho = next(linha for linha in relatorio.splitlines() if "ano_retirado" in linha)  # a tabela das retiradas
    assert all(coluna in cabecalho for coluna in ("largura_razao", "validas", "taxa_descarte"))  # A4
    assert "teste de estabilidade" not in " ".join(comando.FORA_FASE_3)


@pytest.mark.rf("RF21", "RF22", "RF36", "RF16")
@pytest.mark.parametrize("muda_em_2019", [True, False], ids=["2019-abaixo-rebaixa", "todas-dentro-fica"])
def test_pacote_12_passo_4_no_comando_pela_tabela_de_retiradas(fase_2_registrada, monkeypatch, muda_em_2019):
    """A logística, forçada ao passo 3 ("equivalência"), é rebaixada a "instabilidade" se uma retirada tem d inteiro
    abaixo de -10 e fica como está se todas ficam dentro da margem; os outros três seguem no passo 2."""
    _, _, saida = fase_2_registrada
    valores = comando.manifesto.carregar()
    valores["intervalo"]["B"] = 100
    valores["intervalo"]["blocos"] = 5
    valores["intervalo"]["blocos_sensibilidade"] = 10  # pacote 14, A3
    monkeypatch.setattr(comando.manifesto, "carregar", lambda: valores)
    intervalos_originais, retiradas_originais = comando.intervalo.intervalos, comando.intervalo.retiradas

    def logistica_equivalente(contagens, valores_, **kwargs):
        tabela, replicas = intervalos_originais(contagens, valores_, **kwargs)
        if kwargs.get("segmentos") is None and contagens["modelo"].nunique() > 1:  # só o completo, sem o T9
            for medida, par in {"ab_alta": (0.55, 0.65), "d": (-0.05, 0.05)}.items():
                tabela.loc[
                    (tabela["modelo"] == "logistica") & (tabela["medida"] == medida), ["inferior", "superior"]
                ] = par
        return tabela, replicas

    def retiradas_da_logistica(contagens, valores_):
        tabela = retiradas_originais(contagens, valores_)
        logistica = tabela["modelo"] == "logistica"
        tabela.loc[logistica, ["inferior_d", "superior_d"]] = (-0.06, 0.04)
        if muda_em_2019:
            tabela.loc[logistica & (tabela["ano_retirado"] == 2019), ["inferior_d", "superior_d"]] = (-0.30, -0.20)
        return tabela

    monkeypatch.setattr(comando.intervalo, "intervalos", logistica_equivalente)
    monkeypatch.setattr(comando.intervalo, "retiradas", retiradas_da_logistica)
    comando.main(["--fase", "3", "--medida", str(saida)])
    (fase_3,) = saida.parent.glob("fase3-medida-*")
    retiradas = pd.read_csv(fase_3 / "retiradas.csv", keep_default_na=False, dtype=str)
    logistica = retiradas[retiradas["modelo"] == "logistica"].set_index("ano_retirado")
    categorias, nomes = valores["estabilidade"]["categorias"], valores["desfecho"]["desfechos"]
    assert (logistica["categoria_completo"] == categorias[2]).all() and logistica.loc[
        "2015", "largura_completo_pp"
    ] == "10.00"
    desfechos = pd.read_csv(fase_3 / "desfechos.csv", keep_default_na=False, dtype=str).set_index("modelo")
    tabela = pd.read_csv(fase_3 / "tabela-medida.csv", keep_default_na=False).set_index("modelo")
    if muda_em_2019:
        assert logistica.loc["2019", ["d_publicado", "categoria_d", "muda_categoria"]].tolist() == [
            "-30.00;-20.00",
            categorias[0],
            "sim",
        ]
        assert (logistica.drop(index="2019")["muda_categoria"] == "nao").all()
        esperado = (nomes[5], "4", "1 de 11 retiradas mudam a categoria")
    else:
        assert (logistica["muda_categoria"] == "nao").all() and (logistica["largura_pp"] == "10.00").all()
        esperado = (nomes[3], "3", "nenhuma de 11 retiradas muda a categoria")
    assert tuple(desfechos.loc["logistica", ["desfecho", "passo", "estabilidade"]]) == esperado
    assert tabela.loc["logistica", "desfecho"] == esperado[0]  # sem marca
    assert (desfechos.drop(index="logistica")["passo"] == "2").all()


def _diferenca_so_na_logistica(monkeypatch):
    """Pacote 19: nos testes em que só os rótulos da logística (e os da linha de base) mudam, a diferença pareada roda
    só na logística. No fluxo real, os quatro modelos e a linha de base têm as mesmas linhas; a guarda do pareamento,
    que pararia com os outros três, tem teste em `test_diferenca.py`."""
    original = comando.diferenca.intervalos_das_diferencas
    monkeypatch.setattr(
        comando.diferenca,
        "intervalos_das_diferencas",
        lambda teste_, base_, modelos, *a, **k: original(teste_, base_, ["logistica"], *a, **k),
    )


@pytest.mark.rf("RF21", "RF37", "RF16", "RF22")
def test_a5_retirada_ignorada_no_comando_chega_a_desfechos_e_a_celula(fase_2_registrada, monkeypatch):
    """Crítica do pacote 12, A5 e A3: "sobe" nos dias de alta da logística só em 2018; a retirada de 2018 é ignorada e
    listada, e a logística, forçada ao passo 3, sai com "1 ignoradas" e "[10 de 11 retiradas válidas]" na célula."""
    _, _, saida = fase_2_registrada
    valores = comando.manifesto.carregar()
    valores["intervalo"]["B"] = 100
    valores["intervalo"]["blocos"] = 5
    valores["intervalo"]["blocos_sensibilidade"] = 10  # pacote 14, A3
    monkeypatch.setattr(comando.manifesto, "carregar", lambda: valores)
    teste = comando._previsoes_lidas(saida / "previsoes-teste.csv")
    alta_fora_de_2018 = (
        (teste["modelo"] == "logistica") & (teste["estado_200"] == "alta") & ~teste["data"].str.startswith("2018")
    )
    teste.loc[alta_fora_de_2018, "rotulo"] = 0
    teste.to_csv(saida / "previsoes-teste.csv", index=False, lineterminator="\n")
    base = comando._previsoes_lidas(saida / "previsoes-linha-de-base.csv")  # os mesmos rótulos na base (pacote 19)
    base.loc[(base["estado_200"] == "alta") & ~base["data"].str.startswith("2018"), "rotulo"] = 0
    base.to_csv(saida / "previsoes-linha-de-base.csv", index=False, lineterminator="\n")
    _diferenca_so_na_logistica(monkeypatch)
    monkeypatch.setattr(comando, "conferir_origem_da_etapa_b", lambda pasta: pasta)  # origem conferida em outro teste
    intervalos_originais, retiradas_originais = comando.intervalo.intervalos, comando.intervalo.retiradas

    def logistica_equivalente(contagens, valores_, **kwargs):
        tabela, replicas = intervalos_originais(contagens, valores_, **kwargs)
        if kwargs.get("segmentos") is None and contagens["modelo"].nunique() > 1:  # só o completo, sem o T9
            for medida, par in {"ab_alta": (0.55, 0.65), "ab_baixa": (0.45, 0.6), "d": (-0.05, 0.05)}.items():
                alvo = (tabela["modelo"] == "logistica") & (tabela["medida"] == medida)
                tabela.loc[alvo, ["inferior", "superior"]] = par
        return tabela, replicas

    def validas_dentro(contagens, valores_):
        tabela = retiradas_originais(contagens, valores_)
        alvo = (tabela["modelo"] == "logistica") & (tabela["situacao"] == "valida")
        tabela.loc[alvo, ["inferior_d", "superior_d"]] = (-0.06, 0.04)
        return tabela

    monkeypatch.setattr(comando.intervalo, "intervalos", logistica_equivalente)
    monkeypatch.setattr(comando.intervalo, "retiradas", validas_dentro)
    comando.main(["--fase", "3", "--medida", str(saida)])
    (fase_3,) = saida.parent.glob("fase3-medida-*")
    retiradas = pd.read_csv(fase_3 / "retiradas.csv", keep_default_na=False, dtype=str)
    logistica = retiradas[retiradas["modelo"] == "logistica"].set_index("ano_retirado")
    assert logistica.loc["2018", "situacao"] == "ignorada"
    assert logistica.loc["2018", "motivo"].endswith("alta com rótulos [0]")
    assert (logistica.drop(index="2018")["situacao"] == "valida").all()
    desfechos = pd.read_csv(fase_3 / "desfechos.csv", keep_default_na=False, dtype=str).set_index("modelo")
    nomes = valores["desfecho"]["desfechos"]
    colunas = ["desfecho", "passo", "estabilidade", "retiradas_validas", "retiradas_ignoradas"]
    assert tuple(desfechos.loc["logistica", colunas]) == (
        nomes[3],
        "3",
        "nenhuma de 10 retiradas muda a categoria; 1 ignoradas",
        "10",
        "1",
    )
    tabela = pd.read_csv(fase_3 / "tabela-medida.csv", keep_default_na=False).set_index("modelo")
    assert tabela.loc["logistica", "desfecho"] == nomes[3] + " [10 de 11 retiradas válidas]"


@pytest.mark.rf("RF21", "RF37")
def test_a5_fase_3_para_antes_de_ler_a_origem_se_a_estabilidade_do_manifesto_mudar(fase_2_registrada, monkeypatch):
    """Crítica do pacote 12, A5: a guarda de `[estabilidade]` vem antes da origem, como a do desfecho."""
    _, registros, saida = fase_2_registrada
    linhas = len(registros)
    valores = comando.manifesto.carregar()
    valores["estabilidade"]["emenda"] = "datas do ano retiradas; blocos atravessam a emenda"
    monkeypatch.setattr(comando.manifesto, "carregar", lambda: valores)
    lidas = []
    monkeypatch.setattr(comando, "conferir_origem_da_etapa_b", lambda pasta: lidas.append(pasta) or pasta)
    with pytest.raises(ValueError, match=r"\[estabilidade\] emenda"):
        comando.main(["--fase", "3", "--medida", str(saida)])
    assert lidas == [] and len(registros) == linhas and not list(saida.parent.glob("fase3-medida-*"))


@pytest.mark.rf("RF16", "RF22", "RF29")
def test_pacote_11_tipo_de_dia_sem_uma_classe_da_nao_estimavel_de_ponta_a_ponta(fase_2_registrada, monkeypatch):
    """Crítica do pacote 10, A4: a logística sem "sobe" nos dias de baixa chega ao desfecho sem parar a etapa B."""
    _, registros, saida = fase_2_registrada
    valores = comando.manifesto.carregar()
    valores["intervalo"]["B"] = 200
    valores["intervalo"]["blocos"] = 5
    valores["intervalo"]["blocos_sensibilidade"] = 10  # pacote 14, A3
    monkeypatch.setattr(comando.manifesto, "carregar", lambda: valores)
    teste = comando._previsoes_lidas(saida / "previsoes-teste.csv")
    baixa_da_logistica = (teste["modelo"] == "logistica") & (teste["estado_200"] == "baixa")
    teste.loc[baixa_da_logistica, "rotulo"] = 0
    teste.to_csv(saida / "previsoes-teste.csv", index=False, lineterminator="\n")
    base = comando._previsoes_lidas(saida / "previsoes-linha-de-base.csv")  # os mesmos rótulos na base (A3)
    base.loc[base["estado_200"] == "baixa", "rotulo"] = 0
    base.to_csv(saida / "previsoes-linha-de-base.csv", index=False, lineterminator="\n")
    monkeypatch.setattr(comando, "conferir_origem_da_etapa_b", lambda pasta: pasta)  # origem conferida em outro teste
    _diferenca_so_na_logistica(monkeypatch)
    comando.main(["--fase", "3", "--medida", str(saida)])
    (fase_3,) = saida.parent.glob("fase3-medida-*")
    tabela = pd.read_csv(fase_3 / "tabela-medida.csv", keep_default_na=False).set_index("modelo")
    nomes = valores["desfecho"]["desfechos"]
    assert tabela.loc["logistica", "desfecho"].split(" [T9")[0] == nomes[0]  # o T9 destes dados pode marcar
    assert tabela.loc["logistica", "ab_baixa"] == "" and tabela.loc["logistica", "intervalo_d"] == "nan;nan"
    assert tabela.loc["logistica", "descarte"] == 1.0 and int(tabela.loc["logistica", "ativo_dias_baixa"]) > 0
    assert float(tabela.loc["logistica", "taxa_base_baixa"]) == 0.0  # A6
    verificacoes = pd.read_csv(fase_3 / "verificacoes.csv", keep_default_na=False)
    assert (verificacoes.loc[verificacoes["verificacao"] == "RF39", "nota"].str.contains("indefinida")).any()
    sem_marca = tabela.drop(index="logistica")["desfecho"].str.split(" [T9", regex=False).str[0]
    assert (sem_marca != nomes[0]).all()  # os outros três seguem a regra
    desfechos = pd.read_csv(fase_3 / "desfechos.csv", keep_default_na=False).set_index("modelo")
    assert desfechos.loc["logistica", "passo"] == 1 and "baixa com rótulos [0]" in desfechos.loc["logistica", "motivo"]
    assert "Desfecho (RF22, RF36)" in (fase_3 / "relatorio-execucao.md").read_text("utf-8")
    diferencas = pd.read_csv(fase_3 / comando.diferenca.ARQUIVO, keep_default_na=False)  # V5: sem limites, com motivo
    assert (diferencas["validas"] == 0).all() and set(diferencas["motivo"]) == {comando.diferenca.SEM_LIMITES}
    with pytest.raises(ValueError, match="sem uma das classes|indefinida"):  # a Fase 2, sem desfecho, continua parando
        comando.main(["--fase", "2", "--medida", str(saida)])


@pytest.mark.rf("RF20", "RF22")
def test_a4_sem_intervalo_com_as_classes_no_teste_da_passo_1b_no_comando(fase_2_registrada, monkeypatch):
    """Crítica do pacote 11, A4: todas as réplicas da logística descartadas com as duas classes no teste."""
    _, _, saida = fase_2_registrada
    valores = comando.manifesto.carregar()
    valores["intervalo"]["B"] = 100
    valores["intervalo"]["blocos"] = 5
    valores["intervalo"]["blocos_sensibilidade"] = 10  # pacote 14, A3
    monkeypatch.setattr(comando.manifesto, "carregar", lambda: valores)
    original = comando.intervalo.intervalos

    def todas_descartadas_na_logistica(contagens, valores_, **kwargs):
        tabela, replicas = original(contagens, valores_, **kwargs)
        if kwargs.get("segmentos") is not None:  # pacote 12: as retiradas ficam como saem
            return tabela, replicas
        logistica = tabela["modelo"] == "logistica"
        tabela.loc[logistica, ["inferior", "superior"]] = float("nan")
        tabela.loc[logistica, "motivo"] = "todas as réplicas descartadas"
        replicas.loc[replicas["modelo"] == "logistica", "taxa_descarte"] = 1.0
        return tabela, replicas

    monkeypatch.setattr(comando.intervalo, "intervalos", todas_descartadas_na_logistica)
    comando.main(["--fase", "3", "--medida", str(saida)])
    (fase_3,) = saida.parent.glob("fase3-medida-*")
    desfechos = pd.read_csv(fase_3 / "desfechos.csv", keep_default_na=False, dtype=str).set_index("modelo")
    assert desfechos.loc["logistica", "passo"] == "1b"
    assert desfechos.loc["logistica", "desfecho"] == valores["desfecho"]["desfechos"][0]
    tabela = pd.read_csv(fase_3 / "tabela-medida.csv", keep_default_na=False).set_index("modelo")
    assert tabela.loc["logistica", "intervalo_d"] == "nan;nan" and tabela.loc["logistica", "ab_alta"] != ""
    assert "Passo `1b`" in (fase_3 / "relatorio-execucao.md").read_text("utf-8")


@pytest.mark.rf("RF22")
def test_pacote_11_fase_3_para_antes_de_ler_a_origem_se_a_fronteira_do_manifesto_mudar(fase_2_registrada, monkeypatch):
    _, registros, saida = fase_2_registrada
    linhas = len(registros)
    valores = comando.manifesto.carregar()
    valores["desfecho"]["fronteira"] = "round(x, 2)"
    monkeypatch.setattr(comando.manifesto, "carregar", lambda: valores)
    lidas = []
    monkeypatch.setattr(comando, "conferir_origem_da_etapa_b", lambda pasta: lidas.append(pasta) or pasta)
    with pytest.raises(ValueError, match="fronteira"):
        comando.main(["--fase", "3", "--medida", str(saida)])
    assert lidas == [] and len(registros) == linhas and not list(saida.parent.glob("fase3-medida-*"))


@pytest.mark.rf("RF19")
def test_pacote_15_fase_3_sem_ate_selecao_e_opcoes_avulsas_sozinhas():
    """Pacote 15: `--fase 3` sem `--medida` é a congelada; `--ate-selecao` não vale na Fase 3; `--comparar` e
    `--congelar` vão sem `--fase`."""
    for argumentos in (
        ["--fase", "3", "--ate-selecao"],
        ["--fase", "3", "--ate-selecao", "--medida", "x"],
        [],
        ["--comparar", "a", "b", "--fase", "3"],
        ["--congelar", "a", "b", "--medida", "x"],
        ["--comparar", "a", "b", "--congelar", "c", "d"],
        ["--comparar", "a", "b", "--ate-selecao"],  # crítica do pacote 15, M17
    ):
        with pytest.raises(SystemExit):
            comando.main(argumentos)


@pytest.mark.rf("RF29", "RNF7")
@pytest.mark.parametrize("falha", ["commit", "tag", "numpy"])
def test_a1_fase_3_para_antes_de_ler_a_origem_sem_commit_limpo_tag_ou_numpy_do_manifesto(
    fase_2_registrada, monkeypatch, falha
):
    _, registros, saida = fase_2_registrada
    linhas = len(registros)

    def falhar(*args):
        raise RuntimeError(f"falha plantada: {falha}")

    lidas = []
    monkeypatch.setattr(comando, "conferir_origem_da_etapa_b", lambda pasta: lidas.append(pasta) or pasta)
    alvo = {"commit": "commit_limpo", "tag": "conferir_tag_do_manifesto"}.get(falha)
    if alvo:
        monkeypatch.setattr(comando, alvo, falhar)
    else:
        monkeypatch.setattr(comando.intervalo, "conferir_versao_do_gerador", falhar)
    with pytest.raises(RuntimeError, match="falha plantada"):
        comando.main(["--fase", "3", "--medida", str(saida)])
    assert lidas == [] and len(registros) == linhas and not list(saida.parent.glob("fase3-medida-*"))


def _marcas_esperadas(fase_3, valores) -> dict[str, str]:
    """A marca do pacote 14 de cada modelo, refeita dos dois CSV de intervalos gravados: o desfecho dos passos 1 a 3,
    com a direção, nos blocos principais e nos de sensibilidade (decisão do autor de 09/11, crítica do pacote 14,
    A2)."""
    blocos = valores["intervalo"]["blocos_sensibilidade"]
    principal = pd.read_csv(fase_3 / "intervalos.csv", float_precision="round_trip")
    sensibilidade_ = pd.read_csv(fase_3 / f"intervalos-blocos-{blocos}.csv", float_precision="round_trip")
    desfechos = pd.read_csv(fase_3 / "desfechos.csv", keep_default_na=False, dtype=str).set_index("modelo")
    marcas = {}
    for modelo in desfechos.index:
        sem_classe = desfechos.loc[modelo, "motivo"] if desfechos.loc[modelo, "passo"] == "1" else ""
        decisoes = []
        for tabela in (principal, sensibilidade_):
            parte = tabela[tabela["modelo"] == modelo].set_index("medida")
            limites = {m: (parte.loc[m, "inferior"], parte.loc[m, "superior"]) for m in ("ab_alta", "ab_baixa", "d")}
            decisoes.append(comando.desfecho.decidir(limites, valores, sem_classe=sem_classe))
        antes, depois = decisoes
        if (antes["desfecho"], antes["direcao"]) == (depois["desfecho"], depois["direcao"]):
            marcas[modelo] = ""
        else:
            texto = f"{depois['desfecho']} ({depois['direcao']})" if depois["direcao"] else depois["desfecho"]
            marcas[modelo] = f" [blocos de {blocos}: {texto}]"
    return marcas


def _muda_lida(fase_3) -> dict[str, str]:
    """`muda_categoria` de cada modelo nas linhas do RF26 de `verificacoes.csv`."""
    leituras = pd.read_csv(fase_3 / "verificacoes.csv", keep_default_na=False, dtype=str)
    muda = leituras[(leituras["verificacao"] == "RF26") & (leituras["medida"] == "muda_categoria")]
    return dict(zip(muda["modelo"], muda["valor"], strict=True))


def _fase_3_pequena(monkeypatch):
    valores = comando.manifesto.carregar()
    valores["intervalo"]["B"] = 100
    valores["intervalo"]["blocos"] = 5
    valores["intervalo"]["blocos_sensibilidade"] = 10  # pacote 14, A3
    monkeypatch.setattr(comando.manifesto, "carregar", lambda: valores)
    return valores


@pytest.mark.rf("RF31", "RF29", "RF16")
def test_pacote_13_fase_3_publica_o_t9_no_csv_no_relatorio_e_na_saida(fase_2_registrada, monkeypatch, capsys):
    _, _, saida = fase_2_registrada
    _fase_3_pequena(monkeypatch)
    comando.main(["--fase", "3", "--medida", str(saida)])
    (fase_3,) = saida.parent.glob("fase3-medida-*")
    t9 = pd.read_csv(fase_3 / "t9.csv", keep_default_na=False, dtype=str)
    assert list(t9["medida"]) == ["ab_alta", "ab_baixa", "d"] and set(t9["ativo"]) == {"LREN3"}
    assert set(t9["modelo"]) == {"logistica"} and set(t9["B"]) == {"100"} and set(t9["blocos_permuta"]) == {"10"}
    assert set(t9["contem_referencia"]) <= {"sim", "nao"} and set(t9["sorteios_nulo"]) == {"1000"}
    resultado = "passou" if (t9.loc[t9["no_criterio"] == "sim", "contem_referencia"] == "sim").all() else "falhou"
    assert set(t9["resultado"]) == {resultado}  # crítica do pacote 13, A4
    relatorio = (fase_3 / "relatorio-execucao.md").read_text("utf-8")
    assert "## T9: centragem da máquina de medida (RF31)" in relatorio
    assert f"**Resultado: {resultado}.**" in relatorio and "T9" not in " ".join(comando.FORA_FASE_3)
    assert "Centro do nulo" in relatorio and "1000 sorteios" in relatorio and "Resolução" in relatorio  # A1, A2
    assert relatorio.index("## T9") < relatorio.index("## Teste de estabilidade")
    assert "t9.csv" in (fase_3 / "SHA256SUMS").read_text("utf-8")
    assert f"T9 (LREN3 x logistica, rótulos permutados em blocos): {resultado}" in capsys.readouterr().out
    tabela = pd.read_csv(fase_3 / "tabela-medida.csv", keep_default_na=False)
    marca = comando.centragem.MARCAS.get(resultado, "")
    assert all(celula.endswith(marca) for celula in tabela["desfecho"])
    assert tabela["desfecho"].str.contains("[T9", regex=False).any() == (resultado != "passou")


@pytest.mark.rf("RF31", "RF16")
@pytest.mark.parametrize("resultado", ["falhou", "nao avaliavel"])
def test_pacote_13_t9_que_falha_nao_para_a_etapa_b_e_marca_a_tabela(fase_2_registrada, monkeypatch, resultado):
    """T9 não é teste de vazamento (RNF2 não se aplica): a falha fica registrada, a célula do desfecho de cada modelo
    leva a marca (crítica do pacote 13, A4) e a etapa B segue; `desfechos.csv` não muda."""
    _, registros, saida = fase_2_registrada
    _fase_3_pequena(monkeypatch)
    original = comando.centragem.t9

    def t9_forcado(*args, **kwargs):
        tabela, _ = original(*args, **kwargs)
        return tabela.assign(resultado=resultado), resultado

    monkeypatch.setattr(comando.centragem, "t9", t9_forcado)
    comando.main(["--fase", "3", "--medida", str(saida)])
    (fase_3,) = saida.parent.glob("fase3-medida-*")
    assert f"**Resultado: {resultado}.**" in (fase_3 / "relatorio-execucao.md").read_text("utf-8")
    tabela = pd.read_csv(fase_3 / "tabela-medida.csv", keep_default_na=False).set_index("modelo")
    desfechos = pd.read_csv(fase_3 / "desfechos.csv", keep_default_na=False).set_index("modelo")
    for modelo in tabela.index:
        assert tabela.loc[modelo, "desfecho"].endswith(comando.centragem.MARCAS[resultado])
        assert "T9" not in desfechos.loc[modelo, "desfecho"]
    assert set(pd.read_csv(fase_3 / "t9.csv", keep_default_na=False)["resultado"]) == {resultado}
    assert registros[-1]["comando"].startswith("python -m avaliacao --fase 3")


@pytest.mark.rf("RF31")
def test_pacote_13_t9_roda_antes_dos_intervalos(fase_2_registrada, monkeypatch):
    """Crítica do pacote 13, A5: um T9 que não roda para a etapa B antes dos 12 intervalos e das retiradas."""
    _, registros, saida = fase_2_registrada
    linhas = len(registros)
    _fase_3_pequena(monkeypatch)
    chamados = []
    monkeypatch.setattr(comando.intervalo, "intervalos", lambda *a, **k: chamados.append("intervalos"))

    def t9_que_para(*args, **kwargs):
        raise ValueError("T9: nenhuma previsão (plantado)")

    monkeypatch.setattr(comando.centragem, "t9", t9_que_para)
    with pytest.raises(ValueError, match="plantado"):
        comando.main(["--fase", "3", "--medida", str(saida)])
    (fase_3,) = saida.parent.glob("fase3-medida-*")
    assert chamados == [] and not list(fase_3.iterdir()) and len(registros) == linhas


@pytest.mark.rf("RF31")
def test_pacote_13_fase_3_para_antes_de_ler_a_origem_se_o_t9_do_manifesto_mudar(fase_2_registrada, monkeypatch):
    _, registros, saida = fase_2_registrada
    linhas = len(registros)
    valores = comando.manifesto.carregar()
    valores["t9"]["permuta"] = "rotulos do teste, um a um"
    monkeypatch.setattr(comando.manifesto, "carregar", lambda: valores)
    lidas = []
    monkeypatch.setattr(comando, "conferir_origem_da_etapa_b", lambda pasta: lidas.append(pasta) or pasta)
    with pytest.raises(ValueError, match=r"\[t9\] permuta"):
        comando.main(["--fase", "3", "--medida", str(saida)])
    assert lidas == [] and len(registros) == linhas and not list(saida.parent.glob("fase3-medida-*"))


@pytest.mark.rf("RNF1", "RF35")
def test_pacote_13_reproducao_duas_execucoes_da_fase_3_dao_os_mesmos_arquivos(fase_2_registrada, monkeypatch):
    """RNF1, no comando: duas execuções da etapa B, a mesma semente, os mesmos números. Fora o relatório, que traz
    horários, durações e memória, todo arquivo é igual byte a byte; o relatório, igual sem esses campos."""
    _, _, saida = fase_2_registrada
    _fase_3_pequena(monkeypatch)
    comando.main(["--fase", "3", "--medida", str(saida)])
    (primeira,) = saida.parent.glob("fase3-medida-*")
    primeira = primeira.rename(saida.parent / "primeira")  # a pasta leva o segundo do início no nome
    comando.main(["--fase", "3", "--medida", str(saida)])
    (segunda,) = saida.parent.glob("fase3-medida-*")
    a, b = somas(primeira), somas(segunda)
    assert set(a) == set(b) and {
        "t9.csv",
        "intervalos.csv",
        "retiradas.csv",
        "desfechos.csv",
        "intervalos-blocos-10.csv",
    } <= set(a)
    assert {nome for nome in a if a[nome] != b[nome]} <= {"relatorio-execucao.md"}
    relatorios = [sem_tempos((p / "relatorio-execucao.md").read_text("utf-8")) for p in (primeira, segunda)]
    assert relatorios[0] == relatorios[1]
    # G16 (pacote 16): a máscara do `--comparar` também iguala os dois relatórios reais do comando.
    brutos = [(p / "relatorio-execucao.md").read_text("utf-8") for p in (primeira, segunda)]
    assert comando.congelada.relatorio_sem_volateis(brutos[0]) == comando.congelada.relatorio_sem_volateis(brutos[1])


@pytest.mark.rf("RNF1", "RF35")
def test_pacote_13_reproducao_em_dois_processos_com_hash_seed_diferente(fase_2_registrada, tmp_path):
    """Crítica do pacote 13, A3: a etapa B da Fase 3 em dois processos Python novos, com `PYTHONHASHSEED` 1 e 2, grava
    os mesmos arquivos, salvo o relatório (igual sem horários, durações e memória)."""
    _, _, origem = fase_2_registrada
    ajustes = {"intervalo": {"B": 100, "blocos": 5, "blocos_sensibilidade": 10}}
    pastas = [tmp_path / "processo-1", tmp_path / "processo-2"]
    for semente_hash, pasta in enumerate(pastas, start=1):
        etapa_b_em_outro_processo(origem, pasta, tmp_path / "registro.tsv", ajustes, semente_hash)
    a, b = somas(pastas[0]), somas(pastas[1])
    assert set(a) == set(b) and "t9.csv" in a
    assert {nome for nome in a if a[nome] != b[nome]} <= {"relatorio-execucao.md"}
    relatorios = [sem_tempos((p / "relatorio-execucao.md").read_text("utf-8")) for p in pastas]
    assert relatorios[0] == relatorios[1]


@pytest.mark.rf("RNF1", "RF35")
def test_g5_etapa_b_roda_sem_scikit_learn_e_grava_os_mesmos_arquivos(fase_2_registrada, tmp_path):
    """Pacote 16 (G5, decisão do autor de 13/11/2026): a etapa B não importa o treino. Num processo em que o
    scikit-learn não pode ser importado, ela roda e grava os mesmos arquivos que num processo com ele (salvo o
    relatório, igual sem as linhas voláteis)."""
    _, _, origem = fase_2_registrada
    ajustes = {"intervalo": {"B": 100, "blocos": 5, "blocos_sensibilidade": 10}}
    com, sem = tmp_path / "com-sklearn", tmp_path / "sem-sklearn"
    etapa_b_em_outro_processo(origem, com, tmp_path / "registro.tsv", ajustes, 1)
    etapa_b_em_outro_processo(origem, sem, tmp_path / "registro.tsv", ajustes, 1, sem_sklearn=True)
    a, b = somas(com), somas(sem)
    assert set(a) == set(b) and "desfechos.csv" in a
    assert {nome for nome in a if a[nome] != b[nome]} <= {"relatorio-execucao.md"}
    relatorios = [
        comando.congelada.relatorio_sem_volateis((p / "relatorio-execucao.md").read_text("utf-8")) for p in (com, sem)
    ]
    assert relatorios[0] == relatorios[1]


@pytest.mark.rf("RNF1")
def test_g5_ponto_de_entrada_carrega_sem_importar_o_scikit_learn():
    # O comando inteiro (`avaliacao.__main__`, com `execucao` e `modelos`) carrega sem o scikit-learn: ele só entra
    # quando um modelo é construído ou treinado. O treino, sem ele, para com o erro de import.
    import subprocess
    import sys

    from apoio_reproducao import SEM_SKLEARN, SRC

    codigo = SEM_SKLEARN + (
        "import avaliacao.__main__, avaliacao.modelos as m\n"
        "assert 'sklearn' not in [n.split('.')[0] for n in sys.modules if sys.modules[n] is not None]\n"
        "try:\n"
        "    m.construir('arvore', 3, 0, avaliacao.__main__.manifesto.carregar())\n"
        "except ImportError:\n"
        "    print('treino sem sklearn: ImportError')\n"
    )
    feito = subprocess.run(
        [sys.executable, "-B", "-c", codigo],
        env={**__import__("os").environ, "PYTHONPATH": str(SRC), "PYTHONIOENCODING": "utf-8"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert feito.returncode == 0, feito.stderr[-2000:]
    assert "treino sem sklearn: ImportError" in feito.stdout


def _independente_d(teste: pd.DataFrame, modelo: str, coluna: str) -> float:
    """d de um modelo sem sementes, contado à mão: AB = média do acerto nas duas classes de cada tipo de dia."""
    parte = teste[teste["modelo"] == modelo]
    ab = {}
    for tipo in ("alta", "baixa"):
        do_tipo = parte[parte[coluna] == tipo]
        acertos = [(do_tipo.loc[do_tipo["rotulo"] == c, "previsao"] == c).mean() for c in (0, 1)]
        ab[tipo] = sum(acertos) / 2
    return ab["baixa"] - ab["alta"]


def _episodios_a_mao(teste: pd.DataFrame) -> dict[str, int]:
    tipos = teste.drop_duplicates("data").sort_values("data")["estado_200"].tolist()
    contagem = {"alta": 0, "baixa": 0}
    for i, tipo in enumerate(tipos):
        if i == 0 or tipos[i - 1] != tipo:
            contagem[tipo] += 1
    return contagem


@pytest.mark.rf("RF25", "RF26", "RF16", "RF29")
def test_pacote_14_fase_3_publica_as_regras_alternativas_os_blocos_de_20_e_os_episodios(
    fase_2_registrada, monkeypatch, capsys
):
    _, _, saida = fase_2_registrada
    valores = _fase_3_pequena(monkeypatch)
    comando.main(["--fase", "3", "--medida", str(saida)])
    (fase_3,) = saida.parent.glob("fase3-medida-*")
    teste = comando._previsoes_lidas(saida / "previsoes-teste.csv")
    leituras = pd.read_csv(fase_3 / "verificacoes.csv", keep_default_na=False, dtype=str)
    rf25 = leituras[leituras["verificacao"] == "RF25"]
    for modelo in ("logistica", "hist_gradient_boosting"):  # sem sementes: d contado à mão
        for n in (100, 250):
            linha = rf25[(rf25["modelo"] == modelo) & (rf25["medida"] == f"d_media_{n}")]
            assert float(linha["valor"].iloc[0]) == pytest.approx(_independente_d(teste, modelo, f"estado_{n}"))
    assert list(rf25.loc[rf25["medida"].str.startswith("datas_que_mudam"), "valor"]) == ["3", "3"]
    blocos = pd.read_csv(fase_3 / "intervalos-blocos-10.csv")
    assert len(blocos) == 12 and (blocos["blocos"] == 10).all() and (blocos["B"] == valores["intervalo"]["B"]).all()
    assert list(dict.fromkeys(blocos["modelo"])) == ["logistica", "arvore", "random_forest", "hist_gradient_boosting"]
    assert "intervalos-blocos-10.csv" in (fase_3 / "SHA256SUMS").read_text("utf-8")
    rf26 = leituras[leituras["verificacao"] == "RF26"]
    episodios = rf26[rf26["medida"] == "episodios"].set_index("estado")["valor"].astype(int).to_dict()
    assert episodios == _episodios_a_mao(teste)
    muda = rf26[rf26["medida"] == "muda_categoria"]
    assert list(muda["modelo"]) == ["logistica", "arvore", "random_forest", "hist_gradient_boosting"]
    tabela = pd.read_csv(fase_3 / "tabela-medida.csv", keep_default_na=False).set_index("modelo")
    desfechos = pd.read_csv(fase_3 / "desfechos.csv", keep_default_na=False).set_index("modelo")
    marcas = _marcas_esperadas(fase_3, valores)
    assert _muda_lida(fase_3) == {m: "sim" if marca else "nao" for m, marca in marcas.items()}
    for modelo in tabela.index:  # a nota dos blocos vai na tabela, não em desfechos.csv
        assert tabela.loc[modelo, "desfecho"].split(" [T9")[0] == desfechos.loc[modelo, "desfecho"] + marcas[modelo]
    relatorio = (fase_3 / "relatorio-execucao.md").read_text("utf-8")
    assert "## Verificações de sensibilidade, fora dos 12 intervalos (RF25, RF26)" in relatorio
    assert "RF40, RF25, RF26)" in relatorio and "pacote 14" not in " ".join(comando.FORA_FASE_3)
    assert relatorio.index("## Desfecho") < relatorio.index("## Verificações de sensibilidade")
    secao = relatorio[relatorio.index("## Verificações de sensibilidade") :]
    assert "largura_razao" in secao and "desfecho_passos_1_3_principal" in secao  # a tabela da comparação (V04)
    cabecalho = r"estado +episodios +datas +maior +com_bloco +com_bloco_sensibilidade +longos"
    assert re.search(cabecalho, secao)  # a tabela dos episódios, não só a prosa (V05; A7)
    assert "Blocos de 10: " in capsys.readouterr().out


@pytest.mark.rf("RF26", "RF16", "RF22", "RF31")
@pytest.mark.parametrize("passo", ["2", "3"])
def test_pacote_14_so_o_desfecho_dos_passos_1_a_3_marca_a_tabela(fase_2_registrada, monkeypatch, capsys, passo):
    """Decisão do autor de 09/11 (crítica do pacote 14, A2). Blocos de 10 iguais aos de 5, salvo o d da logística, que
    vai para baixo de -10. Com a logística no passo 2 nos dois (os dados sintéticos), a categoria de d muda, mas não há
    nota; forçada ao passo 3 nos dois, o desfecho dos passos 1 a 3 vira "assimetria" e só ela leva a marca, antes da do
    T9, que aqui falha (crítica do pacote 14, A3, N04)."""
    _, _, saida = fase_2_registrada
    valores = _fase_3_pequena(monkeypatch)
    nomes, categorias = valores["desfecho"]["desfechos"], valores["estabilidade"]["categorias"]
    original, original_t9 = comando.intervalo.intervalos, comando.centragem.t9

    def blocos_iguais_salvo_logistica(contagens, valores_, **kwargs):
        if kwargs.get("segmentos") is not None or contagens["modelo"].nunique() == 1:
            return original(contagens, valores_, **kwargs)  # retiradas e T9 como saem
        tabela, replicas = original(contagens, valores_, **{k: v for k, v in kwargs.items() if k != "blocos"})
        logistica = tabela["modelo"] == "logistica"
        if passo == "3":
            for medida, par in {"ab_alta": (0.55, 0.65), "d": (-0.05, 0.05)}.items():
                tabela.loc[logistica & (tabela["medida"] == medida), ["inferior", "superior"]] = par
        if kwargs.get("blocos") == 10:
            tabela.loc[logistica & (tabela["medida"] == "d"), ["inferior", "superior"]] = (-0.30, -0.20)
            return tabela.assign(blocos=10), replicas.assign(blocos=10)
        return tabela, replicas

    def t9_que_falha(*args, **kwargs):
        tabela, _ = original_t9(*args, **kwargs)
        return tabela.assign(resultado="falhou"), "falhou"

    monkeypatch.setattr(comando.intervalo, "intervalos", blocos_iguais_salvo_logistica)
    monkeypatch.setattr(comando.centragem, "t9", t9_que_falha)
    comando.main(["--fase", "3", "--medida", str(saida)])
    (fase_3,) = saida.parent.glob("fase3-medida-*")
    tabela = pd.read_csv(fase_3 / "tabela-medida.csv", keep_default_na=False).set_index("modelo")
    desfechos = pd.read_csv(fase_3 / "desfechos.csv", keep_default_na=False).set_index("modelo")
    leituras = pd.read_csv(fase_3 / "verificacoes.csv", keep_default_na=False, dtype=str)
    categoria = leituras[(leituras["medida"] == "categoria_d") & (leituras["modelo"] == "logistica")].iloc[0]
    assert categoria["valor"] == categorias[0]  # a categoria de d muda nos dois casos; sai como leitura
    marca_t9 = comando.centragem.MARCAS["falhou"]
    saida_do_comando = capsys.readouterr().out
    if passo == "2":
        assert _muda_lida(fase_3) == dict.fromkeys(tabela.index, "nao")
        for modelo in tabela.index:
            assert tabela.loc[modelo, "desfecho"] == desfechos.loc[modelo, "desfecho"] + marca_t9
        assert "Blocos de 10: nenhuma categoria muda" in saida_do_comando
    else:
        marca = f" [blocos de 10: {nomes[2]} ({categorias[0]})]"
        assert _muda_lida(fase_3) == {"logistica": "sim", "arvore": "nao", "random_forest": "nao"} | {
            "hist_gradient_boosting": "nao"
        }
        celula = tabela.loc["logistica", "desfecho"]
        assert celula.startswith(desfechos.loc["logistica", "desfecho"]) and celula.endswith(marca + marca_t9)
        for modelo in tabela.drop(index="logistica").index:
            assert tabela.loc[modelo, "desfecho"] == desfechos.loc[modelo, "desfecho"] + marca_t9
        assert "Blocos de 10: categoria muda em logistica" in saida_do_comando
    assert not desfechos["desfecho"].str.contains("blocos de", regex=False).any()  # o desfecho segue os blocos de 5


@pytest.mark.rf("RF25", "RF26")
def test_pacote_14_fase_3_para_antes_de_ler_a_origem_se_as_verificacoes_do_manifesto_mudarem(
    fase_2_registrada, monkeypatch
):
    _, registros, saida = fase_2_registrada
    linhas = len(registros)
    valores = comando.manifesto.carregar()
    valores["intervalo"]["blocos_sensibilidade"] = valores["intervalo"]["blocos"]
    monkeypatch.setattr(comando.manifesto, "carregar", lambda: valores)
    lidas = []
    monkeypatch.setattr(comando, "conferir_origem_da_etapa_b", lambda pasta: lidas.append(pasta) or pasta)
    with pytest.raises(ValueError, match=r"\[intervalo\] blocos_sensibilidade"):
        comando.main(["--fase", "3", "--medida", str(saida)])
    assert lidas == [] and len(registros) == linhas and not list(saida.parent.glob("fase3-medida-*"))


@pytest.mark.rf("RF39", "RF19")
def test_pacote_19_fase_3_publica_a_diferenca_modelo_menos_linha_de_base(fase_2_registrada, monkeypatch):
    """V5 (G10): `diferencas-linha-de-base.csv` com 4 modelos x 2 cortes x 3 medidas, as linhas do RF39 no fim de
    `verificacoes.csv` (depois das do RF26, com a unidade na nota), a seção do relatório (o nível dos 12 e a tabela com
    os limites; crítica do pacote 19, A3) e o arquivo no `SHA256SUMS`. Os 12 intervalos e o desfecho não mudam com ela
    por construção: são calculados antes e não leem a diferença, e ela não altera as previsões que recebe (teste em
    `test_diferenca.py`; crítica do pacote 19, A4)."""
    _, _, saida = fase_2_registrada
    valores = _fase_3_pequena(monkeypatch)
    comando.main(["--fase", "3", "--medida", str(saida)])
    (fase_3,) = saida.parent.glob("fase3-medida-*")
    tabela = pd.read_csv(fase_3 / comando.diferenca.ARQUIVO, keep_default_na=False)
    modelos = list(pd.read_csv(fase_3 / "tabela-medida.csv")["modelo"])
    assert list(dict.fromkeys(tabela["modelo"])) == modelos and len(tabela) == 4 * 2 * 3
    assert list(dict.fromkeys(tabela["linha_de_base"])) == ["linha_base_limiar", "linha_base_taxa_global"]
    assert (tabela["B"] == valores["intervalo"]["B"]).all() and (tabela["blocos"] == 5).all()
    intervalos = pd.read_csv(fase_3 / "intervalos.csv")
    estimativas = intervalos.set_index(["modelo", "medida"])["estimativa"]
    for linha in tabela.itertuples():
        assert linha.estimativa_modelo == estimativas[(linha.modelo, linha.medida)]
    leituras = pd.read_csv(fase_3 / "verificacoes.csv", keep_default_na=False, dtype=str)
    rf39 = leituras[leituras["medida"].str.startswith("intervalo_diferenca")]
    assert len(rf39) == len(tabela) and set(rf39["verificacao"]) == {"RF39"}
    assert rf39.index.min() > leituras[leituras["verificacao"] == "RF26"].index.max()  # no fim, depois do RF26
    assert rf39.index.max() == leituras.index.max()
    assert rf39["nota"].str.startswith("em pp; estimativa ").all()  # A3: as linhas antigas do RF39 estão em fração
    relatorio = (fase_3 / "relatorio-execucao.md").read_text("utf-8")
    assert "## Diferença modelo − linha de base, fora dos 12 intervalos (RF39; V5, G10)" in relatorio
    assert relatorio.index("## Verificações de sensibilidade") < relatorio.index("## Diferença modelo")
    secao = relatorio[relatorio.index("## Diferença modelo") :]
    assert "`limiar` e `taxa_global`" in secao and "Execução: " in secao
    q_inf, q_sup = comando.intervalo.nivel(valores)  # A3 (S03): o nível impresso é o dos 12, do manifesto
    assert f"Nível dos 12 (quantis {q_inf:.6f} e {q_sup:.6f} (alfa 0.05 / (2 x 12)))" in secao.replace("\n", " ")
    inicio = secao.index("```")
    tabela_md = secao[inicio : secao.index("```", inicio + 3)]  # A3 (S04, M07): a tabela da seção, com os limites
    cabecalho = tabela_md.splitlines()[1].split()
    esperado = ["modelo", "linha_de_base", "medida", "estimativa", "inferior", "superior", "validas", "taxa_descarte"]
    assert cabecalho[: len(esperado)] == esperado and len(tabela_md.splitlines()) == 2 + len(tabela)
    assert comando.diferenca.ARQUIVO in (fase_3 / "SHA256SUMS").read_text("utf-8")
    assert "linha de base" not in " ".join(comando.FORA_FASE_3)
    fase_2 = (saida / "medida" / "relatorio-execucao.md").read_text("utf-8")
    assert "## Diferença modelo" not in fase_2 and "V5, pacote 19" in fase_2  # a Fase 2 diz que fica de fora
    assert not list((saida / "medida").glob(comando.diferenca.ARQUIVO))


@pytest.mark.rf("RF39")
def test_pacote_19_fase_3_para_antes_de_ler_a_origem_se_a_linha_de_base_do_manifesto_mudar(
    fase_2_registrada, monkeypatch
):
    _, registros, saida = fase_2_registrada
    linhas = len(registros)
    valores = comando.manifesto.carregar()
    valores["linha_de_base"]["nivel"] = "95%"
    monkeypatch.setattr(comando.manifesto, "carregar", lambda: valores)
    lidas = []
    monkeypatch.setattr(comando, "conferir_origem_da_etapa_b", lambda pasta: lidas.append(pasta) or pasta)
    with pytest.raises(ValueError, match=r"\[linha_de_base\] nivel"):
        comando.main(["--fase", "3", "--medida", str(saida)])
    assert lidas == [] and len(registros) == linhas and not list(saida.parent.glob("fase3-medida-*"))


@pytest.mark.rf("RF25", "RF11")
def test_pacote_14_previsoes_sem_a_coluna_de_uma_regra_param_antes_do_t9(fase_2_registrada, monkeypatch):
    _, registros, saida = fase_2_registrada
    linhas = len(registros)
    _fase_3_pequena(monkeypatch)
    teste = comando._previsoes_lidas(saida / "previsoes-teste.csv")
    teste.drop(columns="estado_250").to_csv(saida / "previsoes-teste.csv", index=False, lineterminator="\n")
    monkeypatch.setattr(comando, "conferir_origem_da_etapa_b", lambda pasta: pasta)  # origem conferida em outro teste
    chamados = []
    monkeypatch.setattr(comando.centragem, "t9", lambda *a, **k: chamados.append("t9"))
    with pytest.raises(ValueError, match="sem a coluna estado_250"):
        comando.main(["--fase", "3", "--medida", str(saida)])
    assert chamados == [] and len(registros) == linhas  # crítica do pacote 14, A5: nem a pasta é criada
    assert not list(saida.parent.glob("fase3-medida-*"))


@pytest.mark.rf("RF26")
def test_pacote_14_bloco_de_sensibilidade_maior_que_o_teste_para_antes_do_t9_e_da_pasta(fase_2_registrada, monkeypatch):
    """Crítica do pacote 14, A5: o bloco de sensibilidade é conferido contra as datas logo depois de ler o teste."""
    _, registros, saida = fase_2_registrada
    linhas = len(registros)
    valores = _fase_3_pequena(monkeypatch)
    valores["intervalo"]["blocos_sensibilidade"] = 41  # as datas sintéticas são 40
    chamados = []
    monkeypatch.setattr(comando.centragem, "t9", lambda *a, **k: chamados.append("t9"))
    with pytest.raises(ValueError, match="blocos_sensibilidade 41 maior que as 40 datas"):
        comando.main(["--fase", "3", "--medida", str(saida)])
    assert chamados == [] and len(registros) == linhas and not list(saida.parent.glob("fase3-medida-*"))


# Pacote 15: a execução congelada (`--fase 3` sem `--medida`), as tabelas em LaTeX, `--comparar` e `--congelar`.

ARQUIVOS_DA_ETAPA_B_FASE_3 = {
    "tabela-medida.csv",
    "tabela-medida.tex",
    "tabela-por-ativo.csv",
    "tabela-por-ativo.tex",
    "nota-precisao-recall.csv",
    "ab-por-janela.csv",
    "verificacoes.csv",
    "intervalos.csv",
    "replicas.csv",
    "retiradas.csv",
    "desfechos.csv",
    "t9.csv",
    "intervalos-blocos-10.csv",
    "diferencas-linha-de-base.csv",
    "relatorio-execucao.md",
    "SHA256SUMS",
}


def _congelada(fase_2_registrada, monkeypatch, nome: str):
    """Roda `--fase 3` (a congelada) sobre os espiões da Fase 2, com o manifesto pequeno, e renomeia a pasta para
    `nome` (a próxima execução pode cair no mesmo segundo). Devolve as chamadas desta execução e a pasta."""
    chamadas, _, saida = fase_2_registrada
    antes = len(chamadas)
    comando.main(["--fase", "3"])
    (pasta,) = saida.parent.glob("fase3-2*")
    return chamadas[antes:], pasta.rename(saida.parent / nome)


def _registro_renomeado(registros, de: str, para: str) -> None:
    """Reescreve no `execucoes.tsv` temporário a `saida` das linhas da pasta renomeada (como se tivesse esse nome)."""
    caminho = comando.REGISTRO
    texto = caminho.read_text("utf-8").replace(f"/{de}/", f"/{para}/")
    caminho.write_text(texto, "utf-8", newline="\n")
    for linha in registros:
        linha["saida"] = linha["saida"].replace(f"/{de}/", f"/{para}/")


def _manifesto_com_a_chave_das_correcoes(monkeypatch):
    """Painel 97, A2: `[eventos] correcoes_sha256` só entra no manifesto depois da última linha conferida; os testes do
    `--congelar` e da história 6 usam o SHA-256 real de `correcoes-proventos.csv`."""
    import hashlib

    carregar = comando.manifesto.carregar

    def com_a_chave():
        valores = carregar()
        caminho = comando.manifesto.RAIZ / valores["eventos"]["correcoes"]
        valores["eventos"].setdefault("correcoes_sha256", hashlib.sha256(caminho.read_bytes()).hexdigest())
        return valores

    monkeypatch.setattr(comando.manifesto, "carregar", com_a_chave)


@pytest.fixture
def congelada_registrada(fase_2_registrada, monkeypatch):
    _manifesto_com_a_chave_das_correcoes(monkeypatch)
    _fase_3_pequena(monkeypatch)
    _, registros, saida = fase_2_registrada
    linhas = len(registros)
    chamadas, pasta = _congelada(fase_2_registrada, monkeypatch, "congelada-1")
    novos = registros[linhas:]
    original = next(p for p in (r["saida"].split("/")[-2] for r in novos[:1]))
    _registro_renomeado(novos, original, "congelada-1")
    return chamadas, novos, pasta


@pytest.mark.rf("RNF1", "RNF7", "RF16", "RF17", "RF29")
def test_pacote_15_congelada_roda_a_etapa_a_e_a_etapa_b_da_fase_3_com_um_comando(congelada_registrada):
    chamadas, registros, pasta = congelada_registrada
    codigos = tuple(comando.manifesto.carregar()["ativos"]["codigos"])
    assert chamadas[:3] == ["tag", "ensaio dos modelos", ("conferir", chamadas[2][1], "a" * 64, 12)]
    assert chamadas[3:] == [
        ("painel", None, codigos),
        "saltos",
        "listados",
        ("teste", "painel inteiro"),
        ("base", "painel inteiro"),
    ]
    assert [r["comando"] for r in registros] == [
        "python -m avaliacao --fase 3  # etapa A",
        "python -m avaliacao --fase 3  # etapa B",
    ]
    assert registros[0]["saida"].endswith("congelada-1/SHA256SUMS")
    assert registros[1]["saida"].endswith("congelada-1/medida/SHA256SUMS")
    assert {p.name for p in pasta.iterdir()} >= {"previsoes-teste.csv", "etapa-a.json", "SHA256SUMS", "medida"}
    assert {p.name for p in (pasta / "medida").iterdir()} == ARQUIVOS_DA_ETAPA_B_FASE_3
    assert hashlib.sha256((pasta / "SHA256SUMS").read_bytes()).hexdigest() == registros[0]["saida_sha256"]
    somas_b = (pasta / "medida" / "SHA256SUMS").read_text("utf-8")
    assert "tabela-medida.tex" in somas_b and "tabela-por-ativo.tex" in somas_b
    tex = (pasta / "medida" / "tabela-medida.tex").read_text("utf-8")
    assert tex.count("commit abc1234;") == 2 and "(etapa A)" not in tex  # o mesmo commit nas duas etapas, uma vez
    assert "tag da execução execucao-congelada-v2; tag do manifesto manifesto-v4" in tex  # crítica do pacote 15, A5
    assert r"Regressão logística & " in tex
    relatorio = (pasta / "medida" / "relatorio-execucao.md").read_text("utf-8")
    assert "python -m avaliacao --fase 3  # etapa B" in relatorio and "tabelas em .tex" not in relatorio
    (linha_petr4,) = [linha for linha in relatorio.splitlines() if "PETR4" in linha and "RENDIMENTO" in linha]
    assert "0.1" not in linha_petr4 and "valor" not in relatorio.split("Proventos listados")[1].split("##")[0]  # A4


@pytest.mark.rf("RF16", "RF29")
def test_pacote_15_medida_cita_so_a_tag_do_manifesto(fase_2_registrada, monkeypatch):
    """Crítica do pacote 15, A5: a tag da execução só aparece nas tabelas da congelada."""
    _, _, saida = fase_2_registrada
    _fase_3_pequena(monkeypatch)
    comando.main(["--fase", "3", "--medida", str(saida)])
    (fase_3,) = saida.parent.glob("fase3-medida-*")
    tex = (fase_3 / "tabela-por-ativo.tex").read_text("utf-8")
    assert "commit abc1234; tag do manifesto manifesto-v4" in tex and "tag da execução" not in tex


@pytest.mark.rf("RNF7", "RF31")
def test_pacote_15_congelada_para_antes_de_treinar_se_o_manifesto_da_fase_3_mudar(fase_2_registrada, monkeypatch):
    chamadas, registros, saida = fase_2_registrada
    linhas, antes = len(registros), len(chamadas)
    valores = comando.manifesto.carregar()
    valores["t9"]["permuta"] = "rotulos do teste, um a um"
    monkeypatch.setattr(comando.manifesto, "carregar", lambda: valores)
    with pytest.raises(ValueError, match=r"\[t9\] permuta"):
        comando.main(["--fase", "3"])
    assert chamadas[antes:] == ["tag"] and len(registros) == linhas
    assert not list(saida.parent.glob("fase3-*"))


@pytest.mark.rf("RNF1", "RF29")
def test_pacote_15_medida_aceita_a_etapa_a_da_congelada_e_refaz_as_mesmas_tabelas(congelada_registrada):
    _, registros, pasta = congelada_registrada
    comando.main(["--fase", "3", "--medida", str(pasta)])
    (refeita,) = pasta.parent.glob("fase3-medida-*")
    texs = {"tabela-medida.tex", "tabela-por-ativo.tex"}
    for nome in ARQUIVOS_DA_ETAPA_B_FASE_3 - {"relatorio-execucao.md", "SHA256SUMS"} - texs:
        assert (refeita / nome).read_bytes() == (pasta / "medida" / nome).read_bytes(), nome
    for nome in texs:  # a --medida não cita a tag da execução (crítica do pacote 15, A5); o resto é igual
        sem_tag = (pasta / "medida" / nome).read_text("utf-8").replace("; tag da execução execucao-congelada-v2", "")
        assert (refeita / nome).read_text("utf-8") == sem_tag, nome


@pytest.mark.rf("RNF1", "RF35")
def test_pacote_15_duas_congeladas_comparam_iguais_salvo_o_relatorio_e_os_horarios(
    congelada_registrada, fase_2_registrada, monkeypatch, capsys
):
    _, _, primeira = congelada_registrada
    _, segunda = _congelada(fase_2_registrada, monkeypatch, "congelada-2")
    comando.main(["--comparar", str(primeira), str(segunda)])
    saida = capsys.readouterr().out
    assert "medida/relatorio-execucao.md" in saida and "iguais byte a byte" in saida
    comparacao = comando.congelada.comparar(primeira, segunda).set_index("arquivo")
    diferentes = set(comparacao.index[comparacao["igual"] == "nao"])
    assert diferentes <= {"medida/relatorio-execucao.md", "etapa-a.json"}
    assert (comparacao["aceito"] == "sim").all() and "medida/tabela-medida.tex" in comparacao.index
    with pytest.raises(RuntimeError, match="outra execução"):  # crítica do pacote 15, A2
        comando.main(["--comparar", str(primeira), str(primeira.parent / "." / primeira.name)])
    intervalos = segunda / "medida" / "intervalos.csv"
    original = intervalos.read_bytes()
    intervalos.write_bytes(original.replace(b"logistica", b"logistic4", 1))  # sem refazer o SHA256SUMS
    with pytest.raises(RuntimeError, match="medida/intervalos.csv ausente ou diferente"):
        comando.main(["--comparar", str(primeira), str(segunda)])
    (segunda / "medida" / "SHA256SUMS").write_text(  # refeito: as listas diferem, e a comparação pega
        comando.sha256_dos_arquivos(segunda / "medida"), "utf-8", newline="\n"
    )
    with pytest.raises(RuntimeError, match="diferem além do relatório: medida/intervalos.csv"):
        comando.main(["--comparar", str(primeira), str(segunda)])
    (primeira / "copia-solta.csv").write_bytes(b"x\n")
    with pytest.raises(RuntimeError, match="fora dos SHA256SUMS"):
        comando.main(["--comparar", str(primeira), str(segunda)])


def _congelar_com_espioes(monkeypatch, tmp_path):
    """`PASTA_DA_TAG` temporária e espiões das guardas de git (crítica do pacote 15, A3): o repositório do teste não
    é git. Devolve o destino e as chamadas das guardas."""
    destino = tmp_path / "tag"
    guardas = []
    monkeypatch.setattr(comando, "PASTA_DA_TAG", destino)
    monkeypatch.setattr(comando, "registro_no_commit", lambda: guardas.append("registro"))
    monkeypatch.setattr(comando, "codigo_da_execucao", lambda commit: guardas.append(("codigo", commit)) or "f" * 40)
    return destino, guardas


@pytest.mark.rf("RNF3", "RNF1", "RF29")
def test_pacote_15_congelar_confere_o_registro_e_grava_a_tag_sem_rotulo(
    congelada_registrada, fase_2_registrada, monkeypatch, tmp_path, capsys
):
    import gzip

    _, registros, primeira = congelada_registrada
    linhas = len(registros)
    _, todos, saida_fase_2 = fase_2_registrada
    antes = len(todos)
    _, segunda = _congelada(fase_2_registrada, monkeypatch, "congelada-2")
    nome_original = todos[antes]["saida"].split("/")[-2]
    destino, guardas = _congelar_com_espioes(monkeypatch, tmp_path)
    with pytest.raises(RuntimeError, match="nenhuma etapa A"):  # a segunda ainda com o nome de antes no registro
        comando.main(["--congelar", str(primeira), str(segunda)])
    assert not destino.exists()
    _registro_renomeado(todos[antes:], nome_original, "congelada-2")
    comando.main(["--congelar", str(primeira), str(segunda)])
    saida = capsys.readouterr().out
    assert "git tag -a execucao-congelada-v2 -F" in saida and "git push origin execucao-congelada-v2" in saida
    assert guardas[-2:] == ["registro", ("codigo", "abc1234")]  # a guarda do registro vem antes das pastas
    teste = (primeira / "previsoes-teste.csv").read_text("utf-8").splitlines()
    sem = gzip.decompress((destino / "previsoes-teste.csv.gz").read_bytes()).decode().splitlines()
    indice = teste[0].split(",").index("rotulo")
    assert len(sem) == len(teste) and "rotulo" not in sem[0].split(",")
    assert all(
        s.split(",") == t.split(",")[:indice] + t.split(",")[indice + 1 :] for s, t in zip(sem, teste, strict=True)
    )
    relatorio = (destino / "medida" / "relatorio-execucao.md").read_bytes()  # A4: o relatório vai
    assert relatorio == (primeira / "medida" / "relatorio-execucao.md").read_bytes()
    assert not (destino / "saltos-marcados.csv").exists() and not (destino / "proventos-listados.csv").exists()
    assert not (destino / "divergencias-proventos.csv").exists()  # pacote 17 (V1b, §6; painel 97, A9: M11)
    assert (destino / "medida" / "tabela-medida.tex").read_bytes() == (
        primeira / "medida" / "tabela-medida.tex"
    ).read_bytes()
    mensagem = (destino / "mensagem-tag.txt").read_text("utf-8")
    assert f"commit = {'f' * 40}\n" in mensagem and "tag_manifesto = manifesto-v4" in mensagem
    assert f"etapa_a_sha256sums = {registros[0]['saida_sha256']}" in mensagem
    assert f"etapa_b_sha256sums = {registros[1]['saida_sha256']}" in mensagem
    assert f"previsoes_comparadas_com = {saida_fase_2.as_posix()}" in mensagem  # A9: contra a última Fase 2
    assert "previsoes_iguais = sim" in mensagem and "previsões iguais às de" in saida
    assert "repetida = congelada-2" in mensagem and len(registros) == linhas


@pytest.mark.rf("RNF1", "RNF3")
def test_pacote_15_congelar_para_sem_gravar_nas_guardas_de_procedencia(
    congelada_registrada, fase_2_registrada, monkeypatch, tmp_path
):
    """Crítica do pacote 15, A2, A3 e A8 (M09, M10, M24): mesma pasta, mesma etapa A, Fase 2 no lugar da congelada,
    registro ou código fora do commit e arquivo adulterado param `--congelar` sem gravar nada."""
    import shutil

    from avaliacao.execucao import registrar

    _, registros, primeira = congelada_registrada
    _, todos, saida_fase_2 = fase_2_registrada
    destino, _ = _congelar_com_espioes(monkeypatch, tmp_path)

    def para(*pastas, match):
        with pytest.raises(RuntimeError, match=match):
            comando.main(["--congelar", *map(str, pastas)])
        assert not destino.exists()

    para(primeira, primeira, match="outra execução")
    para(saida_fase_2, primeira, match="nenhuma linha 'python -m avaliacao --fase 3  # etapa A'")  # M24
    copia = shutil.copytree(primeira, primeira.parent / "copia")  # a mesma etapa A registrada duas vezes
    for linha in registros:
        registrar({**linha, "saida": linha["saida"].replace("/congelada-1/", "/copia/")}, comando.REGISTRO)
    para(primeira, copia, match="mesma etapa A registrada")

    def falha(*args):
        raise RuntimeError("guarda plantada")

    monkeypatch.setattr(comando, "registro_no_commit", falha)
    para(primeira, copia, match="guarda plantada")
    monkeypatch.setattr(comando, "registro_no_commit", lambda: None)
    _, segunda = _congelada(fase_2_registrada, monkeypatch, "congelada-2")
    _registro_renomeado(todos[-2:], todos[-2]["saida"].split("/")[-2], "congelada-2")
    monkeypatch.setattr(comando, "codigo_da_execucao", falha)
    para(primeira, segunda, match="guarda plantada")
    monkeypatch.setattr(comando, "codigo_da_execucao", lambda commit: "f" * 40)
    tabela = segunda / "medida" / "tabela-medida.csv"
    tabela.write_bytes(tabela.read_bytes() + b"\n")  # M10: sem refazer o SHA256SUMS
    para(primeira, segunda, match="tabela-medida.csv ausente ou diferente")
    (segunda / "medida" / "SHA256SUMS").write_text(  # M09: refeito, mas diferente do registrado
        comando.sha256_dos_arquivos(segunda / "medida"), "utf-8", newline="\n"
    )
    para(primeira, segunda, match="medida/SHA256SUMS: SHA256SUMS diferente do registrado")


@pytest.mark.rf("RNF1")
def test_pacote_15_previsoes_contra_a_ultima_fase_2_dizem_quais_mudaram(congelada_registrada, fase_2_registrada):
    """Crítica do pacote 15, A9: a congelada diz se as previsões são as da última etapa A da Fase 2 registrada."""
    _, _, primeira = congelada_registrada
    _, _, saida_fase_2 = fase_2_registrada
    assert comando._previsoes_contra_a_ultima_fase_2(primeira)["previsoes_iguais"] == "sim"
    somas = saida_fase_2 / "SHA256SUMS"
    linhas = somas.read_text("utf-8").splitlines()
    trocadas = ["0" * 64 + linha[64:] if linha.endswith("previsoes-teste.csv") else linha for linha in linhas]
    somas.write_text("\n".join(trocadas) + "\n", "utf-8", newline="\n")
    resposta = comando._previsoes_contra_a_ultima_fase_2(primeira)
    assert resposta == {
        "previsoes_comparadas_com": saida_fase_2.as_posix(),
        "previsoes_iguais": "nao (previsoes-teste.csv)",
    }
    somas.unlink()
    assert comando._previsoes_contra_a_ultima_fase_2(primeira)["previsoes_comparadas_com"].endswith(
        "(ausente do disco)"
    )


def _falha(*args, **kwargs):
    raise RuntimeError("falha plantada depois da pasta")


@pytest.mark.rf("RNF1", "RF29")
def test_g7_etapa_a_que_falha_deixa_so_a_pasta_parcial(fase_2_registrada, monkeypatch):
    # Pacote 16 (G7, decisão do autor de 13/11/2026): cada etapa grava em `<pasta>.parcial` e só a renomeia depois do
    # `SHA256SUMS`, antes da linha no registro. Pasta sem o sufixo é sempre etapa completa e registrada.
    _, registros, saida = fase_2_registrada
    assert (saida / "medida" / "SHA256SUMS").is_file() and not list(saida.parent.rglob("*.parcial"))  # sucesso: nada
    saida.rename(saida.parent / "primeira")  # a pasta leva o segundo do início no nome
    antes = len(registros)
    monkeypatch.setattr(comando, "previsoes_da_linha_de_base", _falha)
    with pytest.raises(RuntimeError, match="falha plantada"):
        comando.main(["--fase", "2"])
    novas = sorted(p.name for p in saida.parent.glob("fase2-*"))
    assert len(novas) == 1 and novas[0].endswith(".parcial"), novas
    assert (saida.parent / novas[0] / "previsoes-teste.csv").is_file()  # gravou antes de falhar
    assert not (saida.parent / novas[0] / "SHA256SUMS").exists() and len(registros) == antes


@pytest.mark.rf("RNF1", "RF29")
def test_g7_etapa_b_que_falha_deixa_so_a_pasta_parcial(fase_2_registrada, monkeypatch):
    _, registros, saida = fase_2_registrada
    _fase_3_pequena(monkeypatch)
    antes = len(registros)
    monkeypatch.setattr(comando.desfecho, "desfechos", _falha)
    with pytest.raises(RuntimeError, match="falha plantada"):
        comando.main(["--fase", "3", "--medida", str(saida)])
    pastas = sorted(p.name for p in saida.parent.glob("fase3-medida-*"))
    assert len(pastas) == 1 and pastas[0].endswith(".parcial"), pastas
    assert (saida.parent / pastas[0] / "intervalos.csv").is_file() and len(registros) == antes


@pytest.mark.rf("RNF1")
def test_g7_pasta_parcial_recusa_pasta_ou_parcial_que_ja_existe(tmp_path):
    final = tmp_path / "fase3-20261114T000000-abc1234"
    parcial = comando._pasta_parcial(final)
    assert parcial == tmp_path / "fase3-20261114T000000-abc1234.parcial" and parcial.is_dir() and not final.exists()
    with pytest.raises(RuntimeError, match="já existe"):
        comando._pasta_parcial(final)  # sobra de tentativa interrompida: não se grava por cima
    assert comando._concluir(parcial) == final and final.is_dir() and not parcial.exists()
    with pytest.raises(RuntimeError, match="já existe"):
        comando._pasta_parcial(final)


@pytest.mark.rf("RNF1", "RF29")
def test_a4_fase_1_que_para_deixa_so_a_pasta_parcial(espioes):
    # Crítica do pacote 16, A4 (decisão do autor de 14/11/2026, alternativa C): a Fase 1 também grava na parcial (P05).
    chamadas, registros, tag, pasta = espioes
    tag.update(_selecionar(espioes), C="1.0")  # escolha diferente da registrada: para depois de gravar a seleção
    with pytest.raises(RuntimeError, match="difere da registrada na tag"):
        comando.fase_1(ate_selecao=False)
    novas = sorted(p.name for p in pasta.glob("fase1-*"))
    assert len(novas) == 1 and novas[0].endswith(".parcial"), novas
    assert (pasta / novas[0] / "selecao.csv").is_file() and len(registros) == 1  # só a do --ate-selecao


@pytest.mark.rf("RNF1", "RF29")
def test_a4_selecao_da_fase_2_que_para_deixa_so_a_pasta_parcial(espioes_fase_2, monkeypatch):
    # A seleção da Fase 2 (P04) grava na parcial; sem sucesso, nada fica com o nome final nem no registro.
    _, registros, pasta = espioes_fase_2
    monkeypatch.setattr(comando, "estabilidade_da_escolha", _falha)
    with pytest.raises(RuntimeError, match="falha plantada"):
        comando.main(["--fase", "2", "--ate-selecao"])
    novas = sorted(p.name for p in pasta.glob("fase2-*"))
    assert len(novas) == 1 and novas[0].endswith(".parcial"), novas
    assert (pasta / novas[0] / "selecao.csv").is_file() and registros == []


@pytest.mark.rf("RNF1")
def test_a4_concluir_tenta_de_novo_o_rename_negado_e_para_depois_de_cinco(tmp_path, monkeypatch):
    # O Windows pode negar o rename logo depois de gravar (antivírus, indexador): nova tentativa curta, até cinco.
    from pathlib import Path

    original, negadas = Path.rename, []

    def rename_que_falha(vezes):
        def rename(self, alvo):
            if len(negadas) < vezes:
                negadas.append(self.name)
                raise PermissionError("negado (plantado)")
            return original(self, alvo)

        return rename

    monkeypatch.setattr(comando.time, "sleep", lambda s: None)
    monkeypatch.setattr(Path, "rename", rename_que_falha(2))
    parcial = comando._pasta_parcial(tmp_path / "fase3-20261114T000000-abc1234")
    assert comando._concluir(parcial) == tmp_path / "fase3-20261114T000000-abc1234" and len(negadas) == 2
    negadas.clear()
    monkeypatch.setattr(Path, "rename", rename_que_falha(5))
    parcial = comando._pasta_parcial(tmp_path / "fase3-20261114T000001-abc1234")
    with pytest.raises(PermissionError, match="plantado"):
        comando._concluir(parcial)
    assert len(negadas) == 5 and parcial.is_dir()


@pytest.mark.rf("RF29", "RF28")
def test_a5_relatorio_da_fase_1_cita_o_arquivo_de_proventos_do_manifesto(espioes):
    # Crítica do pacote 16, A5 (D02): o relatório da Fase 1 nomeia o arquivo de `[dados] proventos`, não o da -v1.
    _, _, tag, pasta = espioes
    tag.update(_selecionar(espioes))
    comando.fase_1(ate_selecao=False)
    (relatorio,) = pasta.glob("fase1-*/relatorio-execucao.md")
    texto = relatorio.read_text("utf-8")
    assert f"SHA-256 de `{comando.manifesto.carregar()['dados']['proventos']}`" in texto
    assert "proventos_b3.csv" not in texto


def _tag_gravada(congelada_registrada, fase_2_registrada, monkeypatch, tmp_path):
    """Duas congeladas sintéticas e o `--congelar`: a pasta da *tag* em `tmp_path / "tag"` (pacote 18)."""
    _, registros, primeira = congelada_registrada
    _, todos, _ = fase_2_registrada
    antes = len(todos)
    _, segunda = _congelada(fase_2_registrada, monkeypatch, "congelada-2")
    _registro_renomeado(todos[antes:], todos[antes]["saida"].split("/")[-2], "congelada-2")
    destino, guardas = _congelar_com_espioes(monkeypatch, tmp_path)
    comando.main(["--congelar", str(primeira), str(segunda)])
    linhas = [x.split(",") for x in (primeira / "previsoes-teste.csv").read_text("utf-8").splitlines()[1:]]
    linhas += [x.split(",") for x in (primeira / "previsoes-linha-de-base.csv").read_text("utf-8").splitlines()[1:]]
    cabecalho = (primeira / "previsoes-teste.csv").read_text("utf-8").splitlines()[0].split(",")
    a, d, r = (cabecalho.index(c) for c in ("ativo", "data", "rotulo"))
    painel = pd.DataFrame({(x[a], x[d]): int(x[r]) for x in linhas}.items(), columns=["chave", "rotulo"])
    painel = pd.DataFrame(
        {
            "ativo": [k[0] for k in painel["chave"]],
            "data": pd.to_datetime([k[1] for k in painel["chave"]]),
            "rotulo": painel["rotulo"].astype(float),
        }
    )
    aceitos = []

    def montar(valores, ativos=None, ate=None, aceitar_coleta=False):
        aceitos.append(aceitar_coleta)
        return painel

    monkeypatch.setattr(comando, "montar_painel", montar)
    lidos = dict(comando.manifesto.carregar()["dados"]["sha256"])  # os SHA-256 que `_coleta_lida` lê em `dados/`
    monkeypatch.setattr(comando.manifesto, "sha256", lambda caminho: lidos[caminho.name])
    return destino, primeira, guardas, painel, len(todos), aceitos, lidos


@pytest.mark.rf("RNF1", "RNF3", "RF29", "RF16", "RF17")
def test_pacote_18_historia_6_recoloca_o_rotulo_refaz_a_etapa_b_e_bate_com_a_tag(
    congelada_registrada, fase_2_registrada, monkeypatch, tmp_path, capsys
):
    tag = _tag_gravada(congelada_registrada, fase_2_registrada, monkeypatch, tmp_path)
    destino, primeira, guardas, _, linhas, aceitos, _ = tag
    _, todos, saida_fase_2 = fase_2_registrada
    comando.main(["--historia-6", str(destino)])
    (pasta,) = saida_fase_2.parent.glob("historia6-2*")
    assert len(todos) == linhas  # nenhuma linha nova em execucoes.tsv
    assert guardas[-1] == ("codigo", "abc1234")  # o código de HEAD é o do commit da execução
    assert aceitos == [True]  # A2-A: só a história 6 aceita a coleta pela tabela de fatores
    comparacao = pd.read_csv(pasta / "comparacao-com-a-tag.csv")
    assert (comparacao["aceito"] == "sim").all()
    assert comparacao.loc[comparacao["igual"] == "nao", "arquivo"].tolist() == ["relatorio-execucao.md"]
    for nome in ("previsoes-teste.csv", "previsoes-linha-de-base.csv", "saltos-marcados.csv", "selecao.csv"):
        assert (pasta / "etapa-a" / nome).read_bytes() == (primeira / nome).read_bytes()
    tex = (pasta / "medida" / "tabela-medida.tex").read_bytes()
    assert tex == (destino / "medida" / "tabela-medida.tex").read_bytes()
    relatorio = (pasta / "medida" / "relatorio-execucao.md").read_text("utf-8")
    assert "python -m avaliacao --historia-6" in relatorio
    assert "commit em uso abc1234" in capsys.readouterr().out


@pytest.mark.rf("RNF1", "RNF3")
def test_pacote_18_historia_6_para_com_rotulo_diferente_tag_adulterada_ou_outro_codigo(
    congelada_registrada, fase_2_registrada, monkeypatch, tmp_path
):
    destino, _, _, painel, _, _, _ = _tag_gravada(congelada_registrada, fase_2_registrada, monkeypatch, tmp_path)
    _, _, saida_fase_2 = fase_2_registrada
    trocado = painel.copy()
    trocado.loc[0, "rotulo"] = 1 - trocado.loc[0, "rotulo"]
    monkeypatch.setattr(comando, "montar_painel", lambda valores, ativos=None, ate=None, aceitar_coleta=False: trocado)
    with pytest.raises(RuntimeError, match=r"previsoes-teste.csv.*diferem do SHA256SUMS registrado da etapa A"):
        comando.main(["--historia-6", str(destino)])
    assert not list(saida_fase_2.parent.glob("historia6-2*/medida"))  # a etapa B não rodou
    monkeypatch.setattr(comando, "montar_painel", lambda valores, ativos=None, ate=None, aceitar_coleta=False: painel)
    monkeypatch.setattr(comando, "codigo_da_execucao", lambda commit: "9" * 40)
    with pytest.raises(RuntimeError, match="a mensagem da tag cita o commit"):
        comando.main(["--historia-6", str(destino)])
    selecao = destino / "selecao.csv"
    selecao.write_bytes(selecao.read_bytes() + b"\n")
    with pytest.raises(RuntimeError, match="selecao.csv ausente ou diferente do SHA256SUMS da tag"):
        comando.main(["--historia-6", str(destino)])


def _listados(valor, tipos="RENDIMENTO"):
    return lambda painel, valores: pd.DataFrame(
        {"ativo": ["PETR4"], "data_com": ["2016-03-01"], "tipos": [tipos], "valor": [valor]}
    )


@pytest.mark.rf("RF28", "RNF1")
def test_pacote_18_historia_6_confere_os_listados_pela_forma_arredondada_e_grava_a_coleta_lida(
    congelada_registrada, fase_2_registrada, monkeypatch, tmp_path
):
    """Crítica do pacote 18, A1 (X de J2): a soma em outra ordem muda o último bit do valor; a história 6 segue."""
    import numpy as np

    destino, _, _, _, _, _, lidos = _tag_gravada(congelada_registrada, fase_2_registrada, monkeypatch, tmp_path)
    _, _, saida_fase_2 = fase_2_registrada
    mensagem = (destino / "mensagem-tag.txt").read_text("utf-8")
    assert "proventos-listados.csv.arredondado_sha256 = " in mensagem
    proventos = comando.manifesto.carregar()["dados"]["proventos"]
    lidos[proventos] = "0" * 64  # a coleta com outros bytes, aceita pela tabela (montar_painel trocado aqui)
    monkeypatch.setattr(comando, "proventos_listados", _listados(np.nextafter(0.1, 1.0)))
    monkeypatch.setattr(comando, "conferir_segunda_fonte", lambda v, r, c: dict.fromkeys(CONTAGEM_V1B, 0))  # pacote 17
    monkeypatch.setattr(comando, "divergencias_da_execucao", lambda v, r, c: pd.DataFrame({"x": []}))
    comando.main(["--historia-6", str(destino)])
    (pasta,) = saida_fase_2.parent.glob("historia6-2*")
    lida = (pasta / "coleta-lida.txt").read_text("utf-8")
    assert f"{proventos}: SHA-256 {'0' * 64}; tabela de fatores" in lida
    assert "o arquivo de eventos do portal não é conferido" in lida and "pela forma arredondada" in lida
    assert (pd.read_csv(pasta / "comparacao-com-a-tag.csv")["aceito"] == "sim").all()


@pytest.mark.rf("RF28", "RNF1")
def test_pacote_18_historia_6_para_com_tipo_listado_trocado_e_sem_o_campo_confere_pelos_bytes(
    congelada_registrada, fase_2_registrada, monkeypatch, tmp_path
):
    import numpy as np

    destino, _, _, _, _, _, _ = _tag_gravada(congelada_registrada, fase_2_registrada, monkeypatch, tmp_path)
    monkeypatch.setattr(comando, "proventos_listados", _listados(0.1, "REST CAP DIN"))
    monkeypatch.setattr(comando, "conferir_segunda_fonte", lambda v, r, c: dict.fromkeys(CONTAGEM_V1B, 0))  # pacote 17
    monkeypatch.setattr(comando, "divergencias_da_execucao", lambda v, r, c: pd.DataFrame({"x": []}))
    with pytest.raises(RuntimeError, match=r"proventos-listados.csv \(forma arredondada\)"):
        comando.main(["--historia-6", str(destino)])
    _, _, saida_fase_2 = fase_2_registrada
    for parcial in saida_fase_2.parent.glob("historia6-*.parcial"):  # a próxima pode cair no mesmo segundo
        parcial.rename(parcial.with_name("anterior-" + parcial.name))
    mensagem = destino / "mensagem-tag.txt"  # uma tag sem o campo, como a -v1: os seis pelos bytes
    linhas = [x for x in mensagem.read_text("utf-8").splitlines(keepends=True) if "arredondado_sha256" not in x]
    mensagem.write_text("".join(linhas), "utf-8", newline="\n")
    (destino / "SHA256SUMS").write_text(comando.sha256_dos_arquivos(destino), "utf-8", newline="\n")
    monkeypatch.setattr(comando, "proventos_listados", _listados(np.nextafter(0.1, 1.0)))
    monkeypatch.setattr(comando, "conferir_segunda_fonte", lambda v, r, c: dict.fromkeys(CONTAGEM_V1B, 0))  # pacote 17
    monkeypatch.setattr(comando, "divergencias_da_execucao", lambda v, r, c: pd.DataFrame({"x": []}))
    with pytest.raises(RuntimeError, match=r"\['proventos-listados.csv'\] diferem do SHA256SUMS"):
        comando.main(["--historia-6", str(destino)])


@pytest.mark.rf("RF04")
def test_pacote_17_etapa_a_para_antes_de_treinar_sem_a_conferencia_da_v1b(espioes_fase_2, monkeypatch, tmp_path):
    """Painel 97, A9 (M01 da crítica 17): a etapa A chama `conferir_segunda_fonte` de verdade, sobre arquivos
    sintéticos com uma linha `diverge` sem correção, e para antes do ensaio dos modelos."""
    import copy

    from test_cvm import CABECALHO, LINHAS, _correcoes, _cruzamento, _prender, _prender_correcoes

    from avaliacao import cvm

    chamadas, registros, _ = espioes_fase_2
    valores = copy.deepcopy(comando.manifesto.carregar())
    valores["ativos"]["codigos"] = ["ABEV3", "BOVA11"]
    valores["cvm"]["codigos"] = {"ABEV3": ["222"]}
    coleta = tmp_path / "proventos.csv"
    coleta.write_bytes((CABECALHO + "".join(LINHAS)).encode())
    _prender(valores, _cruzamento(tmp_path, [(0, "confere"), (1, "diverge"), (2, "sem_documento"), (3, "confere")]))
    _prender_correcoes(valores, _correcoes(tmp_path, []))

    def de_verdade(v, raiz, caminho):
        chamadas.append("segunda fonte")
        return cvm.conferir_segunda_fonte(valores, tmp_path, coleta)

    monkeypatch.setattr(comando, "conferir_segunda_fonte", de_verdade)
    monkeypatch.setattr(comando, "REGISTRO", tmp_path / "execucoes.tsv")
    tag = {"objeto": "o" * 40, "commit": "c" * 40, "C": "0.1", "selecao_sha256": "s" * 64, "mensagem": "m"}
    monkeypatch.setattr(comando, "conferir_tag_do_manifesto", lambda nome: chamadas.append("tag") or tag)
    monkeypatch.setattr(comando, "ler_mensagem_da_tag_dos_modelos", lambda mensagem, modelos: {})
    with pytest.raises(RuntimeError, match=r"\(V1b\) incompleta:\n.*diverge\) sem correção conferida"):
        comando.main(["--fase", "2"])
    assert "segunda fonte" in chamadas and "ensaio dos modelos" not in chamadas
    assert not (tmp_path / "execucoes.tsv").exists() and registros == []


@pytest.mark.rf("RF04")
@pytest.mark.parametrize("argumentos", [["--fase", "1", "--ate-selecao"], ["--fase", "2", "--ate-selecao"]])
def test_pacote_17_fase_1_e_selecao_da_fase_2_param_sem_a_conferencia_da_v1b(espioes_fase_2, monkeypatch, argumentos):
    """Painel 97, A3 (X de J4): a Fase 1 e a seleção da Fase 2 também registram e leem os proventos com as correções;
    a conferência da V1b vem antes de qualquer cálculo."""
    chamadas, registros, _ = espioes_fase_2

    def para(v, raiz, caminho):
        chamadas.append("segunda fonte")
        raise RuntimeError("segunda fonte de proventos (V1b) incompleta")

    monkeypatch.setattr(comando, "conferir_segunda_fonte", para)
    with pytest.raises(RuntimeError, match="V1b"):
        comando.main(argumentos)
    assert chamadas == ["segunda fonte"] and registros == []


@pytest.mark.rf("RF04")
def test_pacote_17_congelar_exige_a_chave_das_correcoes(monkeypatch):
    """Painel 97, A2 (X de J2): a tag leva as correções da V1b presas no manifesto; sem a chave, o `--congelar` para."""
    monkeypatch.setattr(comando, "commit_limpo", lambda: "abc1234")
    sem = comando.manifesto.carregar()
    sem["eventos"].pop("correcoes_sha256", None)
    monkeypatch.setattr(comando.manifesto, "carregar", lambda: sem)
    with pytest.raises(RuntimeError, match="correcoes_sha256 ausente"):
        comando.congelar(comando.Path("a"), comando.Path("b"))
