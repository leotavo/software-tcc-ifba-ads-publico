# Cópias fixadas (anteriores ao produto, do semestre)

Arquivos copiados, usados só como oráculo da regressão em `tests/ouro/`. O produto não os importa e não implementa as
heurísticas deles (filtro BDI 02 e 14, preço sem FATCOT, reescala por salto).

| Arquivo | Origem | Alteração | SHA-256 da cópia |
|---|---|---|---|
| `conta_regime_e_alvo.py` | repositório do texto, `docs/pesquisa/p03-brutos/conta_regime_e_alvo.py`, *commit* `24f8084` (28/09/2026), SHA-256 `637ffe306c0978d19480c29d3ecefe6445e31b7fdcc32756e2844db0f8c46ee8` | uma palavra na primeira linha da docstring ("revisao"); o código é idêntico | `fecfdffba0a224bb20e93c31511e10f5f07343b2d983da6c580ed79e283f2f69` |
| `conta_saltos.py` | repositório do texto, `docs/pesquisa/p03-brutos/conta_saltos.py`, *commit* `8774dc7` (22/10/2026) | nenhuma | `7cd1335bc47bfddb27943c44efd5172974e25cc3aaccd6851e5e6902feb363ed` |
| `conta_regime_e_alvo.saida.txt` | repositório do texto, `docs/pesquisa/p03-brutos/conta_regime_e_alvo.saida.txt`, *commit* `24f8084` (28/09/2026), SHA-256 `4ff5fcf02602f539ce0e1f4e3ace580957cd241d2d821e989e093322442291be` | recortada às linhas 9 a 83, as que o R-8 confere texto a texto (crítica do resto do pacote 6, B6); saem as linhas 1 a 8 e 84 a 95, com eventos e variações diárias datados (crítica do pacote 16, A3, decisão do autor de 14/11/2026) | `c3dfc96b0cb0e396f7e352cb0b605fe7796623b37c01ee63ebafa5438f9eff41` |

As saídas gravadas que servem de oráculo ficam no mesmo diretório do repositório do texto:
`conta_regime_e_alvo.saida.txt` (28/09/2026) e `regime_teste_r017.saida.txt` (02/10/2026, *commit* `5e9a0fd`). Os
números conferidos estão escritos nos testes, com a linha de origem. O `conta_saltos.py` escrevia só na saída
padrão; a saída dele passou a ser gravada em `tests/ouro/conta_saltos.saida.txt` pelo `gerar_ouro.py` (pacote 6,
plano §3, R-6).
