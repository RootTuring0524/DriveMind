"""Only the trusted Runtime host may register an immutable spoken reply."""
import asyncio
from dataclasses import dataclass
from datetime import timedelta
from time import monotonic
from uuid import UUID

from backend.api.v2_ports import PortError
from backend.speech.provider import AudioClip, Synthesizer
from contracts.schemas import utc_now
from contracts.v2.core import ErrorCode
from contracts.v2.events import PlaybackControl, PlaybackReceipt, SpokenReply


def playback_error(status: int, message: str) -> PortError:
    return PortError(status, ErrorCode.PLAYBACK_ERROR, message)


@dataclass(slots=True)
class Playback:
    reply: SpokenReply
    expires_at: float
    receipt: PlaybackReceipt | None = None
    control: str | None = None
    synthesis: asyncio.Task[AudioClip] | None = None
    delivered: bool = False


class PlaybackLedger:
    def __init__(self, synthesizer: Synthesizer | None = None):
        self.synthesizer = synthesizer
        self._issued: dict[tuple[UUID, UUID], Playback] = {}

    @staticmethod
    def _remember(records, key, value):
        records[key] = value
        records.move_to_end(key)
        if len(records) > 256:
            records.popitem(last=False)

    def issue_playback(self, session_id: UUID, reply: SpokenReply) -> None:
        self._expire()
        key = session_id, reply.playback_id
        if key in self._issued:
            raise playback_error(409, "播报任务已登记。")
        if len(self._issued) >= 256:
            raise playback_error(503, "播报登记暂不可用。")
        self._issued[key] = Playback(reply, monotonic() + 120)

    def _expire(self):
        for key, task in tuple(self._issued.items()):
            if task.expires_at <= monotonic():
                if task.synthesis is not None:
                    task.synthesis.cancel()
                del self._issued[key]

    def _get(self, session_id: UUID, playback_id: UUID):
        self._expire()
        task = self._issued.get((session_id, playback_id))
        if task is None:
            raise playback_error(403, "播报任务未登记、已过期或不属于当前会话。")
        return task

    @staticmethod
    def _terminal(task: Playback):
        return task.receipt is not None and task.receipt.status != "started"

    async def control_playback(self, request: PlaybackControl):
        task = self._get(request.session_id, request.playback_id)
        expected = "stopped" if request.action == "stop" else "interrupted"
        if (self._terminal(task) and task.receipt.status != expected) or task.control not in {None, request.action}:
            raise playback_error(409, "播报任务已经结束。")
        task.control = request.action
        if task.synthesis is not None:
            task.synthesis.cancel()

    async def record_playback(self, receipt: PlaybackReceipt):
        task = self._get(receipt.session_id, receipt.playback_id)
        previous = task.receipt
        if abs(receipt.timestamp - utc_now()) > timedelta(minutes=2) or (
            previous is not None and receipt.timestamp < previous.timestamp
        ):
            raise playback_error(409, "播报回执已过期。")
        if receipt.sequence != (0 if previous is None else previous.sequence + 1) or self._terminal(task):
            raise playback_error(409, "播报回执顺序无效。")
        if (receipt.status == "started" and previous is not None) or (receipt.status == "completed" and previous is None):
            raise playback_error(409, "播报回执顺序无效。")
        if task.control and receipt.status != ("stopped" if task.control == "stop" else "interrupted"):
            raise playback_error(409, "播报已停止。")
        if receipt.status in {"started", "completed"} and self.synthesizer is not None and not task.delivered:
            raise playback_error(409, "尚未交付云播报音频。")
        # Store only normalized error details, not raw browser or provider text.
        if receipt.error is not None:
            receipt = receipt.model_copy(update={"error": playback_error(409, "播放器报告播报失败。").error})
        task.receipt = receipt
        if receipt.status in {"stopped", "interrupted"}:
            task.control = "stop" if receipt.status == "stopped" else "interrupt"
            if task.synthesis is not None:
                task.synthesis.cancel()

    async def synthesize_playback(self, session_id: UUID, playback_id: UUID) -> AudioClip:
        task = self._get(session_id, playback_id)
        if self.synthesizer is None:
            raise playback_error(503, "尚未配置云播报。")
        if task.control or self._terminal(task) or task.delivered or task.synthesis is not None:
            raise playback_error(409, "此播报任务不可交付音频。")
        if sum(item.synthesis is not None for item in self._issued.values()) >= 8:
            raise playback_error(503, "云播报繁忙。")
        task.synthesis = asyncio.create_task(self.synthesizer.synthesize(task.reply.spoken_text))
        try:
            audio = await task.synthesis
            if task.control or self._terminal(task) or task.expires_at <= monotonic():
                raise playback_error(409, "播报任务已经结束。")
            task.delivered = True
            return audio
        except asyncio.CancelledError:
            if task.control or task.expires_at <= monotonic():
                raise playback_error(409, "云播报已停止或过期。") from None
            raise
        except TimeoutError:
            raise playback_error(504, "云播报超时。") from None
        except (ValueError, OSError):
            raise playback_error(502, "云播报失败。") from None
        finally:
            task.synthesis = None

    def revoke_playback(self, session_id: UUID) -> list[asyncio.Task[AudioClip]]:
        active = []
        for key, item in tuple(self._issued.items()):
            if key[0] == session_id:
                item.control = "interrupt"
                if item.synthesis is not None:
                    item.synthesis.cancel()
                    active.append(item.synthesis)
                del self._issued[key]
        return active

    async def close_playback(self):
        active = [item.synthesis for item in self._issued.values() if item.synthesis is not None]
        for task in active:
            task.cancel()
        await asyncio.gather(*active, return_exceptions=True)
        self._issued.clear()
