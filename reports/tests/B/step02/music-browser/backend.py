import asyncio
from base64 import b64encode
import json
from pathlib import Path
import sys
from uuid import UUID

sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
from backend.services.music import MusicService
from backend.services.music_catalog import SyntheticMusicProvider
from contracts.v2.music import MusicControlRequest, MusicPlayerReceipt, MusicSubscribe


async def main():
    service = MusicService(SyntheticMusicProvider())
    for line in sys.stdin:
        request = json.loads(line)
        operation = request["op"]
        try:
            match operation:
                case "bind":
                    subscription = MusicSubscribe.model_validate(request["payload"])
                    result = (await service.bind_player(subscription)).model_dump(mode="json")
                case "state":
                    result = (await service.state(UUID(request["session_id"]))).model_dump(mode="json")
                case "dispatch":
                    command = MusicControlRequest.model_validate(request["payload"])
                    result = (await service.dispatch(command)).model_dump(mode="json")
                case "asset":
                    clip = await service.asset(UUID(request["session_id"]), request["asset_id"], player_id=UUID(request["player_id"]))
                    result = {"mime": clip.asset.mime_type, "base64": b64encode(clip.content).decode()}
                case "receipt":
                    receipt = MusicPlayerReceipt.model_validate(request["payload"])
                    result = (await service.record_receipt(receipt)).model_dump(mode="json")
                case _:
                    raise AssertionError(f"Unexpected internal operation: {operation}")
            print(json.dumps({"result": result}), flush=True)
        except Exception as exc:
            print(json.dumps({"code": str(getattr(exc, "code", "harness_error")), "message": str(exc)}), flush=True)


asyncio.run(main())
