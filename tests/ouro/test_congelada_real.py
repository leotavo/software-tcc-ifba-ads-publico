"""Pacote 15 sobre as previsões reais da etapa A registrada da Fase 2 (crítica do pacote 15, A8).

A retirada do rótulo e o gzip sem data nas três previsões de `084def3`: o arquivo sem rótulo, com a coluna recolocada na
mesma posição, volta ao original byte a byte (nenhum outro campo muda); o gzip dá os mesmos bytes duas vezes e volta ao
conteúdo; as três somam menos de 10 MiB comprimidas. A comparação da congelada real com a repetição só existe depois da
execução do autor (`--comparar`, `--congelar`).
"""

import gzip

import pytest

import avaliacao.__main__ as comando
from avaliacao import congelada, manifesto

ORIGEM = manifesto.RAIZ / "saidas" / "fase2-20261108T120438-084def3"  # etapa A registrada (execucoes.tsv)


@pytest.fixture(scope="module")
def origem():
    if not (ORIGEM / "previsoes-teste.csv").is_file():
        pytest.skip("etapa A registrada ausente em saidas/ (fora do git)")
    comando.conferir_origem_da_etapa_b(ORIGEM)  # a pasta é a da linha da etapa A em execucoes.tsv, intacta
    return ORIGEM


@pytest.mark.rf("RNF3", "RF11")
def test_previsoes_reais_sem_rotulo_voltam_ao_original_com_a_coluna_recolocada(origem):
    total = 0
    for nome in congelada.PREVISOES:
        original = (origem / nome).read_bytes()
        reduzido = congelada.sem_coluna(original)
        linhas_originais = original.decode().split("\n")
        indice = linhas_originais[0].split(",").index("rotulo")
        rotulos = [linha.split(",")[indice] for linha in linhas_originais[:-1]]
        recolocadas = []
        for linha, rotulo in zip(reduzido.decode().split("\n")[:-1], rotulos, strict=True):
            partes = linha.split(",")
            recolocadas.append(",".join([*partes[:indice], rotulo, *partes[indice:]]))
        assert ("\n".join(recolocadas) + "\n").encode() == original, nome
        gz = congelada.comprimido(reduzido)
        assert congelada.comprimido(reduzido) == gz and gzip.decompress(gz) == reduzido, nome
        total += len(gz)
    assert total < 10 * 2**20
