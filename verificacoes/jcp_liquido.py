"""Verificação de 10/11/2026 (JCP): rótulos com o JCP multiplicado por 0,85 (líquido) e previsões fixas da congelada;
quantos rótulos mudam e quanto d muda. O treino não é refeito.

Fica fora de `src/` e fora da *tag* da execução: não faz parte do estudo e não muda número algum (ADR-0013, §6e: o JCP
fica bruto). Só lê `src/` (sem gravar bytecode), `dados/` e a pasta da execução congelada; grava em
`saidas/verificacoes/jcp/`, que o git ignora.

Uso, na raiz do repositório: python -B verificacoes/jcp_liquido.py [pasta da execução congelada]
"""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
SAIDA = REPO / "saidas" / "verificacoes" / "jcp"
CONGELADA = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "saidas" / "fase3-20261110T024939-dc5611b"

import pandas as pd  # noqa: E402

from avaliacao import eventos, execucao, manifesto, medida  # noqa: E402
from avaliacao.__main__ import _previsoes_lidas  # noqa: E402


def ler_proventos_liquido(caminho, ativo, regras=None):
    """Cópia de `eventos.ler_proventos` com uma mudança: JRS CAP PROPRIO multiplicado por 0,85."""
    bruto = pd.read_csv(caminho, dtype=str, keep_default_na=False)
    linhas = bruto[(bruto["ticker"] == ativo) & (bruto["typeStock"] == eventos.classe(ativo))]
    pendente = pd.Series(False, index=linhas.index)
    if regras is not None:
        repetida = linhas.duplicated(eventos.CHAVE_GRUPO, keep=False)
        chaves = eventos._chaves(linhas)
        unicos = chaves.isin(regras["repetidos_unicos"])
        somam = chaves.isin(regras["repetidos_somam"])
        sobra = repetida & unicos & linhas.duplicated(eventos.CHAVE_GRUPO, keep="first")
        pendente = repetida & ~unicos & ~somam
        linhas, pendente = linhas[~sobra], pendente[~sobra]
    valor = linhas["valueCash"].str.replace(",", ".").astype(float) / linhas["quotedPerShares"].astype(int)
    valor = valor.where(linhas["corporateAction"] != "JRS CAP PROPRIO", valor * 0.85)
    listados = set(regras["tipos_listados"]) if regras is not None else set()
    proventos = pd.DataFrame(
        {
            "data_com": eventos._data(linhas["lastDatePriorEx"]),
            "valor": valor,
            "listado": linhas["corporateAction"].isin(listados),
            "repetido_pendente": pendente,
        }
    )
    return proventos.groupby("data_com", as_index=False).agg(
        valor=("valor", "sum"), listado=("listado", "any"), repetido_pendente=("repetido_pendente", "any")
    )


SAIDA.mkdir(parents=True, exist_ok=True)
valores = manifesto.carregar()
estado = execucao.colunas_estado(valores)[0]
congelado = _previsoes_lidas(CONGELADA / "previsoes-teste.csv")

# controle: com a função original, os rótulos têm de bater 100% com a congelada
print("montando os dois painéis", flush=True)
paineis = {}
paineis["bruto"] = execucao.montar_painel(valores, ativos=valores["ativos"]["codigos"])
execucao.ler_proventos = ler_proventos_liquido
paineis["liquido"] = execucao.montar_painel(valores, ativos=valores["ativos"]["codigos"])

chave = congelado[congelado["modelo"] == "logistica"][["data", "ativo", "rotulo"]].drop_duplicates()
res = []
novos = {}
for nome, painel in paineis.items():
    p = painel[["data", "ativo", "rotulo"]].copy()
    p["data"] = p["data"].dt.strftime("%Y-%m-%d")
    m = chave.merge(p, on=["data", "ativo"], suffixes=("_congelada", "_novo"), how="left")
    dif = m[m["rotulo_congelada"] != m["rotulo_novo"]]
    res.append(
        {
            "variante": nome,
            "ativo_dias": len(m),
            "rotulos_diferentes": len(dif),
            "por_ativo": dif.groupby("ativo").size().to_dict(),
            "sem_rotulo_novo": int(m["rotulo_novo"].isna().sum()),
        }
    )
    novos[nome] = p
    print(res[-1], flush=True)
pd.DataFrame(res).to_csv(SAIDA / "rotulos.csv", index=False)

linhas = []
for modelo in valores["grade"]:
    parte = congelado[congelado["modelo"] == modelo]
    a = medida.medida_do_modelo(parte, estado)
    q = parte.drop(columns="rotulo").merge(novos["liquido"], on=["data", "ativo"], how="left")
    q["rotulo"] = q["rotulo"].astype(int)
    b = medida.medida_do_modelo(q, estado)
    linhas.append(
        {
            "modelo": modelo,
            "d_bruto": a["d"],
            "d_liquido": b["d"],
            "dif_pp": 100 * (b["d"] - a["d"]),
            "ab_alta_dif_pp": 100 * (b["ab_alta"] - a["ab_alta"]),
            "ab_baixa_dif_pp": 100 * (b["ab_baixa"] - a["ab_baixa"]),
        }
    )
    print(linhas[-1], flush=True)
pd.DataFrame(linhas).to_csv(SAIDA / "d-jcp.csv", index=False)
