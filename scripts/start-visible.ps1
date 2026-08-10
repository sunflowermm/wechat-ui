# 从 wechat-ui 插件目录启动可见子服窗口（vision 需要桌面可见）
#   powershell -ExecutionPolicy Bypass -File scripts/start-visible.ps1
# 或双击 scripts/start-visible.bat
#
# 布局：apis/wechat-ui/scripts → 上两级为 pyserver

$ErrorActionPreference = "Stop"
$pyserver = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
if (-not (Test-Path (Join-Path $pyserver "main.py"))) {
  Write-Error "pyserver not found: $pyserver"
}

if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
  Write-Host "WARN: port 8000 busy" -ForegroundColor Yellow
}

$cmd = @"
`$Host.UI.RawUI.WindowTitle = 'XRK-AGT pyserver'
Set-Location '$pyserver'
`$env:PYTHONUTF8 = '1'
`$env:PYTHONIOENCODING = 'utf-8'
Write-Host "cwd: $pyserver" -ForegroundColor DarkGray
Write-Host 'start: uv run xrk' -ForegroundColor Cyan
Write-Host 'health: http://127.0.0.1:8000/health' -ForegroundColor DarkGray
uv run xrk
"@

Start-Process powershell -WorkingDirectory $pyserver -ArgumentList @(
  '-NoExit', '-ExecutionPolicy', 'Bypass', '-Command', $cmd
)
Write-Host "Opened XRK-AGT pyserver window" -ForegroundColor Green
