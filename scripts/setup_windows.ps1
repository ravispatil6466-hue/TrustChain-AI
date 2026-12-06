# Run from the repo root in PowerShell:  .\scripts\setup_windows.ps1
$ErrorActionPreference = "Stop"
python --version; node --version; npm --version
if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host "Created .env - edit SECRET_KEY" }
python -m venv backend\.venv
& backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Push-Location frontend; npm install; Pop-Location
Write-Host "Done. Backend: cd backend; .\.venv\Scripts\Activate.ps1; uvicorn app.main:app --reload"
Write-Host "Frontend: cd frontend; npm run dev"
