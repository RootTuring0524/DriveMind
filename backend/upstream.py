"""Opt-in transport for operator-controlled public HTTPS egress."""

import os
import ssl
from urllib.parse import urlsplit

import httpx


def upstream_proxy() -> str | None:
    value = os.getenv("DRIVEMIND_UPSTREAM_HTTPS_PROXY", "").strip()
    if not value:
        return None
    try:
        url = urlsplit(value)
        if (
            url.scheme not in {"http", "https"} or not url.hostname or url.port == 0
            or url.path not in {"", "/"} or url.query or url.fragment
            or any(character.isspace() for character in value)
        ):
            raise ValueError
    except ValueError:
        raise ValueError("Invalid DRIVEMIND_UPSTREAM_HTTPS_PROXY configuration.") from None
    return value


def upstream_client() -> httpx.AsyncClient:
    proxy = upstream_proxy()
    return httpx.AsyncClient(
        follow_redirects=False, trust_env=False, proxy=proxy,
        verify=ssl.create_default_context() if proxy else True,
    )


def amap_transport(proxy: str | None, max_connections: int) -> httpx.AsyncHTTPTransport:
    return httpx.AsyncHTTPTransport(
        verify=ssl.create_default_context() if proxy else True,
        trust_env=False, proxy=proxy, retries=0,
        limits=httpx.Limits(
            max_connections=max_connections, max_keepalive_connections=max_connections if proxy else 0,
        ),
    )
