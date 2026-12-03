import asyncio
import logging
import socket
import ssl

import httpx
import pytest

from backend.services.errors import ServiceError
from backend.services.network import AMAP_HOST, AMapTransport
from contracts.v2.core import DomainProfile, ErrorCode, ExecutionProfile, RunMode, ServiceGrant


pytestmark = [pytest.mark.anyio, pytest.mark.parametrize("anyio_backend", ["asyncio"])]
LIVE = ExecutionProfile(
    mode=RunMode.LIVE, domain_profile=DomainProfile.STEP2_EXTENSION, model_backend="real",
    business_backend="authorized", map_tiles="authorized",
)
CONTEST = ExecutionProfile(
    mode=RunMode.CONTEST, domain_profile=DomainProfile.BASE3, model_backend="real",
    business_backend="fixture", map_tiles="synthetic",
)
DEV = ExecutionProfile(
    mode=RunMode.DEV, domain_profile=DomainProfile.BASE3, model_backend="mock",
    business_backend="fixture", map_tiles="synthetic",
)
GRANT = ServiceGrant(provider="amap", https_hosts=(AMAP_HOST,))
PATH = "/v3/geocode/geo"
FAKE_KEY = "fixture-marker-never-logged"


async def public_dns(host):
    assert host == AMAP_HOST
    return ["8.8.4.4"]


async def read(service, *, profile=LIVE, grant=GRANT, path=PATH):
    return await service.get_json(path, params={"address": "合成演示地点", "key": FAKE_KEY}, profile=profile, grant=grant)


@pytest.mark.parametrize(("profile", "grant", "path"), [
    (CONTEST, GRANT, PATH), (DEV, GRANT, PATH), (LIVE, None, PATH),
    (LIVE, ServiceGrant(provider="other_provider", https_hosts=(AMAP_HOST,)), PATH),
    (LIVE, ServiceGrant(provider="amap", https_hosts=("amap.com",)), PATH),
    (LIVE, GRANT, f"https://{AMAP_HOST}{PATH}"),
    (LIVE, GRANT, "/v3/geocode/geo?redirect=http://fixture.invalid/"),
    (LIVE, GRANT, "/v3/geocode/../geocode/geo"),
])
async def test_policy_denies_before_dns_or_network(profile, grant, path):
    async def unexpected_dns(_host):
        pytest.fail("denied call resolved a destination")

    def unexpected_request(_request):
        pytest.fail("denied call entered the transport")

    async with AMapTransport(resolver=unexpected_dns, transport=httpx.MockTransport(unexpected_request)) as service:
        with pytest.raises(ServiceError) as caught:
            await read(service, profile=profile, grant=grant, path=path)
    assert caught.value.code == ErrorCode.PERMISSION_DENIED


@pytest.mark.parametrize("address", [
    "127.0.0.1", "10.18.0.2", "169.254.169.254", "100.64.0.1", "224.0.0.1", "192.0.2.1",
    "::1", "::ffff:10.18.0.2", "fe80::1%eth0", "2002:7f00:0001::", "64:ff9b::7f00:1", "not-an-ip",
])
async def test_nonpublic_and_ambiguous_dns_is_rejected_as_a_set(address):
    async def mixed_dns(_host):
        return ["8.8.4.4", address]

    def unexpected_request(_request):
        pytest.fail("nonpublic answer passed DNS validation")

    async with AMapTransport(resolver=mixed_dns, transport=httpx.MockTransport(unexpected_request)) as service:
        with pytest.raises(ServiceError) as caught:
            await read(service)
    assert caught.value.code == ErrorCode.PROVIDER_ERROR


async def test_numeric_transport_origin_preserves_hostname_tls_and_ignores_environment_proxy(monkeypatch, caplog):
    from httpcore import AsyncNetworkStream
    from httpcore._backends.auto import AutoBackend

    class StubStream(AsyncNetworkStream):
        def __init__(self):
            self.headers = bytearray()
            self.response = (
                b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                b"Content-Length: 14\r\nConnection: close\r\n\r\n"
                b'{"status":"1"}'
            )
            self.response = self.response.replace(
                b"Connection: close", b"X-Reflected-Content: " + FAKE_KEY.encode() + b"\r\nConnection: close",
            )
            self.closed = False

        async def read(self, max_bytes, timeout=None):
            result, self.response = self.response[:max_bytes], self.response[max_bytes:]
            return result

        async def write(self, buffer, timeout=None):
            self.headers.extend(buffer)

        async def start_tls(self, ssl_context, server_hostname=None, timeout=None):
            assert server_hostname == AMAP_HOST
            assert ssl_context.check_hostname and ssl_context.verify_mode == ssl.CERT_REQUIRED
            return self

        async def aclose(self):
            self.closed = True

    stream = StubStream()
    destinations = []

    async def pinned_connection(_backend, *, host, port, **_kwargs):
        destinations.append((host, port))
        assert host == "8.8.4.4" and port == 443
        return stream

    monkeypatch.setattr(AutoBackend, "connect_tcp", pinned_connection)
    monkeypatch.setenv("HTTPS_PROXY", "http://fixture.invalid:8080")
    caplog.set_level(logging.DEBUG)
    async with AMapTransport(resolver=public_dns) as service:
        assert await read(service) == {"status": "1"}
    assert destinations == [("8.8.4.4", 443)]
    assert b"Host: restapi.amap.com\r\n" in stream.headers
    assert FAKE_KEY.encode() in stream.headers
    assert stream.closed
    assert "receive_response_headers.complete" in caplog.text
    assert FAKE_KEY not in caplog.text


@pytest.mark.parametrize(("status", "code"), [
    (302, ErrorCode.PROVIDER_ERROR), (401, ErrorCode.PROVIDER_ERROR), (403, ErrorCode.PROVIDER_ERROR),
    (429, ErrorCode.QUOTA_EXCEEDED), (504, ErrorCode.PROVIDER_TIMEOUT),
])
async def test_redirect_auth_quota_and_http_timeouts_do_not_retry_or_expose_body(status, code):
    seen = []

    def serve(request):
        seen.append(request)
        return httpx.Response(
            status, json={"private": FAKE_KEY}, headers={"Location": f"https://fixture.invalid/{FAKE_KEY}"},
        )

    async with AMapTransport(resolver=public_dns, transport=httpx.MockTransport(serve)) as service:
        with pytest.raises(ServiceError) as caught:
            await read(service)
    assert caught.value.code == code and FAKE_KEY not in str(caught.value)
    assert len(seen) == 1 and seen[0].method == "GET"


@pytest.mark.parametrize("body", [b"[]", b"broken", b'{"x": NaN}', b'{"x": 1, "x": 2}'])
async def test_invalid_json_is_sanitized_without_retry(body):
    repeats = []

    def serve(request):
        repeats.append(request)
        return httpx.Response(200, content=body, headers={"Content-Type": "application/json"})

    async with AMapTransport(resolver=public_dns, transport=httpx.MockTransport(serve)) as service:
        with pytest.raises(ServiceError) as caught:
            await read(service)
    assert caught.value.code == ErrorCode.PROVIDER_ERROR
    assert len(repeats) == 1


async def test_stream_limits_and_timeout_after_headers_never_retry(monkeypatch):
    attempts = []

    class BrokenBody(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b"012345"
            raise httpx.ReadTimeout(FAKE_KEY)

    def serve(request):
        attempts.append(request)
        return httpx.Response(200, headers={"Content-Type": "application/json"}, stream=BrokenBody())

    async with AMapTransport(resolver=public_dns, transport=httpx.MockTransport(serve)) as service:
        with pytest.raises(ServiceError) as caught:
            await read(service)
        assert caught.value.code == ErrorCode.PROVIDER_TIMEOUT and FAKE_KEY not in str(caught.value)
        monkeypatch.setattr("backend.services.network._MAX_JSON_BYTES", 4)
        with pytest.raises(ServiceError) as caught:
            await read(service)
        assert caught.value.code == ErrorCode.PROVIDER_ERROR
    assert len(attempts) == 2


async def test_transient_connection_retry_is_bounded_and_consumes_rate_allowance():
    attempts = []

    def serve(request):
        attempts.append(request)
        if len(attempts) == 1:
            raise httpx.ConnectError(FAKE_KEY)
        return httpx.Response(200, json={"status": "1"})

    async with AMapTransport(
        resolver=public_dns, transport=httpx.MockTransport(serve), requests_per_second=2,
    ) as service:
        assert await read(service) == {"status": "1"}
        with pytest.raises(ServiceError) as caught:
            await read(service)
    assert caught.value.code == ErrorCode.QUOTA_EXCEEDED
    assert len(attempts) == 2


async def test_invalid_certificate_does_not_retry():
    attempts = []

    def serve(request):
        attempts.append(request)
        raise httpx.ConnectError(FAKE_KEY) from ssl.SSLCertVerificationError(FAKE_KEY)

    async with AMapTransport(resolver=public_dns, transport=httpx.MockTransport(serve)) as service:
        with pytest.raises(ServiceError) as caught:
            await read(service)
    assert caught.value.code == ErrorCode.PROVIDER_ERROR
    assert FAKE_KEY not in str(caught.value) and len(attempts) == 1


async def test_dns_timeout_overall_without_contacting_provider():
    resolutions = []

    async def never_resolves(host):
        resolutions.append(host)
        await asyncio.Event().wait()

    def unexpected_request(_request):
        pytest.fail("timed-out DNS resolution reached the transport")

    async with AMapTransport(
        resolver=never_resolves, transport=httpx.MockTransport(unexpected_request), timeout_seconds=0.03,
    ) as service:
        with pytest.raises(ServiceError) as caught:
            await read(service)
    assert caught.value.code == ErrorCode.PROVIDER_TIMEOUT and len(resolutions) <= 2


async def test_transient_dns_retry_and_connection_concurrency():
    contacted = asyncio.Event()
    proceed = asyncio.Event()
    resolutions = []

    async def resolve(host):
        resolutions.append(host)
        if len(resolutions) == 1:
            raise socket.gaierror(socket.EAI_AGAIN, FAKE_KEY)
        return await public_dns(host)

    async def serve(_request):
        contacted.set()
        await proceed.wait()
        return httpx.Response(200, json={"status": "1"})

    async with AMapTransport(resolver=resolve, transport=httpx.MockTransport(serve), max_concurrency=1) as service:
        first = asyncio.create_task(read(service))
        try:
            await asyncio.wait_for(contacted.wait(), timeout=0.3)
            with pytest.raises(ServiceError) as caught:
                await read(service)
            assert caught.value.code == ErrorCode.QUOTA_EXCEEDED
        finally:
            proceed.set()
            assert await first == {"status": "1"}
    assert resolutions == [AMAP_HOST, AMAP_HOST]


async def test_opt_in_amap_relay_uses_fixed_authority_and_still_rejects_private_dns(monkeypatch):
    monkeypatch.setenv("DRIVEMIND_UPSTREAM_HTTPS_PROXY", "http://relay.example:8080")
    calls = []

    def handler(request):
        calls.append(request)
        assert request.url.host == AMAP_HOST and request.headers["Host"] == AMAP_HOST
        assert request.extensions["sni_hostname"] == AMAP_HOST
        return httpx.Response(200, json={"status": "1"})

    dns_hosts = []

    async def checked_dns(host):
        dns_hosts.append(host)
        return await public_dns(host)

    async with AMapTransport(resolver=checked_dns, transport=httpx.MockTransport(handler)) as service:
        assert await read(service) == {"status": "1"}
        assert await read(service) == {"status": "1"}
    assert dns_hosts == [AMAP_HOST]

    async def private_dns(_host):
        return ["8.8.4.4", "10.18.0.2"]

    async with AMapTransport(resolver=private_dns, transport=httpx.MockTransport(handler)) as service:
        with pytest.raises(ServiceError) as caught:
            await read(service)
    assert caught.value.code == ErrorCode.PROVIDER_ERROR
    assert len(calls) == 2
