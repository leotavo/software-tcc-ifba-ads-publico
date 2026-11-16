"""Execução congelada (pacote 15): retirada do rótulo, gzip sem data, comparação das duas execuções e conteúdo da tag.

Os valores esperados são escritos à mão (bytes e campos), sem as funções do produto.
"""

import gzip
import hashlib
import json

import pandas as pd
import pytest

from avaliacao import congelada

CABECALHO = (
    "data,fim_rotulo,eventos_sha256,proventos_sha256,ativo,janela,modelo,parametro,valor,semente,semente_manifesto,"
    "rotulo,estado_200,estado_100,estado_250,escore,previsao"
)
LINHA = "2015-01-02,2015-01-09,e,p,ABEV3,J00,logistica,C,0.01,,,1,baixa,baixa,alta,0.49485227009435606,0"
LINHA_SEM = "2015-01-02,2015-01-09,e,p,ABEV3,J00,logistica,C,0.01,,,baixa,baixa,alta,0.49485227009435606,0"

ALGARISMOS = 12  # [dados] fatores_algarismos_significativos (crítica do pacote 18, A1)


def _csv(*linhas: str) -> bytes:
    return ("\n".join(linhas) + "\n").encode("utf-8")


@pytest.mark.rf("RNF3")
def test_sem_coluna_tira_o_rotulo_e_deixa_os_outros_campos_byte_a_byte():
    saida = congelada.sem_coluna(_csv(CABECALHO, LINHA, LINHA.replace(",1,baixa", ",0,baixa")))
    cabecalho = CABECALHO.replace(",rotulo,", ",")
    assert saida == _csv(cabecalho, LINHA_SEM, LINHA_SEM)  # o escore sai com os 17 dígitos de antes, sem reler
    assert "rotulo" not in saida.decode().splitlines()[0].split(",")


@pytest.mark.rf("RNF3")
@pytest.mark.parametrize(
    "conteudo, mensagem",
    [
        (_csv(CABECALHO, LINHA.replace("ABEV3", '"AB,EV3"')), "aspas"),
        (_csv(CABECALHO, LINHA).replace(b"\n", b"\r\n"), "CR"),
        (_csv(CABECALHO.replace("rotulo", "alvo"), LINHA), "ausente"),
        (_csv(CABECALHO + ",fechamento", LINHA + ",31.5"), "fora da lista"),
        (_csv(CABECALHO, LINHA + ",x"), "linha 2"),
        (_csv(CABECALHO, LINHA)[:-1], "sem LF"),
    ],
    ids=["aspas", "cr", "sem-rotulo", "coluna-de-preco", "campos-a-mais", "sem-lf-no-fim"],
)
def test_sem_coluna_para_no_que_a_retirada_linha_a_linha_nao_cobre(conteudo, mensagem):
    with pytest.raises(ValueError, match=mensagem):
        congelada.sem_coluna(conteudo)


@pytest.mark.rf("RNF3")
def test_comprimido_sem_data_nem_nome_da_os_mesmos_bytes():
    conteudo = _csv(CABECALHO, LINHA) * 50
    a, b = congelada.comprimido(conteudo), congelada.comprimido(conteudo)
    assert a == b and gzip.decompress(a) == conteudo
    assert a[:3] == b"\x1f\x8b\x08" and a[3] == 0  # sem FNAME (nem outro campo opcional)
    assert a[4:8] == b"\x00\x00\x00\x00"  # MTIME zero


def _sha(conteudo: bytes) -> str:
    return hashlib.sha256(conteudo).hexdigest()


def _execucao(raiz, nome, arquivos_a: dict, arquivos_b: dict):
    """Uma pasta no formato da execução congelada: arquivos da etapa A com o SHA256SUMS dela e `medida/` com o seu."""
    pasta = raiz / nome
    (pasta / "medida").mkdir(parents=True)
    for destino, arquivos in ((pasta, arquivos_a), (pasta / "medida", arquivos_b)):
        for arquivo, conteudo in arquivos.items():
            (destino / arquivo).write_bytes(conteudo)
        somas = "".join(f"{_sha(c)}  {a}\n" for a, c in sorted(arquivos.items()))
        (destino / "SHA256SUMS").write_text(somas, "utf-8", newline="\n")
    return pasta


def _etapa_a(**trocas) -> bytes:
    dados = {"commit": "abc1234", "tag": "manifesto-v3", "inicio": "2026-11-10T01:00:00-03:00", "fim": "x"}
    dados |= {"maquina": "m1", "escolhas": {"logistica": "0.01"}, "tentativas": 12}
    return (json.dumps({**dados, **trocas}, ensure_ascii=False, indent=2) + "\n").encode()


# Relatório no formato do da Fase 3 (`saidas.py`), com as linhas que mudam de uma execução para outra (G16).
RELATORIO = """# Relatório da execução — fase 3

- *Commit*: `abc1234 (etapa B); abc1234 (etapa A, em `saidas/fase3-20261110T024939-abc1234`)`
- Início: 2026-11-10T02:49:39-03:00 (etapa A); 2026-11-10T02:58:51-03:00 (etapa B); fim: 2026-11-10T03:09:38-03:00; \
duração: 0:10:46 (etapa B)
- Máquina: M1; Windows-11-10.0.26200-SP0; AMD64 Family 23
- Versões: python=3.14.4;numpy=2.4.4
67.8 s; pico de memória rastreado 81.8 MiB; lotes de 10000 réplicas.
**Resultado: passou.** Execução: 3.3 s. Os limites, em fração e sem
sobre a do completo, duas casas, ao par. Execução: 530.6 s para as 11 retiradas.
`intervalos-blocos-20.csv`. Execução: 24.5 s.
logistica  equivalencia dentro da margem  0.5432
"""
OUTRA_EXECUCAO = (
    RELATORIO.replace("20261110T024939", "20261110T030952")
    .replace("02:49:39", "03:09:52")
    .replace("02:58:51", "03:18:17")
    .replace("03:09:38", "03:30:09")
    .replace("0:10:46", "1 day, 0:11:51")
    .replace("M1; Windows", "M2; Linux")
    .replace("67.8 s; pico de memória rastreado 81.8", "88.7 s; pico de memória rastreado 82.0")
    .replace("Execução: 3.3 s", "Execução: 7.7 s")
    .replace("530.6 s", "545.6 s")
    .replace("24.5 s", "140.4 s")
)


def _arquivos(etapa_a: bytes | None = None, relatorio: bytes = RELATORIO.encode(), extra: dict | None = None):
    previsoes = _csv(CABECALHO, LINHA, LINHA.replace("ABEV3", "LREN3"))
    a = {
        "etapa-a.json": etapa_a or _etapa_a(),
        "selecao.csv": b"modelo,ab\nlogistica,0.5\n",
        "contagem-por-ativo.csv": b"janela,n\nJ00,3\n",
        "ab-validacao-por-semente.csv": b"modelo,ab\nlogistica,0.5\n",
        "saltos-marcados.csv": b"ativo,data,salto,motivo\nLREN3,2016-03-04,0.31,x\n",
        "proventos-listados.csv": b"ativo,data_com,tipos,valor\nPETR4,2016-03-01,R,0.1\n",
        "previsoes-teste.csv": previsoes,
        "previsoes-validacao.csv": previsoes,
        "previsoes-linha-de-base.csv": previsoes,
    }
    b = {
        "tabela-medida.csv": b"modelo,d\nlogistica,-0.02\n",
        "tabela-medida.tex": b"% t\n",
        "relatorio-execucao.md": relatorio,
    }
    return a, {**b, **(extra or {})}


@pytest.mark.rf("RNF1")
def test_comparar_aceita_so_o_relatorio_e_os_horarios_de_etapa_a_json(tmp_path):
    a = _execucao(tmp_path, "a", *_arquivos())
    outra = _etapa_a(inicio="2026-11-10T02:00:00-03:00", maquina="m2")
    b = _execucao(tmp_path, "b", *_arquivos(outra, OUTRA_EXECUCAO.encode()))
    tabela = congelada.comparar(a, b).set_index("arquivo")
    assert tabela.loc["medida/relatorio-execucao.md", "aceito"] == "sim"
    assert tabela.loc["medida/relatorio-execucao.md", "igual"] == "nao"
    assert tabela.loc["etapa-a.json", ["igual", "aceito"]].tolist() == ["nao", "sim"]
    assert (tabela.drop(["medida/relatorio-execucao.md", "etapa-a.json"])["igual"] == "sim").all()
    congelada.conferir_comparacao(tabela.reset_index())  # não para


@pytest.mark.rf("RNF1")
def test_g16_relatorio_sem_volateis_mascara_so_horarios_tempos_maquina_e_pasta():
    # Pacote 16 (G16, decisão do autor de 13/11/2026): o `--comparar` compara o relatório com as linhas voláteis
    # mascaradas, em vez de aceitar qualquer diferença nele.
    assert RELATORIO != OUTRA_EXECUCAO
    assert congelada.relatorio_sem_volateis(RELATORIO) == congelada.relatorio_sem_volateis(OUTRA_EXECUCAO)
    mascarado = congelada.relatorio_sem_volateis(RELATORIO)
    for fica in ("abc1234 (etapa B)", "python=3.14.4", "lotes de 10000 réplicas", "11 retiradas", "0.5432"):
        assert fica in mascarado, fica
    for sai in ("02:49:39", "0:10:46", "M1;", "67.8", "81.8", "3.3 s", "530.6", "24.5", "T024939"):
        assert sai not in mascarado, sai


@pytest.mark.rf("RNF1")
@pytest.mark.parametrize(
    "trocado",
    [
        ("0.5432", "0.5433"),  # um número fora das linhas voláteis
        ("equivalencia dentro da margem", "inconclusivo frente a margem"),
        ("abc1234 (etapa B)", "def5678 (etapa B)"),
        ("python=3.14.4", "python=3.14.5"),
        ("lotes de 10000", "lotes de 1000"),
        ("Resultado: passou", "Resultado: falhou"),
        ("(etapa A); 2026", "(etapa X); 2026"),  # A5 (C10): a linha dos horários só mascara os horários
    ],
    ids=["numero", "desfecho", "commit", "versao", "lote", "t9", "linha-dos-horarios"],
)
def test_g16_comparar_recusa_relatorio_que_difere_fora_das_linhas_volateis(tmp_path, trocado):
    a = _execucao(tmp_path, "a", *_arquivos())
    b = _execucao(tmp_path, "b", *_arquivos(relatorio=OUTRA_EXECUCAO.replace(*trocado).encode()))
    tabela = congelada.comparar(a, b)
    assert tabela.loc[tabela["aceito"] == "nao", "arquivo"].tolist() == ["medida/relatorio-execucao.md"]
    with pytest.raises(RuntimeError, match="relatorio-execucao"):
        congelada.conferir_comparacao(tabela)


@pytest.mark.rf("RNF1")
@pytest.mark.parametrize(
    "arquivos_b, recusado",
    [
        (_arquivos(_etapa_a(escolhas={"logistica": "0.1"})), "etapa-a.json"),
        (_arquivos(_etapa_a(commit="def5678")), "etapa-a.json"),
        (_arquivos(extra={"tabela-medida.csv": b"modelo,d\nlogistica,-0.03\n"}), "medida/tabela-medida.csv"),
        (_arquivos(extra={"t9.csv": b"x\n"}), "medida/t9.csv"),
    ],
    ids=["escolha", "commit", "tabela", "arquivo-a-mais"],
)
def test_comparar_recusa_o_que_difere_fora_do_relatorio(tmp_path, arquivos_b, recusado):
    a = _execucao(tmp_path, "a", *_arquivos())
    b = _execucao(tmp_path, "b", *arquivos_b)
    tabela = congelada.comparar(a, b)
    assert tabela.loc[tabela["aceito"] == "nao", "arquivo"].tolist() == [recusado]
    with pytest.raises(RuntimeError, match=recusado.replace("/", ".")):
        congelada.conferir_comparacao(tabela)


@pytest.mark.rf("RNF1")
def test_comparar_para_sem_o_sha256sums_da_etapa_b(tmp_path):
    a = _execucao(tmp_path, "a", *_arquivos())
    b = _execucao(tmp_path, "b", *_arquivos())
    (b / "medida" / "SHA256SUMS").unlink()
    with pytest.raises(RuntimeError, match="não é de uma execução congelada completa"):
        congelada.comparar(a, b)


ARQUIVOS_B = ("tabela-medida.csv", "tabela-medida.tex", "relatorio-execucao.md")


def _campos(pasta):
    return {
        "commit": "f" * 40,
        "execucao": f"saidas/{pasta.name}",
        "etapa_a_sha256sums": _sha((pasta / "SHA256SUMS").read_bytes()),
        "etapa_b_sha256sums": _sha((pasta / "medida" / "SHA256SUMS").read_bytes()),
    }


def _tag(a, b, destino, arquivos_b=ARQUIVOS_B):
    return congelada.conteudo_da_tag(a, b, destino, congelada.comparar(a, b), arquivos_b, _campos(a), ALGARISMOS)


@pytest.mark.rf("RNF1")
def test_comparar_recusa_a_mesma_pasta_e_o_relatorio_so_numa(tmp_path):
    a = _execucao(tmp_path, "a", *_arquivos())
    with pytest.raises(RuntimeError, match="outra execução"):  # crítica do pacote 15, A2
        congelada.comparar(a, tmp_path / "x" / ".." / "a")
    sem_relatorio = _arquivos()
    del sem_relatorio[1]["relatorio-execucao.md"]
    b = _execucao(tmp_path, "b", *sem_relatorio)
    tabela = congelada.comparar(a, b).set_index("arquivo")
    assert tabela.loc["medida/relatorio-execucao.md", ["aceito", "nota"]].tolist() == ["nao", "só em a"]  # C04


@pytest.mark.rf("RNF1")
def test_conferir_arquivos_pega_adulterado_ausente_e_fora_da_lista(tmp_path):
    a = _execucao(tmp_path, "a", *_arquivos())
    assert set(congelada.conferir_arquivos(a)) >= {"etapa-a.json", "medida/tabela-medida.csv"}
    (a / "medida" / "tabela-medida.csv").write_bytes(b"modelo,d\nlogistica,-0.03\n")  # depois do SHA256SUMS
    with pytest.raises(RuntimeError, match="medida/tabela-medida.csv ausente ou diferente"):
        congelada.conferir_arquivos(a)
    b = _execucao(tmp_path, "b", *_arquivos())
    (b / "selecao.csv").unlink()
    with pytest.raises(RuntimeError, match="selecao.csv ausente ou diferente"):
        congelada.conferir_arquivos(b)
    c = _execucao(tmp_path, "c", *_arquivos())
    (c / "medida" / "copia.csv").write_bytes(b"x\n")
    with pytest.raises(RuntimeError, match=r"fora dos SHA256SUMS: \['medida/copia.csv'\]"):
        congelada.conferir_arquivos(c)


@pytest.mark.rf("RNF3", "RNF1", "RF29")
def test_conteudo_da_tag_leva_previsoes_sem_rotulo_e_o_relatorio_sem_saltos_nem_proventos(tmp_path):
    a = _execucao(tmp_path, "a", *_arquivos())
    outra = _etapa_a(inicio="2026-11-10T02:00:00-03:00")
    b = _execucao(tmp_path, "b", *_arquivos(outra, OUTRA_EXECUCAO.encode()))  # G16: só as linhas voláteis mudam
    destino = tmp_path / "congelada"
    mensagem = _tag(a, b, destino)
    forma = congelada.listados_arredondados((a / "proventos-listados.csv").read_bytes(), ALGARISMOS)
    assert f"proventos-listados.csv.arredondado_sha256 = {_sha(forma)}\n" in mensagem  # crítica do pacote 18, A1
    nomes = {p.relative_to(destino).as_posix() for p in destino.rglob("*") if p.is_file()}
    assert nomes == {
        "previsoes-teste.csv.gz",
        "previsoes-validacao.csv.gz",
        "previsoes-linha-de-base.csv.gz",
        "etapa-a.json",
        "selecao.csv",
        "contagem-por-ativo.csv",
        "ab-validacao-por-semente.csv",
        "medida/tabela-medida.csv",
        "medida/tabela-medida.tex",
        "medida/relatorio-execucao.md",  # crítica do pacote 15, A4: o relatório vai, sem valor de provento
        "SHA256SUMS-etapa-a",
        "medida/SHA256SUMS-etapa-b",
        "mensagem-tag.txt",
        "SHA256SUMS",
    }
    assert not (tmp_path / "congelada.gravando").exists()
    cabecalho = CABECALHO.replace(",rotulo,", ",")
    esperado = _csv(cabecalho, LINHA_SEM, LINHA_SEM.replace("ABEV3", "LREN3"))
    assert gzip.decompress((destino / "previsoes-teste.csv.gz").read_bytes()) == esperado
    assert (destino / "SHA256SUMS-etapa-a").read_bytes() == (a / "SHA256SUMS").read_bytes()
    etapa_b_a, etapa_b_b = ((p / "medida" / "SHA256SUMS").read_bytes() for p in (a, b))
    assert etapa_b_a != etapa_b_b and (destino / "medida" / "SHA256SUMS-etapa-b").read_bytes() == etapa_b_a  # C31
    assert (destino / "selecao.csv").read_bytes() == (a / "selecao.csv").read_bytes()
    campos = dict(linha.split(" = ", 1) for linha in mensagem.splitlines() if " = " in linha)
    assert campos["commit"] == "f" * 40 and campos["execucao"] == "saidas/a" and campos["repetida"] == "b"
    assert campos["repetida_etapa_a_sha256sums"] == _sha((b / "SHA256SUMS").read_bytes())  # C25: da repetida
    assert campos["repetida_etapa_b_sha256sums"] == _sha(etapa_b_b) != _sha(etapa_b_a)
    assert campos["repetida_etapa_a_sha256sums"] != _sha((a / "SHA256SUMS").read_bytes())
    assert campos["previsoes-teste.csv.sha256"] == _sha((a / "previsoes-teste.csv").read_bytes())
    assert campos["previsoes-teste.csv.sem_rotulo_sha256"] == _sha(esperado)
    assert campos["previsoes-teste.csv.linhas"] == "2"
    assert "medida/relatorio-execucao.md (igual sem as linhas voláteis)" in campos["comparacao"]
    assert "etapa-a.json (igual sem inicio, fim, maquina)" in campos["comparacao"]
    assert (destino / "mensagem-tag.txt").read_text("utf-8") == mensagem
    somas = (destino / "SHA256SUMS").read_text("utf-8")
    assert f"{_sha((destino / 'mensagem-tag.txt').read_bytes())}  mensagem-tag.txt" in somas
    with pytest.raises(RuntimeError, match="não está vazio"):  # a tag se grava uma vez
        _tag(a, b, destino)


@pytest.mark.rf("RNF3")
@pytest.mark.parametrize(
    "arquivos_b, mensagem",
    [
        (ARQUIVOS_B[:2], r"fora da lista \['relatorio-execucao.md'\]"),
        ((*ARQUIVOS_B, "t9.csv"), r"faltam \['t9.csv'\]"),
    ],
    ids=["arquivo-fora-da-lista", "arquivo-da-lista-ausente"],
)
def test_conteudo_da_tag_para_se_a_etapa_b_sair_da_lista_fechada(tmp_path, arquivos_b, mensagem):
    a = _execucao(tmp_path, "a", *_arquivos())
    b = _execucao(tmp_path, "b", *_arquivos())
    with pytest.raises(RuntimeError, match=mensagem):  # crítica do pacote 15, A7
        _tag(a, b, tmp_path / "congelada", arquivos_b)
    assert not (tmp_path / "congelada").exists() and not (tmp_path / "congelada.gravando").exists()


@pytest.mark.rf("RNF3", "RNF1")
def test_conteudo_da_tag_para_sem_deixar_nada_se_a_comparacao_falhou_ou_um_arquivo_mudou(tmp_path):
    a = _execucao(tmp_path, "a", *_arquivos())
    b = _execucao(tmp_path, "b", *_arquivos(_etapa_a(escolhas={"logistica": "0.1"})))
    destino = tmp_path / "congelada"
    with pytest.raises(RuntimeError, match="diferem além do relatório"):
        _tag(a, b, destino)
    assert not destino.exists()
    tabela = pd.DataFrame([{"arquivo": "x", "igual": "sim", "aceito": "sim", "nota": ""}])
    c = _execucao(tmp_path, "c", *_arquivos())
    for pasta, alvo, conteudo, nome in (
        (a, a / "previsoes-validacao.csv", _csv(CABECALHO, LINHA), "previsoes-validacao.csv difere"),
        (c, c / "medida" / "tabela-medida.tex", b"% outra\n", "medida/tabela-medida.tex difere"),  # C19
    ):
        original = alvo.read_bytes()
        alvo.write_bytes(conteudo)  # depois do SHA256SUMS
        with pytest.raises(RuntimeError, match=nome):
            congelada.conteudo_da_tag(pasta, b, destino, tabela, ARQUIVOS_B, _campos(pasta), ALGARISMOS)
        assert not destino.exists() and not (tmp_path / "congelada.gravando").exists()  # crítica do pacote 15, A9
        alvo.write_bytes(original)


@pytest.mark.rf("RNF3")
def test_conteudo_da_tag_grava_em_pasta_vazia_e_limpa_a_sobra_de_tentativa_interrompida(tmp_path):
    a = _execucao(tmp_path, "a", *_arquivos())
    b = _execucao(tmp_path, "b", *_arquivos(relatorio=OUTRA_EXECUCAO.encode()))
    destino = tmp_path / "congelada"
    destino.mkdir()
    (tmp_path / "congelada.gravando").mkdir()
    (tmp_path / "congelada.gravando" / "lixo.gz").write_bytes(b"x")
    _tag(a, b, destino)
    assert (destino / "mensagem-tag.txt").is_file() and not (destino / "lixo.gz").exists()
    assert not (tmp_path / "congelada.gravando").exists()


@pytest.mark.rf("RNF1")
def test_pacote_16_tag_da_execucao_congelada_e_a_v2():
    # Decisões de 13/11/2026 (ADR-0013 §6e): mudança no código da execução ou no manifesto pede a -v2; a -v1 fica
    # na tag dela.
    assert congelada.TAG_CONGELADA == "execucao-congelada-v2"
