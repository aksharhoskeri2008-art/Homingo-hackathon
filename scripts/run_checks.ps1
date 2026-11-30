$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { Write-Host "No .venv found at $py" -ForegroundColor Red; exit 1 }

if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
    Write-Host "Port 8000 is already in use. Stop the running server first (Ctrl+C in its window)." -ForegroundColor Red
    exit 1
}

$log = Join-Path $root "server_check.log"
$err = Join-Path $root "server_check.err.log"
$srv = Start-Process -FilePath $py -ArgumentList "-m","uvicorn","app.main:app","--port","8000" -WorkingDirectory $root -RedirectStandardOutput $log -RedirectStandardError $err -PassThru -WindowStyle Hidden
try {
    $ready = $false
    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep -Seconds 1
        if ($srv.HasExited) { break }
        try {
            $r = Invoke-WebRequest -Uri "http://127.0.0.1:8000/api/v1/health/live" -UseBasicParsing -TimeoutSec 2
            if ($r.StatusCode -eq 200) { $ready = $true; break }
        } catch {}
    }
    if (-not $ready) {
        Write-Host "Server did not start. Last log lines:" -ForegroundColor Red
        Get-Content $err -Tail 25
        exit 1
    }
    Write-Host "Server is up." -ForegroundColor Green
    $failed = 0
    foreach ($s in @("scripts\gate_check.py", "scripts\smoke_web.py", "scripts\demo_flow.py")) {
        Write-Host ""
        Write-Host "=== $s ===" -ForegroundColor Cyan
        & $py $s
        if ($LASTEXITCODE -ne 0) { $failed++; Write-Host "FAILED: $s" -ForegroundColor Red }
    }
    Write-Host ""
    Write-Host "Scripts failed: $failed"
}
finally {
    if ($srv -and -not $srv.HasExited) { Stop-Process -Id $srv.Id -Force }
}