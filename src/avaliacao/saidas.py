"""Saídas da execução (RF16, RF29, RF30): tabela da medida, relatórios e lista de SHA-256 dos arquivos gravados.

Etapa B: recebe números já calculados; não treina e não importa `modelos`.
"""

import hashlib
from pathlib import Path

import pandas as pd

# Colunas da tabela da medida (RF16, `3-1-desenho.tex`). Intervalos, descarte e desfecho são da Fase 3 (pacotes 10
# e 11) e saem vazios até lá; amplitude e DP de d entre sementes só existem para árvore e Random Forest (RF14) e saem
# vazios nos outros modelos.
COLUNAS_TABELA = [
    "modelo",
    "ativos",
    "configuracao",
    "ab_alta",
    "ab_baixa",
    "distancia_50_alta",
    "distancia_50_baixa",
    "d",
    "d_amplitude_sementes",
    "d_dp_sementes",
    "intervalo_ab_alta",
    "intervalo_ab_baixa",
    "intervalo_d",
    "descarte",
    "desfecho",
    "ativo_dias_alta",
    "ativo_dias_baixa",
    "taxa_base_alta",
    "taxa_base_baixa",
]
PENDENTES = ["intervalo_ab_alta", "intervalo_ab_baixa", "intervalo_d", "descarte", "desfecho"]
SO_COM_SEMENTES = ["d_amplitude_sementes", "d_dp_sementes"]


def tabela_medida(linhas: list[dict]) -> pd.DataFrame:
    """Uma linha por modelo; para se faltar alguma coluna calculada ou sobrar alguma desconhecida."""
    tabela = pd.DataFrame([{**dict.fromkeys(PENDENTES + SO_COM_SEMENTES, ""), **linha} for linha in linhas])
    if sorted(tabela.columns) != sorted(COLUNAS_TABELA):
        raise ValueError(f"colunas da tabela {sorted(tabela.columns)}; esperado {sorted(COLUNAS_TABELA)}")
    return tabela[COLUNAS_TABELA]


def sha256_dos_arquivos(pasta: Path) -> str:
    """Conteúdo de um `SHA256SUMS`: uma linha por arquivo da pasta e das subpastas (caminho relativo), em ordem.

    Numa pasta sem subpastas, o caminho relativo é o nome e a saída é a de antes; a Fase 2 grava a seleção da Fase 1 em
    `fase1/` (ADR-0015).
    """
    return "".join(
        f"{hashlib.sha256(caminho.read_bytes()).hexdigest()}  {caminho.relative_to(pasta).as_posix()}\n"
        for caminho in sorted(pasta.rglob("*"))
        if caminho.is_file() and caminho != pasta / "SHA256SUMS"
    )


def relatorio(campos: dict) -> str:
    """Relatório da execução (RF29): *commit*, *tag*, versões, tempo, máquina, tentativas, o que ficou de fora."""
    medida, parametro = campos["medida"], campos["parametro"]
    linhas = [
        f"# Relatório da execução — fase {campos['fase']}",
        "",
        "## Identificação",
        "",
        f"- *Commit*: `{campos['commit']}`",
        f"- *Tag* do manifesto: `{campos['tag']}` (objeto `{campos['tag_objeto']}`)",
        f"- Comando: `{campos['comando']}`",
        f"- Início: {campos['inicio']}; fim: {campos['fim']}; duração: {campos['duracao']}",
        f"- Máquina: {campos['maquina']}",
        f"- Versões: {campos['versoes']}",
        f"- SHA-256 de `eventos.csv`: `{campos['eventos_sha256']}`",
        f"- SHA-256 de `proventos_b3.csv`: `{campos['proventos_sha256']}`",
        "",
        "## Escolha da configuração (RF13, RF30)",
        "",
        f"Tentativas avaliadas nesta fase: {campos['tentativas']} ({campos['modelo']}, {parametro} da grade).",
        f"Escolhida: {parametro} = {campos['escolha']}, pela maior média simples da AB global de 2013 e 2014.",
        f"Pela média das AB de cada tipo de dia, a escolha seria {parametro} = {campos['escolha_tipos']}.",
        "",
        campos["selecao_md"],
        "",
        "## Medida no teste (RF15)",
        "",
        f"Ativos: {campos['ativos']}. Janelas: {campos['janelas']}. Ativo-dias previstos: {campos['linhas_teste']}.",
        f"AB nos dias de alta: {medida['ab_alta']:.4f}; nos de baixa: {medida['ab_baixa']:.4f}; "
        f"d = {medida['d']:+.4f}.",
        f"Ativo-dias: {medida['ativo_dias_alta']} de alta e {medida['ativo_dias_baixa']} de baixa; taxa-base de "
        f'"sobe": {medida["taxa_base_alta"]:.4f} e {medida["taxa_base_baixa"]:.4f}.',
        "",
        "## Alarme de saltos (RF05)",
        "",
        f"Dias marcados em `saltos-marcados.csv`: {campos['saltos_marcados']} (ativo e BOVA11; conferir à mão).",
        "",
        "## Linhas de aquecimento fora (RF12)",
        "",
        "Por corte, treino/avaliação: "
        + "; ".join(f"{j}={n['treino']}/{n['avaliacao']}" for j, n in campos["aquecimento"].items()),
        "",
        "## O que ficou de fora nesta fase",
        "",
        *(f"- {item}" for item in campos["fora"]),
        "",
        "## Vieses não testados",
        "",
        *(f"- {item}" for item in campos["vieses"]),
        "",
    ]
    return "\n".join(linhas)


def relatorio_fase_2(campos: dict) -> str:
    """Relatório da execução completa da Fase 2 (RF29, RF30).

    Identificação, seleção conferida contra a *tag*, tabela da medida sem intervalo, verificações descritivas, alarme,
    aquecimento, o que ficou de fora e vieses não testados.
    """
    fase = campos.get("fase", 2)
    linhas = [
        f"# Relatório da execução — fase {fase}",
        "",
        "## Identificação",
        "",
        f"- *Commit*: `{campos['commit']}`",
        f"- *Tag* do manifesto: `{campos['tag']}` (objeto `{campos['tag_objeto']}`)",
        f"- Comando: `{campos['comando']}`",
        f"- Início: {campos['inicio']}; fim: {campos['fim']}; duração: {campos['duracao']}",
        f"- Máquina: {campos['maquina']}",
        f"- Versões: {campos['versoes']}",
        f"- SHA-256 de `eventos.csv`: `{campos['eventos_sha256']}`",
        f"- SHA-256 de `proventos_b3.csv`: `{campos['proventos_sha256']}`",
        "",
        "## Escolha das configurações (RF13, RF24, RF30)",
        "",
        f"Tentativas avaliadas: {campos['tentativas']}, contadas nas previsões das validações de 2013 e 2014.",
        "A seleção foi refeita na etapa A e conferida contra a registrada na *tag* (valor de cada modelo,",
        "`selecao.csv`, matriz de atributos e tentativas). `escolhida_tipos` diz o que a média das AB de cada tipo",
        "de dia escolheria (RF24).",
        "",
        campos["selecao_md"],
        "",
        "## Medida no teste, com intervalo (RF14 a RF16, RF19)"
        if fase == 3
        else "## Medida no teste, sem intervalo (RF14 a RF16)",
        "",
        f"Ativos: {campos['ativos']}. Janelas: {campos['janelas']}. Linhas de previsão por modelo (árvore e RF com uma",
        "linha por semente): " + "; ".join(f"{m} {n}" for m, n in campos["linhas_teste"].items()) + ".",
        "AB e d de árvore e RF são a média dos valores das dez sementes; amplitude e desvio-padrão amostral",
        "(`ddof=1`) de d descrevem essas dez execuções e não são erro-padrão.",
        "",
        campos["tabela_md"],
        "",
        *_secao_intervalos(campos),
        "## Verificações descritivas, fora dos 12 intervalos (RF23, RF24, RF39, RF40"
        + (", RF25, RF26)" if fase == 3 else ")"),
        "",
        campos["verificacoes_md"],
        "",
        "Tabela por ativo (RF17), nota de precisão e *recall* (RF18) e AB por janela (RF27) estão nos CSV da pasta.",
        "",
        "## Alarme de saltos (RF05)",
        "",
        f"Dias marcados em `saltos-marcados.csv`: {campos['saltos_marcados']} (os sete ativos, cada um na",
        "própria série; conferir à mão).",
        "",
        "## Proventos listados (`[eventos] tipos_listados`)",
        "",
        f"Datas tratadas como dividendo sem conferência no RI: {campos['listados']} (`proventos-listados.csv`).",
        "",
        campos["listados_md"],
        "",
        "## Linhas de aquecimento fora (RF12)",
        "",
        "Por corte, treino/avaliação: "
        + "; ".join(f"{j}={n['treino']}/{n['avaliacao']}" for j, n in campos["aquecimento"].items()),
        "",
        "## O que ficou de fora nesta fase",
        "",
        *(f"- {item}" for item in campos["fora"]),
        "",
        "## Vieses não testados",
        "",
        *(f"- {item}" for item in campos["vieses"]),
        "",
    ]
    return "\n".join(linhas)


def _secao_t9(campos: dict) -> list[str]:
    """Seção do T9 (RF31; pacote 13): a permutação, o critério, o resultado e a tabela de `t9.csv`."""
    t9 = campos["t9_config"]
    return [
        "## T9: centragem da máquina de medida (RF31)",
        "",
        f"Nas previsões de {t9['ativo']} x {t9['modelo']}, os rótulos do teste são permutados em blocos de",
        f"{t9['blocos']} datas seguidas dentro de cada janela (o último bloco truncado), com",
        f"`numpy.random.default_rng({t9['semente']})`, consumido janela a janela (uma instância só do T9; com a",
        "mesma semente do `[intervalo]`, a sequência de bits é a mesma, e só a primeira réplica do intervalo pode",
        "compartilhar bits com a permutação: efeito medido menor que 1e-5 ponto percentual, crítica do pacote 13, A6);",
        "previsão e tipo de dia ficam com a data. Sobre essas previsões, a mesma máquina e o mesmo nível dos 12",
        "intervalos (bloco, B, quantis e semente do `[intervalo]`). Critério (`[t9] criterio`): os intervalos de",
        "AB-alta e de AB-baixa contêm 50%, pelo valor publicado (o inferior não passa de 50,00 e o superior não fica",
        "abaixo dele); o de d sai como leitura, frente a 0. T9 confere a centragem da medida, e não o vazamento: se",
        "falhar, a etapa B não para, e a célula do desfecho na tabela da medida leva a marca.",
        f"**Resultado: {campos['t9_resultado']}.** Execução: {campos['t9_execucao']}. Os limites, em fração e sem",
        "arredondar, estão em `t9.csv`.",
        "",
        "**Centro do nulo (decisão do autor de 09/11, crítica do pacote 13, A1).** A permutação dentro da janela",
        'preserva a taxa de "sobe" de cada janela; a associação entre janelas da taxa de "sobe" com a taxa prevista',
        "fica no nulo, cujo centro pode não ser 50%. Média das AB das previsões permutadas, com a mesma permutação e",
        f"a mesma semente (o primeiro sorteio é o do T9; só estimativas): {campos['t9_centro']}. O resultado acima é",
        "o do primeiro sorteio; outro sorteio pode dar outro resultado. O critério não muda.",
        "",
        "**Resolução (crítica do pacote 13, A2).** Um viés da máquina maior que a folga de um limite publicado até",
        "50 faria o intervalo excluir 50; menores passam. Folgas em pontos percentuais:",
        f"{campos['t9_folgas']}. O T9 roda num ativo só, com intervalos mais largos que os dos sete ativos.",
        "",
        campos["t9_md"],
        "",
    ]


def _secao_intervalos(campos: dict) -> list[str]:
    """Seção da Fase 3: os 12 intervalos, o descarte e a menor contagem (pacote 10), as retiradas (pacote 12) e o
    desfecho (pacote 11); vazia na Fase 2."""
    if campos.get("fase", 2) != 3:
        return []
    return [
        "## Intervalos por blocos de datas (RF19, RF20, RF35, RF38, RF42)",
        "",
        f"Percentis das réplicas válidas, {campos['intervalo_nivel']}. Um sorteio de blocos por réplica, comum aos",
        "quatro modelos e às sementes; em árvore e RF, a AB de cada réplica é a média das AB por semente. Réplica com",
        "um tipo de dia sem uma das classes é descartada e contada. `media_menos_razao_max` confere, nas réplicas,",
        "que a média das AB por semente iguala a razão das somas (mesmas linhas em toda semente). Execução:",
        f"{campos['intervalo_execucao']}.",
        "",
        "Os limites são de Monte Carlo: com outra semente do sorteio, variam por volta de 0,07 ponto percentual",
        '(crítica do pacote 10, A3), menos que a segunda casa decimal em pontos. O "percentil 0,21" do texto é o',
        "arredondamento de 0,05/24 = 0,2083%, o valor usado.",
        "",
        campos["intervalos_md"],
        "",
        campos["replicas_md"],
        "",
        *_secao_t9(campos),
        "## Teste de estabilidade no tempo (RF21, RF37)",
        "",
        "O intervalo de d de cada modelo é recalculado 11 vezes, cada vez sem as datas de um ano de 2015 a 2025,",
        "no mesmo nível, com o mesmo B e o mesmo bloco, e com o gerador reiniciado na semente do intervalo a cada",
        "retirada. As datas que ficam formam a série colada (`segmentos`: datas antes e depois do ano tirado); os",
        f"blocos não cruzam a emenda: só começam em datas com {campos['blocos'] - 1} datas depois delas no mesmo",
        "segmento (ADR-0013, §6e, auditoria externa de 03/11, item (a); o texto de `[estabilidade] emenda` é o do",
        'acréscimo M-4, de 02/11, congelado pela *tag*, e se lê como "blocos dentro de cada segmento", por decisão',
        "do autor de 09/11). Retirada que deixa um tipo de dia sem uma das classes é ignorada e listada (RF37);",
        "extensão fora do texto: retirada com as duas classes, mas sem réplica válida, também. O RF37 sozinho ignora",
        "no máximo 3 das 11 retiradas; a lista vazia só vem da extensão. A categoria de cada retirada vem do valor",
        "publicado, com as quatro categorias de `[estabilidade]` (a direção conta); `muda_categoria` compara com a do",
        "intervalo completo. A mudança só rebaixa o desfecho do passo 3; nos outros passos, a linha é leitura.",
        "**Unidades de `retiradas.csv`:** `estimativa_d`, `inferior_d` e `superior_d` em fração, sem arredondar;",
        "`d_publicado`, `largura_pp` e `largura_completo_pp` em pontos percentuais com duas casas; a largura é a",
        "diferença dos limites publicados (não o arredondamento da diferença em fração); `largura_razao` é a largura",
        f"sobre a do completo, duas casas, ao par. Execução: {campos['retiradas_execucao']}.",
        "",
        campos["retiradas_md"],
        "",
        "## Desfecho (RF22, RF36)",
        "",
        "Regra de `3-1-desenho.tex`, por modelo; entre os passos que decidem, vale o primeiro: (1) tipo de dia sem as",
        "duas classes no teste; (2) nenhum intervalo de AB inteiro acima de 50%; (3) o intervalo de d frente a ±10",
        "pontos, com a direção da assimetria; (4) o teste de estabilidade rebaixa o desfecho do passo 3. Cada limite é",
        "comparado pelo valor publicado: `Decimal(repr(float(x))) * 100`, duas casas, arredondamento ao par,",
        "desigualdade estrita (tocar nunca conta como ultrapassar). **Unidades da tabela da medida:** AB, distância a",
        "50% e d em fração; os três intervalos em pontos percentuais com duas casas, o valor que a regra compara;",
        "`intervalos.csv` traz os limites em fração, sem arredondar. **Passo 4:** a coluna `estabilidade` conta as",
        "retiradas válidas que mudam a categoria de d e as ignoradas. Sem nenhuma retirada válida (todas ignoradas), o",
        'desfecho do passo 3 fica, com a estabilidade "nao avaliavel" e a marca "[estabilidade não avaliável]" na',
        'célula; com alguma ignorada, mas não todas, a célula diz "[k de 11 retiradas válidas]". Passo `1b`',
        "(extensão fora do texto): o teste tem as duas classes, mas todas as réplicas foram descartadas; sem",
        'intervalo, o desfecho é "não estimável".',
        "",
        campos["desfechos_md"],
        "",
        *_secao_sensibilidade(campos),
    ]


def _secao_sensibilidade(campos: dict) -> list[str]:
    """Seção das verificações do pacote 14 (RF25, RF26): regras de estado alternativas, blocos de sensibilidade e
    episódios. São leituras: não mudam os 12 intervalos nem o desfecho."""
    blocos, media = campos["sensibilidade_blocos"], campos["sensibilidade_media"]
    alternativas = " e ".join(str(n) for n in campos["sensibilidade_alternativas"])
    return [
        "## Verificações de sensibilidade, fora dos 12 intervalos (RF25, RF26)",
        "",
        "**Regras de estado alternativas (RF25).** As mesmas previsões, reclassificadas pelas médias de",
        f"{alternativas} fechamentos (as colunas `estado_<n>` gravadas na etapa A); só o número de fechamentos muda.",
        f"Dá só o valor de d em cada regra, sem intervalo, com o sinal dele e o da média de {media}; em árvore e RF, a",
        "média das sementes. O sinal é o do valor sem arredondar, como a tabela da medida imprime d; d indefinido em",
        'qualquer das duas regras dá "sinal indefinido" (crítica do pacote 14, A4). Datas, ativo-dias de cada tipo e',
        "datas que mudam de tipo estão nas linhas RF25 de `verificacoes.csv`.",
        "",
        campos["sensibilidade_rf25_md"],
        "",
        f"**Blocos de {blocos} (RF26).** Os três intervalos de cada modelo com a mesma máquina dos 12 (B, nível,",
        f"quantil e semente do `[intervalo]`), só com o bloco de {blocos} datas; o desfecho segue os blocos de",
        f'{campos["blocos"]}. "A categoria" é o desfecho dos passos 1 a 3 da regra, com a direção da assimetria,',
        "pelo valor publicado (decisão do autor de 09/11, crítica do pacote 14, A2; ADR-0013, §6e): a categoria do",
        "intervalo de d só conta quando o passo 3 decide, e sai como leitura nos dois blocos; o teste de estabilidade",
        "é dos blocos de 10 e não se refaz. Se a categoria muda, a célula do desfecho na tabela da medida leva",
        f'"[blocos de {blocos}: <desfecho com {blocos}>]" (nota obrigatória), antes da marca do T9; `desfechos.csv`',
        "não muda. As larguras de d (pontos, diferença dos limites publicados) mostram",
        "quanto o intervalo depende do tamanho do bloco. Limites em fração, sem arredondar, em",
        f"`{campos['sensibilidade_arquivo']}`. Execução: {campos['sensibilidade_execucao']}.",
        "",
        campos["sensibilidade_comparacao_md"],
        "",
        f"**Episódios (RF26).** Sequências de datas de teste seguidas no mesmo tipo de dia, na média de {media}, na",
        "ordem das datas de teste (a série que os blocos sorteiam; lacuna de calendário não separa sequências);",
        f"`com_bloco` e `com_bloco_sensibilidade` contam as de {campos['sensibilidade_blocos_principal']} e de",
        f"{blocos} datas ou mais (as que um bloco cobre inteiras; crítica do pacote 14, A7); `longos`, as de",
        f"{campos['sensibilidade_longo']} ou mais.",
        "",
        campos["sensibilidade_episodios_md"],
        "",
    ]
