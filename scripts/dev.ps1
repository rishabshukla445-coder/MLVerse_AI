# Opens the MLVerse AI backend and frontend in two separate PowerShell windows.
$root = Split-Path -Parent $PSScriptRoot
Start-Process powershell -ArgumentList "-NoExit","-Command","cd '$root\backend'; uv run uvicorn app.main:app --reload --port 8000"
Start-Process powershell -ArgumentList "-NoExit","-Command","cd '$root\frontend'; npm run dev"
Write-Host "Backend docs: http://localhost:8000/docs"
Write-Host "Frontend:     http://localhost:3000"
