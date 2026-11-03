"""Regressão sobre os arquivos reais: o painel bruto é lido uma vez por sessão, pelo leitor do produto.

Sem `dados/`, os testes daqui são pulados com o motivo; com `dados/` presente, hash divergente para a sessão.
"""

import hashlib
import importlib.util
from pathlib import Path

import pytest

from avaliacao import manifesto
from avaliacao.dados import ler_zips

PASTA = Path(__file__).parent
SHA256_ORIGINAL = {"conta_regime_e_alvo.py": "fecfdffba0a224bb20e93c31511e10f5f07343b2d983da6c580ed79e283f2f69"}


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
