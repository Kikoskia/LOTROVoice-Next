param([switch]$Cuda, [switch]$Qwen, [string]$PythonExe)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$original = Join-Path ${env:ProgramFiles(x86)} 'LOTROVoice'
if (-not (Test-Path -LiteralPath "$original\Resources\NPCs\npcs.txt")) {
    throw "Original LOTROVoice not found in $original. Edit \$original to its installation folder."
}
# Copy only the existing local detection assets, never old caches or API keys.
Copy-Item -LiteralPath "$original\Resources" -Destination . -Recurse -Force
Copy-Item -LiteralPath "$original\assets" -Destination . -Recurse -Force
Get-ChildItem -LiteralPath $original -File | Where-Object { $_.Name -match '^(quest_.*template|quest_title_.*|tooltip_blocker_marker)\.png$' } | Copy-Item -Destination . -Force
$python = $null
if ($PythonExe) {
    if (-not (Test-Path -LiteralPath $PythonExe -PathType Leaf)) { throw "PythonExe was not found." }
    $python = @($PythonExe)
}
$launcher = Get-Command py -ErrorAction SilentlyContinue
if (-not $python -and $launcher) {
    & py -3.11 -c "import sys; print(sys.version)" 
    if ($LASTEXITCODE -eq 0) { $python = @('py','-3.11') }
}
if (-not $python) {
    $p = Get-Command python -ErrorAction SilentlyContinue
    if ($p -and $p.Source -notlike '*WindowsApps*') {
        & python -c "import sys; assert (3,10) <= sys.version_info[:2] <= (3,12)"
        if ($LASTEXITCODE -eq 0) { $python = @('python') }
    }
}
if (-not $python) {
    throw "Install Python 3.11 from https://www.python.org/downloads/ (enable the Python launcher), then run Setup-Neural.ps1 again."
}
if (-not (Test-Path '.\.venv\Scripts\python.exe')) {
    $cmd = $python[0]
    $args0 = @()
    if ($python.Count -gt 1) { $args0 += $python[1] }
    & $cmd @args0 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "venv setup failed" }
}
$exe = '.\.venv\Scripts\python.exe'
& $exe -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed" }
if ($Cuda) {
    & $exe -m pip install torch --index-url https://download.pytorch.org/whl/cu128
    if ($LASTEXITCODE -ne 0) { throw "CUDA Torch setup failed; rerun without -Cuda for CPU mode." }
}
& $exe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
if ($Qwen) {
    & $exe -m pip install -r requirements-qwen.txt
    if ($LASTEXITCODE -ne 0) { throw "Qwen dependency installation failed; Kokoro can still be used." }
}
& $exe -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw "Casting tests failed." }
& $exe -m compileall -q -x '\.venv' .
if ($LASTEXITCODE -ne 0) { throw "Python syntax check failed." }
Write-Host "Ready. Run Preview-Voices.cmd to download the model and generate samples, then Launch-Neural.cmd. Do not run both voice applications at once."


