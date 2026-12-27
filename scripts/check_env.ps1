$ErrorActionPreference = "Stop"

Write-Host "=== Environment Check: Agentic Investigation Platform ===" -ForegroundColor Cyan

# Check uv
if (Get-Command uv -ErrorAction SilentlyContinue) {
    Write-Host "[OK] uv: $(uv --version)" -ForegroundColor Green
} else {
    Write-Host "[MISSING] uv not found. Install: https://docs.astral.sh/uv/" -ForegroundColor Red
}

# Check backend venv
$venvPy = Join-Path $PSScriptRoot "..\backend\.venv\Scripts\python.exe"
if (Test-Path $venvPy) {
    Write-Host "[OK] Backend venv Python: $(& $venvPy --version)" -ForegroundColor Green
} else {
    Write-Host "[WARN] Backend venv not found at backend\.venv. Run: uv venv --python 3.12 backend\.venv" -ForegroundColor Yellow
}

# Check Node & npm
if (Get-Command node -ErrorAction SilentlyContinue) {
    Write-Host "[OK] Node.js: $(node --version)" -ForegroundColor Green
} else {
    Write-Host "[MISSING] Node.js not found." -ForegroundColor Red
}

# Check Ollama
if (Get-Command ollama -ErrorAction SilentlyContinue) {
    Write-Host "[OK] Ollama CLI found" -ForegroundColor Green
    try {
        $resp = Invoke-RestMethod -Uri "http://localhost:11434/api/tags" -TimeoutSec 3
        $names = ($resp.models | ForEach-Object { $_.name }) -join ", "
        if ($names) {
            Write-Host "[OK] Ollama running. Models: $names" -ForegroundColor Green
        } else {
            Write-Host "[WARN] Ollama running, no models pulled yet. Try: ollama pull qwen3:8b" -ForegroundColor Yellow
        }
    } catch {
        Write-Host "[WARN] Ollama is not running. Start with: ollama serve" -ForegroundColor Yellow
    }
} else {
    Write-Host "[WARN] Ollama not found (optional if using LLM_PROVIDER=openai_compatible)." -ForegroundColor Yellow
}
