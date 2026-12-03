param([string]$OllamaDirectory='D:\app\Ollama')
$ErrorActionPreference='Stop'
$ProjectRoot=Split-Path $PSScriptRoot -Parent
$OllamaExe=Join-Path $OllamaDirectory 'ollama.exe'
if (-not (Test-Path -LiteralPath $OllamaExe)) { throw "Ollama not installed: $OllamaExe" }
$env:OLLAMA_MODELS='D:\data\Ollama\models'
$env:OLLAMA_HOST='127.0.0.1:11434'
$env:OLLAMA_NUM_PARALLEL='1'
$env:OLLAMA_MAX_LOADED_MODELS='1'
$env:OLLAMA_CONTEXT_LENGTH='4096'
$env:OLLAMA_NO_CLOUD='1'
$env:LLAMA_ARG_CACHE_RAM='128'
$env:LLAMA_ARG_CTX_CHECKPOINTS='4'
[Environment]::SetEnvironmentVariable('OLLAMA_MODELS',$env:OLLAMA_MODELS,'User')
try { Invoke-RestMethod 'http://127.0.0.1:11434/api/version' -TimeoutSec 2 | Out-Null; Write-Host 'Ollama already running'; exit 0 } catch {}
New-Item -ItemType Directory -Force (Join-Path $ProjectRoot '.runtime') | Out-Null
$Process=Start-Process -FilePath $OllamaExe -ArgumentList 'serve' -WorkingDirectory $OllamaDirectory -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $ProjectRoot '.runtime/ollama.log') -RedirectStandardError (Join-Path $ProjectRoot '.runtime/ollama-error.log')
@{pid=$Process.Id;started=$Process.StartTime.ToUniversalTime().ToString('o');executable=$OllamaExe} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $ProjectRoot '.runtime/ollama.json') -Encoding UTF8
for($Attempt=0;$Attempt -lt 30;$Attempt++) {
    if($Process.HasExited){throw 'Ollama startup failed; see .runtime logs'}
    try { Invoke-RestMethod 'http://127.0.0.1:11434/api/version' -TimeoutSec 1 | Out-Null; Write-Host 'Ollama: http://127.0.0.1:11434'; exit 0 } catch { Start-Sleep -Milliseconds 500 }
}
throw 'Ollama startup timed out'
