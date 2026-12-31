"""Downloads stay on the public internet and have a size limit."""

import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from recipes import public_http, scraper


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.hits += 1
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", f"http://internal.test:{self.server.server_port}/")
            self.end_headers()
            return
        body = "<p>açúcar</p>".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def server(monkeypatch):
    """A local server; ``public.test`` and ``internal.test`` both point to it."""
    for name in ("http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.upper(), raising=False)
    with HTTPServer(("127.0.0.1", 0), Handler) as httpd:
        httpd.hits = 0
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        yield httpd
        httpd.shutdown()


@pytest.fixture
def public_test_is_public(monkeypatch):
    """Lets 127.0.0.1 through only for ``public.test``, resolved as 127.0.0.1."""
    real = socket.getaddrinfo
    resolved = {"public.test": "127.0.0.1", "internal.test": "127.0.0.2"}

    def getaddrinfo(host, *args, **kwargs):
        return real(resolved.get(host, host), *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(public_http, "is_public", lambda address: address == "127.0.0.1")


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.5",
        "172.18.0.2",
        "192.168.0.1",
        "169.254.169.254",
        "100.64.0.1",
        "0.0.0.0",
        "224.0.0.1",
        "::1",
        "::ffff:127.0.0.1",
        "fe80::1",
        "fd00::1",
    ],
)
def test_private_addresses(address):
    assert not public_http.is_public(address)


@pytest.mark.parametrize("address", ["1.1.1.1", "2606:4700:4700::1111", "::ffff:1.1.1.1"])
def test_public_addresses(address):
    assert public_http.is_public(address)


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "2130706433"])
def test_does_not_connect_to_private_hosts(server, host):
    with pytest.raises(scraper.FetchError, match="private address"):
        scraper.fetch(f"http://{host}:{server.server_port}/")
    assert server.hits == 0


def test_downloads_from_public_hosts(server, public_test_is_public):
    assert scraper.fetch(f"http://public.test:{server.server_port}/") == "<p>açúcar</p>"


def test_does_not_follow_redirects_to_private_hosts(server, public_test_is_public):
    with pytest.raises(scraper.FetchError, match=r"internal\.test resolves to a private address"):
        scraper.fetch(f"http://public.test:{server.server_port}/redirect")
    assert server.hits == 1


def test_gives_up_on_huge_pages(server, public_test_is_public, monkeypatch):
    monkeypatch.setattr(scraper, "MAX_PAGE_BYTES", 5)
    with pytest.raises(scraper.FetchError, match="larger than"):
        scraper.fetch(f"http://public.test:{server.server_port}/")


def test_gives_up_on_endless_downloads(server, public_test_is_public, monkeypatch):
    monkeypatch.setattr(scraper, "MAX_DOWNLOAD_SECONDS", -1)
    with pytest.raises(scraper.FetchError, match="took too long"):
        scraper.fetch(f"http://public.test:{server.server_port}/")
