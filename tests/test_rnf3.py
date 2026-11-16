"""RNF3 sobre os arquivos versionados (crítica do pacote 15, A1): nenhum CSV, TSV ou CSV comprimido do repositório tem
coluna de preço, de valor de provento ou o rótulo.

"Nenhum arquivo versionado tem coluna de preço | teste sobre os arquivos da *tag*" (plano, §1). A *tag* aponta para um
*commit*, e a árvore dele leva tudo o que `git ls-files` lista; por isso o teste lê a árvore inteira, e também
`congelada/` antes do *commit* (o que `--congelar` grava). Nos CSV e TSV, lê só o cabeçalho (a primeira linha que não
começa com `#`). O histórico anterior a 10/11/2026 tem os CSV do ouro com preço (ADR-0013, §6e).

Pacote 16 (G3, decisão do autor de 13/11/2026): o teste lê também `.txt` e `.md`, em cada cabeçalho de tabela markdown
(linha que começa com `|` seguida da linha de traços), com a mesma regra aplicada a cada palavra da célula ("maior
salto" cai por "salto"; "folha mínima" passa, porque o prefixo vale só no começo da célula). O texto corrido fora de
tabela não é lido. `referencia` (retorno do BOVA11 entre o dia "com" e o "ex") passa a ser proibida; `fator` (a tabela
de fatores da V3, pacote 18) é permitida. A *tag* `execucao-congelada-v1` segue com a coluna `referencia` e com
`tests/ouro/conta_saltos.saida.txt`.
"""

import gzip
import re
import subprocess
import unicodedata

import pytest

from avaliacao import manifesto

PREFIXOS_PROIBIDOS = ("fechamento", "abertura", "maxima", "minima", "preco", "volume")
PROIBIDAS = {"provento", "salto", "residuo", "rotulo", "referencia"}
SEPARADOR_MARKDOWN = re.compile(r"\s*\|?(\s*:?-+:?\s*\|)+\s*:?-*:?\s*")


def proibidas(cabecalho: str, separador: str) -> list[str]:
    """As colunas de um cabeçalho que não podem ser versionadas."""
    colunas = [c.strip() for c in cabecalho.split(separador)]
    return [c for c in colunas if c in PROIBIDAS or c.startswith(PREFIXOS_PROIBIDOS)]


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


DATA_COM_VARIACAO = re.compile(
    r"(?<!\d)(?:\d{8}|\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})(?![\dT])[\s(:]*[+\-\u2212]\d+(?:[.,]\d+)?\s?%"
)


def linhas_datadas(texto: str) -> list[str]:
    """As linhas de um `.txt` ou `.md` com uma data seguida de porcentagem com sinal (variação datada de preço; crítica
    do pacote 16, A3): a primeira ocorrência de cada linha, com o número da linha."""
    return [
        f"linha {numero}: {achado[0]}"
        for numero, linha in enumerate(texto.splitlines(), start=1)
        if (achado := DATA_COM_VARIACAO.search(linha))
    ]


def proibidas_no_texto(texto: str) -> list[str]:
    """As células de cabeçalho de tabela markdown de um `.txt` ou `.md` que não podem ser versionadas (G3).

    Cada célula vai a minúsculas e sem acento; é proibida se começa com um prefixo de preço ou se alguma das suas
    palavras (separadas por espaço) é uma coluna proibida."""
    linhas = texto.splitlines()
    achados = []
    for cabecalho, seguinte in zip(linhas, linhas[1:], strict=False):
        if not cabecalho.lstrip().startswith("|") or not SEPARADOR_MARKDOWN.fullmatch(seguinte):
            continue
        for celula in cabecalho.strip().strip("|").split("|"):
            normal = _sem_acento(celula.strip().lower())
            if normal.startswith(PREFIXOS_PROIBIDOS) or set(normal.split()) & PROIBIDAS:
                achados.append(celula.strip())
    return achados


def _cabecalho(linhas) -> str:
    return next((linha for linha in linhas if not linha.startswith("#")), "")


def _versionados() -> list[str]:
    feito = subprocess.run(
        ["git", "-C", str(manifesto.RAIZ), "ls-files"], capture_output=True, text=True, encoding="utf-8", check=False
    )
    if feito.returncode != 0:
        pytest.skip("fora de um repositório git")
    arquivos = set(feito.stdout.splitlines())
    congelada = manifesto.RAIZ / "congelada"
    if congelada.is_dir():
        arquivos |= {p.relative_to(manifesto.RAIZ).as_posix() for p in congelada.rglob("*") if p.is_file()}
    return sorted(arquivos)


def achados_da_arvore(nomes, raiz=manifesto.RAIZ) -> dict[str, list[str]]:
    """Por arquivo, o que não pode ser versionado: colunas proibidas nos CSV e TSV; nos `.txt` e `.md`, células
    proibidas de cabeçalho de tabela e linhas datadas (crítica do pacote 16, A3)."""
    achados = {}
    for nome in nomes:
        caminho = raiz / nome
        if not caminho.exists():  # apagado na árvore e ainda no índice; a execução exige árvore limpa
            continue
        if nome.endswith(".csv.gz"):
            with gzip.open(caminho, "rt", encoding="utf-8") as arquivo:
                cabecalho, separador = _cabecalho(arquivo), ","
        elif nome.endswith((".csv", ".tsv")):
            with caminho.open(encoding="utf-8") as arquivo:
                cabecalho, separador = _cabecalho(arquivo), "\t" if nome.endswith(".tsv") else ","
        elif nome.endswith((".txt", ".md")):
            texto = caminho.read_text("utf-8")
            if ruins := proibidas_no_texto(texto) + linhas_datadas(texto):
                achados[nome] = ruins
            continue
        else:
            continue
        if ruins := proibidas(cabecalho.rstrip("\n"), separador):
            achados[nome] = ruins
    return achados


@pytest.mark.rf("RNF3")
def test_nenhum_arquivo_versionado_tem_coluna_de_preco_provento_ou_rotulo():
    assert achados_da_arvore(_versionados()) == {}


@pytest.mark.rf("RNF3")
def test_a3_o_ramo_de_texto_da_arvore_pega_tabela_e_linha_datada(tmp_path):
    # Crítica do pacote 16, A3 (decisão do autor de 14/11/2026, alternativa X do painel 94): o teste da árvore lê os
    # `.txt` e `.md` com as duas regras; sem este teste, tirar o ramo de texto passava (mutante T03).
    (tmp_path / "a.md").write_text("| Ativo | maior salto |\n|---|---|\n| ABEV3 | +8.8% |\n", "utf-8")
    (tmp_path / "b.txt").write_text("  EQTL3: 3967; eventos ['20191128 (-80%)']\n", "utf-8")
    (tmp_path / "c.txt").write_text("coleta de 14/11/2026 (V4); alta mínima de +2% em 5 pregões\n", "utf-8")
    (tmp_path / "d.csv").write_text("ativo,data_com,tipo,fator\nLREN3,2015-09-23,jcp,0.997\n", "utf-8")
    achados = achados_da_arvore(["a.md", "b.txt", "c.txt", "d.csv", "apagado.txt"], tmp_path)
    assert achados == {"a.md": ["maior salto"], "b.txt": ["linha 1: 20191128 (-80%"]}


@pytest.mark.rf("RNF3")
def test_a3_regra_estreita_de_linha_datada():
    # Data (AAAAMMDD, AAAA-MM-DD ou DD/MM/AAAA) seguida de porcentagem com sinal: variação datada de preço.
    assert linhas_datadas("- EQTL3 20100825 -37.0%\n") == ["linha 1: 20100825 -37.0%"]
    assert linhas_datadas("x\n['20181030 (+8.5%)', '20190502 (-11.3%)']\n") == ["linha 2: 20181030 (+8.5%"]
    assert linhas_datadas("em 2018-10-30: +8,5%\n") == ["linha 1: 2018-10-30: +8,5%"]
    assert linhas_datadas("30/10/2018 (−11,3 %)\n") == ["linha 1: 30/10/2018 (−11,3 %"]
    for passa in (
        "coleta de 14/11/2026 (V4)",
        "+2% em 5 pregões",
        "EQTL3 19/03/2012 0,15333333333 DIVIDENDO",
        "2015-01-02,2015-01-09,0.4948",
        "| 2026-11-10 | 12 |",
        "20261110T030952-dc5611b",
    ):
        assert linhas_datadas(passa) == [], passa


@pytest.mark.rf("RNF3")
def test_a_regra_pega_preco_provento_rotulo_e_deixa_fim_rotulo_e_valor():
    cabecalho = "ativo,data,fechamento_com,abertura,provento,salto,residuo,rotulo,fim_rotulo,valor,escore,estado_200"
    assert proibidas(cabecalho, ",") == ["fechamento_com", "abertura", "provento", "salto", "residuo", "rotulo"]
    assert proibidas("inicio\tfim\tcommit\tsaida", "\t") == []
    assert proibidas("ativo,data_com,data_ex,passo,referencia,situacao", ",") == ["referencia"]  # G3 (pacote 16)
    assert proibidas("ativo,data_com,tipo,fator", ",") == []  # V3: a tabela de fatores do pacote 18 pode ir
    assert proibidas("t9,referencia_pp,contem_referencia", ",") == []


@pytest.mark.rf("RNF3")
def test_g3_regra_le_os_cabecalhos_de_tabela_dos_txt_e_md():
    saltos = (
        "| Ativo | dias | >5% | maior salto | menor salto |\n"
        "|---|---|---|---|---|\n"
        "| ABEV3 | 3008 | 20 | +8.8% | -10.3% |\n"
    )
    assert proibidas_no_texto(saltos) == ["maior salto", "menor salto"]  # o `conta_saltos.saida.txt` da -v1
    assert proibidas_no_texto("| Fechamento médio | n |\n| :-- | --: |\n") == ["Fechamento médio"]
    assert proibidas_no_texto("| Rótulo do dia | n |\n|---|---|\n") == ["Rótulo do dia"]
    assert proibidas_no_texto("| folha mínima | semente | J00 (s) |\n|---|---|---|\n") == []
    assert proibidas_no_texto("| Fatia | Saída | Situação |\n|---|---|---|\n") == []
    assert proibidas_no_texto("o maior salto foi de 80%\n| a | b |\nsem traços\n") == []  # fora de tabela: não lê
