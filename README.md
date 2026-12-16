# Software de avaliação — TCC ADS/IFBA 2026.2

Mede a acurácia balanceada de quatro classificadores nos dias de alta e nos dias de baixa do mercado, em sete
ativos da B3 (2010–2025), e a diferença entre as duas, com intervalo e regra de decisão escritos antes de rodar.
Não recomenda investimentos.

O desenho está no texto do TCC e no ADR-0013 (repositório do texto). Todo o código foi escrito no semestre; nada
foi copiado de trabalho anterior.

## Para a banca

O registro de trabalho do software, com os nomes internos de cada etapa (pacotes, críticas, decisões), está na
seção "Registro de desenvolvimento". O que o TCC cita está aqui:

- **Execução publicada:** *tag* `execucao-congelada-v2` (*commit* `4d63121`), feita com o código do *commit* `9ca5913`,
  que é a *tag* `manifesto-v4`. Previsões, tabelas e resumos SHA-256 em `congelada/`; as duas tabelas do texto são
  `congelada/medida/tabela-medida.tex` e `tabela-por-ativo.tex`.
- **Identificadores antigos:** os arquivos de `congelada/`, `execucoes.tsv`, um teste de `tests/ouro/` e a mensagem
  da *tag* `execucao-congelada-v2` citam o *commit* `11a8961`. É o mesmo *commit* `9ca5913` com o identificador que
  tinha antes da publicação, que tirou do histórico os dados da B3 e os dados pessoais. Esses arquivos ficam como foram
  gravados, para os resumos SHA-256 continuarem batendo.
- **Diagramas UML:** `docs/uml/` (*commit* `4547cd6`).
- **Testes:** depois da instalação de "Como rodar", `python -m pytest` (de 15 a 22 min, medidos em 15 e 16/12/2026). Os
  testes `ouro` leem os dados da B3, que ficam fora do repositório; sem eles, são pulados. Na *tag*
  `execucao-congelada-v2`, um deles, `tests/ouro/test_proventos_listados.py`, não é pulado e falha sem os dados; na
  `develop` ele foi corrigido.
- **Refazer o estudo:** com os dados da B3, pela seção "Reprodução por terceiro". O estudo é o último comando,
  `python -m avaliacao --fase 3`; os quatro anteriores baixam e conferem os dados. A estimativa deste README para o
  último comando é de 7 min de etapa A, 15 min de etapa B e 1,5 a 2 min da diferença modelo − linha de base (seção
  "Execução congelada" de `docs/registro-de-desenvolvimento.md`).
- **Nomes:** "fase" é a do TCC; "estado do dia" é o dia de alta ou de baixa do TCC.

## Como rodar

Python 3.14, com as versões de `requirements.lock` (geradas do ambiente de desenvolvimento e iguais às de `[versoes]`
no manifesto):

```bash
python -m pip install --require-hashes -r requirements.lock
python -m pip install --no-deps -e .
python -m pytest
ruff check .
```

`python -m pytest -m "not ouro"` pula a regressão sobre os arquivos reais de `dados/`. A suíte inteira levou de 15 a
22 min nas medidas de 15 e 16/12/2026, com e sem os dados; sem `dados/`, os ouro são pulados. Todo teste declara os
requisitos que cobre com `@pytest.mark.rf(...)`; a coleta para se algum não declarar.

O estudo inteiro roda com `python -m avaliacao --fase 3` (a execução congelada; "Execução congelada", em
`docs/registro-de-desenvolvimento.md`). Um terceiro com um clone do repositório refaz tudo pela receita da seção
seguinte.

## Reprodução por terceiro

Decisão do autor de 13/11/2026 (ADR-0013, §6e, no repositório do texto). Na raiz de um clone com acesso ao servidor (a
execução confere a *tag* do manifesto nele, RNF7), depois da instalação de "Como rodar". O primeiro passo é o *checkout*
da *tag* da execução: a história 6 (a reconferência da *tag* com os dados da B3, sem treinar) exige que o código de HEAD
seja o da execução (`codigo_da_execucao`), e, para estes comandos, vale o README da árvore da *tag*:

```bash
git checkout execucao-congelada-v2
python -m avaliacao --baixar
python -m avaliacao --coletar
python -m avaliacao --fatores
python -m avaliacao --historia-6
python -m avaliacao --fase 3
```

- **`--baixar`** traz para `dados/` os 16 ZIPs anuais do COTAHIST do endereço de `[dados] cotahist_endereco` (página de
  séries históricas da B3:
  <https://www.b3.com.br/pt_br/market-data-e-indices/servicos-de-dados/market-data/historico/mercado-a-vista/series-historicas/>).
  Cada arquivo baixa como `<nome>.baixando` e só ganha o nome final se o SHA-256 for o de `[dados.sha256]`; o que já está
  em `dados/` com o SHA-256 certo não baixa de novo, e um arquivo com outros bytes não é trocado. Os ZIPs só passam pelo
  SHA-256: se a B3 republicar um ano com outros bytes, o comando para.
- **`--coletar [PASTA]`** roda, dentro do software, os coletores de `coleta/` (os mesmos das coletas de 10/10 e
  07/11/2026, com as mesmas chamadas ao portal de empresas listadas da B3; só leitura, sem login, cerca de 30 chamadas)
  numa pasta ignorada pelo git (padrão: `dados/recoleta-<data de hoje>/`), cada coletor com o seu registro de chamadas,
  e depois o reconstrutor, que grava em `dados/` os dois arquivos com os nomes e os bytes do manifesto. Se faltar linha
  (o portal revisou ou retirou uma linha), a coleta como veio vai para `dados/` só se der a tabela de fatores versionada
  (`docs/registro-de-desenvolvimento.md`); senão nada é gravado. `--coletar PASTA --sem-rede` refaz o CSV dos eventos e
  a reconstrução a partir do que já está em `PASTA`, sem consultar o portal.
- **`--fatores`** confere a coleta em `dados/` pela tabela de fatores versionada e não grava nada.
- **`--historia-6`** reconfere a *tag* da execução congelada com os dados da B3, sem treinar ("Execução congelada", em
  `docs/registro-de-desenvolvimento.md`). A pasta sem sufixo quer dizer história 6 terminada, aceita ou não: o aceite
  está em `comparacao-com-a-tag.csv` e no código de saída do comando.
- **`--fase 3`** roda o estudo. Pede *commit* limpo (as pastas de `dados/` e `saidas/` são ignoradas pelo git) e os
  bytes do manifesto em todos os arquivos de `dados/` (RF28): com uma coleta que só passou pela tabela de fatores,
  ela para, e a reconferência é a da história 6 (decisão do autor de 16/11/2026). Só com
  os bytes do manifesto as previsões refeitas têm o SHA-256 das da *tag* (elas gravam o SHA-256 do arquivo lido).

## Dados

`fatores.csv` e `cruzamento-proventos.csv` não estão neste repositório: são derivados dos dados da B3, que não podem
ser publicados. Sem `fatores.csv`, `--fatores` e `--historia-6` param, e `--coletar` também para se a coleta do portal
vier com outros bytes. Sem `cruzamento-proventos.csv`, `--fase 3` para na conferência da segunda fonte; o arquivo se
refaz com `python -m avaliacao --cvm`, e a execução só o aceita com o SHA-256 de `[cvm] cruzamento_sha256`. O teste
`test_cruzamento_e_cvm_presos_pelas_chaves_do_manifesto` falha sempre neste repositório, pela falta desse arquivo.

Ficam em `dados/`, fora do git (direitos e tamanho). O manifesto guarda o nome e o SHA-256 de cada arquivo, e a execução
para se algum faltar ou diferir (RF28). Desde 16/11/2026, um arquivo do portal com outros bytes passa pela tabela de
fatores só em `--coletar`, `--fatores` e `--historia-6`.

- `COTAHIST_A2010.ZIP` a `COTAHIST_A2025.ZIP`: séries históricas anuais da B3 (`--baixar`).
- `proventos_b3-2026-11-14.csv`: proventos coletados no portal de empresas listadas da B3 em 14/11/2026, reconstruídos
  na ordem das listas de `coleta/`: as mesmas 1.215 linhas da coleta de 10/10/2026, com os bytes dela (`5f0c…`). Como
  veio, com as linhas empatadas em outra ordem (`08b0…`), fica só na pasta da recoleta.
- `eventos_portal_b3-2026-11-14.csv`: eventos em ações (`stockDividends`) do mesmo portal, coletados em 14/11/2026 nas
  seis emissoras de `[eventos] emissoras_portal`, com os mesmos bytes da coleta de 07/11/2026. A ABEV3 foi consultada
  (HTTP 200) e não tem nenhum evento em ações no portal; o BOVA11 não é ação de emissora e não passa por ele.
- `proventos_b3.csv` (10/10) e `eventos_portal_b3.csv` (07/11): os arquivos da `execucao-congelada-v1`, com os bytes de
  antes; os SHA-256 deles estão no manifesto da *tag* `manifesto-v3`.

## Registro de desenvolvimento

O detalhe e o estado de cada fase (comandos internos, travas, regras, testes e decisões) estão em
[`docs/registro-de-desenvolvimento.md`](docs/registro-de-desenvolvimento.md).

## Glossário

- **Fase:** parte do software que vai da entrada até uma linha de tabela dos Resultados, com seus testes.
- **Manifesto:** `manifesto.toml`; a configuração congelada antes de qualquer modelo rodar sobre 2015–2025.
- **Vazamento:** informação do futuro que chega ao treino e faz o modelo parecer melhor do que é.
- **Purga:** retirada do treino de todo dia cujo rótulo depende de preços do período de teste.
- **Fim do rótulo:** data do quinto fechamento seguinte do próprio ativo; o rótulo do dia depende de preços até ela.
- **Provento:** dividendo ou juros sobre capital próprio; muda o preço sem mudar o valor da empresa.
- **Estado do dia:** alta, se o fechamento do BOVA11 fica acima da média dos seus últimos 200 fechamentos; senão, baixa. O
  TCC chama o dia de estado alta de "dia de alta" e o de estado baixa de "dia de baixa".
- **Rótulo:** "sobe" se algum dos cinco fechamentos seguintes do ativo fica 2% ou mais acima do fechamento do dia; senão,
  "não sobe". Dia sem cinco fechamentos seguintes fica sem rótulo.
- **Atributo:** número calculado só com preços até o dia (médias, MACD, RSI), sempre como razão entre preços.
- **Aquecimento:** os primeiros 34 pregões de cada ativo, fora do treino, porque o MACD com a linha de sinal precisa deles.