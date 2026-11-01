# Software de avaliação — TCC ADS/IFBA 2026.2

Mede a acurácia balanceada de quatro classificadores nos dias de alta e nos dias de baixa do mercado, em sete
ativos da B3 (2010–2025), e a diferença entre as duas, com intervalo e regra de decisão escritos antes de rodar.
Não recomenda investimentos.

O desenho está no texto do TCC e no ADR-0013 (repositório do texto). Todo o código foi escrito no semestre; nada
foi copiado de trabalho anterior.

## Como rodar

```bash
python -m pytest
ruff check .
```

Os arquivos anuais do COTAHIST, da B3 (`COTAHIST_A2010.ZIP` a `COTAHIST_A2025.ZIP`), ficam em `dados/`, fora do git.

## Estado

| Fatia | Saída | Situação |
|---|---|---|
| R0 | manifesto, leitura do COTAHIST, partição no tempo, testes T0, T1 e T2 | em curso |
| R1 | uma linha da Tabela 1 (LREN3 × regressão logística) | — |
| R2 | Tabela 1 sem intervalo (4 modelos × 7 ativos) e Tabela 2 | — |
| R3 | Tabela 1 com intervalo e desfecho | — |

## Glossário

- **Fatia:** parte do software que vai da entrada até uma linha de tabela dos Resultados, com seus testes.
- **Manifesto:** `manifesto.toml`; a configuração congelada antes de qualquer modelo rodar sobre 2015–2025.
- **Vazamento:** informação do futuro que chega ao treino e faz o modelo parecer melhor do que é.
- **Purga:** retirada do treino de todo dia cujo rótulo depende de preços do período de teste.
- **Fim do rótulo:** data do quinto fechamento seguinte do próprio ativo; o rótulo do dia depende de preços até ela.
- **Provento:** dividendo ou juros sobre capital próprio; muda o preço sem mudar o valor da empresa.
- **Estado do dia:** alta, se o fechamento do BOVA11 fica acima da média dos seus últimos 200 fechamentos; senão, baixa.
