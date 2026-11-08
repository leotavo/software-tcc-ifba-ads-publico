"""Partição no tempo: treino que cresce, testes semestrais e validações anuais, com purga pelo fim do rótulo."""

from collections.abc import Iterable

import pandas as pd

Corte = tuple[pd.Timestamp, pd.Timestamp]


def janelas_de_teste(ano_inicio: int, ano_fim: int, meses: int) -> list[Corte]:
    """Janelas consecutivas de `meses` meses, de 1º de janeiro de `ano_inicio` a 31 de dezembro de `ano_fim`."""
    inicios = pd.date_range(f"{ano_inicio}-01-01", f"{ano_fim}-12-31", freq=f"{meses}MS")
    return [(i, i + pd.DateOffset(months=meses) - pd.Timedelta(days=1)) for i in inicios]


def origens_de_validacao(anos: Iterable[int]) -> list[Corte]:
    """Um corte por ano de validação, de 1º de janeiro a 31 de dezembro."""
    return [(pd.Timestamp(f"{ano}-01-01"), pd.Timestamp(f"{ano}-12-31")) for ano in anos]


def particionar(
    painel: pd.DataFrame,
    inicio: pd.Timestamp,
    fim: pd.Timestamp,
    *,
    limite_rotulo: pd.Timestamp | None,
) -> tuple[pd.Index, pd.Index]:
    """Índices de treino e de avaliação de um corte, só por data e purga.

    Treino: dias antes de `inicio` cujo fim de rótulo também vem antes de `inicio` (purga); dia sem fim de rótulo
    nunca passa nessa comparação. Avaliação: dias entre `inicio` e `fim`; na validação, só os de fim de rótulo antes
    de `limite_rotulo`, para a seleção não ler preços do período de teste. `limite_rotulo` é obrigatório e nomeado
    (pacote 7, Codex §12): chamada sem ele é erro; `None` só nas janelas de teste, e quem decide o valor é o
    orquestrador (`execucao.limite_do_corte`), com o do manifesto. Que linhas entram de fato no treino e na
    avaliação é decisão de `modelos.linhas_elegiveis`, a única regra de elegibilidade. Treino vazio para a execução:
    é erro de dados ou de corte, e um modelo sem treino não tem previsão a dar.
    """
    fim_rotulo = painel["fim_rotulo"]
    treino = painel.index[(painel["data"] < inicio) & (fim_rotulo < inicio)]
    if treino.empty:
        raise ValueError(f"treino vazio no corte que começa em {inicio.date()}")
    avaliacao = painel["data"].between(inicio, fim)
    if limite_rotulo is not None:
        avaliacao &= fim_rotulo < limite_rotulo
    conferir_sem_vazamento(painel, treino, inicio)
    return treino, painel.index[avaliacao]


def conferir_sem_vazamento(painel: pd.DataFrame, treino: pd.Index, inicio: pd.Timestamp) -> None:
    """Para a execução se algum rótulo do treino termina no período avaliado: é erro de código."""
    maior = painel.loc[treino, "fim_rotulo"].max()
    if pd.notna(maior) and maior >= inicio:
        raise RuntimeError(f"vazamento: fim de rótulo {maior.date()} no treino; a avaliação começa em {inicio.date()}")
