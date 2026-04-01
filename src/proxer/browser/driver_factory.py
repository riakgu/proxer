"""Create Chrome driver instances with proxy binding.

For unauthenticated proxies: uses --proxy-server Chrome flag.
For authenticated proxies: generates a temporary Chrome extension
that intercepts proxy auth challenges and auto-fills credentials.
"""

import json
import logging
import os
import platform
import shutil
import tempfile
import zipfile
from typing import Optional

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service

from proxer import config
from proxer.proxy.parser import ProxyConfig

logger = logging.getLogger(__name__)


def _detect_chrome_binary() -> Optional[str]:
    """Auto-detect Chrome/Chromium binary path."""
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


def _build_proxy_auth_extension(username: str, password: str) -> str:
    """Build a temporary Chrome extension that auto-fills proxy auth.

    Returns the path to the .zip extension file.
    """
    manifest = {
        "version": "1.0.0",
        "manifest_version": 2,
        "name": "Proxy Auth",
        "permissions": ["proxy", "tabs", "unlimitedStorage", "storage",
                        "<all_urls>", "webRequest", "webRequestBlocking"],
        "background": {"scripts": ["background.js"]},
    }

    background_js = """
    chrome.webRequest.onAuthRequired.addListener(
        function(details) {
            return {
                authCredentials: {
                    username: %s,
                    password: %s
                }
            };
        },
        {urls: ["<all_urls>"]},
        ["blocking"]
    );
    """ % (json.dumps(username), json.dumps(password))

    ext_dir = tempfile.mkdtemp(prefix="proxer_ext_")
    ext_path = os.path.join(ext_dir, "proxy_auth.zip")

    with zipfile.ZipFile(ext_path, "w") as zf:
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))
        zf.writestr("background.js", background_js)

    return ext_path


def create_driver(proxy_config: ProxyConfig) -> webdriver.Chrome:
    """Create a Chrome instance bound to the given proxy.

    Uses --proxy-server for unauthenticated proxies.
    Uses a dynamic Chrome extension for authenticated proxies.

    Args:
        proxy_config: Parsed proxy configuration.

    Returns:
        A Chrome WebDriver instance.
    """
    options = Options()
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--disable-infobars")
    options.add_argument("--disable-notifications")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)

    # Each instance gets its own user-data-dir to avoid profile lock conflicts
    user_data_dir = tempfile.mkdtemp(prefix="proxer_chrome_")
    options.add_argument(f"--user-data-dir={user_data_dir}")

    # Proxy binding
    scheme = proxy_config.protocol
    if scheme == "http":
        proxy_addr = f"http://{proxy_config.host}:{proxy_config.port}"
    else:
        proxy_addr = f"socks5://{proxy_config.host}:{proxy_config.port}"

    options.add_argument(f"--proxy-server={proxy_addr}")

    ext_path = None
    if proxy_config.username and proxy_config.password:
        ext_path = _build_proxy_auth_extension(
            proxy_config.username, proxy_config.password,
        )
        options.add_extension(ext_path)

    chrome_bin = _detect_chrome_binary()
    if chrome_bin:
        options.binary_location = chrome_bin

    chromedriver_path = os.environ.get("CHROMEDRIVER_PATH") or shutil.which("chromedriver")

    if chromedriver_path:
        service = Service(chromedriver_path)
        driver = webdriver.Chrome(service=service, options=options)
    else:
        driver = webdriver.Chrome(options=options)

    driver.implicitly_wait(config.IMPLICIT_WAIT)
    driver.set_page_load_timeout(config.PAGE_LOAD_TIMEOUT)

    logger.info("Chrome launched with proxy: %s", proxy_config.display())
    return driver
