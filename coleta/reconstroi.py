"""Remonta, de uma recoleta, os dois arquivos do portal com os bytes registrados no manifesto.

O portal pode devolver linhas empatadas em outra ordem e pode acrescentar linhas com o tempo. `linhas-proventos.sha256`
e `linhas-eventos.sha256` guardam o SHA-256 de cada linha dos arquivos registrados (`proventos_b3.csv`, coleta de
10/10/2026; `eventos_portal_b3.csv`, coleta de 07/11/2026), na ordem deles. Com a lista, a recoleta é posta na ordem
registrada sem que nenhum dado do portal fique no repositório.

Formato da lista: uma entrada por linha física do arquivo registrado, na ordem, com o cabeçalho na primeira; cada
entrada é o SHA-256, em hexadecimal, dos bytes da linha com a quebra de linha (`\\n`) do fim; não há entrada vazia nem
comentário. A lista é um multiconjunto: uma linha que se repete no arquivo aparece o mesmo número de vezes na lista, e
cada entrada consome uma ocorrência da recoleta. Nada é normalizado (nem `\\r\\n`, nem fim de arquivo sem quebra de
linha): o alvo são os bytes.

Regra (ADR-0013, §6e, decisão do autor de 16/11/2026, sob o item (c) de 13/11, que supersede o item (b) de 11/11):
linha da recoleta que não está na lista sobra e é listada no registro, mas não entra nos bytes gravados (a reprodução
usa os bytes do estudo); se faltar uma linha da lista, a reconstrução para e nada é gravado, e a coleta passa pela
tabela de fatores (`python -m avaliacao --coletar`). Sobras e faltas saem com a chave (ativo ou emissora, último dia
"com" e tipo) e o SHA-256 da linha, sem valor; de uma linha que falta só se conhecem a posição e o SHA-256. Os arquivos
só vão para `dados/` se o SHA-256 final de cada um for o lido de `manifesto.toml`.

Uso:
    python coleta/reconstroi.py --recoleta dados/recoleta-AAAA-MM-DD
    python coleta/reconstroi.py --recoleta PASTA --registro coleta/registros/recoleta-AAAA-MM-DD.txt
    python coleta/reconstroi.py --gerar-lista ARQUIVO > coleta/linhas-<nome>.sha256
"""

import argparse
import collections
import csv
import datetime
import hashlib
import io
import os
import re
import subprocess
import sys
import tomllib

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
# Arquivo da recoleta (o nome que os coletores gravam) -> (campo de `[dados]` com o nome no manifesto, lista das linhas,
# colunas da chave). O nome de destino e o SHA-256 vêm do manifesto (crítica do pacote 16, A2, alternativa C): na -v2,
# `proventos_b3-2026-11-14.csv` e `eventos_portal_b3-2026-11-14.csv`, com os bytes das listas.
ARQUIVOS = {
    "proventos_b3.csv": ("proventos", "linhas-proventos.sha256", ("ticker", "lastDatePriorEx", "corporateAction")),
    "eventos_portal_b3.csv": ("portal_eventos", "linhas-eventos.sha256", ("emissora", "lastDatePrior", "label")),
}
SHA = re.compile(r"[0-9a-f]{64}")

Sobra = collections.namedtuple("Sobra", "linha chave sha")  # linha: número da linha na recoleta, a partir de 1
Falta = collections.namedtuple("Falta", "entrada sha")  # entrada: posição na lista, a partir de 1
Resultado = collections.namedtuple("Resultado", "conteudo sobras faltas linhas_recoleta")


def sha256(dados):
    return hashlib.sha256(dados).hexdigest()


def linhas_fisicas(dados):
    """Os bytes partidos em linhas, cada uma com o seu `\\n`; um resto sem `\\n` no fim é a última linha, como está."""
    partes = dados.split(b"\n")
    resto = partes.pop()
    linhas = [parte + b"\n" for parte in partes]
    return linhas + [resto] if resto else linhas


def lista_de(dados):
    """A lista registrada de um arquivo: o SHA-256 de cada linha física, na ordem, cabeçalho incluído."""
    return [sha256(linha) for linha in linhas_fisicas(dados)]


def ler_lista(caminho):
    """Lê uma lista de linhas; para em entrada vazia ou que não seja um SHA-256."""
    with open(caminho, encoding="ascii") as f:
        entradas = f.read().split("\n")
    if entradas and entradas[-1] == "":
        entradas.pop()  # a quebra de linha da última entrada
    for numero, entrada in enumerate(entradas, start=1):
        if not SHA.fullmatch(entrada):
            raise ValueError(f"{caminho}, entrada {numero}: não é um SHA-256 em hexadecimal ({entrada[:20]!r})")
    if not entradas:
        raise ValueError(f"{caminho}: lista vazia")
    return entradas


def _chave(linha, cabecalho, colunas):
    """Chave de uma linha (sem valor), ou o motivo de não haver chave."""
    try:
        campos = next(csv.reader(io.StringIO(linha.decode("utf-8"))), [])
    except UnicodeDecodeError, csv.Error:
        return "(linha ilegível)"
    if len(campos) != len(cabecalho) or not set(colunas) <= set(cabecalho):
        return "(linha fora do formato do cabeçalho)"
    return " | ".join(campos[cabecalho.index(coluna)] for coluna in colunas)


def reconstruir(recoleta, lista, colunas):
    """Põe as linhas de `recoleta` (bytes) na ordem de `lista`, consumindo uma ocorrência por entrada.

    Devolve o conteúdo remontado (`None` se faltar linha), as sobras e as faltas.
    """
    linhas = linhas_fisicas(recoleta)
    try:
        cabecalho = next(csv.reader(io.StringIO(linhas[0].decode("utf-8"))), []) if linhas else []
    except UnicodeDecodeError, csv.Error:
        cabecalho = []
    disponiveis = collections.defaultdict(collections.deque)  # SHA-256 da linha -> posições na recoleta, em ordem
    for posicao, linha in enumerate(linhas):
        disponiveis[sha256(linha)].append(posicao)
    partes, faltas = [], []
    for entrada, sha in enumerate(lista, start=1):
        if disponiveis[sha]:
            partes.append(linhas[disponiveis[sha].popleft()])
        else:
            faltas.append(Falta(entrada, sha))
    restantes = sorted(posicao for fila in disponiveis.values() for posicao in fila)
    sobras = [Sobra(p + 1, _chave(linhas[p], cabecalho, colunas), sha256(linhas[p])) for p in restantes]
    return Resultado(None if faltas else b"".join(partes), sobras, faltas, len(linhas))


def nome_no_manifesto(caminho, campo):
    """O nome do arquivo em `[dados] <campo>` do manifesto em `caminho` (A2 da crítica do pacote 16)."""
    with open(caminho, "rb") as f:
        dados = tomllib.load(f)["dados"]
    if campo not in dados:
        sys.exit(f"{caminho}: sem [dados] {campo}")
    return dados[campo]


def sha_do_manifesto(caminho, nome):
    """SHA-256 de `nome` em `[dados.sha256]` do manifesto em `caminho`; para se o nome não estiver lá."""
    with open(caminho, "rb") as f:
        registrados = tomllib.load(f)["dados"]["sha256"]
    if nome not in registrados:
        sys.exit(f"{caminho}: sem {nome} em [dados.sha256]")
    return registrados[nome]


def _commit():
    """O commit em uso e se `coleta/` tem mudança fora de commit, para o registro."""

    def git(*args):
        feito = subprocess.run(["git", "-C", RAIZ, *args], capture_output=True, text=True, check=False)
        return feito.stdout.strip() if feito.returncode == 0 else None

    try:
        commit, mudancas = git("rev-parse", "HEAD"), git("status", "--porcelain", "--", "coleta")
    except OSError:
        return "sem git"
    if commit is None:
        return "sem git"
    return commit + (" (coleta/ com mudança fora de commit)" if mudancas else "")


def conferir(nome, recoleta, lista, esperado, colunas):
    """Reconstrói um arquivo e devolve (conteúdo ou `None`, linhas do registro). Não grava nada."""
    feito = reconstruir(recoleta, lista, colunas)
    texto = [
        f"{nome}",
        f"  SHA-256 da recoleta, como veio: {sha256(recoleta)}",
        f"  linhas na recoleta: {feito.linhas_recoleta} | entradas na lista: {len(lista)} "
        f"(distintas: {len(set(lista))})",
        f"  linhas que sobram (descartadas; os bytes do estudo seguem): {len(feito.sobras)}",
    ]
    texto += [f"    sobra, linha {s.linha} da recoleta: {s.chave} | SHA-256 da linha {s.sha}" for s in feito.sobras]
    texto.append(f"  linhas que faltam: {len(feito.faltas)}")
    texto += [f"    falta, entrada {f.entrada} da lista: SHA-256 da linha {f.sha}" for f in feito.faltas]
    texto.append(f"  SHA-256 do manifesto:  {esperado}")
    if feito.conteudo is None:
        texto.append("  SHA-256 reconstruído:  não há (falta linha; a reconstrução parou)")
        return None, texto
    obtido = sha256(feito.conteudo)
    texto.append(f"  SHA-256 reconstruído:  {obtido}")
    texto.append(f"  igual ao do manifesto: {'sim' if obtido == esperado else 'NÃO'}")
    return (feito.conteudo if obtido == esperado else None), texto


def _gravar(destino, nome, conteudo, sobrescrever):
    """Grava um arquivo já conferido em `destino`; devolve (está lá com os bytes do manifesto, linha do registro)."""
    caminho = os.path.join(destino, nome)
    if os.path.exists(caminho):
        with open(caminho, "rb") as f:
            atual = f.read()
        if atual == conteudo:
            return True, f"  {nome}: {caminho} já tinha os bytes do manifesto; nada gravado"
        if not sobrescrever:
            return False, f"  {nome}: {caminho} existe com outros bytes; NÃO gravado (use --sobrescrever)"
    os.makedirs(destino, exist_ok=True)
    with open(caminho, "wb") as f:
        f.write(conteudo)
    return True, f"  {nome}: gravado em {caminho}"


def main(argumentos=None):
    leitor = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    leitor.add_argument("--recoleta", help="pasta com os dois CSV recoletados (a --saida dos scripts de coleta)")
    leitor.add_argument("--destino", default=os.path.join(RAIZ, "dados"), help="onde gravar (padrão: dados/)")
    leitor.add_argument("--manifesto", default=os.path.join(RAIZ, "manifesto.toml"))
    leitor.add_argument("--listas", default=AQUI, help="pasta das listas linhas-*.sha256")
    leitor.add_argument("--registro", help="arquivo do registro (padrão: reconstrucao.saida.txt na pasta da recoleta)")
    leitor.add_argument("--sobrescrever", action="store_true", help="troca um arquivo de dados/ que tenha outros bytes")
    leitor.add_argument("--gerar-lista", metavar="ARQUIVO", help="imprime a lista das linhas de ARQUIVO e sai")
    opcoes = leitor.parse_args(argumentos)
    if opcoes.gerar_lista:
        with open(opcoes.gerar_lista, "rb") as f:
            lista = lista_de(f.read())
        sys.stdout.buffer.write("".join(sha + "\n" for sha in lista).encode("ascii"))  # `\n` também no Windows
        return 0
    if not opcoes.recoleta:
        leitor.error("falta --recoleta PASTA")

    agora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    texto = [f"reconstrução de {agora}", f"commit do software: {_commit()}", f"recoleta lida de: {opcoes.recoleta}"]
    prontos = {}
    for nome, (campo, lista, colunas) in ARQUIVOS.items():
        with open(os.path.join(opcoes.recoleta, nome), "rb") as f:
            recoleta = f.read()
        destino = nome_no_manifesto(opcoes.manifesto, campo)
        esperado = sha_do_manifesto(opcoes.manifesto, destino)
        registrada = ler_lista(os.path.join(opcoes.listas, lista))
        prontos[destino], parte = conferir(f"{nome} -> {destino}", recoleta, registrada, esperado, colunas)
        texto += parte
    confere = all(conteudo is not None for conteudo in prontos.values())
    if confere:
        texto.append("resultado: os dois arquivos saem com o SHA-256 do manifesto")
        gravados = [_gravar(opcoes.destino, nome, conteudo, opcoes.sobrescrever) for nome, conteudo in prontos.items()]
        texto += [linha for _, linha in gravados]
        confere = all(no_lugar for no_lugar, _ in gravados)
    else:
        texto.append(
            "resultado: NÃO reconstruído (falta linha); nada foi gravado aqui. A coleta passa pela tabela de fatores "
            "(python -m avaliacao --coletar; ADR-0013, §6e, 16/11/2026)"
        )
    registro = opcoes.registro or os.path.join(opcoes.recoleta, "reconstrucao.saida.txt")
    os.makedirs(os.path.dirname(os.path.abspath(registro)), exist_ok=True)
    with open(registro, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(texto) + "\n")
    print("\n".join(texto))
    print(f"registro (sem dado) em {registro}")
    return 0 if confere else 1


if __name__ == "__main__":
    sys.exit(main())
