"""Pacote 13 sobre a etapa A registrada da Fase 2 (previsões reais; lento).

T9 (RF31) com a máquina e o nível do estudo, B = 100.000, e o centro do nulo publicado (crítica do pacote 13, A1): com
a semente do manifesto, os intervalos de AB-alta e de AB-baixa das previsões permutadas da LREN3 x logística contêm 50%.
Esse "passou" é o do primeiro sorteio da permutação; outro sorteio pode dar outro resultado (A1). Reprodução (RNF1):
duas execuções da etapa B da Fase 3 em dois processos Python, com `PYTHONHASHSEED` diferentes (A3) e B = 1.000 (plano,
§2: "a reprodução roda em B = 1.000") dão os mesmos arquivos, salvo o relatório; os arquivos que não dependem do B são
iguais, byte a byte, aos da execução registrada da Fase 3. `verificacoes.csv` (crítica do pacote 14, A1) se confere
por partes: começa com os bytes do registrado (as linhas da Fase 2), e as linhas do RF25 e dos episódios, que não
dependem do B, são as calculadas direto; as do RF26 com os intervalos dependem do B. A congelada completa
(B = 100.000) se repete no pacote 15.
"""

import math

import pandas as pd
import pytest
from apoio_reproducao import etapa_b_em_outro_processo, sem_tempos, somas

import avaliacao.__main__ as comando
from avaliacao import centragem, manifesto, sensibilidade

ORIGEM = manifesto.RAIZ / "saidas" / "fase2-20261108T120438-084def3"  # etapa A registrada (execucoes.tsv)
REGISTRADA = manifesto.RAIZ / "saidas" / "fase3-medida-20261109T144656-9624b92"  # Fase 3 registrada, B = 100.000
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


@pytest.mark.xfail(
    strict=True,
    reason="pacote 16 (G1): as previsões da -v1 em ORIGEM somam o índice da janela às sementes e a conferência nova as "
    "recusa; o pacote 20 aponta ORIGEM e REGISTRADA para as execuções da -v2 (O1 do painel 94, 14/11/2026)",
)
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
    for nome in SEM_B:  # não dependem do B nem do código dos pacotes 10 a 14
        assert a[nome] == registrada[nome], nome
    _verificacoes_por_partes(pastas[0] / "verificacoes.csv", teste)


def _texto(valor) -> str:
    return "" if isinstance(valor, float) and math.isnan(valor) else str(valor)


def _verificacoes_por_partes(caminho, teste) -> None:
    """Crítica do pacote 14, A1: as linhas da Fase 2 são as do registrado, byte a byte; as do RF25 e dos episódios, que
    não dependem do B, são as calculadas direto pelas funções do pacote 14."""
    valores = manifesto.carregar()
    assert caminho.read_bytes().startswith((REGISTRADA / "verificacoes.csv").read_bytes())
    lido = pd.read_csv(caminho, keep_default_na=False, dtype=str)
    rf25 = lido[lido["verificacao"] == "RF25"].reset_index(drop=True)
    esperado = sensibilidade.regras_alternativas(teste, valores)
    assert list(rf25["medida"]) == list(esperado["medida"]) and list(rf25["nota"]) == list(esperado["nota"])
    assert list(rf25["valor"]) == [_texto(v) for v in esperado["valor"]]
    episodios = lido[(lido["verificacao"] == "RF26") & (lido["medida"] == "episodios")].set_index("estado")["valor"]
    direto = sensibilidade.episodios(teste, "estado_200", valores).set_index("estado")["episodios"]
    assert episodios.astype(int).to_dict() == direto.to_dict()
