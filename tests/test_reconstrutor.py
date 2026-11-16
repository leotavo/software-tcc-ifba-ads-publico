"""O reconstrutor de `coleta/` repõe a ordem registrada de uma recoleta e só grava o que confere com o manifesto.

RF28: "gravar caminho e SHA-256 dos dados no manifesto". A coleta refeita só serve à execução se sair com o SHA-256 do
manifesto; estes testes cobrem o caminho da recoleta até esse SHA-256, com CSV sintético (nenhum dado do portal).
Desde o pacote 18 (A2-A), uma coleta com outros bytes passa pela tabela de fatores só em `--coletar`, `--fatores` e
`--historia-6`; as execuções registradas exigem os bytes do manifesto.
`coleta/` fica fora de `src/` e do `pythonpath` do projeto: os módulos são carregados pelo caminho.
"""

import hashlib
import importlib.util
import json
import subprocess
import sys
import tomllib

import pytest

from avaliacao import manifesto

COLETA = manifesto.RAIZ / "coleta"
CHAVE = ("ticker", "lastDatePriorEx", "corporateAction")
CABECALHO = "ticker,corporateAction,lastDatePriorEx,valueCash\n"
LINHAS = [
    'AAAA3,DIVIDENDO,03/03/1997,"0,11"\n',
    'AAAA3,DIVIDENDO,03/03/1997,"0,22"\n',  # mesma chave da anterior, outro valor
    'AAAA3,JRS CAP PROPRIO,10/05/2011,"0,50"\n',
    'AAAA3,JRS CAP PROPRIO,10/05/2011,"0,50"\n',  # linha repetida, byte a byte
    'BBBB4,DIVIDENDO,21/03/1997,"1,00"\n',
]
REGISTRADO = (CABECALHO + "".join(LINHAS)).encode("utf-8")


def _carrega(nome):
    """Um módulo de `coleta/`, carregado pelo caminho (o `pyproject.toml` não muda)."""
    if str(COLETA) not in sys.path:
        sys.path.insert(0, str(COLETA))  # os scripts importam a biblioteca pelo nome, como quando rodam
    especificacao = importlib.util.spec_from_file_location(f"coleta_{nome}", COLETA / f"{nome}.py")
    modulo = importlib.util.module_from_spec(especificacao)
    especificacao.loader.exec_module(modulo)
    return modulo


reconstroi = _carrega("reconstroi")
LISTA = reconstroi.lista_de(REGISTRADO)


def _recoleta(*ordem, extras=()):
    """Uma recoleta sintética: o cabeçalho, as linhas de `LINHAS` nas posições de `ordem` e as linhas extras."""
    return (CABECALHO + "".join(LINHAS[i] for i in ordem) + "".join(extras)).encode("utf-8")


def _sha(texto):
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


@pytest.mark.rf("RF28")
def test_lista_tem_uma_entrada_por_linha_fisica_com_cabecalho_e_sem_entrada_vazia():
    assert len(LISTA) == 1 + len(LINHAS)
    assert LISTA[0] == _sha(CABECALHO)
    assert LISTA[1:] == [_sha(linha) for linha in LINHAS]
    assert len(set(LISTA)) == len(LISTA) - 1  # a linha repetida aparece duas vezes: multiconjunto


@pytest.mark.rf("RF28")
def test_ordem_trocada_e_corrigida_byte_a_byte():
    feito = reconstroi.reconstruir(_recoleta(1, 0, 4, 2, 3), LISTA, CHAVE)
    assert feito.conteudo == REGISTRADO
    assert feito.sobras == [] and feito.faltas == []


@pytest.mark.rf("RF28")
def test_linha_a_mais_passa_e_e_listada_por_chave_e_sha_sem_valor():
    nova = 'BBBB4,DIVIDENDO,15/09/2026,"7,77"\n'
    feito = reconstroi.reconstruir(_recoleta(0, 1, 2, 3, 4, extras=[nova]), LISTA, CHAVE)
    assert feito.conteudo == REGISTRADO
    assert feito.faltas == []
    assert feito.sobras == [reconstroi.Sobra(7, "BBBB4 | 15/09/2026 | DIVIDENDO", _sha(nova))]
    assert "7,77" not in repr(feito.sobras)


@pytest.mark.rf("RF28")
def test_linha_alterada_para_a_reconstrucao():
    alterada = 'BBBB4,DIVIDENDO,21/03/1997,"1,01"\n'
    feito = reconstroi.reconstruir(_recoleta(0, 1, 2, 3, extras=[alterada]), LISTA, CHAVE)
    assert feito.conteudo is None
    assert feito.faltas == [reconstroi.Falta(6, _sha(LINHAS[4]))]
    assert feito.sobras == [reconstroi.Sobra(6, "BBBB4 | 21/03/1997 | DIVIDENDO", _sha(alterada))]


@pytest.mark.rf("RF28")
def test_linha_repetida_e_consumida_uma_ocorrencia_por_entrada():
    uma_so = reconstroi.reconstruir(_recoleta(0, 1, 2, 4), LISTA, CHAVE)
    assert uma_so.conteudo is None  # um conjunto ou dicionário aceitaria; a lista pede duas ocorrências
    assert uma_so.faltas == [reconstroi.Falta(5, _sha(LINHAS[3]))]
    tres = reconstroi.reconstruir(_recoleta(2, 0, 1, 3, 4, extras=[LINHAS[2]]), LISTA, CHAVE)
    assert tres.conteudo == REGISTRADO
    assert tres.sobras == [reconstroi.Sobra(7, "AAAA3 | 10/05/2011 | JRS CAP PROPRIO", _sha(LINHAS[2]))]


@pytest.mark.rf("RF28")
def test_fim_de_arquivo_nao_ganha_nem_perde_byte():
    feito = reconstroi.reconstruir(_recoleta(4, 3, 2, 1, 0), LISTA, CHAVE)
    assert feito.conteudo.endswith(b"\n") and not feito.conteudo.endswith(b"\n\n")
    assert len(feito.conteudo) == len(REGISTRADO)
    sem_quebra_final = reconstroi.reconstruir(REGISTRADO[:-1], LISTA, CHAVE)  # nada é normalizado
    assert sem_quebra_final.conteudo is None
    assert sem_quebra_final.faltas == [reconstroi.Falta(6, _sha(LINHAS[4]))]
    com_crlf = reconstroi.reconstruir(REGISTRADO.replace(b"\n", b"\r\n"), LISTA, CHAVE)
    assert com_crlf.conteudo is None and len(com_crlf.faltas) == len(LISTA)


@pytest.mark.rf("RF28")
def test_lista_com_entrada_vazia_ou_que_nao_e_sha_para(tmp_path):
    boa = tmp_path / "boa.sha256"
    boa.write_text("".join(sha + "\n" for sha in LISTA), encoding="ascii", newline="\n")
    assert reconstroi.ler_lista(boa) == LISTA
    for ruim in ("\n".join(LISTA) + "\n\n", LISTA[0] + "\n\n" + LISTA[1] + "\n", "# lista\n" + LISTA[0] + "\n", ""):
        caminho = tmp_path / "ruim.sha256"
        caminho.write_text(ruim, encoding="ascii", newline="\n")
        with pytest.raises(ValueError):
            reconstroi.ler_lista(caminho)


def _cenario(tmp_path, recoleta, sha_no_manifesto=None, nome_proventos="proventos_b3.csv"):
    """Pastas de um ensaio do comando: recoleta, listas, manifesto sintético e destino. Devolve os argumentos. O
    manifesto dá o nome de cada arquivo em `[dados]` (A2 da crítica do pacote 16), e o reconstrutor grava com ele."""
    eventos = b"emissora,label,lastDatePrior,factor\nAAAA,DESDOBRAMENTO,01/02/2015,400\n"
    pasta, listas, destino = tmp_path / "recoleta", tmp_path / "listas", tmp_path / "dados"
    pasta.mkdir(parents=True)
    listas.mkdir()
    (pasta / "proventos_b3.csv").write_bytes(recoleta)
    (pasta / "eventos_portal_b3.csv").write_bytes(eventos)
    for nome, conteudo in (("linhas-proventos.sha256", REGISTRADO), ("linhas-eventos.sha256", eventos)):
        (listas / nome).write_bytes("".join(sha + "\n" for sha in reconstroi.lista_de(conteudo)).encode("ascii"))
    sha_proventos = sha_no_manifesto or hashlib.sha256(REGISTRADO).hexdigest()
    (tmp_path / "manifesto.toml").write_text(
        f'[dados]\nproventos = "{nome_proventos}"\nportal_eventos = "eventos_portal_b3.csv"\n'
        f'[dados.sha256]\n"{nome_proventos}" = "{sha_proventos}"\n'
        f'"eventos_portal_b3.csv" = "{hashlib.sha256(eventos).hexdigest()}"\n',
        encoding="utf-8",
    )
    argumentos = ["--recoleta", str(pasta), "--listas", str(listas), "--destino", str(destino)]
    return [*argumentos, "--manifesto", str(tmp_path / "manifesto.toml")], pasta, destino


@pytest.mark.rf("RF28")
def test_comando_grava_os_dois_arquivos_quando_o_sha_e_o_do_manifesto(tmp_path, capsys):
    nova = 'BBBB4,DIVIDENDO,15/09/2026,"7,77"\n'
    argumentos, pasta, destino = _cenario(tmp_path, _recoleta(1, 0, 4, 3, 2, extras=[nova]))
    assert reconstroi.main(argumentos) == 0
    assert (destino / "proventos_b3.csv").read_bytes() == REGISTRADO
    assert (destino / "eventos_portal_b3.csv").is_file()
    registro = (pasta / "reconstrucao.saida.txt").read_text(encoding="utf-8")
    assert "linhas que sobram (descartadas; os bytes do estudo seguem): 1" in registro
    assert "BBBB4 | 15/09/2026 | DIVIDENDO" in registro
    assert "igual ao do manifesto: sim" in registro
    impresso = capsys.readouterr().out
    for valor in ("7,77", "0,11", "0,22", "0,50", "1,00"):  # o registro vai para o git: sem valor de provento
        assert valor not in registro and valor not in impresso


@pytest.mark.rf("RF28")
def test_a2_comando_grava_com_o_nome_que_o_manifesto_da(tmp_path):
    # Crítica do pacote 16, A2 (decisão do autor de 14/11/2026, alternativa C): o manifesto da -v2 nomeia o arquivo
    # reconstruído na ordem das listas, com a data da coleta no nome; o reconstrutor lê o nome de `[dados] proventos`.
    argumentos, _, destino = _cenario(tmp_path, _recoleta(4, 3, 2, 1, 0), nome_proventos="proventos_b3-2026-11-14.csv")
    assert reconstroi.main(argumentos) == 0
    assert (destino / "proventos_b3-2026-11-14.csv").read_bytes() == REGISTRADO
    assert not (destino / "proventos_b3.csv").exists()


@pytest.mark.rf("RF28")
def test_comando_nao_grava_nada_se_faltar_linha_ou_se_o_sha_nao_for_o_do_manifesto(tmp_path):
    falta, _, destino = _cenario(tmp_path / "falta", _recoleta(0, 1, 2, 3))
    assert reconstroi.main(falta) == 1
    assert not destino.exists()
    outro_sha, pasta, destino = _cenario(tmp_path / "sha", _recoleta(0, 1, 2, 3, 4), sha_no_manifesto="0" * 64)
    assert reconstroi.main(outro_sha) == 1
    assert not destino.exists()
    assert "igual ao do manifesto: NÃO" in (pasta / "reconstrucao.saida.txt").read_text(encoding="utf-8")


@pytest.mark.rf("RF28")
def test_comando_nao_troca_arquivo_de_dados_com_outros_bytes_sem_ordem(tmp_path):
    argumentos, _, destino = _cenario(tmp_path, _recoleta(0, 1, 2, 3, 4))
    destino.mkdir()
    (destino / "proventos_b3.csv").write_bytes(b"outro\n")
    assert reconstroi.main(argumentos) == 1
    assert (destino / "proventos_b3.csv").read_bytes() == b"outro\n"
    assert reconstroi.main([*argumentos, "--sobrescrever"]) == 0
    assert (destino / "proventos_b3.csv").read_bytes() == REGISTRADO


@pytest.mark.rf("RF28")
def test_listas_versionadas_tem_1216_e_23_entradas_e_o_sha_vem_do_manifesto():
    # Crítica do pacote 16, A2 (alternativa C): o manifesto da -v2 nomeia a coleta de 14/11 reconstruída na ordem das
    # listas, com os bytes da -v1; os SHA-256 que ele dá são os da tag `manifesto-v3` para os arquivos de 10/10 e 07/11.
    assert len(reconstroi.ler_lista(COLETA / "linhas-proventos.sha256")) == 1216
    assert len(reconstroi.ler_lista(COLETA / "linhas-eventos.sha256")) == 23
    valores = manifesto.carregar()
    assert valores["dados"]["proventos"] == "proventos_b3-2026-11-14.csv"
    assert valores["dados"]["portal_eventos"] == "eventos_portal_b3-2026-11-14.csv"
    for campo, _, _ in reconstroi.ARQUIVOS.values():
        no_manifesto = valores["dados"][campo]
        assert reconstroi.sha_do_manifesto(manifesto.CAMINHO, no_manifesto) == valores["dados"]["sha256"][no_manifesto]
    feito = subprocess.run(
        ["git", "-C", str(manifesto.RAIZ), "show", "manifesto-v3:manifesto.toml"], capture_output=True, check=False
    )
    if feito.returncode != 0:
        pytest.skip("sem a tag manifesto-v3 neste clone")
    v3 = tomllib.loads(feito.stdout.decode("utf-8"))["dados"]["sha256"]
    for nome, (campo, _, _) in reconstroi.ARQUIVOS.items():
        assert valores["dados"]["sha256"][valores["dados"][campo]] == v3[nome]  # mesmos bytes da -v1


@pytest.mark.ouro
@pytest.mark.rf("RF28")
def test_listas_versionadas_sao_as_dos_arquivos_de_dados():
    valores = manifesto.carregar()
    for nome, (campo, lista, _) in reconstroi.ARQUIVOS.items():
        for arquivo in (nome, valores["dados"][campo]):  # o da -v1 e o que o manifesto atual nomeia (A2)
            caminho = manifesto.RAIZ / "dados" / arquivo
            if not caminho.is_file():
                pytest.skip(f"sem dados/{arquivo}")
            assert reconstroi.lista_de(caminho.read_bytes()) == reconstroi.ler_lista(COLETA / lista)


@pytest.mark.rf("RF28", "RNF3")
def test_coleta_so_grava_em_pasta_ignorada_pelo_git(tmp_path):
    lib = _carrega("valida_proventos_b3_lib")
    assert lib.ignorada_pelo_git(tmp_path)  # fora do repositório
    assert lib.ignorada_pelo_git(manifesto.RAIZ / "dados" / "recoleta-2026-11-15")
    assert not lib.ignorada_pelo_git(COLETA / "saida")
    assert not lib.ignorada_pelo_git(manifesto.RAIZ)
    with pytest.raises(SystemExit):
        lib.pasta_de_saida("ensaio", ["--saida", str(COLETA / "saida")])
    assert not (COLETA / "saida").exists()


@pytest.mark.rf("RF28")
def test_achatamento_segue_a_ordem_do_json_bruto_e_das_colunas(tmp_path):
    proventos, eventos = _carrega("coleta_proventos_b3"), _carrega("achata_p6")
    for ticker in proventos.ACOES:
        registros = [{"typeStock": "ON", "valueCash": "9,99", "remarks": None, "label": ticker}]
        chaves = [{"tradingName_enviado": "X", "estado": "atual", "paginas": [{"results": registros}, {"results": []}]}]
        bruto = {"ticker": ticker, "codeCVM": "1", "chaves": chaves}
        (tmp_path / f"{ticker}.json").write_text(json.dumps(bruto), encoding="utf-8")
    proventos.achatar(str(tmp_path))
    linhas = (tmp_path / "proventos_b3.csv").read_bytes().split(b"\n")
    assert linhas[0].decode() == ",".join(proventos.CAMPOS)
    assert linhas[1] == b'ABEV3,X,atual,1,ON,,"9,99",,,,,,,ABEV3,'
    assert len(linhas) == 1 + len(proventos.ACOES) + 1 and linhas[-1] == b""

    (tmp_path / "portal").mkdir()
    for emissora in eventos.EMISSORAS:
        bloco = [{"stockDividends": [{"label": "DESDOBRAMENTO", "factor": "400", "isinCode": emissora}]}]
        (tmp_path / "portal" / f"{emissora}.json").write_text(json.dumps(bloco), encoding="utf-8")
    eventos.achatar(str(tmp_path))
    linhas = (tmp_path / "eventos_portal_b3.csv").read_bytes().split(b"\n")
    assert linhas[0].decode() == ",".join(eventos.CAMPOS)
    assert linhas[1] == b"ABEV,ABEV,DESDOBRAMENTO,400,,,,"
    assert len(linhas) == 1 + len(eventos.EMISSORAS) + 1
