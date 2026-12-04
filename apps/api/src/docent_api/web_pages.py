"""Adding a web page by its address (#115): fetched once, as a snapshot, then indexed like an
uploaded HTML file. Replacing the Document fetches it again.

Only public web servers are reached. Every address a host name resolves to, at every
redirect, must be a public one, and the connection is made to the address that was checked,
so a page can't send the server into its own network (localhost, the cloud's metadata
service, private ranges), not even by changing its DNS answer between the check and the
connection.
"""

import ipaddress
import socket
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as LookupTimedOut
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urljoin, urlsplit

import httpcore2

MAX_PAGE_BYTES = 5 * 1024 * 1024
FETCH_SECONDS = 10.0
MAX_REDIRECTS = 5
PORTS = {"http": 80, "https": 443}
_PAGE_TYPES = ("text/html", "application/xhtml+xml")
_HEADERS = [
    # Sites such as Wikipedia refuse fetchers that don't say what they are and where they're from.
    (b"User-Agent", b"Docent/1.0 (+https://docent-tan.vercel.app)"),
    (b"Accept", b"text/html,application/xhtml+xml;q=0.9,*/*;q=0.1"),
]

Resolver = Callable[[str, int], Iterable[str]]


class PageUnavailable(Exception):
    """The page can't be added; the message tells the User why, plainly."""


@dataclass(frozen=True)
class FetchedPage:
    url: str  # where the page was found, after any redirects
    data: bytes
    charset: str | None  # as the server declared it


_LOOKUPS = ThreadPoolExecutor(max_workers=4, thread_name_prefix="page-dns")
_LOOKUP_SECONDS = 5.0
_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_IPV4_COMPATIBLE = ipaddress.ip_network("::/96")


def resolve(host: str, port: int) -> list[str]:
    """Every address the host name resolves to, within a few seconds."""
    lookup = _LOOKUPS.submit(socket.getaddrinfo, host, port, type=socket.SOCK_STREAM)
    try:
        infos = lookup.result(timeout=_LOOKUP_SECONDS)
    except (socket.gaierror, UnicodeError, LookupTimedOut):
        raise PageUnavailable(f"{host} couldn’t be found. Check the address.") from None
    return [str(info[4][0]) for info in infos]


def is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%", 1)[0])
    if isinstance(ip, ipaddress.IPv6Address):
        # IPv4 addresses written as IPv6 ones are judged as the IPv4 address they carry.
        if ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        elif ip in _NAT64 or (ip in _IPV4_COMPATIBLE and int(ip) > 1):
            ip = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return ip.is_global and not ip.is_multicast


class _PublicOnly(httpcore2.NetworkBackend):
    """Connects only to public addresses: the ones it checked, never a second lookup's."""

    def __init__(
        self,
        resolver: Resolver,
        inner: httpcore2.NetworkBackend,
        deadline: float,
        clock: Callable[[], float],
    ) -> None:
        self._resolve = resolver
        self._inner = inner
        self._deadline = deadline
        self._clock = clock

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore2.NetworkStream:
        addresses = list(self._resolve(host, port))
        if not addresses:
            raise PageUnavailable(f"{host} couldn’t be found. Check the address.")
        if not all(is_public(address) for address in addresses):
            raise PageUnavailable(
                f"{host} is on a private network. Docent can only add pages anyone can open."
            )
        stream = self._inner.connect_tcp(addresses[0], port, timeout, local_address, socket_options)
        return _Deadline(stream, self._deadline, self._clock)

    def connect_unix_socket(self, *args: Any, **kwargs: Any) -> httpcore2.NetworkStream:
        raise PageUnavailable("Docent can only add pages from web addresses.")

    def sleep(self, seconds: float) -> None:
        self._inner.sleep(seconds)


class _Deadline(httpcore2.NetworkStream):
    """A connection that gives up at the fetch's deadline, however slowly the server trickles
    its headers or page: each read and write waits only for the time that is left."""

    def __init__(
        self, stream: httpcore2.NetworkStream, deadline: float, clock: Callable[[], float]
    ) -> None:
        self._stream = stream
        self._deadline = deadline
        self._clock = clock

    def _left(self, timeout: float | None) -> float:
        left = self._deadline - self._clock()
        if left <= 0:
            raise httpcore2.ReadTimeout("The page took too long.")
        return left if timeout is None else min(timeout, left)

    def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
        return self._stream.read(max_bytes, self._left(timeout))

    def write(self, buffer: bytes, timeout: float | None = None) -> None:
        self._stream.write(buffer, self._left(timeout))

    def close(self) -> None:
        self._stream.close()

    def start_tls(self, *args: Any, **kwargs: Any) -> httpcore2.NetworkStream:
        return _Deadline(self._stream.start_tls(*args, **kwargs), self._deadline, self._clock)

    def get_extra_info(self, info: str) -> Any:
        return self._stream.get_extra_info(info)


def check_address(url: str) -> str:
    """The address, tidied, if it is one Docent may fetch; else why not."""
    url = url.strip()
    if "://" not in url:
        url = f"https://{url}"
    parts = urlsplit(url)
    if parts.scheme not in PORTS:
        raise PageUnavailable("Paste a web address that starts with http:// or https://.")
    if not parts.hostname:
        raise PageUnavailable("That isn’t a web address. Check it and paste it again.")
    if parts.username or parts.password:
        raise PageUnavailable("Docent can’t add pages that need a password.")
    try:
        port = parts.port
    except ValueError:
        raise PageUnavailable("That isn’t a web address. Check it and paste it again.") from None
    if port is not None and port != PORTS[parts.scheme]:
        raise PageUnavailable("Docent only adds pages from standard web addresses (no port).")
    # As a browser sends it: the host name in IDNA, the rest percent-encoded.
    try:
        host = parts.hostname.encode("idna").decode("ascii")
    except UnicodeError:
        raise PageUnavailable("That isn’t a web address. Check it and paste it again.") from None
    if ":" in host:
        host = f"[{host}]"  # an IPv6 address
    netloc = host if port is None else f"{host}:{port}"
    safe = "/%:@!$&'()*+,;=-._~?"
    return parts._replace(
        netloc=netloc,
        path=quote(parts.path, safe=safe),
        query=quote(parts.query, safe=safe),
        fragment="",
    ).geturl()


def fetch_page(
    url: str,
    resolver: Resolver = resolve,
    network: httpcore2.NetworkBackend | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> FetchedPage:
    """Fetch the page at `url`, following up to 5 redirects, within the size and time limits."""
    deadline = clock() + FETCH_SECONDS
    backend = _PublicOnly(resolver, network or httpcore2.SyncBackend(), deadline, clock)
    with httpcore2.ConnectionPool(network_backend=backend, retries=0) as pool:
        for hop in range(MAX_REDIRECTS + 1):
            try:
                url = check_address(url)
            except PageUnavailable:
                if hop == 0:
                    raise
                raise PageUnavailable(
                    "That page sends visitors somewhere Docent can’t follow."
                ) from None
            host = urlsplit(url).hostname or ""
            left = max(deadline - clock(), 0.1)
            timeout = {"connect": left, "read": left, "write": left, "pool": left}
            try:
                with pool.stream(
                    "GET",
                    url,
                    headers=_HEADERS,
                    extensions={"timeout": timeout},
                ) as response:
                    if 300 <= response.status < 400:
                        location = _header(response.headers, b"location")
                        if not location:
                            raise PageUnavailable(f"{host} sent no page.")
                        url = urljoin(url, location)
                        continue
                    if response.status >= 400:
                        raise PageUnavailable(_refused(host, response.status))
                    content_type = (_header(response.headers, b"content-type") or "").lower()
                    media_type = content_type.split(";", 1)[0].strip()
                    if media_type and media_type not in _PAGE_TYPES:
                        raise PageUnavailable(
                            f"That address is a file ({media_type}), not a web page. Download "
                            "it and upload the file instead."
                        )
                    data = _read(response.iter_stream(), deadline, clock)
                    return FetchedPage(url=url, data=data, charset=_charset(content_type))
            except PageUnavailable:
                raise
            except httpcore2.TimeoutException:
                raise PageUnavailable(f"{host} took too long to answer. Try again later.") from None
            except (httpcore2.NetworkError, httpcore2.ProtocolError, OSError):
                raise PageUnavailable(
                    f"{host} couldn’t be reached. Check the address, or try again later."
                ) from None
    raise PageUnavailable("That page redirects too many times to be added.")


def _read(chunks: Iterable[bytes], deadline: float, clock: Callable[[], float]) -> bytes:
    data = bytearray()
    for chunk in chunks:
        data.extend(chunk)
        if len(data) > MAX_PAGE_BYTES:
            raise PageUnavailable("That page is over 5 MB, too big to add.")
        if clock() > deadline:
            raise PageUnavailable("That page took too long to arrive. Try again later.")
    return bytes(data)


def _header(headers: list[tuple[bytes, bytes]], name: bytes) -> str | None:
    for key, value in headers:
        if key.lower() == name:
            # UTF-8 where it is (a Location with raw non-ASCII characters), else Latin-1.
            try:
                return value.decode("utf-8")
            except UnicodeDecodeError:
                return value.decode("latin-1")
    return None


def _charset(content_type: str) -> str | None:
    for part in content_type.split(";")[1:]:
        key, _, value = part.strip().partition("=")
        if key.strip() == "charset" and value.strip().strip("\"'"):
            return value.strip().strip("\"'")
    return None


def _refused(host: str, status: int) -> str:
    if status in (401, 403):
        return f"{host} didn’t let Docent read that page: it may need you to sign in."
    if status in (404, 410):
        return f"{host} has no page at that address. Check it and paste it again."
    if status == 429:
        return f"{host} is busy. Try again in a few minutes."
    return f"{host} couldn’t send that page (error {status}). Try again later."
