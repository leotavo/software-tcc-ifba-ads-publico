"""A4 da crítica do pacote 9: a tabela dos proventos listados que o manifesto promete no relatório do pacote 9.

`proventos_listados` sobre as séries dos sete ativos (só ativo e data importam) dá as mesmas datas que
`gerar_ouro.py` gravou em `listados.csv`.
"""

from pathlib import Path

import pandas as pd
import pytest

from avaliacao import manifesto
from avaliacao.dados import ler_zips
from avaliacao.execucao import proventos_listados

pytestmark = pytest.mark.ouro
VALORES = manifesto.carregar()


@pytest.mark.rf("RF29")
def test_listados_do_relatorio_iguais_aos_do_ouro(dados_conferidos):
    ativos = VALORES["ativos"]
    bruto = ler_zips(
        manifesto.arquivos_cotahist(VALORES), ativos["codigos"], ativos["mercado"], VALORES["dados"]["codificacao"]
    )
    tabela = proventos_listados(bruto[["ativo", "data"]], VALORES)
    ouro = pd.read_csv(Path(__file__).parent / "listados.csv", dtype=str)
    assert tabela[["ativo", "data_com"]].values.tolist() == ouro.values.tolist()
    assert set(tabela["tipos"]) <= {"RENDIMENTO", "REST CAP DIN", "RENDIMENTO+REST CAP DIN"}
    assert (tabela["valor"].astype(float) > 0).all()
