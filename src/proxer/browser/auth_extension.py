"""Generate a temporary Chrome extension for proxy authentication.

Chrome's --proxy-server flag does not support inline credentials, and
onAuthRequired doesn't reliably fire when the proxy is set externally.

This module creates a Manifest V2 extension that configures the proxy
via chrome.proxy.settings API AND registers the onAuthRequired listener,
keeping both in the same extension context for reliable auth.
"""

import json
import os
import tempfile
import zipfile


_MANIFEST = {
    "version": "1.0.0",
    "manifest_version": 2,
    "name": "Proxer Auth Helper",
    "permissions": [
        "proxy",
        "tabs",
        "unlimitedStorage",
        "storage",
        "<all_urls>",
        "webRequest",
        "webRequestBlocking",
    ],
    "background": {"scripts": ["background.js"]},
}

_BACKGROUND_JS_TEMPLATE = """\
var config = {{
    mode: "fixed_servers",
    rules: {{
        singleProxy: {{
            scheme: {scheme!r},
            host: {host!r},
            port: {port}
        }},
        bypassList: ["localhost"]
    }}
}};

chrome.proxy.settings.set({{value: config, scope: "regular"}}, function() {{}});

function callbackFn(details) {{
    return {{
        authCredentials: {{
            username: {username!r},
            password: {password!r}
        }}
    }};
}}

chrome.webRequest.onAuthRequired.addListener(
    callbackFn,
    {{urls: ["<all_urls>"]}},
    ["blocking"]
);
"""


def create_auth_extension_zip(
    host: str, port: int, username: str, password: str,
    scheme: str = "http",
) -> str:
    """Create a zipped Chrome extension for proxy auth.

    The extension configures the proxy AND handles auth challenges,
    so the caller should NOT also set --proxy-server.

    Args:
        host: Proxy host.
        port: Proxy port.
        username: Proxy username.
        password: Proxy password.

    Returns:
        Path to the .zip file (loadable via ChromeOptions.add_extension).
    """
    zip_path = os.path.join(
        tempfile.mkdtemp(prefix="proxer_auth_ext_"), "proxy_auth.zip"
    )

    manifest_json = json.dumps(_MANIFEST, indent=2)
    background_js = _BACKGROUND_JS_TEMPLATE.format(
        host=host, port=port, username=username, password=password,
        scheme=scheme,
    )

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", manifest_json)
        zf.writestr("background.js", background_js)

    return zip_path
