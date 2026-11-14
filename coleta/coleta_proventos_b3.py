"""Coleta dos proventos em dinheiro das seis ações no portal de empresas listadas da B3.

É o coletor da coleta de 10/10/2026 (`proventos_b3.csv` do manifesto), trazido do repositório do texto em 11/11/2026
(ADR-0013, §6e). Somente leitura; sem login. As chamadas, a ordem das ações, as chaves e as colunas são as mesmas, com
as três armadilhas já tratadas: `tradingName` normalizado como o JavaScript do portal; `pageSize` até 120; ABEV3 só a
partir de 2014 na chave AMBEVSA (a chave antiga, AMBEV, é coletada à parte e marcada, não fundida).

Saída, na pasta de `--saida` (ignorada pelo git; padrão `dados/recoleta-AAAA-MM-DD/`): um JSON bruto por ação (a
resposta literal, página a página), `proventos_b3.csv`, `MANIFEST.sha256` e `coleta_log_chamadas.tsv`. Nada é
deduplicado nem interpretado aqui. O portal pode devolver linhas empatadas em outra ordem: o arquivo com os bytes do
manifesto sai de `reconstroi.py`, que repõe a ordem registrada.

Uso:
    python coleta/coleta_proventos_b3.py --saida dados/recoleta-AAAA-MM-DD     (consulta o portal)
    python coleta/coleta_proventos_b3.py --saida PASTA --achatar               (sem rede: refaz o CSV dos JSON de PASTA)
"""

import csv
import datetime
import hashlib
import json
import os
import sys

import valida_proventos_b3_lib as lib

ACOES = {  # ação -> (texto de busca em GetInitialCompanies, issuingCompany esperada)
    "ABEV3": ("AMBEV", "ABEV"),
    "EQTL3": ("EQUATORIAL S.A.", "EQTL"),
    "ITSA4": ("ITAUSA", "ITSA"),
    "LREN3": ("LOJAS RENNER", "LREN"),
    "PETR4": ("PETROBRAS", "PETR"),
    "TOTS3": ("TOTVS S.A.", "TOTS"),
}
CHAVES_EXTRAS = {"ABEV3": ["AMBEV"]}  # série da empresa anterior: coletada e marcada, não fundida
PAGE = 120
DO_PORTAL = [
    "typeStock",
    "dateApproval",
    "valueCash",
    "ratio",
    "corporateAction",
    "lastDatePriorEx",
    "closingPricePriorExDate",
    "quotedPerShares",
    "relatedTo",
    "label",
    "remarks",
]
CAMPOS = ["ticker", "chave", "estado_chave", "codeCVM", *DO_PORTAL]
CSV = "proventos_b3.csv"


def norm_trading_name(s):
    s = s.upper().strip()
    for ch in (" ", "-", "_", "/"):
        s = s.replace(ch, "", 1)
    return s


def paginas(trading):
    out, pg, total, metas = [], 1, 1, []
    while pg <= total:
        st, _, body, js, url = lib.call(
            "GetListedCashDividends",
            {"language": "pt-br", "pageNumber": pg, "pageSize": PAGE, "tradingName": trading},
            obs=f"dividendos {trading} pg{pg}",
        )
        if st != 200 or not js or "page" not in js:
            raise RuntimeError(f"{trading} pg{pg}: HTTP {st} {body[:160]!r}")
        metas.append(js["page"])
        total = js["page"].get("totalPages") or 0
        if pg == 1 and total == 0 and not js.get("results"):
            raise RuntimeError(f"{trading}: resposta vazia na página 1 (armadilha do pageSize?)")
        out.append({"url": url, "page": js["page"], "results": js["results"]})
        pg += 1
    return out, metas


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def coletar(ticker, busca, issuing, inicio):
    """O JSON bruto de uma ação: a empresa, as chaves consultadas e as páginas de cada chave, como o portal devolveu."""
    _, _, _, js, _ = lib.call(
        "GetInitialCompanies",
        {"language": "pt-br", "pageNumber": 1, "pageSize": 20, "company": busca},
        obs=f"busca {busca}",
    )
    cands = [c for c in (js or {}).get("results", []) if c.get("issuingCompany") == issuing]
    if not cands:
        raise RuntimeError(f"{ticker}: empresa {busca}/{issuing} não encontrada")
    c = cands[0]
    _, _, _, js2, _ = lib.call("GetDetail", {"codeCVM": c["codeCVM"], "language": "pt-br"}, obs=f"detalhe {ticker}")
    trading_cru = (js2 or {}).get("tradingName") or c["tradingName"]
    extras = [(k, "chave anterior") for k in CHAVES_EXTRAS.get(ticker, [])]
    chaves = [(norm_trading_name(trading_cru), "atual"), *extras]
    bruto = {
        "ticker": ticker,
        "coleta": inicio,
        "codeCVM": c["codeCVM"],
        "issuingCompany": issuing,
        "companyName": c.get("companyName"),
        "tradingName_detalhe": trading_cru,
        "chaves": [],
    }
    for chave, estado in chaves:
        pags, metas = paginas(chave)
        total = metas[0].get("totalRecords") if metas else None
        bruto["chaves"].append({"tradingName_enviado": chave, "estado": estado, "totalRecords": total, "paginas": pags})
    return bruto


def linhas_de(bruto):
    """As linhas do CSV de uma ação, na ordem das chaves, das páginas e dos registros do JSON bruto."""
    linhas = []
    for chave in bruto["chaves"]:
        for pagina in chave["paginas"]:
            for r in pagina["results"]:
                linhas.append(
                    {
                        "ticker": bruto["ticker"],
                        "chave": chave["tradingName_enviado"],
                        "estado_chave": chave["estado"],
                        "codeCVM": bruto["codeCVM"],
                        **{k: r.get(k) for k in DO_PORTAL},
                    }
                )
    return linhas


def gravar_csv(caminho, linhas):
    with open(caminho, "w", encoding="utf-8", newline="\n") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS, lineterminator="\n")
        w.writeheader()
        for linha in linhas:
            w.writerow({k: ("" if linha.get(k) is None else linha.get(k)) for k in CAMPOS})


def achatar(saida):
    """Sem rede: refaz o CSV a partir dos JSON brutos já gravados em `saida`. Devolve o SHA-256 do CSV."""
    linhas = []
    for ticker in ACOES:
        with open(os.path.join(saida, f"{ticker}.json"), encoding="utf-8") as f:
            linhas += linhas_de(json.load(f))
    csvp = os.path.join(saida, CSV)
    gravar_csv(csvp, linhas)
    print(f"linhas no CSV: {len(linhas)}; SHA-256 {sha256(csvp)}  {csvp}")
    return sha256(csvp)


def main(argumentos=None):
    argumentos = list(sys.argv[1:] if argumentos is None else argumentos)
    so_achatar = "--achatar" in argumentos
    saida = lib.pasta_de_saida(__doc__.splitlines()[0], [a for a in argumentos if a != "--achatar"])
    if so_achatar:
        achatar(saida)
        return
    lib.LOG_FILE = os.path.join(saida, "coleta_log_chamadas.tsv")
    inicio = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    linhas, manifesto, resumo = [], [], []
    for ticker, (busca, issuing) in ACOES.items():
        bruto = coletar(ticker, busca, issuing, inicio)
        linhas += linhas_de(bruto)
        for chave in bruto["chaves"]:
            registros = sum(len(p["results"]) for p in chave["paginas"])
            resumo.append((ticker, chave["tradingName_enviado"], chave["estado"], registros, chave["totalRecords"]))
        caminho = os.path.join(saida, f"{ticker}.json")
        with open(caminho, "w", encoding="utf-8", newline="\n") as f:
            json.dump(bruto, f, ensure_ascii=False, indent=1)
        manifesto.append((os.path.basename(caminho), sha256(caminho)))
    csvp = os.path.join(saida, CSV)
    gravar_csv(csvp, linhas)
    manifesto.append((os.path.basename(csvp), sha256(csvp)))
    with open(os.path.join(saida, "MANIFEST.sha256"), "w", encoding="utf-8", newline="\n") as f:
        f.write(f"# coleta de {inicio}; portal de empresas listadas da B3; pageSize {PAGE}; sem deduplicação\n")
        for nome, h in manifesto:
            f.write(f"{h} *{nome}\n")
    print(f"coleta iniciada {inicio}; saída em {saida}")
    for ticker, chave, estado, n, tot in resumo:
        print(f"  {ticker:6s} {chave:16s} {estado:15s} registros={n:4d} totalRecords={tot}")
    print(f"linhas no CSV: {len(linhas)}; chamadas: {len(lib.LOG)}")


if __name__ == "__main__":
    main()
