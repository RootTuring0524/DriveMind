import asyncio
from contextlib import AsyncExitStack
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from typing import Annotated
from uuid import UUID

from anyio import CancelScope, create_task_group
from fastapi import APIRouter, Depends, FastAPI, Path, Query, Request, Response, WebSocket
from fastapi.responses import JSONResponse
from pydantic import TypeAdapter, ValidationError
from starlette.websockets import WebSocketDisconnect

from backend.api.v2_ports import EventHub, PortError, required
from contracts.schemas import Identifier
from contracts.v2.core import ErrorCode
from contracts.v2.events import (
    MAX_AUDIO_BYTES, AudioUpload, CancelRecording, ClientEvent, MediaEvent, PlaybackControl, PlaybackReceipt,
    SpeechEvent, VehicleEvent, VehicleSubscribe,
)
from contracts.v2.music import MusicControlRequest, MusicDispatch, MusicMime, MusicPlayerReceipt, MusicPlayerState, MusicSubscribe
from contracts.v2.schemas import ChatRequest, ChatResponse, EvaluationRequest, EvaluationResponse, EvaluationQuery
from contracts.v2.tools import ToolSucceeded
from contracts.v2.vehicle import VehicleCursor, VehicleHistory, VehicleSnapshot

CLIENT_EVENT = TypeAdapter(ClientEvent)
MUSIC_MIME = TypeAdapter(MusicMime)
MAX_CONTROL_BYTES = 64 * 1024
MAX_MULTIPART_BYTES = MAX_AUDIO_BYTES + 32 * 1024


def application(request: Request):
    return request.app.state.v2


def handle_port_error(_request, exc: PortError) -> JSONResponse:
    return JSONResponse(exc.error.model_dump(mode="json"), status_code=exc.status)


async def audio_upload(request: Request) -> tuple[AudioUpload, bytes]:
    content_type = request.headers.get("content-type", "")
    if not content_type.lower().startswith("multipart/form-data;") or not content_type.isascii() or any(
        character in content_type for character in "\r\n"
    ):
        raise PortError(400, ErrorCode.AUDIO_UNSUPPORTED, "需要带音频和元数据的 multipart 请求。")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_MULTIPART_BYTES:
            raise PortError(413, ErrorCode.AUDIO_TOO_LARGE, "录音超过允许的大小。")
        body.extend(chunk)
    try:
        message = BytesParser(policy=policy.default).parsebytes(
            b"Content-Type: " + content_type.encode("ascii") + b"\r\n\r\n" + body,
        )
        if message.defects or not message.is_multipart():
            raise ValueError("invalid multipart envelope")
        parts = {}
        for part in message.iter_parts():
            if part.defects or part.is_multipart() or part.get_content_disposition() != "form-data":
                raise ValueError("invalid multipart content")
            name = part.get_param("name", header="content-disposition")
            if name in parts or name not in {"metadata", "audio"} or part.get("Content-Transfer-Encoding"):
                raise ValueError("unexpected or duplicate multipart form part")
            parts[name] = part
        payload = parts["metadata"].get_payload(decode=True)
        if len(payload) > 4096:
            raise ValueError("metadata is too large")
        metadata = AudioUpload.model_validate_json(payload)
        audio = parts["audio"].get_payload(decode=True)
        if len(audio) > MAX_AUDIO_BYTES:
            raise PortError(413, ErrorCode.AUDIO_TOO_LARGE, "录音超过允许的大小。")
        if metadata.mime_type != parts["audio"].get_content_type() or len(audio) != metadata.size_bytes:
            raise ValueError("audio length or MIME mismatch")
    except (AttributeError, KeyError, ValueError, TypeError, RecursionError):
        raise PortError(400, ErrorCode.AUDIO_UNSUPPORTED, "录音元数据或音频内容无效。") from None
    return metadata, audio


async def _vehicle(reader, reason) -> VehicleEvent:
    state = VehicleSnapshot.model_validate((await reader.snapshot()).model_dump())
    return VehicleEvent(type="vehicle_state", reason=reason, timestamp=datetime.now(timezone.utc), state=state)


async def _socket_receive(socket: WebSocket, runtime, session_id: UUID | None, output: asyncio.Queue) -> None:
    while True:
        raw = await socket.receive_text()
        if len(raw.encode("utf-8")) > MAX_CONTROL_BYTES:
            raise ValueError("Client event is too large.")
        message = CLIENT_EVENT.validate_json(raw)
        if isinstance(message, VehicleSubscribe):
            snapshot = await _vehicle(required(runtime.ports.vehicle), "reconnect" if message.after else "initial")
            EventHub.enqueue(output, snapshot)
            continue
        if session_id is None or message.session_id != session_id:
            raise ValueError("Wrong session for client event.")
        if isinstance(message, MusicSubscribe):
            await required(runtime.ports.bind_player)(session_id, message.player_id)
        elif isinstance(message, MusicPlayerReceipt):
            state = await required(runtime.ports.music).record_receipt(message)
            if state.session_id != session_id or state.last_receipt != message:
                raise ValueError("Acknowledged playback does not match the client event.")
            runtime.events.publish(session_id, MediaEvent(
                **state.model_dump(), type="media_playback", timestamp=datetime.now(timezone.utc),
            ))
        elif isinstance(message, PlaybackReceipt):
            await required(runtime.ports.speech).service.record_playback(message)


def install_v2(app: FastAPI, allowed_origin) -> None:
    router = APIRouter(prefix="/api/v2")
    app.add_exception_handler(PortError, handle_port_error)

    @router.post("/chat")
    async def chat(body: ChatRequest, service=Depends(application)) -> ChatResponse:
        return await service.runtime.query(body)

    @router.get("/vehicle/state")
    async def state(service=Depends(application)) -> VehicleSnapshot:
        return await required(service.ports.vehicle).snapshot()

    @router.get("/vehicle/history")
    async def history(
        stream_id: UUID, after_version: Annotated[int, Query(ge=0)],
        limit: Annotated[int, Query(ge=1, le=100)] = 20, service=Depends(application),
    ) -> VehicleHistory:
        reader = required(service.ports.vehicle)
        current = await reader.snapshot()
        if current.stream_id != stream_id:
            raise PortError(409, ErrorCode.VEHICLE_STREAM_CHANGED, "请以当前车辆状态流重新同步。")
        if after_version > current.version:
            raise PortError(409, ErrorCode.HISTORY_CURSOR_EXPIRED, "该车辆游标不可用。")
        return await reader.history(VehicleCursor(stream_id=stream_id, version=after_version), limit)

    @router.get("/music/state")
    async def music_state(session_id: UUID, service=Depends(application)) -> MusicPlayerState:
        state = await required(service.ports.music).state(session_id)
        if state.session_id != session_id:
            raise PortError(403, ErrorCode.PERMISSION_DENIED, "音乐状态与会话不匹配。")
        return state

    @router.post("/music/control", status_code=202)
    async def music_control(body: MusicControlRequest, service=Depends(application)) -> MusicDispatch:
        required(service.ports.music)
        response = await service.runtime.dispatch_music(body)
        if response.execution:
            outcome = response.execution.outcomes[0]
            if isinstance(outcome, ToolSucceeded) and isinstance(outcome.result, MusicDispatch):
                return outcome.result
        code = response.error.code if response.error else ErrorCode.TOOL_FAILURE
        http = 403 if code in {ErrorCode.PERMISSION_DENIED, ErrorCode.CONFIRMATION_REQUIRED} else (
            503 if code in {ErrorCode.TOOL_UNAVAILABLE, ErrorCode.INVALID_PLAN} else 409
        )
        raise PortError(http, code, response.reply)

    @router.get("/music/assets/{asset_id}", response_class=Response)
    async def music_asset(asset_id: Annotated[Identifier, Path()], session_id: UUID, service=Depends(application)):
        asset = await required(service.ports.music_asset)(session_id, asset_id)
        if asset is None:
            raise PortError(404, ErrorCode.NOT_FOUND, "该会话无法访问此音频。")
        mime, data = asset
        try:
            MUSIC_MIME.validate_python(mime)
        except ValidationError:
            raise PortError(503, ErrorCode.TOOL_UNAVAILABLE, "音频格式不受支持。") from None
        return Response(data, media_type=mime, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    @router.post("/speech/transcriptions")
    async def transcribe(request: Request, service=Depends(application)) -> SpeechEvent:
        speech = required(service.ports.speech)
        metadata, audio = await audio_upload(request)
        await speech.verify(metadata, audio)
        result = await speech.service.transcribe(metadata, audio)
        if (result.session_id, result.recording_id) != (metadata.session_id, metadata.recording_id):
            raise PortError(503, ErrorCode.ASR_ERROR, "转写结果无法绑定到当前录音。")
        service.events.publish(metadata.session_id, result)
        return result

    @router.post("/speech/transcriptions/cancel")
    async def cancel_transcription(body: CancelRecording, service=Depends(application)) -> SpeechEvent:
        result = await required(service.ports.speech).service.cancel(body)
        if (result.session_id, result.recording_id, result.status) != (body.session_id, body.recording_id, "cancelled"):
            raise PortError(503, ErrorCode.ASR_ERROR, "取消结果无法绑定到当前录音。")
        service.events.publish(body.session_id, result)
        return result

    @router.post("/speech/playback/control", status_code=204, response_class=Response)
    async def control_playback(body: PlaybackControl, service=Depends(application)) -> Response:
        await required(service.ports.speech).service.control_playback(body)
        return Response(status_code=204)

    @router.post("/evaluation")
    async def evaluate(body: EvaluationRequest, service=Depends(application)) -> EvaluationResponse:
        if isinstance(body, EvaluationQuery):
            return await service.evaluation.query(body)
        return await service.evaluation.reset(body)

    app.include_router(router)

    @app.websocket("/ws/v2/events")
    async def events(socket: WebSocket) -> None:
        if not allowed_origin(socket.headers.get("origin"), socket.headers.get("host", "")):
            await socket.close(code=1008)
            return
        raw = socket.query_params.get("session_id")
        try:
            session_id = UUID(raw) if raw is not None else None
        except ValueError:
            await socket.close(code=1008)
            return
        service = socket.app.state.v2
        stack = AsyncExitStack()
        await socket.accept()
        rejected = False
        try:
            output = await stack.enter_async_context(service.events.subscribe(session_id))
            feed = None
            if service.ports.vehicle_updates is not None:
                feed = await stack.enter_async_context(service.ports.vehicle_updates())
            if service.ports.vehicle is not None:
                EventHub.enqueue(output, await _vehicle(service.ports.vehicle, "initial"))
            async with create_task_group() as connection:
                async def send() -> None:
                    cursor = None
                    try:
                        while True:
                            event = await output.get()
                            if isinstance(event, VehicleEvent):
                                next_cursor = event.state.cursor
                                if cursor is not None and event.reason == "update" and (
                                    next_cursor.stream_id != cursor.stream_id or next_cursor.version <= cursor.version
                                ):
                                    continue
                                cursor = next_cursor
                            await socket.send_json(event.model_dump(mode="json"))
                    except (WebSocketDisconnect, OSError):
                        connection.cancel_scope.cancel()

                async def relay_vehicle() -> None:
                    while True:
                        EventHub.enqueue(output, await feed.get())

                connection.start_soon(send)
                if feed is not None:
                    connection.start_soon(relay_vehicle)
                try:
                    await _socket_receive(socket, service, session_id, output)
                except (WebSocketDisconnect, OSError):
                    pass
                except (ValidationError, ValueError, KeyError, PortError):
                    rejected = True
                finally:
                    connection.cancel_scope.cancel()
            if rejected:
                await socket.close(code=1008)
        except (WebSocketDisconnect, OSError):
            return
        finally:
            with CancelScope(shield=True):
                await stack.aclose()
