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

## Alvo, atributos e estado

- **Tolerância do alvo.** `[alvo] tolerancia` (1e-9) impede que um +2% exato vire "não sobe" por arredondamento. O campo
  entrou no manifesto antes do código que o usa, mas os testes já tinham lido os arquivos reais antes do *commit*. Por
  isso fica registrado: com tolerância 0 ou 1e-9, nenhum rótulo muda nos sete ativos brutos nem na LREN3 ajustada
  (conferido em 03/11/2026).
- **Aquecimento de 34 pregões.** O MACD de 26 com sinal de 9 já tem janela completa no 34º pregão; os 34 do texto tiram
  um pregão a mais do que a conta exige. Fica assim, do lado da cautela: o teste começa em 2015, quando todo ativo já
  passou do aquecimento.
- **Dado inválido para.** Fechamento ausente ou datas fora de ordem param o rótulo, os atributos e o estado, sem
  depender de o T0 ter rodado antes.

## Ensaio da fatia R1

```bash
python -m avaliacao.execucao --ensaio
```

Treina a regressão logística nas validações de 2013 e 2014, com as três tentativas de C, e grava as previsões em
`saidas/` (fora do git), com o início da execução e o *commit* no nome do arquivo. A série é cortada antes de 2015 antes
do ajuste por eventos: nenhum número do ensaio usa preço do período de teste, e um teste confere que o painel inteiro
daria as mesmas previsões. A partição só corta por data e purga; quem decide que linha entra no treino e na avaliação é
uma função só (`linhas_elegiveis`: rótulo presente e fora do aquecimento).

A execução para se algum evento de `eventos.csv` estiver com `conferido = nao` e se houver código fora de *commit*
(arquivo alterado ou novo fora do `.gitignore`, menos o próprio `execucoes.tsv`). Cada execução acrescenta uma linha a
`execucoes.tsv` (no git), com início, fim, *commit*, comando, cortes, linhas, aquecimento tirado, SHA-256 de
`eventos.csv`, de `proventos_b3.csv` e da saída, versões e máquina. Nenhuma linha é apagada: um conserto é um *commit*
novo e uma linha nova. `eventos.csv` fica sem conversão de fim de linha (`.gitattributes`), para o SHA-256 ser o mesmo
em qualquer máquina.

## Regressão (`tests/ouro/`)

Confere o leitor e o estado do dia contra números já publicados no texto (R-1, R-2, R-3 e R-7), o fechamento "com" dos
proventos da LREN3 contra o COTAHIST (T-fator, 73 datas) e a taxa de "sobe" da LREN3 na série bruta (R-4, condição de
origem; depois do ajuste ela muda por construção). O estado do produto é comparado data a data com o do script de 28/09.
Sobre a LREN3 ajustada, o T3 e o T6 conferem que truncar a série e acrescentar um evento posterior não mudam os
atributos de dias anteriores. O oráculo é uma cópia fixada por SHA-256 do script de 28/09, em
`tests/ouro/original/`, com a origem em `ORIGEM.md`; o produto não a importa. `python tests/ouro/gerar_ouro.py` grava
`tests/ouro/diferenca-filtro.txt`, que compara o filtro do produto com o desse script.

## Estado

| Fatia | Saída | Situação |
|---|---|---|
| R0 | manifesto, leitura do COTAHIST, partição no tempo, testes T0, T1 e T2 | feita (`04af149`) |
| R1 | uma linha da Tabela 1 (LREN3 × regressão logística) | em curso: dados lidos e conferidos; LREN3 ajustada por proventos e eventos de capital; alvo, atributos e estado do dia, com T3 a T6; logística com travas e ensaio nas validações de 2013 e 2014 |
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
- **Rótulo:** "sobe" se algum dos cinco fechamentos seguintes do ativo fica 2% ou mais acima do fechamento do dia; senão,
  "não sobe". Dia sem cinco fechamentos seguintes fica sem rótulo.
- **Atributo:** número calculado só com preços até o dia (médias, MACD, RSI), sempre como razão entre preços.
- **Aquecimento:** os primeiros 34 pregões de cada ativo, fora do treino, porque o MACD com a linha de sinal precisa deles.
