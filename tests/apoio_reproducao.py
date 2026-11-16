"""Apoio aos testes de reprodução (RNF1; pacote 13 e a crítica dele, A3 e A7): relatório sem tempos, somas de uma
pasta e a etapa B da Fase 3 rodada em outro processo, com `PYTHONHASHSEED` escolhido."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
ETAPA_B = """
import json, sys
from pathlib import Path
import avaliacao.__main__ as comando
origem, saida, registro, ajustes = sys.argv[1:5]
comando.REGISTRO = Path(registro)
valores = comando.manifesto.carregar()
for secao, campos in json.loads(ajustes).items():
    valores[secao].update(campos)
comando.etapa_b_fase_2(Path(origem), Path(saida), valores, "reproducao", "reproducao", fase=3)
"""


def sem_tempos(texto: str) -> str:
    """O relatório sem o que muda de uma execução para outra: horários, durações, segundos e memória."""
    texto = re.sub(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}", "<hora>", texto)
    texto = re.sub(r"duração: [^\n]*", "duração: <d>", texto)
    return re.sub(r"\d+\.\d+ (s|MiB)\b", r"<n> \1", texto)


def somas(pasta: Path) -> dict[str, str]:
    """`SHA256SUMS` de uma pasta como {arquivo: SHA-256}."""
    linhas = (pasta / "SHA256SUMS").read_text("utf-8").splitlines()
    return {nome: soma for soma, nome in (linha.split("  ", 1) for linha in linhas)}


# G5 (pacote 16): antes de qualquer import do pacote, `sklearn` fica impossível de importar no processo novo.
SEM_SKLEARN = "import sys\nsys.modules['sklearn'] = None\n"


def etapa_b_em_outro_processo(
    origem: Path, saida: Path, registro: Path, ajustes: dict, hash_seed: int, sem_sklearn: bool = False
) -> None:
    """`etapa_b_fase_2(..., fase=3)` num processo Python novo, com `PYTHONHASHSEED` = `hash_seed` e os campos do
    manifesto trocados por `ajustes` ({seção: {campo: valor}}); a linha de registro vai para `registro`. Com
    `sem_sklearn`, o processo não consegue importar o scikit-learn (G5, pacote 16)."""
    ambiente = {
        **os.environ,
        "PYTHONHASHSEED": str(hash_seed),
        "PYTHONPATH": str(SRC),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONIOENCODING": "utf-8",
    }
    codigo = (SEM_SKLEARN if sem_sklearn else "") + ETAPA_B
    argumentos = [sys.executable, "-B", "-c", codigo, str(origem), str(saida), str(registro), json.dumps(ajustes)]
    feito = subprocess.run(argumentos, env=ambiente, capture_output=True, text=True, encoding="utf-8", check=False)
    assert feito.returncode == 0, feito.stderr[-2000:]
