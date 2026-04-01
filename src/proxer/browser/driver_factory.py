"""Create selenium-wire Chrome driver instances with proxy binding."""

import logging
import os
import platform
from typing import Optional

from seleniumwire import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service

from proxer import config
from proxer.proxy.parser import ProxyConfig

logger = logging.getLogger(__name__)


def _detect_chrome_binary() -> Optional[str]:
    """Auto-detect Chrome/Chromium binary path."""
    import shutil

    chrome_bin = (
        os.environ.get("CHROME_BIN")
        or shutil.which("chromium")
        or shutil.which("chromium-browser")
        or shutil.which("google-chrome")
        or shutil.which("chrome")
        or shutil.which("chrome.exe")
    )
    if chrome_bin:
        return chrome_bin

    if platform.system() == "Windows":
        candidates = [
            os.path.join(os.environ.get("PROGRAMFILES", ""), "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(os.environ.get("PROGRAMFILES(X86)", ""), "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Google", "Chrome", "Application", "chrome.exe"),
        ]
        for candidate in candidates:
            if candidate and os.path.exists(candidate):
                return candidate
    return None


def create_driver(proxy_config: ProxyConfig) -> webdriver.Chrome:
    """Create a Chrome instance bound to the given proxy via selenium-wire.

    Args:
        proxy_config: Parsed proxy configuration.

    Returns:
        A selenium-wire Chrome WebDriver instance.
    """
    proxy_url = proxy_config.as_selenium_wire_url()

    sw_options = {
        "proxy": {
            "http": proxy_url,
            "https": proxy_url,
        }
    }

    options = Options()
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--disable-extensions")
    options.add_argument("--disable-infobars")
    options.add_argument("--disable-notifications")
    options.add_argument("--ignore-certificate-errors")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)

    chrome_bin = _detect_chrome_binary()
    if chrome_bin:
        options.binary_location = chrome_bin

    chromedriver_path = os.environ.get("CHROMEDRIVER_PATH")
    if not chromedriver_path:
        import shutil
        chromedriver_path = shutil.which("chromedriver")

    if chromedriver_path:
        service = Service(chromedriver_path)
        driver = webdriver.Chrome(
            service=service, options=options, seleniumwire_options=sw_options,
        )
    else:
        driver = webdriver.Chrome(
            options=options, seleniumwire_options=sw_options,
        )

    driver.implicitly_wait(config.IMPLICIT_WAIT)
    driver.set_page_load_timeout(config.PAGE_LOAD_TIMEOUT)

    logger.info("Chrome launched with proxy: %s", proxy_config.display())
    return driver
