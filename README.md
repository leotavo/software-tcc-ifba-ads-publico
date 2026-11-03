# Software de avaliação — TCC ADS/IFBA 2026.2

Mede a acurácia balanceada de quatro classificadores nos dias de alta e nos dias de baixa do mercado, em sete
ativos da B3 (2010–2025), e a diferença entre as duas, com intervalo e regra de decisão escritos antes de rodar.
Não recomenda investimentos.

O desenho está no texto do TCC e no ADR-0013 (repositório do texto). Todo o código foi escrito no semestre; nada
foi copiado de trabalho anterior.

## Como rodar

Python 3.14, com as versões de `requirements.lock` (geradas do ambiente de desenvolvimento e iguais às de `[versoes]`
no manifesto):

```bash
python -m pip install --require-hashes -r requirements.lock
python -m pytest
ruff check .
```

`python -m pytest -m "not ouro"` pula a regressão sobre os arquivos reais (cerca de 25 s a mais). Todo teste declara os
requisitos que cobre com `@pytest.mark.rf(...)`; a coleta para se algum não declarar.

## Dados

Ficam em `dados/`, fora do git (direitos e tamanho). O manifesto guarda o nome e o SHA-256 de cada arquivo, e a execução
para se algum faltar ou diferir.

- `COTAHIST_A2010.ZIP` a `COTAHIST_A2025.ZIP`: séries históricas anuais da B3.
- `proventos_b3.csv`: proventos coletados no portal de empresas listadas da B3 em 10/10/2026.

`eventos.csv`, na raiz e no git, lista os desdobramentos, grupamentos e bonificações, com fonte e documento. O arquivo
guarda a razão de ações do documento (`acoes_antes`, `acoes_depois`), e não o fator já calculado: a unidade fica explícita
e o fator sai de uma conta só (antes / depois; 1 para 5 dá 0,2). A coluna `conferido` vale `sim` ou `nao`; `nao` quer
dizer que o documento ainda não foi aberto pelo autor, e a execução congelada exige todas em `sim`. O ajuste multiplica
a abertura e o fechamento de cada pregão até o último dia "com" pelo fator do evento; o último preço da série fica igual
ao bruto.

## Regressão (`tests/ouro/`)

Confere o leitor contra números já publicados no texto (R-1, R-2, R-3 e R-7) e o fechamento "com" dos proventos da LREN3
contra o COTAHIST (T-fator, 73 datas). O oráculo é uma cópia fixada por SHA-256 do script de 28/09, em
`tests/ouro/original/`, com a origem em `ORIGEM.md`; o produto não a importa. `python tests/ouro/gerar_ouro.py` grava
`tests/ouro/diferenca-filtro.txt`, que compara o filtro do produto com o desse script.

## Estado

| Fatia | Saída | Situação |
|---|---|---|
| R0 | manifesto, leitura do COTAHIST, partição no tempo, testes T0, T1 e T2 | feita (`04af149`) |
| R1 | uma linha da Tabela 1 (LREN3 × regressão logística) | em curso: dados lidos e conferidos; LREN3 ajustada por proventos e eventos de capital |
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
