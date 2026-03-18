# -*- coding: utf-8 -*-
"""一键：检查 adb 设备 -> 可选启动 Appium -> 运行漫剧榜爬虫。"""
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="[%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
os.chdir(PROJECT_ROOT)
sys.path.insert(0, str(PROJECT_ROOT))


def find_adb():
    ah = os.environ.get("ANDROID_HOME") or os.path.join(
        os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk"
    )
    # 优先 platform-tools，再试 ANDROID_HOME 根目录（雷电等模拟器把 adb 放根目录）
    for rel in ["platform-tools/adb.exe", "adb.exe"]:
        adb = Path(ah) / rel.replace("/", os.sep)
        if adb.exists():
            return str(adb)
    # PATH
    for p in os.environ.get("PATH", "").split(os.pathsep):
        exe = Path(p) / "adb.exe"
        if exe.exists():
            return str(exe)
    return None


def adb_devices(adb_exe):
    try:
        out = subprocess.check_output(
            [adb_exe, "devices"], text=True, timeout=15, encoding="utf-8", errors="replace"
        )
    except Exception as e:
        logger.error("执行 adb devices 失败：%s", e)
        return []
    online = []
    for line in out.splitlines():
        line = line.strip()
        if line and not line.startswith("List") and "\tdevice" in line:
            online.append(line.split()[0])
    return online


def is_port_open(host="127.0.0.1", port=4723):
    try:
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(1)
            s.connect((host, port))
        return True
    except Exception:
        return False


def main():
    top_n = 0
    skip_device_check = "--skip-device-check" in sys.argv or "--force" in sys.argv
    for i, arg in enumerate(sys.argv[1:]):
        if arg == "--top" and i + 2 < len(sys.argv):
            try:
                top_n = int(sys.argv[i + 2])
            except ValueError:
                pass
            break
        if arg.startswith("--top="):
            try:
                top_n = int(arg.split("=", 1)[1])
            except ValueError:
                pass
            break

    # 1. adb
    adb_exe = find_adb()
    if not adb_exe:
        logger.error("未找到 adb。请安装 Android SDK 并设置 ANDROID_HOME，或把 platform-tools 加入 PATH。")
        return 1
    if not os.environ.get("ANDROID_HOME"):
        ah = str(Path(adb_exe).parent.parent)
        os.environ["ANDROID_HOME"] = ah
        logger.info("已设置 ANDROID_HOME = %s", ah)

    # 2. 设备
    try:
        subprocess.run([adb_exe, "kill-server"], capture_output=True, timeout=5)
        time.sleep(1)
    except Exception:
        pass
    try:
        subprocess.run([adb_exe, "start-server"], capture_output=True, timeout=10)
        time.sleep(2)
    except Exception as e:
        logger.warning("adb start-server: %s", e)
    online = adb_devices(adb_exe)
    # 若无在线设备，自动尝试连接常见模拟器端口（夜神 62001/62025、雷电等 5555）
    if not online:
        for port in [62001, 62025, 5555, 5554]:
            try:
                subprocess.run(
                    [adb_exe, "connect", "127.0.0.1:%s" % port],
                    capture_output=True,
                    timeout=10,
                )
                time.sleep(3)
            except Exception:
                pass
        online = adb_devices(adb_exe)
    if not online:
        if skip_device_check:
            logger.info("未检测到 device 状态设备，使用 --skip-device-check 继续尝试连接 Appium 与爬虫。")
        else:
            logger.error("")
            logger.error("当前没有可用的设备(模拟器显示为 offline 或未连接)。")
            logger.error("请先:")
            logger.error("  1) 启动你用来打开红果短剧的那台模拟器，并保持完全进入桌面;")
            logger.error("  2) 若使用夜神：在模拟器内 设置→关于 连续点版本号开开发者选项，再 设置→开发者选项 打开 USB 调试；或在 设置→其他 中打开 ADB 调试;")
            logger.error("  3) 再执行: adb devices  确认列表中有一行显示为 device(不是 offline)。")
            logger.error("  或使用: python scripts/run_all.py --skip-device-check  强制尝试。")
            logger.error("")
            subprocess.run([adb_exe, "devices"])
            return 1
    else:
        logger.info("已检测到 %d 台在线设备", len(online))

    # 3. Appium
    if not is_port_open(port=4723):
        logger.info("正在后台启动 Appium Server (端口 4723) ...")
        env = {**os.environ}
        use_shell = sys.platform == "win32"
        proc = subprocess.Popen(
            "npx appium --port 4723" if use_shell else ["npx", "appium", "--port", "4723"],
            cwd=PROJECT_ROOT,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=env,
            shell=use_shell,
        )
        for _ in range(20):
            time.sleep(1)
            if is_port_open(port=4723):
                logger.info("已就绪")
                break
        else:
            logger.warning("Appium 可能尚未就绪，请手动在另一终端执行: npx appium")
    else:
        logger.info("端口 4723 已被占用，将使用已有服务")

    # 4. 爬虫
    logger.info("开始抓取排行榜...")
    cmd = [sys.executable, "scripts/run_crawler.py"]
    if top_n > 0:
        cmd.extend(["--top", str(top_n)])
    return subprocess.call(cmd, cwd=PROJECT_ROOT)


if __name__ == "__main__":
    sys.exit(main())
