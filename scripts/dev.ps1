$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..")
$backendDir = Join-Path $root "backend"
$frontendDir = Join-Path $root "frontend"
$venvPy = Join-Path $backendDir ".venv\Scripts\python.exe"

if (-not (Test-Path $venvPy)) {
    throw "Backend venv not found at $venvPy. Run setup instructions in README.md first."
}

Write-Host "Starting FastAPI backend on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
$backendJob = Start-Process -FilePath $venvPy -ArgumentList "-m", "uvicorn", "app.main:app", "--reload", "--host", "127.0.0.1", "--port", "8000" -WorkingDirectory $backendDir -PassThru -NoNewWindow

try {
    Write-Host "Starting Vite frontend on http://localhost:5173 ..." -ForegroundColor Cyan
    Set-Location $frontendDir
    npm run dev
} finally {
    if ($backendJob -and -not $backendJob.HasExited) {
        Write-Host "Stopping backend..." -ForegroundColor Yellow
        Stop-Process -Id $backendJob.Id -Force -ErrorAction SilentlyContinue
    }
}
