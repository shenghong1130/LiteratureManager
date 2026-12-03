param([string]$Restore)
$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $ProjectRoot
if ($Restore) {
    if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) { throw 'Stop the server before CLI restore; alternatively use Settings > Restore.' }
    $Archive = (Resolve-Path -LiteralPath $Restore).Path
    & '.\.venv\Scripts\python.exe' -m app.backend.backup restore $Archive --confirm
} else {
    $Online = $false
    try { $Health=Invoke-RestMethod 'http://127.0.0.1:8000/api/health' -TimeoutSec 2; $Online=$Health.version -eq '1.0.0' } catch {}
    if ($Online) { (Invoke-RestMethod 'http://127.0.0.1:8000/api/backups' -Method Post).name }
    else { & '.\.venv\Scripts\python.exe' -m app.backend.backup backup }
}
if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { throw 'Backup/restore failed' }
