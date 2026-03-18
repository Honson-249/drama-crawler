# 红果短剧爬虫 - 从项目中的 .xapk/.apk 安装到已连接的设备或模拟器
# 用法：在项目根目录或 scripts 目录执行 .\scripts\install_apk.ps1

$ErrorActionPreference = "Stop"
$projectRoot = (Get-Item $PSScriptRoot).Parent.FullName

# 查找 APK 或 XAPK
$apkFile = Get-ChildItem -Path $projectRoot -Filter "*.apk" -File -ErrorAction SilentlyContinue | Select-Object -First 1
$xapkFile = Get-ChildItem -Path $projectRoot -Filter "*.xapk" -File -ErrorAction SilentlyContinue | Select-Object -First 1

if (-not $apkFile -and -not $xapkFile) {
    Write-Host "在项目根目录未找到 .apk 或 .xapk 文件。" -ForegroundColor Red
    Write-Host "请将红果短剧的 APK 或 XAPK 放到：$projectRoot" -ForegroundColor Yellow
    exit 1
}

# 解析 Android SDK 路径（优先 ANDROID_HOME，否则尝试常见路径）
$sdkRoot = $env:ANDROID_HOME
if (-not $sdkRoot) { $sdkRoot = $env:ANDROID_SDK_ROOT }
if (-not $sdkRoot -or -not (Test-Path $sdkRoot)) {
    $defaultSdk = Join-Path $env:LOCALAPPDATA "Android\Sdk"
    if (Test-Path (Join-Path $defaultSdk "platform-tools\adb.exe")) {
        $sdkRoot = $defaultSdk
    }
}
$adbExe = $null
if ($sdkRoot -and (Test-Path $sdkRoot)) {
    $platformTools = Join-Path $sdkRoot "platform-tools"
    $adbPath = Join-Path $platformTools "adb.exe"
    if (Test-Path $adbPath) { $adbExe = $adbPath }
}
if (-not $adbExe) {
    $cmd = Get-Command adb -ErrorAction SilentlyContinue
    if ($cmd) { $adbExe = $cmd.Source }
}
if (-not $adbExe) { $adbExe = "adb.exe" }

# 检查设备
if (-not $adbExe -or $adbExe -eq "adb.exe") {
    $fromPath = Get-Command adb -ErrorAction SilentlyContinue
    if ($fromPath) { $adbExe = $fromPath.Source }
}
if (-not $adbExe) {
    Write-Host "adb not found. Set ANDROID_HOME or add platform-tools to PATH." -ForegroundColor Red
    exit 1
}
$devices = & $adbExe devices 2>$null
$connected = $devices | Where-Object { $_ -match "^\S+\s+device\s*$" }
if (-not $connected) {
    Write-Host "未检测到已连接的设备或模拟器。请先启动模拟器（.\scripts\setup_emulator.ps1）或连接真机并开启 USB 调试。" -ForegroundColor Red
    & $adbExe devices
    exit 1
}

if ($apkFile) {
    Write-Host ('Installing APK: ' + $apkFile.Name) -ForegroundColor Cyan
    & $adbExe install -r $apkFile.FullName
    if ($LASTEXITCODE -eq 0) {
        Write-Host "OK: APK installed." -ForegroundColor Green
    } else {
        Write-Host "Failed, exit code: $LASTEXITCODE" -ForegroundColor Red
        exit 1
    }
    exit 0
}

# 处理 XAPK：解压后安装所有 .apk（adb install-multiple）
$xapk = $xapkFile
$extractDir = Join-Path $env:TEMP "hongguo_xapk_extract"
if (Test-Path $extractDir) {
    Remove-Item -Path $extractDir -Recurse -Force
}
New-Item -ItemType Directory -Path $extractDir -Force | Out-Null

Write-Host ('Extracting XAPK: ' + $xapk.Name) -ForegroundColor Cyan
try {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::ExtractToDirectory($xapk.FullName, $extractDir)
} catch {
    Write-Host "Extract failed: $_" -ForegroundColor Red
    exit 1
}

$apkList = Get-ChildItem -Path $extractDir -Filter "*.apk" -Recurse -File
if (-not $apkList -or $apkList.Count -eq 0) {
    Write-Host "No .apk found in XAPK." -ForegroundColor Red
    Remove-Item -Path $extractDir -Recurse -Force -ErrorAction SilentlyContinue
    exit 1
}

$apkPaths = $apkList | ForEach-Object { $_.FullName }
# 再次解析 adb 路径（避免后续作用域中丢失）
$adbPath = $adbExe
if (-not $adbPath -or $adbPath -eq "adb.exe") {
    $sdk = $env:ANDROID_HOME; if (-not $sdk) { $sdk = $env:ANDROID_SDK_ROOT }
    if (-not $sdk) { $sdk = Join-Path $env:LOCALAPPDATA "Android\Sdk" }
    $pt = Join-Path $sdk "platform-tools\adb.exe"
    if (Test-Path $pt) { $adbPath = $pt }
}
if (-not $adbPath) { $adbPath = (Get-Command adb -ErrorAction SilentlyContinue).Source }
if (-not $adbPath) { Write-Host "adb not found." -ForegroundColor Red; exit 1 }
if ($apkPaths.Count -eq 1) {
    Write-Host ('Installing: ' + $apkList[0].Name) -ForegroundColor Cyan
    $p = Start-Process -FilePath $adbPath -ArgumentList 'install', '-r', $apkPaths[0] -Wait -PassThru -NoNewWindow
    $LASTEXITCODE = $p.ExitCode
} else {
    Write-Host ("Installing Split APK (" + $apkPaths.Count + " files)...") -ForegroundColor Cyan
    $installArgs = @('install-multiple', '-r') + @($apkPaths)
    $p = Start-Process -FilePath $adbPath -ArgumentList $installArgs -Wait -PassThru -NoNewWindow
    $LASTEXITCODE = $p.ExitCode
}

Remove-Item -Path $extractDir -Recurse -Force -ErrorAction SilentlyContinue

if ($LASTEXITCODE -eq 0) {
    Write-Host "Install done." -ForegroundColor Green
} else {
    Write-Host "Install failed, exit code: $LASTEXITCODE" -ForegroundColor Red
    exit 1
}
