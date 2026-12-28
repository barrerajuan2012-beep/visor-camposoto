$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "No existe el entorno Python del proyecto: $python"
}

& $python (Join-Path $PSScriptRoot "capture.py")
$captureExitCode = $LASTEXITCODE

git add -- captures
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

git diff --cached --quiet -- captures
$changes = $LASTEXITCODE
if ($changes -eq 1) {
    $timestamp = Get-Date -Format "yyyy-MM-dd HH:mm"
    git -c user.name="barrerajuan2012-beep" `
        -c user.email="barrerajuan2012-beep@users.noreply.github.com" `
        commit -m "Update Camposoto captures $timestamp" `
        -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }

    git push origin main
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
} elseif ($changes -ne 0) {
    exit $changes
}

exit $captureExitCode
