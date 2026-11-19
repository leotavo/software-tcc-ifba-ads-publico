"""Pacote 18 (G4, alternativa C, e V3; decisões do autor de 13/11/2026): a reprodução por terceiro.

- a tabela de fatores (`fatores.py`): comparação linha a linha, arredondamento, leitura e a parada da execução;
- `manifesto.conferir_dados` com `aceitar` e o caminho de `montar_painel` quando a coleta tem outros bytes;
- o download dos ZIPs (`obtencao.baixar_zips`) e a coleta do portal dentro do software (`obtencao.coletar_portal`),
  com o servidor e os *scripts* trocados (nenhum teste vai à rede);
- as peças da história 6 em `congelada.py`: rótulo recolocado, pasta da *tag* conferida, etapa B comparada;
- as opções avulsas do comando.

Nenhum dado da B3: tudo sintético. A tabela real e a recolocação do rótulo nas previsões reais da *tag* ficam em
`tests/ouro/test_fatores_e_historia_6_real.py`.
"""

import hashlib
import io
import sys
import types
import urllib.error

import numpy as np
import pandas as pd
import pytest

import avaliacao.__main__ as comando
from avaliacao import congelada, execucao, fatores, manifesto, obtencao

ALGARISMOS = 12


def _tabela(*linhas):
    return pd.DataFrame(linhas, columns=fatores.COLUNAS)


# --- tabela de fatores -------------------------------------------------------------------------------------------


@pytest.mark.rf("RF28", "RNF1")
def test_diferencas_sem_diferenca_da_tabela_vazia_e_arredonda_antes_de_comparar():
    registrada = _tabela(
        ("LREN3", "2015-04-10", "provento", 0.987654321098), ("LREN3", "2016-01-04", "desdobramento", 0.5)
    )
    obtida = registrada.assign(fator=[0.98765432109812, 0.5])  # mesma 12ª casa
    assert fatores.diferencas(obtida, registrada, ALGARISMOS).empty


@pytest.mark.rf("RF28", "RNF1")
def test_diferencas_lista_sobra_falta_e_fator_com_a_chave_e_sem_parar():
    registrada = _tabela(
        ("ITSA4", "2015-02-27", "provento", 0.99),
        ("ITSA4", "2015-05-29", "provento", 0.98),
        ("ITSA4", "2015-08-31", "bonificacao", 1 / 1.1),
    )
    obtida = _tabela(
        ("ITSA4", "2015-02-27", "provento", 0.99),
        ("ITSA4", "2015-05-29", "provento", 0.9800000001),  # difere na 10ª casa
        ("ITSA4", "2015-11-30", "provento", 0.97),  # o portal acrescentou
    )
    erradas = fatores.diferencas(obtida, registrada, ALGARISMOS)
    assert erradas[["data_com", "diferenca"]].values.tolist() == [
        ["2015-05-29", "fator"],
        ["2015-08-31", "falta"],
        ["2015-11-30", "sobra"],
    ]


@pytest.mark.rf("RF28", "RNF1")
def test_diferencas_conta_dois_eventos_do_mesmo_tipo_na_mesma_data():
    um = _tabela(("EQTL3", "2012-03-19", "provento", 0.99))
    dois = _tabela(("EQTL3", "2012-03-19", "provento", 0.99), ("EQTL3", "2012-03-19", "provento", 0.99))
    assert fatores.diferencas(dois, um, ALGARISMOS)["diferenca"].tolist() == ["sobra"]
    assert fatores.diferencas(um, dois, ALGARISMOS)["diferenca"].tolist() == ["falta"]


@pytest.mark.rf("RF28", "RNF3")
def test_texto_e_leitura_voltam_aos_mesmos_fatores_e_sem_coluna_de_preco(tmp_path):
    tabela = _tabela(("LREN3", "2015-04-10", "provento", 0.1 + 0.2), ("TOTS3", "2018-04-02", "desdobramento", 0.5))
    caminho = tmp_path / "fatores.csv"
    caminho.write_text(fatores.texto(tabela), "utf-8", newline="\n")
    assert caminho.read_bytes().startswith(
        b"ativo,data_com,tipo,fator\nLREN3,2015-04-10,provento,0.30000000000000004\n"
    )
    assert fatores.diferencas(fatores.ler(caminho), tabela, 17).empty
    caminho.write_text("ativo,data,fator\nLREN3,2015-04-10,0.3\n", "utf-8")
    with pytest.raises(ValueError, match="cabeçalho"):
        fatores.ler(caminho)


@pytest.mark.rf("RF28", "RNF1")
def test_conferir_coleta_compara_so_os_ativos_pedidos_e_para_na_diferenca(monkeypatch, tmp_path):
    registrada = _tabela(("LREN3", "2015-04-10", "provento", 0.99), ("PETR4", "2015-06-01", "provento", 0.97))
    (tmp_path / "fatores.csv").write_text(fatores.texto(registrada), "utf-8", newline="\n")
    monkeypatch.setattr(fatores.manifesto, "RAIZ", tmp_path)
    valores = manifesto.carregar()
    valores["dados"]["fatores_sha256"] = manifesto.sha256(tmp_path / "fatores.csv")
    lidos = []

    def tabela(bruto, codigos, valores_, caminho=None):
        lidos.append(tuple(codigos))
        return registrada[registrada["ativo"].isin(codigos)].reset_index(drop=True)

    monkeypatch.setattr(fatores, "tabela", tabela)
    assert len(fatores.conferir_coleta("bruto", ["LREN3", "BOVA11"], valores)) == 1
    assert lidos == [("LREN3",)]  # a referência do estado entra bruta e fica de fora
    monkeypatch.setattr(fatores, "tabela", lambda *a, **k: registrada.assign(fator=[0.99, 0.96]))
    with pytest.raises(ValueError, match=r"não dá a tabela de fatores.*'fator': 1"):
        fatores.conferir_coleta("bruto", ["LREN3", "PETR4"], valores)
    (tmp_path / "fatores.csv").write_text(fatores.texto(registrada.assign(fator=[0.99, 0.96])), "utf-8", newline="\n")
    with pytest.raises(ValueError, match="difere de \\[dados\\] fatores_sha256"):  # A4-B: a tabela editada não vale
        fatores.conferir_coleta("bruto", ["LREN3", "PETR4"], valores)


@pytest.mark.rf("RF28", "RNF1")
def test_diferencas_pega_um_fator_que_difere_so_no_12o_algarismo():
    registrada = _tabela(("LREN3", "2015-04-10", "provento", 0.987654321091))
    obtida = registrada.assign(fator=[0.987654321094])  # igual com 10 ou 11 algarismos (crítica 18, F14)
    assert fatores.diferencas(obtida, registrada, ALGARISMOS)["diferenca"].tolist() == ["fator"]
    assert fatores.diferencas(obtida, registrada, 11).empty


@pytest.mark.rf("RF28", "RNF1")
def test_tabela_sobre_serie_sintetica_usa_as_regras_e_os_algarismos_do_manifesto(tmp_path, monkeypatch):
    datas = pd.bdate_range("2031-01-02", periods=30)  # fora de todo evento de `eventos.csv`
    fechamento = np.linspace(20.0, 23.0, len(datas))
    bruto = pd.DataFrame(
        {
            "ativo": "LREN3",
            "data": datas,
            "abertura": fechamento,
            "maxima": fechamento,
            "minima": fechamento,
            "fechamento": fechamento,
        }
    )
    d1, d2 = datas[5].strftime("%d/%m/%Y"), datas[20].strftime("%d/%m/%Y")
    proventos = tmp_path / "proventos.csv"
    proventos.write_text(
        "ticker,typeStock,valueCash,quotedPerShares,lastDatePriorEx,corporateAction\n"
        f'LREN3,ON,"0,1234567",1,{d1},DIVIDENDO\n'
        f'LREN3,ON,"0,0765432",1,{d1},JRS CAP PROPRIO\n'
        f'LREN3,ON,"0,333",1,{d2},DIVIDENDO\n',
        "utf-8",
    )
    valores = manifesto.carregar()
    regras = []
    monkeypatch.setattr(fatores, "conferir_regras", lambda p, c, ev: regras.append(p))
    t12 = fatores.tabela(bruto, ["LREN3", "BOVA11"], valores, proventos)
    assert regras == [proventos]  # as regras da coleta antes da tabela (crítica 18, F10)
    assert t12[["ativo", "data_com", "tipo"]].values.tolist() == [
        ["LREN3", datas[5].strftime("%Y-%m-%d"), "provento"],
        ["LREN3", datas[20].strftime("%Y-%m-%d"), "provento"],
    ]
    cru = 1 - (0.1234567 + 0.0765432 * valores["eventos"]["jcp_fator"]) / fechamento[5]  # JCP líquido, somado por data
    assert t12["fator"].iloc[0] == float(format(cru, ".11e"))
    valores["dados"]["fatores_algarismos_significativos"] = 11  # o campo do manifesto, não um 12 fixo (F08)
    t11 = fatores.tabela(bruto, ["LREN3"], valores, proventos)
    assert t11["fator"].iloc[0] == float(format(cru, ".10e")) != t12["fator"].iloc[0]


# --- manifesto e painel com a coleta de outros bytes ---------------------------------------------------------------


@pytest.mark.rf("RF28")
def test_conferir_dados_devolve_os_aceitos_que_diferem_e_para_nos_outros(tmp_path):
    (tmp_path / "dados").mkdir()
    for nome in ("a.zip", "proventos.csv"):
        (tmp_path / "dados" / nome).write_bytes(nome.encode())
    certos = {n: manifesto.sha256(tmp_path / "dados" / n) for n in ("a.zip", "proventos.csv")}
    valores = {"dados": {"pasta": "dados", "sha256": {**certos, "proventos.csv": "0" * 64}}}
    assert manifesto.conferir_dados(valores, tmp_path, aceitar=("proventos.csv",)) == ["proventos.csv"]
    with pytest.raises(ValueError, match="proventos.csv difere"):
        manifesto.conferir_dados(valores, tmp_path)  # sem `aceitar`, como antes do pacote 18
    valores["dados"]["sha256"]["a.zip"] = "1" * 64
    with pytest.raises(ValueError, match="a.zip difere"):  # os ZIPs nunca passam por outro critério
        manifesto.conferir_dados(valores, tmp_path, aceitar=("proventos.csv",))
    valores["dados"]["sha256"]["a.zip"] = certos["a.zip"]
    (tmp_path / "dados" / "proventos.csv").unlink()
    with pytest.raises(FileNotFoundError):  # ausente para mesmo aceito
        manifesto.conferir_dados(valores, tmp_path, aceitar=("proventos.csv",))


def _painel_espiao(monkeypatch, diferentes):
    datas = pd.bdate_range("2014-01-01", periods=80)
    gerador = np.random.default_rng(5)
    precos = {a: 20 * np.exp(np.cumsum(gerador.normal(0, 0.02, len(datas)))) for a in ("LREN3", "BOVA11")}
    bruto = pd.concat(
        [
            pd.DataFrame({"ativo": a, "data": datas, "abertura": p, "maxima": p, "minima": p, "fechamento": p})
            for a, p in precos.items()
        ],
        ignore_index=True,
    )
    chamadas = []
    monkeypatch.setattr(
        execucao.manifesto,
        "conferir_dados",
        lambda valores, aceitar=(): chamadas.append(aceitar) or (diferentes if aceitar else []),
    )
    monkeypatch.setattr(execucao, "ler_zips", lambda *args, **kwargs: bruto)
    monkeypatch.setattr(execucao, "conferir_regras", lambda *args: None)
    monkeypatch.setattr(execucao, "_serie_ajustada", lambda b, ativo, v: b[b["ativo"] == ativo].reset_index(drop=True))
    monkeypatch.setattr(
        execucao, "conferir_coleta", lambda b, codigos, v: chamadas.append(("tabela", len(b), tuple(codigos)))
    )
    return chamadas, len(bruto)


@pytest.mark.rf("RF28", "RNF1")
def test_montar_painel_exige_os_bytes_e_so_com_aceitar_coleta_confere_pela_tabela_na_serie_inteira(monkeypatch):
    valores = manifesto.carregar()
    portal = (valores["dados"]["proventos"], valores["dados"]["portal_eventos"])
    chamadas, _ = _painel_espiao(monkeypatch, [valores["dados"]["proventos"]])
    execucao.montar_painel(valores)
    assert chamadas == [()]  # A2-A (16/11/2026): as execuções registradas exigem os bytes do manifesto (RF28)
    chamadas, linhas = _painel_espiao(monkeypatch, [valores["dados"]["proventos"]])
    execucao.montar_painel(valores, ate=pd.Timestamp("2014-03-01"), ativos=["LREN3", "BOVA11"], aceitar_coleta=True)
    assert chamadas == [portal, ("tabela", linhas, ("LREN3", "BOVA11"))]  # os ativos do painel, antes do corte (E04)
    chamadas, _ = _painel_espiao(monkeypatch, [])
    execucao.montar_painel(valores, aceitar_coleta=True)
    assert chamadas == [portal]  # com os bytes do manifesto, a tabela não é recalculada


@pytest.mark.rf("RF28", "RNF1")
def test_conferir_fatores_aceita_a_coleta_com_outros_bytes_e_confere_pela_tabela(monkeypatch, capsys):
    valores = manifesto.carregar()
    portal = (valores["dados"]["proventos"], valores["dados"]["portal_eventos"])
    chamadas = []
    monkeypatch.setattr(
        comando.manifesto, "conferir_dados", lambda v, aceitar=(): chamadas.append(aceitar) or [portal[0]]
    )
    monkeypatch.setattr(comando, "ler_zips", lambda *a, **k: "bruto")
    monkeypatch.setattr(comando, "conferir", lambda bruto: None)
    monkeypatch.setattr(
        comando.fatores, "conferir_coleta", lambda b, c, v: chamadas.append(tuple(c)) or pd.DataFrame({"x": [1, 2]})
    )
    comando.main(["--fatores"])
    assert chamadas == [portal, tuple(fatores.ativos_ajustados(valores))]  # crítica 18, H11
    saida = capsys.readouterr().out
    assert "2 fatores iguais" in saida and "com outros bytes" in saida


# --- download dos ZIPs ----------------------------------------------------------------------------------------------


def _valores_zips(tmp_path, conteudos):
    valores = manifesto.carregar()
    valores["periodos"] = {**valores["periodos"], "ano_inicio": 2010, "ano_fim": 2010 + len(conteudos) - 1}
    valores["dados"] = {
        **valores["dados"],
        "pasta": str(tmp_path / "dados"),
        "cotahist_endereco": "https://exemplo.invalido/COTAHIST_A{ano}.ZIP",
        "sha256": {f"COTAHIST_A{2010 + i}.ZIP": hashlib.sha256(c).hexdigest() for i, c in enumerate(conteudos)},
    }
    return valores


@pytest.mark.rf("RF28", "RNF1")
def test_baixar_zips_confere_o_sha256_e_nao_troca_o_que_ja_esta(tmp_path, monkeypatch):
    conteudos = [b"zip de 2010" * 1000, b"zip de 2011", b"zip de 2012"]
    valores = _valores_zips(tmp_path, conteudos)
    monkeypatch.setattr(manifesto, "RAIZ", tmp_path)
    pedidos = []

    def abrir(endereco):
        pedidos.append(endereco)
        return io.BytesIO(conteudos[int(endereco[-8:-4]) - 2010])

    (tmp_path / "dados").mkdir()
    (tmp_path / "dados" / "COTAHIST_A2011.ZIP").write_bytes(conteudos[1])
    situacoes = obtencao.baixar_zips(valores, abrir)
    assert situacoes == [
        ("COTAHIST_A2010.ZIP", "baixado"),
        ("COTAHIST_A2011.ZIP", "ja conferia"),
        ("COTAHIST_A2012.ZIP", "baixado"),
    ]
    assert pedidos == ["https://exemplo.invalido/COTAHIST_A2010.ZIP", "https://exemplo.invalido/COTAHIST_A2012.ZIP"]
    assert (tmp_path / "dados" / "COTAHIST_A2010.ZIP").read_bytes() == conteudos[0]
    assert obtencao.baixar_zips(valores, abrir) and len(pedidos) == 2  # tudo já confere: nada baixa de novo


@pytest.mark.rf("RF28", "RNF1")
def test_baixar_zips_para_com_bytes_errados_sem_deixar_arquivo_e_sem_trocar_o_existente(tmp_path, monkeypatch):
    conteudos = [b"certo 2010", b"certo 2011", b"certo 2012"]
    valores = _valores_zips(tmp_path, conteudos)
    (tmp_path / "dados").mkdir()
    (tmp_path / "dados" / "COTAHIST_A2012.ZIP").write_bytes(b"outro")

    def abrir(endereco):
        if "2011" in endereco:
            raise urllib.error.URLError("sem rede")
        return io.BytesIO(b"republicado pela B3")

    with pytest.raises(RuntimeError, match=r"COTAHIST_A2010.ZIP', 'COTAHIST_A2011.ZIP', 'COTAHIST_A2012.ZIP"):
        obtencao.baixar_zips(valores, abrir)
    assert sorted(p.name for p in (tmp_path / "dados").iterdir()) == ["COTAHIST_A2012.ZIP"]
    assert (tmp_path / "dados" / "COTAHIST_A2012.ZIP").read_bytes() == b"outro"


@pytest.mark.rf("RF28", "RNF1")
def test_baixar_zips_nao_troca_arquivo_de_outros_bytes_mesmo_com_o_servidor_certo(tmp_path):
    conteudos = [b"certo 2010"]
    valores = _valores_zips(tmp_path, conteudos)
    (tmp_path / "dados").mkdir()
    (tmp_path / "dados" / "COTAHIST_A2010.ZIP").write_bytes(b"outro")
    pedidos = []
    with pytest.raises(RuntimeError, match="COTAHIST_A2010.ZIP"):
        obtencao.baixar_zips(valores, lambda endereco: pedidos.append(endereco) or io.BytesIO(conteudos[0]))
    assert pedidos == [] and (tmp_path / "dados" / "COTAHIST_A2010.ZIP").read_bytes() == b"outro"  # crítica 18, O02


@pytest.mark.rf("RF28", "RNF1")
def test_baixar_zips_baixa_na_parte_temporaria_e_a_apaga_numa_falha_no_meio(tmp_path, monkeypatch):
    conteudos = [b"0123456789", b"abcdefghij"]
    valores = _valores_zips(tmp_path, conteudos)
    final = {ano: tmp_path / "dados" / f"COTAHIST_A{ano}.ZIP" for ano in (2010, 2011)}
    vistos = []

    class Resposta(io.BytesIO):
        def __init__(self, ano, conteudo):
            super().__init__(conteudo)
            self.ano, self.lidos = ano, 0

        def read(self, n=-1):
            parte = final[self.ano].with_name(final[self.ano].name + ".baixando")
            vistos.append((self.ano, final[self.ano].exists(), parte.exists()))
            self.lidos += 1
            if self.ano == 2011 and self.lidos == 2:
                raise OSError("a conexão caiu no meio")
            return super().read(n)

    monkeypatch.setattr(obtencao, "BLOCO", 4)
    with pytest.raises(RuntimeError, match="COTAHIST_A2011.ZIP"):
        obtencao.baixar_zips(
            valores, lambda endereco: Resposta(int(endereco[-8:-4]), conteudos[int(endereco[-8:-4]) - 2010])
        )
    assert vistos and all(v[1:] == (False, True) for v in vistos)  # nome final só depois do SHA-256 (O06)
    assert final[2010].read_bytes() == conteudos[0]
    assert sorted(p.name for p in (tmp_path / "dados").iterdir()) == ["COTAHIST_A2010.ZIP"]  # sem a parte (O05)


# --- coleta do portal dentro do software ----------------------------------------------------------------------------


def _scripts_falsos(monkeypatch, retorno_reconstrutor):
    rodados = []
    biblioteca = types.SimpleNamespace(LOG=[], gravados=[])
    biblioteca._grava_log = lambda: biblioteca.gravados.append((sys.argv[0], list(biblioteca.LOG)))
    monkeypatch.setitem(sys.modules, "valida_proventos_b3_lib", biblioteca)

    def modulo(nome):
        def main(argumentos):
            rodados.append((nome, argumentos))
            biblioteca.LOG.append(nome)
            return retorno_reconstrutor if nome == "reconstroi" else None

        arquivos = {"proventos_b3.csv": ("proventos", "", ()), "eventos_portal_b3.csv": ("portal_eventos", "", ())}
        return types.SimpleNamespace(main=main, ARQUIVOS=arquivos)

    monkeypatch.setattr(obtencao, "_modulo", modulo)
    return rodados, biblioteca


@pytest.mark.rf("RF28", "RNF1")
def test_coletar_roda_os_tres_coletores_e_o_reconstrutor_cada_um_com_o_seu_registro(tmp_path, monkeypatch):
    rodados, biblioteca = _scripts_falsos(monkeypatch, 0)
    valores = manifesto.carregar()
    antes = sys.argv[0]
    assert obtencao.coletar_portal(valores, tmp_path) == {
        valores["dados"]["proventos"]: "bytes do manifesto",
        valores["dados"]["portal_eventos"]: "bytes do manifesto",
    }
    assert [nome for nome, _ in rodados] == ["coleta_proventos_b3", "coleta_p6", "achata_p6", "reconstroi"]
    assert rodados[0][1] == ["--saida", str(tmp_path)] and rodados[3][1][:2] == ["--recoleta", str(tmp_path)]
    assert [(a.split("\\")[-1].split("/")[-1], log) for a, log in biblioteca.gravados] == [
        ("coleta_proventos_b3.py", ["coleta_proventos_b3"]),
        ("coleta_p6.py", ["coleta_p6"]),
        ("achata_p6.py", ["achata_p6"]),
    ]
    assert sys.argv[0] == antes
    rodados.clear()
    obtencao.coletar_portal(valores, tmp_path, consultar=False)
    assert [nome for nome, _ in rodados] == ["achata_p6", "reconstroi"]


@pytest.mark.rf("RF28", "RNF1")
def test_coletar_com_linha_faltando_grava_a_coleta_como_veio_so_se_a_tabela_de_fatores_bater(tmp_path, monkeypatch):
    _scripts_falsos(monkeypatch, 1)
    valores = manifesto.carregar()
    valores["dados"] = {**valores["dados"], "pasta": str(tmp_path / "dados")}
    (tmp_path / "dados").mkdir()
    for nome in ("proventos_b3.csv", "eventos_portal_b3.csv"):
        (tmp_path / nome).write_bytes(f"como veio: {nome}\n".encode())
    monkeypatch.setattr(obtencao, "ler_zips", lambda *a, **k: "bruto")
    monkeypatch.setattr(obtencao, "conferir", lambda bruto: None)

    def nao_bate(bruto, codigos, valores_, caminho):
        raise ValueError("a coleta do portal não dá a tabela de fatores")

    monkeypatch.setattr(obtencao.fatores, "conferir_coleta", nao_bate)
    with pytest.raises(ValueError, match="não dá a tabela"):
        obtencao.coletar_portal(valores, tmp_path)
    assert not any((tmp_path / "dados").iterdir())
    lidos = []
    monkeypatch.setattr(obtencao.fatores, "conferir_coleta", lambda b, c, v, caminho: lidos.append(caminho))
    como = obtencao.coletar_portal(valores, tmp_path)
    assert set(como.values()) == {"tabela de fatores"} and lidos == [tmp_path / "proventos_b3.csv"]
    destino = tmp_path / "dados" / valores["dados"]["proventos"]
    assert destino.read_bytes() == b"como veio: proventos_b3.csv\n"
    with pytest.raises(RuntimeError, match="já existe com outros bytes"):
        obtencao.coletar_portal(valores, tmp_path)


# --- história 6: as peças de congelada.py ---------------------------------------------------------------------------

ORIGINAL = (
    b"data,fim_rotulo,eventos_sha256,proventos_sha256,ativo,janela,modelo,parametro,valor,semente,semente_manifesto,"
    b"rotulo,estado_200,estado_100,estado_250,escore,previsao\n"
    b"2015-01-02,2015-01-09,e,p,LREN3,J00,arvore,max_depth,8,0,0,1,alta,alta,baixa,0.61,1\n"
    b"2015-01-02,2015-01-09,e,p,BOVA11,J00,arvore,max_depth,8,0,0,0,alta,alta,baixa,0.42,0\n"
    b"2015-01-05,2015-01-12,e,p,LREN3,J00,logistica,C,0.01,,,0,baixa,baixa,baixa,0.49,0\n"
)
ROTULOS = {("LREN3", "2015-01-02"): 1, ("BOVA11", "2015-01-02"): 0, ("LREN3", "2015-01-05"): 0}


@pytest.mark.rf("RNF3", "RNF1")
def test_com_rotulo_desfaz_a_retirada_byte_a_byte_e_para_sem_rotulo_ou_com_a_coluna():
    sem = congelada.sem_coluna(ORIGINAL)
    assert congelada.com_rotulo(sem, ROTULOS) == ORIGINAL
    trocado = {**ROTULOS, ("BOVA11", "2015-01-02"): 1}
    assert hashlib.sha256(congelada.com_rotulo(sem, trocado)).digest() != hashlib.sha256(ORIGINAL).digest()
    with pytest.raises(ValueError, match="1 linhas sem rótulo"):
        congelada.com_rotulo(sem, {k: v for k, v in ROTULOS.items() if k[0] != "BOVA11"})
    with pytest.raises(ValueError, match="já tem a coluna"):
        congelada.com_rotulo(ORIGINAL, ROTULOS)


@pytest.mark.rf("RNF1")
def test_conferir_pasta_da_tag_para_com_arquivo_adulterado_ou_fora_da_lista(tmp_path):
    (tmp_path / "medida").mkdir()
    (tmp_path / "a.csv").write_bytes(b"a\n")
    (tmp_path / "medida" / "b.csv").write_bytes(b"b\n")
    (tmp_path / "SHA256SUMS").write_text(comando.sha256_dos_arquivos(tmp_path), "utf-8", newline="\n")
    assert set(congelada.conferir_pasta_da_tag(tmp_path)) == {"a.csv", "medida/b.csv"}
    (tmp_path / "solto.txt").write_bytes(b"x")
    with pytest.raises(RuntimeError, match="fora do SHA256SUMS da tag"):
        congelada.conferir_pasta_da_tag(tmp_path)
    (tmp_path / "solto.txt").unlink()
    (tmp_path / "medida" / "b.csv").write_bytes(b"B\n")
    with pytest.raises(RuntimeError, match="medida/b.csv ausente ou diferente"):
        congelada.conferir_pasta_da_tag(tmp_path)


@pytest.mark.rf("RNF1", "RF29")
def test_comparar_com_a_tag_aceita_so_o_relatorio_mascarado(tmp_path):
    tag, nova = tmp_path / "tag", tmp_path / "nova"
    (tag / "medida").mkdir(parents=True)
    nova.mkdir()
    relatorio = (
        "- *Commit*: `abc (etapa B); abc (etapa A, em `saidas/fase3-20261110T024939-abc`)`\n"
        "- Comando: `python -m avaliacao --fase 3  # etapa B`\n"
        "- Início: 2026-11-10T02:49:39-03:00\n- Máquina: X\nAB alta 61,2\n"
    )
    (tag / "medida" / "relatorio-execucao.md").write_text(relatorio, "utf-8")
    (tag / "medida" / "tabela.csv").write_bytes(b"t\n")
    (tag / "medida" / "SHA256SUMS-etapa-b").write_text(
        comando.sha256_dos_arquivos(tag / "medida"), "utf-8", newline="\n"
    )
    outro = (
        "- *Commit*: `abc (etapa B); abc (etapa A, em `saidas/historia6-20261116T180000-def/etapa-a`)`\n"
        "- Comando: `python -m avaliacao --historia-6`\n"
        "- Início: 2026-11-16T18:00:00-03:00\n- Máquina: Y\nAB alta 61,2\n"
    )
    (nova / "relatorio-execucao.md").write_text(outro, "utf-8")
    (nova / "tabela.csv").write_bytes(b"t\n")
    arquivos = ("tabela.csv", "relatorio-execucao.md")
    tabela = congelada.comparar_com_a_tag(nova, tag, arquivos)
    assert tabela["igual"].tolist() == ["sim", "nao"] and (tabela["aceito"] == "sim").all()
    (nova / "relatorio-execucao.md").write_text(outro.replace("61,2", "61,3"), "utf-8")
    assert congelada.comparar_com_a_tag(nova, tag, arquivos)["aceito"].tolist() == ["sim", "nao"]
    (nova / "tabela.csv").unlink()
    assert congelada.comparar_com_a_tag(nova, tag, arquivos)["nota"].iloc[0] == "ausente de um dos lados"


# --- opções do comando ----------------------------------------------------------------------------------------------


@pytest.mark.rf("RNF1")
@pytest.mark.parametrize(
    "argumentos",
    [
        ["--baixar", "--fase", "3"],
        ["--coletar", "--fatores"],
        ["--historia-6", "--medida", "x"],
        ["--historia-6", "congelada", "--baixar"],
        ["--sem-rede"],
        ["--fatores", "--sem-rede"],
        ["--cvm", "--fase", "3"],  # pacote 17 (painel 97, A9: M09 da crítica 17)
        ["--cvm", "--fatores"],
    ],
)
def test_opcoes_do_pacote_18_vao_sozinhas(argumentos):
    with pytest.raises(SystemExit):
        comando.main(argumentos)


@pytest.mark.rf("RNF1")
def test_coletar_sem_pasta_usa_a_do_dia_e_com_sem_rede_nao_consulta(monkeypatch):
    chamadas = []
    monkeypatch.setattr(
        comando.obtencao, "coletar_portal", lambda v, saida, consultar: chamadas.append((saida, consultar)) or {}
    )
    comando.main(["--coletar"])
    comando.main(["--coletar", "outra", "--sem-rede"])
    assert chamadas[0][0].parent.name == "dados" and chamadas[0][0].name.startswith("recoleta-")
    assert chamadas[0][1] is True and chamadas[1] == (comando.Path("outra").resolve(), False)


@pytest.mark.rf("RNF1", "RNF3")
def test_listados_arredondados_iguala_somas_em_outra_ordem_e_confere_o_formato():
    a, b = 0.1 + 0.2 + 0.3, 0.3 + 0.2 + 0.1  # o mesmo decimal, outro binário (A1 da crítica 18)
    assert a != b
    texto = "ativo,data_com,tipos,valor\nPETR4,2016-03-01,RENDIMENTO,{}\n"
    um = congelada.listados_arredondados(texto.format(repr(a)).encode(), ALGARISMOS)
    assert um == congelada.listados_arredondados(texto.format(repr(b)).encode(), ALGARISMOS)
    assert um == b"ativo,data_com,tipos,valor\nPETR4,2016-03-01,RENDIMENTO,0.6\n"
    outro = congelada.listados_arredondados(texto.format("0.600000000001").encode(), ALGARISMOS)
    assert outro != um  # o 12º algarismo ainda conta
    with pytest.raises(ValueError, match="cabeçalho"):
        congelada.listados_arredondados(b"ativo,data,valor\n", ALGARISMOS)
