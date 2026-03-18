# Open NoxPlayer (Night God) emulator official download page - adb usually works on 62001
$url = 'https://www.yeshen.com/'
Write-Host "Opening NoxPlayer download page..."
Start-Process $url
Write-Host "After install: start Nox, install Hongguo APK, then run: python scripts/run_all.py"
Write-Host "Script will auto-connect to 127.0.0.1:62001"
