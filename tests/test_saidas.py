"""RF16, RF29 e RF30: colunas da tabela da medida, campos do relatório e lista de SHA-256."""

import hashlib

import pytest

from avaliacao.saidas import COLUNAS_TABELA, PENDENTES, relatorio, sha256_dos_arquivos, tabela_medida

MEDIDA = {
    "ab_alta": 0.52,
    "ab_baixa": 0.49,
    "distancia_50_alta": 0.02,
    "distancia_50_baixa": -0.01,
    "d": -0.03,
    "ativo_dias_alta": 100,
    "ativo_dias_baixa": 80,
    "taxa_base_alta": 0.4,
    "taxa_base_baixa": 0.5,
}


@pytest.mark.rf("RF16")
def test_tabela_tem_as_colunas_do_texto_e_pendentes_vazias():
    tabela = tabela_medida([{"modelo": "logistica", "ativos": "LREN3", "configuracao": "C=0.1", **MEDIDA}])
    assert list(tabela.columns) == COLUNAS_TABELA
    assert len(tabela) == 1
    assert (tabela[PENDENTES] == "").all(axis=None)


@pytest.mark.rf("RF16")
def test_tabela_para_com_coluna_faltando_ou_sobrando():
    with pytest.raises(ValueError, match="colunas da tabela"):
        tabela_medida([{"modelo": "logistica", "ativos": "LREN3", **MEDIDA}])
    with pytest.raises(ValueError, match="colunas da tabela"):
        tabela_medida([{"modelo": "x", "ativos": "y", "configuracao": "z", "extra": 1, **MEDIDA}])


@pytest.mark.rf("RF29")
def test_sha256_dos_arquivos_em_ordem_e_sem_a_propria_lista(tmp_path):
    (tmp_path / "b.csv").write_bytes(b"2\n")
    (tmp_path / "a.csv").write_bytes(b"1\n")
    (tmp_path / "SHA256SUMS").write_text("velho")
    texto = sha256_dos_arquivos(tmp_path)
    assert texto == f"{hashlib.sha256(b'1\n').hexdigest()}  a.csv\n{hashlib.sha256(b'2\n').hexdigest()}  b.csv\n"


@pytest.mark.rf("RF29", "RF30", "RNF2")
def test_relatorio_traz_commit_tag_tempo_maquina_tentativas_e_o_que_ficou_de_fora():
    campos = {
        "fase": 1,
        "commit": "abc1234",
        "tag": "manifesto-v1",
        "tag_objeto": "f" * 40,
        "comando": "python -m avaliacao --fase 1",
        "inicio": "2026-11-07T03:00:00-03:00",
        "fim": "2026-11-07T03:05:00-03:00",
        "duracao": "0:05:00",
        "maquina": "PC; Windows",
        "versoes": "python=3.14.4",
        "eventos_sha256": "e" * 64,
        "proventos_sha256": "p" * 64,
        "proventos_arquivo": "proventos_b3-2026-11-14.csv",
        "tentativas": 3,
        "modelo": "logistica",
        "parametro": "C",
        "escolha": 0.1,
        "escolha_tipos": 0.01,
        "selecao_md": "tabela",
        "ativos": "LREN3",
        "janelas": 22,
        "linhas_teste": 180,
        "saltos_marcados": 2,
        "medida": MEDIDA,
        "aquecimento": {"V2013": {"treino": 34, "avaliacao": 0}},
        "fora": ["seis ativos"],
        "vieses": ["sobreposição dos rótulos"],
    }
    texto = relatorio(campos)
    for trecho in [
        "abc1234",
        "manifesto-v1",
        "0:05:00",
        "PC; Windows",
        "python=3.14.4",
        "Tentativas avaliadas nesta fase: 3",
        "C = 0.1",
        "C = 0.01",
        "V2013=34/0",
        "seis ativos",
        "sobreposição dos rótulos",
        "d = -0.0300",
        "Dias marcados em `saltos-marcados.csv`: 2",
    ]:
        assert trecho in texto
