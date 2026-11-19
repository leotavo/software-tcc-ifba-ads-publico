"""Pacote 13 sobre a etapa A registrada da execução congelada `-v2` (previsões reais; lento).

T9 (RF31) com a máquina e o nível do estudo, B = 100.000, e o centro do nulo publicado (crítica do pacote 13, A1): com
a semente do manifesto, os intervalos de AB-alta e de AB-baixa das previsões permutadas da LREN3 x logística contêm 50%.
Esse "passou" é o do primeiro sorteio da permutação; outro sorteio pode dar outro resultado (A1). Reprodução (RNF1):
duas execuções da etapa B da Fase 3 em dois processos Python, com `PYTHONHASHSEED` diferentes (A3) e B = 1.000 (plano,
§2: "a reprodução roda em B = 1.000") dão os mesmos arquivos, salvo o relatório; os arquivos que não dependem do B são
iguais, byte a byte, aos da etapa B registrada da congelada. `verificacoes.csv` (crítica do pacote 14, A1) se confere
por partes: as linhas que não dependem do B (as da Fase 2, as do RF25 e os episódios do RF26) são as do registrado,
uma a uma, e as do RF25 e dos episódios também são as calculadas direto; as do RF26 com os intervalos e as da diferença
modelo − linha de base (RF39, pacote 19) dependem do B. A congelada completa (B = 100.000) se repete no pacote 15.

Pacote 20 (O1 do painel 94, 14/11/2026): ORIGEM e REGISTRADA passam da `-v1` (Fase 2 `084def3` e Fase 3 `9624b92`)
à primeira congelada da `-v2` (`11a8961`, 19/11/2026), e o *xfail* estrito sai.
"""

import csv
import math

import pandas as pd
import pytest
from apoio_reproducao import etapa_b_em_outro_processo, sem_tempos, somas

import avaliacao.__main__ as comando
from avaliacao import centragem, manifesto, sensibilidade

ORIGEM = manifesto.RAIZ / "saidas" / "fase3-20261119T034223-11a8961"  # etapa A da congelada -v2 (execucoes.tsv)
REGISTRADA = ORIGEM / "medida"  # etapa B da mesma congelada, B = 100.000
SEM_B = ("tabela-por-ativo.csv", "nota-precisao-recall.csv", "ab-por-janela.csv")  # verificacoes.csv: por partes


@pytest.fixture(scope="module")
def teste():
    if not (ORIGEM / "previsoes-teste.csv").is_file() or not (REGISTRADA / "SHA256SUMS").is_file():
        pytest.skip("execuções registradas ausentes em saidas/ (fora do git)")
    comando.conferir_origem_da_etapa_b(ORIGEM)  # a pasta é a da linha da etapa A em execucoes.tsv, intacta
    return comando._previsoes_lidas(ORIGEM / "previsoes-teste.csv")


@pytest.mark.rf("RF31")
def test_t9_nas_previsoes_reais_com_o_b_do_estudo_e_o_centro_do_nulo(teste, valores):
    tabela, resultado = centragem.t9(teste, valores, "estado_200")
    assert resultado == centragem.PASSOU  # o primeiro sorteio, o da semente do manifesto (A1)
    assert (tabela["B"] == valores["intervalo"]["B"]).all() and (tabela["validas"] == tabela["B"]).all()
    assert (tabela["datas"] == 2724).all() and (tabela["janelas"] == 22).all()
    assert (tabela["sorteios_nulo"] == centragem.SORTEIOS_NULO).all() and tabela["centro_nulo"].notna().all()
    assert (tabela["folga_inferior_pp"] != "").all() and (tabela["folga_superior_pp"] != "").all()


@pytest.mark.rf("RNF1", "RF35", "RF31")
def test_duas_execucoes_da_fase_3_em_dois_processos_com_b_de_reproducao(teste, tmp_path):
    pastas = [tmp_path / "processo-1", tmp_path / "processo-2"]
    for semente_hash, pasta in enumerate(pastas, start=1):  # fora do registro do repositório
        etapa_b_em_outro_processo(ORIGEM, pasta, tmp_path / "registro.tsv", {"intervalo": {"B": 1_000}}, semente_hash)
    a, b = (somas(p) for p in pastas)
    assert set(a) == set(b) and {nome for nome in a if a[nome] != b[nome]} == {"relatorio-execucao.md"}
    relatorios = [sem_tempos((p / "relatorio-execucao.md").read_text("utf-8")) for p in pastas]
    assert relatorios[0] == relatorios[1]
    registrada = somas(REGISTRADA)
    for nome in SEM_B:  # não dependem do B
        assert a[nome] == registrada[nome], nome
    _verificacoes_por_partes(pastas[0] / "verificacoes.csv", teste)


def _texto(valor) -> str:
    return "" if isinstance(valor, float) and math.isnan(valor) else str(valor)


def _sem_b(caminho) -> list[list[str]]:
    """As linhas de `verificacoes.csv` que não dependem do B, na ordem do arquivo: todas, menos as do RF26 por modelo
    (os intervalos com blocos de 20 e o que sai deles) e as da diferença modelo − linha de base (RF39, pacote 19)."""
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        linhas = list(csv.reader(arquivo))
    return [
        linha
        for linha in linhas
        if not (linha[0] == "RF26" and linha[1]) and not linha[2].startswith("intervalo_diferenca")
    ]


def _verificacoes_por_partes(caminho, teste) -> None:
    """Crítica do pacote 14, A1: as linhas que não dependem do B são as do registrado, uma a uma (as da Fase 2, as do
    RF25 e os episódios); as do RF25 e dos episódios são também as calculadas direto pelas funções do pacote 14.
    Desde o pacote 20 o registrado é a etapa B da congelada, que já traz as linhas do RF26 e do RF39 com B = 100.000,
    e não mais uma Fase 3 anterior ao pacote 14 (o teste comparava o começo do arquivo, byte a byte)."""
    valores = manifesto.carregar()
    feito, registrado = _sem_b(caminho), _sem_b(REGISTRADA / "verificacoes.csv")
    assert len(feito) > 40 and feito == registrado
    assert len(_sem_b(caminho)) < len(caminho.read_text("utf-8").splitlines())  # há linhas que dependem do B
    lido = pd.read_csv(caminho, keep_default_na=False, dtype=str)
    rf25 = lido[lido["verificacao"] == "RF25"].reset_index(drop=True)
    esperado = sensibilidade.regras_alternativas(teste, valores)
    assert list(rf25["medida"]) == list(esperado["medida"]) and list(rf25["nota"]) == list(esperado["nota"])
    assert list(rf25["valor"]) == [_texto(v) for v in esperado["valor"]]
    episodios = lido[(lido["verificacao"] == "RF26") & (lido["medida"] == "episodios")].set_index("estado")["valor"]
    direto = sensibilidade.episodios(teste, "estado_200", valores).set_index("estado")["episodios"]
    assert episodios.astype(int).to_dict() == direto.to_dict()
