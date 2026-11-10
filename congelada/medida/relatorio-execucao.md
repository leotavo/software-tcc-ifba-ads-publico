# Relatório da execução — fase 3

## Identificação

- *Commit*: `dc5611b (etapa B); dc5611b (etapa A, em `saidas/fase3-20261110T024939-dc5611b`)`
- *Tag* do manifesto: `manifesto-v3` (objeto `128e90b1b09bee26b1cc43ba87fe33934d0c4a23, commit b39078ea014e12bb13b5eec1133a523076d35e25`)
- Comando: `python -m avaliacao --fase 3  # etapa B`
- Início: 2026-11-10T02:49:39-03:00 (etapa A); 2026-11-10T02:58:51-03:00 (etapa B); fim: 2026-11-10T03:09:38-03:00; duração: 0:10:46 (etapa B)
- Máquina: LEONARDO-JESUS; Windows-11-10.0.26200-SP0; AMD64 Family 23 Model 104 Stepping 1, AuthenticAMD
- Versões: python=3.14.4;numpy=2.4.4;pandas=3.0.2;scikit-learn=1.8.0
- SHA-256 de `eventos.csv`: `f5022b1f509fdc7785bc39b740ed07ae55596261519947c71030048f5f0a94d7`
- SHA-256 de `proventos_b3.csv`: `5f0c9152dab893de8644e57e53962ceb8d7fd79032b5cd6425b33ed40ece8b95`

## Escolha das configurações (RF13, RF24, RF30)

Tentativas avaliadas: 12, contadas nas previsões das validações de 2013 e 2014.
A seleção foi refeita na etapa A e conferida contra a registrada na *tag* (valor de cada modelo,
`selecao.csv`, matriz de atributos e tentativas). `escolhida_tipos` diz o que a média das AB de cada tipo
de dia escolheria (RF24).

```
                modelo        parametro valor       ab  ab_media_tipos motivo  escolhida  escolhida_tipos
             logistica                C  0.01 0.533068        0.518118              True             True
             logistica                C   0.1 0.529874        0.515244             False            False
             logistica                C   1.0 0.525625        0.511510             False            False
                arvore        max_depth     3 0.535856        0.531655             False            False
                arvore        max_depth     5 0.546670        0.535509             False            False
                arvore        max_depth     8 0.548734        0.536972              True             True
         random_forest min_samples_leaf    50 0.539394        0.536493              True             True
         random_forest min_samples_leaf    10 0.534481        0.531269             False            False
         random_forest min_samples_leaf     1 0.527322        0.525767             False            False
hist_gradient_boosting         max_iter    50 0.528560        0.525140              True             True
hist_gradient_boosting         max_iter   100 0.518660        0.515647             False            False
hist_gradient_boosting         max_iter   200 0.514556        0.514949             False            False
```

## Medida no teste, com intervalo (RF14 a RF16, RF19)

Ativos: ABEV3, EQTL3, ITSA4, TOTS3, LREN3, PETR4, BOVA11. Janelas: 22. Linhas de previsão por modelo (árvore e RF com uma
linha por semente): logistica 19068; arvore 190680; random_forest 190680; hist_gradient_boosting 19068.
AB e d de árvore e RF são a média dos valores das dez sementes; amplitude e desvio-padrão amostral
(`ddof=1`) de d descrevem essas dez execuções e não são erro-padrão.

```
                modelo  ativos        configuracao  ab_alta  ab_baixa  distancia_50_alta  distancia_50_baixa         d d_amplitude_sementes d_dp_sementes intervalo_ab_alta intervalo_ab_baixa intervalo_d  descarte                      desfecho  ativo_dias_alta  ativo_dias_baixa  taxa_base_alta  taxa_base_baixa
             logistica       7              C=0.01 0.531024  0.511120           0.031024            0.011120 -0.019904                                          50.92;55.31        47.10;54.81  -6.56;2.23       0.0 equivalencia dentro da margem            13230              5838        0.415495         0.518157
                arvore       7         max_depth=8 0.540212  0.515950           0.040212            0.015950 -0.024262             0.002396      0.000821       52.23;55.87        48.55;54.63  -5.92;1.07       0.0 equivalencia dentro da margem            13230              5838        0.415495         0.518157
         random_forest       7 min_samples_leaf=50 0.552023  0.536228           0.052023            0.036228 -0.015795             0.006758      0.002095       53.42;57.03        50.45;56.76  -5.21;1.95       0.0 equivalencia dentro da margem            13230              5838        0.415495         0.518157
hist_gradient_boosting       7         max_iter=50 0.550152  0.533077           0.050152            0.033077 -0.017075                                          53.29;56.81        50.19;56.42  -5.29;1.78       0.0 equivalencia dentro da margem            13230              5838        0.415495         0.518157
```

## Intervalos por blocos de datas (RF19, RF20, RF35, RF38, RF42)

Percentis das réplicas válidas, quantis 0.002083 e 0.997917 (alfa 0.05 / (2 x 12)). Um sorteio de blocos por réplica, comum aos
quatro modelos e às sementes; em árvore e RF, a AB de cada réplica é a média das AB por semente. Réplica com
um tipo de dia sem uma das classes é descartada e contada. `media_menos_razao_max` confere, nas réplicas,
que a média das AB por semente iguala a razão das somas (mesmas linhas em toda semente). Execução:
67.8 s; pico de memória rastreado 81.8 MiB; lotes de 10000 réplicas.

Os limites são de Monte Carlo: com outra semente do sorteio, variam por volta de 0,07 ponto percentual
(crítica do pacote 10, A3), menos que a segunda casa decimal em pontos. O "percentil 0,21" do texto é o
arredondamento de 0,05/24 = 0,2083%, o valor usado.

```
                modelo   medida  estimativa  inferior  superior  quantil_inferior  quantil_superior  blocos      B  validas motivo
             logistica  ab_alta    0.531024  0.509193  0.553070          0.002083          0.997917      10 100000   100000       
             logistica ab_baixa    0.511120  0.470993  0.548134          0.002083          0.997917      10 100000   100000       
             logistica        d   -0.019904 -0.065610  0.022302          0.002083          0.997917      10 100000   100000       
                arvore  ab_alta    0.540212  0.522344  0.558672          0.002083          0.997917      10 100000   100000       
                arvore ab_baixa    0.515950  0.485517  0.546335          0.002083          0.997917      10 100000   100000       
                arvore        d   -0.024262 -0.059155  0.010736          0.002083          0.997917      10 100000   100000       
         random_forest  ab_alta    0.552023  0.534242  0.570251          0.002083          0.997917      10 100000   100000       
         random_forest ab_baixa    0.536228  0.504477  0.567634          0.002083          0.997917      10 100000   100000       
         random_forest        d   -0.015795 -0.052060  0.019511          0.002083          0.997917      10 100000   100000       
hist_gradient_boosting  ab_alta    0.550152  0.532851  0.568091          0.002083          0.997917      10 100000   100000       
hist_gradient_boosting ab_baixa    0.533077  0.501918  0.564207          0.002083          0.997917      10 100000   100000       
hist_gradient_boosting        d   -0.017075 -0.052949  0.017767          0.002083          0.997917      10 100000   100000       
```

```
                modelo  execucoes  datas  blocos      B  descartadas  taxa_descarte  menor_alta_0  menor_alta_1  menor_baixa_0  menor_baixa_1  media_menos_razao_max
             logistica          1   2724      10 100000            0            0.0          6278          4401           1678           1864           0.000000e+00
                arvore         10   2724      10 100000            0            0.0          6278          4401           1678           1864           4.440892e-16
         random_forest         10   2724      10 100000            0            0.0          6278          4401           1678           1864           4.440892e-16
hist_gradient_boosting          1   2724      10 100000            0            0.0          6278          4401           1678           1864           0.000000e+00
```

## T9: centragem da máquina de medida (RF31)

Nas previsões de LREN3 x logistica, os rótulos do teste são permutados em blocos de
10 datas seguidas dentro de cada janela (o último bloco truncado), com
`numpy.random.default_rng(0)`, consumido janela a janela (uma instância só do T9; com a
mesma semente do `[intervalo]`, a sequência de bits é a mesma, e só a primeira réplica do intervalo pode
compartilhar bits com a permutação: efeito medido menor que 1e-5 ponto percentual, crítica do pacote 13, A6);
previsão e tipo de dia ficam com a data. Sobre essas previsões, a mesma máquina e o mesmo nível dos 12
intervalos (bloco, B, quantis e semente do `[intervalo]`). Critério (`[t9] criterio`): os intervalos de
AB-alta e de AB-baixa contêm 50%, pelo valor publicado (o inferior não passa de 50,00 e o superior não fica
abaixo dele); o de d sai como leitura, frente a 0. T9 confere a centragem da medida, e não o vazamento: se
falhar, a etapa B não para, e a célula do desfecho na tabela da medida leva a marca.
**Resultado: passou.** Execução: 3.3 s. Os limites, em fração e sem
arredondar, estão em `t9.csv`.

**Centro do nulo (decisão do autor de 09/11, crítica do pacote 13, A1).** A permutação dentro da janela
preserva a taxa de "sobe" de cada janela; a associação entre janelas da taxa de "sobe" com a taxa prevista
fica no nulo, cujo centro pode não ser 50%. Média das AB das previsões permutadas, com a mesma permutação e
a mesma semente (o primeiro sorteio é o do T9; só estimativas): ab_alta 47.89; ab_baixa 49.32 (pontos percentuais; 1000 sorteios). O resultado acima é
o do primeiro sorteio; outro sorteio pode dar outro resultado. O critério não muda.

**Resolução (crítica do pacote 13, A2).** Um viés da máquina maior que a folga de um limite publicado até
50 faria o intervalo excluir 50; menores passam. Folgas em pontos percentuais:
ab_alta: para cima 3.77, para baixo 5.80; ab_baixa: para cima 4.65, para baixo 7.29. O T9 roda num ativo só, com intervalos mais largos que os dos sete ativos.

```
  medida  estimativa   publicado referencia_pp contem_referencia no_criterio folga_inferior_pp folga_superior_pp  centro_nulo  validas  taxa_descarte
 ab_alta    0.509935 46.23;55.80         50.00               sim         sim              3.77              5.80     0.478865   100000            0.0
ab_baixa    0.512073 45.35;57.29         50.00               sim         sim              4.65              7.29     0.493219   100000            0.0
       d    0.002138  -7.33;7.89          0.00               sim         nao              7.33              7.89     0.014354   100000            0.0
```

## Teste de estabilidade no tempo (RF21, RF37)

O intervalo de d de cada modelo é recalculado 11 vezes, cada vez sem as datas de um ano de 2015 a 2025,
no mesmo nível, com o mesmo B e o mesmo bloco, e com o gerador reiniciado na semente do intervalo a cada
retirada. As datas que ficam formam a série colada (`segmentos`: datas antes e depois do ano tirado); os
blocos não cruzam a emenda: só começam em datas com 9 datas depois delas no mesmo
segmento (ADR-0013, §6e, auditoria externa de 03/11, item (a); o texto de `[estabilidade] emenda` é o do
acréscimo M-4, de 02/11, congelado pela *tag*, e se lê como "blocos dentro de cada segmento", por decisão
do autor de 09/11). Retirada que deixa um tipo de dia sem uma das classes é ignorada e listada (RF37);
extensão fora do texto: retirada com as duas classes, mas sem réplica válida, também. O RF37 sozinho ignora
no máximo 3 das 11 retiradas; a lista vazia só vem da extensão. A categoria de cada retirada vem do valor
publicado, com as quatro categorias de `[estabilidade]` (a direção conta); `muda_categoria` compara com a do
intervalo completo. A mudança só rebaixa o desfecho do passo 3; nos outros passos, a linha é leitura.
**Unidades de `retiradas.csv`:** `estimativa_d`, `inferior_d` e `superior_d` em fração, sem arredondar;
`d_publicado`, `largura_pp` e `largura_completo_pp` em pontos percentuais com duas casas; a largura é a
diferença dos limites publicados (não o arredondamento da diferença em fração); `largura_razao` é a largura
sobre a do completo, duas casas, ao par. Execução: 530.6 s para as 11 retiradas.

```
                modelo  ano_retirado segmentos situacao d_publicado                   categoria_d muda_categoria largura_pp largura_completo_pp largura_razao  validas  taxa_descarte motivo
             logistica          2015      2478   valida  -8.33;1.12 equivalencia dentro da margem            nao       9.45                8.79          1.08   100000            0.0       
                arvore          2015      2478   valida  -6.80;1.08 equivalencia dentro da margem            nao       7.88                6.99          1.13   100000            0.0       
         random_forest          2015      2478   valida  -6.66;1.11 equivalencia dentro da margem            nao       7.77                7.16          1.09   100000            0.0       
hist_gradient_boosting          2015      2478   valida  -6.47;1.36 equivalencia dentro da margem            nao       7.83                7.07          1.11   100000            0.0       
             logistica          2016  246+2229   valida  -5.94;2.86 equivalencia dentro da margem            nao       8.80                8.79          1.00   100000            0.0       
                arvore          2016  246+2229   valida  -5.47;1.62 equivalencia dentro da margem            nao       7.09                6.99          1.01   100000            0.0       
         random_forest          2016  246+2229   valida  -4.86;2.48 equivalencia dentro da margem            nao       7.34                7.16          1.03   100000            0.0       
hist_gradient_boosting          2016  246+2229   valida  -4.90;2.37 equivalencia dentro da margem            nao       7.27                7.07          1.03   100000            0.0       
             logistica          2017  495+1983   valida  -6.49;2.53 equivalencia dentro da margem            nao       9.02                8.79          1.03   100000            0.0       
                arvore          2017  495+1983   valida  -6.64;0.59 equivalencia dentro da margem            nao       7.23                6.99          1.03   100000            0.0       
         random_forest          2017  495+1983   valida  -5.60;1.73 equivalencia dentro da margem            nao       7.33                7.16          1.02   100000            0.0       
hist_gradient_boosting          2017  495+1983   valida  -5.59;1.76 equivalencia dentro da margem            nao       7.35                7.07          1.04   100000            0.0       
             logistica          2018  741+1738   valida  -6.70;2.39 equivalencia dentro da margem            nao       9.09                8.79          1.03   100000            0.0       
                arvore          2018  741+1738   valida  -6.23;0.93 equivalencia dentro da margem            nao       7.16                6.99          1.02   100000            0.0       
         random_forest          2018  741+1738   valida  -5.11;2.10 equivalencia dentro da margem            nao       7.21                7.16          1.01   100000            0.0       
hist_gradient_boosting          2018  741+1738   valida  -5.08;2.16 equivalencia dentro da margem            nao       7.24                7.07          1.02   100000            0.0       
             logistica          2019  986+1490   valida  -5.99;2.87 equivalencia dentro da margem            nao       8.86                8.79          1.01   100000            0.0       
                arvore          2019  986+1490   valida  -5.86;1.28 equivalencia dentro da margem            nao       7.14                6.99          1.02   100000            0.0       
         random_forest          2019  986+1490   valida  -5.41;1.90 equivalencia dentro da margem            nao       7.31                7.16          1.02   100000            0.0       
hist_gradient_boosting          2019  986+1490   valida  -5.31;1.88 equivalencia dentro da margem            nao       7.19                7.07          1.02   100000            0.0       
             logistica          2020 1234+1241   valida  -6.35;2.71 equivalencia dentro da margem            nao       9.06                8.79          1.03   100000            0.0       
                arvore          2020 1234+1241   valida  -6.12;1.32 equivalencia dentro da margem            nao       7.44                6.99          1.06   100000            0.0       
         random_forest          2020 1234+1241   valida  -5.51;2.11 equivalencia dentro da margem            nao       7.62                7.16          1.06   100000            0.0       
hist_gradient_boosting          2020 1234+1241   valida  -5.55;1.79 equivalencia dentro da margem            nao       7.34                7.07          1.04   100000            0.0       
             logistica          2021  1483+994   valida  -6.56;2.68 equivalencia dentro da margem            nao       9.24                8.79          1.05   100000            0.0       
                arvore          2021  1483+994   valida  -6.48;0.99 equivalencia dentro da margem            nao       7.47                6.99          1.07   100000            0.0       
         random_forest          2021  1483+994   valida  -5.55;2.20 equivalencia dentro da margem            nao       7.75                7.16          1.08   100000            0.0       
hist_gradient_boosting          2021  1483+994   valida  -5.91;1.61 equivalencia dentro da margem            nao       7.52                7.07          1.06   100000            0.0       
             logistica          2022  1730+744   valida  -6.16;3.52 equivalencia dentro da margem            nao       9.68                8.79          1.10   100000            0.0       
                arvore          2022  1730+744   valida  -5.14;2.39 equivalencia dentro da margem            nao       7.53                6.99          1.08   100000            0.0       
         random_forest          2022  1730+744   valida  -5.09;2.96 equivalencia dentro da margem            nao       8.05                7.16          1.12   100000            0.0       
hist_gradient_boosting          2022  1730+744   valida  -5.00;2.87 equivalencia dentro da margem            nao       7.87                7.07          1.11   100000            0.0       
             logistica          2023  1980+496   valida  -7.34;1.92 equivalencia dentro da margem            nao       9.26                8.79          1.05   100000            0.0       
                arvore          2023  1980+496   valida  -6.24;1.20 equivalencia dentro da margem            nao       7.44                6.99          1.06   100000            0.0       
         random_forest          2023  1980+496   valida  -5.56;2.07 equivalencia dentro da margem            nao       7.63                7.16          1.07   100000            0.0       
hist_gradient_boosting          2023  1980+496   valida  -5.53;2.05 equivalencia dentro da margem            nao       7.58                7.07          1.07   100000            0.0       
             logistica          2024  2228+245   valida  -6.80;2.30 equivalencia dentro da margem            nao       9.10                8.79          1.04   100000            0.0       
                arvore          2024  2228+245   valida  -5.66;1.57 equivalencia dentro da margem            nao       7.23                6.99          1.03   100000            0.0       
         random_forest          2024  2228+245   valida  -4.74;2.70 equivalencia dentro da margem            nao       7.44                7.16          1.04   100000            0.0       
hist_gradient_boosting          2024  2228+245   valida  -4.73;2.55 equivalencia dentro da margem            nao       7.28                7.07          1.03   100000            0.0       
             logistica          2025      2479   valida  -7.07;2.14 equivalencia dentro da margem            nao       9.21                8.79          1.05   100000            0.0       
                arvore          2025      2479   valida  -6.62;0.53 equivalencia dentro da margem            nao       7.15                6.99          1.02   100000            0.0       
         random_forest          2025      2479   valida  -5.40;1.82 equivalencia dentro da margem            nao       7.22                7.16          1.01   100000            0.0       
hist_gradient_boosting          2025      2479   valida  -5.82;1.30 equivalencia dentro da margem            nao       7.12                7.07          1.01   100000            0.0       
```

## Desfecho (RF22, RF36)

Regra de `3-1-desenho.tex`, por modelo; entre os passos que decidem, vale o primeiro: (1) tipo de dia sem as
duas classes no teste; (2) nenhum intervalo de AB inteiro acima de 50%; (3) o intervalo de d frente a ±10
pontos, com a direção da assimetria; (4) o teste de estabilidade rebaixa o desfecho do passo 3. Cada limite é
comparado pelo valor publicado: `Decimal(repr(float(x))) * 100`, duas casas, arredondamento ao par,
desigualdade estrita (tocar nunca conta como ultrapassar). **Unidades da tabela da medida:** AB, distância a
50% e d em fração; os três intervalos em pontos percentuais com duas casas, o valor que a regra compara;
`intervalos.csv` traz os limites em fração, sem arredondar. **Passo 4:** a coluna `estabilidade` conta as
retiradas válidas que mudam a categoria de d e as ignoradas. Sem nenhuma retirada válida (todas ignoradas), o
desfecho do passo 3 fica, com a estabilidade "nao avaliavel" e a marca "[estabilidade não avaliável]" na
célula; com alguma ignorada, mas não todas, a célula diz "[k de 11 retiradas válidas]". Passo `1b`
(extensão fora do texto): o teste tem as duas classes, mas todas as réplicas foram descartadas; sem
intervalo, o desfecho é "não estimável".

```
                modelo                      desfecho passo                   categoria_d direcao                             estabilidade retiradas_validas retiradas_ignoradas motivo ab_alta_publicado ab_baixa_publicado d_publicado
             logistica equivalencia dentro da margem     3 equivalencia dentro da margem         nenhuma de 11 retiradas muda a categoria                11                   0              50.92;55.31        47.10;54.81  -6.56;2.23
                arvore equivalencia dentro da margem     3 equivalencia dentro da margem         nenhuma de 11 retiradas muda a categoria                11                   0              52.23;55.87        48.55;54.63  -5.92;1.07
         random_forest equivalencia dentro da margem     3 equivalencia dentro da margem         nenhuma de 11 retiradas muda a categoria                11                   0              53.42;57.03        50.45;56.76  -5.21;1.95
hist_gradient_boosting equivalencia dentro da margem     3 equivalencia dentro da margem         nenhuma de 11 retiradas muda a categoria                11                   0              53.29;56.81        50.19;56.42  -5.29;1.78
```

## Verificações de sensibilidade, fora dos 12 intervalos (RF25, RF26)

**Regras de estado alternativas (RF25).** As mesmas previsões, reclassificadas pelas médias de
100 e 250 fechamentos (as colunas `estado_<n>` gravadas na etapa A); só o número de fechamentos muda.
Dá só o valor de d em cada regra, sem intervalo, com o sinal dele e o da média de 200; em árvore e RF, a
média das sementes. O sinal é o do valor sem arredondar, como a tabela da medida imprime d; d indefinido em
qualquer das duas regras dá "sinal indefinido" (crítica do pacote 14, A4). Datas, ativo-dias de cada tipo e
datas que mudam de tipo estão nas linhas RF25 de `verificacoes.csv`.

```
                modelo      medida     valor                                                                nota
             logistica d_media_100  0.004458 media de 100 fechamentos; sinal +; na media de 200, - (outro sinal)
             logistica d_media_250 -0.017832 media de 250 fechamentos; sinal -; na media de 200, - (mesmo sinal)
                arvore d_media_100  -0.00795 media de 100 fechamentos; sinal -; na media de 200, - (mesmo sinal)
                arvore d_media_250 -0.020208 media de 250 fechamentos; sinal -; na media de 200, - (mesmo sinal)
         random_forest d_media_100 -0.005743 media de 100 fechamentos; sinal -; na media de 200, - (mesmo sinal)
         random_forest d_media_250 -0.005331 media de 250 fechamentos; sinal -; na media de 200, - (mesmo sinal)
hist_gradient_boosting d_media_100 -0.005647 media de 100 fechamentos; sinal -; na media de 200, - (mesmo sinal)
hist_gradient_boosting d_media_250 -0.008365 media de 250 fechamentos; sinal -; na media de 200, - (mesmo sinal)
```

**Blocos de 20 (RF26).** Os três intervalos de cada modelo com a mesma máquina dos 12 (B, nível,
quantil e semente do `[intervalo]`), só com o bloco de 20 datas; o desfecho segue os blocos de
10. "A categoria" é o desfecho dos passos 1 a 3 da regra, com a direção da assimetria,
pelo valor publicado (decisão do autor de 09/11, crítica do pacote 14, A2; ADR-0013, §6e): a categoria do
intervalo de d só conta quando o passo 3 decide, e sai como leitura nos dois blocos; o teste de estabilidade
é dos blocos de 10 e não se refaz. Se a categoria muda, a célula do desfecho na tabela da medida leva
"[blocos de 20: <desfecho com 20>]" (nota obrigatória), antes da marca do T9; `desfechos.csv`
não muda. As larguras de d (pontos, diferença dos limites publicados) mostram
quanto o intervalo depende do tamanho do bloco. Limites em fração, sem arredondar, em
`intervalos-blocos-20.csv`. Execução: 24.5 s.

```
                modelo  blocos  blocos_principal ab_alta_publicado ab_alta_publicado_principal ab_baixa_publicado ab_baixa_publicado_principal d_publicado d_publicado_principal                   categoria_d         categoria_d_principal           desfecho_passos_1_3 desfecho_passos_1_3_principal direcao direcao_principal muda_categoria largura_d_pp largura_d_principal_pp largura_razao  validas  taxa_descarte
             logistica      20                10       51.00;55.31                 50.92;55.31        46.86;54.96                  47.10;54.81  -6.72;2.29            -6.56;2.23 equivalencia dentro da margem equivalencia dentro da margem equivalencia dentro da margem equivalencia dentro da margem                                      nao         9.01                   8.79          1.03   100000            0.0
                arvore      20                10       52.20;55.98                 52.23;55.87        48.39;54.91                  48.55;54.63  -6.13;1.34            -5.92;1.07 equivalencia dentro da margem equivalencia dentro da margem equivalencia dentro da margem equivalencia dentro da margem                                      nao         7.47                   6.99          1.07   100000            0.0
         random_forest      20                10       53.48;57.02                 53.42;57.03        50.27;56.88                  50.45;56.76  -5.30;2.08            -5.21;1.95 equivalencia dentro da margem equivalencia dentro da margem equivalencia dentro da margem equivalencia dentro da margem                                      nao         7.38                   7.16          1.03   100000            0.0
hist_gradient_boosting      20                10       53.25;56.84                 53.29;56.81        50.02;56.64                  50.19;56.42  -5.39;1.95            -5.29;1.78 equivalencia dentro da margem equivalencia dentro da margem equivalencia dentro da margem equivalencia dentro da margem                                      nao         7.34                   7.07          1.04   100000            0.0
```

**Episódios (RF26).** Sequências de datas de teste seguidas no mesmo tipo de dia, na média de 200, na
ordem das datas de teste (a série que os blocos sorteiam; lacuna de calendário não separa sequências);
`com_bloco` e `com_bloco_sensibilidade` contam as de 10 e de
20 datas ou mais (as que um bloco cobre inteiras; crítica do pacote 14, A7); `longos`, as de
60 ou mais.

```
estado  episodios  datas  maior  com_bloco  com_bloco_sensibilidade  longos
  alta         54   1890    344         17                       13       7
 baixa         54    834    154         17                       11       4
```

## Verificações descritivas, fora dos 12 intervalos (RF23, RF24, RF39, RF40, RF25, RF26)

```
verificacao                 modelo                    medida estado                         valor                                                                                                                           nota
       RF23              logistica                        ab   alta                      0.527609                                                                                                                     sem BOVA11
       RF23              logistica                        ab  baixa                      0.512635                                                                                                                     sem BOVA11
       RF23              logistica                         d                            -0.014975                                                                                                                     sem BOVA11
       RF23                 arvore                        ab   alta                       0.53553                                                                                                                     sem BOVA11
       RF23                 arvore                        ab  baixa                      0.513773                                                                                                                     sem BOVA11
       RF23                 arvore                         d                            -0.021757                                                                                                                     sem BOVA11
       RF23          random_forest                        ab   alta                      0.545313                                                                                                                     sem BOVA11
       RF23          random_forest                        ab  baixa                      0.536524                                                                                                                     sem BOVA11
       RF23          random_forest                         d                             -0.00879                                                                                                                     sem BOVA11
       RF23 hist_gradient_boosting                        ab   alta                      0.543085                                                                                                                     sem BOVA11
       RF23 hist_gradient_boosting                        ab  baixa                      0.531702                                                                                                                     sem BOVA11
       RF23 hist_gradient_boosting                         d                            -0.011383                                                                                                                     sem BOVA11
       RF24              logistica       escolha_pelos_tipos                                 0.01                                                                                             escolhida 0.01; mesma configuracao
       RF24                 arvore       escolha_pelos_tipos                                    8                                                                                                escolhida 8; mesma configuracao
       RF24          random_forest       escolha_pelos_tipos                                   50                                                                                               escolhida 50; mesma configuracao
       RF24 hist_gradient_boosting       escolha_pelos_tipos                                   50                                                                                               escolhida 50; mesma configuracao
       RF39      linha_base_limiar                        ab   alta                      0.540056                                                                                taxa-base de cada ativo no treino; corte limiar
       RF39      linha_base_limiar                        ab  baixa                      0.532469                                                                                taxa-base de cada ativo no treino; corte limiar
       RF39      linha_base_limiar                         d                            -0.007587                                                                                taxa-base de cada ativo no treino; corte limiar
       RF39 linha_base_taxa_global                        ab   alta                      0.574056                                                                           taxa-base de cada ativo no treino; corte taxa_global
       RF39 linha_base_taxa_global                        ab  baixa                      0.548804                                                                           taxa-base de cada ativo no treino; corte taxa_global
       RF39 linha_base_taxa_global                         d                            -0.025251                                                                           taxa-base de cada ativo no treino; corte taxa_global
       RF39             linha_base                       auc   alta                      0.577049                                                                                                           não depende do corte
       RF39             linha_base                       auc  baixa                      0.559303                                                                                                           não depende do corte
       RF40              logistica        taxa_sobe_prevista   alta                      0.383598                                                                                                                               
       RF40              logistica                       auc   alta                      0.529745                                                                                                                               
       RF40              logistica        taxa_sobe_prevista  baixa                      0.618705                                                                                                                               
       RF40              logistica                       auc  baixa                      0.530484                                                                                                                               
       RF40                 arvore        taxa_sobe_prevista   alta                      0.315389                                                                                                                               
       RF40                 arvore                       auc   alta                      0.547285                                                                                                                               
       RF40                 arvore        taxa_sobe_prevista  baixa                      0.502381                                                                                                                               
       RF40                 arvore                       auc  baixa                      0.524281                                                                                                                               
       RF40          random_forest        taxa_sobe_prevista   alta                      0.362925                                                                                                                               
       RF40          random_forest                       auc   alta                      0.570212                                                                                                                               
       RF40          random_forest        taxa_sobe_prevista  baixa                      0.567831                                                                                                                               
       RF40          random_forest                       auc  baixa                      0.556897                                                                                                                               
       RF40 hist_gradient_boosting        taxa_sobe_prevista   alta                      0.335223                                                                                                                               
       RF40 hist_gradient_boosting                       auc   alta                      0.560789                                                                                                                               
       RF40 hist_gradient_boosting        taxa_sobe_prevista  baixa                      0.533744                                                                                                                               
       RF40 hist_gradient_boosting                       auc  baixa                      0.547453                                                                                                                               
       RF25                                  datas_media_100   alta                          1800                                                                                                       media de 100 fechamentos
       RF25                             ativo_dias_media_100   alta                         12600                                                                                                       media de 100 fechamentos
       RF25                                  datas_media_100  baixa                           924                                                                                                       media de 100 fechamentos
       RF25                             ativo_dias_media_100  baixa                          6468                                                                                                       media de 100 fechamentos
       RF25                        datas_que_mudam_media_100                                  332                                     media de 100 fechamentos; de 2724 datas de teste, tipo de dia diferente do da media de 200
       RF25                                  datas_media_250   alta                          1910                                                                                                       media de 250 fechamentos
       RF25                             ativo_dias_media_250   alta                         13370                                                                                                       media de 250 fechamentos
       RF25                                  datas_media_250  baixa                           814                                                                                                       media de 250 fechamentos
       RF25                             ativo_dias_media_250  baixa                          5698                                                                                                       media de 250 fechamentos
       RF25                        datas_que_mudam_media_250                                  124                                     media de 250 fechamentos; de 2724 datas de teste, tipo de dia diferente do da media de 200
       RF25              logistica               d_media_100                             0.004458                                                            media de 100 fechamentos; sinal +; na media de 200, - (outro sinal)
       RF25              logistica               d_media_250                            -0.017832                                                            media de 250 fechamentos; sinal -; na media de 200, - (mesmo sinal)
       RF25                 arvore               d_media_100                             -0.00795                                                            media de 100 fechamentos; sinal -; na media de 200, - (mesmo sinal)
       RF25                 arvore               d_media_250                            -0.020208                                                            media de 250 fechamentos; sinal -; na media de 200, - (mesmo sinal)
       RF25          random_forest               d_media_100                            -0.005743                                                            media de 100 fechamentos; sinal -; na media de 200, - (mesmo sinal)
       RF25          random_forest               d_media_250                            -0.005331                                                            media de 250 fechamentos; sinal -; na media de 200, - (mesmo sinal)
       RF25 hist_gradient_boosting               d_media_100                            -0.005647                                                            media de 100 fechamentos; sinal -; na media de 200, - (mesmo sinal)
       RF25 hist_gradient_boosting               d_media_250                            -0.008365                                                            media de 250 fechamentos; sinal -; na media de 200, - (mesmo sinal)
       RF26              logistica         intervalo_ab_alta                          51.00;55.31                                                                                        blocos de 20; blocos de 10: 50.92;55.31
       RF26              logistica        intervalo_ab_baixa                          46.86;54.96                                                                                        blocos de 20; blocos de 10: 47.10;54.81
       RF26              logistica               intervalo_d                           -6.72;2.29                                                                                         blocos de 20; blocos de 10: -6.56;2.23
       RF26              logistica               categoria_d        equivalencia dentro da margem                                      blocos de 20; blocos de 10: equivalencia dentro da margem; leitura (decide so no passo 3)
       RF26              logistica       desfecho_passos_1_3        equivalencia dentro da margem                                                                      blocos de 20; blocos de 10: equivalencia dentro da margem
       RF26              logistica            muda_categoria                                  nao                                                                                                                   blocos de 20
       RF26              logistica              largura_d_pp                                 9.01                                                                                   blocos de 20; blocos de 10: 8.79; razao 1.03
       RF26              logistica             taxa_descarte                                  0.0                                                                                                                   blocos de 20
       RF26                 arvore         intervalo_ab_alta                          52.20;55.98                                                                                        blocos de 20; blocos de 10: 52.23;55.87
       RF26                 arvore        intervalo_ab_baixa                          48.39;54.91                                                                                        blocos de 20; blocos de 10: 48.55;54.63
       RF26                 arvore               intervalo_d                           -6.13;1.34                                                                                         blocos de 20; blocos de 10: -5.92;1.07
       RF26                 arvore               categoria_d        equivalencia dentro da margem                                      blocos de 20; blocos de 10: equivalencia dentro da margem; leitura (decide so no passo 3)
       RF26                 arvore       desfecho_passos_1_3        equivalencia dentro da margem                                                                      blocos de 20; blocos de 10: equivalencia dentro da margem
       RF26                 arvore            muda_categoria                                  nao                                                                                                                   blocos de 20
       RF26                 arvore              largura_d_pp                                 7.47                                                                                   blocos de 20; blocos de 10: 6.99; razao 1.07
       RF26                 arvore             taxa_descarte                                  0.0                                                                                                                   blocos de 20
       RF26          random_forest         intervalo_ab_alta                          53.48;57.02                                                                                        blocos de 20; blocos de 10: 53.42;57.03
       RF26          random_forest        intervalo_ab_baixa                          50.27;56.88                                                                                        blocos de 20; blocos de 10: 50.45;56.76
       RF26          random_forest               intervalo_d                           -5.30;2.08                                                                                         blocos de 20; blocos de 10: -5.21;1.95
       RF26          random_forest               categoria_d        equivalencia dentro da margem                                      blocos de 20; blocos de 10: equivalencia dentro da margem; leitura (decide so no passo 3)
       RF26          random_forest       desfecho_passos_1_3        equivalencia dentro da margem                                                                      blocos de 20; blocos de 10: equivalencia dentro da margem
       RF26          random_forest            muda_categoria                                  nao                                                                                                                   blocos de 20
       RF26          random_forest              largura_d_pp                                 7.38                                                                                   blocos de 20; blocos de 10: 7.16; razao 1.03
       RF26          random_forest             taxa_descarte                                  0.0                                                                                                                   blocos de 20
       RF26 hist_gradient_boosting         intervalo_ab_alta                          53.25;56.84                                                                                        blocos de 20; blocos de 10: 53.29;56.81
       RF26 hist_gradient_boosting        intervalo_ab_baixa                          50.02;56.64                                                                                        blocos de 20; blocos de 10: 50.19;56.42
       RF26 hist_gradient_boosting               intervalo_d                           -5.39;1.95                                                                                         blocos de 20; blocos de 10: -5.29;1.78
       RF26 hist_gradient_boosting               categoria_d        equivalencia dentro da margem                                      blocos de 20; blocos de 10: equivalencia dentro da margem; leitura (decide so no passo 3)
       RF26 hist_gradient_boosting       desfecho_passos_1_3        equivalencia dentro da margem                                                                      blocos de 20; blocos de 10: equivalencia dentro da margem
       RF26 hist_gradient_boosting            muda_categoria                                  nao                                                                                                                   blocos de 20
       RF26 hist_gradient_boosting              largura_d_pp                                 7.34                                                                                   blocos de 20; blocos de 10: 7.07; razao 1.04
       RF26 hist_gradient_boosting             taxa_descarte                                  0.0                                                                                                                   blocos de 20
       RF26                                        episodios   alta                            54 estado_200; 1890 datas de teste; maior sequencia 344; 17 com 10 datas ou mais; 13 com 20 datas ou mais; 7 com 60 datas ou mais
       RF26                                        episodios  baixa                            54  estado_200; 834 datas de teste; maior sequencia 154; 17 com 10 datas ou mais; 11 com 20 datas ou mais; 4 com 60 datas ou mais
```

Tabela por ativo (RF17), nota de precisão e *recall* (RF18) e AB por janela (RF27) estão nos CSV da pasta.

## Alarme de saltos (RF05)

Dias marcados em `saltos-marcados.csv`: 0 (os sete ativos, cada um na
própria série; conferir à mão).

## Proventos listados (`[eventos] tipos_listados`)

Datas tratadas como dividendo sem conferência no RI: 14 (`proventos-listados.csv`).

```
ativo   data_com      tipos
PETR4 2010-04-22 RENDIMENTO
PETR4 2011-03-21 RENDIMENTO
PETR4 2011-04-28 RENDIMENTO
PETR4 2012-03-19 RENDIMENTO
PETR4 2013-04-29 RENDIMENTO
PETR4 2014-04-02 RENDIMENTO
PETR4 2019-04-25 RENDIMENTO
PETR4 2020-07-22 RENDIMENTO
PETR4 2021-04-14 RENDIMENTO
PETR4 2022-04-13 RENDIMENTO
PETR4 2023-04-27 RENDIMENTO
PETR4 2024-04-25 RENDIMENTO
PETR4 2024-05-02 RENDIMENTO
PETR4 2025-04-16 RENDIMENTO
```

## Linhas de aquecimento fora (RF12)

Por corte, treino/avaliação: V2013=204/32; V2014=231/2; J00=238/0; J01=238/0; J02=238/0; J03=238/0; J04=238/0; J05=238/0; J06=238/0; J07=238/0; J08=238/0; J09=238/0; J10=238/0; J11=238/0; J12=238/0; J13=238/0; J14=238/0; J15=238/0; J16=238/0; J17=238/0; J18=238/0; J19=238/0; J20=238/0; J21=238/0

## O que ficou de fora nesta fase

- segunda fonte de proventos (RF04): limitação declarada (ADR-0014 do repositório do texto)

## Vieses não testados

- a sobreposição dos rótulos de dias vizinhos dentro do treino não é corrigida (`3-1-desenho.tex`)
- a configuração escolhida em 2013 e 2014 pode envelhecer até 2025 (`3-1-desenho.tex`)
- a análise não é cega: houve contas preliminares sobre o período de teste (`[estudo] analise`)
