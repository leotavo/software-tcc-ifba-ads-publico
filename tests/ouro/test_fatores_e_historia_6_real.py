"""Pacote 18 sobre os arquivos reais de `dados/` (G4, alternativa C, e V3).

- A tabela de fatores calculada da coleta de 14/11/2026 e do COTAHIST é a versionada em `fatores.csv`, byte a byte.
- A história 6 sobre a *tag* `execucao-congelada-v1`: com as regras da `-v1` (JCP bruto, item 7 de 11/11), o rótulo
  recolocado nas previsões de teste e da linha de base da *tag* dá o SHA-256 do original registrado na mensagem dela, e
  o alarme de saltos e os proventos listados refeitos dão os do `SHA256SUMS` registrado da etapa A. É a etapa A da
  história 6 sobre previsões reais; a etapa B inteira sobre a `-v2` fica para depois do pacote 20 (a *tag* da `-v1` não
  tem o comando, e o código da `-v2` não é o da execução dela).
"""

import copy
import gzip
import hashlib
import subprocess

import pytest

import avaliacao.__main__ as comando
from avaliacao import congelada, execucao, fatores, manifesto

TAG_V1 = "execucao-congelada-v1"


@pytest.mark.rf("RF28", "RNF1", "RNF3")
def test_tabela_de_fatores_da_coleta_real_e_a_versionada(valores, painel_bruto):
    codigos = fatores.ativos_ajustados(valores)
    obtida = fatores.tabela(painel_bruto, codigos, valores)
    versionada = manifesto.RAIZ / valores["dados"]["fatores"]
    assert fatores.texto(obtida).encode("utf-8") == versionada.read_bytes()
    assert set(obtida["ativo"]) == set(codigos) and len(obtida) == 358  # 16/11/2026: 358 fatores, 6 ativos
    assert fatores.diferencas(obtida, fatores.ler(versionada), 12).empty


def _da_tag(caminho: str) -> bytes:
    feito = subprocess.run(
        ["git", "-C", str(manifesto.RAIZ), "show", f"{TAG_V1}:congelada/{caminho}"], capture_output=True, check=False
    )
    if feito.returncode != 0:
        pytest.skip(f"tag {TAG_V1} ausente neste clone")
    return feito.stdout


@pytest.mark.rf("RNF1", "RNF3", "RF11")
def test_historia_6_recoloca_o_rotulo_real_nas_previsoes_da_tag_v1(valores, painel_bruto, monkeypatch, tmp_path):
    mensagem = congelada.ler_mensagem(_da_tag(congelada.MENSAGEM).decode("utf-8"))
    somas_a = dict(
        reversed(linha.split("  ", 1)) for linha in _da_tag(congelada.SOMAS_ETAPA_A).decode("utf-8").splitlines()
    )
    v1 = copy.deepcopy(valores)
    v1["eventos"]["jcp"] = "bruto"  # a regra da -v1 (11/11); o resto do ajuste é o mesmo, com os mesmos bytes de coleta
    for chave in ("correcoes", "correcoes_sha256"):  # a -v1 não tinha a correção da V1b (pacote 17, 18/11/2026)
        v1["eventos"].pop(chave, None)
    monkeypatch.setattr(
        execucao,
        "ler_zips",
        lambda caminhos, ativos, *args, **kwargs: painel_bruto[painel_bruto["ativo"].isin(list(ativos))].reset_index(
            drop=True
        ),
    )
    painel = execucao.montar_painel(v1, ativos=v1["ativos"]["codigos"])
    rotulos = comando._rotulos_do_painel(painel)
    for nome in comando.REFEITOS_DA_ETAPA_A:
        sem = gzip.decompress(_da_tag(f"{nome}.gz"))
        assert hashlib.sha256(sem).hexdigest() == mensagem[f"{nome}.sem_rotulo_sha256"], nome
        com = congelada.com_rotulo(sem, rotulos)
        assert hashlib.sha256(com).hexdigest() == mensagem[f"{nome}.sha256"] == somas_a[nome], nome
    saltos, listados = tmp_path / "saltos-marcados.csv", tmp_path / "proventos-listados.csv"
    execucao.marcar_saltos(painel, v1).to_csv(saltos, index=False, lineterminator="\n", date_format="%Y-%m-%d")
    execucao.proventos_listados(painel, v1).to_csv(listados, index=False, lineterminator="\n")
    for caminho in (saltos, listados):
        assert hashlib.sha256(caminho.read_bytes()).hexdigest() == somas_a[caminho.name], caminho.name
