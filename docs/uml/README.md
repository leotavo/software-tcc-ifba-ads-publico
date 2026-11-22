# Diagramas UML do software

Os quatro diagramas do ADR-0013 §6d (repositório do texto; painel 84): casos de uso, componentes, implantação e classes, este
como **modelo de domínio conceitual**. O fonte é PlantUML (`*.puml`, com o estilo comum em `estilo.iuml`); o SVG versionado
fica ao lado de cada fonte. Conferidos contra `src/` do *commit* `ff2fd3b`, cujo `src/` e `manifesto.toml` são os do código
da `execucao-congelada-v2` (`11a8961`). O conjunto muda se o orientador pedir (§6d).

| Diagrama | Fonte | O que mostra |
|---|---|---|
| Casos de uso | `casos-de-uso.puml` | os comandos de `python -m avaliacao` por ator (Pesquisador, Reprodutor) e os sistemas externos |
| Componentes | `componentes.puml` | os 21 módulos de `src/avaliacao/` e os *imports* entre eles |
| Implantação | `implantacao.puml` | onde roda, o que lê e grava, e os três serviços de rede |
| Classes (conceitual) | `classes-conceitual.puml` | as entidades do domínio; o código as guarda em tabelas e tuplas, não em classes |

## Rastreabilidade: caso de uso → requisito → módulo

Requisitos do PLANO §1 (repositório do texto). Critério: cada caso cita os requisitos que **ele acrescenta**; os RF de base
(leitura, ajuste, rótulo, atributos, estado, partição) estão nos componentes, e `--fase 3` reúne os das Fases 2 e 3. Os RF de
"Refazer só a etapa B" são os de `--fase 3 --medida`; `--fase 2 --medida` refaz a etapa B da Fase 2, sem intervalo. G2 é a
porta do registro de execuções (PLANO §8); G4 e V3, nesta tabela, são decisões do autor de 13/11/2026 (PLANO §13.1:
reprodução por terceiro e tabela de fatores).

| Caso de uso | Comando | Requisitos | Módulo (função) |
|---|---|---|---|
| Baixar o COTAHIST | `--baixar` | RF01, RF28 | `obtencao.baixar_zips` |
| Coletar proventos e eventos do portal da B3 | `--coletar [PASTA] [--sem-rede]` | RF02, RF28 (G4) | `obtencao.coletar_portal`, `coleta/` |
| Conferir a coleta pela tabela de fatores | `--fatores` | RF28 (V3) | `fatores`, `__main__.conferir_fatores` |
| Reconferir a *tag* com os dados da B3 | `--historia-6 [PASTA]` | história 6 | `__main__.historia_6` |
| Rodar o estudo (execução congelada) | `--fase 3` | RNF1; história 1 | `__main__.fase_3_congelada` |
| Escolher as configurações sem ler 2015+ (Reprodutor: não exige a *tag*) | `--fase 1\|2 --ate-selecao` | RF10, RF13, RF30; história 4 | `__main__.selecao_da_fase_1`, `selecao_da_fase_2`; `medida.escolher` |
| Rodar a Fase 1 (LREN3 × logística) | `--fase 1` | RF15, RF16, RF29 | `__main__.fase_1` |
| Rodar a Fase 2 | `--fase 2` | RF09–RF18, RF23, RF24, RF27, RF33, RF34, RF40 | `__main__.fase_2_completa`, `etapa_a_fase_2`, `etapa_b_fase_2` |
| Refazer só a etapa B | `--fase 2\|3 --medida PASTA` | RF19–RF22, RF25, RF26, RF31, RF35–RF39, RF42; história 5 | `__main__.fase_2_medida`, `fase_3_medida` |
| Comparar duas execuções congeladas | `--comparar A B` | RNF1 | `congelada`, `__main__.comparar_congeladas` |
| Gravar o conteúdo da *tag* | `--congelar A B` | RNF3 | `congelada`, `__main__.congelar` |
| Cruzar os proventos com a segunda fonte | `--cvm [--sem-rede]` | RF04 | `cvm`, `__main__.segunda_fonte` |
| Conferir a *tag* do manifesto no servidor (incluído) | — | RNF7 | `execucao.conferir_tag_do_manifesto` |
| Conferir os arquivos pelo SHA-256 do manifesto (incluído) | — | RF28 | `manifesto.conferir_dados` (via `execucao.montar_painel` e `__main__.conferir_fatores`); em `--baixar`, `obtencao.baixar_zips`; em `--cvm`, `__main__.segunda_fonte` |
| Registrar a execução (incluído) | — | G2 | `execucao.registrar` |

Os requisitos de cada componente são os da tabela do PLANO §2, atualizada pelo código em `medida`, `intervalo`, `modelos`,
`atributos`, `eventos`, `manifesto`, `execucao` e `congelada`, e com os quatro módulos que entraram depois dela: `cvm` (RF04,
pacote 17), `obtencao` (G4, pacote 18), `fatores` (V3, pacote 18) e `diferenca` (RF39, pacote 19). As 48 setas módulo → módulo
do diagrama de componentes representam os 54 *imports* internos de `src/avaliacao/` (a seta do `__main__` para o pacote da
etapa B vale 7), conferidos pela árvore sintática do código.

Figuras no PDF: componentes em página própria, em paisagem (ampliar o SVG); casos de uso e implantação em página inteira.
A crítica cega de 21/11/2026 (repositório do texto, `docs/pesquisa/critica-cega-uml-2026-11-21.md`) deu 24 achados; os 16 com
prazo "antes do envio" foram aplicados, e os outros oito (A4, A10, A16, A19–A22, A24) ficam para a entrega final.

## Como renderizar

Escolha do autor em 21/11/2026 (painel 107, rodada 2, alternativa X3; repositório do texto,
`docs/pesquisa/mcda-brutos/painel-107-render-uml/`): PlantUML com o Graphviz, tudo portátil, fora do repositório, sem instalador
e sem mexer no PATH.

```powershell
pwsh -File docs\uml\ferramentas.ps1   # baixa e confere as três ferramentas em ..\plantuml-render
pwsh -File docs\uml\render.ps1        # confere o jar, testa o Graphviz e a sintaxe, grava SVG e PNG ao lado de cada .puml
```

| Ferramenta | Versão | SHA-256 do arquivo baixado (conferido contra a origem) |
|---|---|---|
| PlantUML | `plantuml-1.2026.10.jar` | `e9bc9e6b2eb715e8c0c929f3dcb5fc1923be13f37599b09c293c66d354e88686` (digest do asset na *release*) |
| JRE Eclipse Temurin | 21.0.13.1+2 (`OpenJDK21U-jre_x64_windows_hotspot_21.0.13.1_2.zip`) | `e15ee1e54a5a3b38027a09cedfa87bc3348d7dd3ce50866dd3d9671d7fffc6c1` (API da Adoptium) |
| Graphviz | 16.1.2 (`windows_10_cmake_Release_Graphviz-16.1.2-win64.zip`) | `0924501672e796e05d3b6dd402d518e352ed28e9329dc668f40ce52357aa9f4b` (`.sha256` publicado) |

Fonte do texto: Arial (`estilo.iuml`). O SVG mede o texto pelas fontes que a JVM acha no sistema: noutra máquina sem Arial, as
caixas podem sair com larguras um pouco diferentes; o conteúdo não muda. PNG a 200 dpi (`-Sdpi=200`), para o PDF de
arquitetura; `PLANTUML_LIMIT_SIZE=16384`, para o PNG de componentes não ser cortado em 4096 px. Renders seguidos do mesmo fonte deram o
mesmo SHA-256 (conferido nos diagramas que não mudaram entre duas execuções). A pasta das ferramentas fica até a entrega final
(09/01/2027) e depois é apagada.

| Render (21/11/2026) | SHA-256 |
|---|---|
| `casos-de-uso.svg` | `52aa1c832f5c861dcd241c0084bdd755b434e232477e2775aa13cc4909aabb09` |
| `componentes.svg` | `3f19d1c6e097af1c727be706ae9b23aaaf649c055a17daec4119c957a301deb8` |
| `implantacao.svg` | `7209076369e179693d8a96ecf678b27ecac0457367e73ae1fe940558f3a28b5f` |
| `classes-conceitual.svg` | `086cbc82e3f09735711a8f5b44a12d14f5abc2b71bab2d77362ad82b6d6a73d9` |
