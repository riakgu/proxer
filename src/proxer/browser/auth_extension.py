"""Generate a temporary Chrome extension for proxy authentication.

Chrome's --proxy-server flag handles routing but doesn't support
inline credentials. This extension ONLY handles the 407 auth
challenge — proxy routing is done via --proxy-server flag.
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
        "webRequest",
        "webRequestBlocking",
        "<all_urls>",
    ],
    "background": {"scripts": ["background.js"]},
}

_BACKGROUND_JS_TEMPLATE = """\
chrome.webRequest.onAuthRequired.addListener(
  function(details) {{
    return {{
      authCredentials: {{
        username: {username!r},
        password: {password!r}
      }}
    }};
  }},
  {{ urls: ["<all_urls>"] }},
  ["blocking"]
);
"""


def create_auth_extension_zip(username: str, password: str) -> str:
    """Create a zipped Chrome extension for proxy auth.

    Only handles 407 auth challenges. Proxy routing must be done
    separately via --proxy-server Chrome flag.

    Args:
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
        username=username, password=password,
    )

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", manifest_json)
        zf.writestr("background.js", background_js)

    return zip_path
