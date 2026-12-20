param(
    [ValidateSet('up', 'migrate', 'seed', 'test', 'check', 'status', 'down')]
    [string]$Action = 'status'
)
$ErrorActionPreference = 'Stop'
function Normalize-MountPath([string]$Value) {
    $normalized = $Value.Replace('\', '/').TrimEnd('/')
    if ($env:OS -eq 'Windows_NT') {
        $normalized = $normalized -replace '^/(?:run/desktop/mnt/host|host_mnt|mnt)/([a-zA-Z])/', '$1:/'
        $normalized = $normalized.ToLowerInvariant()
    }
    return $normalized
}
$projectPath = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $projectPath
try {
    foreach ($configFile in @('.env', '.env.oracle.local')) {
        if (-not (Test-Path -LiteralPath $configFile)) {
            throw "Falta $configFile. Ejecuta scripts/init_env.py y scripts/init_oracle_env.py según corresponda."
        }
    }
    $composeArgs = @('compose', '--env-file', '.env', '--env-file', '.env.oracle.local',
        '-f', 'compose.yaml', '-f', 'compose.oracle.yaml', '--profile', 'oracle-local')
    $totpKey = Join-Path $projectPath '.secrets/totp/totp.key'
    $totpRequired = Join-Path $projectPath '.secrets/totp/required'
    $hasTotpKey = Test-Path -LiteralPath $totpKey -PathType Leaf
    if ($hasTotpKey) {
        $composeArgs += @('-f', 'compose.totp.yaml')
    }
    if ($Action -eq 'up') {
        # Consultar también contenedores detenidos, sin leer sus variables privadas.
        $webIds = @(& docker @composeArgs ps --all --quiet web)
        if ($LASTEXITCODE -ne 0) { throw 'No se pudo comprobar la instalación existente. No se actualizó.' }
        $mountedTotp = $false
        foreach ($webId in $webIds) {
            $mountsJson = & docker inspect --format '{{json .Mounts}}' $webId
            if ($LASTEXITCODE -ne 0) { throw 'No se pudo comprobar el montaje TOTP. No se actualizó.' }
            $mounts = ConvertFrom-Json -InputObject ($mountsJson -join "`n")
            foreach ($mount in @($mounts | Where-Object { $_.Destination -eq '/run/secrets/totp_key' })) {
                $mountedTotp = $true
                if ($hasTotpKey -and (Normalize-MountPath $mount.Source) -cne (Normalize-MountPath $totpKey)) {
                    throw 'El montaje TOTP existente usa otra ruta. Conserva su clave original y su configuración Compose. No se actualizó.'
                }
            }
        }
        if (-not $hasTotpKey -and ($mountedTotp -or (Test-Path -LiteralPath $totpRequired))) {
            throw 'Falta la clave TOTP original en .secrets/totp/totp.key. Restáurala desde el respaldo; no generes otra. No se actualizó.'
        }
        if ($hasTotpKey -and -not (Test-Path -LiteralPath $totpRequired)) {
            # Recordar el uso de TOTP incluso después de down. No contiene secretos.
            New-Item -ItemType File -Path $totpRequired -Value 'Esta instalación requiere su clave TOTP original.' | Out-Null
        }
    }
    switch ($Action) {
        'up' { & docker @composeArgs up -d --build --wait --wait-timeout 600 }
        'migrate' { & docker @composeArgs exec web python manage.py migrate }
        'seed' {
            $secretPath = Join-Path $projectPath '.secrets'
            if (-not (Test-Path -LiteralPath $secretPath)) { throw 'Ejecuta scripts/init_oracle_env.py primero.' }
            & docker @composeArgs run --rm --no-deps --volume "${secretPath}:/run/nuam-secrets" web `
                python manage.py crear_usuarios_demo --archivo-credenciales /run/nuam-secrets/usuarios-desarrollo.json
        }
        'test' { & docker @composeArgs --profile oracle-tests run --rm oracle-tests }
        'check' { & docker @composeArgs exec web python manage.py check_connections --json }
        'status' { & docker @composeArgs ps }
        'down' { & docker @composeArgs down }
    }
    $commandExit = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $commandExit
