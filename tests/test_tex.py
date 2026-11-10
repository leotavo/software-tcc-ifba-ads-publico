"""As duas tabelas do texto em LaTeX (RF16, RF17; pacote 15 e a crítica dele, A6). Esperados escritos à mão."""

import math

import pandas as pd
import pytest

from avaliacao import saidas


@pytest.mark.rf("RF16")
@pytest.mark.parametrize(
    "valor, impresso",
    [
        (0.5310241169130707, "53{,}10"),
        (0.12345, "12{,}34"),  # 12,345 ao par: o 4 fica
        (0.12335, "12{,}34"),  # 12,335 ao par: o 3 sobe
        (-0.00004, "0{,}00"),  # "-0,00" sai sem sinal
        (-0.019903845916252605, "$-$1{,}99"),  # sinal de menos, não hífen
        (0.0, "0{,}00"),
        ("", "--"),
        (math.nan, "--"),
    ],
)
def test_pontos_com_duas_casas_ao_par_virgula_e_sinal_de_menos(valor, impresso):
    assert saidas.tex_pontos(valor) == impresso


@pytest.mark.rf("RF16")
def test_intervalo_milhar_desfecho_e_escape():
    assert saidas.tex_intervalo("-6.56;2.23") == "[$-$6{,}56; 2{,}23]"
    assert saidas.tex_intervalo("-0.00;0.15") == "[$-$0{,}00; 0{,}15]"  # o texto da tabela já vem publicado
    assert saidas.tex_intervalo("") == "--"
    assert saidas.tex_milhar(13230) == "13.230" and saidas.tex_milhar(834) == "834"
    assert saidas.tex_milhar(100000) == "100.000"
    assert saidas.tex_desfecho("inconclusivo frente a margem [blocos de 20: nao estimavel]") == (
        "inconclusivo frente à margem [blocos de 20: não estimável]"
    )
    assert saidas.tex_desfecho("acerto acima do acaso nao demonstrado [T9: falhou]") == (
        "acerto acima do acaso não demonstrado [T9: falhou]"
    )
    assert saidas.tex_escapado("a_b & 50% {x} #1 $ ~^\\") == (
        r"a\_b \& 50\% \{x\} \#1 \$ \textasciitilde{}\textasciicircum{}\textbackslash{}"
    )


def _tabela():
    comum = {"ativo_dias_alta": 13230, "ativo_dias_baixa": 5838, "taxa_base_alta": 0.4155, "taxa_base_baixa": 0.51816}
    linhas = [
        {
            "modelo": "logistica",
            "ab_alta": 0.531,
            "ab_baixa": 0.5111,
            "distancia_50_alta": 0.031,
            "distancia_50_baixa": 0.0111,
            "d": -0.0199,
            "d_amplitude_sementes": "",
            "d_dp_sementes": "",
            "intervalo_ab_alta": "50.92;55.31",
            "intervalo_ab_baixa": "47.10;54.81",
            "intervalo_d": "-6.56;2.23",
            "descarte": 0.0,
            "desfecho": "equivalencia dentro da margem [T9: falhou]",
            **comum,
        },
        {
            "modelo": "random_forest",
            "ab_alta": 0.552,
            "ab_baixa": 0.5362,
            "distancia_50_alta": 0.052,
            "distancia_50_baixa": 0.0362,
            "d": -0.0158,
            "d_amplitude_sementes": 0.00676,
            "d_dp_sementes": 0.00209,
            "intervalo_ab_alta": "53.42;57.03",
            "intervalo_ab_baixa": "50.45;56.76",
            "intervalo_d": "-5.21;1.95",
            "descarte": 0.0,
            "desfecho": "equivalencia_dentro",
            **comum,
        },
        {
            "modelo": "hist_gradient_boosting",
            "ab_alta": 0.55,
            "ab_baixa": 0.533,
            "distancia_50_alta": 0.05,
            "distancia_50_baixa": 0.033,
            "d": -0.017,
            "d_amplitude_sementes": "",
            "d_dp_sementes": "",
            "intervalo_ab_alta": "53.29;56.81",
            "intervalo_ab_baixa": "50.19;56.42",
            "intervalo_d": "-5.29;1.78",
            "descarte": 0.0,
            "desfecho": "inconclusivo frente a margem",
            **comum,
        },
    ]
    return pd.DataFrame(linhas)


FONTE = "commit abc1234; tag da execução execucao-congelada-v1; tag do manifesto manifesto-v3"


@pytest.mark.rf("RF16")
def test_tabela_da_medida_uma_linha_por_modelo_duas_a_mais_e_rodape_fora_do_tabular():
    linhas = saidas.tex_tabela_medida(_tabela(), FONTE).splitlines()
    assert linhas[0].startswith("% Tabela da medida (RF16)") and "execucao-congelada-v1" in linhas[0]
    assert linhas[1] == r"\begin{tabular}{lrrrrrrrrrrrl}" and linhas[-2] == r"\end{tabular}"
    corpo = [linha for linha in linhas if linha.startswith(("Regressão", r"\emph{Random", r"\emph{Gradient"))]
    assert corpo == [
        r"Regressão logística & 53{,}10 & 51{,}11 & 3{,}10 & 1{,}11 & $-$1{,}99 & -- & -- & [50{,}92; 55{,}31] & "
        r"[47{,}10; 54{,}81] & [$-$6{,}56; 2{,}23] & 0{,}00 & equivalência dentro da margem [T9: falhou] \\",
        r"\emph{Random Forest} & 55{,}20 & 53{,}62 & 5{,}20 & 3{,}62 & $-$1{,}58 & 0{,}68 & 0{,}21 & "
        r"[53{,}42; 57{,}03] & [50{,}45; 56{,}76] & [$-$5{,}21; 1{,}95] & 0{,}00 & equivalencia\_dentro \\",
        r"\emph{Gradient boosting} & 55{,}00 & 53{,}30 & 5{,}00 & 3{,}30 & $-$1{,}70 & -- & -- & "
        r"[53{,}29; 56{,}81] & [50{,}19; 56{,}42] & [$-$5{,}29; 1{,}78] & 0{,}00 & inconclusivo frente à margem \\",
    ]
    assert all(linha.count(" & ") == 12 for linha in corpo + [linhas[3]])  # 13 colunas, como o tabular
    assert r"\multicolumn{13}{l}{Ativo-dias de teste: alta 13.230; baixa 5.838.} \\" in linhas
    assert r"\multicolumn{13}{l}{Taxa-base de ``sobe'' (\%): alta 41{,}55; baixa 51{,}82.} \\" in linhas
    assert linhas[-1] == (
        r"\par\smallskip{\footnotesize Execução: commit abc1234; tag da execução execucao-congelada-v1; tag do "
        r"manifesto manifesto-v3. \emph{d} calculado antes do arredondamento: pode diferir em 0{,}01 da diferença das "
        r"AB impressas.}"
    )
    assert not any(r"\multicolumn" in linha and "Execução" in linha for linha in linhas)  # A6: não alarga a tabela
    assert linhas.index(r"\bottomrule") > linhas.index(r"\midrule")


@pytest.mark.rf("RF16")
def test_tabela_da_medida_com_ativo_dias_diferentes_lista_por_modelo():
    tabela = _tabela()
    tabela.loc[1, "ativo_dias_alta"] = 13000
    texto = saidas.tex_tabela_medida(tabela, "x")
    assert r"alta Regressão logística 13.230; \emph{Random Forest} 13.000; \emph{Gradient boosting} 13.230;" in texto


@pytest.mark.rf("RF17")
def test_tabela_por_ativo_um_bloco_por_modelo_na_ordem_recebida_com_o_nome_uma_vez():
    por_ativo = pd.DataFrame(
        {
            "modelo": ["logistica", "logistica", "arvore", "hist_gradient_boosting"],
            "ativo": ["ABEV3", "LREN3", "ABEV3", "PETR4"],
            "ab_alta": [0.544, 0.5, math.nan, 0.51],
            "ab_baixa": [0.4789, 0.52, 0.5, 0.52],
            "d": [-0.0651, 0.02, math.nan, 0.01],
        }
    )
    linhas = saidas.tex_tabela_por_ativo(por_ativo, "commit abc1234").splitlines()
    assert linhas[1] == r"\begin{tabular}{llrrr}" and linhas[-2] == r"\end{tabular}"
    assert r"Regressão logística & ABEV3 & 54{,}40 & 47{,}89 & $-$6{,}51 \\" in linhas
    assert r" & LREN3 & 50{,}00 & 52{,}00 & 2{,}00 \\" in linhas
    assert r"Árvore de decisão & ABEV3 & -- & 50{,}00 & -- \\" in linhas
    assert r"\emph{Gradient boosting} & PETR4 & 51{,}00 & 52{,}00 & 1{,}00 \\" in linhas  # T18
    ordem = [i for i, linha in enumerate(linhas) if linha.startswith(("Regressão", "Árvore", r"\emph{Gradient"))]
    assert [linhas[i].split(" & ")[0] for i in ordem] == [  # T17: a ordem dos modelos da tabela, não a alfabética
        "Regressão logística",
        "Árvore de decisão",
        r"\emph{Gradient boosting}",
    ]
    assert linhas.count(r"\midrule") == 3
    assert linhas[-1].startswith(r"\par\smallskip{\footnotesize Execução: commit abc1234. ``--'': sem as duas")
