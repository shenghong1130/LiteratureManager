$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path $PSScriptRoot -Parent
$StatePath = Join-Path $ProjectRoot '.runtime/server.json'
if (-not (Test-Path -LiteralPath $StatePath)) { Write-Host 'No managed server found.'; exit 0 }
$State = Get-Content -LiteralPath $StatePath -Raw | ConvertFrom-Json
$Server = Get-Process -Id $State.pid -ErrorAction SilentlyContinue
if ($Server) {
    if ($Server.Path -ne $State.python -or [Math]::Abs(($Server.StartTime.ToUniversalTime() - [DateTime]::Parse($State.started).ToUniversalTime()).TotalSeconds) -gt 2) { throw 'PID was reused or process does not belong to this project. Refusing to stop it.' }
    # Windows venv python.exe may be a launcher with the actual Python server as a child.
    # The verified root PID and start time prevent stopping an unrelated reused PID.
    & taskkill.exe /PID $Server.Id /T /F | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Failed to stop the managed server process tree.' }
}
Remove-Item -LiteralPath $StatePath
Write-Host 'Server stopped. Running translations will be paused on next startup.'
