"""Bounded playback receipt tracking for browser-native text-to-speech."""
from collections import OrderedDict

from backend.api.v2_ports import PortError
from contracts.v2.core import ErrorCode
from contracts.v2.events import PlaybackControl, PlaybackReceipt


class PlaybackLedger:
    def __init__(self):
        self.receipts = OrderedDict()
        self.controls = OrderedDict()

    @staticmethod
    def _remember(records, key, value):
        records[key] = value
        records.move_to_end(key)
        if len(records) > 256:
            records.popitem(last=False)

    async def control_playback(self, request: PlaybackControl):
        self._remember(self.controls, (request.session_id, request.playback_id), request.action)

    async def record_playback(self, receipt: PlaybackReceipt):
        key = receipt.session_id, receipt.playback_id
        previous = self.receipts.get(key)
        if previous is not None and receipt.sequence <= previous.sequence:
            raise PortError(409, ErrorCode.PLAYBACK_ERROR, "播报回执已过期。")
        if (receipt.status == "completed" and (previous is None or previous.status != "started")) or (
            previous is not None and previous.status != "started"
        ):
            raise PortError(409, ErrorCode.PLAYBACK_ERROR, "播报回执顺序无效。")
        self._remember(self.receipts, key, receipt)
