"""The authorized AMap read-only transport. Fixture services never use it."""

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable, Mapping, Sequence
from ipaddress import IPv4Address, IPv6Address, ip_address, ip_network
import json
import math
import socket
import ssl

import httpx

from backend.services.errors import ServiceError
from backend.upstream import amap_transport, upstream_proxy
from contracts.v2.core import ErrorCode, ExecutionProfile, RunMode, ServiceGrant


AMAP_HOST = "restapi.amap.com"
AMAP_PROVIDER = "amap"
AMAP_PATHS = frozenset({
    "/v3/assistant/coordinate/convert",
    "/v3/geocode/geo",
    "/v3/geocode/regeo",
    "/v3/weather/weatherInfo",
    "/v5/direction/driving",
    "/v5/place/around",
    "/v5/place/text",
})
_MAX_JSON_BYTES = 2 * 1024 * 1024
_GLOBAL_IPV6 = ip_network("2000::/3")
Resolver = Callable[[str], Awaitable[Sequence[str]]]


async def _system_resolver(host: str) -> tuple[str, ...]:
    results = await asyncio.get_running_loop().getaddrinfo(
        host, 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP,
    )
    return tuple(entry[4][0] for entry in results)


def _public_address(value: str) -> IPv4Address | IPv6Address:
    address = ip_address(value)
    if not address.is_global or address.is_multicast or address.is_reserved:
        raise ValueError("Nonpublic address")
    if isinstance(address, IPv6Address) and (
        address.scope_id is not None or address not in _GLOBAL_IPV6
        or address.sixtofour is not None or address.teredo is not None
    ):
        raise ValueError("Unsupported address")
    return address


def _json_object(fields: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(fields)
    if len(result) != len(fields):
        raise ValueError("Duplicate JSON key")
    return result


def _reject_constant(_value: str) -> None:
    raise ValueError("Nonfinite JSON number")


def _tls_failure(exc: BaseException) -> bool:
    current: BaseException | None = exc
    seen = set()
    while current is not None and id(current) not in seen:
        if isinstance(current, ssl.SSLError):
            return True
        seen.add(id(current))
        current = current.__cause__ or current.__context__
    return False


class _RetryableRead(ServiceError):
    """A transient error before HTTP response headers for a read-only attempt."""


async def _redact_transport_trace(event: str, fields: dict[str, object]) -> None:
    # HTTPCore sends debug metadata through this hook before logging it.
    # Completion/failure dictionaries are diagnostic copies and can contain
    # untrusted response headers or exception details that reflect a query key.
    if event.endswith((".complete", ".failed")):
        fields.clear()


class AMapTransport:
    def __init__(
        self,
        *,
        timeout_seconds: float = 6.0,
        requests_per_second: int = 10,
        max_concurrency: int = 4,
        retry_read_once: bool = True,
        resolver: Resolver | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if (
            not math.isfinite(timeout_seconds) or timeout_seconds <= 0
            or type(requests_per_second) is not int or requests_per_second < 1
            or type(max_concurrency) is not int or max_concurrency < 1
        ):
            raise ValueError("Timeout and request limits must be positive")
        self._timeout = timeout_seconds
        self._requests_per_second = requests_per_second
        self._max_concurrency = max_concurrency
        self._retry = retry_read_once
        self._resolver = resolver if resolver is not None else _system_resolver
        self._proxy = upstream_proxy()
        self._transport = transport if transport is not None else amap_transport(self._proxy, max_concurrency)
        self._proxy_dns_cache: tuple[float, tuple[IPv4Address | IPv6Address, ...]] | None = None
        self._proxy_dns_lock = asyncio.Lock()

        self._arrivals: deque[float] = deque()
        self._in_flight = 0

    async def __aenter__(self) -> "AMapTransport":
        if self._proxy:
            try:
                # Keep the first live turn's budget for actual provider calls.
                async with asyncio.timeout(self._timeout):
                    await self._addresses()
            except (TimeoutError, OSError, ValueError):
                # A failed check never authorizes network traffic; each read still validates.
                pass
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._transport.aclose()

    def _admit(self, now: float) -> None:
        while self._arrivals and now - self._arrivals[0] >= 1:
            self._arrivals.popleft()
        if self._in_flight >= self._max_concurrency or len(self._arrivals) >= self._requests_per_second:
            raise ServiceError(ErrorCode.QUOTA_EXCEEDED)
        self._arrivals.append(now)
        self._in_flight += 1

    async def get_json(
        self, path: str, *, params: Mapping[str, str], profile: ExecutionProfile, grant: ServiceGrant | None,
    ) -> dict[str, object]:
        if (
            profile.mode != RunMode.LIVE or profile.business_backend != "authorized"
            or grant is None or grant.provider != AMAP_PROVIDER or AMAP_HOST not in grant.https_hosts
            or path not in AMAP_PATHS
        ):
            raise ServiceError(ErrorCode.PERMISSION_DENIED)

        loop = asyncio.get_running_loop()
        deadline = loop.time() + self._timeout
        previous: _RetryableRead | None = None
        attempts = 2 if self._retry else 1
        for attempt in range(attempts):
            remaining = deadline - loop.time()
            if remaining <= 0:
                raise ServiceError(ErrorCode.PROVIDER_TIMEOUT)
            # Give the retry time to run while still reserving only one total deadline.
            budget = min(remaining, self._timeout / (attempts - attempt))
            try:
                self._admit(loop.time())
            except ServiceError:
                if previous is not None:
                    raise ServiceError(previous.code) from None
                raise
            try:
                return await self._read(path, params, budget)
            except _RetryableRead as exc:
                previous = exc
            finally:
                self._in_flight -= 1
        assert previous is not None
        raise ServiceError(previous.code) from None

    async def _addresses(self) -> tuple[IPv4Address | IPv6Address, ...]:
        if not self._proxy:
            return tuple(_public_address(value) for value in await self._resolver(AMAP_HOST))
        async with self._proxy_dns_lock:
            loop = asyncio.get_running_loop()
            if self._proxy_dns_cache is not None:
                expires_at, addresses = self._proxy_dns_cache
                if loop.time() < expires_at:
                    return addresses
            addresses = tuple(_public_address(value) for value in await self._resolver(AMAP_HOST))
            if addresses:
                # Only cache successful public DNS checks, for a short period, on the
                # fixed authority delegated to the trusted egress proxy.
                self._proxy_dns_cache = (loop.time() + 30, addresses)
            return addresses

    async def _read(self, path: str, params: Mapping[str, str], budget: float) -> dict[str, object]:
        received_headers = False
        try:
            async with asyncio.timeout(budget):
                try:
                    addresses = await self._addresses()
                except socket.gaierror as exc:
                    if exc.errno == socket.EAI_AGAIN:
                        raise _RetryableRead(ErrorCode.PROVIDER_ERROR) from None
                    raise ServiceError(ErrorCode.PROVIDER_ERROR) from None
                except (OSError, ValueError):
                    raise ServiceError(ErrorCode.PROVIDER_ERROR) from None
                if not addresses:
                    raise ServiceError(ErrorCode.PROVIDER_ERROR)
                address = next((value for value in addresses if value.version == 4), addresses[0])
                request = httpx.Request(
                    "GET", httpx.URL(scheme="https", host=AMAP_HOST if self._proxy else str(address), path=path),
                    params=params,
                    headers={"Host": AMAP_HOST, "Accept": "application/json", "Accept-Encoding": "identity"},
                    extensions={
                        "sni_hostname": AMAP_HOST,
                        "timeout": dict.fromkeys(("connect", "read", "write", "pool"), budget),
                        "trace": _redact_transport_trace,
                    },
                )
                # Direct connections pin the checked IP. A configured public egress proxy
                # enforces destination policy itself and receives the fixed vendor authority.
                # Calling the transport directly avoids AsyncClient INFO logging of query keys.
                response = await self._transport.handle_async_request(request)
                received_headers = True
                try:
                    return await self._json_response(response)
                finally:
                    await response.aclose()
        except (TimeoutError, httpx.TimeoutException):
            error = ServiceError if received_headers else _RetryableRead
            raise error(ErrorCode.PROVIDER_TIMEOUT) from None
        except (httpx.ConnectError, httpx.ReadError) as exc:
            error = ServiceError if received_headers or _tls_failure(exc) else _RetryableRead
            raise error(ErrorCode.PROVIDER_ERROR) from None
        except httpx.HTTPError:
            raise ServiceError(ErrorCode.PROVIDER_ERROR) from None

    @staticmethod
    async def _json_response(response: httpx.Response) -> dict[str, object]:
        if response.status_code == 429:
            raise ServiceError(ErrorCode.QUOTA_EXCEEDED)
        if response.status_code in (408, 504):
            raise ServiceError(ErrorCode.PROVIDER_TIMEOUT)
        if response.status_code != 200:
            # Raw transport never follows redirects or carries credentials to a different origin.
            raise ServiceError(ErrorCode.PROVIDER_ERROR)

        if response.headers.get("content-encoding", "identity").strip().lower() != "identity":
            raise ServiceError(ErrorCode.PROVIDER_ERROR)
        media_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if media_type != "application/json":
            raise ServiceError(ErrorCode.PROVIDER_ERROR)

        body = bytearray()
        # Low-level transports normally return a streamed response. Trusted fixture transports
        # may provide an already buffered body.
        if response.is_stream_consumed:
            body.extend(response.content)
        else:
            async for chunk in response.aiter_raw():
                if len(chunk) > _MAX_JSON_BYTES - len(body):
                    raise ServiceError(ErrorCode.PROVIDER_ERROR)
                body.extend(chunk)
        if len(body) > _MAX_JSON_BYTES:
            raise ServiceError(ErrorCode.PROVIDER_ERROR)

        try:
            result = json.loads(body, object_pairs_hook=_json_object, parse_constant=_reject_constant)
        except (ValueError, RecursionError):
            raise ServiceError(ErrorCode.PROVIDER_ERROR) from None
        if not isinstance(result, dict):
            raise ServiceError(ErrorCode.PROVIDER_ERROR)
        return result
