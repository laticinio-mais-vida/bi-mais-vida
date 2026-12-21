# Junta num .zip só o que o coletor usa, para levar à máquina Linux da rede do servidor do ERP.
# Uso (no PowerShell, na pasta do projeto):
#   powershell -ExecutionPolicy Bypass -File deploy\coletor\montar_pacote.ps1
#   powershell -ExecutionPolicy Bypass -File deploy\coletor\montar_pacote.ps1 -ComSemente
# -ComSemente leva junto o dados\cache.duckdb deste PC: o histórico da carteira até hoje, de onde o coletor continua.
#   Use na primeira instalação, logo depois da última extração do painel do PC, e nunca nas atualizações do código
#   (o cache de lá já está mais novo).
# O .zip sai em dados\bi-coletor.zip (a pasta dados fica fora do git). Não leva config.ini nem senha nenhuma.
param([switch]$ComSemente, [string]$Destino)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem

$raiz = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
if (-not $Destino) { $Destino = Join-Path $raiz "dados\bi-coletor.zip" }
New-Item -ItemType Directory -Force (Split-Path $Destino) | Out-Null
if (Test-Path $Destino) { Remove-Item $Destino }

# origem (a partir da pasta do projeto) -> nome dentro do .zip
$arquivos = [ordered]@{
    "deploy\coletor\Dockerfile"         = "bi-coletor/Dockerfile"
    "deploy\coletor\docker-compose.yml" = "bi-coletor/docker-compose.yml"
    "deploy\coletor\config.modelo.ini"  = "bi-coletor/config.modelo.ini"
    "deploy\coletor\diagnostico.sh"     = "bi-coletor/diagnostico.sh"
    "deploy\coletor\LEIA-ME.txt"        = "bi-coletor/LEIA-ME.txt"
    "coletor.py"                        = "bi-coletor/coletor.py"
    "bi\__init__.py"                    = "bi-coletor/bi/__init__.py"
    "bi\cache.py"                       = "bi-coletor/bi/cache.py"
    "bi\carteira.py"                    = "bi-coletor/bi/carteira.py"
    "bi\coletor.py"                     = "bi-coletor/bi/coletor.py"
    "bi\fb.py"                          = "bi-coletor/bi/fb.py"
    "bi\fb_gravacao.py"                 = "bi-coletor/bi/fb_gravacao.py"
    "bi\ordem_gravacao.py"              = "bi-coletor/bi/ordem_gravacao.py"
    "bi\publicacao.py"                  = "bi-coletor/bi/publicacao.py"
}

$zip = [System.IO.Compression.ZipFile]::Open($Destino, [System.IO.Compression.ZipArchiveMode]::Create)
try {
    foreach ($origem in $arquivos.Keys) {
        # Texto com quebra de linha do Linux (o .sh não roda com a do Windows) e sem a marca do começo do arquivo.
        $texto = [System.IO.File]::ReadAllText((Join-Path $raiz $origem), [System.Text.Encoding]::UTF8) -replace "`r`n", "`n"
        $bytes = (New-Object System.Text.UTF8Encoding($false)).GetBytes($texto)
        $entrada = $zip.CreateEntry($arquivos[$origem], [System.IO.Compression.CompressionLevel]::Optimal)
        $saida = $entrada.Open()
        try { $saida.Write($bytes, 0, $bytes.Length) } finally { $saida.Dispose() }
    }
    foreach ($pasta in "bi-coletor/dados/", "bi-coletor/logs/") { [void]$zip.CreateEntry($pasta) }
    if ($ComSemente) {
        $cache = Join-Path $raiz "dados\cache.duckdb"
        if (-not (Test-Path $cache)) { throw "nao achei ${cache}: abra o painel do PC uma vez para ele montar o cache" }
        [void][System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
            $zip, $cache, "bi-coletor/dados/cache.duckdb", [System.IO.Compression.CompressionLevel]::Optimal)
    }
} finally { $zip.Dispose() }

# (as mensagens ficam sem acento: o PowerShell 5.1 le este arquivo sem a marca de UTF-8 e trocaria as letras)
$commit = (& git -C $raiz rev-parse --short HEAD 2>$null)
# O pacote leva o que esta na pasta, com ou sem commit: avisa quando ha alteracao ainda nao gravada no git.
if (& git -C $raiz status --porcelain -- @($arquivos.Keys | ForEach-Object { $_ -replace '\\', '/' }) 2>$null) {
    $commit = "$commit + alteracoes sem commit"
}
"{0} ({1:N1} MB){2}; codigo em {3}" -f $Destino, ((Get-Item $Destino).Length / 1MB),
    $(if ($ComSemente) { ", com a semente do historico da carteira" } else { ", sem a semente" }), $commit
