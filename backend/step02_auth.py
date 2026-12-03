"""Host-issued browser grants and per-tab sessions for the Step 2 cockpit."""
from dataclasses import dataclass, field
from hashlib import sha256
from secrets import compare_digest, token_urlsafe
from time import monotonic
from uuid import UUID, uuid4

from starlette.requests import HTTPConnection

from backend.agent.runtime_v2 import Principal
from backend.api.v2_ports import AccessScope, PortError
from contracts.v2.context import ActorRole
from contracts.v2.core import ErrorCode, RunMode
from contracts.v2.tools import Permission

LOGIN_AGE = 8 * 3600
TOKEN_COOKIE = "drivemind_step02"
_DRIVER_ONLY = {"evaluation_query", "evaluation_reset", "music_control", "music_subscribe", "music_receipt"}
_READ_ONLY = frozenset({Permission.VEHICLE_READ, Permission.INFORMATION_READ,
                        Permission.NAVIGATION_READ, Permission.ENERGY_READ})


def denied() -> PortError:
    return PortError(403, ErrorCode.PERMISSION_DENIED, "当前身份未获会话或操作权限。")


def digest(value: str) -> bytes:
    return sha256(value.encode("utf-8")).digest()


@dataclass(slots=True)
class Login:
    principal: Principal
    expires: float
    sessions: set[UUID] = field(default_factory=set)


class CockpitIdentity:
    def __init__(self, operator: str, observer: str, mode: RunMode):
        self._operator = digest(operator)
        self._observer = digest(observer) if observer else None
        self._mode = mode
        self._logins: dict[str, Login] = {}

    def current(self, connection: HTTPConnection) -> Login | None:
        login = self._logins.get(connection.cookies.get(TOKEN_COOKIE, ""))
        return login if login is not None and login.expires > monotonic() else None

    def require(self, connection: HTTPConnection) -> Login:
        login = self.current(connection)
        if login is None:
            raise denied()
        return login

    def begin(self, credential: str) -> str:
        hashed = digest(credential)
        if compare_digest(hashed, self._operator):
            principal = Principal()
            if self._mode == RunMode.LIVE:
                principal = Principal(permissions=principal.permissions - {Permission.MUSIC_READ, Permission.MUSIC_CONTROL})
        elif self._observer is not None and compare_digest(hashed, self._observer):
            principal = Principal(role=ActorRole.PASSENGER, permissions=_READ_ONLY)
        else:
            raise denied()
        if len(self._logins) >= 32:
            raise PortError(429, ErrorCode.QUOTA_EXCEEDED, "登录会话已满。")
        opaque = token_urlsafe(32)
        self._logins[opaque] = Login(principal, monotonic() + LOGIN_AGE)
        return opaque

    def issue(self, connection: HTTPConnection) -> UUID:
        login = self.require(connection)
        if len(login.sessions) >= 32 or sum(len(item.sessions) for item in self._logins.values()) >= 128:
            raise PortError(429, ErrorCode.QUOTA_EXCEEDED, "座舱会话已满。")
        session = uuid4()
        login.sessions.add(session)
        return session

    def expire(self) -> set[UUID]:
        sessions = set()
        for key, item in tuple(self._logins.items()):
            if item.expires <= monotonic():
                sessions.update(self._logins.pop(key).sessions)
        return sessions

    def logout(self, connection: HTTPConnection) -> set[UUID]:
        login = self._logins.pop(connection.cookies.get(TOKEN_COOKIE, ""), None)
        return login.sessions if login is not None else set()

    async def authorize(self, connection: HTTPConnection, scope: AccessScope) -> Principal | None:
        login = self.require(connection)
        if (scope.session_id is None and scope.operation != "vehicle_read"
                or scope.session_id is not None and scope.session_id not in login.sessions
                or scope.operation in _DRIVER_ONLY and login.principal.role != ActorRole.DRIVER):
            return None
        return login.principal
