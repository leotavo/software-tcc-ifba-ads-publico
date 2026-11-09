"""T9: centragem da máquina de medida (RF31; `[t9]` do manifesto; ADR-0013, item 20 e §6e, M-3). Pacote 13.

Etapa B: lê as previsões gravadas da etapa A; não treina e não importa `modelos`. T9 confere a máquina de medida, e
não o vazamento (este fica com T3 a T8): sem informação, o intervalo da acurácia balanceada tem de conter 50%.

- Entram só as previsões de `[t9] ativo` x `[t9] modelo` (LREN3 x logística), com o valor escolhido na etapa A.
- Em cada janela de teste, os rótulos são permutados em blocos de `[t9] blocos` datas seguidas, na ordem das datas, o
  último truncado: a ordem dos blocos é sorteada, os rótulos de cada bloco ficam juntos e na ordem, e voltam às datas
  da janela, na ordem. Previsão, escore e tipo de dia ficam com a data. A permutação preserva a janela, o número de
  "sobe" de cada janela e a estrutura temporal dentro de cada bloco; quebra o vínculo entre previsão e rótulo dentro da
  janela. As janelas são percorridas na ordem do tempo (primeira data; o nome desempata).
- **Escolha deste pacote:** um gerador `[intervalo] gerador` com `[t9] semente`, consumido janela a janela (uma
  `permutation` por janela). É outra instância, separada da dos modelos e da do sorteio dos blocos do intervalo; como
  as duas sementes são 0, as duas sequências de bits são iguais: a do T9 consome 22 permutações, e só a primeira
  réplica do intervalo pode compartilhar bits com ela (efeito medido menor que 1e-5 ponto percentual; crítica do
  pacote 13, A6).
- Sobre as previsões permutadas, a mesma máquina e o mesmo nível do estudo: `intervalo.intervalos`, com o bloco, o B,
  o nível, o gerador e a semente do `[intervalo]`.
- **Escolha deste pacote para "o intervalo da AB":** os dois intervalos de AB do estudo, o dos dias de alta e o dos dias
  de baixa; T9 passa se os dois contêm 50%. A comparação é pelo valor publicado, como na regra do desfecho
  (`desfecho.publicado`): contém se o limite inferior publicado não passa de 50,00 e o superior não fica abaixo dele
  (o complemento exato de "inteiro acima" e de "inteiro abaixo", desigualdades estritas). O intervalo de d sai como
  leitura, frente a 0, fora do critério.
- **Centro do nulo (decisão do autor de 09/11, crítica do pacote 13, A1):** a permutação dentro da janela preserva a
  taxa de "sobe" de cada janela, e a associação entre janelas da taxa de "sobe" com a taxa prevista fica no nulo; o
  centro dele pode não ser 50%. Publica-se a média das AB das previsões permutadas em `SORTEIOS_NULO` sorteios da mesma
  permutação, com um gerador novo na mesma semente (só estimativas, sem intervalo; o primeiro sorteio é o do T9). O
  resultado do T9 é o do primeiro sorteio; outro sorteio pode dar outro resultado. O critério não muda.
- **Resolução (crítica do pacote 13, A2):** por medida, a folga de cada limite publicado até a referência: um viés da
  máquina para cima maior que `folga_inferior_pp`, ou para baixo maior que `folga_superior_pp`, faria o intervalo
  excluir a referência; menores passam.
- Não é teste de vazamento (RNF2): se T9 falhar, a etapa B não para; `t9.csv` (coluna `resultado`), o relatório, a
  saída do comando e a célula do desfecho na tabela da medida (marca `MARCAS`) dizem "falhou". Sem limites (todas as
  réplicas descartadas), o resultado é "nao avaliavel".
"""

from decimal import Decimal

import numpy as np
import pandas as pd

from avaliacao import desfecho, intervalo
from avaliacao.estado import ALTA, BAIXA
from avaliacao.medida import contagens_por_semente

CRITERIO = "intervalo da AB com rotulos permutados em blocos contem 50%"
PERMUTA = "rotulos do teste, em blocos, dentro de cada janela"
NO_CRITERIO = (f"ab_{ALTA}", f"ab_{BAIXA}")
PASSOU, FALHOU, NAO_AVALIAVEL = "passou", "falhou", "nao avaliavel"
MARCAS = {FALHOU: " [T9: falhou]", NAO_AVALIAVEL: " [T9: não avaliável]"}  # crítica do pacote 13, A4
SORTEIOS_NULO = 1000  # escolha deste pacote, fora do manifesto: só descreve o nulo, não decide (A1)


def conferir_t9(valores: dict) -> None:
    """Para se `[t9]` não descrever o teste implementado aqui: critério e permuta com o texto implementado, ativo do
    manifesto, modelo da grade e sem sementes de treino, bloco inteiro positivo, semente inteira não negativa e o
    gerador do `[intervalo]` (crítica do pacote 13, A5)."""
    t9 = valores["t9"]
    if t9["criterio"] != CRITERIO:
        raise ValueError(f"[t9] criterio {t9['criterio']!r} fora do implementado ({CRITERIO!r})")
    if t9["permuta"] != PERMUTA:
        raise ValueError(f"[t9] permuta {t9['permuta']!r} fora da implementada ({PERMUTA!r})")
    if t9["ativo"] not in valores["ativos"]["codigos"]:
        raise ValueError(f"[t9] ativo {t9['ativo']!r} fora de [ativos] codigos")
    if t9["modelo"] not in valores["grade"]:
        raise ValueError(f"[t9] modelo {t9['modelo']!r} fora de [grade]")
    if t9["modelo"] in valores["sementes"]["aplica_a"]:
        raise ValueError(f"[t9] modelo {t9['modelo']!r} com sementes de treino; o T9 é de uma execução")
    if type(t9["blocos"]) is not int or t9["blocos"] < 1:
        raise ValueError(f"[t9] blocos {t9['blocos']!r}: inteiro positivo")
    if type(t9["semente"]) is not int or t9["semente"] < 0:
        raise ValueError(f"[t9] semente {t9['semente']!r}: inteiro não negativo")
    if valores["intervalo"]["gerador"] != "numpy.random.default_rng":
        raise ValueError(f"[t9] gerador do [intervalo] {valores['intervalo']['gerador']!r} fora do implementado")


def _ordenar(previsoes: pd.DataFrame) -> pd.DataFrame:
    """Linhas na ordem das janelas no tempo (primeira data; o nome desempata) e das datas; para com data repetida."""
    primeira = previsoes.groupby("janela")["data"].transform("min")
    ordenadas = previsoes.assign(_primeira=primeira).sort_values(["_primeira", "janela", "data"], kind="stable")
    ordenadas = ordenadas.drop(columns="_primeira").reset_index(drop=True)
    repetidas = ordenadas.duplicated(["janela", "data"])
    if repetidas.any():
        janela = ordenadas.loc[repetidas, "janela"].iloc[0]
        raise ValueError(f"{janela}: data repetida; T9 recebe um ativo e uma execução")
    return ordenadas


def _origens(tamanhos_das_janelas: list[int], blocos: int, gerador: np.random.Generator) -> np.ndarray:
    """De que posição vem o rótulo de cada posição (janelas e datas em ordem): uma `permutation` por janela."""
    origens, base = [], 0
    for n in tamanhos_das_janelas:
        limites = np.cumsum([0, *intervalo.tamanhos_dos_blocos(n, blocos)])  # para com menos que um bloco
        ordem = gerador.permutation(len(limites) - 1)
        origens.append(base + np.concatenate([np.arange(limites[b], limites[b + 1]) for b in ordem]))
        base += n
    return np.concatenate(origens)


def permutar_em_blocos(previsoes: pd.DataFrame, blocos: int, gerador: np.random.Generator) -> pd.DataFrame:
    """Rótulos permutados em blocos de `blocos` datas seguidas dentro de cada janela; o resto da linha fica com a data.

    `previsoes` traz uma linha por data em cada janela (um ativo, uma execução). Devolve as linhas na ordem das janelas
    no tempo e das datas.
    """
    ordenadas = _ordenar(previsoes)
    tamanhos = ordenadas.groupby("janela", sort=False).size().tolist()  # na ordem de `_ordenar`
    return ordenadas.assign(rotulo=ordenadas["rotulo"].to_numpy()[_origens(tamanhos, blocos, gerador)])


def _ab(previsao: np.ndarray, rotulo: np.ndarray, dia: np.ndarray) -> float:
    taxas = []
    for classe in (0, 1):
        linhas = dia & (rotulo == classe)
        taxas.append((previsao[linhas] == classe).mean() if linhas.any() else np.nan)
    return float(np.mean(taxas))


def centro_do_nulo(
    previsoes: pd.DataFrame, coluna_estado: str, blocos: int, semente: int, sorteios: int = SORTEIOS_NULO
) -> dict[str, float]:
    """Média de AB-alta, AB-baixa e d das previsões permutadas em `sorteios` sorteios (só estimativas; A1).

    Gerador novo na semente do T9, consumido como em `permutar_em_blocos`: o primeiro sorteio é o do T9. Sorteio com
    um tipo de dia sem uma das classes fica fora da média daquela medida.
    """
    ordenadas = _ordenar(previsoes)
    tamanhos = ordenadas.groupby("janela", sort=False).size().tolist()
    previsao, rotulo = ordenadas["previsao"].to_numpy(), ordenadas["rotulo"].to_numpy()
    alta, baixa = (ordenadas[coluna_estado] == ALTA).to_numpy(), (ordenadas[coluna_estado] == BAIXA).to_numpy()
    gerador = np.random.default_rng(semente)
    valores = np.empty((sorteios, 3))
    for k in range(sorteios):
        permutado = rotulo[_origens(tamanhos, blocos, gerador)]
        valores[k, :2] = _ab(previsao, permutado, alta), _ab(previsao, permutado, baixa)
    valores[:, 2] = valores[:, 1] - valores[:, 0]
    return dict(zip(intervalo.MEDIDAS, (float(np.nanmean(valores[:, i])) for i in range(3)), strict=True))


def _contem(inferior: float, superior: float, referencia: float) -> str:
    """Se o intervalo publicado contém a referência, em pontos: "sim" ou "nao"; vazio sem limites."""
    if np.isnan(inferior) or np.isnan(superior):
        return ""
    ponto = Decimal(repr(float(referencia)))
    contido = not desfecho.publicado(inferior) > ponto and not desfecho.publicado(superior) < ponto
    return "sim" if contido else "nao"


def _folgas(inferior: float, superior: float, referencia: float) -> tuple[str, str]:
    """Distância de cada limite publicado à referência, em pontos (negativa se o limite já a deixa de fora; A2)."""
    if np.isnan(inferior) or np.isnan(superior):
        return "", ""
    ponto = Decimal(repr(float(referencia)))
    return str(ponto - desfecho.publicado(inferior)), str(desfecho.publicado(superior) - ponto)


def t9(
    teste: pd.DataFrame, valores: dict, coluna_estado: str, *, sorteios: int = SORTEIOS_NULO
) -> tuple[pd.DataFrame, str]:
    """T9 sobre as previsões de teste da etapa A (RF31). Devolve a tabela e o resultado (`passou`, `falhou` ou
    `nao avaliavel`).

    A tabela tem uma linha por medida (AB-alta, AB-baixa e d) das previsões permutadas: estimativa e limites em fração,
    sem arredondar, os limites publicados em pontos, a referência (50 nas AB, 0 em d), se a contém, se a medida entra no
    critério, o resultado (o mesmo nas três linhas), as folgas até a referência (A2), o centro do nulo e o número de
    sorteios (A1), réplicas válidas e descarte, mais o ativo, o modelo, o valor, as janelas, as datas, o bloco e a
    semente da permutação, e o bloco e o B do intervalo. `sorteios` só existe para os testes.
    """
    conferir_t9(valores)
    config = valores["t9"]
    parte = teste[(teste["modelo"] == config["modelo"]) & (teste["ativo"] == config["ativo"])]
    if parte.empty:
        raise ValueError(f"T9: nenhuma previsão de {config['ativo']} x {config['modelo']}")
    if parte["valor"].astype(str).nunique() != 1:
        raise ValueError("T9: mais de um valor do modelo nas previsões")
    if parte["semente"].notna().any():
        raise ValueError(f"T9: {config['modelo']} com semente; o teste é de uma execução")
    gerador = np.random.default_rng(config["semente"])  # separado do dos modelos e do sorteio do intervalo
    permutadas = permutar_em_blocos(parte, config["blocos"], gerador)
    tabela, replicas = intervalo.intervalos(contagens_por_semente(permutadas, coluna_estado), valores)
    centro = centro_do_nulo(parte, coluna_estado, config["blocos"], config["semente"], sorteios)
    acaso = float(valores["desfecho"]["acaso"])
    linhas = []
    for linha in tabela.itertuples(index=False):
        referencia = acaso if linha.medida in NO_CRITERIO else 0.0
        folga_inferior, folga_superior = _folgas(linha.inferior, linha.superior, referencia)
        linhas.append(
            {
                "ativo": config["ativo"],
                "modelo": config["modelo"],
                "valor": parte["valor"].iloc[0],
                "janelas": permutadas["janela"].nunique(),
                "datas": len(permutadas),
                "blocos_permuta": config["blocos"],
                "semente_permuta": config["semente"],
                "medida": linha.medida,
                "estimativa": linha.estimativa,
                "inferior": linha.inferior,
                "superior": linha.superior,
                "publicado": desfecho.limites_publicados(linha.inferior, linha.superior),
                "referencia_pp": f"{referencia:.2f}",
                "contem_referencia": _contem(linha.inferior, linha.superior, referencia),
                "no_criterio": "sim" if linha.medida in NO_CRITERIO else "nao",
                "folga_inferior_pp": folga_inferior,
                "folga_superior_pp": folga_superior,
                "centro_nulo": centro[linha.medida],
                "sorteios_nulo": sorteios,
                "blocos_intervalo": linha.blocos,
                "B": linha.B,
                "validas": linha.validas,
                "taxa_descarte": float(replicas["taxa_descarte"].iloc[0]),
            }
        )
    resultado_t9 = pd.DataFrame(linhas)
    criterio = resultado_t9.loc[resultado_t9["no_criterio"] == "sim", "contem_referencia"]
    if (criterio == "").any():
        resultado = NAO_AVALIAVEL
    else:
        resultado = PASSOU if (criterio == "sim").all() else FALHOU
    resultado_t9.insert(resultado_t9.columns.get_loc("no_criterio") + 1, "resultado", resultado)
    return resultado_t9, resultado
