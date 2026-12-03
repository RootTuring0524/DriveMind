"""Same-origin JS API 2.0 styles and tiles from fixed AMap endpoints."""
import asyncio
import json
import re
from collections.abc import Iterable

import httpx

from backend.api.v2_ports import PortError
from backend.services.network import _public_address, _redact_transport_trace, _system_resolver
from backend.upstream import amap_transport, upstream_proxy
from contracts.v2.core import ErrorCode

_INIT_PATH = "/v3/log/init"
_UPSTREAMS = {
    "/v4/map/styles": "webapi.amap.com", "/v3/vectormap": "fmap01.amap.com", _INIT_PATH: "restapi.amap.com",
}
_INIT_PARAMS = frozenset({
    "eventId", "s", "product", "platform", "logversion", "t", "csid", "appname",
    "resolution", "mob", "vt", "dpr", "sdkversion", "key", "scale", "callback",
})
_PARAMS = frozenset({
    "x", "y", "z", "l", "lang", "size", "scale", "scl", "style", "styleid", "customid",
    "type", "version", "v", "ts", "_t", "platform", "key", "rd", "guid", "protocol", "s",
})
_MEDIA_TYPES = {"application/octet-stream", "application/x-protobuf", "application/json",
                "image/png", "image/jpeg", "image/webp"}
_LIMIT = 2 * 1024 * 1024


def valid_amap_key(value: str) -> bool:
    return re.fullmatch(r"[A-Za-z0-9]{16,128}", value) is not None


class AMapJSProxy:
    def __init__(self, js_key: str, security_code: str, origin: str, *,
                 resolver=_system_resolver, transport: httpx.AsyncBaseTransport | None = None):
        self._key = js_key
        self._code = security_code
        self._origin = origin
        self._resolver = resolver
        self._proxy = upstream_proxy()
        self._transport = transport if transport is not None else amap_transport(self._proxy, 12)
        self._active = 0

    async def aclose(self):
        await self._transport.aclose()

    async def get(self, path: str, params: Iterable[tuple[str, str]]) -> tuple[bytes, str]:
        host = _UPSTREAMS.get(path)
        if host is None:
            raise PortError(404, ErrorCode.NOT_FOUND, "高德代理路径不可用。")
        selected = {}
        allowed = _INIT_PARAMS if path == _INIT_PATH else _PARAMS
        for name, value in params:
            if path == _INIT_PATH and name == "appname":
                value = self._origin
            pattern = r"[A-Za-z0-9_.$~,:+/=-]*" if path == _INIT_PATH else r"[A-Za-z0-9_.~,:+-]*"
            if path == _INIT_PATH and name == "resolution":
                pattern = r"[0-9]{1,5}[*x][0-9]{1,5}"
            if (name not in allowed or name in selected or len(value) > 256
                    or re.fullmatch(pattern, value) is None):
                raise PortError(400, ErrorCode.INVALID_ARGUMENTS, "高德代理参数无效。")
            if name == "key" and value != self._key:
                raise PortError(403, ErrorCode.PERMISSION_DENIED, "高德 JS Key 不匹配。")
            selected[name] = value
        callback = selected.pop("callback", None)
        if callback and re.fullmatch(r"[$A-Za-z_][$A-Za-z_0-9]*(?:\.[$A-Za-z_][$A-Za-z_0-9]*)*", callback) is None:
            raise PortError(400, ErrorCode.INVALID_ARGUMENTS, "高德地图回调无效。")
        selected.update(key=self._key, jscode=self._code)
        if self._active >= 12:
            raise PortError(429, ErrorCode.QUOTA_EXCEEDED, "高德底图请求过多。")
        self._active += 1
        try:
            async with asyncio.timeout(6):
                addresses = tuple(_public_address(value) for value in await self._resolver(host))
                if not addresses:
                    raise ValueError("No public addresses")
                address = next((value for value in addresses if value.version == 4), addresses[0])
                request = httpx.Request(
                    "GET", httpx.URL(scheme="https", host=host if self._proxy else str(address), path=path), params=selected,
                    headers={"Host": host, "Accept-Encoding": "identity", "Referer": self._origin + "/"},
                    extensions={"sni_hostname": host, "trace": _redact_transport_trace},
                )
                response = await self._transport.handle_async_request(request)
                try:
                    body, mime = await self._body(response)
                    if path == _INIT_PATH:
                        # The SDK bootstrap sometimes labels its JSON as octet-stream.
                        if mime not in {"application/json", "application/octet-stream"}:
                            raise ValueError("Unexpected AMap bootstrap type")
                        payload = json.loads(body)
                        if not isinstance(payload, dict):
                            raise ValueError("Unexpected AMap bootstrap body")
                        encoded = json.dumps(payload, ensure_ascii=True, allow_nan=False).replace("<", r"\u003c")
                        if self._code in encoded:
                            raise ValueError("Unsafe AMap bootstrap")
                        if callback:
                            return f"{callback}({encoded});".encode("ascii"), "application/javascript"
                        return encoded.encode("ascii"), "application/json"
                    return body, mime
                finally:
                    await response.aclose()
        except (TimeoutError, httpx.TimeoutException):
            raise PortError(504, ErrorCode.PROVIDER_TIMEOUT, "高德底图服务超时。") from None
        except (ValueError, RecursionError, OSError, httpx.HTTPError):
            raise PortError(502, ErrorCode.PROVIDER_ERROR, "高德底图服务不可用。") from None
        finally:
            self._active -= 1

    async def _body(self, response: httpx.Response) -> tuple[bytes, str]:
        mime = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if (response.status_code != 200 or mime not in _MEDIA_TYPES
                or response.headers.get("content-encoding", "identity").lower() != "identity"):
            raise ValueError("Unexpected AMap response")
        body = bytearray(response.content if response.is_stream_consumed else b"")
        if not response.is_stream_consumed:
            async for chunk in response.aiter_raw():
                if len(body) + len(chunk) > _LIMIT:
                    raise ValueError("Oversize AMap response")
                body.extend(chunk)
        if not 0 < len(body) <= _LIMIT or self._code.encode("ascii") in body:
            raise ValueError("Unsafe AMap response")
        return bytes(body), mime
