"""交互操作：滚动、点击、重试等底层操作"""
import logging
import time
from selenium.common.exceptions import InvalidSessionIdException, WebDriverException
from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from config.settings import SCROLL_WAIT, DEVICE_ID
from src.driver import restart_uiautomator2

logger = logging.getLogger(__name__)


def _retry_on_timeout(func, max_retries=2, device_id=None):
    """在超时异常时重启 UiAutomator2 并重试"""
    for attempt in range(max_retries):
        try:
            return func()
        except WebDriverException as e:
            if "timeout" in str(e).lower() or "cannot proxy" in str(e).lower():
                if attempt == max_retries - 1:
                    raise
                logger.warning("检测到超时异常，重启 UiAutomator2 后重试...%s", e)
                if device_id:
                    restart_uiautomator2(device_id)
                time.sleep(3)
            else:
                raise
        except Exception:
            raise


def _click_by_text(driver, text: str, timeout: int = 15, exact: bool = False) -> bool:
    """按文本点击。exact=True 时优先精确匹配，避免误点包含该文字的标题（如《红果漫剧榜》）。"""
    xpath_exact = f"//*[@text='{text}' or @content-desc='{text}']"
    xpath_contains = f"//*[contains(@text,'{text}') or contains(@content-desc,'{text}')]"
    for xpath in ([xpath_exact, xpath_contains] if exact else [xpath_contains]):
        try:
            el = WebDriverWait(driver, timeout).until(
                EC.element_to_be_clickable((AppiumBy.XPATH, xpath))
            )
            el.click()
            return True
        except Exception as e:
            logger.debug("按文本点击 '%s' (xpath=%s) 失败：%s", text, "exact" if "text='" in xpath else "contains", e)
    logger.warning("按文本点击 '%s' 失败", text)
    return False


def _scroll_down(driver, device_id: str = None):
    """向下滑动屏幕

    滚动幅度设计为约 65% 屏幕高度，减少每次滚动后的重复条目数。
    以 1920px 屏幕为例：
      - start_y = 1920 * 0.8 = 1536px (从屏幕 80% 高度处起滑)
      - end_y = 1920 * 0.15 = 288px (滑到屏幕 15% 高度处)
      - 滚动幅度 = 1536 - 288 = 1248px ≈ 65% 屏幕高度
    """
    try:
        size = driver.get_window_size()
    except InvalidSessionIdException:
        raise  # 直接上抛，让调用方识别 session 断开
    except Exception as e:
        error_msg = str(e)
        logger.warning("get_window_size 失败：%s", e)
        # 如果是 UiAutomator2 崩溃，尝试重启
        if "cannot be proxied" in error_msg or "instrumentation process" in error_msg:
            logger.warning("UiAutomator2 可能已崩溃，尝试重启...")
            if device_id:
                restart_uiautomator2(device_id)
                time.sleep(3)
            # 尝试重新获取窗口大小
            try:
                size = driver.get_window_size()
            except Exception:
                return
        else:
            return
    w = size["width"]
    h = size["height"]
    x = w // 2
    start_y = int(h * 0.8)    # 从屏幕 80% 高度处起滑（原 0.75）
    end_y = int(h * 0.15)     # 滑到屏幕 15% 高度处（原 0.2）
    try:
        driver.execute_script(
            "mobile: scrollGesture",
            {
                "left": x - 50,
                "top": end_y,
                "width": 100,
                "height": start_y - end_y,  # 约 65% 屏幕高度
                "direction": "down",
                "percent": 1.0,
            },
        )
    except Exception as e:
        logger.debug("scrollGesture 失败，尝试 swipe: %s", e)
        try:
            driver.swipe(x, start_y, x, end_y, 400)
        except Exception:
            pass
    time.sleep(SCROLL_WAIT)
