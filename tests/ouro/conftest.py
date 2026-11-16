"""Regressão sobre os arquivos reais: o painel bruto é lido uma vez por sessão, pelo leitor do produto.

Sem `dados/`, os testes daqui são pulados com o motivo; com `dados/` presente, hash divergente para a sessão.
"""

import hashlib
import importlib.util
from pathlib import Path

import pytest

from avaliacao import manifesto
from avaliacao.dados import ler_zips
from avaliacao.eventos import ajustar, fatores, ler_capital, ler_proventos

PASTA = Path(__file__).parent
SHA256_ORIGINAL = {
    "conta_regime_e_alvo.py": "fecfdffba0a224bb20e93c31511e10f5f07343b2d983da6c580ed79e283f2f69",
    "conta_saltos.py": "7cd1335bc47bfddb27943c44efd5172974e25cc3aaccd6851e5e6902feb363ed",
    # recorte às linhas 9-83 da saída de 28/09 (crítica do pacote 16, A3; ORIGEM.md)
    "conta_regime_e_alvo.saida.txt": "c3dfc96b0cb0e396f7e352cb0b605fe7796623b37c01ee63ebafa5438f9eff41",
}


def carregar_original(nome: str):
    """Importa a cópia fixada de `original/` depois de conferir o SHA-256 dela."""
    caminho = PASTA / "original" / f"{nome}.py"
    obtido = hashlib.sha256(caminho.read_bytes()).hexdigest()
    if obtido != SHA256_ORIGINAL[caminho.name]:
        raise RuntimeError(f"cópia fixada {caminho.name} alterada: {obtido}")
    spec = importlib.util.spec_from_file_location(f"original_{nome}", caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def ler_original(nome: str) -> str:
    """Texto de uma saída fixada em `original/`, depois de conferir o SHA-256 dela."""
    caminho = PASTA / "original" / nome
    obtido = hashlib.sha256(caminho.read_bytes()).hexdigest()
    if obtido != SHA256_ORIGINAL[nome]:
        raise RuntimeError(f"cópia fixada {nome} alterada: {obtido}")
    return caminho.read_text("utf-8")


def pytest_collection_modifyitems(items):
    for item in items:
        if PASTA in item.path.parents:
            item.add_marker(pytest.mark.ouro)


@pytest.fixture(scope="session")
def valores():
    return manifesto.carregar()


@pytest.fixture(scope="session")
def dados_conferidos(valores):
    if not manifesto.pasta_dados(valores).is_dir():
        pytest.skip("dados/ ausente: ver README, seção Dados")
    manifesto.conferir_dados(valores)
    return manifesto.pasta_dados(valores)


@pytest.fixture(scope="session")
def painel_bruto(valores, dados_conferidos):
    ativos = valores["ativos"]
    return ler_zips(
        manifesto.arquivos_cotahist(valores), ativos["codigos"], ativos["mercado"], valores["dados"]["codificacao"]
    )


@pytest.fixture(scope="session")
def original_28_09():
    return carregar_original("conta_regime_e_alvo")


@pytest.fixture(scope="session")
def lren3_bruta(painel_bruto):
    return painel_bruto[painel_bruto["ativo"] == "LREN3"].reset_index(drop=True)


@pytest.fixture(scope="session")
def lren3_tabela(valores, dados_conferidos, lren3_bruta):
    """Fatores dos 73 proventos e dos cinco eventos de capital da LREN3 (pacote 2)."""
    proventos = ler_proventos(dados_conferidos / valores["dados"]["proventos"], "LREN3", valores["eventos"])
    capital = ler_capital(manifesto.RAIZ / valores["eventos"]["capital"], "LREN3", valores["eventos"]["cisao"])
    return fatores(lren3_bruta, proventos, capital)


@pytest.fixture(scope="session")
def lren3_ajustada(lren3_bruta, lren3_tabela):
    return ajustar(lren3_bruta, lren3_tabela)
