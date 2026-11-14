"""Coleta dos eventos em ações (`stockDividends`) das seis emissoras no portal de empresas listadas da B3.

É o coletor da coleta de 07/11/2026 (`eventos_portal_b3.csv` do manifesto, pacote 6a), trazido do repositório do texto
em 11/11/2026 (ADR-0013, §6e). Somente leitura; sem login. Uma chamada a `GetListedSupplementCompany` por emissora, na
mesma ordem.

Saída, na pasta de `--saida` (ignorada pelo git; padrão `dados/recoleta-AAAA-MM-DD/`): a resposta literal de cada
emissora em `portal/<EMISSORA>.json` e o registro das chamadas em `coleta_p6.log.tsv`. O resumo impresso traz só
contagens. O CSV sai de `achata_p6.py`, rodado em seguida com a mesma `--saida`.

Uso: python coleta/coleta_p6.py --saida dados/recoleta-AAAA-MM-DD
"""

import datetime
import os
import sys
import time

import valida_proventos_b3_lib as lib

EMISSORAS = {"LREN": "LREN3", "ABEV": "ABEV3", "EQTL": "EQTL3", "ITSA": "ITSA4", "PETR": "PETR4", "TOTS": "TOTS3"}


def main(argumentos=None):
    saida = lib.pasta_de_saida(__doc__.splitlines()[0], argumentos)
    lib.LOG_FILE = os.path.join(saida, "coleta_p6.log.tsv")
    portal = os.path.join(saida, "portal")
    os.makedirs(portal, exist_ok=True)
    print("coleta", datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "| saída em", saida)
    inicio_total = time.perf_counter()
    falhas = []
    for emissora, ticker in EMISSORAS.items():
        t0 = time.perf_counter()
        st, _, body, js, _ = lib.call("GetListedSupplementCompany", {"issuingCompany": emissora, "language": "pt-br"})
        dt = time.perf_counter() - t0
        with open(os.path.join(portal, f"{emissora}.json"), "wb") as f:
            f.write(body)
        if st != 200 or not isinstance(js, list) or not js:
            print(f"{ticker}: HTTP {st}, {len(body)} bytes, {dt:.2f} s, sem lista")
            falhas.append(ticker)
            continue
        eventos = js[0].get("stockDividends") or []
        print(f"{ticker}: HTTP {st}, {len(body)} bytes, {dt:.2f} s, stockDividends {len(eventos)}")
    print(f"total {time.perf_counter() - inicio_total:.2f} s")
    if falhas:
        sys.exit(f"coleta incompleta, sem resposta para: {', '.join(falhas)}; rode de novo antes de achatar")


if __name__ == "__main__":
    main()
