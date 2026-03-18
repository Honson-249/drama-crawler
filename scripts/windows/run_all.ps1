# 一键：检查环境 → 检查设备 → 启动 Appium → 运行漫剧榜爬虫
# 用法：在项目根目录执行 .\scripts\run_all.ps1  或  .\scripts\run_all.ps1 -Top 50

param([int]$Top = 0)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path $PSScriptRoot -Parent

# 1. 设置 ANDROID_HOME（若未设置），便于 adb / Appium 找到 SDK
$sdkPath = $env:LOCALAPPDATA + '\Android\Sdk'
if (-not $env:ANDROID_HOME -and (Test-Path $sdkPath)) {
    $env:ANDROID_HOME = $sdkPath
    Write-Host ('[环境] 已设置 ANDROID_HOME = ' + $sdkPath) -ForegroundColor Cyan
}
$adbExe = $null
if ($env:ANDROID_HOME) {
    $adbExe = Join-Path $env:ANDROID_HOME 'platform-tools\adb.exe'
}
if (-not $adbExe -or -not (Test-Path $adbExe)) {
    Write-Host '[错误] 未找到 adb。请安装 Android SDK 并设置 ANDROID_HOME，或把 platform-tools 加入 PATH。' -ForegroundColor Red
    exit 1
}

# 2. 检查设备：至少有一台状态为 device
& $adbExe kill-server 2>$null
Start-Sleep -Seconds 1
& $adbExe start-server 2>$null
Start-Sleep -Seconds 2
$devList = & $adbExe devices
$online = $devList | Where-Object { $_ -match '^\S+\s+device\s*$' }
if (-not $online -or $online.Count -eq 0) {
    Write-Host ''
    Write-Host '当前没有可用的设备(模拟器显示为 offline 或未连接)。' -ForegroundColor Yellow
    Write-Host '请先:' -ForegroundColor Yellow
    Write-Host '  1) 启动你用来打开红果短剧的那台模拟器(应用宝/Android Studio等)，并保持红果已打开;'
    Write-Host '  2) 若使用应用宝自带模拟器，确保模拟器已完全进入桌面;'
    Write-Host ('  3) 再在本机执行: ' + $adbExe + ' devices  确认列表中有一行显示为 device(不是 offline)。')
    Write-Host ''
    Write-Host '当前 adb devices 输出:' -ForegroundColor Gray
    $devList | ForEach-Object { Write-Host $_ }
    exit 1
}
Write-Host ('[设备] 已检测到 ' + $online.Count + ' 台在线设备') -ForegroundColor Green

# 3. 启动 Appium（若 4723 未被占用则后台启动）
$appiumPort = 4723
$portOpen = $false
try {
    $tcp = New-Object System.Net.Sockets.TcpClient('127.0.0.1', $appiumPort)
    $portOpen = $true
    $tcp.Close()
} catch {}
if (-not $portOpen) {
    Write-Host ('[Appium] 正在后台启动 Appium Server (端口 ' + $appiumPort + ') ...') -ForegroundColor Cyan
    $appiumJob = Start-Job -ScriptBlock {
        param($ah)
        if ($ah) { $env:ANDROID_HOME = $ah }
        npx appium --port 4723 2>&1
    } -ArgumentList $env:ANDROID_HOME
    Start-Sleep -Seconds 8
    $portOpen = $false
    try {
        $tcp = New-Object System.Net.Sockets.TcpClient('127.0.0.1', $appiumPort)
        $portOpen = $true
        $tcp.Close()
    } catch {}
    if (-not $portOpen) {
        Write-Host '[警告] Appium 可能尚未就绪，请手动在另一终端执行: npx appium' -ForegroundColor Yellow
    } else {
        Write-Host '[Appium] 已就绪' -ForegroundColor Green
    }
} else {
    Write-Host ('[Appium] 端口 ' + $appiumPort + ' 已被占用，将使用已有服务') -ForegroundColor Cyan
}

# 4. 运行爬虫
Push-Location $ProjectRoot
try {
    $topArg = if ($Top -gt 0) { '--top', $Top } else { @() }
    Write-Host '[爬虫] 开始抓取漫剧榜(推荐/热播/新剧)...' -ForegroundColor Cyan
    & python scripts/run_crawler.py @topArg
    $exitCode = $LASTEXITCODE
} finally {
    Pop-Location
}

# 若我们启动了 Appium 的 Job，可在这里 Stop-Job（可选，保留运行也无妨）
# if ($appiumJob) { Stop-Job $appiumJob; Remove-Job $appiumJob }

exit $exitCode
