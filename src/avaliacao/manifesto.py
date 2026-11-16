"""Carregador único do manifesto: o código lê os valores daqui e nunca os repete."""

import hashlib
import tomllib
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
CAMINHO = RAIZ / "manifesto.toml"


def carregar(caminho: Path = CAMINHO) -> dict:
    """Valores do manifesto, lidos do arquivo a cada chamada (nenhuma cópia em memória para alterar)."""
    return tomllib.loads(caminho.read_text("utf-8"))


def pasta_dados(manifesto: dict, raiz: Path = RAIZ) -> Path:
    return raiz / manifesto["dados"]["pasta"]


def arquivos_cotahist(manifesto: dict, raiz: Path = RAIZ) -> list[Path]:
    """Um ZIP por ano, de `ano_inicio` a `ano_fim`, em ordem de ano."""
    modelo = manifesto["dados"]["cotahist"]
    periodos = manifesto["periodos"]
    anos = range(periodos["ano_inicio"], periodos["ano_fim"] + 1)
    return [pasta_dados(manifesto, raiz) / modelo.format(ano=ano) for ano in anos]


def sha256(caminho: Path) -> str:
    resumo = hashlib.sha256()
    with caminho.open("rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1 << 20), b""):
            resumo.update(bloco)
    return resumo.hexdigest()


def conferir_dados(manifesto: dict, raiz: Path = RAIZ, aceitar: tuple[str, ...] = ()) -> list[str]:
    """RF28: para a execução se algum arquivo listado no manifesto falta em `dados/` ou tem outro SHA-256.

    Os nomes de `aceitar` (os dois arquivos da coleta do portal; G4, pacote 18) não param por SHA-256 diferente: voltam
    na lista devolvida, e quem chama os confere pela tabela de fatores (`fatores.conferir_coleta`). Arquivo ausente
    para sempre. Sem `aceitar`, a conferência é a de antes: todo SHA-256 tem de ser o do manifesto.
    """
    pasta = pasta_dados(manifesto, raiz)
    diferentes = []
    for nome, esperado in manifesto["dados"]["sha256"].items():
        caminho = pasta / nome
        if not caminho.is_file():
            raise FileNotFoundError(f"{caminho} não encontrado; os dados ficam fora do git (ver README)")
        obtido = sha256(caminho)
        if obtido != esperado:
            if nome not in aceitar:
                raise ValueError(f"SHA-256 de {nome} difere do manifesto: {obtido}")
            diferentes.append(nome)
    return diferentes
