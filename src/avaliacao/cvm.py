"""Segunda fonte de proventos (RF04, pacote 17 da execucao-congelada-v2): documentos da emissora no IPE da CVM.

Decisões do autor (ADR-0013 §6e do repositório do texto, 13/11/2026): V1a, a segunda fonte é o conjunto IPE da CVM; V1b,
a linha do portal que diverge do documento da emissora é conferida à mão, vale o documento, e a correção fica num
arquivo versionado com fonte por linha. A regra (janela, tolerância, situações) foi escrita antes de rodar o cruzamento
(`docs/pesquisa/regra-v1b-pacote-17-2026-11-16.md` do repositório do texto); as categorias do IPE saíram do passo 0.
Tudo o que a regra fixa está em `[cvm]` do manifesto.

Nada aqui roda numa execução registrada. `--cvm` baixa o índice e os documentos para `dados/cvm-ipe/` (fora do git),
extrai o texto, cruza e grava `cruzamento-proventos.csv` (versionado, sem coluna de valor; com o documento público, a
linha do portal se recupera por enumeração, painel 97, A5; uma linha por linha do universo, com o documento que
conferiu). A execução lê só os dois arquivos versionados: aplica `correcoes-proventos.csv` em `eventos.ler_proventos` e
confere a cobertura em `conferir_segunda_fonte`.
"""

import hashlib
import io
import json
import re
import time
import zipfile
from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pandas as pd

from avaliacao.eventos import JCP, classe, ler_coleta

SITUACOES = ("confere", "diverge", "sem_texto", "sem_documento")
A_CONFERIR = ("diverge", "sem_texto")  # V1b: conferidas à mão no documento da emissora
# `sem_valor` (painel 97, A1 = X de J4; regra §5c): nenhum documento da busca traz o valor; fica o do portal, contada
# à parte, nunca como confirmada.
DECISOES = ("corrige", "confirma", "sem_valor")
# Base do valor do documento numa linha de JCP (painel 97, A4 = X de J2): "bruto" ou "liquido"; vazia fora do JCP.
BASES_JCP = ("bruto", "liquido")
# Prova por linha (painel 96): todas as linhas do universo, com o documento que conferiu cada `confere`.
COLUNAS_CRUZAMENTO = [
    "linha_sha256",
    "ativo",
    "tipo",
    "data_com",
    "data_aprovacao",
    "situacao",
    "degrau",
    "conferiu",
    "repeticoes",
    "acaso_vizinho",
    "acaso_anterior",
    "documentos",
]
COLUNAS_CORRECOES = [
    "linha_sha256",
    "ativo",
    "tipo",
    "data_com",
    "decisao",
    "valor_documento",
    "base",
    "fonte",
    "documento",
    "conferido",
]
COLUNAS_INDICE = [
    "Codigo_CVM",
    "Data_Referencia",
    "Categoria",
    "Assunto",
    "Protocolo_Entrega",
    "Versao",
    "Link_Download",
]
# Número com vírgula decimal, com ou sem ponto de milhar, que não é pedaço de outro número (regra V1b, §3).
_NUMERO = re.compile(r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+|\d+),(\d+)(?![\d,]|\.\d)")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_OLE2 = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # Word 97 e outros arquivos compostos da Microsoft


def decimal_br(texto: str) -> Decimal:
    """'1.234,5678' ou '0,0713' como `Decimal`, sem passar por `float`; outro formato para."""
    if not re.fullmatch(r"(\d{1,3}(\.\d{3})+|\d+)(,\d+)?", texto):
        raise ValueError(f"número fora do formato brasileiro: {texto!r}")
    try:
        return Decimal(texto.replace(".", "").replace(",", "."))
    except InvalidOperation as erro:  # pragma: no cover - o regex acima já barra
        raise ValueError(f"número inválido: {texto!r}") from erro


def numeros(texto: str) -> set[Decimal]:
    """Os números com vírgula decimal do texto de um documento (regra V1b, §3)."""
    return {Decimal(f"{inteiro.replace('.', '')}.{decimais}") for inteiro, decimais in _NUMERO.findall(texto)}


def confere(valor_portal: str, lote: int, achados: set[Decimal]) -> bool:
    """Regra V1b, §3 (com a emenda de 16/11): algum número do documento fica a menos de meia unidade da última casa
    do valor do portal; o empate (0,25 contra 0,2) não confere e vai à mão.

    Com `quotedPerShares` diferente de 1 (o portal dá o valor por lote), vale também o valor por ação, com a mesma meia
    unidade dividida pelo lote. O documento precisa ter, na prática, as casas do portal: um número mais curto só passa
    se as casas que faltam forem zeros.
    """
    alvo = decimal_br(valor_portal)
    meia = Decimal(1).scaleb(min(alvo.as_tuple().exponent, 0)) / 2
    alvos = [(alvo, meia)]
    if lote != 1:
        alvos.append((alvo / lote, meia / lote))
    return any(abs(numero - a) < m for numero in achados for a, m in alvos)


def confere_nas_casas_do_documento(
    valor_portal: str, lote: int, documento: Decimal, fator: Decimal = Decimal(1)
) -> bool:
    """Painel 97, A4 (X de J2): o valor do portal (× `fator`, o do JCP líquido) arredondado às casas do documento dá o
    número do documento, com a meia unidade da última casa **do documento**, estrita (o empate vai à mão, como na §5a).

    É a classe que a regra V1b não previa (o documento arredonda o portal, ou traz o JCP líquido): `confirma`, não
    `corrige`. Com `quotedPerShares` diferente de 1, vale também o valor por ação.
    """
    alvo = decimal_br(valor_portal) * fator
    meia = Decimal(1).scaleb(min(documento.as_tuple().exponent, 0)) / 2
    alvos = [alvo] if lote == 1 else [alvo, alvo / lote]
    return any(abs(documento - a) < meia for a in alvos)


def coerente_com_o_portal(valor_portal: str, lote: int, documento: Decimal, base: str, jcp_fator: float) -> bool:
    """Painel 97, A4 (X de J2): o documento dá o valor do portal por algum dos três critérios: (i) a §3 da regra; (ii) o
    portal arredondado às casas do documento; (iii) com `base = liquido`, portal × `jcp_fator` às casas do documento.
    `confirma` tem de ser coerente; `corrige`, não."""
    if base == "liquido":
        return confere_nas_casas_do_documento(valor_portal, lote, documento, Decimal(str(jcp_fator)))
    return confere(valor_portal, lote, {documento}) or confere_nas_casas_do_documento(valor_portal, lote, documento)


def propor_decisao(valor_portal: str, lote: int, valor_documento: str, base: str, jcp_fator: float) -> str:
    """Painel 97, A1 (X de J4): a decisão que a regra (§5 e §5c) dá ao valor extraído do documento, pela mesma guarda de
    coerência que a execução aplica (`coerente_com_o_portal`): `sem_valor` sem valor; `confirma` se o documento dá o
    valor do portal por um dos três critérios; `corrige` se não dá por nenhum. Ninguém digita a decisão."""
    if not valor_documento:
        return "sem_valor"
    coerente = coerente_com_o_portal(valor_portal, lote, decimal_br(valor_documento), base, jcp_fator)
    return "confirma" if coerente else "corrige"


def universo(caminho_proventos: Path, valores: dict) -> pd.DataFrame:
    """Regra V1b, §1: as linhas da coleta dos ativos (fora a referência do estado), na classe do ativo, com último dia
    "com" de `ano_inicio` a `ano_fim`; cada linha física uma vez, com o SHA-256 dos seus bytes."""
    coleta = ler_coleta(caminho_proventos)
    ativos = [a for a in valores["ativos"]["codigos"] if a != valores["ativos"]["referencia_estado"]]
    da_classe = pd.Series(
        [
            tp == classe(tk) if tk in ativos else False
            for tk, tp in zip(coleta["ticker"], coleta["typeStock"], strict=True)
        ],
        index=coleta.index,
    )
    data_com = pd.to_datetime(coleta["lastDatePriorEx"], format="%d/%m/%Y")
    periodos = valores["periodos"]
    dentro = data_com.between(pd.Timestamp(periodos["ano_inicio"], 1, 1), pd.Timestamp(periodos["ano_fim"], 12, 31))
    escolhidas = coleta[da_classe & dentro]
    return pd.DataFrame(
        {
            "linha_sha256": escolhidas["linha_sha256"],
            "ativo": escolhidas["ticker"],
            "tipo": escolhidas["corporateAction"],
            "data_com": data_com[da_classe & dentro],
            "data_aprovacao": pd.to_datetime(escolhidas["dateApproval"], format="%d/%m/%Y"),
            "valor": escolhidas["valueCash"],
            "lote": escolhidas["quotedPerShares"].astype(int),
        }
    ).reset_index(drop=True)


def ler_indices(pasta: Path, cvm: dict) -> pd.DataFrame:
    """Documentos do IPE das emissoras de `[cvm] codigos`, nas categorias de `[cvm] categorias`; de cada protocolo, a
    maior `Versao` (regra V1b, §2). Ano sem arquivo para: a cobertura não fica menor em silêncio."""
    codigos = {c for lista in cvm["codigos"].values() for c in lista}
    partes = []
    for ano in range(cvm["anos_indice"][0], cvm["anos_indice"][1] + 1):
        caminho = pasta / cvm["indice"].format(ano=ano)
        if not caminho.exists():
            raise FileNotFoundError(f"{caminho}: índice IPE de {ano} ausente; rode `python -m avaliacao --cvm`")
        with zipfile.ZipFile(caminho) as arquivo:
            nomes = [n for n in arquivo.namelist() if n.endswith(".csv")]
            if len(nomes) != 1:
                raise ValueError(f"{caminho}: esperado um CSV dentro, achados {nomes}")
            tabela = pd.read_csv(
                io.BytesIO(arquivo.read(nomes[0])),
                sep=";",
                dtype=str,
                keep_default_na=False,
                encoding=cvm["codificacao"],
            )
        faltam = set(COLUNAS_INDICE) - set(tabela.columns)
        if faltam:
            raise ValueError(f"{caminho}: colunas ausentes no índice IPE: {sorted(faltam)}")
        partes.append(tabela[tabela["Codigo_CVM"].isin(codigos) & tabela["Categoria"].isin(cvm["categorias"])])
    indice = pd.concat(partes, ignore_index=True)[COLUNAS_INDICE].copy()
    # O índice traz `Protocolo_Entrega` e `Versao` vazios de 2010 a 2014 e em parte de 2015 (painel 96): o protocolo
    # e a versão saem do endereço do documento, que todos os anos têm.
    partes_do_endereco = indice["Link_Download"].str.extract(r"numProtocolo=(\d+)&numSequencia=\d+&numVersao=(\d+)")
    if partes_do_endereco.isna().any().any():
        ruins = indice.loc[partes_do_endereco.isna().any(axis=1), "Link_Download"].head(3).tolist()
        raise ValueError(f"endereço de documento sem protocolo ou versão no índice IPE: {ruins}")
    indice["protocolo"] = partes_do_endereco[0]
    indice["versao"] = partes_do_endereco[1].astype(int)
    indice = indice.sort_values(["protocolo", "versao"]).drop_duplicates("protocolo", keep="last")
    indice["data_referencia"] = pd.to_datetime(indice["Data_Referencia"].str[:10], format="%Y-%m-%d")
    return indice.sort_values(["Codigo_CVM", "data_referencia", "protocolo"]).reset_index(drop=True)


def documentos_da_linha(indice: pd.DataFrame, codigos: list[str], aprovacao: pd.Timestamp, janela: int) -> pd.DataFrame:
    """Regra V1b, §2: documentos da emissora com data de referência a até `janela` dias corridos da aprovação."""
    perto = (indice["data_referencia"] - aprovacao).abs() <= pd.Timedelta(days=janela)
    return indice[indice["Codigo_CVM"].isin(codigos) & perto]


def nome_do_documento(protocolo: str, versao: int) -> str:
    return f"{protocolo}_v{versao}.bin"


def texto(caminho: Path) -> str | None:
    """Texto do documento: PDF pela camada de texto (pypdf, só aqui), Word 97 pelos bytes em cp1252, `.docx` pelo XML;
    outro formato, ou PDF que não abre, não tem texto (a linha vira `sem_texto` e é conferida à mão)."""
    dados = caminho.read_bytes()
    if dados.startswith(b"%PDF"):
        from pypdf import PdfReader  # só o `--cvm` usa; a execução não importa

        try:
            paginas = [pagina.extract_text() or "" for pagina in PdfReader(io.BytesIO(dados)).pages]
        except Exception:  # noqa: BLE001 - PDF quebrado vira `sem_texto`, listado e conferido à mão
            return None
        conteudo = "\n".join(paginas)
    elif dados.startswith(_OLE2):
        conteudo = dados.decode("cp1252", "replace")
    elif dados.startswith(b"PK"):
        try:
            with zipfile.ZipFile(io.BytesIO(dados)) as arquivo:
                conteudo = re.sub(r"<[^>]+>", " ", arquivo.read("word/document.xml").decode("utf-8", "replace"))
        except zipfile.BadZipFile, KeyError:
            return None
    else:
        return None
    return conteudo if conteudo.strip() else None


def degraus(cvm: dict) -> list[dict]:
    """`[cvm] degraus` (painel 96): a ordem em que as categorias são lidas, cada degrau com `categorias` e, se
    `assunto = true`, só os documentos cujo `Assunto` no índice casa com `[cvm] assunto_provento` (ou vem vazio, se
    `assunto_vazio_conta`). Sem a chave, um degrau só, com todas as categorias."""
    return cvm.get("degraus") or [{"categorias": list(cvm["categorias"]), "assunto": False}]


def selecionar(docs: pd.DataFrame, degrau: dict, cvm: dict) -> pd.DataFrame:
    """Os documentos da janela que um degrau manda ler."""
    escolhidos = docs[docs["Categoria"].isin(degrau["categorias"])]
    if degrau.get("assunto"):
        casa = escolhidos["Assunto"].str.contains(cvm["assunto_provento"], case=False, regex=True)
        vazio = escolhidos["Assunto"].str.strip() == ""
        escolhidos = escolhidos[casa | (vazio & bool(cvm["assunto_vazio_conta"]))]
    return escolhidos


def candidatos_da_linha(indice: pd.DataFrame, linha, cvm: dict) -> list[pd.DataFrame]:
    """Os documentos de cada degrau para uma linha do universo (regra V1b, §2, com a seleção do painel 96)."""
    docs = documentos_da_linha(indice, cvm["codigos"][linha.ativo], linha.data_aprovacao, cvm["janela_dias"])
    return [selecionar(docs, degrau, cvm) for degrau in degraus(cvm)]


def _vizinhos(valor: str) -> list[str]:
    """O valor do portal com uma unidade a mais e a menos na última casa (medida de acaso, painel 96)."""
    alvo = decimal_br(valor)
    passo = Decimal(1).scaleb(min(alvo.as_tuple().exponent, 0))
    return [format(v, "f").replace(".", ",") for v in (alvo + passo, alvo - passo) if v > 0]


def cruzar(universo: pd.DataFrame, indice: pd.DataFrame, textos: dict[str, str | None], cvm: dict) -> pd.DataFrame:
    """Uma linha por linha do universo, com a situação da regra V1b (§4), o degrau e o documento que conferiu, e os
    documentos procurados (prova por linha, painel 96).

    Os degraus são lidos em ordem: o seguinte só conta se o anterior não tem documento ou não confere. Com `[cvm]
    medidas_de_acaso`, duas colunas medem o acerto por acaso (painel 96, alternativa escolhida): `acaso_vizinho`, se o
    valor com uma unidade a mais ou a menos na última casa também "confere" nos documentos da linha; `acaso_anterior`,
    se o valor "confere" nos documentos do anúncio anterior da mesma emissora (um valor que se repete de verdade,
    como um dividendo mensal fixo, também conta). `textos` leva o nome de cada documento (`nome_do_documento`) ao seu
    texto, ou a `None`.
    """
    achados_por_documento = {nome: numeros(t) for nome, t in textos.items() if t}
    # Linhas idênticas byte a byte (os repetidos da coleta) têm o mesmo SHA-256: uma linha no cruzamento, com quantas.
    repeticoes = universo["linha_sha256"].value_counts()
    universo = universo.drop_duplicates("linha_sha256").reset_index(drop=True)
    linhas, lidos_por_linha = [], []
    for linha in universo.itertuples(index=False):
        procurados, lidos_todos, situacao, degrau, conferiu = [], [], None, "", ""
        for numero, docs in enumerate(candidatos_da_linha(indice, linha, cvm), start=1):
            nomes = [nome_do_documento(p, v) for p, v in zip(docs["protocolo"], docs["versao"], strict=True)]
            rotulos = [
                f"{_sigla(c)}:{p}:v{v}"
                for c, p, v in zip(docs["Categoria"], docs["protocolo"], docs["versao"], strict=True)
            ]
            procurados += rotulos
            lidos = [n for n in nomes if n in achados_por_documento]
            lidos_todos += lidos
            achado = next((n for n in lidos if confere(linha.valor, linha.lote, achados_por_documento[n])), None)
            if achado is not None and situacao is None:
                situacao, degrau, conferiu = "confere", str(numero), rotulos[nomes.index(achado)]
        if situacao is None:
            situacao = "diverge" if lidos_todos else ("sem_texto" if procurados else "sem_documento")
        lidos_por_linha.append(lidos_todos)
        linhas.append(
            {
                "linha_sha256": linha.linha_sha256,
                "repeticoes": int(repeticoes[linha.linha_sha256]),
                "ativo": linha.ativo,
                "tipo": linha.tipo,
                "data_com": linha.data_com.strftime("%Y-%m-%d"),
                "data_aprovacao": linha.data_aprovacao.strftime("%Y-%m-%d"),
                "situacao": situacao,
                "degrau": degrau,
                "conferiu": conferiu,
                "acaso_vizinho": "",
                "acaso_anterior": "",
                "documentos": " ".join(dict.fromkeys(procurados)),
            }
        )
    if cvm.get("medidas_de_acaso"):
        _medir_acaso(universo, linhas, lidos_por_linha, achados_por_documento)
    return pd.DataFrame(linhas, columns=COLUNAS_CRUZAMENTO)


def _medir_acaso(universo: pd.DataFrame, linhas: list[dict], lidos: list[list[str]], achados: dict) -> None:
    """Preenche `acaso_vizinho` e `acaso_anterior` ("sim" ou "nao"; vazio se não há documento lido).

    `acaso_anterior` vale "repete" quando o próprio portal tem o mesmo valor no anúncio anterior (um dividendo que se
    repete de verdade): não é acaso e fica fora da medida (painel 96, rodada 2, J2 e J4).
    """
    por_anuncio, valores_do_anuncio = {}, {}
    for linha, nomes in zip(universo.itertuples(index=False), lidos, strict=True):
        por_anuncio.setdefault((linha.ativo, linha.data_aprovacao), set()).update(nomes)
        valores_do_anuncio.setdefault((linha.ativo, linha.data_aprovacao), set()).add(decimal_br(linha.valor))
    for i, linha in enumerate(universo.itertuples(index=False)):
        if lidos[i]:
            vizinhos = _vizinhos(linha.valor)
            bate = any(confere(v, linha.lote, achados[n]) for v in vizinhos for n in lidos[i])
            linhas[i]["acaso_vizinho"] = "sim" if bate else "nao"
        anteriores = [a for (ativo, a) in por_anuncio if ativo == linha.ativo and a < linha.data_aprovacao]
        if anteriores:
            anterior = (linha.ativo, max(anteriores))
            nomes = por_anuncio[anterior]
            if decimal_br(linha.valor) in valores_do_anuncio[anterior]:
                linhas[i]["acaso_anterior"] = "repete"
            elif nomes:
                bate = any(confere(linha.valor, linha.lote, achados[n]) for n in nomes)
                linhas[i]["acaso_anterior"] = "sim" if bate else "nao"


def _sigla(categoria: str) -> str:
    return "".join(palavra[0] for palavra in categoria.split() if palavra[0].isupper())


def baixar_indices(valores: dict, pasta: Path, abrir: Callable) -> list[Path]:
    """Os índices IPE de `[cvm] anos_indice` em `pasta`; o que já existe fica. O `--cvm` imprime o SHA-256 de cada
    arquivo lido (o índice é por ano de entrega, e o do ano corrente é regerado pela CVM)."""
    cvm = valores["cvm"]
    pasta.mkdir(parents=True, exist_ok=True)
    baixados = []
    for ano in range(cvm["anos_indice"][0], cvm["anos_indice"][1] + 1):
        destino = pasta / cvm["indice"].format(ano=ano)
        if not destino.exists():
            parte = destino.with_name(destino.name + ".baixando")
            with abrir(cvm["indice_endereco"].format(ano=ano)) as resposta:
                parte.write_bytes(resposta.read())
            parte.replace(destino)
            baixados.append(destino)
    return baixados


def baixar_documento(endereco: str, destino: Path, abrir: Callable, tentativas: int, espera: float) -> bool:
    """Baixa um documento do ENET. O servidor devolve, às vezes, uma página HTML vazia no lugar do arquivo (passo 0):
    tenta de novo até `tentativas` vezes; sem o arquivo, devolve `False` e não grava nada."""
    for tentativa in range(tentativas):
        with abrir(endereco) as resposta:
            dados = resposta.read()
        if dados and dados.lstrip()[:1] != b"<":
            parte = destino.with_name(destino.name + ".baixando")
            parte.write_bytes(dados)
            parte.replace(destino)
            return True
        if tentativa + 1 < tentativas:
            time.sleep(espera)
    return False


# Chaves de [cvm] que não entram na forma canônica: são os próprios SHA-256 (painel 97, A2).
CHAVES_DE_SHA = ("cruzamento_sha256", "regra_sha256")


def regra_sha256(regra: dict) -> str:
    """SHA-256 da seção `[cvm]` em forma canônica (JSON com as chaves ordenadas, sem `CHAVES_DE_SHA`): prende os
    parâmetros com que o cruzamento foi gravado (painel 97, A2 = X de J2). Cobre só os parâmetros de `[cvm]`: o universo
    se confere linha a linha (`conferir_segunda_fonte`) e o código fica preso pelo *commit*."""
    canonica = {k: v for k, v in regra.items() if k not in CHAVES_DE_SHA}
    texto = json.dumps(canonica, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _sha256_do_arquivo(caminho: Path) -> str:
    return hashlib.sha256(Path(caminho).read_bytes()).hexdigest()


def ler_cruzamento(caminho: Path, regra: dict) -> pd.DataFrame:
    """`cruzamento-proventos.csv` versionado, com as colunas e situações da regra; outro conteúdo para.

    Painel 97, A2 (X de J2): o arquivo tem de ter o SHA-256 de `[cvm] cruzamento_sha256` e a seção `[cvm]` o de
    `[cvm] regra_sha256`, sempre (o cruzamento é final desde 17/11/2026): editar o arquivo ou mudar um parâmetro sem
    refazer o `--cvm` e regravar as chaves para a leitura."""
    for chave in CHAVES_DE_SHA:
        if not regra.get(chave):
            raise ValueError(f"[cvm] {chave} ausente: rode `python -m avaliacao --cvm --sem-rede` e grave o SHA-256")
    if _sha256_do_arquivo(caminho) != regra["cruzamento_sha256"]:
        raise ValueError(f"{caminho}: SHA-256 diferente de [cvm] cruzamento_sha256")
    if regra_sha256(regra) != regra["regra_sha256"]:
        raise ValueError("[cvm] mudou depois do cruzamento: SHA-256 diferente de [cvm] regra_sha256")
    tabela = pd.read_csv(caminho, dtype=str, keep_default_na=False)
    if list(tabela.columns) != COLUNAS_CRUZAMENTO:
        raise ValueError(f"{caminho}: colunas {list(tabela.columns)}, esperado {COLUNAS_CRUZAMENTO}")
    problemas = [f"situação {s!r}" for s in sorted(set(tabela["situacao"]) - set(SITUACOES))]
    problemas += [
        f"linha {s[:12]}: 'confere' e o documento que conferiu andam juntos"
        for s, situacao, documento in zip(tabela["linha_sha256"], tabela["situacao"], tabela["conferiu"], strict=True)
        if (situacao == "confere") != bool(documento)
    ]
    problemas += _problemas_de_sha(tabela)
    if problemas:
        raise ValueError(f"{caminho}: " + "; ".join(problemas))
    return tabela


def ler_correcoes(caminho: Path, sha256: str | None = None) -> pd.DataFrame:
    """`correcoes-proventos.csv` (V1b): uma linha por linha do portal conferida à mão no documento da emissora.

    Painel 97, A2 (X de J2): com `sha256` (`[eventos] correcoes_sha256`), o arquivo tem de ter esses bytes; a chave pode
    faltar enquanto a conferência corre, e a execução registrada e o `--congelar` a exigem."""
    if sha256 and _sha256_do_arquivo(caminho) != sha256:
        raise ValueError(f"{caminho}: SHA-256 diferente de [eventos] correcoes_sha256")
    tabela = pd.read_csv(caminho, dtype=str, keep_default_na=False)
    if list(tabela.columns) != COLUNAS_CORRECOES:
        raise ValueError(f"{caminho}: colunas {list(tabela.columns)}, esperado {COLUNAS_CORRECOES}")
    problemas = [f"decisão {d!r}" for d in sorted(set(tabela["decisao"]) - set(DECISOES))]
    problemas += [f"conferido {c!r}" for c in sorted(set(tabela["conferido"]) - {"sim", "nao"})]
    problemas += [
        f"linha {s[:12]} sem fonte"
        for s, f in zip(tabela["linha_sha256"], tabela["fonte"], strict=True)
        if not f.strip()
    ]
    # A4 (painel 97, X de J2): JCP com a base do valor do documento; fora do JCP, base vazia; `sem_valor`, base vazia.
    problemas += [
        f"linha {s[:12]} ({tipo}, {d}): base {b!r}, esperado "
        + (f"um de {BASES_JCP}" if tipo == JCP and d != "sem_valor" else "vazia")
        for s, tipo, d, b in zip(tabela["linha_sha256"], tabela["tipo"], tabela["decisao"], tabela["base"], strict=True)
        if (b not in BASES_JCP if tipo == JCP and d != "sem_valor" else b != "")
    ]
    for s, decisao, valor in zip(tabela["linha_sha256"], tabela["decisao"], tabela["valor_documento"], strict=True):
        if decisao == "sem_valor":  # A1 (painel 97): sem valor do documento
            if valor:
                problemas.append(f"linha {s[:12]}: 'sem_valor' com valor do documento {valor!r}")
            continue
        if "." in valor and "," not in valor:  # A1 (painel 97, J3): "0.125" seria lido como 125
            problemas.append(f"linha {s[:12]}: valor {valor!r} com ponto e sem vírgula (formato brasileiro, regra §5c)")
            continue
        try:
            decimal_br(valor)
        except ValueError as erro:
            problemas.append(str(erro))
    problemas += _problemas_de_sha(tabela)
    if problemas:
        raise ValueError(f"{caminho}: " + "; ".join(problemas))
    return tabela


def _problemas_de_sha(tabela: pd.DataFrame) -> list[str]:
    ruins = [s for s in tabela["linha_sha256"] if not _SHA256.fullmatch(s)]
    repetidos = sorted(set(tabela.loc[tabela["linha_sha256"].duplicated(), "linha_sha256"]))
    return [f"SHA-256 inválido {s!r}" for s in ruins] + [f"linha repetida {s[:12]}" for s in repetidos]


def conferir_segunda_fonte(valores: dict, raiz: Path, caminho_proventos: Path) -> dict[str, int]:
    """Para a execução registrada se a regra V1b não foi cumprida (§5); devolve as contagens do relatório (§6).

    Para se: o cruzamento não tem exatamente as linhas do universo da coleta do manifesto; uma correção aponta para
    linha fora dele; uma linha `diverge` ou `sem_texto` não tem correção com `conferido = sim`; uma correção não está
    conferida.
    """
    cvm = valores["cvm"]
    if not valores["eventos"].get("correcoes_sha256"):  # painel 97, A2: a execução registrada exige a chave
        raise RuntimeError(
            "segunda fonte de proventos (V1b) incompleta: [eventos] correcoes_sha256 ausente (entra depois da última"
            " linha conferida de correcoes-proventos.csv)"
        )
    linhas = universo(caminho_proventos, valores)
    no_universo = set(linhas["linha_sha256"])
    cruzamento = ler_cruzamento(raiz / cvm["cruzamento"], cvm)
    correcoes = ler_correcoes(raiz / valores["eventos"]["correcoes"], valores["eventos"]["correcoes_sha256"])
    problemas = [
        f"{nome}: linha {s[:12]} fora da coleta do manifesto"
        for nome, tabela in (("cruzamento", cruzamento), ("correções", correcoes))
        for s in tabela["linha_sha256"]
        if s not in no_universo
    ]
    faltam = no_universo - set(cruzamento["linha_sha256"])
    if faltam:
        problemas.append(f"cruzamento sem {len(faltam)} linha(s) do universo; rode `python -m avaliacao --cvm`")
    conferidas = set(correcoes.loc[correcoes["conferido"] == "sim", "linha_sha256"])
    a_conferir = cruzamento["situacao"].isin(A_CONFERIR) & ~cruzamento["linha_sha256"].isin(conferidas)
    problemas += [
        f"{r.ativo} {r.data_com} {r.tipo} ({r.situacao}) sem correção conferida"
        for r in cruzamento[a_conferir].itertuples()
    ]
    problemas += [
        f"correção não conferida: {r.ativo} {r.data_com} {r.tipo}"
        for r in correcoes[correcoes["conferido"] != "sim"].itertuples()
    ]
    problemas += _incoerencias(correcoes, linhas, valores["eventos"]["jcp_fator"])
    if problemas:
        raise RuntimeError("segunda fonte de proventos (V1b) incompleta:\n  " + "\n  ".join(problemas))
    contagem = cruzamento["situacao"].value_counts()
    return {
        "linhas": len(linhas),
        "linhas_distintas": len(no_universo),
        **{s: int(contagem.get(s, 0)) for s in SITUACOES},
        "corrigidas": int((correcoes["decisao"] == "corrige").sum()),
        "confirmadas": int((correcoes["decisao"] == "confirma").sum()),
        "sem_valor": int((correcoes["decisao"] == "sem_valor").sum()),  # A1 (painel 97): à parte
        # Estratos e medidas de acaso (painel 96): o que conferiu em cada degrau; quantas linhas lidas "conferem" com o
        # valor vizinho e quantas "conferem" no anúncio anterior.
        "por_degrau": {
            d: int(n) for d, n in cruzamento.loc[cruzamento["degrau"] != "", "degrau"].value_counts().items()
        },
        # Confirmadas depois do degrau 1 com aviso na janela: o aviso existia e não conferiu (J2 e J4, rodada 2).
        "desceu_do_aviso": int(((cruzamento["degrau"] > "1") & cruzamento["documentos"].str.contains("AA:")).sum()),
        # O próprio portal repete o valor no anúncio anterior: fora da medida de acaso (J2 e J4, rodada 2).
        "acaso_anterior_repete": int((cruzamento["acaso_anterior"] == "repete").sum()),
        "acaso_por_estrato": _acaso_por_estrato(cruzamento),
        **{
            f"{coluna}_{rotulo}": int(contar(cruzamento[coluna]))
            for coluna in ("acaso_vizinho", "acaso_anterior")
            for rotulo, contar in (
                ("sim", lambda c: (c == "sim").sum()),
                ("medidas", lambda c: c.isin(["sim", "nao"]).sum()),
            )
        },
    }


def _acaso_por_estrato(cruzamento: pd.DataFrame) -> dict[str, dict[str, list[int]]]:
    """Painel 97, A6 (regra §5b: medidas "só relatadas, por estrato"): por estrato (o degrau que conferiu, ou a situação
    da linha que não conferiu), `[sim, medidas]` de cada medida de acaso; estrato sem nenhuma medida fica de fora."""
    estrato = cruzamento["degrau"].where(cruzamento["situacao"] == "confere", cruzamento["situacao"])
    saida = {}
    for nome in sorted(set(estrato)):
        parte = cruzamento[estrato == nome]
        medidas = {
            medida: [int((parte[coluna] == "sim").sum()), int(parte[coluna].isin(["sim", "nao"]).sum())]
            for medida, coluna in (("vizinho", "acaso_vizinho"), ("anterior", "acaso_anterior"))
        }
        if any(n for _, n in medidas.values()):
            saida[nome] = medidas
    return saida


def _incoerencias(correcoes: pd.DataFrame, linhas: pd.DataFrame, jcp_fator: float) -> list[str]:
    """Painel 97, A4 (X de J2): a correção tem o ativo, o tipo e a data "com" da linha do SHA-256; `confirma` dá o valor
    do portal por algum dos três critérios de `coerente_com_o_portal`, e `corrige` não dá por nenhum."""
    da_linha = linhas.drop_duplicates("linha_sha256").set_index("linha_sha256")
    problemas = []
    for r in correcoes.itertuples():
        if r.linha_sha256 not in da_linha.index:
            continue  # já listada como fora da coleta
        linha = da_linha.loc[r.linha_sha256]
        esperado = (linha["ativo"], linha["tipo"], linha["data_com"].strftime("%Y-%m-%d"))
        if (r.ativo, r.tipo, r.data_com) != esperado:
            problemas.append(
                f"correção {r.linha_sha256[:12]}: {(r.ativo, r.tipo, r.data_com)} não é a linha {esperado}"
            )
            continue
        if r.decisao == "sem_valor":
            continue  # A1 (painel 97): fica o valor do portal; não há o que conferir
        proposta = propor_decisao(linha["valor"], int(linha["lote"]), r.valor_documento, r.base, jcp_fator)
        if r.decisao != proposta:
            dá = "dá" if proposta == "confirma" else "não dá"
            problemas.append(
                f"{r.ativo} {r.data_com} {r.tipo}: '{r.decisao}' com valor do documento que {dá} o do portal"
            )
    return problemas


def divergencias_da_execucao(valores: dict, raiz: Path, caminho_proventos: Path) -> pd.DataFrame:
    """`divergencias-proventos.csv` da execução: as linhas do cruzamento que não conferem, com a decisão, o valor do
    documento e o valor do portal. Fica fora da *tag*, como `proventos-listados.csv` (nenhum dado da B3 publicado)."""
    cruzamento = ler_cruzamento(raiz / valores["cvm"]["cruzamento"], valores["cvm"])
    divergencias = cruzamento[cruzamento["situacao"] != "confere"]
    colunas = ["linha_sha256", "decisao", "valor_documento", "base"]
    correcoes = ler_correcoes(raiz / valores["eventos"]["correcoes"], valores["eventos"].get("correcoes_sha256"))[
        colunas
    ]
    portal = ler_coleta(caminho_proventos)[["linha_sha256", "valueCash", "quotedPerShares"]].drop_duplicates(
        "linha_sha256"
    )
    portal = portal.rename(columns={"valueCash": "valor_portal", "quotedPerShares": "lote"})
    tabela = divergencias.merge(correcoes, on="linha_sha256", how="left").merge(portal, on="linha_sha256", how="left")
    return tabela.fillna("")
