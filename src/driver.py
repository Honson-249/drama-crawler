# Appium WebDriver 创建与销毁
import subprocess
from appium import webdriver
from appium.options.android import UiAutomator2Options

from config.settings import (
    APPIUM_SERVER_URL,
    APP_ACTIVITY,
    APP_PACKAGE,
    DEVICE_ID,
    IMPLICIT_WAIT,
)


def restart_uiautomator2(device_id: str):
    """重启 UiAutomator2 server（解决超时问题）"""
    adb = "D:/leidian/LDPlayer9/adb.exe"
    try:
        # 强制停止 UiAutomator2 server
        subprocess.run([adb, "-s", device_id, "shell", "am", "force-stop", "io.appium.uiautomator2.server"], timeout=10)
        subprocess.run([adb, "-s", device_id, "shell", "am", "force-stop", "io.appium.uiautomator2.server.test"], timeout=10)
    except Exception:
        pass


def create_driver(restart_uiautomator: bool = False):
    if restart_uiautomator and DEVICE_ID:
        restart_uiautomator2(DEVICE_ID)
    options = UiAutomator2Options()
    options.platform_name = "Android"
    options.automation_name = "UiAutomator2"
    # 仅当配置了 APP_ACTIVITY 时才传 app，否则只连设备，由爬虫里 activate_app 拉起红果短剧
    if APP_PACKAGE and APP_ACTIVITY:
        options.app_package = APP_PACKAGE
        options.app_activity = APP_ACTIVITY
        options.no_reset = True
    # 不传 app 时 Appium 只连接设备，不启动任何应用
    if DEVICE_ID:
        options.udid = DEVICE_ID
    options.new_command_timeout = 300
    options.implicit_wait_timeout = IMPLICIT_WAIT
    # 雷电等模拟器上 UiAutomator2 启动较慢，适当加大超时
    options.set_capability("uiautomator2ServerLaunchTimeout", 60000)
    # APP 启动等待时间（红果短剧启动页加载可能需要较长时间）
    options.set_capability("appWaitDuration", 60000)
    # 等待的 Activity 包名（与 app_package 保持一致即可）
    options.set_capability("appWaitPackage", APP_PACKAGE)
    options.set_capability("appWaitActivity", "*")  # 通配符，允许任何 Activity 启动完成
    # 启用 UiAutomator2 的自动恢复功能
    options.set_capability("autoGrantPermissions", True)
    options.set_capability("ignoreUnimportantViews", True)
    # 禁用动画加速响应
    options.set_capability("disableWindowAnimation", True)

    driver = webdriver.Remote(APPIUM_SERVER_URL, options=options)
    return driver


def quit_driver(driver):
    if driver:
        try:
            driver.quit()
        except Exception:
            pass
