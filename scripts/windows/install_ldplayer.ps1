# LDPlayer install helper: open official download page
$officialUrl = 'https://www.ldmoniq.com/'
$paths = @(
    "$env:ProgramFiles\LDPlayer\LDPlayer9",
    "${env:ProgramFiles(x86)}\LDPlayer\LDPlayer9"
)
foreach ($p in $paths) {
    if (Test-Path $p) {
        Write-Host "LDPlayer may already be installed at: $p"
        break
    }
}
Write-Host "Opening LDPlayer official download page..."
Start-Process $officialUrl
Write-Host "In the opened page, click Download, then run the .exe to install."
Write-Host "After install: start LDPlayer, install Hongguo APK, then run: python scripts/run_all.py"
