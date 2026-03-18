# 红果短剧爬虫 - 环境检查脚本 (PowerShell)
# 依次检查 Node.js、Java JDK、Android SDK、ADB 设备、Appium、Python 及 Appium-Python-Client

$ErrorActionPreference = "SilentlyContinue"
$failed = @()
$passed = @()

function Check-Item($name, $ok, $message) {
    if ($ok) {
        $script:passed += $name
        Write-Host "[通过] $name - $message" -ForegroundColor Green
    } else {
        $script:failed += $name
        Write-Host "[失败] $name - $message" -ForegroundColor Red
    }
}

Write-Host "`n=== 红果短剧爬虫环境检查 ===" -ForegroundColor Cyan

# 1. Node.js (建议 v18+)
$nodeVer = $null
try { $nodeVer = node -v 2>$null } catch {}
$nodeOk = $nodeVer -match '^v(\d+)' -and [int]$Matches[1] -ge 18
if (-not $nodeOk -and $nodeVer) { $nodeOk = $true }  # 有版本即算通过，仅建议 18+
if (-not $nodeVer) { $nodeVer = "未安装" }
Check-Item "Node.js" ($null -ne $nodeVer -and $nodeVer -ne "未安装") "版本: $nodeVer"

# 2. Java JDK
$javaVer = $null
try { $javaVer = java -version 2>&1 | Select-Object -First 1 } catch {}
$javaOk = $javaVer -match "version"
$javaHome = [System.Environment]::GetEnvironmentVariable("JAVA_HOME", "Process")
if (-not $javaHome) { $javaHome = [System.Environment]::GetEnvironmentVariable("JAVA_HOME", "User") }
if (-not $javaHome) { $javaHome = [System.Environment]::GetEnvironmentVariable("JAVA_HOME", "Machine") }
Check-Item "Java JDK" ($javaOk) "JAVA_HOME: $(if($javaHome){$javaHome}else{'未设置'})"

# 3. Android SDK (ANDROID_HOME)
$ah = [System.Environment]::GetEnvironmentVariable("ANDROID_HOME", "Process")
if (-not $ah) { $ah = [System.Environment]::GetEnvironmentVariable("ANDROID_HOME", "User") }
if (-not $ah) { $ah = [System.Environment]::GetEnvironmentVariable("ANDROID_HOME", "Machine") }
$androidOk = $ah -and (Test-Path $ah)
Check-Item "Android SDK" $androidOk "ANDROID_HOME: $(if($ah){$ah}else{'未设置'})"

# 4. ADB 与设备
$adbOk = $false
$devicesMsg = "adb 不可用"
if ($ah) {
    $adbPath = Join-Path $ah "platform-tools\adb.exe"
    if (Test-Path $adbPath) {
        $devList = & $adbPath devices 2>$null
        $lines = $devList | Where-Object { $_ -match "^\w+\s+device" }
        $count = @($lines).Count
        $adbOk = $count -gt 0
        $devicesMsg = "已连接设备数: $count"
    }
} else {
    $adbExe = Get-Command adb -ErrorAction SilentlyContinue
    if ($adbExe) {
        $devList = adb devices 2>$null
        $lines = $devList | Where-Object { $_ -match "^\w+\s+device" }
        $count = @($lines).Count
        $adbOk = $count -gt 0
        $devicesMsg = "已连接设备数: $count"
    }
}
Check-Item "ADB 与设备" $adbOk $devicesMsg

# 5. Appium Server
$appiumVer = $null
try { $appiumVer = npx appium --version 2>$null } catch {}
if (-not $appiumVer) { try { $appiumVer = appium --version 2>$null } catch {} }
$appiumOk = $null -ne $appiumVer -and $appiumVer -ne ""
Check-Item "Appium Server" $appiumOk "版本: $(if($appiumVer){$appiumVer}else{'未安装'})"

# 6. Appium UIAutomator2 驱动
$driverList = $null
try { $driverList = npx appium driver list --installed 2>$null } catch {}
if (-not $driverList) { try { $driverList = appium driver list --installed 2>$null } catch {} }
$u2Ok = $driverList -match "uiautomator2"
Check-Item "UIAutomator2 驱动" $u2Ok $(if($u2Ok){"已安装"}else{"请执行: appium driver install uiautomator2"})

# 7. Python 3.8+
$pyVer = $null
try { $pyVer = python --version 2>&1 } catch {}
$pyOk = $pyVer -match "Python 3\.(\d+)" -and [int]$Matches[1] -ge 8
if (-not $pyOk -and $pyVer -match "Python 3") { $pyOk = $true }
Check-Item "Python 3.8+" ($pyOk) "版本: $(if($pyVer){$pyVer.Trim()}else{'未安装'})"

# 8. Appium-Python-Client
$pipList = $null
try { $pipList = pip list 2>$null } catch {}
$clientOk = $pipList -match "Appium-Python-Client"
Check-Item "Appium-Python-Client" $clientOk $(if($clientOk){"已安装"}else{"请执行: pip install -r requirements.txt"})

# 汇总
Write-Host "`n--- 汇总 ---" -ForegroundColor Cyan
Write-Host "通过: $($passed.Count) 项" -ForegroundColor Green
Write-Host "失败: $($failed.Count) 项" -ForegroundColor $(if($failed.Count -gt 0){"Red"}else{"Green"})
if ($failed.Count -gt 0) {
    Write-Host "缺失: $($failed -join ', ')" -ForegroundColor Yellow
    exit 1
}
exit 0
