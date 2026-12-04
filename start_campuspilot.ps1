
$ErrorActionPreference = "Stop"

# Project paths
$ProjectRoot = $PSScriptRoot
$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$Frontend = Join-Path $ProjectRoot "frontend"

Write-Host ""
Write-Host "====================================" -ForegroundColor Cyan
Write-Host "       CAMPUSPILOT AI STARTUP       " -ForegroundColor Cyan
Write-Host "====================================" -ForegroundColor Cyan

# Check required files
if (!(Test-Path $Python -PathType Leaf)) {
    Write-Host "Python virtual environment not found!" -ForegroundColor Red
    exit 1
}

if (!(Test-Path (Join-Path $Frontend "package.json"))) {
    Write-Host "Frontend package.json not found!" -ForegroundColor Red
    exit 1
}

if (!(Get-Command npm -ErrorAction SilentlyContinue)) {
    Write-Host "npm is not installed or not in PATH!" -ForegroundColor Red
    exit 1
}

# Check Ollama
Write-Host "`n[1/3] Checking Ollama..." -ForegroundColor Yellow

$ollamaReady = $false

try {
    $ollamaStatus = Invoke-RestMethod `
        -Uri "http://127.0.0.1:11434/api/tags" `
        -TimeoutSec 3

    $ollamaReady = $true
}
catch {
    $ollamaCommand = Get-Command ollama -ErrorAction SilentlyContinue

    if ($ollamaCommand) {
        Write-Host "Starting Ollama..." -ForegroundColor Yellow
        Start-Process -FilePath $ollamaCommand.Source `
            -ArgumentList "serve"

        for ($i = 0; $i -lt 10; $i++) {
            Start-Sleep -Seconds 1

            try {
                $ollamaStatus = Invoke-RestMethod `
                    -Uri "http://127.0.0.1:11434/api/tags" `
                    -TimeoutSec 2

                $ollamaReady = $true
                break
            }
            catch {}
        }
    }
}

if ($ollamaReady) {
    Write-Host "Ollama is running." -ForegroundColor Green

    $modelFound = $ollamaStatus.models.name -contains "qwen2.5:3b-instruct"

    if (!$modelFound) {
        Write-Warning "qwen2.5:3b-instruct was not found in Ollama."
    }
}
else {
    Write-Warning "Ollama is unavailable. AI features may not work."
}

# Check backend
Write-Host "`n[2/3] Checking FastAPI backend..." -ForegroundColor Yellow

$backendRunning = Test-NetConnection 127.0.0.1 `
    -Port 8000 -InformationLevel Quiet `
    -WarningAction SilentlyContinue

if (!$backendRunning) {
    $backendCommand = "Set-Location '$ProjectRoot'; & '$Python' -m uvicorn backend.main:app --reload"

    Start-Process powershell.exe -ArgumentList @(
        "-NoExit",
        "-ExecutionPolicy", "Bypass",
        "-Command", $backendCommand
    )

    Write-Host "Backend startup requested." -ForegroundColor Green
}
else {
    Write-Host "Backend is already running." -ForegroundColor Green
}

# Check frontend
Write-Host "`n[3/3] Checking React frontend..." -ForegroundColor Yellow

$frontendRunning = Test-NetConnection 127.0.0.1 `
    -Port 5173 -InformationLevel Quiet `
    -WarningAction SilentlyContinue

if (!$frontendRunning) {
    $frontendCommand = "Set-Location '$Frontend'; npm run dev -- --host 127.0.0.1"

    Start-Process powershell.exe -ArgumentList @(
        "-NoExit",
        "-ExecutionPolicy", "Bypass",
        "-Command", $frontendCommand
    )

    Write-Host "Frontend startup requested." -ForegroundColor Green
}
else {
    Write-Host "Frontend is already running." -ForegroundColor Green
}

# Final status
Start-Sleep -Seconds 4

Write-Host ""
Write-Host "====================================" -ForegroundColor Green
Write-Host "      CAMPUSPILOT AI READY          " -ForegroundColor Green
Write-Host "====================================" -ForegroundColor Green

Write-Host "Frontend: http://localhost:5173/"
Write-Host "Backend:  http://127.0.0.1:8000/"
Write-Host ""

Start-Process "http://localhost:5173/"
