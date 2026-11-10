"""RNF3 sobre os arquivos versionados (crítica do pacote 15, A1): nenhum CSV, TSV ou CSV comprimido do repositório tem
coluna de preço, de valor de provento ou o rótulo.

"Nenhum arquivo versionado tem coluna de preço | teste sobre os arquivos da *tag*" (plano, §1). A *tag* aponta para um
*commit*, e a árvore dele leva tudo o que `git ls-files` lista; por isso o teste lê a árvore inteira, e também
`congelada/` antes do *commit* (o que `--congelar` grava). Lê só o cabeçalho (a primeira linha que não começa com `#`).
Fica de fora o texto livre (`.txt`, `.md`): as saídas do ouro em texto trazem contagens e máximos por ativo, como as
tabelas do artigo. O histórico anterior a 10/11/2026 tem os CSV do ouro com preço (ADR-0013, §6e).
"""

import gzip
import subprocess

import pytest

from avaliacao import manifesto

PREFIXOS_PROIBIDOS = ("fechamento", "abertura", "maxima", "minima", "preco", "volume")
PROIBIDAS = {"provento", "salto", "residuo", "rotulo"}


def proibidas(cabecalho: str, separador: str) -> list[str]:
    """As colunas de um cabeçalho que não podem ser versionadas."""
    colunas = [c.strip() for c in cabecalho.split(separador)]
    return [c for c in colunas if c in PROIBIDAS or c.startswith(PREFIXOS_PROIBIDOS)]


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


@pytest.mark.rf("RNF3")
def test_nenhum_arquivo_versionado_tem_coluna_de_preco_provento_ou_rotulo():
    achados = {}
    for nome in _versionados():
        caminho = manifesto.RAIZ / nome
        if nome.endswith(".csv.gz"):
            with gzip.open(caminho, "rt", encoding="utf-8") as arquivo:
                cabecalho, separador = _cabecalho(arquivo), ","
        elif nome.endswith((".csv", ".tsv")):
            with caminho.open(encoding="utf-8") as arquivo:
                cabecalho, separador = _cabecalho(arquivo), "\t" if nome.endswith(".tsv") else ","
        else:
            continue
        if ruins := proibidas(cabecalho.rstrip("\n"), separador):
            achados[nome] = ruins
    assert achados == {}


@pytest.mark.rf("RNF3")
def test_a_regra_pega_preco_provento_rotulo_e_deixa_fim_rotulo_e_valor():
    cabecalho = "ativo,data,fechamento_com,abertura,provento,salto,residuo,rotulo,fim_rotulo,valor,escore,estado_200"
    assert proibidas(cabecalho, ",") == ["fechamento_com", "abertura", "provento", "salto", "residuo", "rotulo"]
    assert proibidas("inicio\tfim\tcommit\tsaida", "\t") == []
