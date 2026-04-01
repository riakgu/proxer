from proxer.proxy.loader import load_proxies


def test_load_proxies_basic(tmp_path):
    f = tmp_path / "proxies.txt"
    f.write_text("1.2.3.4:8080\n5.6.7.8:1080\n")
    result = load_proxies(str(f))
    assert result == ["1.2.3.4:8080", "5.6.7.8:1080"]


def test_load_proxies_skips_blanks(tmp_path):
    f = tmp_path / "proxies.txt"
    f.write_text("1.2.3.4:8080\n\n\n5.6.7.8:1080\n")
    result = load_proxies(str(f))
    assert result == ["1.2.3.4:8080", "5.6.7.8:1080"]


def test_load_proxies_skips_comments(tmp_path):
    f = tmp_path / "proxies.txt"
    f.write_text("# HTTP proxies\n1.2.3.4:8080\n# SOCKS5\nsocks5://5.6.7.8:1080\n")
    result = load_proxies(str(f))
    assert result == ["1.2.3.4:8080", "socks5://5.6.7.8:1080"]


def test_load_proxies_strips_whitespace(tmp_path):
    f = tmp_path / "proxies.txt"
    f.write_text("  1.2.3.4:8080  \n  5.6.7.8:1080\t\n")
    result = load_proxies(str(f))
    assert result == ["1.2.3.4:8080", "5.6.7.8:1080"]


def test_load_proxies_empty_file(tmp_path):
    f = tmp_path / "proxies.txt"
    f.write_text("")
    result = load_proxies(str(f))
    assert result == []


def test_load_proxies_file_not_found():
    import pytest
    with pytest.raises(FileNotFoundError):
        load_proxies("/nonexistent/path.txt")
