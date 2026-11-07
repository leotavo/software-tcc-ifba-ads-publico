"""Medida (RF15, RF16) e escolha da configuração (RF13), a partir das previsões gravadas.

Etapa B: lê só previsões; não treina e não importa `modelos`. As acurácias ficam em fração (0 a 1); multiplicadas por
100, dão os pontos do texto. A desigualdade da regra de desfecho, em duas casas, é do pacote 11.
"""

import numpy as np
import pandas as pd

from avaliacao.estado import ALTA, BAIXA


def acuracia_balanceada(rotulo, previsao) -> float:
    """Média do acerto em cada classe ("não sobe" = 0, "sobe" = 1). Para se faltar uma das classes no rótulo."""
    rotulo = np.asarray(rotulo, dtype=int)
    previsao = np.asarray(previsao, dtype=int)
    if rotulo.shape != previsao.shape:
        raise ValueError(f"rótulo com {rotulo.shape} e previsão com {previsao.shape}")
    presentes = set(np.unique(rotulo).tolist())
    if presentes != {0, 1}:
        raise ValueError(f"acurácia balanceada indefinida: rótulos presentes {sorted(presentes)}")
    return float(np.mean([(previsao[rotulo == classe] == classe).mean() for classe in (0, 1)]))


def medida_por_estado(previsoes: pd.DataFrame, coluna_estado: str) -> dict[str, float | int]:
    """AB nos dias de alta e nos de baixa, cada uma na matriz conjunta de todos os ativo-dias do tipo, e d.

    d = AB nos dias de baixa menos AB nos dias de alta (`[medida] d`). Traz também a distância de cada AB a 50%, o
    número de ativo-dias e a taxa-base ("sobe") de cada tipo de dia, que a tabela da medida publica (RF16).
    """
    estados = set(previsoes[coluna_estado].unique())
    if not estados <= {ALTA, BAIXA}:
        raise ValueError(f"estado fora de {{alta, baixa}}: {sorted(estados - {ALTA, BAIXA})}")
    linha: dict[str, float | int] = {}
    for estado in (ALTA, BAIXA):
        parte = previsoes[previsoes[coluna_estado] == estado]
        linha[f"ab_{estado}"] = acuracia_balanceada(parte["rotulo"], parte["previsao"])
        linha[f"distancia_50_{estado}"] = linha[f"ab_{estado}"] - 0.5
        linha[f"ativo_dias_{estado}"] = len(parte)
        linha[f"taxa_base_{estado}"] = float(parte["rotulo"].mean())
    linha["d"] = linha[f"ab_{BAIXA}"] - linha[f"ab_{ALTA}"]
    return linha


def _conferir_validacoes(previsoes: pd.DataFrame, parametro: str, teste_inicio: pd.Timestamp, anos: list[int]) -> None:
    """T8 e forma: nenhuma data ou fim de rótulo no teste; cada tentativa com exatamente as validações do manifesto."""
    datas = pd.to_datetime(previsoes["data"])
    fins = pd.to_datetime(previsoes["fim_rotulo"])
    if (datas >= teste_inicio).any() or (fins >= teste_inicio).any():
        raise RuntimeError(f"previsão de validação com data ou fim de rótulo a partir de {teste_inicio.date()}")
    esperadas = {f"V{ano}" for ano in anos}
    for valor, parte in previsoes.groupby(parametro, sort=False):
        if set(parte["janela"]) != esperadas:
            raise ValueError(
                f"tentativa {valor} com validações {sorted(set(parte['janela']))}; esperado {sorted(esperadas)}"
            )


def ab_das_validacoes(previsoes: pd.DataFrame, parametro: str, teste_inicio: pd.Timestamp, anos: list[int]):
    """AB global de cada tentativa em cada validação e a média simples delas (`[selecao] ab`, RF13).

    A AB é a do ano, sobre todos os dias juntos; a média é simples entre os anos de `[periodos] validacao`. Para se
    alguma previsão ou fim de rótulo cai no período de teste (T8) ou se falta ou sobra validação.
    """
    _conferir_validacoes(previsoes, parametro, teste_inicio, anos)
    por_ano = previsoes.groupby([parametro, "janela"], sort=False).apply(
        lambda parte: acuracia_balanceada(parte["rotulo"], parte["previsao"]), include_groups=False
    )
    return por_ano.groupby(level=0, sort=False).mean().rename("ab").reset_index()


def media_dos_tipos(previsoes: pd.DataFrame, parametro: str, coluna_estado: str) -> pd.DataFrame:
    """Verificação do RF24: média das AB dos dois tipos de dia, por tentativa, na média das validações.

    Roda depois da escolha e nunca a para: se um tipo de dia fica sem uma das classes numa validação, a média dessa
    tentativa sai NaN e o motivo vai na coluna `motivo`.
    """
    linhas = []
    for valor, tentativa in previsoes.groupby(parametro, sort=False):
        medias, motivos = [], []
        for janela, parte in tentativa.groupby("janela", sort=False):
            try:
                tipos = medida_por_estado(parte, coluna_estado)
            except ValueError as erro:
                motivos.append(f"{janela}: {erro}")
                continue
            medias.append((tipos[f"ab_{ALTA}"] + tipos[f"ab_{BAIXA}"]) / 2)
        linhas.append(
            {
                parametro: valor,
                "ab_media_tipos": float(np.mean(medias)) if not motivos else float("nan"),
                "motivo": "; ".join(motivos),
            }
        )
    return pd.DataFrame(linhas)


def escolher(medias: pd.DataFrame, parametro: str, grade: list, coluna: str = "ab") -> float | None:
    """Configuração de maior média; em empate exato, a primeira na ordem da grade (`[selecao] criterio`).

    Devolve None se alguma média é NaN (só ocorre na verificação do RF24, que não decide nada).
    """
    if sorted(medias[parametro].tolist()) != sorted(grade):
        raise ValueError(f"tentativas {medias[parametro].tolist()} diferem da grade {grade}")
    ordem = medias.set_index(parametro).loc[grade, coluna]
    if ordem.isna().any():
        return None
    return grade[int(np.flatnonzero(ordem.to_numpy() == ordem.max())[0])]
