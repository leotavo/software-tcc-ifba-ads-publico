# Software de avaliação — TCC ADS/IFBA 2026.2

Mede a acurácia balanceada de quatro classificadores nos dias de alta e nos dias de baixa do mercado, em sete
ativos da B3 (2010–2025), e a diferença entre as duas, com intervalo e regra de decisão escritos antes de rodar.
Não recomenda investimentos.

O desenho está no texto do TCC. Todo o código do produto foi escrito no semestre. Os únicos arquivos copiados são os
oráculos da regressão em `tests/ouro/original/`, também do semestre, que o produto não importa (ver `ORIGEM.md` ali).

## Para a banca

O registro de trabalho do software, com os nomes internos de cada etapa (pacotes, críticas, decisões), está na seção
"Registro de desenvolvimento". Os comentários do código (`src/`, `tests/`) e os nomes dos testes usam os mesmos nomes:
"pacote N" é uma etapa de trabalho, e o registro se organiza por pacote; ADR, painéis, críticas e siglas como G4, V5 ou
§6e vêm de documentos do repositório do texto, que não é público. Prefixos de teste como `test_pacote_9_`, `test_a4_` ou
`test_t9_` remetem a esses nomes. O mesmo vale para `coleta/` (o `p6` de `coleta_p6.py` e `achata_p6.py` é o pacote 6) e
para os comentários dos arquivos versionados de `tests/ouro/`. O código ficou com eles para o `src` da `develop` seguir
perto do da *tag* `execucao-congelada-v2`: difere só no texto de duas docstrings (`execucao.py` e `particao.py`), sem
mudar o que a execução faz. Por isso `--congelar`, que exige o código da execução, para na `develop` e roda no
*checkout* da *tag*; o `--historia-6` não roda neste repositório (ver adiante). O que o TCC cita está aqui:

- **Execução publicada:** *tag* `execucao-congelada-v2` (*commit* `4d63121`), feita com o código do *commit* `9ca5913`,
  que é a *tag* `manifesto-v4`. Previsões, tabelas e resumos SHA-256 em `congelada/`; as duas tabelas do texto são
  `congelada/medida/tabela-medida.tex` e `tabela-por-ativo.tex`.
- **Identificadores antigos:** a publicação tirou do histórico os dados da B3 e o e-mail do autor, e com isso todo
  *commit* ganhou outro identificador. Os arquivos gravados antes dela citam os identificadores antigos: os de
  `congelada/`, `execucoes.tsv`, testes e saídas de `tests/ouro/`, `tests/test_rnf3.py`,
  `verificacoes/gb_perturbacao.py` e a mensagem da *tag* `execucao-congelada-v2`. Eles ficam como foram gravados, para
  os resumos SHA-256 continuarem batendo. Os 14 *commits* citados, com o identificador antigo e o deste repositório:
  `11a8961` → `9ca5913` (o da execução publicada), `29f6270` → `54d02e6`, `8a03fea` → `e37002b`, `a9d5e3f` → `0b672fc`,
  `35695d5` → `ab26ab9`, `16c35d8` → `f5abcec`, `084def3` → `8fe0352`, `ac74ec4` → `a1d4f29`, `fd0e9a5` → `1c8c821`,
  `9624b92` → `5f72115`, `0dbfd8d` → `c5069a6`, `e172c38` → `834b772`, `dc5611b` → `da4dc71` e `9a6d8cb` → `6a3727d`.
- **Diagramas UML:** `docs/uml/` (*commit* `bfd986b`).
- **Testes:** depois da instalação de "Como rodar", `python -m pytest` (de 5 a 22 min conforme a máquina, medidos em 15
  e 16/12/2026). Neste repositório, a parte de um teste que confere `cruzamento-proventos.csv` é pulada, porque o
  arquivo não está aqui (ver "Dados"). Os testes `ouro` leem os dados da B3, que ficam fora do repositório; sem eles,
  são pulados. Na *tag* `execucao-congelada-v2`, um deles, `tests/ouro/test_proventos_listados.py`, não é pulado e falha
  sem os dados; na `develop` ele foi corrigido.
- **Refazer o estudo:** com os dados da B3, pela seção "Reprodução por terceiro". O estudo é o último comando,
  `python -m avaliacao --fase 3`, que levou 17 min num clone deste repositório, na máquina do autor, em 16/12/2026.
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

`python -m pytest -m "not ouro"` pula a regressão sobre os arquivos reais de `dados/`. A suíte inteira levou de 5 a
22 min nas medidas de 15 e 16/12/2026, conforme a máquina e a carga; sem `dados/`, os ouro são pulados. Todo teste declara os
requisitos que cobre com `@pytest.mark.rf(...)`; a coleta para se algum não declarar.

O estudo inteiro roda com `python -m avaliacao --fase 3` (a execução congelada; "Execução congelada", em
`docs/registro-de-desenvolvimento.md`). Com os dados da B3, um terceiro refaz o estudo pela receita da seção seguinte.

## Reprodução por terceiro

Na raiz de um clone deste repositório, depois da instalação de "Como rodar". A execução confere a *tag* do manifesto no
servidor de origem do clone (RNF7).

```bash
git checkout execucao-congelada-v2
printf '*.egg-info/\ncruzamento-proventos.csv\n' >> .git/info/exclude
python -m pip install pypdf==4.3.1
python -m avaliacao --baixar
python -m avaliacao --coletar
python -m avaliacao --cvm
python -m avaliacao --fase 3
```

- **`checkout` da *tag*:** o código tem de ser o da execução publicada. O README da *tag* é o antigo; para estes
  comandos, vale este.
- **`.git/info/exclude`:** `--fase 3` exige árvore limpa. A instalação deixa `src/avaliacao.egg-info/` e o `--cvm` grava
  `cruzamento-proventos.csv`, nenhum dos dois versionado. As duas linhas os tiram do `git status` sem mudar nenhum
  arquivo do repositório.
- **`--baixar`** traz para `dados/` os 16 ZIPs anuais do COTAHIST do endereço de `[dados] cotahist_endereco` (página de
  séries históricas da B3:
  <https://www.b3.com.br/pt_br/market-data-e-indices/servicos-de-dados/market-data/historico/mercado-a-vista/series-historicas/>).
  Cada arquivo baixa como `<nome>.baixando` e só ganha o nome final se o SHA-256 for o de `[dados.sha256]`; o que já está
  em `dados/` com o SHA-256 certo não baixa de novo, e um arquivo com outros bytes não é trocado. Os ZIPs só passam pelo
  SHA-256: se a B3 republicar um ano com outros bytes, o comando para.
- **`--coletar [PASTA]`** roda, dentro do software, os coletores de `coleta/` (os mesmos das coletas de 10/10 e
  07/11/2026, com as mesmas chamadas ao portal de empresas listadas da B3; só leitura, sem login, cerca de 30 chamadas)
  numa pasta ignorada pelo git (padrão: `dados/recoleta-<data de hoje>/`), cada coletor com o seu registro de chamadas,
  e depois o reconstrutor, que grava em `dados/` os dois arquivos com os nomes e os bytes do manifesto. Se o portal
  revisou ou retirou uma linha, o comando para: a conferência pela tabela de fatores precisa de `fatores.csv`, que não
  está neste repositório. `--coletar PASTA --sem-rede` refaz o CSV dos eventos e a reconstrução a partir do que já está
  em `PASTA`, sem consultar o portal.
- **`pypdf` e `--cvm`:** o `--cvm` lê os documentos da CVM com o `pypdf` 4.3.1, que fica fora do `requirements.lock`
  porque a execução não o usa. Baixa o índice e os documentos para `dados/cvm-ipe/` e refaz `cruzamento-proventos.csv`;
  a execução só aceita o arquivo com o SHA-256 de `[cvm] cruzamento_sha256`. Com os documentos baixados em novembro de
  2026 (`--cvm --sem-rede`), o arquivo saiu igual; com documentos baixados de novo, isso não foi medido. O `pypdf`
  imprime avisos sobre números mal formados em alguns documentos; eles não mudaram o arquivo.
- **`--fase 3`** roda o estudo. Pede os bytes do manifesto em todos os arquivos de `dados/` (RF28). Medido em 16/12/2026
  num clone deste repositório, com os dados da B3 já baixados: 17 min, e as tabelas e intervalos de
  `saidas/<execução>/medida/` saíram iguais aos de `congelada/medida/`; nos dois `.tex`, só a linha do *commit* muda
  (`11a8961` na *tag*, `4d63121` aqui). A execução acrescenta uma linha a `execucoes.tsv`, que fica modificado.
- **Não rodam neste repositório:** `--fatores` (confere a coleta pela tabela de fatores, `fatores.csv`, que não está
  aqui) e `--historia-6` (a reconferência da *tag*: lê em `congelada/etapa-a.json` o *commit* `11a8961`, que aqui se
  chama `9ca5913`; ver "Identificadores antigos").

## Dados

`fatores.csv` e `cruzamento-proventos.csv` não estão neste repositório: são derivados dos dados da B3, que não podem
ser publicados. O segundo se refaz com `--cvm` (ver "Reprodução por terceiro"); sem o primeiro, `--fatores` e
`--historia-6` não rodam. O teste `test_cruzamento_e_cvm_presos_pelas_chaves_do_manifesto` confere aqui só a regra
`[cvm]` e pula a conferência do `cruzamento-proventos.csv`; no *checkout* da *tag* `execucao-congelada-v2`, ele falha.

Ficam em `dados/`, fora do git (direitos e tamanho). O manifesto guarda o nome e o SHA-256 de cada arquivo, e a execução
para se algum faltar ou diferir (RF28).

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