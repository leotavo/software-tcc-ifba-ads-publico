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
python -m pip install --no-deps -e .
python -m pytest
ruff check .
```

`python -m pytest -m "not ouro"` pula a regressão sobre os arquivos reais (cerca de 25 s a mais). Todo teste declara os
requisitos que cobre com `@pytest.mark.rf(...)`; a coleta para se algum não declarar.

O estudo inteiro roda com `python -m avaliacao --fase 3` (a execução congelada; seção do pacote 15). Um terceiro com
um clone do repositório refaz tudo pela receita da seção seguinte.

## Reprodução por terceiro (pacote 18)

Decisão do autor de 13/11/2026 (G4, alternativa C, e V3; ADR-0013, §6e, no repositório do texto). Na raiz de um clone com
acesso ao servidor (a execução confere a *tag* do manifesto nele, RNF7), depois da instalação de "Como rodar". O
primeiro passo é o *checkout* da *tag* da execução: a história 6 exige que o código de HEAD seja o da execução
(`codigo_da_execucao`), e o README que vale é o da árvore da *tag* (crítica do pacote 18, A5):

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
- **`--coletar [PASTA]`** roda, dentro do software, os coletores de `coleta/` (os mesmos das coletas de 10/10 e 07/11/2026,
  com as mesmas chamadas ao portal de empresas listadas da B3; só leitura, sem login, cerca de 30 chamadas) numa pasta
  ignorada pelo git (padrão: `dados/recoleta-<data de hoje>/`), cada coletor com o seu registro de chamadas, e depois o
  reconstrutor, que grava em `dados/` os dois arquivos com os nomes e os bytes do manifesto. Se faltar linha (o portal
  revisou ou retirou uma linha), a coleta como veio vai para `dados/` só se der a tabela de fatores versionada (abaixo);
  senão nada é gravado. `--coletar PASTA --sem-rede` refaz o CSV dos eventos e a reconstrução a partir do que já está em
  `PASTA`, sem consultar o portal.
- **`--fatores`** confere a coleta em `dados/` pela tabela de fatores versionada e não grava nada.
- **`--historia-6`** reconfere a *tag* da execução congelada com os dados da B3, sem treinar (seção do pacote 15). A
  pasta sem sufixo quer dizer história 6 terminada, aceita ou não: o aceite está em `comparacao-com-a-tag.csv` e no
  código de saída do comando (A5).
- **`--fase 3`** roda o estudo. Pede *commit* limpo (as pastas de `dados/` e `saidas/` são ignoradas pelo git) e os
  bytes do manifesto em todos os arquivos de `dados/` (RF28): com uma coleta que só passou pela tabela de fatores,
  ela para, e a reconferência é a da história 6 (decisão do autor de 16/11/2026, crítica do pacote 18, A2-A). Só com
  os bytes do manifesto as previsões refeitas têm o SHA-256 das da *tag* (elas gravam o SHA-256 do arquivo lido).

**Tabela de fatores (V3).** `fatores.csv`, na raiz e no git: um fator por provento (somado por data "com" e classe, como no
ajuste, com o valor do portal como veio: a tabela confere a coleta, sem as correções da V1b; nas linhas `corrige`, o fator
aplicado no ajuste difere do da tabela, painel 97, A3) e por evento de capital, nos seis ativos ajustados, na série inteira de cada um (2010–2025; a ABEV3 desde
11/11/2013), com ativo, data "com", tipo (`provento` ou o tipo de `eventos.csv`) e o fator arredondado a
`[dados] fatores_algarismos_significativos` (12) algarismos significativos pela regra dos atributos (V2). São 358 fatores
(coleta de 14/11/2026). O arquivo está preso pelo SHA-256 de `[dados] fatores_sha256` (a tabela só é lida com esses
bytes) e leva `-text` no `.gitattributes`, para um clone do Windows não o trocar para CRLF (crítica do pacote 18,
A4-B). O fator é série derivada de preço e provento (`1 - valor / fechamento com`): a tabela não tem coluna de preço
nem de valor de provento, mas, com o valor do provento, que o portal publica, devolve o fechamento de cada data "com"
ao centavo (`fechamento = valor / (1 - fator)`, nas 338 linhas de provento). A V3 decidiu versioná-la assim, declarada
no ADR frente ao RNF3 e aos termos da B3 (crítica do pacote 18, A7).

- **Quando confere.** Se um arquivo do portal em `dados/` tiver SHA-256 diferente do manifesto, `--coletar`,
  `--fatores` e `--historia-6` (`montar_painel` com `aceitar_coleta`) recalculam a tabela da coleta na série inteira,
  antes de qualquer corte, e param com fator a mais, a menos ou diferente. Com os bytes do manifesto, a
  tabela sai igual por construção e não é recalculada. As execuções registradas (Fase 1, 2, 3 e congelada) não passam
  por ela: exigem os bytes do manifesto (RF28; A2-A). Os ZIPs nunca passam por ela.
- **O que ela não confere** (crítica do pacote 18, A1). O arquivo de eventos em ações do portal não entra no fator (os
  eventos de capital vêm de `eventos.csv`, e nada em `src/` lê esse arquivo; o alarme de saltos também lê
  `eventos.csv`): com outros bytes, ele não é conferido por nada no caminho da tabela, só pela conciliação dos testes
  ouro. E a tabela confere os fatores a 12 algarismos, não o binário do painel: uma coleta com as mesmas linhas noutra
  ordem pode mudar o último bit da soma por data e, com ele, células de atributo e o valor dos proventos listados.
  Quando uma coleta passa pela tabela, `--coletar`, `--fatores` e a história 6 imprimem uma linha que diz isso.
- **Como se refaz** (só por decisão do autor): `fatores.texto(fatores.tabela(bruto, fatores.ativos_ajustados(valores),
  valores))` sobre o COTAHIST lido e conferido. `tests/ouro/test_fatores_e_historia_6_real.py` confere que a coleta real
  dá a versionada, byte a byte.

## Dados

Ficam em `dados/`, fora do git (direitos e tamanho). O manifesto guarda o nome e o SHA-256 de cada arquivo, e a execução
para se algum faltar ou diferir (RF28). Desde o pacote 18, um arquivo do portal com outros bytes passa pela tabela de
fatores só em `--coletar`, `--fatores` e `--historia-6` (A2-A).

- `COTAHIST_A2010.ZIP` a `COTAHIST_A2025.ZIP`: séries históricas anuais da B3 (`--baixar`).
- `proventos_b3-2026-11-14.csv`: proventos coletados no portal de empresas listadas da B3 em 14/11/2026 (V4, pacote
  16), reconstruídos na ordem das listas de `coleta/` (crítica do pacote 16, A2, alternativa C): as mesmas 1.215 linhas da
  coleta de 10/10/2026, com os bytes dela (`5f0c…`). Como veio, com as linhas empatadas em outra ordem (`08b0…`), fica só
  na pasta da recoleta.
- `eventos_portal_b3-2026-11-14.csv`: eventos em ações (`stockDividends`) do mesmo portal, coletados em 14/11/2026 nas
  seis emissoras de `[eventos] emissoras_portal`, com os mesmos bytes da coleta de 07/11/2026. A ABEV3 foi consultada
  (HTTP 200) e não tem nenhum evento em ações no portal; o BOVA11 não é ação de emissora e não passa por ele.
- `proventos_b3.csv` (10/10) e `eventos_portal_b3.csv` (07/11): os arquivos da `execucao-congelada-v1`, com os bytes de
  antes; os SHA-256 deles estão no manifesto da *tag* `manifesto-v3`.

### Segunda fonte de proventos (pacote 17, RF04)

Decisões do autor de 13/11/2026 (ADR-0013 §6e do repositório do texto, item (b), V1a e V1b), passo 0 e painel 96 de
16/11. A segunda fonte é o conjunto IPE da CVM (documentos entregues pela própria emissora): avisos aos acionistas,
comunicados ao mercado e fatos relevantes. A letra da V1a dizia só avisos; eles cobrem 60% das linhas, e o desvio está
declarado no ADR.

```bash
python -m avaliacao --cvm             # baixa o índice IPE (2010 a 2025) e os documentos para dados/cvm-ipe/ e cruza
python -m avaliacao --cvm --sem-rede  # refaz o cruzamento com o que já está em dados/cvm-ipe/
```

`--cvm` usa a rede da CVM (`dados.cvm.gov.br` e o ENET em `rad.cvm.gov.br`, que às vezes devolve uma página vazia no
lugar do arquivo: tenta de novo até `[cvm] tentativas` vezes) e o `pypdf` (4.3.1 na máquina do autor), que só ele importa e
que ainda não está no `requirements.lock`: instale-o à parte para rodar o `--cvm`. Não é execução registrada.

**O cruzamento versionado é o da máquina do autor** (painel 97, A8): `pypdf` 4.3.1, Python 3.14.4 e os índices IPE
baixados em 16/11/2026, com os SHA-256 abaixo (o `--cvm` os imprime; o índice do ano corrente é regerado pela CVM).
Outra versão do `pypdf` ou um índice regerado podem dar outro arquivo, e o `--cvm` grava por cima do versionado. O
terceiro não precisa refazer o `--cvm`: confere pela execução, que lê os dois arquivos versionados.

```text
5a59cfe177e36263fe7ba2e722cf45f2f82b5453e516d15d30871e65cfa58be8  ipe_cia_aberta_2010.zip
d499177fb7ac34708db372582d6a885f11d264cb8add760da2f930958b9cf63d  ipe_cia_aberta_2011.zip
0118951a04a1eb90b58914e133fd0bef7e98350c1df49d502e10455011a70b80  ipe_cia_aberta_2012.zip
369ed51fbb1bccf3d4820dc63882b8aad09762aaab084658cd5de9462a874fcd  ipe_cia_aberta_2013.zip
ec6ac4b2ef19cf69058a4a16fc64efd14bca6c40b50d1ae63ce5647c2ed208bd  ipe_cia_aberta_2014.zip
35442297cf883e17194d026ec459b406ed14162048f88d8373333ac691404154  ipe_cia_aberta_2015.zip
b216fc82aa83206d8c7ded8f7841f1ca70572f0d2b10f0655971854ceab179d7  ipe_cia_aberta_2016.zip
5bdcc18b2c1ef7c5d593633a50d7737e35c22b610fe170dc16384c2d20a1a16b  ipe_cia_aberta_2017.zip
8bc30f64ec4e2b2ec6805de1fa97afd10d8790d2334a6350b71221661ccdf9ea  ipe_cia_aberta_2018.zip
1ece808881dc17f09dfaaa5cd81ee5ff9f96cb705f23787f269ebce24450ee55  ipe_cia_aberta_2019.zip
757704676e462302d7c5234bd48f8ea5fa7a4b2dda7f15b1f882f3025429b910  ipe_cia_aberta_2020.zip
b5ad4dcc2c0376027a23ed372469feaea11bf0dfd7ac75e2bbe99fd6b8f78ee7  ipe_cia_aberta_2021.zip
44e4a5bf88efa6696b9150f4b7fde3693cbf7ec79d511b65a62c0135ac674c5d  ipe_cia_aberta_2022.zip
ef1093983df55399b8ec02255eaa822d941ea797f881d00b8f61f23fb63fb1b0  ipe_cia_aberta_2023.zip
65878657e487ba86b717e93f112a11cf08faf0356ae245ef6e0e72b0fbac80e2  ipe_cia_aberta_2024.zip
0c35b84a576da261d075fa07517da8ae42d40153b33de1235e4065d91f0894cd  ipe_cia_aberta_2025.zip
```

**Regra (V1b, escrita antes do cruzamento, com as emendas de 16/11; tudo em `[cvm]` do manifesto):**

- universo: as linhas da coleta do portal na classe do ativo, com data "com" de 2010 a 2025 (450 na coleta de 14/11);
  cada linha é identificada pelo SHA-256 dos seus bytes, como em `coleta/linhas-proventos.sha256`;
- documentos: os da emissora (códigos CVM; a Ambev tem dois) a até 10 dias da aprovação, antes ou depois, lidos em
  degraus: 1, os avisos; 2, se o 1 não tem documento ou não confere, os comunicados e fatos cujo assunto no índice cita
  provento (`[cvm] assunto_provento`) ou vem vazio;
- confere: algum número do texto fica a **menos** de meia unidade da última casa do valor do portal (o empate vai à mão);
- situações: `confere`, `diverge` e `sem_texto` (vão à conferência manual) e `sem_documento` (nenhum documento
  selecionado: fica com o valor do portal, sem segunda fonte, contada e listada).

**Arquivos versionados:**

- `cruzamento-proventos.csv` (gravado por `--cvm`): uma linha por linha do universo, sem coluna de valor (com o
  documento público, a linha do portal, valor e fechamento "com", se recupera por enumeração do SHA-256, como o
  fechamento já se recupera de `fatores.csv`; painel 97, A5), com a situação, o degrau e o documento que conferiu, os documentos procurados e as duas medidas de acaso: `acaso_vizinho` (o
  valor com uma unidade a mais ou a menos na última casa também "confere" nos documentos da linha) e `acaso_anterior` (o
  valor "confere" nos documentos do anúncio anterior da emissora; `repete` quando o próprio portal repete o valor, fora da
  medida). As medidas só se relatam, por estrato, sem limiar. `documentos` lista os documentos procurados em todos
  os degraus, também quando a linha confere no degrau 1, e o "anúncio anterior" pode trazer o documento da própria
  linha (5 dos 24 `acaso_anterior = sim` do cruzamento de 17/11); nenhuma situação nem contagem muda com isso
  (painel 97, A7).
- `correcoes-proventos.csv` (à mão, como `eventos.csv`): cada linha `diverge` ou `sem_texto` conferida no documento da
  emissora; **vale o documento**: `corrige` faz a execução usar o valor do documento (`eventos.ler_proventos`),
  `confirma` registra que o documento dá o valor do portal e `sem_valor`, que nenhum documento da busca traz o valor
  (fica o do portal, contada à parte); fonte e documento por linha, e `conferido`. Emenda §5c da regra (painel 97, 18/11):
  `valor_documento` em formato brasileiro (ponto sem vírgula para); numa linha de JCP, `base` diz se ele é o bruto ou o
  líquido por ação (com os dois no documento, o bruto; o líquido não leva o `jcp_fator` de novo); `confirma` tem de dar o
  valor do portal pela §3, pelo portal arredondado às casas do documento ou, com o JCP líquido, por portal × `jcp_fator`,
  e `corrige` por nenhum dos três (a decisão sai dessa guarda, `cvm.propor_decisao`, e a execução para numa correção
  incoerente ou de outra linha); uma correção sem a sua linha na coleta lida para a leitura.
- **Presos pelo SHA-256 no manifesto** (painel 97, A2), que o *commit* da execução prende: `[cvm] cruzamento_sha256` e
  `[cvm] regra_sha256` (os parâmetros de `[cvm]` em forma canônica; o universo se confere linha a linha e o código fica
  preso pelo *commit*), exigidos sempre, gravados depois de um `--cvm --sem-rede` que reproduziu o cruzamento de 17/11
  byte a byte (18/11); `[eventos] correcoes_sha256`, depois da última linha conferida e antes da seleção do pacote 20,
  exigido pela Fase 1, pela seleção, pela etapa A e pelo `--congelar`.

**Na execução:** a Fase 1, a seleção da Fase 2 (painel 97, A3) e a etapa A param antes de qualquer cálculo se o
cruzamento não tiver exatamente as linhas do universo ou se faltar conferência
(`cvm.conferir_segunda_fonte`), grava `divergencias-proventos.csv` (as linhas que não conferem, com o valor do portal,
fora da *tag*) e põe as contagens, os estratos e as medidas de acaso no relatório.

**O que a segunda fonte não confere:** a data "com" e o tipo do provento (só o valor escrito num documento perto da
aprovação). Ela é independente da B3 no canal e na transcrição, não na origem: o aviso nasce da mesma emissora.

### A coleta do portal (`coleta/`)

`coleta/` fica fora de `src/`, como registro das coletas: os três coletores (os mesmos de 10/10 e de 07/11/2026), a
biblioteca que eles usam, as listas `linhas-proventos.sha256` e `linhas-eventos.sha256` e o reconstrutor. `--coletar`
os carrega pelo caminho; cada um também roda sozinho, na raiz do repositório, com a mesma pasta nos quatro comandos:

```bash
python coleta/coleta_proventos_b3.py --saida dados/recoleta-AAAA-MM-DD
python coleta/coleta_p6.py --saida dados/recoleta-AAAA-MM-DD
python coleta/achata_p6.py --saida dados/recoleta-AAAA-MM-DD
python coleta/reconstroi.py --recoleta dados/recoleta-AAAA-MM-DD
```

- **Coletar.** Os três primeiros leem o portal e gravam as respostas, os dois CSV e o registro das chamadas na pasta de
  `--saida`. Ela tem de ser ignorada pelo git; os *scripts* recusam outra pasta do repositório, para nenhum dado do portal
  entrar no git e a árvore continuar limpa (a execução para se houver arquivo fora de *commit*).
- **Reconstruir.** O portal pode devolver linhas empatadas em outra ordem e acrescentar linhas com o tempo. Cada lista
  guarda o SHA-256 de cada linha do arquivo registrado, na ordem dele: uma entrada por linha física, com o cabeçalho na
  primeira e com a quebra de linha na conta, sem entrada vazia (1.216 entradas em `linhas-proventos.sha256`, das quais 18
  repetem outra; 23 em `linhas-eventos.sha256`). Nenhum dado fica no repositório. O reconstrutor põe a recoleta na ordem
  registrada, consumindo uma ocorrência por entrada. Linha que sobra (o portal acrescentou) é listada no registro e fica
fora dos bytes gravados: a reprodução usa os bytes do estudo (decisão do autor de 16/11/2026, ADR-0013, §6e, sob o item
(c); crítica do pacote 18, A3). Se faltar linha, ele para e não
  grava nada. Sobras e faltas saem com a chave (ativo ou emissora, último dia "com" e tipo) e o SHA-256 da linha, sem
  valor. Os dois arquivos só vão para `dados/`, com os nomes de `[dados] proventos` e `portal_eventos`, se o SHA-256 final
  de cada um for o de `[dados.sha256]` do manifesto atual (as listas descrevem os bytes de 10/10 e de 07/11, que são os
  da `-v2`); um arquivo de `dados/` com outros bytes só é trocado com `--sobrescrever`. O registro (contagens, sobras,
  faltas e os SHA-256; sem dado) fica em `reconstrucao.saida.txt` na pasta da recoleta, ou no caminho de `--registro`.
- **Dois sentidos de "sobra".** No registro do reconstrutor, sobra é linha do portal que o estudo não tem (descartada);
  na conferência pela tabela (`fatores.diferencas`), sobra é fator a mais, e a tabela para.
- **Um arquivo reconstrói e o outro não.** Com falta num dos dois, os dois vão como vieram pelo caminho da tabela: a
  tabela lê só o de proventos, e o de eventos entra sem conferência, como diz a linha que `--coletar` imprime (A1).
- **Se faltar linha** (o portal revisou ou retirou uma linha antiga), vale a tabela de fatores (`--coletar` faz isso
  sozinho; G4, C, supersede a regra de 11/11 de "mesmo procedimento, não os mesmos bytes").
- **Coleta de 14/11/2026 (V4, pacote 16).** Os três coletores com `--saida dados/recoleta-2026-11-14`: 26 chamadas de
  proventos e 6 de eventos. O reconstrutor não achou sobra nem falta nos dois arquivos (1.216 e 23 entradas) e refez os
  bytes de 10/10 e de 07/11, que o manifesto nomeia com a data da coleta (seção "Dados").
- `python coleta/coleta_proventos_b3.py --saida PASTA --achatar` refaz o CSV de proventos dos JSON já gravados em `PASTA`,
  sem rede; `achata_p6.py` nunca usa a rede. As listas saem de `python coleta/reconstroi.py --gerar-lista ARQUIVO`.

Testes: `tests/test_reconstrutor.py` (CSV sintético: ordem trocada, linha a mais, linha alterada, linha repetida, fim de
arquivo, lista malformada, o comando com manifesto sintético e a recusa de pasta não ignorada), `tests/test_reproducao.py`
(tabela de fatores, `conferir_dados` com os arquivos aceitos, o painel que confere pela tabela só com outros bytes, o
download com servidor trocado, a coleta com os *scripts* trocados, as peças da história 6 e as opções do comando) e
`tests/ouro/test_fatores_e_historia_6_real.py` (a tabela real e o rótulo recolocado nas previsões reais da *tag* `-v1`).

### Verificações fora do estudo (`verificacoes/`)

Um *script* de conferência, fora de `src/`; não muda número do estudo. Lê `src/`, `dados/` e a pasta da execução
congelada em `saidas/` (ou a pasta passada como argumento) e grava em `saidas/verificacoes/`, ignorada pelo git:

- `gb_perturbacao.py`: GB e logística com cinco perturbações relativas de 1e-14 nos atributos; quantas previsões mudam e
  quanto *d* varia.

`sementes_0a9.py` e `jcp_liquido.py` (medidas sobre a `-v1`, 11/11/2026) saíram no pacote 18: a `-v2` faz as duas
mudanças, e eles perderam o objeto (V8; plano §13.6; crítica do pacote 18, A6). Ficam no histórico, no *commit*
`c292301`.

`eventos.csv`, na raiz e no git, lista os desdobramentos, grupamentos e bonificações, com fonte e documento. O arquivo
guarda a razão de ações do documento (`acoes_antes`, `acoes_depois`), e não o fator já calculado: a unidade fica explícita
e o fator sai de uma conta só (antes / depois; 1 para 5 dá 0,2). **Unidade:** razão de ações antes:depois; fator de
preço = antes / depois. O portal dá outra unidade (percentual acrescido: 400 = 1 para 5; 10 = 10 para 11); a conciliação
converte e para se a razão do portal diferir da de `eventos.csv` (`[eventos] tolerancia_portal`). A cisão não tem razão
de ações: o fator vem de `[eventos.cisao]`. A coluna `conferido` vale `sim` ou `nao`; `nao` quer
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
- **Arredondamento (V2 e G9, pacote 16).** Cada atributo vira o decimal mais próximo com
  `[atributos] algarismos_significativos` (12) algarismos significativos (`float(format(x, ".11e"))`), uma vez, em
  `montar_painel`: é a matriz única que os quatro modelos e a Fase 1 leem, antes de qualquer treino. Tira do treino as
  diferenças de ordem 1e-14 que mudavam a escolha do GB; um valor perto da metade da última casa ainda pode virar.
- **JCP líquido (G11, pacote 16).** `[eventos] jcp = "liquido"`: o valor de cada linha `JRS CAP PROPRIO` da coleta é
  multiplicado por `jcp_fator` (0,85; IRRF de 15%, `jcp_fonte`) antes da soma por data "com". Até a `-v1`, bruto.

## Comando único (fatia R1)

A fase 1 roda em duas execuções, com a *tag* do manifesto entre elas:

```bash
python -m avaliacao --fase 1 --ate-selecao
```

Faça o *commit* da linha nova de `execucoes.tsv` e crie a *tag* anotada com a mensagem gravada pela execução, depois
envie-a ao servidor:

```bash
git tag -a manifesto-v1 -F saidas/fase1-<início>-<commit>/mensagem-tag.txt
```

```bash
git push origin manifesto-v1
```

```bash
python -m avaliacao --fase 1
```

**Primeira execução (`--ate-selecao`).** Treina a regressão logística nas validações de 2013 e 2014, com as três
tentativas de C, e escolhe a de maior média simples da AB global das duas validações (a AB do ano, sobre todos os dias
juntos), com empate pela ordem da grade (RF13). Nenhum rótulo, atributo, estado ou previsão da escolha usa preço de 2015
em diante: a série é cortada antes do ajuste por eventos. Os 16 ZIPs, porém, são conferidos por inteiro (SHA-256 e T0)
antes do corte. Depois da escolha, e sem poder pará-la, sai a verificação do RF24: a média das AB dos dois tipos de dia
daria a mesma configuração? Se um tipo de dia fica sem uma das classes, ela sai indefinida, com o motivo. A execução
grava `mensagem-tag.txt`, com o C e o SHA-256 do `selecao.csv`.

**Segunda execução.** Antes de qualquer cálculo, confere a *tag* `manifesto-v1`: anotada; no servidor com o mesmo objeto
e o mesmo *commit*; `manifesto.toml` igual ao dela; mensagem com C e SHA-256 da seleção. Refaz a escolha e para se o C
ou o `selecao.csv` diferirem dos da mensagem. Só então monta o painel inteiro e roda as 22 janelas de teste com o C
escolhido, a medida por tipo de dia (AB nos dias de alta, AB nos de baixa e *d* = baixa − alta, na matriz conjunta), a
tabela de uma linha e o relatório. Assim, o git prova que o C existia antes de qualquer previsão do teste.

Cada execução grava a pasta `saidas/fase1-<início>-<commit>/` (`previsoes-validacao.csv`, `selecao.csv`,
`mensagem-tag.txt` ou `saltos-marcados.csv`, `previsoes-teste.csv`, `tabela-medida.csv` e `relatorio-execucao.md`, e
`SHA256SUMS`) e uma linha
em `execucoes.tsv`, que aponta para o `SHA256SUMS`. A pasta nunca é sobrescrita.

**Forma da tabela.** As AB e as distâncias a 50% ficam em fração (×100 dá pontos) e a distância tem sinal (negativa
abaixo do acaso). Ativo-dias e taxa-base de cada tipo de dia são colunas no CSV; no `.tex` da Fase 3, viram as duas linhas
a mais que o texto descreve, com pontos em duas casas e o *commit* no rodapé. Intervalos, descarte e desfecho saem vazios
até a Fase 3.

**Travas.** A execução para se algum evento de `eventos.csv` estiver com `conferido = nao`, se houver código fora de
*commit* (arquivo alterado ou novo fora do `.gitignore`, menos o próprio `execucoes.tsv`) ou se as previsões de validação
não trouxerem exatamente os anos de `[periodos] validacao`. A partição só corta por data e purga; quem decide que linha
entra no treino e na avaliação é uma função só (`linhas_elegiveis`: rótulo presente e fora do aquecimento). Cada linha de
`execucoes.tsv` traz início, fim, *commit*, comando, cortes, linhas, aquecimento tirado, SHA-256 de `eventos.csv`, de
`proventos_b3.csv` e da saída, versões e máquina. Nenhuma linha é apagada: um conserto é um *commit* novo e uma linha
nova. `eventos.csv` fica sem conversão de fim de linha (`.gitattributes`), para o SHA-256 ser o mesmo em qualquer
máquina. O ensaio de 07/11/2026 (pacote 4) rodou com o comando anterior, `python -m avaliacao.execucao --ensaio`,
retirado no pacote 5; a linha dele fica em `execucoes.tsv`.

**Pacote 6a e a *tag* do manifesto.** Os campos do 6a entraram no manifesto no mesmo *commit* do código que os usa, e
não num *commit* anterior; a ordem fica declarada aqui e no ADR-0014 do repositório do texto. O nome da *tag* exigida mora
só em `[estudo] tag` (hoje `manifesto-v4`, ADR-0016; até a `-v1`, `manifesto-v3`, ADR-0015), que vem antes de qualquer execução. A Fase 1 não muda de número com o 6a
(a LREN3 não tem linha repetida nem tipo listado), mas a reprodução muda de bytes: o SHA-256 de `eventos.csv` registrado
em `execucoes.tsv` passou de `81cc8f…` para `20950a…`, e o arquivo do portal passa a ser exigido em toda execução.

**Estado do 6a (07/11/2026).** A conciliação fecha nos sete ativos desde 07/11/2026: a ITSA4 de
30/05/2018 é uma bonificação de 10%, o DISMES que pula dois na ITSA4 em 26/04/2012 é bonificação mais subscrição
(`notas_dismes`) e os seis grupos de linhas repetidas são parcelas reais (`repetidos_somam`), cada um com a fonte da
companhia anotada no manifesto. Os 15 eventos novos do `eventos.csv` foram conferidos em 07/11/2026 contra os
documentos (data de posição, data ex no COTAHIST e proporção) e estão com `conferido = sim`; o teste
`test_o_6a_fecha_nos_sete_ativos` deixou de ser `xfail`. A *tag* `manifesto-v2` está no servidor desde 07/11/2026.

**Alarme de saltos (RF05, T11).** Salto do dia = abertura / fechamento anterior − 1, na série ajustada. O alarme marca o
dia sem evento de capital com salto acima de 30% (`[eventos] limite_salto_alarme`) e o dia "ex" de um evento cujo salto
ajustado fica igual ou acima da tolerância da razão, 3% (`tolerancia_razao`; a cisão, isenta, só acima de 30%). É só
alarme: não para a execução, e o dia marcado é conferido à mão.
- **Execução** (`python -m avaliacao --fase 1`, rodada completa): o ativo do painel (LREN3) e o BOVA11; grava
  `saltos-marcados.csv` e põe a contagem no relatório.
- **`gerar_ouro.py`** (sete ativos): grava `tests/ouro/saltos-marcados.csv`. A lista sai vazia; o maior salto que sobra é
  o de −22,0% da PETR4 em 09/03/2020, afirmado no teste T11.

## Regressão (`tests/ouro/`)

Confere o leitor e o estado do dia contra números já publicados no texto (R-1, R-2, R-3, R-7 e R-8) e publica uma
contagem que o texto não tinha (R-9); confere ainda o fechamento "com" dos
proventos da LREN3 contra o COTAHIST (T-fator, 73 datas) e a taxa de "sobe" da LREN3 na série bruta (R-4, condição de
origem; depois do ajuste ela muda por construção). O estado do produto é comparado data a data com o do script de 28/09.
Sobre a LREN3 ajustada, o T3 e o T6 conferem que truncar a série e acrescentar um evento posterior não mudam os
atributos de dias anteriores. O oráculo é uma cópia fixada por SHA-256 do script de 28/09, em
`tests/ouro/original/`, com a origem em `ORIGEM.md`; o produto não a importa. `python tests/ouro/gerar_ouro.py` grava
`tests/ouro/diferenca-filtro.txt`, que compara o filtro do produto com o desse script, e grava a conciliação de eventos
dos sete ativos: `mudancas.csv` (toda mudança de DISMES, com a situação), `descartes.csv`, `mudancas-sem-salto.csv` (com
a limitação no cabeçalho), `listados.csv` (datas de `RENDIMENTO` da PETR4; no relatório da Fase 2 desde o pacote 9, conferidas por `test_proventos_listados.py`) e
`conciliacao-pendencias.txt`. A terceira parte grava `saltos-marcados.csv` (alarme nas sete séries ajustadas) e
`taxa-sobe-por-regime.csv` (R-5). Desde o pacote 16 (G3), a saída da cópia fixada do script de 22/10 (oráculo do R-6)
não fica no git, porque lista saltos datados: o teste roda o oráculo na hora, sobre `dados/`; e a coluna `referencia`
(retorno do BOVA11 entre "com" e "ex") saiu dos três CSV da conciliação. O teste RNF3 lê também os cabeçalhos de tabela
dos `.txt` e `.md`. A *tag* `execucao-congelada-v1` segue com os dois.

Do pacote 6: R-6 (maior salto sem evento −22,0%, PETR4; o "37%" do texto é a cisão da EQTL3, e o menor desdobramento
é −66,6%, TOTS3), R-8 (semestres com maioria de baixa: quatro na janela de 2017, a mesma lista começando de 2016 a 2019, seis na de
2015; a cópia de 28/09 roda sobre o estado do produto e a saída confere texto a texto), R-9 (a ABEV3 tem
32 pregões em 2013, contra 34 de aquecimento: nenhum atributo em 2013) e R-5 (grupo 2: a conta de 28/09 sobre a
série bruta dá 31–51% e 40–60%; na série ajustada, 31–51% e 41–62%; a recontagem é condição da 3.3).

## Comando da Fase 2 (pacote 8): seleção dos quatro modelos

```bash
python -m avaliacao --fase 2 --ate-selecao
```

Treina os quatro modelos (logística, árvore, *Random Forest* e *gradient boosting*) nas validações de 2013 e 2014, no
painel conjunto dos sete ativos, cortado antes de 2015. São 12 tentativas, contadas e conferidas contra a soma das grades
(RF30). Árvore e RF treinam com as dez sementes do manifesto; o valor de cada tentativa é a média das AB por semente
(RF14). Refaz também a seleção da Fase 1 (LREN3 × logística). Grava, em `saidas/fase2-<início>-<commit>/`,
`previsoes-validacao.csv` (uma previsão por semente), `contagem-por-ativo.csv`, `selecao.csv`,
`ab-validacao-por-semente.csv`, `estabilidade-gb.csv` (escolha do GB sob cinco perturbações de 1e-14), `fase1/` (seleção
da Fase 1), `mensagem-tag.txt` e `SHA256SUMS`, e uma linha em `execucoes.tsv`.

**Tag do manifesto (ADR-0015 do repositório do texto; `manifesto-v3` em 08/11/2026, `manifesto-v4` no pacote 20, ADR-0016).**
Uma *tag* só prova as duas seleções. A mensagem traz, sem prefixo,
os campos da Fase 1 (`C`, `selecao_sha256`) e, com o prefixo `fase2.`, o valor escolhido de cada modelo, as tentativas que
rodaram (RF30; o número sai publicado na mensagem e no relatório da Fase 2, sem coluna em `execucoes.tsv`), o SHA-256 do
`selecao.csv` e o da matriz de atributos do painel canônico (cortado antes de 2015). Ordem: *commit* do manifesto com
`[estudo] tag = "manifesto-v4"`; `--fase 2 --ate-selecao`; *commit* da linha nova de `execucoes.tsv`; depois

```bash
git tag -a manifesto-v4 -F saidas/fase2-<início>-<commit>/mensagem-tag.txt
```

```bash
git push origin manifesto-v4
```

A Fase 1 completa confere a mesma *tag*.

A previsão da RF roda com um processo: em paralelo, a soma das árvores muda de ordem entre execuções e o escore muda na
última casa. O treino da RF usa todos os processadores, sem efeito no resultado. O GB para se o treino passar de 200.000
linhas, porque a partir daí a biblioteca sorteia.

## Comando da Fase 2 (pacote 9): 22 janelas dos quatro modelos e tabelas sem intervalo

```bash
python -m avaliacao --fase 2
```

**Etapa A, registrada antes da etapa B.** (i) Confere a *tag* de `[estudo] tag` (`manifesto-v4` desde o pacote 20) antes de qualquer cálculo e lê os campos
`fase2.*`; (ii) refaz a seleção dos quatro no painel cortado antes de 2015 e para se o valor de algum modelo, o SHA-256
do `selecao.csv`, o da matriz de atributos ou o número de tentativas diferir da *tag*; (iii) só então monta o painel
inteiro dos sete ativos, marca os saltos de cada ativo na própria série (RF05), lista os proventos tratados como
dividendo sem conferência (`[eventos] tipos_listados`) e treina os quatro modelos nas 22 janelas, cada um com o valor
escolhido, árvore e RF com as dez sementes do manifesto em toda janela (G1, pacote 16; até a `-v1`, mais o índice
da janela); (iv) a linha de base do RF39. Grava `etapa-a.json`
(tentativas, escolhas, aquecimento, referências do ajuste, *tag*, *commit*), o `SHA256SUMS` da pasta e uma linha em
`execucoes.tsv` com o comando `python -m avaliacao --fase 2  # etapa A`. Depois disso, nada mais muda no nível de cima
da pasta.

**Etapa B, no mesmo processo, em `medida/`.** Lê as previsões do disco depois de conferir a pasta contra a linha da
etapa A (o SHA-256 do `SHA256SUMS` tem de ser o `saida_sha256` registrado, cada arquivo listado tem de bater, e cada
arquivo que ela lê tem de estar na lista). Grava `tabela-medida.csv` (RF16 sem intervalo, com amplitude e desvio-padrão
amostral de *d* entre sementes em árvore e RF), `tabela-por-ativo.csv` (RF17), `nota-precisao-recall.csv` (RF18),
`ab-por-janela.csv` (RF27), `verificacoes.csv` (RF23, RF24, RF39, RF40), `relatorio-execucao.md` e o próprio
`SHA256SUMS`, com a linha `python -m avaliacao --fase 2  # etapa B`.

**Só a etapa B, a partir de uma etapa A registrada** (painel 92; serve também à demonstração na defesa):

```bash
python -m avaliacao --fase 2 --medida saidas/fase2-<início>-<commit>
```

Exige *commit* limpo e a *tag*; para se a pasta não tiver linha de etapa A em `execucoes.tsv`, se o `SHA256SUMS` diferir
do registrado ou se algum arquivo listado diferir; grava em `saidas/fase2-medida-<início>-<commit>/`, nunca na pasta de
origem. Testes: `test_pacote_9_fase_2_completa_registra_a_etapa_a_antes_da_etapa_b`,
`test_pacote_9_medida_refaz_a_etapa_b_a_partir_da_etapa_a_registrada` (tabelas iguais byte a byte) e
`test_pacote_9_medida_para_com_origem_adulterada_ou_sem_registro` (RF29, RNF1, história 6).

**Regras da etapa B.** Em árvore e RF, cada número é calculado execução a execução e depois promediado (`[sementes]
agregacao`). A execução é identificada pela coluna `semente_manifesto` das previsões; desde o pacote 16 (G1) ela é
igual à semente do treino em toda janela. A execução para se alguma janela não tiver as dez sementes do manifesto, se a
semente do treino diferir da do manifesto ou se alguma execução tiver linhas diferentes. O desvio-padrão de *d* entre sementes é o amostral
(`ddof=1`, Apêndice A). Tabela por ativo e AB por janela não param quando um recorte fica sem uma das classes: o valor
sai NaN, com o motivo. A precisão sem nenhum "sobe" previsto sai NaN. A AUC é a estatística de Mann-Whitney com postos
médios nos empates, feita com NumPy e pandas. A etapa B roda sem o scikit-learn (G5, pacote 16): ele só é importado
quando um modelo é construído ou treinado (`modelos._sklearn`), e o teste roda a etapa B num processo em que ele não
pode ser importado.

**Linha de base (RF39).** Cada ativo-dia recebe a taxa de "sobe" do ativo no treino da janela (mesma partição, purga e
linhas elegíveis dos modelos). Dois cortes, ambos estritos, na coluna `parametro`: `limiar` (50%, o do manifesto) e
`taxa_global` (a taxa de todos os ativos no treino da janela, onde cortaria um classificador que só conhece o ativo,
treinado com pesos `balanced`). Dentro de um ativo e de um tipo de dia a previsão é constante; a AB conjunta só passa de
50% pela diferença de taxa-base entre os ativos. A AUC da linha de base por tipo de dia não depende do corte e se compara
com a AUC dos modelos (RF40).

**Medição de tempo e persistência** (fora do produto): `python tests/ouro/medicao_tempo.py --registrar` grava
`tests/ouro/medicao-tempo.txt` e `tests/ouro/persistencia-acertos.txt`, e uma linha em `execucoes.tsv`.

## Comando da Fase 3 (pacotes 10 a 14): os 12 intervalos por blocos de datas, o teste de estabilidade, o desfecho e o T9

```bash
python -m avaliacao --fase 3 --medida saidas/fase2-<início>-<commit>
```

A Fase 3 não treina: parte da etapa A registrada da Fase 2, com as mesmas guardas do `--fase 2 --medida` (*commit*
limpo, *tag*, pasta conferida contra `execucoes.tsv`), e grava em `saidas/fase3-medida-<início>-<commit>/` tudo o que a
etapa B da Fase 2 grava, mais `intervalos.csv` (RF19: 4 modelos × AB-alta, AB-baixa e *d*), `replicas.csv` (RF20 e RF42:
réplicas descartadas, taxa de descarte, menor contagem de cada célula tipo de dia × classe nas réplicas, e a maior
diferença entre a média das AB por semente e a razão das somas), `retiradas.csv` (RF21, RF37: as 11 retiradas de cada
modelo), `t9.csv` (RF31: o T9, centragem da medida), `desfechos.csv` (RF22, RF36: desfecho, passo que
decidiu, categoria e direção de *d*, estabilidade, motivo e limites publicados), `intervalos-blocos-20.csv` (RF26: os
12 intervalos com blocos de 20, mesmo esquema de `intervalos.csv`), `diferencas-linha-de-base.csv` (pacote 19, V5: o
intervalo da diferença modelo − linha de base), as linhas do RF25, do RF26 e das diferenças (RF39) no fim de
`verificacoes.csv` (as da Fase 2 ficam iguais, antes delas) e as colunas de intervalo, descarte e desfecho da tabela da
medida preenchidas. Na tabela, os intervalos saem em pontos percentuais com duas casas
(`inferior;superior`), o mesmo `Decimal` que a regra compara; em `intervalos.csv`, em fração e sem arredondar.

**Regras (`intervalo.py`, `[intervalo]` do manifesto).** Cada data vira os acertos e o total de cada célula, por execução;
somas acumuladas dão a soma de cada bloco. Blocos de 10 datas seguidas, começando em qualquer data com nove depois dela
(RF38), sorteados com reposição até o número de datas de teste; o último é truncado. Um sorteio por réplica com
`numpy.random.default_rng(0)`, separado do dos modelos (RF35), **comum às sementes de um modelo e aos quatro modelos**
(as datas de teste são as mesmas; a execução para se não forem). Em árvore e RF, a AB da réplica é a média das AB por
semente (RF14). Réplica com um tipo de dia sem uma das classes é descartada e contada. Intervalo percentil das réplicas
válidas, de 0,05/24 a 1 − 0,05/24, quantil `linear`. As réplicas rodam em lotes de 10.000; o resultado não depende do
lote. No ensaio sobre a etapa A de `084def3` (2.724 datas, B = 100.000): 80 s e 65 MiB de pico rastreado.

**Guardas e leitura (crítica do pacote 10).** A Fase 3 para se o NumPy instalado não for o de `[versoes] numpy` (o mesmo
sorteio só se repete com a mesma versão), se aparecer tipo de dia fora de alta/baixa ou se uma data tiver mais de um
tipo. Com todas as réplicas descartadas, os limites saem vazios e `intervalos.csv` traz o motivo. Os limites são de Monte Carlo: com outra semente do sorteio variam ~0,07 ponto percentual, menos
que a segunda casa em pontos; o "percentil 0,21" do texto é o arredondamento de 0,05/24 = 0,2083%, o valor usado.
Equivalentes conhecidos na mutação (sem caso que os distinga no fluxo de hoje): desligar a conferência da média das AB
contra a razão das somas (igualdade algébrica com as mesmas linhas) e desligar a conferência estimativa × medida.

**Teste de estabilidade no tempo (`intervalo.retiradas`, `desfecho.retiradas_com_categoria`, `[estabilidade]`; pacote
12).** O intervalo de *d* de cada modelo é recalculado 11 vezes, cada vez sem as datas de um ano de 2015 a 2025, no mesmo
nível dos 12 intervalos, com o mesmo B e o mesmo bloco, e com o gerador reiniciado na semente do intervalo a cada
retirada. As datas que ficam formam a série colada, com dois segmentos (um, quando o ano tirado é 2015 ou 2025); **os
blocos não cruzam a emenda**: só começam em datas com nove datas depois delas no mesmo segmento (RF38 por segmento;
ADR-0013, §6e, auditoria externa de 03/11, item (a), que substitui o acréscimo M-4 de 02/11). O texto de
`[estabilidade] emenda` ("blocos sorteados na serie colada") é o de M-4, congelado pela *tag* `manifesto-v3`; por
decisão do autor de 09/11 (crítica do pacote 12, A1, registrada no ADR-0013, §6e), o texto fica e se lê como "blocos
dentro de cada segmento", e a regra executada é a de 03/11, anterior a qualquer execução sobre 2015 em diante. Sem retirada, o sorteio é o mesmo do pacote 10, número a número (conferido nas previsões reais contra a execução
registrada). Retirada que deixa um tipo de dia sem uma das classes é ignorada e listada (RF37); **extensão fora do
texto:** retirada com as duas classes, mas sem réplica válida, também é ignorada e listada, com o motivo. O RF37
sozinho ignora no máximo 3 das 11 retiradas (se as quatro células tipo de dia × classe estivessem cada uma num ano só, o
teste teria no máximo quatro anos com datas); a lista vazia só vem da extensão.
`retiradas.csv` traz, por modelo e ano: datas e segmentos da série colada, situação e motivo, *d* sem o ano (estimativa e
limites em fração), réplicas válidas e descarte, o intervalo publicado (`inferior;superior` em pontos), a categoria dele
e a do intervalo completo (as quatro de `[estabilidade] categorias`, contando a direção), `muda_categoria` e a largura em
pontos contra a do completo (ADR-0013, §6e, acréscimo d). **Unidades de `retiradas.csv`:** `estimativa_d`,
`inferior_d` e `superior_d` em fração, sem arredondar; `d_publicado`, `largura_pp` e `largura_completo_pp` em pontos
percentuais com duas casas; a largura é a diferença dos limites publicados (não o arredondamento da diferença em fração),
e `largura_razao` é a largura sobre a do completo, duas casas, ao par. A Fase 3 para, antes de ler a origem, se `[estabilidade]` não
descrever o teste implementado (retiradas, nível, semente, retirada sem classe, emenda, gatilho e efeito), se faltar ano
com datas de teste ou se houver data fora de 2015–2025. Nas previsões reais, cada ano tem datas e nenhuma retirada deixa
um tipo de dia sem uma das classes. Testes: `tests/test_estabilidade.py` (inícios só no mesmo segmento e nenhum bloco
atravessando a emenda; o mesmo sorteio sem retirada; cada retirada igual à recontagem por força bruta na série colada;
gerador reiniciado; retirada sem classe e sem limites ignoradas; categoria pelo valor publicado, mudança e largura; passo
4 só no passo 3; lista vazia; fronteira pelo publicado, direção na mudança e largura, da crítica do pacote 12), os
testes `test_pacote_12_*` e `test_a5_*` no comando (retirada ignorada até a célula; guarda de `[estabilidade]` antes de
ler a origem) e `tests/ouro/test_estabilidade_real.py`. As 11 retiradas com B = 100.000 custam cerca de 9 min nas
previsões reais (43 a 68 s cada, medido na crítica do pacote 12).

**T9: centragem da máquina de medida (`centragem.py`, `[t9]` do manifesto; RF31; pacote 13).** Confere que, sem
informação, o intervalo da acurácia balanceada contém 50%; não é teste de vazamento (T3 a T8). Nas previsões de LREN3 ×
logística da etapa A, os rótulos do teste são permutados em blocos de 10 datas seguidas dentro de cada janela (o último
bloco truncado): a ordem dos blocos é sorteada com `numpy.random.default_rng(0)`, um gerador só do T9, consumido janela
a janela, com as janelas na ordem do tempo; previsão, escore e tipo de dia ficam com a data. A permutação preserva a
janela, o número de "sobe" de cada janela e a ordem dentro de cada bloco. O gerador é uma instância só do T9; como a
semente é a mesma do `[intervalo]` (0), a sequência de bits é a mesma, e só a primeira réplica do intervalo pode
compartilhar bits com a permutação (efeito medido menor que 1e-5 ponto percentual; crítica do pacote 13, A6). Sobre
essas previsões roda a mesma máquina dos 12 intervalos (bloco, B, quantis e semente do `[intervalo]`). **Critério
(escolha deste pacote para "o intervalo da AB"):** passa se os intervalos de AB-alta e de AB-baixa contêm 50%, pelo valor
publicado, como na regra do desfecho (o limite inferior publicado não passa de 50,00 e o superior não fica abaixo dele);
o intervalo de *d* sai como leitura, frente a 0.

**Centro do nulo (decisão do autor de 09/11, crítica do pacote 13, A1).** A permutação dentro da janela guarda a taxa de
"sobe" de cada janela; a associação entre janelas da taxa de "sobe" com a taxa prevista fica no nulo, e o centro dele
pode não ser 50% (nas previsões reais, a crítica mediu cerca de 2 pontos abaixo de 50 na AB-alta). Por isso o T9 publica
a média das AB das previsões permutadas em 1.000 sorteios da mesma permutação, com um gerador novo na mesma semente (só
estimativas, sem intervalo; o primeiro sorteio é o do T9). O resultado do T9 é o do primeiro sorteio; outro sorteio pode
dar outro resultado. O critério não muda; os 1.000 sorteios são escolha deste pacote, fora do manifesto, e não decidem
nada. **Resolução (A2):** por medida, a folga de cada limite publicado até a referência (`folga_inferior_pp`,
`folga_superior_pp`): um viés da máquina para cima maior que a folga inferior, ou para baixo maior que a superior, faria o
intervalo excluir a referência; menores passam. O T9 roda num ativo só, com intervalos mais largos que os dos sete
ativos.

Se o T9 falhar, a etapa B não para: `t9.csv` (coluna `resultado`), o relatório e a saída do comando dizem "falhou", e a
célula do desfecho de cada modelo na tabela da medida leva " [T9: falhou]" (" [T9: não avaliável]" sem limites);
`desfechos.csv` não muda (crítica do pacote 13, A4). O T9 roda antes dos 12 intervalos (1 a 3 s): um T9 que não roda
para a etapa B antes do resto (A5). A Fase 3 para, antes de ler a origem, se `[t9] criterio` ou `permuta` não forem os
textos implementados, se o ativo não estiver no manifesto, se o modelo não estiver na grade ou tiver sementes de treino,
se o bloco não for inteiro positivo, se a semente não for inteira não negativa ou se o gerador do `[intervalo]` não for o
implementado. `t9.csv` traz, por medida, a estimativa e os limites em fração (sem arredondar), os limites publicados em
pontos, a referência (50 nas AB, 0 em *d*), se a contém, se entra no critério, o resultado, as folgas, o centro do nulo e
os sorteios, réplicas válidas e descarte. Testes: `tests/test_centragem.py` (permutação refeita no teste, sem as funções
do produto, também com a entrada embaralhada e janelas cujo nome não segue o tempo; o bloco truncado inteiro e na ordem;
só o rótulo muda e nenhum cruza a janela; a mesma máquina do intervalo e a taxa de descarte dela; a semente do T9, e não
a do intervalo; centro do nulo refeito no teste, com o primeiro sorteio igual ao do T9, e deslocado por associação
entre janelas; folgas; máquina plantada com +6 pontos e acurácia simples no lugar da AB, que falham; fronteira pelo
valor publicado; *d* fora do critério; "nao avaliavel"; filtros e guardas), os `test_pacote_13_*` no comando e
`tests/ouro/test_reproducao_real.py`.

**Reprodução (RNF1; pacote 13).** O mesmo comando, com a mesma etapa A, o mesmo *commit* e as versões de `[versoes]`, dá
os mesmos números: duas execuções da etapa B gravam os mesmos arquivos, byte a byte, salvo `relatorio-execucao.md`, que
traz horários, duração, segundos e memória. Para conferir uma reprodução, compare os `SHA256SUMS` das duas pastas: só a
linha do relatório difere.

```bash
diff saidas/fase3-medida-<a>/SHA256SUMS saidas/fase3-medida-<b>/SHA256SUMS
```

Testes (`tests/apoio_reproducao.py` para o apoio): `test_pacote_13_reproducao_*` (duas execuções no comando, no mesmo
processo; e duas em processos Python novos, com `PYTHONHASHSEED` 1 e 2, crítica do pacote 13, A3; dados sintéticos; o
relatório igual sem horários, durações e memória) e, em `tests/ouro/test_reproducao_real.py`, duas execuções da etapa B
da Fase 3 em dois processos, sobre a etapa A registrada, com B = 1.000 (plano, §2), mais a conferência byte a byte,
contra a execução registrada da Fase 3, dos arquivos que não dependem do B (tabela por ativo, nota de precisão e
*recall* e AB por janela; `verificacoes.csv` por partes, crítica do pacote 14, A1). Os 12 intervalos com B = 100.000 já são conferidos número a número em
`tests/ouro/test_estabilidade_real.py`. **Fora da reprodução testada:** a etapa A (treino; há testes de partes dela,
como a RF bit a bit e o GB com o número de *threads*), os dados da B3, outra máquina e os arquivos com B = 100.000 além
dos 12 intervalos; a execução congelada completa (etapa A incluída) se repete uma vez, com comparação dos `SHA256SUMS`
(pacote 15, `--comparar`, abaixo).

Testes (`tests/test_intervalo.py`): T10b (blocos contíguos, só o último truncado, inícios de 0 a n − 10; réplica pelas
somas igual à recontagem nas linhas das datas sorteadas, com os sete ativos de cada data), T10 (percentil de Bonferroni
das réplicas do gerador do manifesto; reprodução independente do lote; descarte contado contra a força bruta), T10c (caso
plantado em que a média das AB por semente difere da razão das somas; igualdade nas réplicas do fluxo) e
`test_pacote_10_fase_3_medida_acrescenta_os_intervalos_sem_mudar_as_tabelas_da_fase_2`.

**Desfecho (`desfecho.py`, `[desfecho]` do manifesto; pacote 11).** Por modelo, na ordem do texto; entre os passos que
decidem, vale o primeiro: (1) um tipo de dia sem as duas classes no teste dá "não estimável"; (2) se nenhum dos dois
intervalos de AB fica inteiro acima de 50%, "acerto acima do acaso não demonstrado"; (3) o intervalo de *d* inteiro
abaixo de −10 ou acima de +10 pontos dá "assimetria acima de 10 pontos", com a direção; inteiro entre −10 e +10, sem
tocá-los, "equivalência dentro da margem"; tocando ou cruzando, "inconclusivo frente à margem"; (4) o teste de
estabilidade rebaixa o desfecho do passo 3 a "inconclusivo por instabilidade no tempo" se alguma retirada mudar a
categoria de *d*, contando a direção; a coluna `estabilidade` conta as retiradas válidas que mudam a categoria e as
ignoradas. **Lista vazia** (todas as retiradas ignoradas): o texto só rebaixa quando uma retirada muda a categoria, então
o desfecho do passo 3 fica, com a estabilidade "nao avaliavel" e a marca "[estabilidade não avaliável]" na célula da
tabela da medida (decisão do autor de 09/11, crítica do pacote 12, A3); com alguma retirada ignorada, mas não todas, a
célula diz "[k de 11 retiradas válidas]", e `desfechos.csv` traz `retiradas_validas` e `retiradas_ignoradas`. **Extensão fora do texto:** se o teste tem as duas classes, mas todas as réplicas
foram descartadas, o desfecho é "não estimável" no passo próprio `1b`, com o motivo. Fronteira: `Decimal(repr(float(x))) * 100`, duas casas, ao par,
desigualdade estrita; tocar um limite nunca conta como ultrapassá-lo. **Unidades da tabela da medida:** AB, distância
a 50% e *d* em fração; os três intervalos em pontos percentuais com duas casas ("-0.00" sai "0.00"). A Fase 3 para,
antes de ler a origem, se a fronteira, os seis desfechos e as quatro categorias (na ordem), o acaso ou a margem do
manifesto não forem os implementados. Um modelo sem as duas classes num tipo de dia segue até o desfecho (AB e *d*
vazios, verificações com NaN e o motivo na nota); só a exceção `ClasseAusente` é tolerada, e qualquer outro erro
para. A Fase 2, que não tem desfecho, continua parando nesse caso. Testes: `tests/test_desfecho.py` (casos dos seis desfechos, direção,
fronteira com arredondamento ao par e `np.float64`, rebaixamento, guardas, tolerância só à classe ausente) e, no
comando, os testes `test_pacote_11_*` e `test_a4_sem_intervalo_*`.

**Verificações de sensibilidade (`sensibilidade.py`, `[estado] alternativas` e `[intervalo] blocos_sensibilidade`;
RF25, RF26; pacote 14).** Leituras fora dos 12 intervalos: não mudam os intervalos, o desfecho nem o N1 (ADR-0013, itens
9 e 19). **RF25:** as mesmas previsões, reclassificadas pelas médias de 100 e de 250 fechamentos (as colunas
`estado_100` e `estado_250` que a etapa A grava); dá só o valor de *d* em cada regra, sem intervalo, com o sinal dele e o
da regra de 200 (em árvore e RF, a média das sementes); ao lado, por regra, datas e ativo-dias de cada tipo e as datas de
teste que mudam de tipo. O sinal é o do valor sem arredondar, como a tabela da medida imprime *d*; *d* indefinido (regra
que deixa um tipo de dia sem uma das classes: NaN com o motivo, sem parar) em qualquer das duas regras dá "sinal
indefinido" (crítica do pacote 14, A4). **RF26:** os três intervalos de cada modelo com blocos de 20 datas, na mesma
máquina dos 12 (B, nível, quantil e semente do `[intervalo]`, gerador reiniciado); o desfecho segue os blocos de 10.
**"A categoria" (decisão do autor de 09/11, crítica do pacote 14, A2; ADR-0013, §6e):** o desfecho dos passos 1 a 3 da
regra, com a direção da assimetria, pelo valor publicado; a categoria do intervalo de *d* só conta quando o passo 3
decide (sai como leitura nos dois blocos, em qualquer passo), e o teste de estabilidade é dos blocos de 10 e não se
refaz. Se a categoria muda, a célula do desfecho na tabela da medida leva " [blocos de 20: <desfecho com 20>]" (nota
obrigatória), antes da marca do T9; `desfechos.csv` não muda. As larguras de *d* nos dois blocos (pontos, diferença dos
limites publicados) e a razão mostram quanto o intervalo depende do bloco. **Episódios:** por tipo de dia na regra de
200, as sequências de datas de teste seguidas no mesmo tipo (na ordem das datas de teste, a série que os blocos sorteiam),
com datas, a maior, as de 10 e de 20 datas ou mais (as que um bloco cobre inteiras; A7) e as de 60 ou mais. **Guardas
(A5):** a Fase 3 para, antes de ler a origem, se `[estado] alternativas` não for uma lista de inteiros positivos,
distintos e diferentes de 200, ou se `blocos_sensibilidade` não for inteiro positivo diferente de `blocos`; logo depois de
ler as previsões, e antes do T9 e da pasta de saída, para se o bloco de sensibilidade passar do número de datas de teste
ou se faltar a coluna de uma regra (erro de configuração não deixa pasta em `saidas/`). Os blocos de 20 rodam entre os 12
intervalos e as retiradas (cerca de 40 s com B = 100.000). Testes: `tests/test_sensibilidade.py` (*d* das regras contado
à mão, média das sementes, NaN com motivo, sinal do zero e "sinal indefinido", erro que não é classe ausente para, coluna
ausente e data em dois tipos; episódios contados à mão, com entrada embaralhada; categoria pelo valor publicado, passo 2,
toque da margem, arredondamento que leva à margem, direção, passo 2 nos dois blocos sem nota e sem limites; larguras e
razão ao par; a mesma máquina só com o bloco trocado, na ordem da tabela; bloco do tamanho do teste dá intervalo de um
ponto; guardas), os `test_pacote_14_*` no comando (marca refeita dos dois CSV de intervalos; passo 2 sem nota e passo 3
com nota antes da marca do T9; nada é gravado com erro de configuração) e `tests/ouro/test_sensibilidade_real.py`
(episódios de baixa iguais aos do R-1: 834 datas, 54 sequências, 4 de 60 ou mais, a maior de 154; 17 de 10 ou mais e 11
de 20 ou mais). Nos testes do comando, os blocos de sensibilidade são 10 (o dobro dos 5 dos testes, como 20 é o dobro de
10; A3). A reprodução no ouro confere `verificacoes.csv` por partes: as linhas da Fase 2 e as do RF25 e dos episódios não
dependem do B; as do RF26 com os intervalos, sim (A1).

**Diferença modelo − linha de base (`diferenca.py`, `[linha_de_base]` do manifesto; RF39; V5 e G10, decisões do autor
de 13/11/2026; pacote 19).** Leitura fora da regra de decisão e da família de 12 (`[intervalo] m` segue 12): o passo 2
do desfecho compara cada AB com 50%, e não com a linha de base; esta leitura dá, ao lado, quanto cada modelo fica acima
ou abaixo da linha de base do RF39 (a taxa de "sobe" de cada ativo no treino da janela), com intervalo. Em cada réplica,
a AB-alta, a AB-baixa e o *d* de cada modelo menos os da linha de base, nos dois cortes de `[linha_de_base] cortes`
(`limiar`, 50%, e `taxa_global`, a taxa de todos os ativos no treino da janela). **As réplicas são as dos 12
intervalos:** o mesmo gerador, novo na semente do `[intervalo]`, consumido lote a lote, com o mesmo B e o mesmo bloco,
sobre as mesmas datas; o sorteio é o mesmo, número a número, e modelo e linha de base são recontados nas **mesmas** datas
sorteadas (diferença pareada; sem o pareamento, a variação das duas se somaria). Em árvore e RF, a AB do modelo na
réplica é a média das AB por semente, como nos 12. **Nível:** o dos 12 (percentis 0,05/24 e 1 − 0,05/24, quantil
`linear`), como os blocos de 20 do RF26. **Decisão do autor de 19/11/2026** (crítica do pacote 19, A1; painel 98, X de
J3; ADR-0013, §6e, no repositório do texto): os 24 intervalos (4 modelos × 2 cortes × 3 medidas) ficam, no nível dos 12;
o texto lê só a diferença de AB-alta e AB-baixa nos dois cortes (16), e a de *d* fica na *tag* e em `verificacoes.csv`,
sem leitura no texto. Réplica com um tipo de dia sem uma das classes é descartada inteira (as três medidas) e contada,
como nos 12; como modelo e linha de base têm os mesmos ativo-dias, ela é a mesma nos dois.
`diferencas-linha-de-base.csv` traz, por modelo, linha de base e medida: as estimativas do modelo, da linha de base e da
diferença no teste inteiro, os limites da diferença em fração (sem arredondar), quantis, bloco, B, réplicas válidas,
taxa de descarte e motivo (sem réplica válida, limites vazios). As linhas `intervalo_diferenca_ab` (por tipo de dia) e
`intervalo_diferenca_d` do RF39, no fim de `verificacoes.csv` (depois das do RF26), trazem o intervalo publicado
(`inferior;superior`, pontos percentuais, duas casas, ao par, o mesmo `Decimal` da regra do desfecho) e, na nota, a
unidade ("em pp": as linhas antigas do RF39 trazem AB e *d* em fração) e a estimativa publicada; `modelo` traz
`<modelo>-linha_base_<corte>`. O arquivo vai para a *tag* (lista fechada de
`congelada.arquivos_da_etapa_b`). **Guardas:** a Fase 3 para, antes de ler a origem, se `[linha_de_base]` não descrever
o implementado (os textos de `diferenca`, `replicas`, `nivel` e `decisao`; cortes sem repetição, só os que a etapa A
grava); e, antes das réplicas, se faltar um corte nas previsões da linha de base, se ela vier com semente, se não tiver,
em cada data e célula tipo de dia × classe, os ativo-dias de cada execução de cada modelo (a diferença não seria
pareada) ou se a estimativa dela diferir da do RF39. A guarda do pareamento conta; não confere as chaves (janela, data,
ativo) e roda no fim da etapa B: dois ativos com o mesmo rótulo trocados numa data passariam (crítica do pacote 19, A2;
decisão do autor de 19/11: fica assim, com teste em cada modelo). Nas previsões da etapa A de `084def3` (2.724 datas),
ela passa nos quatro modelos e nos dois cortes, com as mesmas linhas, uma a uma, e o cálculo leva 105 s com B = 100.000
(medido em 18/11/2026 com a suíte de testes rodando ao lado; o *script* imprimiu só a guarda, o tempo, as linhas e as
réplicas válidas, sem a tabela da diferença). Testes: `tests/test_diferenca.py` (limites do modelo refeitos das réplicas
daqui iguais, bit a bit, aos de `intervalo.intervalos`; diferença igual à recontagem por força bruta nas mesmas datas
sorteadas, com sementes; modelo que prevê como a linha de base dá [0; 0] em toda réplica; estimativas contra o RF39;
ordem, nível, bloco e B; independência do lote e um corte só; descarte nos dois lados e sem réplica válida; formato
longo; guardas; e, da crítica do pacote 19: a guarda em cada modelo, e não só no primeiro (A2); o descarte da réplica
inteira, com os limites iguais aos dos 12 deslocados (A4); as previsões recebidas intactas (A4)) e os
`test_pacote_19_*` no comando (com a unidade na nota, o nível impresso e a tabela da seção; A3).

## Execução congelada (pacote 15): o estudo num comando, a repetição e a *tag* com as previsões

```bash
python -m avaliacao --fase 3
```

Sem `--medida`, a Fase 3 é a execução congelada (RNF1, história 1: "rodar o estudo com um comando"). Exige *commit*
limpo e confere a *tag* do manifesto; depois, **antes de qualquer cálculo**, as guardas da Fase 3 (versão do NumPy,
regra de decisão, estabilidade, T9 e verificações): manifesto errado não gasta a etapa A. Roda a etapa A da Fase 2 (a
seleção refeita e conferida contra a *tag*, as 22 janelas dos quatro modelos e a linha de base), registrada em
`execucoes.tsv` com o comando `python -m avaliacao --fase 3  # etapa A`, e, no mesmo processo, a etapa B da Fase 3 em
`medida/`, registrada com `# etapa B`. Grava em `saidas/fase3-<início>-<commit>/`. A etapa A da congelada também serve de
origem para `--fase 2 --medida` e `--fase 3 --medida` (a âncora aceita as duas formas de etapa A). Com B = 100.000, ~7 min
de etapa A e ~15 min de etapa B, mais ~1,5–2 min da diferença modelo − linha de base desde o pacote 19.

**Tabelas em LaTeX (RF16, RF17).** Toda etapa B da Fase 3 grava também `tabela-medida.tex` e `tabela-por-ativo.tex`: só
o `tabular` (com `booktabs`), sem legenda, rótulo nem ambiente flutuante, que ficam no texto (plano §8, P2). A da medida
tem uma linha por modelo (as duas AB, as distâncias a 50%, *d*, amplitude e desvio-padrão de *d* entre sementes, os três
intervalos, o descarte e o desfecho com as marcas) e duas linhas a mais, com os ativo-dias de teste e a taxa-base de cada
tipo de dia (`3-1-desenho.tex`). A por ativo dá as duas AB e *d* de cada modelo em cada ativo, na ordem dos modelos da
tabela. Números em pontos percentuais, duas casas, vírgula decimal (`{,}`), sinal de menos (`$-$`) e ponto de milhar
nos ativo-dias, ao par a partir de `repr`; os intervalos são os da tabela da medida (o `Decimal` da regra); os
desfechos com os nomes do texto ("equivalência dentro da margem", "não estimável"...); "--" onde não há valor
(crítica do pacote 15, A6). O rodapé vem depois do `\end{tabular}`, como parágrafo que quebra linha, e cita o *commit*
das etapas, a *tag* da execução (só na congelada: `congelada.TAG_CONGELADA`, `execucao-congelada-v2` desde o pacote 16,
criada depois sobre o *commit* que leva `congelada/`) e a *tag* do manifesto (ADR-0013, item 4: "o commit e a tag da execução"; A5), com a nota de que *d* é
calculado antes do arredondamento e pode diferir em 0,01 da diferença das AB impressas. Sem pasta nem horário: duas
execuções do mesmo *commit* dão as mesmas tabelas. A largura (13 colunas) fica para o layout do texto.

**Repetição e comparação** (plano §2; crítica do pacote 13, A3):

```bash
python -m avaliacao --comparar saidas/fase3-<a> saidas/fase3-<b>
```

Confere cada pasta contra os próprios `SHA256SUMS` (da etapa A e de `medida/`): arquivo listado ausente ou com outro
SHA-256 e arquivo fora das listas param (crítica do pacote 15, A2). Recusa a mesma pasta nos dois argumentos. Depois,
compara as duas arquivo a arquivo e para se algum diferir além do que pode diferir: o relatório da etapa B, igual com
as linhas voláteis mascaradas (horários, duração, segundos de execução, pico de memória, máquina e o nome da pasta,
`congelada.VOLATEIS_RELATORIO`; G16, pacote 16), e, em `etapa-a.json`, só os campos `inicio`, `fim` e `maquina`. Não
confere o registro (o `--congelar` confere) e não grava nada.

**Pasta parcial (G7, pacote 16).** Cada etapa (Fase 1, seleção da Fase 2, etapa A e etapa B) grava em
`saidas/<pasta>.parcial/` e só a renomeia para `saidas/<pasta>/` depois do `SHA256SUMS`; a linha em `execucoes.tsv` vem
logo depois. Pasta sem o sufixo é etapa completa. A parcial é por etapa: na congelada, se a etapa B falhar, fica
`fase3-…/` sem sufixo (etapa A completa e registrada) com `medida.parcial/` dentro, e `--fase 3 --medida` refaz a etapa
B. Uma falha deixa a `.parcial` para quem a abrir. O *rename* negado pelo sistema (o Windows pode negá-lo logo depois de
gravar) tenta de novo até cinco vezes (crítica do pacote 16, A4).

**A *tag* (G4, decisão do autor de 08/11/2026), na ordem do ADR-0015** (o registro entra no *commit* antes da *tag*):

```bash
python -m avaliacao --fase 3
python -m avaliacao --fase 3
git add execucoes.tsv && git commit -m 'docs: registro das duas execucoes congeladas'
python -m avaliacao --congelar saidas/fase3-<a> saidas/fase3-<b>
git add congelada && git commit -m 'docs: previsoes e resultados da execucao congelada'
git tag -a execucao-congelada-v2 -F congelada/mensagem-tag.txt
git push origin HEAD && git push origin execucao-congelada-v2
```

`--congelar` para, sem gravar nada, se (A2, A3): as duas pastas forem a mesma ou apontarem para a mesma etapa A
registrada; houver código fora de commit; `execucoes.tsv` tiver mudança fora de commit; alguma das duas não tiver as
linhas `--fase 3  # etapa A` e `# etapa B` em `execucoes.tsv` com os `SHA256SUMS` registrados, arquivo adulterado ou
fora das listas; o *commit* das execuções não for ancestral de HEAD ou o código (`src`, `manifesto.toml`,
`eventos.csv`, `pyproject.toml`, `requirements.lock`) tiver mudado entre ele e HEAD; as duas diferirem além do
relatório. Então grava em `congelada/` (versionada, `-text` no `.gitattributes`), primeiro numa pasta temporária,
renomeada no fim (A9): as três previsões (`previsoes-teste.csv`, `previsoes-validacao.csv`,
`previsoes-linha-de-base.csv`) **sem a coluna `rotulo`**, cada campo restante byte a byte, comprimidas com gzip sem data
nem nome (os mesmos bytes com a mesma zlib; este Python usa a zlib-ng; ~7 MiB das ~148 MiB); `etapa-a.json`,
`selecao.csv`, `contagem-por-ativo.csv` e `ab-validacao-por-semente.csv`; em `medida/`, a lista fechada do que a etapa B
grava (as tabelas, as `.tex`, os intervalos, as retiradas, o T9, os desfechos, as diferenças modelo − linha de base
desde o pacote 19, as verificações e o relatório; arquivo fora da lista para; A7); os `SHA256SUMS` registrados das duas etapas (`SHA256SUMS-etapa-a`,
`medida/SHA256SUMS-etapa-b`); `mensagem-tag.txt` e o `SHA256SUMS` da pasta. **Ficam de fora** `saltos-marcados.csv`
(saltos de preço) e `proventos-listados.csv` (valores de provento): os termos da B3 não autorizam publicar dados nem
séries derivadas (`docs/pesquisa/conferencias-pacote-2-2026-11-03.md`, §2, no repositório do texto). A tabela de
fatores, que também é série derivada e devolve o fechamento da data "com" com o valor do provento, fica no git por
decisão do autor (V3, 13/11/2026), declarada no ADR frente a esses termos (seção "Reprodução por terceiro"; crítica
do pacote 18, A7); as outras duas seguem fora. O relatório vai:
desde o pacote 15, a seção dos proventos listados dá ativo, data "com" e tipos, sem o valor (A4). Só passam as colunas
da lista fechada `congelada.COLUNAS_DA_TAG`; coluna nova para a exportação (RNF3). `estado_100`, `estado_250` e o escore
da linha de base (a taxa de "sobe" do treino por ativo e janela) vão, para reconferir o RF25 e o RF39 (decisão do autor
de 10/11, A7). A mensagem traz o *commit* completo, a *tag* do manifesto, as duas pastas, o SHA-256 dos quatro
`SHA256SUMS`, a comparação, se as previsões são iguais às da última etapa A da Fase 2 registrada (A9) e, por arquivo de
previsões, o SHA-256 do original (com rótulo, o registrado) e o do sem rótulo, com o número de linhas. O nome da *tag*
(`congelada.TAG_CONGELADA`) e a pasta ficam no código, porque o manifesto está congelado pela *tag* dele (`manifesto-v4` desde o
pacote 20); um conserto depois da *tag* roda outra congelada, refaz `congelada/` e cria a *tag* seguinte, como a `-v2`
veio das decisões de 13/11/2026 sobre a `-v1` (ADR-0013, §6e).

Quem tem os dados da B3 confere a *tag* rodando a congelada: as previsões refeitas têm de ter o SHA-256 do original
registrado na mensagem. Sem treinar, confere com a história 6 (pacote 18):

```bash
python -m avaliacao --historia-6 [PASTA]
```

Parte da pasta da *tag* (padrão: `congelada/`). Guardas, antes de qualquer cálculo: *commit* limpo, *tag* do manifesto,
as da Fase 3, a pasta conferida pelo `SHA256SUMS` dela e o código de HEAD igual ao do *commit* da execução
(`codigo_da_execucao`, como no `--congelar`), que tem de ser o da mensagem. Depois: monta o painel dos sete ativos (dados
conferidos pelo manifesto ou pela tabela de fatores); recoloca o rótulo nas previsões de teste e da linha de base, logo
depois de `semente_manifesto` (`congelada.com_rotulo`); refaz o alarme de saltos e os proventos listados; e só segue se
os arquivos que a etapa B lê baterem com a *tag*: cinco pelo SHA-256 do `SHA256SUMS-etapa-a` registrado (as previsões
com rótulo têm de voltar ao original da mensagem) e `proventos-listados.csv` pela forma arredondada (ativo, data "com",
tipos e o valor a `[dados] fatores_algarismos_significativos` algarismos), contra o campo
`proventos-listados.csv.arredondado_sha256` que o `--congelar` grava na mensagem da *tag* desde o pacote 18. A *tag* não
leva os valores, e a soma por data depende da ordem das linhas da coleta; numa *tag* sem o campo (a `-v1`), os seis vão
pelos bytes (crítica do pacote 18, A1, X de J2). O rastro da coleta lida (o SHA-256 de cada arquivo do portal, se entrou
pelos bytes do manifesto ou pela tabela, e como os listados foram conferidos) fica em `coleta-lida.txt`, na raiz da
pasta, fora de `medida/`. Então roda a etapa B da Fase 3, **sem linha em `execucoes.tsv`**, e compara cada arquivo
com o `SHA256SUMS-etapa-b` da *tag*: só o relatório pode diferir, nos horários, na máquina, no *commit* com a pasta da
etapa A e no comando. As tabelas citam o *commit* da execução, porque o código é o mesmo. Grava em
`saidas/historia6-<início>-<commit>/` (`etapa-a/`, `medida/`, `coleta-lida.txt` e `comparacao-com-a-tag.csv`) e para se
algum passo não conferir. Leva o tempo da etapa B da *tag* (~15 min com B = 100.000, mais ~1,5–2 min da diferença
modelo − linha de base desde o pacote 19). A `-v1` não tem o comando: a reconferência inteira
vale da `-v2` em diante; sobre a `-v1`, o teste ouro confere a etapa A da história 6 (com o JCP bruto da `-v1`).

**Arquivos versionados sem preço (RNF3; crítica do pacote 15, A1).** A *tag* aponta para um *commit*, e a árvore dele
leva tudo o que `git ls-files` lista. Desde o pacote 15, `tests/ouro/gerar_ouro.py` grava `mudancas.csv`,
`descartes.csv`, `mudancas-sem-salto.csv` e `saltos-marcados.csv` sem `fechamento_com`, `salto`, `provento` e
`residuo` (as tabelas devolvidas aos testes seguem com elas; nenhum teste lia os valores versionados), e
`tests/test_rnf3.py` lê o cabeçalho de todo CSV, TSV e CSV comprimido versionado (e de `congelada/`) contra a lista de
colunas proibidas (`fechamento*`, `abertura*`, `maxima*`, `minima*`, `preco*`, `volume*`, `provento`, `salto`,
`residuo`, `rotulo`). O histórico anterior a 10/11/2026 tem os três CSV com preço; não foi reescrito (RNF5, prova de
autoria; ADR-0013, §6e).

Testes: `tests/test_congelada.py` (retirada do rótulo com os outros campos byte a byte; paradas com aspas, CR, coluna fora
da lista e linha com outro número de campos; gzip sem data nem nome; comparação que aceita só o relatório e os horários
de `etapa-a.json` e recusa escolha, *commit*, tabela, arquivo a mais, relatório só numa pasta e a mesma pasta;
conferência de arquivo adulterado, ausente e fora da lista; conteúdo da *tag* com o relatório e sem saltos e proventos,
mensagem com os `SHA256SUMS` da repetida, lista fechada da etapa B e nada gravado quando para), `tests/test_tex.py`
(pontos ao par, vírgula e sinal de menos, milhar, desfechos do texto, escape, intervalos, as duas tabelas com o rodapé
fora do `tabular`, ordem dos modelos), `tests/test_rnf3.py`, as guardas de git em `tests/test_execucao.py`
(`test_pacote_15_*`: ancestral, código mudado, ramo lateral, registro fora de commit), os `test_pacote_15_*` no comando
(ordem das chamadas e registro das duas etapas; guarda da Fase 3 antes de treinar; `--medida` sobre a etapa A da
congelada; a *tag* da execução só nas `.tex` da congelada; duas congeladas comparadas, adulteradas e fora da lista;
`--congelar` com registro, guardas de procedência e relatório sem valor de provento) e
`tests/ouro/test_congelada_real.py` (as três previsões reais sem rótulo voltam ao original com a coluna recolocada).
História 6: `test_pacote_18_historia_6_*` em `tests/test_main.py` (congelada sintética e `--congelar` de verdade; a etapa B
refeita bate com a *tag* e não registra; para com rótulo trocado, *tag* adulterada ou outro código).

## Estado

| Fatia | Saída | Situação |
|---|---|---|
| R0 | manifesto, leitura do COTAHIST, partição no tempo, testes T0, T1 e T2 | feita (`04af149`) |
| R1 | uma linha da Tabela 1 (LREN3 × regressão logística) | em curso: dados lidos e conferidos; LREN3 ajustada por proventos e eventos de capital; alvo, atributos e estado do dia, com T3 a T6; logística com travas e ensaio nas validações de 2013 e 2014; medida, escolha de C, tabela de uma linha, relatório e comando único (falta a execução sobre as 22 janelas, depois da *tag* do manifesto) |
| R2 | Tabela 1 sem intervalo (4 modelos × 7 ativos) e Tabela 2 | em curso: eventos dos sete ativos (pacote 6), painel conjunto e validações (pacote 7), quatro modelos, sementes, seleção das 12 tentativas e medição de tempo (pacote 8); 22 janelas dos quatro modelos, linha de base, tabela da medida sem intervalo, tabela por ativo, nota, AB por janela e verificações (pacote 9) |
| R3 | Tabela 1 com intervalo e desfecho | em curso: 12 intervalos, descarte e menor contagem (pacote 10); desfecho, fronteira e "não estimável" de ponta a ponta (pacote 11); teste de estabilidade no tempo e rebaixamento do passo 4 (pacote 12); T9 e reprodução (pacote 13); verificações dos blocos de 20 e das regras de estado de 100 e 250 (pacote 14); execução congelada, tabelas em LaTeX, comparação da repetição e conteúdo da *tag* (pacote 15); `-v2`: sementes, arredondamento, JCP líquido, pasta parcial e coleta de 14/11 (pacote 16), segunda fonte de proventos no IPE da CVM e correções conferidas (pacote 17), reprodução por terceiro: ZIPs, coleta no software, tabela de fatores e história 6 (pacote 18), intervalo da diferença modelo − linha de base (pacote 19); fecho da `-v2`: `manifesto-v4`, seleção refeita, duas execuções congeladas e `congelada/` da *tag* `execucao-congelada-v2` (pacote 20) |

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
