# Relatório da execução — fase 3

## Identificação

- *Commit*: `11a8961 (etapa B); 11a8961 (etapa A, em `saidas/fase3-20261119T034223-11a8961`)`
- *Tag* do manifesto: `manifesto-v4` (objeto `17d33fe264b492c0e3850c245c791613f6d952ab, commit 11a89610e964c3504258808552eb870c4f4e11ad`)
- Comando: `python -m avaliacao --fase 3  # etapa B`
- Início: 2026-11-19T03:42:23-03:00 (etapa A); 2026-11-19T03:55:04-03:00 (etapa B); fim: 2026-11-19T04:07:46-03:00; duração: 0:12:42 (etapa B)
- Máquina: LEONARDO-JESUS; Windows-11-10.0.26200-SP0; AMD64 Family 23 Model 104 Stepping 1, AuthenticAMD
- Versões: python=3.14.4;numpy=2.4.4;pandas=3.0.2;scikit-learn=1.8.0
- SHA-256 de `eventos.csv`: `f5022b1f509fdc7785bc39b740ed07ae55596261519947c71030048f5f0a94d7`
- SHA-256 de `proventos_b3-2026-11-14.csv`: `5f0c9152dab893de8644e57e53962ceb8d7fd79032b5cd6425b33ed40ece8b95`

## Escolha das configurações (RF13, RF24, RF30)

Tentativas avaliadas: 12, contadas nas previsões das validações de 2013 e 2014.
A seleção foi refeita na etapa A e conferida contra a registrada na *tag* (valor de cada modelo,
`selecao.csv`, matriz de atributos e tentativas). `escolhida_tipos` diz o que a média das AB de cada tipo
de dia escolheria (RF24).

```
                modelo        parametro valor       ab  ab_media_tipos motivo  escolhida  escolhida_tipos
             logistica                C  0.01 0.534344        0.519253              True             True
             logistica                C   0.1 0.529441        0.513889             False            False
             logistica                C   1.0 0.527365        0.513558             False            False
                arvore        max_depth     3 0.538803        0.534078             False            False
                arvore        max_depth     5 0.540675        0.529715             False            False
                arvore        max_depth     8 0.551455        0.543324              True             True
         random_forest min_samples_leaf    50 0.539573        0.538019              True             True
         random_forest min_samples_leaf    10 0.533083        0.529378             False            False
         random_forest min_samples_leaf     1 0.529414        0.525744             False            False
hist_gradient_boosting         max_iter    50 0.537177        0.529985              True             True
hist_gradient_boosting         max_iter   100 0.524561        0.521002             False            False
hist_gradient_boosting         max_iter   200 0.522495        0.513037             False            False
```

## Medida no teste, com intervalo (RF14 a RF16, RF19)

Ativos: ABEV3, EQTL3, ITSA4, TOTS3, LREN3, PETR4, BOVA11. Janelas: 22. Linhas de previsão por modelo (árvore e RF com uma
linha por semente): logistica 19068; arvore 190680; random_forest 190680; hist_gradient_boosting 19068.
AB e d de árvore e RF são a média dos valores das dez sementes; amplitude e desvio-padrão amostral
(`ddof=1`) de d descrevem essas dez execuções e não são erro-padrão.

```
                modelo  ativos        configuracao  ab_alta  ab_baixa  distancia_50_alta  distancia_50_baixa         d d_amplitude_sementes d_dp_sementes intervalo_ab_alta intervalo_ab_baixa intervalo_d  descarte                      desfecho  ativo_dias_alta  ativo_dias_baixa  taxa_base_alta  taxa_base_baixa
             logistica       7              C=0.01 0.530890  0.511045           0.030890            0.011045 -0.019845                                          50.91;55.29        47.08;54.81  -6.55;2.23       0.0 equivalencia dentro da margem            13230              5838        0.415042         0.517472
                arvore       7         max_depth=8 0.539397  0.526696           0.039397            0.026696 -0.012701             0.002054        0.0006       52.15;55.86        49.57;55.74  -4.93;2.23       0.0 equivalencia dentro da margem            13230              5838        0.415042         0.517472
         random_forest       7 min_samples_leaf=50 0.552212  0.536639           0.052212            0.036639 -0.015574             0.006044      0.001662       53.45;57.01        50.52;56.80  -5.15;1.97       0.0 equivalencia dentro da margem            13230              5838        0.415042         0.517472
hist_gradient_boosting       7         max_iter=50 0.547268  0.529239           0.047268            0.029239 -0.018030                                          53.06;56.44        49.83;56.03  -5.29;1.69       0.0 equivalencia dentro da margem            13230              5838        0.415042         0.517472
```

## Intervalos por blocos de datas (RF19, RF20, RF35, RF38, RF42)

Percentis das réplicas válidas, quantis 0.002083 e 0.997917 (alfa 0.05 / (2 x 12)). Um sorteio de blocos por réplica, comum aos
quatro modelos e às sementes; em árvore e RF, a AB de cada réplica é a média das AB por semente. Réplica com
um tipo de dia sem uma das classes é descartada e contada. `media_menos_razao_max` confere, nas réplicas,
que a média das AB por semente iguala a razão das somas (mesmas linhas em toda semente). Execução:
48.0 s; pico de memória rastreado 81.8 MiB; lotes de 10000 réplicas.

Os limites são de Monte Carlo: com outra semente do sorteio, variam por volta de 0,07 ponto percentual
(crítica do pacote 10, A3), menos que a segunda casa decimal em pontos. O "percentil 0,21" do texto é o
arredondamento de 0,05/24 = 0,2083%, o valor usado.

```
                modelo   medida  estimativa  inferior  superior  quantil_inferior  quantil_superior  blocos      B  validas motivo
             logistica  ab_alta    0.530890  0.509056  0.552868          0.002083          0.997917      10 100000   100000       
             logistica ab_baixa    0.511045  0.470832  0.548084          0.002083          0.997917      10 100000   100000       
             logistica        d   -0.019845 -0.065459  0.022256          0.002083          0.997917      10 100000   100000       
                arvore  ab_alta    0.539397  0.521519  0.558569          0.002083          0.997917      10 100000   100000       
                arvore ab_baixa    0.526696  0.495737  0.557354          0.002083          0.997917      10 100000   100000       
                arvore        d   -0.012701 -0.049257  0.022307          0.002083          0.997917      10 100000   100000       
         random_forest  ab_alta    0.552212  0.534548  0.570118          0.002083          0.997917      10 100000   100000       
         random_forest ab_baixa    0.536639  0.505191  0.568021          0.002083          0.997917      10 100000   100000       
         random_forest        d   -0.015574 -0.051468  0.019665          0.002083          0.997917      10 100000   100000       
hist_gradient_boosting  ab_alta    0.547268  0.530570  0.564449          0.002083          0.997917      10 100000   100000       
hist_gradient_boosting ab_baixa    0.529239  0.498283  0.560344          0.002083          0.997917      10 100000   100000       
hist_gradient_boosting        d   -0.018030 -0.052931  0.016897          0.002083          0.997917      10 100000   100000       
```

```
                modelo  execucoes  datas  blocos      B  descartadas  taxa_descarte  menor_alta_0  menor_alta_1  menor_baixa_0  menor_baixa_1  media_menos_razao_max
             logistica          1   2724      10 100000            0            0.0          6282          4395           1681           1861           0.000000e+00
                arvore         10   2724      10 100000            0            0.0          6282          4395           1681           1861           4.440892e-16
         random_forest         10   2724      10 100000            0            0.0          6282          4395           1681           1861           4.440892e-16
hist_gradient_boosting          1   2724      10 100000            0            0.0          6282          4395           1681           1861           0.000000e+00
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
**Resultado: passou.** Execução: 9.7 s. Os limites, em fração e sem
arredondar, estão em `t9.csv`.

**Centro do nulo (decisão do autor de 09/11, crítica do pacote 13, A1).** A permutação dentro da janela
preserva a taxa de "sobe" de cada janela; a associação entre janelas da taxa de "sobe" com a taxa prevista
fica no nulo, cujo centro pode não ser 50%. Média das AB das previsões permutadas, com a mesma permutação e
a mesma semente (o primeiro sorteio é o do T9; só estimativas): ab_alta 47.89; ab_baixa 49.32 (pontos percentuais; 1000 sorteios). O resultado acima é
o do primeiro sorteio; outro sorteio pode dar outro resultado. O critério não muda.

**Resolução (crítica do pacote 13, A2).** Um viés da máquina maior que a folga de um limite publicado até
50 faria o intervalo excluir 50; menores passam. Folgas em pontos percentuais:
ab_alta: para cima 3.93, para baixo 5.61; ab_baixa: para cima 4.75, para baixo 7.15. O T9 roda num ativo só, com intervalos mais largos que os dos sete ativos.

```
  medida  estimativa   publicado referencia_pp contem_referencia no_criterio folga_inferior_pp folga_superior_pp  centro_nulo  validas  taxa_descarte
 ab_alta    0.508205 46.07;55.61         50.00               sim         sim              3.93              5.61     0.478908   100000            0.0
ab_baixa    0.510931 45.25;57.15         50.00               sim         sim              4.75              7.15     0.493166   100000            0.0
       d    0.002726  -7.29;7.89          0.00               sim         nao              7.29              7.89     0.014258   100000            0.0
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
**Regra executada das retiradas:** datas do ano retiradas; blocos dentro de cada segmento da série colada, sem cruzar a emenda. O texto de `[estabilidade] emenda`
(`datas do ano retiradas; blocos sorteados na serie colada`) fica como a *tag* do manifesto o congelou (G13, decisão do autor de 13/11/2026).
**Unidades de `retiradas.csv`:** `estimativa_d`, `inferior_d` e `superior_d` em fração, sem arredondar;
`d_publicado`, `largura_pp` e `largura_completo_pp` em pontos percentuais com duas casas; a largura é a
diferença dos limites publicados (não o arredondamento da diferença em fração); `largura_razao` é a largura
sobre a do completo, duas casas, ao par. Execução: 445.3 s para as 11 retiradas.

```
                modelo  ano_retirado segmentos situacao d_publicado                   categoria_d muda_categoria largura_pp largura_completo_pp largura_razao  validas  taxa_descarte motivo
             logistica          2015      2478   valida  -8.27;1.13 equivalencia dentro da margem            nao       9.40                8.78          1.07   100000            0.0       
                arvore          2015      2478   valida  -5.91;1.83 equivalencia dentro da margem            nao       7.74                7.16          1.08   100000            0.0       
         random_forest          2015      2478   valida  -6.61;1.21 equivalencia dentro da margem            nao       7.82                7.12          1.10   100000            0.0       
hist_gradient_boosting          2015      2478   valida  -6.59;1.30 equivalencia dentro da margem            nao       7.89                6.98          1.13   100000            0.0       
             logistica          2016  246+2229   valida  -5.95;2.83 equivalencia dentro da margem            nao       8.78                8.78          1.00   100000            0.0       
                arvore          2016  246+2229   valida  -4.37;2.86 equivalencia dentro da margem            nao       7.23                7.16          1.01   100000            0.0       
         random_forest          2016  246+2229   valida  -4.84;2.47 equivalencia dentro da margem            nao       7.31                7.12          1.03   100000            0.0       
hist_gradient_boosting          2016  246+2229   valida  -4.76;2.31 equivalencia dentro da margem            nao       7.07                6.98          1.01   100000            0.0       
             logistica          2017  495+1983   valida  -6.48;2.53 equivalencia dentro da margem            nao       9.01                8.78          1.03   100000            0.0       
                arvore          2017  495+1983   valida  -5.58;1.78 equivalencia dentro da margem            nao       7.36                7.16          1.03   100000            0.0       
         random_forest          2017  495+1983   valida  -5.62;1.68 equivalencia dentro da margem            nao       7.30                7.12          1.03   100000            0.0       
hist_gradient_boosting          2017  495+1983   valida  -5.69;1.50 equivalencia dentro da margem            nao       7.19                6.98          1.03   100000            0.0       
             logistica          2018  741+1738   valida  -6.71;2.37 equivalencia dentro da margem            nao       9.08                8.78          1.03   100000            0.0       
                arvore          2018  741+1738   valida  -5.15;2.19 equivalencia dentro da margem            nao       7.34                7.16          1.03   100000            0.0       
         random_forest          2018  741+1738   valida  -5.12;2.04 equivalencia dentro da margem            nao       7.16                7.12          1.01   100000            0.0       
hist_gradient_boosting          2018  741+1738   valida  -5.23;1.86 equivalencia dentro da margem            nao       7.09                6.98          1.02   100000            0.0       
             logistica          2019  986+1490   valida  -5.96;2.88 equivalencia dentro da margem            nao       8.84                8.78          1.01   100000            0.0       
                arvore          2019  986+1490   valida  -4.94;2.34 equivalencia dentro da margem            nao       7.28                7.16          1.02   100000            0.0       
         random_forest          2019  986+1490   valida  -5.32;1.96 equivalencia dentro da margem            nao       7.28                7.12          1.02   100000            0.0       
hist_gradient_boosting          2019  986+1490   valida  -5.35;1.68 equivalencia dentro da margem            nao       7.03                6.98          1.01   100000            0.0       
             logistica          2020 1234+1241   valida  -6.31;2.71 equivalencia dentro da margem            nao       9.02                8.78          1.03   100000            0.0       
                arvore          2020 1234+1241   valida  -5.07;2.35 equivalencia dentro da margem            nao       7.42                7.16          1.04   100000            0.0       
         random_forest          2020 1234+1241   valida  -5.40;2.16 equivalencia dentro da margem            nao       7.56                7.12          1.06   100000            0.0       
hist_gradient_boosting          2020 1234+1241   valida  -5.69;1.59 equivalencia dentro da margem            nao       7.28                6.98          1.04   100000            0.0       
             logistica          2021  1483+994   valida  -6.56;2.69 equivalencia dentro da margem            nao       9.25                8.78          1.05   100000            0.0       
                arvore          2021  1483+994   valida  -5.39;2.16 equivalencia dentro da margem            nao       7.55                7.16          1.05   100000            0.0       
         random_forest          2021  1483+994   valida  -5.45;2.26 equivalencia dentro da margem            nao       7.71                7.12          1.08   100000            0.0       
hist_gradient_boosting          2021  1483+994   valida  -5.94;1.39 equivalencia dentro da margem            nao       7.33                6.98          1.05   100000            0.0       
             logistica          2022  1730+744   valida  -6.18;3.51 equivalencia dentro da margem            nao       9.69                8.78          1.10   100000            0.0       
                arvore          2022  1730+744   valida  -3.90;3.68 equivalencia dentro da margem            nao       7.58                7.16          1.06   100000            0.0       
         random_forest          2022  1730+744   valida  -4.97;2.99 equivalencia dentro da margem            nao       7.96                7.12          1.12   100000            0.0       
hist_gradient_boosting          2022  1730+744   valida  -4.93;2.94 equivalencia dentro da margem            nao       7.87                6.98          1.13   100000            0.0       
             logistica          2023  1980+496   valida  -7.35;1.90 equivalencia dentro da margem            nao       9.25                8.78          1.05   100000            0.0       
                arvore          2023  1980+496   valida  -5.25;2.29 equivalencia dentro da margem            nao       7.54                7.16          1.05   100000            0.0       
         random_forest          2023  1980+496   valida  -5.50;2.07 equivalencia dentro da margem            nao       7.57                7.12          1.06   100000            0.0       
hist_gradient_boosting          2023  1980+496   valida  -5.54;1.97 equivalencia dentro da margem            nao       7.51                6.98          1.08   100000            0.0       
             logistica          2024  2228+245   valida  -6.78;2.29 equivalencia dentro da margem            nao       9.07                8.78          1.03   100000            0.0       
                arvore          2024  2228+245   valida  -4.74;2.71 equivalencia dentro da margem            nao       7.45                7.16          1.04   100000            0.0       
         random_forest          2024  2228+245   valida  -4.66;2.74 equivalencia dentro da margem            nao       7.40                7.12          1.04   100000            0.0       
hist_gradient_boosting          2024  2228+245   valida  -4.98;2.33 equivalencia dentro da margem            nao       7.31                6.98          1.05   100000            0.0       
             logistica          2025      2479   valida  -7.03;2.17 equivalencia dentro da margem            nao       9.20                8.78          1.05   100000            0.0       
                arvore          2025      2479   valida  -5.42;1.86 equivalencia dentro da margem            nao       7.28                7.16          1.02   100000            0.0       
         random_forest          2025      2479   valida  -5.37;1.81 equivalencia dentro da margem            nao       7.18                7.12          1.01   100000            0.0       
hist_gradient_boosting          2025      2479   valida  -5.74;1.38 equivalencia dentro da margem            nao       7.12                6.98          1.02   100000            0.0       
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
             logistica equivalencia dentro da margem     3 equivalencia dentro da margem         nenhuma de 11 retiradas muda a categoria                11                   0              50.91;55.29        47.08;54.81  -6.55;2.23
                arvore equivalencia dentro da margem     3 equivalencia dentro da margem         nenhuma de 11 retiradas muda a categoria                11                   0              52.15;55.86        49.57;55.74  -4.93;2.23
         random_forest equivalencia dentro da margem     3 equivalencia dentro da margem         nenhuma de 11 retiradas muda a categoria                11                   0              53.45;57.01        50.52;56.80  -5.15;1.97
hist_gradient_boosting equivalencia dentro da margem     3 equivalencia dentro da margem         nenhuma de 11 retiradas muda a categoria                11                   0              53.06;56.44        49.83;56.03  -5.29;1.69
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
             logistica d_media_100  0.003882 media de 100 fechamentos; sinal +; na media de 200, - (outro sinal)
             logistica d_media_250 -0.017785 media de 250 fechamentos; sinal -; na media de 200, - (mesmo sinal)
                arvore d_media_100  -0.00228 media de 100 fechamentos; sinal -; na media de 200, - (mesmo sinal)
                arvore d_media_250  -0.01146 media de 250 fechamentos; sinal -; na media de 200, - (mesmo sinal)
         random_forest d_media_100 -0.006635 media de 100 fechamentos; sinal -; na media de 200, - (mesmo sinal)
         random_forest d_media_250 -0.006459 media de 250 fechamentos; sinal -; na media de 200, - (mesmo sinal)
hist_gradient_boosting d_media_100 -0.011596 media de 100 fechamentos; sinal -; na media de 200, - (mesmo sinal)
hist_gradient_boosting d_media_250 -0.014277 media de 250 fechamentos; sinal -; na media de 200, - (mesmo sinal)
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
`intervalos-blocos-20.csv`. Execução: 23.1 s.

```
                modelo  blocos  blocos_principal ab_alta_publicado ab_alta_publicado_principal ab_baixa_publicado ab_baixa_publicado_principal d_publicado d_publicado_principal                   categoria_d         categoria_d_principal           desfecho_passos_1_3 desfecho_passos_1_3_principal direcao direcao_principal muda_categoria largura_d_pp largura_d_principal_pp largura_razao  validas  taxa_descarte
             logistica      20                10       50.98;55.29                 50.91;55.29        46.88;54.94                  47.08;54.81  -6.72;2.28            -6.55;2.23 equivalencia dentro da margem equivalencia dentro da margem equivalencia dentro da margem equivalencia dentro da margem                                      nao         9.00                   8.78          1.03   100000            0.0
                arvore      20                10       52.11;55.97                 52.15;55.86        49.31;55.95                  49.57;55.74  -5.09;2.42            -4.93;2.23 equivalencia dentro da margem equivalencia dentro da margem equivalencia dentro da margem equivalencia dentro da margem                                      nao         7.51                   7.16          1.05   100000            0.0
         random_forest      20                10       53.51;57.03                 53.45;57.01        50.31;56.93                  50.52;56.80  -5.29;2.09            -5.15;1.97 equivalencia dentro da margem equivalencia dentro da margem equivalencia dentro da margem equivalencia dentro da margem                                      nao         7.38                   7.12          1.04   100000            0.0
hist_gradient_boosting      20                10       53.05;56.46                 53.06;56.44        49.51;56.37                  49.83;56.03  -5.56;1.95            -5.29;1.69 equivalencia dentro da margem equivalencia dentro da margem equivalencia dentro da margem equivalencia dentro da margem                                      nao         7.51                   6.98          1.08   100000            0.0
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

## Diferença modelo − linha de base, fora dos 12 intervalos (RF39; V5, G10)

Em cada réplica dos 12 intervalos (o mesmo sorteio de blocos, o mesmo B e a mesma semente do `[intervalo]`,
sobre as mesmas datas de teste), a AB-alta, a AB-baixa e o d de cada modelo menos os da linha de base do
RF39 (a taxa de "sobe" de cada ativo no treino da janela), nos cortes `limiar` e `taxa_global`. Modelo
e linha de base são recontados nas mesmas datas sorteadas (diferença pareada); em árvore e RF, a AB do modelo
na réplica é a média das AB por semente. Nível dos 12 (quantis 0.002083 e 0.997917 (alfa 0.05 / (2 x 12))), sem entrar na família:
é leitura, fora da regra de decisão (o passo 2 compara cada AB com 50%, não com a linha de base). Réplica com
um tipo de dia sem uma das classes é descartada e contada. Estimativas e limites em fração, sem arredondar,
em `diferencas-linha-de-base.csv`; os intervalos publicados (pontos percentuais, duas casas, ao par) nas
linhas `intervalo_diferenca_*` do RF39 em `verificacoes.csv`. Execução: 50.7 s.

```
                modelo          linha_de_base   medida  estimativa  inferior  superior  validas  taxa_descarte motivo
             logistica      linha_base_limiar  ab_alta   -0.009092 -0.036540  0.017677   100000            0.0       
             logistica      linha_base_limiar ab_baixa   -0.021407 -0.067515  0.020459   100000            0.0       
             logistica      linha_base_limiar        d   -0.012314 -0.065414  0.036628   100000            0.0       
             logistica linha_base_taxa_global  ab_alta   -0.043052 -0.073460 -0.013729   100000            0.0       
             logistica linha_base_taxa_global ab_baixa   -0.037752 -0.085718  0.006962   100000            0.0       
             logistica linha_base_taxa_global        d    0.005300 -0.050035  0.058443   100000            0.0       
                arvore      linha_base_limiar  ab_alta   -0.000585 -0.022388  0.021934   100000            0.0       
                arvore      linha_base_limiar ab_baixa   -0.005755 -0.041526  0.029121   100000            0.0       
                arvore      linha_base_limiar        d   -0.005170 -0.047833  0.036060   100000            0.0       
                arvore linha_base_taxa_global  ab_alta   -0.034545 -0.057946 -0.010728   100000            0.0       
                arvore linha_base_taxa_global ab_baixa   -0.022100 -0.059237  0.014704   100000            0.0       
                arvore linha_base_taxa_global        d    0.012445 -0.031328  0.055614   100000            0.0       
         random_forest      linha_base_limiar  ab_alta    0.012230 -0.008934  0.033746   100000            0.0       
         random_forest      linha_base_limiar ab_baixa    0.004187 -0.032709  0.039887   100000            0.0       
         random_forest      linha_base_limiar        d   -0.008043 -0.050337  0.033114   100000            0.0       
         random_forest linha_base_taxa_global  ab_alta   -0.021730 -0.045640  0.001932   100000            0.0       
         random_forest linha_base_taxa_global ab_baixa   -0.012158 -0.049135  0.024250   100000            0.0       
         random_forest linha_base_taxa_global        d    0.009572 -0.033781  0.052396   100000            0.0       
hist_gradient_boosting      linha_base_limiar  ab_alta    0.007286 -0.013746  0.028497   100000            0.0       
hist_gradient_boosting      linha_base_limiar ab_baixa   -0.003213 -0.038482  0.031669   100000            0.0       
hist_gradient_boosting      linha_base_limiar        d   -0.010499 -0.051487  0.029744   100000            0.0       
hist_gradient_boosting linha_base_taxa_global  ab_alta   -0.026674 -0.050070 -0.003707   100000            0.0       
hist_gradient_boosting linha_base_taxa_global ab_baixa   -0.019557 -0.055802  0.016424   100000            0.0       
hist_gradient_boosting linha_base_taxa_global        d    0.007116 -0.035198  0.049459   100000            0.0       
```

## Verificações descritivas, fora dos 12 intervalos (RF23, RF24, RF39, RF40, RF25, RF26)

```
verificacao                                        modelo                    medida estado                         valor                                                                                                                           nota
       RF23                                     logistica                        ab   alta                      0.527338                                                                                                                     sem BOVA11
       RF23                                     logistica                        ab  baixa                      0.512496                                                                                                                     sem BOVA11
       RF23                                     logistica                         d                            -0.014842                                                                                                                     sem BOVA11
       RF23                                        arvore                        ab   alta                      0.533793                                                                                                                     sem BOVA11
       RF23                                        arvore                        ab  baixa                      0.521107                                                                                                                     sem BOVA11
       RF23                                        arvore                         d                            -0.012686                                                                                                                     sem BOVA11
       RF23                                 random_forest                        ab   alta                      0.545854                                                                                                                     sem BOVA11
       RF23                                 random_forest                        ab  baixa                      0.536799                                                                                                                     sem BOVA11
       RF23                                 random_forest                         d                            -0.009055                                                                                                                     sem BOVA11
       RF23                        hist_gradient_boosting                        ab   alta                       0.54138                                                                                                                     sem BOVA11
       RF23                        hist_gradient_boosting                        ab  baixa                      0.525966                                                                                                                     sem BOVA11
       RF23                        hist_gradient_boosting                         d                            -0.015414                                                                                                                     sem BOVA11
       RF24                                     logistica       escolha_pelos_tipos                                 0.01                                                                                             escolhida 0.01; mesma configuracao
       RF24                                        arvore       escolha_pelos_tipos                                    8                                                                                                escolhida 8; mesma configuracao
       RF24                                 random_forest       escolha_pelos_tipos                                   50                                                                                               escolhida 50; mesma configuracao
       RF24                        hist_gradient_boosting       escolha_pelos_tipos                                   50                                                                                               escolhida 50; mesma configuracao
       RF39                             linha_base_limiar                        ab   alta                      0.539982                                                                                taxa-base de cada ativo no treino; corte limiar
       RF39                             linha_base_limiar                        ab  baixa                      0.532451                                                                                taxa-base de cada ativo no treino; corte limiar
       RF39                             linha_base_limiar                         d                            -0.007531                                                                                taxa-base de cada ativo no treino; corte limiar
       RF39                        linha_base_taxa_global                        ab   alta                      0.573942                                                                           taxa-base de cada ativo no treino; corte taxa_global
       RF39                        linha_base_taxa_global                        ab  baixa                      0.548796                                                                           taxa-base de cada ativo no treino; corte taxa_global
       RF39                        linha_base_taxa_global                         d                            -0.025146                                                                           taxa-base de cada ativo no treino; corte taxa_global
       RF39                                    linha_base                       auc   alta                      0.577455                                                                                                           não depende do corte
       RF39                                    linha_base                       auc  baixa                      0.559206                                                                                                           não depende do corte
       RF40                                     logistica        taxa_sobe_prevista   alta                      0.384732                                                                                                                               
       RF40                                     logistica                       auc   alta                      0.529713                                                                                                                               
       RF40                                     logistica        taxa_sobe_prevista  baixa                      0.620589                                                                                                                               
       RF40                                     logistica                       auc  baixa                       0.53064                                                                                                                               
       RF40                                        arvore        taxa_sobe_prevista   alta                      0.301769                                                                                                                               
       RF40                                        arvore                       auc   alta                      0.550405                                                                                                                               
       RF40                                        arvore        taxa_sobe_prevista  baixa                       0.50704                                                                                                                               
       RF40                                        arvore                       auc  baixa                      0.530521                                                                                                                               
       RF40                                 random_forest        taxa_sobe_prevista   alta                      0.362646                                                                                                                               
       RF40                                 random_forest                       auc   alta                      0.569851                                                                                                                               
       RF40                                 random_forest        taxa_sobe_prevista  baixa                      0.566495                                                                                                                               
       RF40                                 random_forest                       auc  baixa                      0.557099                                                                                                                               
       RF40                        hist_gradient_boosting        taxa_sobe_prevista   alta                      0.340438                                                                                                                               
       RF40                        hist_gradient_boosting                       auc   alta                      0.563695                                                                                                                               
       RF40                        hist_gradient_boosting        taxa_sobe_prevista  baixa                      0.536828                                                                                                                               
       RF40                        hist_gradient_boosting                       auc  baixa                      0.547819                                                                                                                               
       RF25                                                         datas_media_100   alta                          1800                                                                                                       media de 100 fechamentos
       RF25                                                    ativo_dias_media_100   alta                         12600                                                                                                       media de 100 fechamentos
       RF25                                                         datas_media_100  baixa                           924                                                                                                       media de 100 fechamentos
       RF25                                                    ativo_dias_media_100  baixa                          6468                                                                                                       media de 100 fechamentos
       RF25                                               datas_que_mudam_media_100                                  332                                     media de 100 fechamentos; de 2724 datas de teste, tipo de dia diferente do da media de 200
       RF25                                                         datas_media_250   alta                          1910                                                                                                       media de 250 fechamentos
       RF25                                                    ativo_dias_media_250   alta                         13370                                                                                                       media de 250 fechamentos
       RF25                                                         datas_media_250  baixa                           814                                                                                                       media de 250 fechamentos
       RF25                                                    ativo_dias_media_250  baixa                          5698                                                                                                       media de 250 fechamentos
       RF25                                               datas_que_mudam_media_250                                  124                                     media de 250 fechamentos; de 2724 datas de teste, tipo de dia diferente do da media de 200
       RF25                                     logistica               d_media_100                             0.003882                                                            media de 100 fechamentos; sinal +; na media de 200, - (outro sinal)
       RF25                                     logistica               d_media_250                            -0.017785                                                            media de 250 fechamentos; sinal -; na media de 200, - (mesmo sinal)
       RF25                                        arvore               d_media_100                             -0.00228                                                            media de 100 fechamentos; sinal -; na media de 200, - (mesmo sinal)
       RF25                                        arvore               d_media_250                             -0.01146                                                            media de 250 fechamentos; sinal -; na media de 200, - (mesmo sinal)
       RF25                                 random_forest               d_media_100                            -0.006635                                                            media de 100 fechamentos; sinal -; na media de 200, - (mesmo sinal)
       RF25                                 random_forest               d_media_250                            -0.006459                                                            media de 250 fechamentos; sinal -; na media de 200, - (mesmo sinal)
       RF25                        hist_gradient_boosting               d_media_100                            -0.011596                                                            media de 100 fechamentos; sinal -; na media de 200, - (mesmo sinal)
       RF25                        hist_gradient_boosting               d_media_250                            -0.014277                                                            media de 250 fechamentos; sinal -; na media de 200, - (mesmo sinal)
       RF26                                     logistica         intervalo_ab_alta                          50.98;55.29                                                                                        blocos de 20; blocos de 10: 50.91;55.29
       RF26                                     logistica        intervalo_ab_baixa                          46.88;54.94                                                                                        blocos de 20; blocos de 10: 47.08;54.81
       RF26                                     logistica               intervalo_d                           -6.72;2.28                                                                                         blocos de 20; blocos de 10: -6.55;2.23
       RF26                                     logistica               categoria_d        equivalencia dentro da margem                                      blocos de 20; blocos de 10: equivalencia dentro da margem; leitura (decide so no passo 3)
       RF26                                     logistica       desfecho_passos_1_3        equivalencia dentro da margem                                                                      blocos de 20; blocos de 10: equivalencia dentro da margem
       RF26                                     logistica            muda_categoria                                  nao                                                                                                                   blocos de 20
       RF26                                     logistica              largura_d_pp                                 9.00                                                                                   blocos de 20; blocos de 10: 8.78; razao 1.03
       RF26                                     logistica             taxa_descarte                                  0.0                                                                                                                   blocos de 20
       RF26                                        arvore         intervalo_ab_alta                          52.11;55.97                                                                                        blocos de 20; blocos de 10: 52.15;55.86
       RF26                                        arvore        intervalo_ab_baixa                          49.31;55.95                                                                                        blocos de 20; blocos de 10: 49.57;55.74
       RF26                                        arvore               intervalo_d                           -5.09;2.42                                                                                         blocos de 20; blocos de 10: -4.93;2.23
       RF26                                        arvore               categoria_d        equivalencia dentro da margem                                      blocos de 20; blocos de 10: equivalencia dentro da margem; leitura (decide so no passo 3)
       RF26                                        arvore       desfecho_passos_1_3        equivalencia dentro da margem                                                                      blocos de 20; blocos de 10: equivalencia dentro da margem
       RF26                                        arvore            muda_categoria                                  nao                                                                                                                   blocos de 20
       RF26                                        arvore              largura_d_pp                                 7.51                                                                                   blocos de 20; blocos de 10: 7.16; razao 1.05
       RF26                                        arvore             taxa_descarte                                  0.0                                                                                                                   blocos de 20
       RF26                                 random_forest         intervalo_ab_alta                          53.51;57.03                                                                                        blocos de 20; blocos de 10: 53.45;57.01
       RF26                                 random_forest        intervalo_ab_baixa                          50.31;56.93                                                                                        blocos de 20; blocos de 10: 50.52;56.80
       RF26                                 random_forest               intervalo_d                           -5.29;2.09                                                                                         blocos de 20; blocos de 10: -5.15;1.97
       RF26                                 random_forest               categoria_d        equivalencia dentro da margem                                      blocos de 20; blocos de 10: equivalencia dentro da margem; leitura (decide so no passo 3)
       RF26                                 random_forest       desfecho_passos_1_3        equivalencia dentro da margem                                                                      blocos de 20; blocos de 10: equivalencia dentro da margem
       RF26                                 random_forest            muda_categoria                                  nao                                                                                                                   blocos de 20
       RF26                                 random_forest              largura_d_pp                                 7.38                                                                                   blocos de 20; blocos de 10: 7.12; razao 1.04
       RF26                                 random_forest             taxa_descarte                                  0.0                                                                                                                   blocos de 20
       RF26                        hist_gradient_boosting         intervalo_ab_alta                          53.05;56.46                                                                                        blocos de 20; blocos de 10: 53.06;56.44
       RF26                        hist_gradient_boosting        intervalo_ab_baixa                          49.51;56.37                                                                                        blocos de 20; blocos de 10: 49.83;56.03
       RF26                        hist_gradient_boosting               intervalo_d                           -5.56;1.95                                                                                         blocos de 20; blocos de 10: -5.29;1.69
       RF26                        hist_gradient_boosting               categoria_d        equivalencia dentro da margem                                      blocos de 20; blocos de 10: equivalencia dentro da margem; leitura (decide so no passo 3)
       RF26                        hist_gradient_boosting       desfecho_passos_1_3        equivalencia dentro da margem                                                                      blocos de 20; blocos de 10: equivalencia dentro da margem
       RF26                        hist_gradient_boosting            muda_categoria                                  nao                                                                                                                   blocos de 20
       RF26                        hist_gradient_boosting              largura_d_pp                                 7.51                                                                                   blocos de 20; blocos de 10: 6.98; razao 1.08
       RF26                        hist_gradient_boosting             taxa_descarte                                  0.0                                                                                                                   blocos de 20
       RF26                                                               episodios   alta                            54 estado_200; 1890 datas de teste; maior sequencia 344; 17 com 10 datas ou mais; 13 com 20 datas ou mais; 7 com 60 datas ou mais
       RF26                                                               episodios  baixa                            54  estado_200; 834 datas de teste; maior sequencia 154; 17 com 10 datas ou mais; 11 com 20 datas ou mais; 4 com 60 datas ou mais
       RF39                   logistica-linha_base_limiar    intervalo_diferenca_ab   alta                    -3.65;1.77          em pp; estimativa -0.91; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39                   logistica-linha_base_limiar    intervalo_diferenca_ab  baixa                    -6.75;2.05          em pp; estimativa -2.14; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39                   logistica-linha_base_limiar     intervalo_diferenca_d                           -6.54;3.66          em pp; estimativa -1.23; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39              logistica-linha_base_taxa_global    intervalo_diferenca_ab   alta                   -7.35;-1.37          em pp; estimativa -4.31; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39              logistica-linha_base_taxa_global    intervalo_diferenca_ab  baixa                    -8.57;0.70          em pp; estimativa -3.78; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39              logistica-linha_base_taxa_global     intervalo_diferenca_d                           -5.00;5.84           em pp; estimativa 0.53; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39                      arvore-linha_base_limiar    intervalo_diferenca_ab   alta                    -2.24;2.19          em pp; estimativa -0.06; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39                      arvore-linha_base_limiar    intervalo_diferenca_ab  baixa                    -4.15;2.91          em pp; estimativa -0.58; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39                      arvore-linha_base_limiar     intervalo_diferenca_d                           -4.78;3.61          em pp; estimativa -0.52; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39                 arvore-linha_base_taxa_global    intervalo_diferenca_ab   alta                   -5.79;-1.07          em pp; estimativa -3.45; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39                 arvore-linha_base_taxa_global    intervalo_diferenca_ab  baixa                    -5.92;1.47          em pp; estimativa -2.21; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39                 arvore-linha_base_taxa_global     intervalo_diferenca_d                           -3.13;5.56           em pp; estimativa 1.24; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39               random_forest-linha_base_limiar    intervalo_diferenca_ab   alta                    -0.89;3.37           em pp; estimativa 1.22; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39               random_forest-linha_base_limiar    intervalo_diferenca_ab  baixa                    -3.27;3.99           em pp; estimativa 0.42; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39               random_forest-linha_base_limiar     intervalo_diferenca_d                           -5.03;3.31          em pp; estimativa -0.80; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39          random_forest-linha_base_taxa_global    intervalo_diferenca_ab   alta                    -4.56;0.19          em pp; estimativa -2.17; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39          random_forest-linha_base_taxa_global    intervalo_diferenca_ab  baixa                    -4.91;2.43          em pp; estimativa -1.22; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39          random_forest-linha_base_taxa_global     intervalo_diferenca_d                           -3.38;5.24           em pp; estimativa 0.96; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39      hist_gradient_boosting-linha_base_limiar    intervalo_diferenca_ab   alta                    -1.37;2.85           em pp; estimativa 0.73; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39      hist_gradient_boosting-linha_base_limiar    intervalo_diferenca_ab  baixa                    -3.85;3.17          em pp; estimativa -0.32; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39      hist_gradient_boosting-linha_base_limiar     intervalo_diferenca_d                           -5.15;2.97          em pp; estimativa -1.05; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39 hist_gradient_boosting-linha_base_taxa_global    intervalo_diferenca_ab   alta                   -5.01;-0.37          em pp; estimativa -2.67; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39 hist_gradient_boosting-linha_base_taxa_global    intervalo_diferenca_ab  baixa                    -5.58;1.64          em pp; estimativa -1.96; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
       RF39 hist_gradient_boosting-linha_base_taxa_global     intervalo_diferenca_d                           -3.52;4.95           em pp; estimativa 0.71; 100000 replicas validas; mesmas replicas dos 12; fora da regra de decisao e da familia de 12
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

## Segunda fonte de proventos (RF04; V1a e V1b)

Linhas do portal no universo da regra: 450 físicas, 445 distintas (as idênticas byte a byte são uma linha do cruzamento). Por linha distinta: conferem com o documento da emissora no IPE da CVM: 296; divergem: 117; sem texto: 0; sem documento selecionado: 32. Conferidas à mão (vale o documento): 8 corrigidas e 79 confirmadas; 30 sem o valor em nenhum documento da busca (ficam com o valor do portal) em `correcoes-proventos.csv`. Linha a linha em `cruzamento-proventos.csv`; as que não conferem, com o valor do portal, em `divergencias-proventos.csv` da etapa A (fora da *tag*). Conferem por degrau: 1: 171; 2: 125. Das que conferem depois do degrau 1, 21 tinham aviso na janela que não conferiu (desceram do aviso; não vão à conferência manual). Acaso: o valor com uma unidade a mais ou a menos na última casa também confere em 24 de 413 linhas. Acaso: o valor confere nos documentos do anúncio anterior da emissora em 24 de 386 linhas. Acaso por estrato: degrau 1: vizinho 11 de 171, anterior 10 de 150; degrau 2: vizinho 11 de 125, anterior 8 de 115; diverge: vizinho 2 de 117, anterior 6 de 111; sem_documento: vizinho 0 de 0, anterior 0 de 10. O próprio portal repete o valor do anúncio anterior em 20 linhas (fora da medida). As medidas de acaso só se relatam, por estrato, sem limiar: são indicador de especificidade, não taxa de erro (tabelas de histórico, ON e PN e parcelas põem números vizinhos legítimos nos documentos; regra V1b, §5b).

## Linhas de aquecimento fora (RF12)

Por corte, treino/avaliação: V2013=204/32; V2014=231/2; J00=238/0; J01=238/0; J02=238/0; J03=238/0; J04=238/0; J05=238/0; J06=238/0; J07=238/0; J08=238/0; J09=238/0; J10=238/0; J11=238/0; J12=238/0; J13=238/0; J14=238/0; J15=238/0; J16=238/0; J17=238/0; J18=238/0; J19=238/0; J20=238/0; J21=238/0

## O que ficou de fora nesta fase

- segunda fonte de proventos (RF04, pacote 17): as linhas sem documento selecionado no IPE ficam com o valor do portal, sem segunda fonte; contadas no relatório e listadas em cruzamento-proventos.csv

## Vieses não testados

- a sobreposição dos rótulos de dias vizinhos dentro do treino não é corrigida (`3-1-desenho.tex`)
- a configuração escolhida em 2013 e 2014 pode envelhecer até 2025 (`3-1-desenho.tex`)
- a análise não é cega: houve contas preliminares sobre o período de teste (`[estudo] analise`)
