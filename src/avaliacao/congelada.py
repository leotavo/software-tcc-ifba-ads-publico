"""Execução congelada (pacote 15): a comparação das duas execuções e o conteúdo da *tag* com as previsões sem rótulo.

A congelada é `python -m avaliacao --fase 3`, sem `--medida` (`__main__.py`): etapa A e etapa B no mesmo processo, cada
uma com a sua linha em `execucoes.tsv`, a etapa B na subpasta `medida/`. Este módulo não treina nem mede:

- `conferir_arquivos` confere uma pasta contra os próprios `SHA256SUMS`: cada arquivo listado existe e tem o SHA-256
  listado, e não há arquivo fora das listas (crítica do pacote 15, A2).
- `comparar` confere que duas execuções congeladas, em pastas diferentes, gravaram os mesmos arquivos, byte a byte,
  salvo o relatório da etapa B, que tem de ser igual com as linhas voláteis mascaradas (horários, duração, tempos de
  execução, pico de memória, máquina e o nome da pasta; G16, decisão do autor de 13/11/2026, pacote 16), e, em
  `etapa-a.json`, os campos de horário e máquina (plano §2: "a congelada completa se repete uma vez [...] com
  comparação de *hash*").
- `conteudo_da_tag` grava a pasta versionada que vai para a *tag*: as três previsões sem a coluna do rótulo,
  comprimidas sem data e sem nome no cabeçalho do gzip (G4, decisão do autor de 08/11/2026: os termos da B3 não
  autorizam publicar dados nem séries derivadas; a *tag* leva previsões, escore e tipo do dia), os arquivos das listas
  fechadas da etapa A e da etapa B, com o relatório sem valores de provento (crítica do pacote 15, A4 e A7), e os
  `SHA256SUMS` registrados das duas etapas. Grava numa pasta temporária e só no fim a renomeia (A9).

Lê os `SHA256SUMS` das pastas e as linhas de `execucoes.tsv` que o comando passa; importa só `saidas`.
"""

import gzip
import hashlib
import json
import re
import shutil
from pathlib import Path

import pandas as pd

from avaliacao.saidas import sha256_dos_arquivos

# Nome da tag anotada da execução congelada, com versão (crítica do pacote 15, A9; ADR-0013, §6e): um conserto depois
# da tag roda outra congelada e cria a versão seguinte sobre uma pasta `congelada/` refeita. Fica no código, e não no
# manifesto, porque o manifesto está congelado pela tag dele. A -v1 (10/11/2026) fica na tag dela; o pacote 16
# (14/11/2026, decisões de 13/11) passa à -v2.
TAG_CONGELADA = "execucao-congelada-v2"
RELATORIO = "medida/relatorio-execucao.md"
# O que muda no relatório de uma execução para outra, com o que entra no lugar (G16, pacote 16). Os formatos são os de
# `saidas.py` e `__main__.py`: horário ISO com fuso, `str(timedelta)` sem fração, segundos e MiB com uma casa, a linha
# da máquina e o nome da pasta de saída, que leva o segundo do início. O resto do relatório é comparado como está.
VOLATEIS_RELATORIO = (
    (r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}", "<horário>"),
    (r"duração: (?:\d+ days?, )?\d+:\d{2}:\d{2}", "duração: <duração>"),
    (r"(?m)^- Máquina: .*$", "- Máquina: <máquina>"),
    (r"\b(fase[123](?:-medida)?)-\d{8}T\d{6}-", r"\1-<início>-"),
    (r"\b\d+\.\d s; pico de memória rastreado \d+\.\d MiB", "<s> s; pico de memória rastreado <MiB> MiB"),
    (r"Execução: \d+\.\d s\b", "Execução: <s> s"),
)
ETAPA_A_JSON = "etapa-a.json"
VOLATEIS_ETAPA_A = ("inicio", "fim", "maquina")  # mudam de uma execução para outra; o resto de etapa-a.json, não
PREVISOES = ("previsoes-teste.csv", "previsoes-validacao.csv", "previsoes-linha-de-base.csv")
COLUNA_FORA = "rotulo"
# Lista fechada das colunas que podem ir para a tag (RNF3: nenhuma coluna de preço; G4: sem rótulo). Coluna nova nas
# previsões para a exportação até alguém decidir se ela pode ir. `estado_100` e `estado_250` vão (reconferir o RF25),
# e o escore da linha de base é a taxa de "sobe" do treino por ativo e janela (reconferir o RF39): decisão do autor de
# 10/11/2026, crítica do pacote 15, A7.
COLUNAS_DA_TAG = (
    "data",
    "fim_rotulo",
    "eventos_sha256",
    "proventos_sha256",
    "ativo",
    "janela",
    "modelo",
    "parametro",
    "valor",
    "semente",
    "semente_manifesto",
    "estado_200",
    "estado_100",
    "estado_250",
    "escore",
    "previsao",
)
# Arquivos da etapa A que vão para a tag, além das previsões: escolha, contagens e AB das validações (resultados do
# modelo, sem preço). Ficam de fora `saltos-marcados.csv` (saltos de preço) e `proventos-listados.csv` (valores de
# proventos do portal da B3).
DA_ETAPA_A = (ETAPA_A_JSON, "selecao.csv", "contagem-por-ativo.csv", "ab-validacao-por-semente.csv")


def arquivos_da_etapa_b(blocos_sensibilidade: int) -> tuple[str, ...]:
    """Lista fechada do que a etapa B da Fase 3 grava e vai para a tag (crítica do pacote 15, A7), sem o
    `SHA256SUMS`. O relatório vai: não traz valores de provento (A4). Arquivo novo da etapa B para a exportação."""
    return (
        "tabela-medida.csv",
        "tabela-medida.tex",
        "tabela-por-ativo.csv",
        "tabela-por-ativo.tex",
        "nota-precisao-recall.csv",
        "ab-por-janela.csv",
        "verificacoes.csv",
        "intervalos.csv",
        "replicas.csv",
        "retiradas.csv",
        "desfechos.csv",
        "t9.csv",
        f"intervalos-blocos-{blocos_sensibilidade}.csv",
        "diferencas-linha-de-base.csv",  # pacote 19 (V5): `diferenca.ARQUIVO`; este módulo importa só `saidas`
        "relatorio-execucao.md",
    )


def somas_da_execucao(pasta: Path) -> dict[str, str]:
    """{arquivo: SHA-256} das duas etapas de uma execução congelada: o `SHA256SUMS` da pasta (etapa A) e o de `medida/`
    (etapa B), com o prefixo `medida/`. Para se faltar um dos dois."""
    somas = {}
    for prefixo, arquivo in (("", pasta / "SHA256SUMS"), ("medida/", pasta / "medida" / "SHA256SUMS")):
        if not arquivo.is_file():
            raise RuntimeError(f"{arquivo}: SHA256SUMS ausente; a pasta não é de uma execução congelada completa")
        for linha in arquivo.read_text("utf-8").splitlines():
            soma, nome = linha.split("  ", 1)
            somas[prefixo + nome] = soma
    return somas


def _sha256(conteudo: bytes) -> str:
    return hashlib.sha256(conteudo).hexdigest()


def conferir_arquivos(pasta: Path) -> dict[str, str]:
    """Para se um arquivo listado nos dois `SHA256SUMS` faltar ou tiver outro SHA-256, ou se houver arquivo na pasta
    fora das listas (crítica do pacote 15, A2). Devolve as somas."""
    somas = somas_da_execucao(pasta)
    for nome, soma in somas.items():
        arquivo = pasta / nome
        if not arquivo.is_file() or _sha256(arquivo.read_bytes()) != soma:
            raise RuntimeError(f"{pasta.name}: {nome} ausente ou diferente do SHA256SUMS")
    conhecidos = set(somas) | {"SHA256SUMS", "medida/SHA256SUMS"}
    fora = sorted(p.relative_to(pasta).as_posix() for p in pasta.rglob("*") if p.is_file())
    fora = [nome for nome in fora if nome not in conhecidos]
    if fora:
        raise RuntimeError(f"{pasta.name}: arquivos fora dos SHA256SUMS: {fora}")
    return somas


def _etapa_a_sem_volateis(pasta: Path) -> dict:
    dados = json.loads((pasta / ETAPA_A_JSON).read_text("utf-8"))
    return {k: v for k, v in dados.items() if k not in VOLATEIS_ETAPA_A}


def relatorio_sem_volateis(texto: str) -> str:
    """O relatório com cada trecho de `VOLATEIS_RELATORIO` trocado pela marca (G16, pacote 16)."""
    for padrao, marca in VOLATEIS_RELATORIO:
        texto = re.sub(padrao, marca, texto)
    return texto


def _relatorio_sem_volateis(pasta: Path) -> str:
    return relatorio_sem_volateis((pasta / RELATORIO).read_text("utf-8"))


def comparar(a: Path, b: Path) -> pd.DataFrame:
    """Compara duas execuções congeladas arquivo a arquivo pelos `SHA256SUMS`; uma linha por arquivo.

    `aceito` é "sim" quando o arquivo é igual, byte a byte; quando é o relatório da etapa B e fica igual com as linhas
    voláteis mascaradas (`relatorio_sem_volateis`, G16); ou quando é `etapa-a.json` e fica igual sem os campos de
    `VOLATEIS_ETAPA_A`. Arquivo que só existe numa das duas não é aceito.
    Para se as duas pastas forem a mesma (A2). Confia nas listas: o comando confere antes os arquivos de cada pasta.
    """
    if Path(a).resolve() == Path(b).resolve():
        raise RuntimeError(f"{Path(a).name}: a repetição tem de ser outra execução, em outra pasta")
    somas_a, somas_b = somas_da_execucao(a), somas_da_execucao(b)
    linhas = []
    for nome in sorted(set(somas_a) | set(somas_b)):
        sa, sb = somas_a.get(nome, ""), somas_b.get(nome, "")
        igual = sa == sb and sa != ""
        aceito, nota = igual, ""
        if not sa or not sb:
            nota = f"só em {'a' if sa else 'b'}"
        elif not igual and nome == RELATORIO:
            aceito = _relatorio_sem_volateis(a) == _relatorio_sem_volateis(b)
            nota = "igual sem as linhas voláteis" if aceito else "difere fora das linhas voláteis"
        elif not igual and nome == ETAPA_A_JSON:
            aceito = _etapa_a_sem_volateis(a) == _etapa_a_sem_volateis(b)
            nota = f"igual sem {', '.join(VOLATEIS_ETAPA_A)}" if aceito else "difere fora dos campos de horário"
        linhas.append(
            {
                "arquivo": nome,
                "sha256_a": sa,
                "sha256_b": sb,
                "igual": "sim" if igual else "nao",
                "aceito": "sim" if aceito else "nao",
                "nota": nota,
            }
        )
    return pd.DataFrame(linhas)


def conferir_comparacao(tabela: pd.DataFrame) -> None:
    """Para se algum arquivo diferir fora do que pode diferir."""
    recusados = tabela[tabela["aceito"] != "sim"]
    if len(recusados):
        detalhe = "; ".join(f"{a} ({n or 'difere'})" for a, n in recusados[["arquivo", "nota"]].itertuples(index=False))
        raise RuntimeError(f"as duas execuções congeladas diferem além do relatório: {detalhe}")


def sem_coluna(conteudo: bytes, coluna: str = COLUNA_FORA) -> bytes:
    """O CSV sem `coluna`, linha a linha, com os outros campos byte a byte como estavam (sem reler números).

    Para se o arquivo tiver aspas (campo com vírgula), linha com outro número de campos, fim de linha que não seja LF,
    se `coluna` não existir ou se sobrar coluna fora de `COLUNAS_DA_TAG`.
    """
    texto = conteudo.decode("utf-8")
    if '"' in texto or "\r" in texto:
        raise ValueError("CSV com aspas ou CR: a retirada da coluna linha a linha não vale")
    if not texto.endswith("\n"):
        raise ValueError("CSV sem LF no fim")
    linhas = texto[:-1].split("\n")
    campos = linhas[0].split(",")
    if coluna not in campos:
        raise ValueError(f"coluna {coluna!r} ausente do CSV")
    indice = campos.index(coluna)
    sobra = [c for i, c in enumerate(campos) if i != indice and c not in COLUNAS_DA_TAG]
    if sobra:
        raise ValueError(f"colunas fora da lista da tag (COLUNAS_DA_TAG): {sobra}")
    saida = []
    for numero, linha in enumerate(linhas, start=1):
        partes = linha.split(",")
        if len(partes) != len(campos):
            raise ValueError(f"linha {numero}: {len(partes)} campos; o cabeçalho tem {len(campos)}")
        del partes[indice]
        saida.append(",".join(partes))
    return ("\n".join(saida) + "\n").encode("utf-8")


def comprimido(conteudo: bytes) -> bytes:
    """gzip sem data e sem nome no cabeçalho: o mesmo conteúdo dá os mesmos bytes com a mesma zlib (este Python usa a
    zlib-ng; outra zlib pode dar outros bytes). A mensagem da *tag* ancora o SHA-256 do conteúdo, não o do `.gz`."""
    return gzip.compress(conteudo, compresslevel=9, mtime=0)


def conteudo_da_tag(
    pasta: Path,
    repetida: Path,
    destino: Path,
    comparacao: pd.DataFrame,
    arquivos_b: tuple[str, ...],
    campos: dict[str, str],
    algarismos: int,
) -> str:
    """Grava em `destino` (inexistente ou vazio) o que vai para a *tag* e devolve a mensagem da *tag* anotada.

    `campos` são as linhas da identificação que o comando conferiu (*commit* completo, pastas e SHA-256 dos
    `SHA256SUMS` registrados, comparação com a referência); entram na mensagem antes dos SHA-256 das previsões. Para,
    sem deixar nada em `destino`, se a comparação não foi aceita, se um arquivo lido diferir do `SHA256SUMS`, se
    faltar arquivo da lista fechada da etapa B ou se a etapa B tiver arquivo fora dela (A7).
    """
    conferir_comparacao(comparacao)
    if destino.exists() and any(destino.iterdir()):
        raise RuntimeError(f"{destino}: já existe e não está vazio; a tag da execução congelada se grava uma vez")
    somas = somas_da_execucao(pasta)
    da_etapa_b = {n[len("medida/") :] for n in somas if n.startswith("medida/")}
    if da_etapa_b != set(arquivos_b):
        faltam, sobram = sorted(set(arquivos_b) - da_etapa_b), sorted(da_etapa_b - set(arquivos_b))
        raise RuntimeError(f"etapa B fora da lista fechada da tag: faltam {faltam}; fora da lista {sobram}")
    temporario = destino.with_name(destino.name + ".gravando")
    if temporario.exists():
        shutil.rmtree(temporario)  # sobra de uma tentativa interrompida, gravada só por esta função
    try:
        mensagem = _gravar(pasta, repetida, temporario, somas, arquivos_b, campos, comparacao, algarismos)
    except BaseException:
        shutil.rmtree(temporario, ignore_errors=True)
        raise
    if destino.exists():
        destino.rmdir()
    temporario.rename(destino)
    return mensagem


def _gravar(pasta, repetida, alvo, somas, arquivos_b, campos, comparacao, algarismos) -> str:
    (alvo / "medida").mkdir(parents=True)
    linhas = {
        **campos,
        "repetida": repetida.name,
        "repetida_etapa_a_sha256sums": _sha256((repetida / "SHA256SUMS").read_bytes()),
        "repetida_etapa_b_sha256sums": _sha256((repetida / "medida" / "SHA256SUMS").read_bytes()),
        "comparacao": "iguais byte a byte, salvo "
        + "; ".join(
            f"{a} ({n})" for a, n, i in comparacao[["arquivo", "nota", "igual"]].itertuples(index=False) if i != "sim"
        ),
    }
    for nome in PREVISOES:
        original = (pasta / nome).read_bytes()
        if _sha256(original) != somas[nome]:
            raise RuntimeError(f"{nome} difere do SHA256SUMS registrado na etapa A")
        reduzido = sem_coluna(original)
        (alvo / f"{nome}.gz").write_bytes(comprimido(reduzido))
        linhas[f"{nome}.sha256"] = somas[nome]
        linhas[f"{nome}.sem_rotulo_sha256"] = _sha256(reduzido)
        linhas[f"{nome}.linhas"] = str(reduzido.count(b"\n") - 1)
    listados = (pasta / LISTADOS).read_bytes()  # crítica do pacote 18, A1 (X de J2): a referência da história 6
    if _sha256(listados) != somas[LISTADOS]:
        raise RuntimeError(f"{LISTADOS} difere do SHA256SUMS registrado na etapa A")
    linhas[CAMPO_LISTADOS] = _sha256(listados_arredondados(listados, algarismos))
    for nome in (*DA_ETAPA_A, *(f"medida/{n}" for n in arquivos_b)):
        conteudo = (pasta / nome).read_bytes()
        if _sha256(conteudo) != somas[nome]:
            raise RuntimeError(f"{nome} difere do SHA256SUMS registrado")
        (alvo / nome).write_bytes(conteudo)
    shutil.copyfile(pasta / "SHA256SUMS", alvo / "SHA256SUMS-etapa-a")
    shutil.copyfile(pasta / "medida" / "SHA256SUMS", alvo / "medida" / "SHA256SUMS-etapa-b")
    mensagem = "\n".join(
        [
            "Execucao congelada do estudo (pacote 15): python -m avaliacao --fase 3, repetida uma vez.",
            "Previsoes sem o rotulo (G4); resultados das duas etapas; SHA256SUMS registrados das etapas.",
            "",
            *(f"{k} = {v}" for k, v in linhas.items()),
            "",
        ]
    )
    (alvo / "mensagem-tag.txt").write_text(mensagem, "utf-8", newline="\n")
    (alvo / "SHA256SUMS").write_text(sha256_dos_arquivos(alvo), "utf-8", newline="\n")
    return mensagem


# História 6 (G4, alternativa C, decisão do autor de 13/11/2026; pacote 18): com os dados da B3, recolocar o rótulo nas
# previsões da tag e refazer só a etapa B, sem treinar, conferindo cada passo contra o que a tag registrou.
MENSAGEM = "mensagem-tag.txt"
SOMAS_ETAPA_A = "SHA256SUMS-etapa-a"
SOMAS_ETAPA_B = "medida/SHA256SUMS-etapa-b"
LISTADOS = "proventos-listados.csv"
# Crítica do pacote 18, A1 (X de J2, decisão do autor de 16/11/2026): a tag não leva os proventos listados (valores do
# portal), só o SHA-256 do arquivo com o float completo; a soma por data depende da ordem das linhas da coleta. A
# mensagem da tag passa a levar o SHA-256 da forma arredondada, e a história 6 confere o arquivo refeito por ela.
CAMPO_LISTADOS = f"{LISTADOS}.arredondado_sha256"
DEPOIS_DO_ROTULO = "semente_manifesto"  # nas previsões, `rotulo` vem logo depois desta coluna (execucao.py)
PROCEDENCIA_RELATORIO = (  # linhas do relatório que dizem de onde a etapa B leu e com que comando (história 6)
    (r"(?m)^- \*Commit\*: .*$", "- *Commit*: <commit e pasta da etapa A>"),
    (r"(?m)^- Comando: .*$", "- Comando: <comando>"),
)


def ler_somas(caminho: Path) -> dict[str, str]:
    """{arquivo: SHA-256} de um `SHA256SUMS` (`soma  nome` por linha)."""
    somas = {}
    for linha in caminho.read_text("utf-8").splitlines():
        soma, nome = linha.split("  ", 1)
        somas[nome] = soma
    return somas


def ler_mensagem(texto: str) -> dict[str, str]:
    """Os campos `chave = valor` da mensagem da *tag* (`mensagem-tag.txt`)."""
    return dict(linha.split(" = ", 1) for linha in texto.splitlines() if " = " in linha)


def conferir_pasta_da_tag(pasta: Path) -> dict[str, str]:
    """Para se um arquivo listado no `SHA256SUMS` da pasta da *tag* faltar ou tiver outro SHA-256, ou se houver
    arquivo na pasta fora dele; devolve as somas."""
    somas = ler_somas(pasta / "SHA256SUMS")
    for nome, soma in somas.items():
        arquivo = pasta / nome
        if not arquivo.is_file() or _sha256(arquivo.read_bytes()) != soma:
            raise RuntimeError(f"{pasta.name}: {nome} ausente ou diferente do SHA256SUMS da tag")
    fora = sorted(p.relative_to(pasta).as_posix() for p in pasta.rglob("*") if p.is_file())
    fora = [nome for nome in fora if nome not in somas and nome != "SHA256SUMS"]
    if fora:
        raise RuntimeError(f"{pasta.name}: arquivos fora do SHA256SUMS da tag: {fora}")
    return somas


def listados_arredondados(conteudo: bytes, algarismos: int) -> bytes:
    """A forma canônica de `proventos-listados.csv` (ativo, data "com", tipos e valor): o valor arredondado a
    `algarismos` algarismos significativos pela regra dos atributos (`float(format(x, ".{n-1}e"))`, escrito com `repr`),
    as outras colunas como estão. Duas somas da mesma data em ordens diferentes dão a mesma forma (crítica do pacote
    18, A1)."""
    if type(algarismos) is not int or not 1 <= algarismos <= 17:
        raise ValueError(f"algarismos significativos {algarismos!r}: inteiro de 1 a 17")
    linhas = conteudo.decode("utf-8").split("\n")
    if linhas[0] != "ativo,data_com,tipos,valor" or linhas[-1] != "":
        raise ValueError(f"{LISTADOS}: cabeçalho {linhas[0]!r} ou fim de arquivo fora do esperado")
    saida = [linhas[0]]
    for linha in linhas[1:-1]:
        *chave, valor = linha.split(",")
        if len(chave) != 3:
            raise ValueError(f"{LISTADOS}: linha com {len(chave) + 1} campos: {linha!r}")
        saida.append(",".join([*chave, repr(float(format(float(valor), f".{algarismos - 1}e")))]))
    return ("\n".join(saida) + "\n").encode("utf-8")


def com_rotulo(sem_rotulo: bytes, rotulos: dict[tuple[str, str], int]) -> bytes:
    """O CSV da *tag* com a coluna `rotulo` de volta, logo depois de `DEPOIS_DO_ROTULO`, com o rótulo de cada linha
    tirado de `rotulos` por (ativo, data). Os outros campos ficam byte a byte. Para se faltar o rótulo de alguma linha
    ou se o arquivo já tiver a coluna."""
    texto = sem_rotulo.decode("utf-8")
    if not texto.endswith("\n") or "\r" in texto or '"' in texto:
        raise ValueError("CSV da tag sem LF no fim, com CR ou com aspas")
    linhas = texto[:-1].split("\n")
    campos = linhas[0].split(",")
    if COLUNA_FORA in campos:
        raise ValueError(f"o CSV já tem a coluna {COLUNA_FORA!r}")
    posicao = campos.index(DEPOIS_DO_ROTULO) + 1
    ativo, data = campos.index("ativo"), campos.index("data")
    saida, faltam = [",".join([*campos[:posicao], COLUNA_FORA, *campos[posicao:]])], []
    for numero, linha in enumerate(linhas[1:], start=2):
        partes = linha.split(",")
        if len(partes) != len(campos):
            raise ValueError(f"linha {numero}: {len(partes)} campos; o cabeçalho tem {len(campos)}")
        rotulo = rotulos.get((partes[ativo], partes[data]))
        if rotulo is None:
            faltam.append((partes[ativo], partes[data]))
            continue
        saida.append(",".join([*partes[:posicao], str(int(rotulo)), *partes[posicao:]]))
    if faltam:
        raise ValueError(f"{len(faltam)} linhas sem rótulo nos dados lidos; primeiras: {faltam[:5]}")
    return ("\n".join(saida) + "\n").encode("utf-8")


def comparar_com_a_tag(medida: Path, pasta_tag: Path, arquivos_b: tuple[str, ...]) -> pd.DataFrame:
    """A etapa B refeita (`medida`) contra a da *tag*, arquivo a arquivo, pelos SHA-256 de `SHA256SUMS-etapa-b`.

    Todo arquivo da lista fechada tem de ser igual byte a byte, salvo o relatório, que tem de ser igual com as linhas
    voláteis (`VOLATEIS_RELATORIO`) e as de procedência (*commit* com a pasta da etapa A e comando) mascaradas.
    `aceito` diz se a diferença é a permitida."""
    somas = ler_somas(pasta_tag / SOMAS_ETAPA_B)
    linhas = []
    for nome in arquivos_b:
        arquivo = medida / nome
        if not arquivo.is_file() or nome not in somas:
            linhas.append({"arquivo": nome, "igual": "nao", "aceito": "nao", "nota": "ausente de um dos lados"})
            continue
        if _sha256(arquivo.read_bytes()) == somas[nome]:
            linhas.append({"arquivo": nome, "igual": "sim", "aceito": "sim", "nota": ""})
            continue
        aceito, nota = "nao", "difere"
        if f"medida/{nome}" == RELATORIO:

            def mascarado(texto: str) -> str:
                for padrao, troca in PROCEDENCIA_RELATORIO:
                    texto = re.sub(padrao, troca, texto)
                return relatorio_sem_volateis(texto)

            if mascarado(arquivo.read_text("utf-8")) == mascarado((pasta_tag / RELATORIO).read_text("utf-8")):
                aceito, nota = "sim", "relatório: horários, máquina, commit com a pasta da etapa A e comando"
        linhas.append({"arquivo": nome, "igual": "nao", "aceito": aceito, "nota": nota})
    return pd.DataFrame(linhas, columns=["arquivo", "igual", "aceito", "nota"])
