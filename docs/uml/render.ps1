# Renderiza os quatro diagramas UML de docs/uml/: Graphviz portátil, sem Smetana.
# Confere o SHA-256 do jar, testa o Graphviz e a sintaxe, e grava ao lado de cada .puml o SVG (versionado) e o PNG a
# 200 dpi. Nada é baixado aqui: as ferramentas vêm de ferramentas.ps1.
# Uso: pwsh -File docs\uml\render.ps1 [-Pasta PASTA]   (padrão: plantuml-render, ao lado do repositório)
param([string]$Pasta = (Join-Path $PSScriptRoot "..\..\..\plantuml-render"))
$ErrorActionPreference = "Stop"
$jar = Join-Path $Pasta "plantuml-1.2026.10.jar"
$esperado = "e9bc9e6b2eb715e8c0c929f3dcb5fc1923be13f37599b09c293c66d354e88686"
if ((Get-FileHash -Algorithm SHA256 $jar).Hash.ToLower() -ne $esperado) { throw "SHA-256 do jar difere de $esperado" }
$java = (Get-ChildItem -Recurse -Filter java.exe (Join-Path $Pasta "jre") | Select-Object -First 1).FullName
$dot = (Get-ChildItem -Recurse -Filter dot.exe (Join-Path $Pasta "graphviz") | Select-Object -First 1).FullName
$env:GRAPHVIZ_DOT = $dot  # só neste processo
$aqui = $PSScriptRoot
$fontes = "casos-de-uso", "componentes", "implantacao", "classes-conceitual" | ForEach-Object { Join-Path $aqui "$_.puml" }

& $java -version 2>&1 | Select-Object -First 1
& $java -jar $jar -version | Select-Object -First 1
& $java -jar $jar -testdot
& $java -jar $jar -checkonly @fontes
if ($LASTEXITCODE -ne 0) { throw "erro de sintaxe num dos .puml" }
& $java "-Djava.awt.headless=true" "-DPLANTUML_LIMIT_SIZE=16384" -jar $jar -charset UTF-8 -tsvg @fontes
if ($LASTEXITCODE -ne 0) { throw "falha no render SVG" }
& $java "-Djava.awt.headless=true" "-DPLANTUML_LIMIT_SIZE=16384" -jar $jar -charset UTF-8 -tpng "-Sdpi=200" @fontes
if ($LASTEXITCODE -ne 0) { throw "falha no render" }
Get-ChildItem $aqui -Include *.svg, *.png -Recurse | ForEach-Object { "{0}  {1}" -f (Get-FileHash -Algorithm SHA256 $_.FullName).Hash.ToLower(), $_.Name }
