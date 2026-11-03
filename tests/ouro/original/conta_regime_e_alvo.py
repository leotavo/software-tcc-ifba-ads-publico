"""Reconferencia de duas contas da revisao da P-03 (28/09/2026).

1. Regime: dias de alta e de baixa pelo BOVA11 contra a media de 200 pregoes.
2. Alvo do R017: taxa-base de "Compra" no LREN3, no periodo de teste da obra,
   pelas duas leituras possiveis do alvo de 2% em 5 pregoes.
3. Taxa-base do alvo por regime, nos sete ativos.

So leitura sobre os ZIPs anuais do COTAHIST. Nao grava arquivo: escreve na saida padrao.

Uso: python conta_regime_e_alvo.py <pasta com COTAHIST_A2010.ZIP ... COTAHIST_A2025.ZIP>

Limites declarados:
- preco de fechamento bruto (PREULT), sem ajuste de proventos;
- desdobramento tratado por heuristica: salto diario abaixo de -40% ou acima de +67%
  e lido como evento, e a serie anterior e reescalada pela razao do dia;
- mercado a vista (TPMERC 010), codigos BDI 02 e 14.
"""

from __future__ import annotations

import os
import sys
import zipfile

ATIVOS = ["ABEV3", "BOVA11", "EQTL3", "ITSA4", "LREN3", "PETR4", "TOTS3"]
ANOS = range(2010, 2026)
JANELA_MEDIA = 200
HORIZONTE = 5
ALVO = 0.02


def carrega(pasta: str) -> dict[str, list[tuple[str, float, str]]]:
    chave = {a.encode().ljust(12): a for a in ATIVOS}
    series: dict[str, list[tuple[str, float, str]]] = {a: [] for a in ATIVOS}
    for ano in ANOS:
        with zipfile.ZipFile(os.path.join(pasta, f"COTAHIST_A{ano}.ZIP")) as z:
            with z.open(z.namelist()[0]) as f:
                for raw in f:
                    if raw[:2] != b"01":
                        continue
                    ativo = chave.get(raw[12:24])
                    if ativo is None or raw[24:27] != b"010":
                        continue
                    bdi = raw[10:12]
                    if bdi not in (b"02", b"14"):
                        continue
                    series[ativo].append(
                        (raw[2:10].decode(), int(raw[108:121]) / 100.0, bdi.decode())
                    )
    for a in ATIVOS:
        series[a].sort()
    return series


def ajusta(serie: list[tuple[str, float, str]]) -> tuple[list[str], list[float], list[str]]:
    datas = [d for d, _, _ in serie]
    precos = [p for _, p, _ in serie]
    eventos = []
    for i in range(1, len(precos)):
        razao = precos[i] / precos[i - 1]
        if razao < 0.60 or razao > 1.67:
            eventos.append(f"{datas[i]} ({razao - 1:+.0%})")
            for j in range(i):
                precos[j] *= razao
    return datas, precos, eventos


def estados(datas: list[str], precos: list[float]) -> dict[str, bool]:
    """True = alta (fechamento acima da media dos ultimos 200 pregoes, o dia incluso)."""
    out = {}
    soma = 0.0
    for i, p in enumerate(precos):
        soma += p
        if i >= JANELA_MEDIA:
            soma -= precos[i - JANELA_MEDIA]
        if i >= JANELA_MEDIA - 1:
            out[datas[i]] = p > soma / JANELA_MEDIA
    return out


def semestre(data: str) -> str:
    return f"{data[:4]}H{1 if data[4:6] <= '06' else 2}"


def conta_regime(est: dict[str, bool], inicio: str, fim: str) -> None:
    dias = [d for d in sorted(est) if inicio <= d <= fim]
    baixa = [d for d in dias if not est[d]]
    print(f"\n[regime] de {inicio} a {fim}: {len(dias)} dias com media valida; "
          f"{len(baixa)} em baixa ({len(baixa) / len(dias):.1%})")
    seqs, atual = [], 0
    for d in dias:
        if not est[d]:
            atual += 1
        elif atual:
            seqs.append(atual)
            atual = 0
    if atual:
        seqs.append(atual)
    print(f"[regime] sequencias de baixa: {len(seqs)}; com 60 pregoes ou mais: "
          f"{sum(1 for s in seqs if s >= 60)}; maior: {max(seqs) if seqs else 0}")
    por_sem: dict[str, list[bool]] = {}
    for d in dias:
        por_sem.setdefault(semestre(d), []).append(est[d])
    maioria_baixa, forte_baixa, forte_alta, mistos = [], [], [], []
    linhas = []
    for s in sorted(por_sem):
        v = por_sem[s]
        frac_baixa = 1 - sum(v) / len(v)
        trocas = sum(1 for i in range(1, len(v)) if v[i] != v[i - 1])
        linhas.append(f"  {s}: {len(v):3d} dias; baixa {frac_baixa:5.1%}; trocas {trocas}")
        if frac_baixa > 0.5:
            maioria_baixa.append(s)
        if frac_baixa >= 0.8:
            forte_baixa.append(s)
        elif frac_baixa <= 0.2:
            forte_alta.append(s)
        else:
            mistos.append(s)
    print(f"[regime] semestres: {len(por_sem)}; maioria baixa: {len(maioria_baixa)} {maioria_baixa}")
    print(f"[regime] com 80% ou mais em baixa: {len(forte_baixa)} {forte_baixa}; "
          f"com 80% ou mais em alta: {len(forte_alta)}; mistos: {len(mistos)}")
    print("\n".join(linhas))


def taxa_base(datas, precos, filtro) -> tuple[int, float, float]:
    """Devolve (n, taxa pela leitura 'no 5o dia', taxa pela leitura 'em ate 5 dias')."""
    n = a = b = 0
    for i in range(len(precos) - HORIZONTE):
        if not filtro(datas[i]):
            continue
        n += 1
        base = precos[i]
        if precos[i + HORIZONTE] / base - 1 >= ALVO:
            a += 1
        if max(precos[i + 1 : i + HORIZONTE + 1]) / base - 1 >= ALVO:
            b += 1
    return n, (a / n if n else float("nan")), (b / n if n else float("nan"))


def main() -> None:
    pasta = sys.argv[1]
    series = carrega(pasta)
    ajustadas = {}
    print("[dados] ativo: primeiro dia, ultimo dia, pregoes, codigos BDI, eventos lidos como desdobramento")
    for a in ATIVOS:
        datas, precos, eventos = ajusta(series[a])
        ajustadas[a] = (datas, precos)
        bdis = sorted({b for _, _, b in series[a]})
        repetidas = len(datas) - len(set(datas))
        print(f"  {a}: {datas[0]} a {datas[-1]}; {len(datas)}; BDI {bdis}; "
              f"datas repetidas {repetidas}; eventos {eventos or 'nenhum'}")

    est = estados(*ajustadas["BOVA11"])
    conta_regime(est, "20150101", "20251231")
    conta_regime(est, "20160101", "20251231")
    conta_regime(est, "20170101", "20251231")

    datas, precos = ajustadas["LREN3"]
    n, a, b = taxa_base(datas, precos, lambda d: "20181002" <= d <= "20191231")
    print(f"\n[alvo R017] LREN3, de 02/10/2018 a 31/12/2019: {n} dias; "
          f"'no 5o dia' {a:.1%}; 'em ate 5 dias' {b:.1%}; publicado: 164/302 = {164 / 302:.1%}")
    grandes = [f"{datas[i]} ({precos[i] / precos[i - 1] - 1:+.1%})"
               for i in range(1, len(precos))
               if "20181002" <= datas[i] <= "20191231" and abs(precos[i] / precos[i - 1] - 1) > 0.08]
    print(f"[alvo R017] LREN3, variacoes diarias acima de 8% no periodo: {grandes or 'nenhuma'}")

    print("\n[taxa-base por regime] 2015 a 2025, alvo de 2% em 5 pregoes; alta x baixa")
    for ativo in ATIVOS:
        datas, precos = ajustadas[ativo]
        na, a1, b1 = taxa_base(datas, precos, lambda d: "20150101" <= d <= "20251231" and est.get(d) is True)
        nb, a2, b2 = taxa_base(datas, precos, lambda d: "20150101" <= d <= "20251231" and est.get(d) is False)
        print(f"  {ativo}: 'no 5o dia' {a1:.1%} x {a2:.1%}; 'em ate 5 dias' {b1:.1%} x {b2:.1%}; "
              f"dias {na} x {nb}")


if __name__ == "__main__":
    main()
