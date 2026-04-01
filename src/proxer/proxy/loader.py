"""Load proxy strings from a text file."""

import os


def load_proxies(path: str) -> list[str]:
    """Read proxy strings from a file, one per line.

    Skips blank lines and lines starting with #.

    Args:
        path: Path to the proxy list file.

    Returns:
        List of raw proxy strings.

    Raises:
        FileNotFoundError: If the file does not exist.
    """
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Proxy file not found: {path}")

    proxies = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                proxies.append(stripped)
    return proxies
