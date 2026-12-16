# Baixa as ferramentas de render dos diagramas UML numa pasta fora do repositório, sem instalador e sem mexer no PATH,
# e confere o SHA-256 de cada arquivo contra o publicado pela origem.
#   1) plantuml-1.2026.10.jar (GitHub plantuml/plantuml; SHA-256 do digest do asset na release)
#   2) JRE Eclipse Temurin 21, zip para Windows x64 (API da Adoptium; SHA-256 da própria API)
#   3) Graphviz 16.1.2, zip para Windows 64 bits (releases do projeto no GitLab; SHA-256 do arquivo .sha256 publicado)
# Uso: pwsh -File docs\uml\ferramentas.ps1 [-Pasta PASTA]   (padrão: plantuml-render, ao lado do repositório)
# Para tirar tudo: apagar a pasta (prevista até a entrega final, 09/01/2027).
param([string]$Pasta = (Join-Path $PSScriptRoot "..\..\..\plantuml-render"))
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
New-Item -ItemType Directory -Force $Pasta | Out-Null

function Confere([string]$Arquivo, [string]$Esperado) {
    $obtido = (Get-FileHash -Algorithm SHA256 $Arquivo).Hash.ToLower()
    if ($obtido -ne $Esperado.ToLower()) { Remove-Item $Arquivo; throw "SHA-256 de $Arquivo difere: $obtido (esperado $Esperado)" }
    "ok  $([IO.Path]::GetFileName($Arquivo))  sha256 $obtido"
}

# 1) PlantUML
$jar = Join-Path $Pasta "plantuml-1.2026.10.jar"
if (-not (Test-Path $jar)) {
    Invoke-WebRequest "https://github.com/plantuml/plantuml/releases/download/v1.2026.10/plantuml-1.2026.10.jar" -OutFile $jar
}
Confere $jar "e9bc9e6b2eb715e8c0c929f3dcb5fc1923be13f37599b09c293c66d354e88686"

# 2) JRE Temurin 21 (a versão 21 mais recente na data do download; fica registrada abaixo e no README)
$jre = (Invoke-RestMethod "https://api.adoptium.net/v3/assets/latest/21/hotspot?architecture=x64&image_type=jre&os=windows&vendor=eclipse")[0]
$zipJre = Join-Path $Pasta $jre.binary.package.name
if (-not (Test-Path $zipJre)) { Invoke-WebRequest $jre.binary.package.link -OutFile $zipJre }
Confere $zipJre $jre.binary.package.checksum
"JRE: $($jre.release_name)"
Expand-Archive -Force $zipJre (Join-Path $Pasta "jre")

# 3) Graphviz 16.1.2
$rel = Invoke-RestMethod "https://gitlab.com/api/v4/projects/graphviz%2Fgraphviz/releases/16.1.2"
$zipLink = $rel.assets.links | Where-Object { $_.name -match "Release.*win64\.zip$" } | Select-Object -First 1
$shaLink = $rel.assets.links | Where-Object { $_.name -eq "$($zipLink.name).sha256" } | Select-Object -First 1
if (-not $zipLink -or -not $shaLink) { throw "não achei o zip win64 e o .sha256 na release 16.1.2 do Graphviz" }
$zipGv = Join-Path $Pasta $zipLink.name
if (-not (Test-Path $zipGv)) { Invoke-WebRequest $zipLink.url -OutFile $zipGv }
$conteudo = (Invoke-WebRequest $shaLink.url).Content
if ($conteudo -is [byte[]]) { $conteudo = [Text.Encoding]::ASCII.GetString($conteudo) }
$shaGv = ($conteudo.Trim() -split "\s+")[0]
Confere $zipGv $shaGv
"Graphviz: $($zipLink.name)"
Expand-Archive -Force $zipGv (Join-Path $Pasta "graphviz")
$dot = Get-ChildItem -Recurse -Filter dot.exe (Join-Path $Pasta "graphviz") | Select-Object -First 1
& $dot.FullName -c  # registra os plugins dentro da própria pasta (config6), sem tocar fora dela
"dot: $($dot.FullName)"
& $dot.FullName -V
