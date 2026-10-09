$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "`n== AI Room Studio setup ==" -ForegroundColor Cyan
foreach ($cmd in @("git", "node", "npm", "python")) {
    if (Get-Command $cmd -ErrorAction SilentlyContinue) {
        $v = & $cmd --version 2>&1 | Select-Object -First 1
        Write-Host "[OK] $cmd : $v"
    } else {
        Write-Host "[MISSING] $cmd is not on PATH. Install it before continuing." -ForegroundColor Yellow
    }
}
if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw "Python is required. Install Python 3.11+ and retry." }
if (-not (Test-Path ".env.local")) { Copy-Item ".env.example" ".env.local"; Write-Host "Created .env.local. Set INTERIOR_DATASET_ROOT to your local dataset." }

if (-not (Test-Path ".venv")) {
    Write-Host "Creating Python virtual environment..."
    python -m venv .venv
}
$Py = Join-Path $Root ".venv\Scripts\python.exe"
Write-Host "Installing backend dependencies..."
& $Py -m pip install --upgrade pip
& $Py -m pip install -r backend/requirements.txt

Write-Host "`n== Model inventory (no large weights downloaded) ==" -ForegroundColor Cyan
& $Py scripts/model_manager.py inventory

if (Get-Command npm -ErrorAction SilentlyContinue) {
    Write-Host "`nInstalling frontend dependencies..."
    npm install
} else {
    Write-Host "npm missing. Install Node.js 20+ then run npm install." -ForegroundColor Yellow
}
Write-Host "`nSetup completed. Read README.md before downloading model weights." -ForegroundColor Green
Write-Host "Start frontend: npm run dev"
Write-Host "Start API: .\.venv\Scripts\python.exe -m uvicorn backend.app:app --reload --host 127.0.0.1 --port 8000"
