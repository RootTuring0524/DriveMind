from fastapi import Request

from backend.bootstrap import Services
from contracts.enums import Permission


def services(request: Request) -> Services:
    return request.app.state.services


def local_simulator_permissions() -> frozenset[Permission]:
    """The local demo principal is scoped to the virtual simulator."""
    return frozenset({Permission.READ, Permission.CONTROL})
