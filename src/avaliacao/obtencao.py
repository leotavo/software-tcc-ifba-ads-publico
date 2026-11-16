"""Obtenção dos dados por um terceiro (G4, alternativa C, decisão do autor de 13/11/2026; pacote 18).

- `baixar_zips` traz os ZIPs anuais do COTAHIST do endereço de `[dados] cotahist_endereco` para `dados/`, um por ano de
  `ano_inicio` a `ano_fim`. Cada arquivo baixa numa parte temporária e só ganha o nome final se o SHA-256 for o de
  `[dados.sha256]`; o que já está em `dados/` com o SHA-256 certo não é baixado de novo, e um arquivo com outros bytes
  não é trocado. Nada é aceito por outro critério: os ZIPs são públicos e anuais, e o manifesto fixa os bytes.
- `coletar_portal` roda, dentro do software, os coletores de `coleta/` (os mesmos das coletas de 10/10 e 07/11/2026, V8)
  numa pasta ignorada pelo git, e depois o reconstrutor, que repõe a ordem registrada das linhas e grava em `dados/` os
  dois arquivos com os bytes do manifesto. Se faltar linha (o portal revisou ou retirou uma linha), a coleta como veio
  vai para `dados/` só se der a tabela de fatores versionada (`fatores.conferir_coleta`; V3); senão nada é gravado.

`coleta/` fica fora de `src/` como registro das coletas (os *scripts* importam a biblioteca pelo nome, como quando
rodam sozinhos); aqui os módulos são carregados pelo caminho, a partir da raiz do repositório, como o manifesto e
`eventos.csv`.
"""

import hashlib
import importlib.util
import shutil
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

from avaliacao import fatores, manifesto
from avaliacao.dados import conferir, ler_zips

COLETA = manifesto.RAIZ / "coleta"
TEMPO_LIMITE = 120  # segundos por ZIP (o maior tem ~90 MB)
BLOCO = 1 << 20


def _abrir(endereco: str):
    """A resposta do servidor, para leitura em blocos (trocada nos testes: nenhum teste vai à rede)."""
    pedido = urllib.request.Request(endereco, headers={"User-Agent": "avaliacao-tcc (reproducao do estudo)"})
    return urllib.request.urlopen(pedido, timeout=TEMPO_LIMITE)


def baixar_zips(valores: dict, abrir: Callable = _abrir) -> list[tuple[str, str]]:
    """Baixa os ZIPs que faltam em `dados/` e devolve (arquivo, situação) por ano; para no fim se algum não conferiu.

    Situações: `ja conferia` (estava em `dados/` com o SHA-256 do manifesto), `baixado` (SHA-256 conferido),
    `SHA-256 diferente` (baixado com outros bytes; a parte temporária é apagada), `outros bytes em dados/` (o arquivo
    existe com outro SHA-256 e não é trocado) e `falha: <motivo>` (rede ou HTTP).
    """
    pasta = manifesto.pasta_dados(valores)
    pasta.mkdir(parents=True, exist_ok=True)
    esperados = valores["dados"]["sha256"]
    anos = range(valores["periodos"]["ano_inicio"], valores["periodos"]["ano_fim"] + 1)
    situacoes = []
    for caminho, ano in zip(manifesto.arquivos_cotahist(valores), anos, strict=True):
        esperado = esperados[caminho.name]
        if caminho.exists():
            situacao = "ja conferia" if manifesto.sha256(caminho) == esperado else "outros bytes em dados/"
            situacoes.append((caminho.name, situacao))
            continue
        parte = caminho.with_name(caminho.name + ".baixando")
        resumo = hashlib.sha256()
        try:
            with abrir(valores["dados"]["cotahist_endereco"].format(ano=ano)) as resposta, parte.open("wb") as saida:
                for bloco in iter(lambda r=resposta: r.read(BLOCO), b""):
                    resumo.update(bloco)
                    saida.write(bloco)
        except (urllib.error.URLError, OSError, TimeoutError) as erro:
            parte.unlink(missing_ok=True)
            situacoes.append((caminho.name, f"falha: {erro}"))
            continue
        if resumo.hexdigest() != esperado:
            parte.unlink()
            situacoes.append((caminho.name, f"SHA-256 diferente: {resumo.hexdigest()}"))
            continue
        parte.replace(caminho)
        situacoes.append((caminho.name, "baixado"))
    for nome, situacao in situacoes:
        print(f"{nome}: {situacao}")
    erradas = [nome for nome, situacao in situacoes if situacao not in ("ja conferia", "baixado")]
    if erradas:
        raise RuntimeError(f"ZIPs sem o SHA-256 do manifesto em dados/: {erradas}")
    return situacoes


def _modulo(nome: str):
    """Um módulo de `coleta/`, carregado pelo caminho; `coleta/` entra no `sys.path` porque os *scripts* importam a
    biblioteca pelo nome."""
    if str(COLETA) not in sys.path:
        sys.path.insert(0, str(COLETA))
    especificacao = importlib.util.spec_from_file_location(f"coleta_{nome}", COLETA / f"{nome}.py")
    modulo = importlib.util.module_from_spec(especificacao)
    especificacao.loader.exec_module(modulo)
    return modulo


def _rodar(nome: str, argumentos: list[str]) -> None:
    """Roda o `main` de um *script* de `coleta/` como se fosse o processo dele: `sys.argv[0]` com o caminho do
    *script* (a biblioteca grava esse nome no registro das chamadas) e o registro gravado e esvaziado no fim, para cada
    coletor deixar o seu TSV, como quando roda sozinho."""
    modulo, anterior = _modulo(nome), sys.argv[0]
    sys.argv[0] = str(COLETA / f"{nome}.py")
    try:
        modulo.main(argumentos)
    finally:
        biblioteca = sys.modules.get("valida_proventos_b3_lib")
        if biblioteca is not None:
            biblioteca._grava_log()
            biblioteca.LOG.clear()
        sys.argv[0] = anterior


def coletar_portal(valores: dict, saida: Path, consultar: bool = True) -> dict[str, str]:
    """Coleta (com `consultar`) e reconstrói os dois arquivos do portal; devolve {nome no manifesto: como entrou}.

    `saida` é a pasta da coleta (ignorada pelo git; os coletores recusam outra). Sem `consultar`, só refaz o CSV dos
    eventos e reconstrói a partir do que já está em `saida` (sem rede). Como entrou: `bytes do manifesto` (reconstruído
    na ordem registrada, ou já estava em `dados/` com esses bytes) ou `tabela de fatores` (faltou linha; a coleta como
    veio deu a tabela versionada). Para sem gravar se faltar linha e a tabela não bater, ou se `dados/` já tiver
    outro arquivo com o nome do manifesto.
    """
    argumentos = ["--saida", str(saida)]
    for nome in (["coleta_proventos_b3", "coleta_p6"] if consultar else []) + ["achata_p6"]:
        _rodar(nome, argumentos)
    reconstrutor = _modulo("reconstroi")
    if reconstrutor.main(["--recoleta", str(saida), "--destino", str(manifesto.pasta_dados(valores))]) == 0:
        return {nome: "bytes do manifesto" for nome in fatores.arquivos_do_portal(valores)}
    return _pela_tabela_de_fatores(valores, Path(saida), reconstrutor)


def _pela_tabela_de_fatores(valores: dict, saida: Path, reconstrutor) -> dict[str, str]:
    """A coleta como veio, conferida pela tabela de fatores (V3); copiada para `dados/` só se bater."""
    pasta = manifesto.pasta_dados(valores)
    destinos = {}
    for nome_coletado, (campo, _, _) in reconstrutor.ARQUIVOS.items():
        destino = pasta / valores["dados"][campo]
        if destino.exists():
            raise RuntimeError(
                f"{destino} já existe com outros bytes; tire-o de dados/ antes de conferir a coleta nova"
            )
        destinos[nome_coletado] = destino
    codigos = fatores.ativos_ajustados(valores)
    bruto = ler_zips(
        manifesto.arquivos_cotahist(valores), codigos, valores["ativos"]["mercado"], valores["dados"]["codificacao"]
    )
    conferir(bruto)
    fatores.conferir_coleta(bruto, codigos, valores, saida / "proventos_b3.csv")
    for nome_coletado, destino in destinos.items():
        shutil.copyfile(saida / nome_coletado, destino)
    print(fatores.aviso([destino.name for destino in destinos.values()]) + f"; copiada para {pasta}")
    return {destino.name: "tabela de fatores" for destino in destinos.values()}
