"""Fetching a web page by its address (#115): public servers only, within limits."""

from collections.abc import Iterable
from typing import Any

import httpcore2
import pytest

from docent_api.web_pages import (
    MAX_PAGE_BYTES,
    PageUnavailable,
    check_address,
    fetch_page,
    is_public,
)

PUBLIC = "93.184.216.34"
ADDRESSES = {
    "example.org": [PUBLIC],
    "intranet.example.org": ["10.0.0.5"],
    "split.example.org": [PUBLIC, "127.0.0.1"],
    "metadata.example.org": ["169.254.169.254"],
}


def resolver(host: str, port: int) -> list[str]:
    return ADDRESSES.get(host, [])


def response(status: str, headers: dict[str, str], body: bytes = b"") -> bytes:
    lines = [f"HTTP/1.1 {status}", f"Content-Length: {len(body)}"]
    lines += [f"{key}: {value}" for key, value in headers.items()]
    return ("\r\n".join(lines) + "\r\n\r\n").encode() + body


class Server(httpcore2.NetworkBackend):
    """Answers each connection with the next canned response; records what it connected to."""

    def __init__(self, *responses: bytes) -> None:
        self.responses = list(responses)
        self.connected: list[str] = []

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore2.NetworkStream:
        self.connected.append(host)
        return httpcore2.MockStream([self.responses.pop(0)])


PAGE = b"<html><head><title>Opening hours</title></head><body><p>Open at 9.</p></body></html>"
OK = response("200 OK", {"Content-Type": "text/html; charset=windows-1252"}, PAGE)


def test_a_public_page_is_fetched_from_the_address_that_was_checked() -> None:
    server = Server(OK)

    page = fetch_page("http://example.org/hours", resolver, server)

    assert page.data == PAGE
    assert page.url == "http://example.org/hours"
    assert page.charset == "windows-1252"
    assert server.connected == [PUBLIC]  # the checked address, never a second lookup


@pytest.mark.parametrize(
    "url",
    ["http://intranet.example.org/", "http://split.example.org/", "http://metadata.example.org/"],
)
def test_private_loopback_and_link_local_addresses_are_refused(url: str) -> None:
    server = Server(OK)

    with pytest.raises(PageUnavailable, match="private network"):
        fetch_page(url, resolver, server)
    assert server.connected == []


def test_a_redirect_into_a_private_network_is_refused() -> None:
    server = Server(response("302 Found", {"Location": "http://intranet.example.org/admin"}), OK)

    with pytest.raises(PageUnavailable, match="private network"):
        fetch_page("http://example.org/", resolver, server)
    assert server.connected == [PUBLIC]


def test_redirects_are_followed_to_the_page_and_its_final_address_kept() -> None:
    server = Server(response("301 Moved", {"Location": "/new"}), OK)

    page = fetch_page("http://example.org/old", resolver, server)

    assert page.url == "http://example.org/new"


def test_too_many_redirects_fail() -> None:
    loop = response("302 Found", {"Location": "/again"})
    with pytest.raises(PageUnavailable, match="redirects too many times"):
        fetch_page("http://example.org/", resolver, Server(*[loop] * 6))


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (response("404 Not Found", {}), "has no page at that address"),
        (response("403 Forbidden", {}), "may need you to sign in"),
        (response("200 OK", {"Content-Type": "application/pdf"}, b"%PDF"), "not a web page"),
        (
            response("200 OK", {"Content-Type": "text/html"}, b"x" * (MAX_PAGE_BYTES + 1)),
            "over 5 MB",
        ),
    ],
    ids=["missing", "sign-in", "a-file", "too-big"],
)
def test_a_page_that_cant_be_added_fails_with_a_plain_reason(answer: bytes, reason: str) -> None:
    with pytest.raises(PageUnavailable, match=reason):
        fetch_page("http://example.org/", resolver, Server(answer))


def test_an_unknown_host_says_so() -> None:
    with pytest.raises(PageUnavailable, match="couldn’t be found"):
        fetch_page("http://nowhere.invalid/")


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("example.org/a#part", "https://example.org/a"),
        ("  http://example.org  ", "http://example.org"),
        ("https://example.org:443/", "https://example.org:443/"),
    ],
)
def test_addresses_are_tidied(url: str, expected: str) -> None:
    assert check_address(url) == expected


@pytest.mark.parametrize(
    ("url", "reason"),
    [
        ("file:///etc/passwd", "http:// or https://"),
        ("ftp://example.org/", "http:// or https://"),
        ("https://user:secret@example.org/", "need a password"),
        ("https://example.org:8080/", "no port"),
        ("https://", "isn’t a web address"),
    ],
)
def test_other_addresses_are_refused(url: str, reason: str) -> None:
    with pytest.raises(PageUnavailable, match=reason):
        check_address(url)


@pytest.mark.parametrize(
    ("address", "public"),
    [
        (PUBLIC, True),
        ("2606:4700::1111", True),
        ("127.0.0.1", False),
        ("::1", False),
        ("::ffff:10.0.0.1", False),
        ("fe80::1%eth0", False),
        ("100.64.0.1", False),
        ("224.0.0.1", False),
    ],
)
def test_only_public_addresses_count_as_public(address: str, public: bool) -> None:
    assert is_public(address) is public


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://bücher.de/café?q=ä b", "https://xn--bcher-kva.de/caf%C3%A9?q=%C3%A4%20b"),
        ("https://[2606:4700::1111]/a", "https://[2606:4700::1111]/a"),
    ],
)
def test_addresses_are_sent_as_a_browser_sends_them(url: str, expected: str) -> None:
    assert check_address(url) == expected


@pytest.mark.parametrize("address", ["64:ff9b::7f00:1", "64:ff9b::a9fe:a9fe", "::7f00:1"])
def test_ipv4_addresses_written_as_ipv6_are_judged_as_ipv4(address: str) -> None:
    assert not is_public(address)


def test_a_redirect_somewhere_docent_cant_follow_says_so() -> None:
    server = Server(response("302 Found", {"Location": "ftp://example.org/file"}))

    with pytest.raises(PageUnavailable, match="somewhere Docent can’t follow"):
        fetch_page("http://example.org/", resolver, server)


def test_a_host_with_no_addresses_isnt_found() -> None:
    with pytest.raises(PageUnavailable, match="couldn’t be found"):
        fetch_page("http://unknown.example.org/", resolver, Server(OK))


class Trickle(httpcore2.NetworkStream):
    """Sends a byte at a time, each after a pause: headers that never finish arriving."""

    def __init__(self, clock: list[float]) -> None:
        self.clock = clock
        self.timeouts: list[float | None] = []

    def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
        self.timeouts.append(timeout)
        self.clock[0] += 4.0
        return b"H"

    def write(self, buffer: bytes, timeout: float | None = None) -> None:
        pass

    def close(self) -> None:
        pass


def test_a_server_trickling_its_answer_is_given_up_on_at_the_deadline() -> None:
    now = [0.0]
    stream = Trickle(now)

    class Slow(Server):
        def connect_tcp(self, *args: Any, **kwargs: Any) -> httpcore2.NetworkStream:
            return stream

    with pytest.raises(PageUnavailable, match="took too long"):
        fetch_page("http://example.org/", resolver, Slow(), clock=lambda: now[0])
    assert len(stream.timeouts) <= 3  # 10 seconds, 4 seconds a byte
    assert all(t is not None and t <= 10 for t in stream.timeouts)
