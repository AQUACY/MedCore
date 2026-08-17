# Persist Ollama GPU settings across Windows logins.
# Run once in PowerShell (as your user, not as admin unless Ollama is installed for all users):
#   powershell -ExecutionPolicy Bypass -File scripts/setup-ollama-windows.ps1
#
# Surface Book 2:
#   - GTX 1060 healthy  -> CUDA (OLLAMA_VULKAN=0)
#   - GTX 1060 error 47 -> Intel iGPU via Vulkan (OLLAMA_VULKAN=1)

$ErrorActionPreference = "Continue"

function Set-UserEnv([string]$Name, [string]$Value) {
    [System.Environment]::SetEnvironmentVariable($Name, $Value, "User")
    Set-Item -Path "Env:$Name" -Value $Value
    Write-Host "  $Name=$Value"
}

$nvidiaOk = $false
try {
    $smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
    if ($smi) {
        $out = & nvidia-smi --query-gpu=name,uuid --format=csv,noheader 2>$null
        if ($LASTEXITCODE -eq 0 -and $out) { $nvidiaOk = $true }
    }
} catch { $nvidiaOk = $false }

Write-Host "Ollama user environment (survives reboot)"
Set-UserEnv "OLLAMA_HOST" "127.0.0.1:11434"
Set-UserEnv "OLLAMA_KEEP_ALIVE" "30m"

if ($nvidiaOk) {
    Write-Host "NVIDIA GPU detected — preferring CUDA over Vulkan iGPU."
    Set-UserEnv "OLLAMA_VULKAN" "0"
} else {
    Write-Host "No NVIDIA GPU visible — enabling Vulkan for Intel iGPU."
    Set-UserEnv "OLLAMA_VULKAN" "1"
}

$ollamaDir = Join-Path $env:LOCALAPPDATA "Programs\Ollama"
$ollamaApp = Join-Path $ollamaDir "ollama app.exe"
$ollamaExe = Join-Path $ollamaDir "ollama.exe"
if (-not (Test-Path $ollamaApp)) { $ollamaApp = Join-Path $ollamaDir "Ollama.exe" }

Get-Process -Name "ollama","ollama app" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 1

if (Test-Path $ollamaApp) {
    Start-Process $ollamaApp
    Write-Host "Started Ollama from $ollamaApp"
} elseif (Get-Command ollama -ErrorAction SilentlyContinue) {
    Start-Process "ollama" -ArgumentList "serve"
    Write-Host "Started ollama serve"
} else {
    Write-Host "Ollama executable not found. Install it from https://ollama.com then re-run this script."
    exit 1
}

Write-Host ""
Write-Host "Quit Ollama from the tray and start it from the Start menu if it was already running,"
Write-Host "so it inherits the new variables. Then:  ollama ps"
Write-Host "PROCESSOR should be GPU (or mixed), not 100% CPU."
