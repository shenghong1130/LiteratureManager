param([string]$OllamaDirectory='D:\app\Ollama',[string]$PDF2ZHDirectory='D:\app\PDF2ZH',[string]$OllamaVersion='0.40.19',[string]$Model='qwen3.5:2b-q4_K_M',[switch]$SkipModel)
$ErrorActionPreference='Stop'
$ProjectRoot=Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $ProjectRoot
foreach($Directory in @($OllamaDirectory,$PDF2ZHDirectory,'D:\data\Ollama\models','D:\data\PDF2ZH\cache','D:\data\PDF2ZH\assets')) {
    New-Item -ItemType Directory -Force -Path $Directory | Out-Null
    $Probe=Join-Path $Directory '.lm-write-probe'
    try { [IO.File]::WriteAllText($Probe,'test'); Remove-Item -LiteralPath $Probe } catch { throw "Directory is not writable: $Directory. Grant this account Modify permission, then rerun." }
}
$OllamaExe=Join-Path $OllamaDirectory 'ollama.exe'
if(-not(Test-Path -LiteralPath $OllamaExe)) {
    $Archive="D:\data\Ollama\ollama-$OllamaVersion-windows-amd64.zip"
    & curl.exe --fail --location --retry 3 --continue-at - --output $Archive "https://github.com/ollama/ollama/releases/download/v$OllamaVersion/ollama-windows-amd64.zip"
    if($LASTEXITCODE -ne 0){throw 'Ollama download failed'}
    Expand-Archive -LiteralPath $Archive -DestinationPath $OllamaDirectory -Force
}
$Python=Join-Path $PDF2ZHDirectory '.venv\Scripts\python.exe'
if(-not(Test-Path -LiteralPath $Python)) {
    & '.\.venv\Scripts\python.exe' -m venv (Join-Path $PDF2ZHDirectory '.venv')
    if($LASTEXITCODE -ne 0){throw 'PDF2ZH virtual environment creation failed'}
}
$env:NO_PROXY='*'
$PythonSeries = & $Python -c "import sys;print(str(sys.version_info.major)+'.'+str(sys.version_info.minor))"
$Dependencies = if($PythonSeries -eq '3.13'){'requirements-pdf2zh-win-py313.lock.txt'}else{'requirements-pdf2zh.txt'}
& $Python -m pip install --no-compile --index-url https://pypi.org/simple --cache-dir 'D:\data\PDF2ZH\cache\pip' -r $Dependencies
if($LASTEXITCODE -ne 0){throw 'PDF2ZH dependency installation failed'}
& $Python -m pip check
if($LASTEXITCODE -ne 0){throw 'PDF2ZH dependency validation failed'}
& powershell -NoProfile -ExecutionPolicy Bypass -File scripts/start_ollama.ps1 -OllamaDirectory $OllamaDirectory
if($LASTEXITCODE -ne 0){throw 'Ollama service failed'}
if(-not $SkipModel){& $OllamaExe pull $Model;if($LASTEXITCODE -ne 0){throw 'Model download failed'}}
Write-Host "PDF2ZH Python: $Python"
Write-Host 'Set this interpreter path in LiteratureManager settings if you used a non-default directory.'
