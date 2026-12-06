"""Read and verify the reciprocal loopback configuration passed by the launcher."""

import asyncio
import os
import re
from dataclasses import dataclass

import httpx

from .contracts import Mode


@dataclass(frozen=True)
class DualMode:
    launch_id: str
    port: int
    peer_port: int
    peer_mode: Mode

    @classmethod
    def from_env(cls, mode: Mode) -> "DualMode | None":
        launch_id = os.getenv("DRIVEMIND_DUAL_ID", "")
        if mode not in {Mode.LIVE, Mode.CONTEST} or not re.fullmatch(r"[0-9a-f]{32}", launch_id):
            return None
        try:
            port = int(os.getenv("DRIVEMIND_DUAL_PORT", ""))
            peer_port = int(os.getenv("DRIVEMIND_DUAL_PEER_PORT", ""))
        except ValueError:
            return None
        if port == peer_port or not all(1024 <= value <= 65535 for value in (port, peer_port)):
            return None
        return cls(launch_id, port, peer_port, Mode.CONTEST if mode == Mode.LIVE else Mode.LIVE)

    async def peer_ready(self) -> bool:
        url = f"http://127.0.0.1:{self.peer_port}/api/v3/health"
        try:
            async with asyncio.timeout(1.5):
                async with httpx.AsyncClient(timeout=1.0, trust_env=False, follow_redirects=False) as client:
                    response = await client.get(url)
                    response.raise_for_status()
                    health = response.json()
            if not isinstance(health, dict):
                return False
            peer = health.get("dual_mode")
            return (
                health.get("status") == "ok" and health.get("mode") == self.peer_mode
                and isinstance(peer, dict) and peer.get("launch_id") == self.launch_id
                and peer.get("port") == self.peer_port and peer.get("peer_port") == self.port
            )
        except (httpx.HTTPError, TimeoutError, ValueError):
            return False
