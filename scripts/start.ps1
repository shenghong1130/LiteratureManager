param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $ProjectRoot
if (-not (Test-Path -LiteralPath '.venv/Scripts/python.exe') -or -not (Test-Path -LiteralPath 'app/frontend/dist/index.html')) { throw 'Run scripts/install.ps1 first.' }
try {
    $Health = Invoke-RestMethod 'http://127.0.0.1:8000/api/health' -TimeoutSec 2
    if ($Health.version -eq '1.0.0') { Write-Host 'LiteratureManager is already running: http://127.0.0.1:8000'; if (-not $NoBrowser) { Start-Process 'http://127.0.0.1:8000' }; exit 0 }
    throw 'Port 8000 is occupied by another service.'
} catch { if ($_.Exception.Message -like '*occupied*') { throw } }
if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) { throw 'Port 8000 is occupied. Stop the existing service first.' }
New-Item -ItemType Directory -Force '.runtime' | Out-Null
$PythonExe = [System.IO.Path]::GetFullPath((Join-Path $ProjectRoot '.venv\Scripts\python.exe'))
$Server = Start-Process -FilePath $PythonExe -ArgumentList '-m','uvicorn','app.backend.main:app','--host','127.0.0.1','--port','8000' -WorkingDirectory $ProjectRoot -RedirectStandardOutput (Join-Path $ProjectRoot '.runtime/server.log') -RedirectStandardError (Join-Path $ProjectRoot '.runtime/server-error.log') -WindowStyle Hidden -PassThru
@{pid=$Server.Id;started=$Server.StartTime.ToUniversalTime().ToString('o');python=$PythonExe} | ConvertTo-Json | Set-Content -LiteralPath '.runtime/server.json' -Encoding UTF8
for ($Attempt=0; $Attempt -lt 40; $Attempt++) {
    Start-Sleep -Milliseconds 500
    if ($Server.HasExited) { throw 'Server failed. See .runtime/server-error.log' }
    try { $Health=Invoke-RestMethod 'http://127.0.0.1:8000/api/health' -TimeoutSec 1; break } catch {}
}
if (-not $Health) { throw 'Server startup timed out. See .runtime logs.' }
Write-Host 'LiteratureManager: http://127.0.0.1:8000'
if (-not $NoBrowser) { Start-Process 'http://127.0.0.1:8000' }
