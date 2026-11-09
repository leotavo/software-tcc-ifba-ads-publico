"""T9: centragem da máquina de medida (RF31; `centragem.py`; pacote 13 e a crítica dele, A1, A2, A5 a A7)."""

import numpy as np
import pandas as pd
import pytest

from avaliacao import centragem, intervalo, manifesto
from avaliacao.medida import contagens_por_semente


def _valores(B=400, blocos=5):
    valores = manifesto.carregar()
    valores["intervalo"]["B"] = B
    valores["intervalo"]["blocos"] = blocos
    return valores


def _previsoes(
    tamanhos=(37, 41),
    informativa=True,
    ativo="LREN3",
    modelo="logistica",
    inicio="2015-01-02",
    p_sobe=0.5,
    p_previsto=0.5,
    semente=123,
):
    """Uma linha por data em cada janela; tipo de dia em trechos de 7 datas; com `informativa`, previsão = rótulo;
    sem ela, previsão independente do rótulo, com "sobe" em `p_previsto`."""
    n = sum(tamanhos)
    rng = np.random.default_rng(semente)
    rotulo = (rng.random(n) < p_sobe).astype(int)
    janela = np.concatenate([[f"J{j:02d}"] * t for j, t in enumerate(tamanhos)])
    return pd.DataFrame(
        {
            "data": pd.bdate_range(inicio, periods=n).strftime("%Y-%m-%d"),
            "janela": janela,
            "ativo": ativo,
            "modelo": modelo,
            "parametro": "C",
            "valor": 0.01,
            "semente": pd.array([pd.NA] * n, dtype="Int64"),
            "semente_manifesto": pd.array([pd.NA] * n, dtype="Int64"),
            "rotulo": rotulo,
            "estado_200": np.where((np.arange(n) // 7) % 3 == 0, "baixa", "alta"),
            "escore": np.linspace(0.1, 0.9, n),
            "previsao": rotulo if informativa else (rng.random(n) < p_previsto).astype(int),
        }
    )


def _esperados(previsoes, blocos, semente, sorteios=1):
    """Permutações refeitas no teste, sem as funções do produto: janelas pela primeira data, datas em ordem, um
    gerador consumido janela a janela e sorteio a sorteio."""
    gerador = np.random.default_rng(semente)
    ordem = previsoes.assign(_p=previsoes.groupby("janela")["data"].transform("min")).sort_values(["_p", "data"])
    janelas = [parte["rotulo"].tolist() for _, parte in ordem.groupby("_p", sort=True)]
    saida = []
    for _ in range(sorteios):
        novos = []
        for rotulos in janelas:
            pedacos = [rotulos[i : i + blocos] for i in range(0, len(rotulos), blocos)]
            for b in gerador.permutation(len(pedacos)):
                novos += pedacos[b]
        saida.append(novos)
    return saida


def _esperado(previsoes, blocos, semente):
    return _esperados(previsoes, blocos, semente)[0]


@pytest.mark.rf("RF31")
def test_permutacao_em_blocos_dentro_de_cada_janela_igual_a_refeita_no_teste():
    previsoes = _previsoes()
    permutadas = centragem.permutar_em_blocos(previsoes, 10, np.random.default_rng(0))
    assert permutadas["rotulo"].tolist() == _esperado(previsoes, 10, 0)
    # Só o rótulo muda: data, janela, previsão, escore e tipo de dia ficam com a data.
    fixas = [c for c in previsoes.columns if c != "rotulo"]
    pd.testing.assert_frame_equal(permutadas[fixas], previsoes[fixas])
    for janela in ("J00", "J01"):  # o número de "sobe" de cada janela não muda: nenhum rótulo cruza a janela
        antes = previsoes.loc[previsoes["janela"] == janela, "rotulo"]
        depois = permutadas.loc[permutadas["janela"] == janela, "rotulo"]
        assert sorted(antes) == sorted(depois)
    assert (permutadas["rotulo"] != previsoes["rotulo"]).any()


@pytest.mark.rf("RF31")
def test_entrada_embaralhada_da_a_mesma_permutacao_janelas_pela_ordem_do_tempo():
    """Crítica do pacote 13, A7: datas fora de ordem e janelas cujo nome não segue o tempo ("J10" antes de "J2")."""
    previsoes = _previsoes(tamanhos=(23, 31, 27))
    previsoes["janela"] = previsoes["janela"].map({"J00": "J10", "J01": "J2", "J02": "J03"})
    embaralhada = previsoes.sample(frac=1, random_state=7)
    permutadas = centragem.permutar_em_blocos(embaralhada, 10, np.random.default_rng(0))
    assert permutadas["data"].tolist() == previsoes["data"].tolist()
    assert list(dict.fromkeys(permutadas["janela"])) == ["J10", "J2", "J03"]
    assert permutadas["rotulo"].tolist() == _esperado(previsoes, 10, 0)


@pytest.mark.rf("RF31")
def test_ultimo_bloco_truncado_fica_inteiro_e_na_ordem():
    previsoes = _previsoes(tamanhos=(37,))
    previsoes["rotulo"] = np.arange(37)  # rótulos distintos mostram onde cada bloco foi parar
    permutadas = centragem.permutar_em_blocos(previsoes, 10, np.random.default_rng(4))
    novos = permutadas["rotulo"].tolist()
    inicio = novos.index(30)
    assert novos[inicio : inicio + 7] == list(range(30, 37))  # o bloco de 7 junto e na ordem
    for b in range(3):
        inicio = novos.index(10 * b)
        assert novos[inicio : inicio + 10] == list(range(10 * b, 10 * b + 10))


@pytest.mark.rf("RF31")
def test_janela_menor_que_um_bloco_ou_com_data_repetida_para():
    with pytest.raises(ValueError, match="menos que um bloco"):
        centragem.permutar_em_blocos(_previsoes(tamanhos=(9, 30)), 10, np.random.default_rng(0))
    repetida = _previsoes(tamanhos=(20,))
    repetida.loc[1, "data"] = repetida.loc[0, "data"]
    with pytest.raises(ValueError, match="data repetida"):
        centragem.permutar_em_blocos(repetida, 10, np.random.default_rng(0))


@pytest.mark.rf("RF31", "RF19")
def test_t9_passa_com_previsao_informativa_e_usa_a_maquina_do_intervalo():
    valores = _valores()
    previsoes = _previsoes()
    sem_permutar, _ = intervalo.intervalos(contagens_por_semente(previsoes, "estado_200"), valores)
    assert (sem_permutar.loc[sem_permutar["medida"] != "d", "inferior"] > 0.5).all()  # previsão = rótulo: AB 100%
    tabela, resultado = centragem.t9(previsoes, valores, "estado_200", sorteios=20)
    assert resultado == centragem.PASSOU and set(tabela["resultado"]) == {centragem.PASSOU}
    assert list(tabela["medida"]) == ["ab_alta", "ab_baixa", "d"]
    assert list(tabela["no_criterio"]) == ["sim", "sim", "nao"]
    assert list(tabela["referencia_pp"]) == ["50.00", "50.00", "0.00"]
    assert (tabela["contem_referencia"].iloc[:2] == "sim").all()
    assert (tabela["B"] == 400).all() and (tabela["blocos_intervalo"] == 5).all()
    assert (tabela["blocos_permuta"] == 10).all() and (tabela["semente_permuta"] == 0).all()
    assert (tabela["janelas"] == 2).all() and (tabela["datas"] == 78).all() and (tabela["sorteios_nulo"] == 20).all()
    # A mesma máquina: o intervalo das previsões permutadas no teste, com o gerador do `[intervalo]`.
    refeitas = previsoes.assign(rotulo=_esperado(previsoes, 10, 0))
    direto, replicas = intervalo.intervalos(contagens_por_semente(refeitas, "estado_200"), valores)
    for coluna in ("estimativa", "inferior", "superior", "validas"):
        assert tabela[coluna].tolist() == direto[coluna].tolist(), coluna
    assert (tabela["taxa_descarte"] == replicas["taxa_descarte"].iloc[0]).all()


@pytest.mark.rf("RF31", "RF20")
def test_taxa_de_descarte_do_t9_e_a_das_replicas_com_descarte():
    """Crítica do pacote 13, A7: poucos dias de baixa, réplicas sem eles são descartadas e contadas."""
    valores = _valores(B=300)
    previsoes = _previsoes(tamanhos=(40, 40))
    previsoes["estado_200"] = "alta"
    previsoes.loc[[3, 4, 50, 51], "estado_200"] = "baixa"
    previsoes.loc[[3, 50], "rotulo"], previsoes.loc[[4, 51], "rotulo"] = 0, 1  # rótulos permutados em blocos
    tabela, _ = centragem.t9(previsoes, valores, "estado_200", sorteios=5)
    refeitas = previsoes.assign(rotulo=_esperado(previsoes, 10, 0))
    _, replicas = intervalo.intervalos(contagens_por_semente(refeitas, "estado_200"), valores)
    assert replicas["taxa_descarte"].iloc[0] > 0
    assert (tabela["taxa_descarte"] == replicas["taxa_descarte"].iloc[0]).all()


@pytest.mark.rf("RF31", "RF35")
def test_t9_usa_a_semente_do_t9_e_nao_a_do_intervalo():
    valores = _valores()
    valores["intervalo"]["semente"] = 5
    previsoes = _previsoes()
    tabela, _ = centragem.t9(previsoes, valores, "estado_200", sorteios=5)
    refeitas = previsoes.assign(rotulo=_esperado(previsoes, 10, 0))
    direto, _ = intervalo.intervalos(contagens_por_semente(refeitas, "estado_200"), valores)
    assert tabela["inferior"].tolist() == direto["inferior"].tolist()
    valores["t9"] = {**valores["t9"], "semente": 1}
    outra, _ = centragem.t9(previsoes, valores, "estado_200", sorteios=5)
    assert outra["estimativa"].tolist() != tabela["estimativa"].tolist()


def _ab(previsoes, rotulos, estado):
    dia = previsoes["estado_200"].to_numpy() == estado
    rotulos, previsao = np.asarray(rotulos), previsoes["previsao"].to_numpy()
    return np.mean([(previsao[dia & (rotulos == c)] == c).mean() for c in (0, 1)])


@pytest.mark.rf("RF31")
def test_centro_do_nulo_e_a_media_das_permutacoes_e_o_primeiro_sorteio_e_o_do_t9():
    """Crítica do pacote 13, A1: média das AB em K sorteios da mesma permutação, refeita no teste."""
    previsoes = _previsoes(informativa=False)
    tabela, _ = centragem.t9(previsoes, _valores(), "estado_200", sorteios=1)
    assert tabela["centro_nulo"].tolist()[:2] == pytest.approx(tabela["estimativa"].tolist()[:2], abs=1e-12)
    centro = centragem.centro_do_nulo(previsoes, "estado_200", 10, 0, sorteios=30)
    sorteios = _esperados(previsoes, 10, 0, sorteios=30)
    alta = [_ab(previsoes, r, "alta") for r in sorteios]
    baixa = [_ab(previsoes, r, "baixa") for r in sorteios]
    assert centro["ab_alta"] == pytest.approx(np.mean(alta), abs=1e-12)
    assert centro["ab_baixa"] == pytest.approx(np.mean(baixa), abs=1e-12)
    assert centro["d"] == pytest.approx(np.mean(baixa) - np.mean(alta), abs=1e-12)


@pytest.mark.rf("RF31")
def test_associacao_entre_janelas_desloca_o_centro_do_nulo():
    """O caso de A1: a previsão acompanha a janela ao contrário do rótulo; a permutação na janela não a quebra."""
    previsoes = _previsoes(tamanhos=(60, 60), informativa=False)
    primeira = previsoes["janela"] == "J00"
    previsoes["rotulo"] = np.where(primeira, (np.arange(120) % 5 != 0), (np.arange(120) % 5 == 0)).astype(int)
    previsoes["previsao"] = np.where(primeira, (np.arange(120) % 4 == 0), (np.arange(120) % 4 != 0)).astype(int)
    centro = centragem.centro_do_nulo(previsoes, "estado_200", 10, 0, sorteios=50)
    assert centro["ab_alta"] < 0.45 and centro["ab_baixa"] < 0.45  # longe de 50%


def _intervalos_fixos(limites):
    def falso(contagens, valores, **kwargs):
        linhas = [
            {"modelo": "logistica", "medida": m, "estimativa": 0.5, "inferior": i, "superior": s, "blocos": 5}
            | {"B": 400, "validas": 400 if not np.isnan(i) else 0}
            for m, (i, s) in limites.items()
        ]
        return pd.DataFrame(linhas), pd.DataFrame({"modelo": ["logistica"], "taxa_descarte": [0.0]})

    return falso


@pytest.mark.rf("RF31", "RF22")
@pytest.mark.parametrize(
    ("inferior", "superior", "contem"),
    [
        (0.5, 0.6, "sim"),  # tocar conta como conter
        (0.50005, 0.6, "sim"),  # publica 50,00 (ao par): contém; pela fração, não conteria
        (0.500051, 0.6, "nao"),  # publica 50,01
        (0.4, 0.49995, "sim"),  # publica 50,00
        (0.4, 0.499949, "nao"),  # publica 49,99
    ],
)
def test_contem_50_pelo_valor_publicado(monkeypatch, inferior, superior, contem):
    monkeypatch.setattr(
        intervalo,
        "intervalos",
        _intervalos_fixos({"ab_alta": (0.45, 0.55), "ab_baixa": (inferior, superior), "d": (-0.1, 0.1)}),
    )
    tabela, resultado = centragem.t9(_previsoes(), _valores(), "estado_200", sorteios=2)
    assert tabela.loc[1, "contem_referencia"] == contem
    assert resultado == (centragem.PASSOU if contem == "sim" else centragem.FALHOU)


@pytest.mark.rf("RF31")
def test_folgas_ate_a_referencia_pelo_valor_publicado(monkeypatch):
    """Crítica do pacote 13, A2: a menor descentragem que este T9 acusaria, por limite."""
    limites = {"ab_alta": (0.4623, 0.558), "ab_baixa": (0.501, 0.6), "d": (-0.0733, 0.0789)}
    monkeypatch.setattr(intervalo, "intervalos", _intervalos_fixos(limites))
    tabela, resultado = centragem.t9(_previsoes(), _valores(), "estado_200", sorteios=2)
    assert tabela["folga_inferior_pp"].tolist() == ["3.77", "-0.10", "7.33"]
    assert tabela["folga_superior_pp"].tolist() == ["5.80", "10.00", "7.89"]
    assert resultado == centragem.FALHOU


def _sem_informacao():
    """22 janelas de 124 datas, rótulo e previsão independentes: o nulo é centrado em 50%."""
    return _previsoes(tamanhos=(124,) * 22, informativa=False, semente=11)


@pytest.mark.rf("RF31", "RF19")
def test_t9_acusa_maquina_deslocada_em_6_pontos():
    """Crítica do pacote 13, A2: a máquina com +6 pontos nas AB falha; sem o viés, passa."""
    valores = _valores(B=1_000, blocos=10)
    previsoes = _sem_informacao()
    assert centragem.t9(previsoes, valores, "estado_200", sorteios=5)[1] == centragem.PASSOU
    vies = np.array([0.06, 0.06, 0.0])
    original, razao = intervalo.ab_das_execucoes, intervalo._razao_das_somas
    with pytest.MonkeyPatch.context() as mp:  # a conferência T10c compara as duas: o viés vai nas duas
        mp.setattr(intervalo, "ab_das_execucoes", lambda a, t: original(a, t) + vies)
        mp.setattr(intervalo, "_razao_das_somas", lambda a, t: razao(a, t) + vies)
        assert centragem.t9(previsoes, valores, "estado_200", sorteios=5)[1] == centragem.FALHOU


@pytest.mark.rf("RF31", "RF19")
def test_t9_acusa_acuracia_simples_no_lugar_da_ab_com_classes_desbalanceadas():
    """Crítica do pacote 13, A2: com 80% de "não sobe" e previsão sem informação, a acurácia fica perto de 68%."""
    valores = _valores(B=1_000, blocos=10)
    previsoes = _previsoes(tamanhos=(124,) * 22, informativa=False, p_sobe=0.2, p_previsto=0.2, semente=11)
    assert centragem.t9(previsoes, valores, "estado_200", sorteios=5)[1] == centragem.PASSOU

    def acuracia(acertos, total):
        alta = acertos[..., :2].sum(axis=-1) / total[..., :2].sum(axis=-1)
        baixa = acertos[..., 2:].sum(axis=-1) / total[..., 2:].sum(axis=-1)
        alta, baixa = alta.mean(axis=-1), baixa.mean(axis=-1)
        return np.stack([alta, baixa, baixa - alta], axis=-1)

    with pytest.MonkeyPatch.context() as mp:  # a conferência T10c compara as duas: a troca vai nas duas
        mp.setattr(intervalo, "ab_das_execucoes", acuracia)
        mp.setattr(intervalo, "_razao_das_somas", acuracia)
        assert centragem.t9(previsoes, valores, "estado_200", sorteios=5)[1] == centragem.FALHOU


@pytest.mark.rf("RF31")
def test_d_fora_do_criterio_e_sem_limites_nao_avaliavel(monkeypatch):
    sem_zero = {"ab_alta": (0.45, 0.55), "ab_baixa": (0.47, 0.53), "d": (0.01, 0.02)}
    monkeypatch.setattr(intervalo, "intervalos", _intervalos_fixos(sem_zero))
    tabela, resultado = centragem.t9(_previsoes(), _valores(), "estado_200", sorteios=2)
    assert tabela.loc[2, "contem_referencia"] == "nao" and resultado == centragem.PASSOU
    falha_alta = {**sem_zero, "ab_alta": (0.51, 0.6)}
    monkeypatch.setattr(intervalo, "intervalos", _intervalos_fixos(falha_alta))
    assert centragem.t9(_previsoes(), _valores(), "estado_200", sorteios=2)[1] == centragem.FALHOU
    sem_limites = {**sem_zero, "ab_alta": (np.nan, np.nan)}
    monkeypatch.setattr(intervalo, "intervalos", _intervalos_fixos(sem_limites))
    tabela, resultado = centragem.t9(_previsoes(), _valores(), "estado_200", sorteios=2)
    assert resultado == centragem.NAO_AVALIAVEL and tabela.loc[0, "publicado"] == "nan;nan"
    assert set(tabela["resultado"]) == {centragem.NAO_AVALIAVEL} and tabela.loc[0, "folga_inferior_pp"] == ""


@pytest.mark.rf("RF31")
def test_t9_so_le_o_ativo_e_o_modelo_do_manifesto():
    valores = _valores()
    lren3 = _previsoes()
    outras = pd.concat(
        [_previsoes(ativo="PETR4", informativa=False), _previsoes(modelo="hist_gradient_boosting")],
        ignore_index=True,
    )
    so, _ = centragem.t9(lren3, valores, "estado_200", sorteios=5)
    junto, _ = centragem.t9(pd.concat([outras, lren3], ignore_index=True), valores, "estado_200", sorteios=5)
    pd.testing.assert_frame_equal(so, junto)
    with pytest.raises(ValueError, match="nenhuma previsão"):
        centragem.t9(outras[outras["ativo"] == "PETR4"], valores, "estado_200")
    dois_valores = lren3.assign(valor=[0.01] * 40 + [0.1] * 38)
    with pytest.raises(ValueError, match="mais de um valor"):
        centragem.t9(dois_valores, valores, "estado_200")
    com_semente = lren3.assign(semente=pd.array([0] * 78, dtype="Int64"))
    with pytest.raises(ValueError, match="com semente"):
        centragem.t9(com_semente, valores, "estado_200")


@pytest.mark.rf("RF31")
@pytest.mark.parametrize(
    ("campo", "valor", "mensagem"),
    [
        ("criterio", "intervalo da AB contem 50%", "criterio"),
        ("permuta", "rotulos do teste, em blocos", "permuta"),
        ("ativo", "VALE3", "ativo"),
        ("modelo", "knn", "modelo"),
        ("modelo", "arvore", "modelo"),  # A5: modelo com sementes de treino
        ("blocos", 0, "blocos"),
        ("blocos", 10.0, "blocos"),
        ("semente", "0", "semente"),
        ("semente", -1, "semente"),  # A5
    ],
)
def test_conferir_t9_para_se_o_manifesto_nao_descreve_o_implementado(campo, valor, mensagem):
    valores = manifesto.carregar()
    centragem.conferir_t9(valores)
    valores["t9"] = {**valores["t9"], campo: valor}
    with pytest.raises(ValueError, match=rf"\[t9\] {mensagem}"):
        centragem.conferir_t9(valores)


@pytest.mark.rf("RF31")
def test_conferir_t9_confere_o_gerador_e_t9_chama_a_guarda():
    """Crítica do pacote 13, A7: a guarda do gerador vem antes da origem, e `t9` direto também confere o manifesto."""
    valores = manifesto.carregar()
    valores["intervalo"]["gerador"] = "random.Random"
    with pytest.raises(ValueError, match=r"\[t9\] gerador"):
        centragem.conferir_t9(valores)
    valores = _valores()
    valores["t9"] = {**valores["t9"], "permuta": "rotulos do teste, um a um"}
    with pytest.raises(ValueError, match=r"\[t9\] permuta"):
        centragem.t9(_previsoes(), valores, "estado_200")
