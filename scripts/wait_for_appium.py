# 等待 Appium 服务就绪后再执行命令（用于 Docker 中等待 android 容器）
import logging
import os
import sys
import time
import urllib.request
import urllib.error

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)


def main():
    logger = logging.getLogger(__name__)
    url = os.getenv("APPIUM_SERVER_URL", "http://android:4723")
    status_url = f"{url.rstrip('/')}/status"
    max_wait = int(os.getenv("APPIUM_WAIT_SECONDS", "120"))
    interval = 5
    elapsed = 0
    while elapsed < max_wait:
        try:
            req = urllib.request.Request(status_url, method="GET")
            with urllib.request.urlopen(req, timeout=5) as _:
                logger.info("Appium is ready.")
                return 0
        except (urllib.error.URLError, OSError) as e:
            logger.info("Waiting for Appium... %ds (%s)", elapsed, e)
        elapsed += interval
        time.sleep(interval)
    logger.error("Timeout waiting for Appium.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
