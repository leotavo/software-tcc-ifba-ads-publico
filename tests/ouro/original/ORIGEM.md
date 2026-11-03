# Cópias fixadas (prévias ao produto)

Arquivos copiados, usados só como oráculo da regressão em `tests/ouro/`. O produto não os importa e não implementa as
heurísticas deles (filtro BDI 02 e 14, preço sem FATCOT, reescala por salto).

| Arquivo | Origem | Alteração | SHA-256 da cópia |
|---|---|---|---|
| `conta_regime_e_alvo.py` | repositório do texto, `docs/pesquisa/p03-brutos/conta_regime_e_alvo.py`, *commit* `24f8084` (28/09/2026), SHA-256 `637ffe306c0978d19480c29d3ecefe6445e31b7fdcc32756e2844db0f8c46ee8` | uma palavra na primeira linha da docstring ("revisao"); o código é idêntico | `fecfdffba0a224bb20e93c31511e10f5f07343b2d983da6c580ed79e283f2f69` |

As saídas gravadas que servem de oráculo ficam no mesmo diretório do repositório do texto:
`conta_regime_e_alvo.saida.txt` (28/09/2026) e `regime_teste_r017.saida.txt` (02/10/2026, *commit* `5e9a0fd`). Os
números conferidos estão escritos nos testes, com a linha de origem.
