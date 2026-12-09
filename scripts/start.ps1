[CmdletBinding()]
param(
    [switch]$NoBuild,
    [switch]$NoWait
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw "No encuentro Docker CLI. Instala/inicia Kiri (o Docker Desktop) y vuelve a ejecutar este script."
    }

    docker compose version | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "Docker Compose no está disponible en el runtime configurado."
    }

    if (-not (Test-Path ".env")) {
        if (Test-Path ".env.example") {
            Copy-Item ".env.example" ".env"
            Write-Host "Creado .env desde .env.example. Revisa sus valores si necesitas personalizar la ingesta." -ForegroundColor Yellow
        } else {
            throw "Falta .env y tampoco existe .env.example."
        }
    }

    Write-Host "Levantando API, frontend, collector, PostgreSQL/TimescaleDB y Redis..." -ForegroundColor Cyan
    $composeArgs = @("compose", "up", "-d")
    if (-not $NoBuild) { $composeArgs += "--build" }
    & docker @composeArgs
    if ($LASTEXITCODE -ne 0) { throw "docker compose up falló (código $LASTEXITCODE)." }

    if (-not $NoWait) {
        $apiReady = $false
        $uiReady = $false
        for ($attempt = 1; $attempt -le 20; $attempt++) {
            try {
                $api = Invoke-RestMethod -Uri "http://localhost:8000/health" -TimeoutSec 5
                $apiReady = ($api.status -eq "ok")
            } catch { $apiReady = $false }
            try {
                $response = Invoke-WebRequest -Uri "http://localhost:3000" -UseBasicParsing -TimeoutSec 5
                $uiReady = ($response.StatusCode -eq 200)
            } catch { $uiReady = $false }
            if ($apiReady -and $uiReady) { break }
            Write-Host "Esperando servicios HTTP... ($attempt/20)" -ForegroundColor DarkGray
            Start-Sleep -Seconds 2
        }
        if (-not $apiReady -or -not $uiReady) {
            Write-Host "Los contenedores se iniciaron, pero la comprobación HTTP no terminó correctamente." -ForegroundColor Yellow
            docker compose ps
            throw "Revisa los logs con: docker compose logs --tail 100"
        }
    }

    Write-Host ""
    Write-Host "Predictor iniciado correctamente." -ForegroundColor Green
    Write-Host "Dashboard : http://localhost:3000"
    Write-Host "API       : http://localhost:8000"
    Write-Host "OpenAPI   : http://localhost:8000/docs"
    Write-Host ""
    docker compose ps
} finally {
    Pop-Location
}
