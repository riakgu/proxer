import pytest
from proxer.proxy.parser import ProxyConfig, parse_proxy


def test_parse_http_unauthenticated():
    result = parse_proxy("203.0.113.1:8080")
    assert result == ProxyConfig(protocol="http", host="203.0.113.1", port=8080)


def test_parse_http_authenticated():
    result = parse_proxy("myuser:mypass:203.0.113.1:8080")
    assert result == ProxyConfig(
        protocol="http", host="203.0.113.1", port=8080,
        username="myuser", password="mypass",
    )


def test_parse_socks5_unauthenticated():
    result = parse_proxy("socks5://198.51.100.5:1080")
    assert result == ProxyConfig(protocol="socks5", host="198.51.100.5", port=1080)


def test_parse_socks5_authenticated():
    result = parse_proxy("socks5://admin:secret:198.51.100.5:1080")
    assert result == ProxyConfig(
        protocol="socks5", host="198.51.100.5", port=1080,
        username="admin", password="secret",
    )


def test_parse_invalid_format_raises():
    with pytest.raises(ValueError, match="Invalid proxy format"):
        parse_proxy("not-a-proxy")


def test_parse_invalid_too_many_parts_raises():
    with pytest.raises(ValueError, match="Invalid proxy format"):
        parse_proxy("a:b:c:d:e:f")


def test_parse_invalid_port_raises():
    with pytest.raises(ValueError, match="Invalid port"):
        parse_proxy("203.0.113.1:notaport")


def test_proxy_config_display_masks_password():
    proxy = ProxyConfig(
        protocol="http", host="1.2.3.4", port=8080,
        username="user", password="secret",
    )
    assert "secret" not in proxy.display()
    assert "***" in proxy.display()


def test_proxy_config_display_no_auth():
    proxy = ProxyConfig(protocol="socks5", host="1.2.3.4", port=1080)
    assert proxy.display() == "1.2.3.4:1080 (SOCKS5)"
