# 红果短剧爬虫 - 创建并启动 Android 模拟器
# 要求：本机已安装 Android SDK（Android Studio 或 仅命令行工具），且 ANDROID_HOME 或 ANDROID_SDK_ROOT 已设置

$ErrorActionPreference = "Stop"

$sdkRoot = $env:ANDROID_HOME
if (-not $sdkRoot) { $sdkRoot = $env:ANDROID_SDK_ROOT }
if (-not $sdkRoot -or -not (Test-Path $sdkRoot)) {
    Write-Host "未检测到 Android SDK（ANDROID_HOME / ANDROID_SDK_ROOT 未设置或路径不存在）" -ForegroundColor Red
    Write-Host ""
    Write-Host "请先安装以下任一方式之一：" -ForegroundColor Yellow
    Write-Host "  1. Android Studio（推荐）：https://developer.android.com/studio" -ForegroundColor White
    Write-Host "     安装后打开 Device Manager 创建虚拟设备，并设置 ANDROID_HOME 为 SDK 路径（如 C:\Users\你的用户名\AppData\Local\Android\Sdk）"
    Write-Host "  2. 仅命令行工具：从 https://developer.android.com/studio#command-line-tools-only 下载 Windows 版" -ForegroundColor White
    Write-Host "     解压后把 cmdline-tools 改名为 latest 并放入 android\cmdline-tools\latest，设置 ANDROID_SDK_ROOT 为 android 目录，然后运行："
    Write-Host "     .\sdkmanager.bat platform-tools emulator \"platforms;android-34\" \"system-images;android-34;google_apis;x86_64\""
    Write-Host "     .\avdmanager create avd --name Android34 --package \"system-images;android-34;google_apis;x86_64\" -d pixel_6"
    exit 1
}

$projectRoot = (Get-Item $PSScriptRoot).Parent.FullName
$binPath = Join-Path $sdkRoot "emulator"
$platformTools = Join-Path $sdkRoot "platform-tools"
$avdName = "Hongguo_AVD"
$systemImage = 'system-images;android-34;google_apis;x86_64'

# 检查 emulator 和 adb
$emulatorExe = Join-Path $binPath "emulator.exe"
$adbExe = Join-Path $platformTools "adb.exe"
if (-not (Test-Path $emulatorExe)) {
    Write-Host "未找到 emulator：$emulatorExe" -ForegroundColor Red
    Write-Host "请用 SDK Manager 安装 Emulator 和至少一个 system-image（如 android-34 google_apis x86_64）" -ForegroundColor Yellow
    exit 1
}
if (-not (Test-Path $adbExe)) {
    Write-Host "未找到 adb：$adbExe，请安装 platform-tools" -ForegroundColor Red
    exit 1
}

# 列出已安装的 system-images，优先选用已有的
$avdmanagerPath = $null
foreach ($d in @("cmdline-tools\latest\bin", "cmdline-tools\bin")) {
    $candidate = Join-Path $sdkRoot $d
    if (Test-Path (Join-Path $candidate "avdmanager.bat")) { $avdmanagerPath = $candidate; break }
}
$installedImages = @()
if ($avdmanagerPath) {
    $list = & (Join-Path $avdmanagerPath "sdkmanager.bat") --list_installed 2>$null
    $installedImages = $list | Where-Object { $_ -match "system-images" }
}
if ($installedImages.Count -eq 0) {
    Write-Host "未检测到已安装的 system-image。" -ForegroundColor Yellow
    Write-Host "请先在 Android Studio 的 SDK Manager 中安装：" -ForegroundColor White
    Write-Host "  - Android 13/14 (API 33/34) 的 Google APIs x86_64 镜像" -ForegroundColor White
    Write-Host "或在命令行（在 SDK 的 cmdline-tools\latest\bin 下）执行：" -ForegroundColor White
    Write-Host "  .\sdkmanager.bat \"system-images;android-34;google_apis;x86_64\"" -ForegroundColor Cyan
    Write-Host "  .\avdmanager.bat create avd --name $avdName --package \"system-images;android-34;google_apis;x86_64\" -d pixel_6" -ForegroundColor Cyan
    exit 1
}

# 选用第一个可用的 system-image
$chosenImage = $systemImage
foreach ($line in $installedImages) {
    $pkg = ($line -split "\|")[0].Trim()
    if ($pkg -match "system-images") {
        $chosenImage = $pkg
        break
    }
}

# 检查是否已有同名 AVD，或任意已存在的 AVD
$avdDir = Join-Path $env:USERPROFILE ".android\avd"
$avdIni = Join-Path $avdDir "$avdName.ini"
$avdExists = Test-Path $avdIni
$avdToStart = $avdName

if (-not $avdExists -and $avdmanagerPath) {
    Write-Host "正在创建 AVD：$avdName，镜像：$chosenImage ..." -ForegroundColor Cyan
    & (Join-Path $avdmanagerPath "avdmanager.bat") create avd --name $avdName --package $chosenImage -d pixel_6 --force
    if ($LASTEXITCODE -ne 0) {
        Write-Host "创建 AVD 失败。" -ForegroundColor Red
        $avdExists = $false
    } else {
        Write-Host "AVD 创建成功。" -ForegroundColor Green
        $avdExists = $true
    }
}
if (-not $avdExists) {
    $listAvds = & $emulatorExe -list-avds 2>$null
    if ($listAvds -and $listAvds.Count -gt 0) {
        $avdToStart = $listAvds[0]
        Write-Host "将使用已有 AVD：$avdToStart" -ForegroundColor Green
    } else {
        Write-Host "未找到可用的 AVD。" -ForegroundColor Red
        Write-Host "请在 Android Studio 中打开 Device Manager，新建虚拟设备（推荐 Pixel 6，API 34），创建后重新运行本脚本。" -ForegroundColor Yellow
        exit 1
    }
} else {
    Write-Host "已存在 AVD：$avdName" -ForegroundColor Green
}

# 启动模拟器（后台）
Write-Host "正在启动模拟器（约需 1～2 分钟）..." -ForegroundColor Cyan
$emuProc = Start-Process -FilePath $emulatorExe -ArgumentList "-avd", $avdToStart -PassThru -WindowStyle Normal
Write-Host "模拟器进程已启动（PID: $($emuProc.Id)）。等待设备就绪..." -ForegroundColor Gray

# 等待 adb 识别到 device
$maxWait = 120
$elapsed = 0
while ($elapsed -lt $maxWait) {
    Start-Sleep -Seconds 5
    $elapsed += 5
    $devices = & $adbExe devices 2>$null
    $ready = $devices | Where-Object { $_ -match "emulator-\d+\s+device" }
    if ($ready) {
        Write-Host "模拟器已就绪。" -ForegroundColor Green
        Write-Host "设备列表：" -ForegroundColor Gray
        & $adbExe devices
        Write-Host ""
        Write-Host "接下来可运行： .\scripts\install_apk.ps1  安装红果短剧 APK" -ForegroundColor Cyan
        exit 0
    }
    Write-Host "  等待中... ${elapsed}s" -ForegroundColor Gray
}
Write-Host "Timeout: no device found. Check if emulator window started." -ForegroundColor Yellow
exit 0
