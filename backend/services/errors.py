"""Stable, public failures shared by business providers."""

from contracts.v2.core import ErrorCode


_PUBLIC_MESSAGES = {
    ErrorCode.INVALID_ARGUMENTS: "工具参数无效。",
    ErrorCode.TOOL_UNAVAILABLE: "当前服务不可用。",
    ErrorCode.PERMISSION_DENIED: "当前会话没有执行权限。",
    ErrorCode.CONFIRMATION_REQUIRED: "该操作需要先确认。",
    ErrorCode.STATE_VERSION_CONFLICT: "状态已变化，请先刷新当前状态。",
    ErrorCode.PROVIDER_TIMEOUT: "外部服务响应超时。",
    ErrorCode.PROVIDER_ERROR: "外部服务暂时不可用。",
    ErrorCode.QUOTA_EXCEEDED: "服务调用达到限额，请稍后再试。",
    ErrorCode.NOT_FOUND: "没有找到符合条件的结果。",
    ErrorCode.NO_ROUTE: "没有找到可用的驾车路线。",
    ErrorCode.LOCATION_UNAVAILABLE: "无法获取可用位置，请指定手动起点。",
    ErrorCode.CLARIFICATION_REQUIRED: "请明确指定地点或选择候选结果。",
    ErrorCode.VEHICLE_STREAM_CHANGED: "车辆状态流已更新，请重新读取当前快照。",
    ErrorCode.HISTORY_CURSOR_EXPIRED: "车辆历史游标已过期，请重新读取当前快照。",
    ErrorCode.TOOL_FAILURE: "工具执行失败。",
    ErrorCode.PLAYBACK_ERROR: "播放器操作未得到有效确认。",
    ErrorCode.WRITE_OUTCOME_UNKNOWN: "操作结果未知，请先确认当前状态。",
}


class ServiceError(Exception):
    """Carry a public code and message without copying provider error bodies."""

    def __init__(self, code: ErrorCode) -> None:
        self.code = code
        self.message = _PUBLIC_MESSAGES.get(code, "服务操作失败。")
        super().__init__(self.message)
