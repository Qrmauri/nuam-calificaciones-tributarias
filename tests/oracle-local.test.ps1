# Regresiones del inicializador: Docker simulado, sin bases ni secretos reales.
$ErrorActionPreference = 'Stop'
$sourceScript = Join-Path (Split-Path -Parent $PSScriptRoot) 'scripts/oracle_local.ps1'
$tempRoot = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
$fixture = Join-Path $tempRoot ('nuam-inicializador-' + [guid]::NewGuid().ToString('N'))
$global:dockerCalls = [Collections.Generic.List[string]]::new()
$global:webId = ''
$global:mountSource = ''
$global:failCommand = ''
function global:docker {
    $command = $args -join '|'
    $global:dockerCalls.Add($command)
    $global:LASTEXITCODE = 0
    if ($global:failCommand -and $command.Contains($global:failCommand)) {
        $global:LASTEXITCODE = 1
        return
    }
    if ($command.EndsWith('ps|--all|--quiet|web')) { if ($global:webId) { $global:webId }; return }
    if ($args[0] -eq 'inspect') {
        if ($global:mountSource) {
            ConvertTo-Json -InputObject @(@{Destination='/run/secrets/totp_key'; Source=$global:mountSource}) -Compress
        } else { '[]' }
        return
    }
}
function Assert-True($condition, $message) {
    if (-not $condition) { throw $message }
}
function Reset-Fixture {
    $global:dockerCalls.Clear()
    $global:webId = ''
    $global:mountSource = ''
    $global:failCommand = ''
}
function Assert-Blocked($pattern) {
    $blocked = $false
    try { & (Join-Path $fixture 'scripts/oracle_local.ps1') up }
    catch { $blocked = $_.Exception.Message -match $pattern }
    Assert-True $blocked 'Se esperaba detener la actualización con una explicación.'
    Assert-True (-not ($global:dockerCalls | Where-Object { $_.Contains('|up|') })) 'No debe recrear servicios al fallar la comprobación.'
}
try {
    New-Item -ItemType Directory -Path (Join-Path $fixture 'scripts') -Force | Out-Null
    Copy-Item -LiteralPath $sourceScript -Destination (Join-Path $fixture 'scripts/oracle_local.ps1')
    foreach ($name in @('.env', '.env.oracle.local')) { New-Item -ItemType File -Path (Join-Path $fixture $name) | Out-Null }
    $script = Join-Path $fixture 'scripts/oracle_local.ps1'
    & $script up
    Assert-True ($global:dockerCalls[-1].Contains('|up|-d|--build|--wait|')) 'Una instalación sin TOTP debe poder iniciar.'
    Assert-True (-not $global:dockerCalls[-1].Contains('compose.totp.yaml')) 'TOTP sigue siendo opcional.'
    Write-Output 'OK: instalación nueva sin TOTP.'

    Reset-Fixture
    $global:webId = 'contenedor-sin-totp'
    & $script up
    Assert-True ($global:dockerCalls[-1].Contains('|up|-d|--build|--wait|')) 'Una instalación existente sin TOTP debe poder actualizarse.'
    Write-Output 'OK: instalación existente sin TOTP.'

    Reset-Fixture
    $global:webId = 'contenedor-detenido'
    $global:mountSource = '/clave-original/totp.key'
    Assert-Blocked 'Falta la clave TOTP original'
    Write-Output 'OK: clave ausente con contenedor existente, incluso detenido.'

    Reset-Fixture
    $global:failCommand = 'ps|--all'
    Assert-Blocked 'No se pudo comprobar la instalación'
    Write-Output 'OK: error al consultar Docker detiene la actualización.'

    Reset-Fixture
    $global:webId = 'contenedor'
    $global:failCommand = 'inspect'
    Assert-Blocked 'No se pudo comprobar el montaje'
    Write-Output 'OK: error de inspección detiene la actualización.'

    Reset-Fixture
    $keyDir = Join-Path $fixture '.secrets/totp'
    New-Item -ItemType Directory -Path $keyDir -Force | Out-Null
    $key = Join-Path $keyDir 'totp.key'
    [IO.File]::WriteAllText($key, 'clave-ficticia-solo-para-comprobar-que-no-se-modifica')
    $original = [IO.File]::ReadAllBytes($key)
    $global:webId = 'contenedor-con-totp'
    $global:mountSource = $key
    foreach ($action in @('up', 'migrate', 'check', 'status', 'test', 'down', 'seed')) {
        & $script $action
        Assert-True ($global:dockerCalls[-1].Contains('|-f|compose.totp.yaml|')) "Falta el complemento TOTP para $action."
        Assert-True ([Convert]::ToBase64String([IO.File]::ReadAllBytes($key)) -eq [Convert]::ToBase64String($original)) 'La clave debe conservarse sin cambios.'
    }
    Assert-True (Test-Path -LiteralPath (Join-Path $keyDir 'required')) 'Debe recordar que esta instalación usa TOTP.'
    Write-Output 'OK: siete acciones conservan el complemento y la clave original.'

    if ($env:OS -eq 'Windows_NT') {
        Reset-Fixture
        $global:webId = 'docker-desktop'
        $global:mountSource = $key.Replace('\', '/') -replace '^([a-zA-Z]):/', '/run/desktop/mnt/host/$1/'
        & $script up
        Assert-True ($global:dockerCalls[-1].Contains('|up|')) 'Debe reconocer la misma ruta traducida por Docker Desktop.'
        Write-Output 'OK: ruta equivalente de Docker Desktop.'
    }

    Reset-Fixture
    $global:webId = 'otra-configuracion'
    $global:mountSource = '/otra-instalacion/totp.key'
    Assert-Blocked 'El montaje TOTP existente usa otra ruta'
    Write-Output 'OK: no sustituir una clave montada desde otra ruta.'

    Reset-Fixture
    Remove-Item -LiteralPath $key
    Assert-Blocked 'Falta la clave TOTP original'
    Assert-True (-not (Test-Path -LiteralPath $key)) 'No debe generar una clave de reemplazo.'
    Write-Output 'OK: protección persistente tras down, sin recrear la clave.'
} finally {
    Remove-Item Function:\docker
    $resolved = [IO.Path]::GetFullPath($fixture)
    if ($resolved.StartsWith($tempRoot, [StringComparison]::OrdinalIgnoreCase) -and
        (Split-Path -Leaf $resolved).StartsWith('nuam-inicializador-')) {
        Remove-Item -LiteralPath $resolved -Recurse -Force
    }
}
