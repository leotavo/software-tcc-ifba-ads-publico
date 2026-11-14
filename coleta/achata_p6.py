"""Achata os `stockDividends` das seis respostas do portal (`portal/*.json`) em `eventos_portal_b3.csv`.

É o achatador da coleta de 07/11/2026 (pacote 6a), trazido do repositório do texto em 11/11/2026 (ADR-0013, §6e). Não
usa a rede: lê `portal/<EMISSORA>.json` da pasta de `--saida` (a mesma de `coleta_p6.py`) e grava o CSV nela. Sem
filtro: o filtro por ISIN do ativo e por rótulo em lista fechada é do produto.

Uso: python coleta/achata_p6.py --saida dados/recoleta-AAAA-MM-DD
"""

import csv
import hashlib
import json
import os

import valida_proventos_b3_lib as lib

EMISSORAS = {"ABEV": "ABEV3", "EQTL": "EQTL3", "ITSA": "ITSA4", "LREN": "LREN3", "PETR": "PETR4", "TOTS": "TOTS3"}
CAMPOS = ["emissora", "isinCode", "label", "factor", "lastDatePrior", "approvedOn", "assetIssued", "remarks"]
CSV = "eventos_portal_b3.csv"


def achatar(saida):
    """Refaz o CSV a partir dos JSON de `saida/portal`. Devolve o SHA-256 do CSV."""
    caminho, linhas = os.path.join(saida, CSV), 0
    with open(caminho, "w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.DictWriter(arquivo, CAMPOS, lineterminator="\n")
        escritor.writeheader()
        for emissora in EMISSORAS:
            with open(os.path.join(saida, "portal", f"{emissora}.json"), encoding="utf-8") as f:
                bloco = json.load(f)[0]
            for evento in bloco.get("stockDividends") or []:
                escritor.writerow({"emissora": emissora, **{c: evento.get(c, "") for c in CAMPOS[1:]}})
                linhas += 1
    with open(caminho, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    print(f"linhas no CSV: {linhas}; SHA-256 {sha}  {caminho}")
    return sha


def main(argumentos=None):
    achatar(lib.pasta_de_saida(__doc__.splitlines()[0], argumentos))


if __name__ == "__main__":
    main()
