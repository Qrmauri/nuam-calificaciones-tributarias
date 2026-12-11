param(
    [ValidateSet('up', 'migrate', 'seed', 'test', 'check', 'status', 'down')]
    [string]$Action = 'status'
)
$ErrorActionPreference = 'Stop'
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
