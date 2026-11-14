"""Verificação de 10/11/2026 (sementes): retreina árvore e RF nas 22 janelas com sementes 0 a 9 (sem somar o índice da
janela), mantém logística e GB da congelada, e refaz medida, 12 intervalos, 11 retiradas e desfechos com as funções do
produto.

Fica fora de `src/` e fora da *tag* da execução: não faz parte do estudo e não muda número algum (ADR-0013, §6e). Só lê
`src/` (sem gravar bytecode), `dados/` e a pasta da execução congelada; grava em `saidas/verificacoes/sementes/`, que o
git ignora. Leva cerca de 40 minutos.

Uso, na raiz do repositório: python -B verificacoes/sementes_0a9.py [pasta da execução congelada]
"""

import ast
import json
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
SAIDA = REPO / "saidas" / "verificacoes" / "sementes"
CONGELADA = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "saidas" / "fase3-20261110T024939-dc5611b"

import pandas as pd  # noqa: E402

from avaliacao import desfecho, execucao, intervalo, manifesto, medida  # noqa: E402
from avaliacao.__main__ import _previsoes_lidas  # noqa: E402
from avaliacao.particao import janelas_de_teste  # noqa: E402


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def sementes_0_a_9(modelo, man, indice):
    """No lugar de `execucao.sementes_do_corte`: as sementes do manifesto, sem somar o índice da janela."""
    return [None] if modelo not in man["sementes"]["aplica_a"] else list(man["sementes"]["modelos"])


SAIDA.mkdir(parents=True, exist_ok=True)
valores = manifesto.carregar()
estado = execucao.colunas_estado(valores)[0]
resumo = json.loads((CONGELADA / "etapa-a.json").read_text("utf-8"))
escolhas = {m: ast.literal_eval(v) for m, v in resumo["escolhas"].items()}
log("escolhas", escolhas)
congelado = _previsoes_lidas(CONGELADA / "previsoes-teste.csv")
refs = execucao.referencias_do_ajuste(valores)
log("montando painel")
painel = execucao.montar_painel(valores, ativos=valores["ativos"]["codigos"])
p = valores["periodos"]
cortes = janelas_de_teste(p["teste_inicio"], p["ano_fim"], p["janela_meses"])

# 1. Conferência do arranjo: J21 com a regra do produto (semente + 21) reproduz a congelada?
conf = []
for modelo in ("arvore", "random_forest"):
    novo, _ = execucao.prever_corte_modelo(
        painel, cortes[21], "J21", modelo, escolhas[modelo], valores, refs, indice_janela=21
    )
    velho = congelado[(congelado["modelo"] == modelo) & (congelado["janela"] == "J21")]
    chave = ["data", "ativo", "semente"]
    m = novo.merge(velho, on=chave, suffixes=("_n", "_v"))
    conf.append(
        {
            "modelo": modelo,
            "linhas_novo": len(novo),
            "linhas_congelada": len(velho),
            "casadas": len(m),
            "sementes": sorted(set(novo["semente"].astype(int))),
            "max_dif_escore": float((m["escore_n"] - m["escore_v"]).abs().max()),
            "previsoes_diferentes": int((m["previsao_n"] != m["previsao_v"]).sum()),
        }
    )
    log("conferencia", conf[-1])
pd.DataFrame(conf).to_csv(SAIDA / "conferencia-j21.csv", index=False)

# 2. Sementes 0 a 9 em toda janela.
execucao.sementes_do_corte = sementes_0_a_9
partes = []
for modelo in ("arvore", "random_forest"):
    t0 = time.perf_counter()
    prev, _ = execucao.previsoes_de_teste_do_modelo(painel, modelo, escolhas[modelo], valores, refs)
    prev["semente_manifesto"] = prev["semente"]
    partes.append(prev)
    log(modelo, "treinado em", round(time.perf_counter() - t0, 1), "s;", len(prev), "linhas")
novo = pd.concat(partes, ignore_index=True)
novo.to_csv(SAIDA / "previsoes-arvore-rf-sementes-0a9.csv", index=False, lineterminator="\n")

ordem = list(valores["grade"])
teste = pd.concat(
    [congelado[congelado["modelo"].isin(["logistica", "hist_gradient_boosting"])], novo], ignore_index=True
)
teste["modelo"] = pd.Categorical(teste["modelo"], categories=ordem)
teste = teste.sort_values(["modelo"], kind="stable").reset_index(drop=True)
teste["modelo"] = teste["modelo"].astype(str)

linhas = []
for modelo in ordem:
    a = medida.medida_do_modelo(congelado[congelado["modelo"] == modelo], estado)
    b = medida.medida_do_modelo(teste[teste["modelo"] == modelo], estado)
    linhas.append(
        {"modelo": modelo, **{f"{k}_congelada": v for k, v in a.items()}, **{f"{k}_0a9": v for k, v in b.items()}}
    )
pd.DataFrame(linhas).to_csv(SAIDA / "medida-comparada.csv", index=False)
log("medida gravada")

# 3. Intervalos, retiradas e desfechos com a máquina do produto.
contagens = medida.contagens_por_semente(teste, estado)
t0 = time.perf_counter()
tab, rep = intervalo.intervalos(contagens, valores)
log("intervalos em", round(time.perf_counter() - t0, 1), "s")
tab.to_csv(SAIDA / "intervalos-0a9.csv", index=False)
rep.to_csv(SAIDA / "replicas-0a9.csv", index=False)
t0 = time.perf_counter()
ret = intervalo.retiradas(contagens, valores)
log("retiradas em", round(time.perf_counter() - t0, 1), "s")
ret = desfecho.retiradas_com_categoria(ret, tab, valores)
ret.to_csv(SAIDA / "retiradas-0a9.csv", index=False)
cats, ign = desfecho.categorias_por_modelo(ret)
sem_classe = dict.fromkeys(ordem, "")
des = desfecho.desfechos(tab, sem_classe, valores, cats, ign)
des.to_csv(SAIDA / "desfechos-0a9.csv", index=False)
print(des.to_string(index=False))
log("fim")
