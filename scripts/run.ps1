$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
if (-not (Test-Path ".env.local")) { Copy-Item ".env.example" ".env.local"; Write-Host "Created .env.local. Edit it before connecting datasets or models." }
if (-not (Test-Path ".venv\Scripts\python.exe")) { throw "Python environment missing. Run .\scripts\setup.ps1 first." }
if (-not (Test-Path "node_modules")) { throw "Frontend dependencies missing. Run npm install first." }
Write-Host "Starting local API and Vite frontend in separate windows..."
Start-Process powershell -ArgumentList "-NoExit","-Command","Set-Location '$Root'; .\.venv\Scripts\python.exe -m uvicorn backend.app:app --reload --host 127.0.0.1 --port 8000"
Start-Process powershell -ArgumentList "-NoExit","-Command","Set-Location '$Root'; npm run dev"
Write-Host "Frontend: http://localhost:5173"
Write-Host "API health: http://127.0.0.1:8000/health"
Write-Host "API docs: http://127.0.0.1:8000/docs"
