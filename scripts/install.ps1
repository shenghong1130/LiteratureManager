$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $ProjectRoot
foreach ($Tool in @('python','node','npm.cmd','git')) { Get-Command $Tool -ErrorAction Stop | Out-Null }
python --version
node --version
npm.cmd --version
git --version
if (-not (Test-Path -LiteralPath '.venv/Scripts/python.exe')) { python -m venv .venv; if ($LASTEXITCODE -ne 0) { throw 'Python venv creation failed' } }
& '.\.venv\Scripts\python.exe' -m pip install -r requirements.txt --cache-dir data/cache/pip
if ($LASTEXITCODE -ne 0) { throw 'Python dependency installation failed' }
Push-Location -LiteralPath 'app/frontend'
try {
    npm.cmd ci --cache ../../data/cache/npm --no-audit --no-fund
    if ($LASTEXITCODE -ne 0) { throw 'npm ci failed' }
    npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed' }
} finally { Pop-Location }
Write-Host 'Installation completed. Run: powershell -ExecutionPolicy Bypass -File scripts/start.ps1'
