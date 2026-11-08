"""Distribuicao dos saltos abertura x fechamento anterior nos sete ativos (22/10/2026), para fixar o limite X% da
conferencia automatica de saltos (D-SW10; D-74-3 do painel 74).

So leitura sobre os ZIPs anuais do COTAHIST, com o mesmo filtro da semente de 28/09 (registro 01; mercado a vista
010; BDI 02 ou 14). Precos brutos (PREABE e PREULT), sem ajuste. Nao grava arquivo: escreve na saida padrao.

Uso: python conta_saltos.py <pasta com COTAHIST_A2010.ZIP ... COTAHIST_A2025.ZIP>

Salto do dia t = abertura(t) / fechamento(t-1) - 1, na serie do proprio ativo. Para cada limite candidato, conta
quantos dias passam dele, por ativo, e lista os dias acima de 15% com a data, para conferir contra eventos conhecidos.
"""

from __future__ import annotations

import os
import sys
import zipfile

ATIVOS = ["ABEV3", "BOVA11", "EQTL3", "ITSA4", "LREN3", "PETR4", "TOTS3"]
ANOS = range(2010, 2026)
LIMITES = [0.05, 0.08, 0.10, 0.12, 0.15, 0.20, 0.30, 0.40]


def carrega(pasta: str) -> dict[str, list[tuple[str, float, float]]]:
    chave = {a.encode().ljust(12): a for a in ATIVOS}
    series: dict[str, list[tuple[str, float, float]]] = {a: [] for a in ATIVOS}
    for ano in ANOS:
        with zipfile.ZipFile(os.path.join(pasta, f"COTAHIST_A{ano}.ZIP")) as z:
            with z.open(z.namelist()[0]) as f:
                for raw in f:
                    if raw[:2] != b"01":
                        continue
                    ativo = chave.get(raw[12:24])
                    if ativo is None or raw[24:27] != b"010" or raw[10:12] not in (b"02", b"14"):
                        continue
                    abe = int(raw[56:69]) / 100.0
                    ult = int(raw[108:121]) / 100.0
                    series[ativo].append((raw[2:10].decode(), abe, ult))
    for a in ATIVOS:
        series[a].sort()
    return series


def main(pasta: str) -> None:
    series = carrega(pasta)
    print("| Ativo | dias | " + " | ".join(f">{int(l*100)}%" for l in LIMITES) + " | maior salto | menor salto |")
    print("|---|---|" + "---|" * len(LIMITES) + "---|---|")
    grandes: list[tuple[str, str, float]] = []
    for a in ATIVOS:
        s = series[a]
        saltos = []
        for i in range(1, len(s)):
            if s[i - 1][2] > 0 and s[i][1] > 0:
                r = s[i][1] / s[i - 1][2] - 1
                saltos.append((s[i][0], r))
                if abs(r) >= 0.15:
                    grandes.append((a, s[i][0], r))
        conta = [sum(abs(r) > l for _, r in saltos) for l in LIMITES]
        print(f"| {a} | {len(saltos)} | " + " | ".join(str(c) for c in conta)
              + f" | {max(r for _, r in saltos):+.1%} | {min(r for _, r in saltos):+.1%} |")
    print("\nDias com |salto| >= 15% (ativo, data AAAAMMDD, salto):")
    for a, d, r in sorted(grandes, key=lambda x: (x[0], x[1])):
        print(f"- {a} {d} {r:+.1%}")


if __name__ == "__main__":
    main(sys.argv[1])
