"""Verificação de 10/11/2026 (GB): GB e logística (como controle) nas 22 janelas com o painel do produto, sem
perturbação e com cinco perturbações relativas de 1e-14 nos atributos; quantas previsões mudam e quanto d varia.

Fica fora de `src/` e fora da *tag* da execução: não faz parte do estudo e não muda número algum (ADR-0013, §6e). Só lê
`src/` (sem gravar bytecode), `dados/` e a pasta da execução congelada; grava em `saidas/verificacoes/gb/`, que o git
ignora.

Uso, na raiz do repositório: python -B verificacoes/gb_perturbacao.py [pasta da execução congelada]
"""

import ast
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
SAIDA = REPO / "saidas" / "verificacoes" / "gb"
CONGELADA = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "saidas" / "fase3-20261110T024939-dc5611b"

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from avaliacao import execucao, manifesto, medida  # noqa: E402
from avaliacao.__main__ import _previsoes_lidas  # noqa: E402
from avaliacao.atributos import arredondar, calcular, colunas  # noqa: E402

SAIDA.mkdir(parents=True, exist_ok=True)
valores = manifesto.carregar()
estado = execucao.colunas_estado(valores)[0]
resumo = json.loads((CONGELADA / "etapa-a.json").read_text("utf-8"))
escolhas = {m: ast.literal_eval(v) for m, v in resumo["escolhas"].items()}
congelado = _previsoes_lidas(CONGELADA / "previsoes-teste.csv")
refs = execucao.referencias_do_ajuste(valores)
print("montando painel", flush=True)
painel = execucao.montar_painel(valores, ativos=valores["ativos"]["codigos"])
atr = colunas(valores["atributos"])
# Pacote 16 (crítica, A1): o painel já sai arredondado; a perturbação entra nos atributos crus e o arredondamento vem
# depois, como no produto (`execucao.estabilidade_da_escolha`).
crus = calcular(painel[["ativo", "data", "abertura", "fechamento"]], valores["atributos"])[atr]
linhas = []
for modelo in ("hist_gradient_boosting", "logistica"):
    base = congelado[congelado["modelo"] == modelo].reset_index(drop=True)
    for k in range(6):
        p = painel.copy()
        if k:
            rng = np.random.default_rng(1000 + k)
            perturbado = crus.copy()
            for c in atr:
                perturbado[c] = crus[c] * (1 + 1e-14 * rng.uniform(-1, 1, len(p)))
            p[atr] = arredondar(perturbado, valores["atributos"]["algarismos_significativos"])
        prev, _ = execucao.previsoes_de_teste_do_modelo(p, modelo, escolhas[modelo], valores, refs)
        m = prev.merge(base, on=["data", "ativo", "janela"], suffixes=("", "_c"))
        med = medida.medida_do_modelo(prev, estado)
        linhas.append(
            {
                "modelo": modelo,
                "perturbacao": k,
                "linhas": len(prev),
                "casadas": len(m),
                "previsoes_diferentes": int((m["previsao"] != m["previsao_c"]).sum()),
                "max_dif_escore": float((m["escore"] - m["escore_c"]).abs().max()),
                "ab_alta": med["ab_alta"],
                "ab_baixa": med["ab_baixa"],
                "d_pp": 100 * med["d"],
            }
        )
        print(linhas[-1], flush=True)
pd.DataFrame(linhas).to_csv(SAIDA / "gb-perturbacao.csv", index=False)
