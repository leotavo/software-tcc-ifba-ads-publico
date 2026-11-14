"""Biblioteca mínima (só a biblioteca padrão) para ler o portal de empresas listadas da B3.

Somente leitura; sem chave, token ou login. Cada chamada fica em `LOG`, e o script que a usa aponta `LOG_FILE` para a
pasta de saída; no fim do processo as chamadas são acrescentadas a esse TSV.

É a biblioteca das coletas de 10/10/2026 (proventos) e de 07/11/2026 (eventos em ações), trazida do repositório do
texto em 11/11/2026 (ADR-0013, §6e). As chamadas ao portal são as mesmas. O que mudou: `LOG_FILE` não tem mais um
caminho fixo ao lado deste arquivo, e `pasta_de_saida` recusa gravar em pasta que o git não ignora, para nenhum dado do
portal entrar no repositório (RNF3) e a árvore de trabalho continuar limpa para a execução.
"""

import argparse
import atexit
import base64
import datetime
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

BASE = "https://sistemaswebb3-listados.b3.com.br/listedCompaniesProxy/CompanyCall/"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
LOG = []  # (hora, url, status, content_type, tamanho_bytes, obs)
LOG_FILE = None  # o script que coleta aponta para a pasta de saída

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # raiz do repositório do software


def _grava_log():
    """Ao fim de cada script, acrescenta as chamadas feitas a um TSV (script, hora, url, status, tipo, bytes, obs)."""
    if not LOG or LOG_FILE is None:
        return
    novo = not os.path.exists(LOG_FILE)
    with open(LOG_FILE, "a", encoding="utf-8", newline="\n") as f:
        if novo:
            f.write("script\thora\turl\tstatus\tcontent_type\tbytes\tobs\n")
        script = os.path.basename(sys.argv[0])
        for chamada in LOG:
            f.write("\t".join([script] + [str(x).replace("\t", " ").replace("\n", " ") for x in chamada]) + "\n")


atexit.register(_grava_log)


def ignorada_pelo_git(caminho, raiz=RAIZ):
    """Diz se `caminho` pode receber a coleta: fora do repositório, ou dentro dele em pasta que o git ignora.

    Sem git (árvore exportada), só `dados/` e `saidas/` valem, que são as pastas do `.gitignore`.
    """
    caminho, raiz = os.path.abspath(caminho), os.path.abspath(raiz)
    try:
        relativo = os.path.relpath(caminho, raiz)
    except ValueError:  # outra unidade de disco
        return True
    if relativo == os.pardir or relativo.startswith(os.pardir + os.sep):
        return True
    if relativo == os.curdir:
        return False
    try:
        feito = subprocess.run(["git", "-C", raiz, "check-ignore", "-q", caminho], capture_output=True, check=False)
        codigo = feito.returncode
    except OSError:
        codigo = 128
    if codigo in (0, 1):
        return codigo == 0
    return relativo.replace(os.sep, "/").split("/")[0] in ("dados", "saidas")


def pasta_de_saida(descricao, argumentos=None):
    """Lê `--saida` da linha de comando, confere que o git a ignora, cria a pasta e a devolve.

    Padrão: `dados/recoleta-AAAA-MM-DD/`, com a data de hoje. Os três scripts de coleta usam a mesma pasta.
    """
    padrao = os.path.join(RAIZ, "dados", "recoleta-" + datetime.date.today().isoformat())
    leitor = argparse.ArgumentParser(description=descricao)
    leitor.add_argument("--saida", default=padrao, help="pasta da coleta, ignorada pelo git (padrão: %(default)s)")
    saida = os.path.abspath(leitor.parse_args(argumentos).saida)
    if not ignorada_pelo_git(saida):
        leitor.error(f"{saida} não é ignorada pelo git; a coleta só grava em dados/ ou fora do repositório")
    os.makedirs(saida, exist_ok=True)
    return saida


def b64(obj):
    return base64.b64encode(json.dumps(obj, separators=(",", ":")).encode("utf-8")).decode("ascii")


def get(url, accept="application/json, text/plain, */*", timeout=40, obs=""):
    """Retorna (status, content_type, corpo_bytes). Nunca levanta; registra no LOG."""
    hora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cabecalhos = {"User-Agent": UA, "Accept": accept, "Accept-Language": "pt-BR,pt;q=0.9"}
    req = urllib.request.Request(url, headers=cabecalhos)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            st, ct = r.status, r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        body = e.read() if hasattr(e, "read") else b""
        st, ct = e.code, e.headers.get("Content-Type", "") if e.headers else ""
    except Exception as e:  # rede bloqueada, timeout etc.
        body = repr(e).encode("utf-8")
        st, ct = -1, "ERRO"
    LOG.append((hora, url, st, ct, len(body), obs))
    return st, ct, body


def call(endpoint, payload, obs=""):
    url = BASE + endpoint + "/" + b64(payload)
    st, ct, body = get(url, obs=obs or (endpoint + " " + json.dumps(payload, ensure_ascii=False)))
    js = None
    try:
        js = json.loads(body.decode("utf-8"))
    except Exception:
        pass
    return st, ct, body, js, url
