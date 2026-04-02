import pytest
from proxer.proxy.parser import ProxyConfig, parse_proxy


# --- host:port format ---

def test_parse_host_port():
    result = parse_proxy("203.0.113.1:8080")
    assert result == ProxyConfig(host="203.0.113.1", port=8080)


def test_parse_host_port_display():
    proxy = ProxyConfig(host="1.2.3.4", port=1080)
    assert proxy.display() == "1.2.3.4:1080"


# --- http://user:pass@host:port format ---

def test_parse_http_auth():
    result = parse_proxy("http://user-dev1-ipv4-slotip1:user123@localhost:1080")
    assert result == ProxyConfig(
        host="localhost", port=1080, scheme="http",
        username="user-dev1-ipv4-slotip1", password="user123",
    )


def test_parse_http_no_auth():
    result = parse_proxy("http://10.0.0.1:3128")
    assert result == ProxyConfig(host="10.0.0.1", port=3128, scheme="http")


# --- socks5h:// format ---

def test_parse_socks5h_auth():
    result = parse_proxy("socks5h://user-dev1-ipv4-slotip1:user123@localhost:1080")
    assert result == ProxyConfig(
        host="localhost", port=1080, scheme="socks5",
        username="user-dev1-ipv4-slotip1", password="user123",
    )


def test_parse_socks5_auth():
    result = parse_proxy("socks5://admin:secret@10.0.0.1:1080")
    assert result == ProxyConfig(
        host="10.0.0.1", port=1080, scheme="socks5",
        username="admin", password="secret",
    )


def test_parse_socks5_no_auth():
    result = parse_proxy("socks5://10.0.0.1:1080")
    assert result == ProxyConfig(host="10.0.0.1", port=1080, scheme="socks5")


def test_parse_socks5_display():
    proxy = ProxyConfig(host="1.2.3.4", port=1080, scheme="socks5")
    assert proxy.display() == "1.2.3.4:1080 (SOCKS5)"


def test_parse_socks5_auth_display():
    proxy = ProxyConfig(
        host="1.2.3.4", port=1080, scheme="socks5",
        username="user", password="secret",
    )
    assert proxy.display() == "user:***@1.2.3.4:1080 (SOCKS5)"


# --- Auth helpers ---

def test_parse_auth_display_masks_password():
    proxy = ProxyConfig(
        host="1.2.3.4", port=8080,
        username="user", password="secret",
    )
    assert "secret" not in proxy.display()
    assert "***" in proxy.display()
    assert "user:***@1.2.3.4:8080" == proxy.display()


def test_parse_has_auth():
    proxy = ProxyConfig(host="x", port=1, username="u", password="p")
    assert proxy.has_auth is True

    proxy2 = ProxyConfig(host="x", port=1)
    assert proxy2.has_auth is False


# --- Invalid formats ---

def test_parse_invalid_format_raises():
    with pytest.raises(ValueError, match="Invalid proxy format"):
        parse_proxy("not-a-proxy")


def test_parse_invalid_too_many_colons_raises():
    with pytest.raises(ValueError, match="Invalid proxy format"):
        parse_proxy("a:b:c")


def test_parse_invalid_port_raises():
    with pytest.raises(ValueError, match="Invalid port"):
        parse_proxy("203.0.113.1:notaport")


def test_parse_invalid_url_no_host():
    with pytest.raises(ValueError, match="Invalid proxy URL"):
        parse_proxy("http://")


def test_parse_unsupported_scheme():
    with pytest.raises(ValueError, match="Unsupported proxy scheme"):
        parse_proxy("ftp://1.2.3.4:21")
