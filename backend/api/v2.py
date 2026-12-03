import asyncio
from contextlib import AsyncExitStack, suppress
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from ipaddress import ip_address
from typing import Annotated
from uuid import UUID

from anyio import CancelScope, create_task_group
from fastapi import APIRouter, Depends, FastAPI, Path, Query, Request, Response, WebSocket
from fastapi.responses import JSONResponse
from pydantic import TypeAdapter, ValidationError
from starlette.requests import HTTPConnection
from starlette.websockets import WebSocketDisconnect

from backend.agent.runtime_v2 import Principal
from backend.api.v2_ports import AccessScope, EventHub, PortError, required
from backend.services.errors import ServiceError
from contracts.schemas import Identifier
from contracts.v2.core import ErrorCode, RunMode
from contracts.v2.events import (
    MAX_AUDIO_BYTES, AudioUpload, CancelRecording, ClientEvent, MediaEvent, PlaybackControl, PlaybackReceipt,
    SpeechEvent, VehicleEvent, VehicleSubscribe,
)
from contracts.v2.music import MusicControlRequest, MusicDispatch, MusicMime, MusicPlayerReceipt, MusicPlayerState, MusicSubscribe
from contracts.v2.schemas import ChatRequest, ChatResponse, EvaluationRequest, EvaluationResponse, EvaluationQuery
from contracts.v2.tools import Permission, ToolSucceeded
from contracts.v2.vehicle import VehicleCursor, VehicleHistory, VehicleSnapshot

CLIENT_EVENT = TypeAdapter(ClientEvent)
MUSIC_MIME = TypeAdapter(MusicMime)
MAX_CONTROL_BYTES = 64 * 1024
MAX_PLAYBACK_BYTES = 2 * 1024 * 1024
MAX_MULTIPART_BYTES = MAX_AUDIO_BYTES + 32 * 1024
HISTORY_CONFLICTS = {ErrorCode.HISTORY_CURSOR_EXPIRED, ErrorCode.VEHICLE_STREAM_CHANGED}
PLAYER_REJECTIONS = {
    ErrorCode.PERMISSION_DENIED, ErrorCode.STATE_VERSION_CONFLICT, ErrorCode.PLAYBACK_ERROR,
    ErrorCode.WRITE_OUTCOME_UNKNOWN, ErrorCode.QUOTA_EXCEEDED,
}


def application(request: Request):
    return request.app.state.v2


def handle_port_error(_request, exc: PortError) -> JSONResponse:
    return JSONResponse(exc.error.model_dump(mode="json"), status_code=exc.status)


async def _authorize(service, connection: HTTPConnection, scope: AccessScope, permission: Permission | None = None) -> Principal:
    resolver = service.ports.authorize
    principal = None
    if resolver is not None:
        principal = await resolver(connection, scope)
    elif service.runtime.profile.mode != RunMode.LIVE and connection.client is not None:
        try:
            if ip_address(connection.client.host).is_loopback:
                principal = Principal()
        except ValueError:
            pass
    if not isinstance(principal, Principal) or (permission is not None and permission not in principal.permissions):
        raise PortError(403, ErrorCode.PERMISSION_DENIED, "当前连接未获所请求的权限。")
    return principal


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


async def until_disconnected(request: Request, operation):
    result = error = None
    async with create_task_group() as tasks:
        async def watch() -> None:
            while (await request.receive())["type"] != "http.disconnect":
                pass
            tasks.cancel_scope.cancel()

        tasks.start_soon(watch)
        try:
            result = await operation
        except PortError as exc:
            error = exc
        finally:
            tasks.cancel_scope.cancel()
    if error is not None:
        raise error
    return result


async def _vehicle(reader, reason) -> VehicleEvent:
    state = VehicleSnapshot.model_validate((await reader.snapshot()).model_dump())
    return VehicleEvent(type="vehicle_state", reason=reason, timestamp=datetime.now(timezone.utc), state=state)


async def _socket_receive(
    socket: WebSocket, runtime, session_id: UUID | None, output: asyncio.Queue, bindings: AsyncExitStack,
) -> None:
    player_id = None
    while True:
        raw = await socket.receive_text()
        if len(raw.encode("utf-8")) > MAX_CONTROL_BYTES:
            raise ValueError("Client event is too large.")
        message = CLIENT_EVENT.validate_json(raw)
        if isinstance(message, VehicleSubscribe):
            await _authorize(runtime, socket, AccessScope("vehicle_read", session_id), Permission.VEHICLE_READ)
            snapshot = await _vehicle(required(runtime.ports.vehicle), "reconnect" if message.after else "initial")
            EventHub.enqueue(output, snapshot)
            continue
        if session_id is None or message.session_id != session_id:
            raise ValueError("Wrong session for client event.")
        if isinstance(message, MusicSubscribe):
            await _authorize(runtime, socket, AccessScope("music_subscribe", session_id, player_id=message.player_id),
                             Permission.MUSIC_CONTROL)
            if player_id is not None:
                raise ValueError("This socket already owns a player binding.")
            with CancelScope(shield=True):
                await bindings.enter_async_context(runtime.ports.player_connection(message))
                player_id = message.player_id
        elif isinstance(message, MusicPlayerReceipt):
            await _authorize(runtime, socket, AccessScope(
                "music_receipt", session_id, message.target.playback_id, message.target.player_id,
            ), Permission.MUSIC_CONTROL)
            if player_id != message.target.player_id:
                raise ValueError("Receipt does not belong to this socket's player.")
            state = await required(runtime.ports.music).record_receipt(message)
            acknowledged = state.last_receipt
            # B may replace the untrusted error code and message. All other receipt fields must agree.
            if (state.session_id != session_id or acknowledged is None
                    or acknowledged.model_dump(exclude={"error"}) != message.model_dump(exclude={"error"})):
                raise ValueError("Acknowledged playback does not match the client event.")
            runtime.events.publish(session_id, MediaEvent(
                **state.model_dump(), type="media_playback", timestamp=datetime.now(timezone.utc),
            ))
        elif isinstance(message, PlaybackReceipt):
            await _authorize(runtime, socket, AccessScope("speech_playback_receipt", session_id, message.playback_id))
            await required(runtime.ports.speech).service.record_playback(message)


def install_v2(app: FastAPI, allowed_origin) -> None:
    router = APIRouter(prefix="/api/v2")
    app.add_exception_handler(PortError, handle_port_error)

    @router.post("/chat")
    async def chat(body: ChatRequest, request: Request, service=Depends(application)) -> ChatResponse:
        principal = await _authorize(service, request, AccessScope("chat", body.session_id, body.recording_id))
        speech = service.ports.speech
        if speech is not None and speech.consume_transcript is not None and body.recording_id is not None:
            speech.consume_transcript(body.session_id, body.recording_id)
        answer = await service.runtime.query(body, principal=principal)
        if speech is not None and speech.issue_playback is not None and answer.speech is not None:
            # A successful vehicle/tool turn remains successful if speech capacity runs out.
            try:
                speech.issue_playback(answer.session_id, answer.speech)
            except PortError as exc:
                if exc.status != 503:
                    raise
                answer = answer.model_copy(update={"speech": None})
        return answer

    @router.get("/vehicle/state")
    async def state(request: Request, service=Depends(application)) -> VehicleSnapshot:
        await _authorize(service, request, AccessScope("vehicle_read"), Permission.VEHICLE_READ)
        return await required(service.ports.vehicle).snapshot()

    @router.get("/vehicle/history")
    async def history(
        request: Request, stream_id: UUID, after_version: Annotated[int, Query(ge=0)],
        limit: Annotated[int, Query(ge=1, le=100)] = 20, service=Depends(application),
    ) -> VehicleHistory:
        await _authorize(service, request, AccessScope("vehicle_read", resource_id=stream_id), Permission.VEHICLE_READ)
        reader = required(service.ports.vehicle)
        try:
            current = await reader.snapshot()
            if current.stream_id != stream_id:
                raise PortError(409, ErrorCode.VEHICLE_STREAM_CHANGED, "请以当前车辆状态流重新同步。")
            if after_version > current.version:
                raise PortError(409, ErrorCode.HISTORY_CURSOR_EXPIRED, "该车辆游标不可用。")
            return await reader.history(VehicleCursor(stream_id=stream_id, version=after_version), limit)
        except ServiceError as exc:
            if exc.code not in HISTORY_CONFLICTS:
                raise
            raise PortError(409, exc.code, exc.message) from exc

    @router.get("/music/state")
    async def music_state(session_id: UUID, request: Request, service=Depends(application)) -> MusicPlayerState:
        await _authorize(service, request, AccessScope("music_read", session_id), Permission.MUSIC_READ)
        state = await required(service.ports.music).state(session_id)
        if state.session_id != session_id:
            raise PortError(403, ErrorCode.PERMISSION_DENIED, "音乐状态与会话不匹配。")
        return state

    @router.post("/music/control", status_code=202)
    async def music_control(body: MusicControlRequest, request: Request, service=Depends(application)) -> MusicDispatch:
        principal = await _authorize(service, request, AccessScope("music_control", body.session_id), Permission.MUSIC_CONTROL)
        required(service.ports.music)
        response = await service.runtime.dispatch_music(body, principal=principal)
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
    async def music_asset(asset_id: Annotated[Identifier, Path()], session_id: UUID, request: Request, service=Depends(application)):
        await _authorize(service, request, AccessScope("music_asset", session_id, asset_id), Permission.MUSIC_READ)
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
        scope = AccessScope("speech_transcribe", metadata.session_id, metadata.recording_id)
        await _authorize(service, request, scope)
        await speech.verify(metadata, audio)
        result = await until_disconnected(request, speech.service.transcribe(metadata, audio))
        if result is None:
            return Response(status_code=204)
        await _authorize(service, request, scope)
        if (result.session_id, result.recording_id) != (metadata.session_id, metadata.recording_id):
            raise PortError(503, ErrorCode.ASR_ERROR, "转写结果无法绑定到当前录音。")
        service.events.publish(metadata.session_id, result)
        return result

    @router.post("/speech/transcriptions/cancel")
    async def cancel_transcription(body: CancelRecording, request: Request, service=Depends(application)) -> SpeechEvent:
        await _authorize(service, request, AccessScope("speech_cancel", body.session_id, body.recording_id))
        result = await required(service.ports.speech).service.cancel(body)
        if (result.session_id, result.recording_id, result.status) != (body.session_id, body.recording_id, "cancelled"):
            raise PortError(503, ErrorCode.ASR_ERROR, "取消结果无法绑定到当前录音。")
        service.events.publish(body.session_id, result)
        return result

    @router.post("/speech/playback/control", status_code=204, response_class=Response)
    async def control_playback(body: PlaybackControl, request: Request, service=Depends(application)) -> Response:
        await _authorize(service, request, AccessScope("speech_playback_control", body.session_id, body.playback_id))
        await required(service.ports.speech).service.control_playback(body)
        return Response(status_code=204)

    @router.get("/speech/playback/{playback_id}/audio", response_class=Response, include_in_schema=False)
    async def playback_audio(playback_id: UUID, session_id: UUID, request: Request, service=Depends(application)):
        if request.query_params.multi_items() != [("session_id", request.query_params["session_id"])]:
            raise PortError(400, ErrorCode.INVALID_ARGUMENTS, "播报接口只接收一个会话标识。")
        scope = AccessScope("speech_playback_audio", session_id, playback_id)
        await _authorize(service, request, scope)
        speech = required(service.ports.speech)
        synthesize = required(speech.synthesize_playback)
        clip = await until_disconnected(request, synthesize(session_id, playback_id))
        if clip is None:
            return Response(status_code=204)
        await _authorize(service, request, scope)
        if clip.mime_type != "audio/mpeg" or not 0 < len(clip.audio) <= MAX_PLAYBACK_BYTES:
            raise PortError(502, ErrorCode.PLAYBACK_ERROR, "播报音频格式或大小无效。")
        return Response(clip.audio, media_type=clip.mime_type, headers={
            "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
        })

    @router.post("/evaluation")
    async def evaluate(body: EvaluationRequest, request: Request, service=Depends(application)) -> EvaluationResponse:
        if service.ports.isolated_evaluation and (service.runtime.profile.mode == RunMode.LIVE or body.sandbox is None):
            raise PortError(403, ErrorCode.PERMISSION_DENIED, "评测仅在非 live 的授权沙盒中运行。")
        if isinstance(body, EvaluationQuery):
            if service.ports.isolated_evaluation and body.input_source != "text":
                raise PortError(403, ErrorCode.PERMISSION_DENIED, "评测查询只接收文本。")
            sandbox_id = body.sandbox.sandbox_id if body.sandbox is not None else None
            principal = await _authorize(service, request, AccessScope("evaluation_query", body.session_id, sandbox_id))
            return await service.evaluation.query(body, principal=principal)
        await _authorize(service, request, AccessScope("evaluation_reset", body.sandbox.session_id, body.sandbox.sandbox_id))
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
        try:
            await _authorize(service, socket, AccessScope("events", session_id))
        except PortError:
            await socket.close(code=1008)
            return
        vehicle_access = False
        if service.ports.vehicle is not None:
            try:
                await _authorize(service, socket, AccessScope("vehicle_read", session_id), Permission.VEHICLE_READ)
            except PortError:
                pass
            else:
                vehicle_access = True
        stack = AsyncExitStack()
        await socket.accept()
        rejected = False
        try:
            output = await stack.enter_async_context(service.events.subscribe(session_id))
            feed = None
            if vehicle_access and service.ports.vehicle_updates is not None:
                feed = await stack.enter_async_context(service.ports.vehicle_updates())
            if vehicle_access:
                EventHub.enqueue(output, await _vehicle(service.ports.vehicle, "initial"))
            async with create_task_group() as connection:
                async def send() -> None:
                    nonlocal rejected
                    cursor = None
                    try:
                        while True:
                            event = await output.get()
                            if service.ports.authorize is not None:
                                permission = Permission.VEHICLE_READ if isinstance(event, VehicleEvent) else None
                                await _authorize(service, socket, AccessScope("events", session_id), permission)
                            if isinstance(event, VehicleEvent):
                                next_cursor = event.state.cursor
                                if cursor is not None and event.reason == "update" and (
                                    next_cursor.stream_id != cursor.stream_id or next_cursor.version <= cursor.version
                                ):
                                    continue
                                cursor = next_cursor
                            await socket.send_json(event.model_dump(mode="json"))
                    except PortError:
                        rejected = True
                        connection.cancel_scope.cancel()
                    except (WebSocketDisconnect, OSError):
                        connection.cancel_scope.cancel()

                async def relay_vehicle() -> None:
                    while True:
                        EventHub.enqueue(output, await feed.get())

                connection.start_soon(send)
                if feed is not None:
                    connection.start_soon(relay_vehicle)
                try:
                    await _socket_receive(socket, service, session_id, output, stack)
                except (WebSocketDisconnect, OSError):
                    pass
                except ServiceError as exc:
                    if exc.code not in PLAYER_REJECTIONS:
                        raise
                    rejected = True
                except (ValidationError, ValueError, KeyError, PortError):
                    rejected = True
                finally:
                    connection.cancel_scope.cancel()
        except (WebSocketDisconnect, OSError):
            return
        finally:
            with CancelScope(shield=True):
                await stack.aclose()
        if rejected:
            with suppress(WebSocketDisconnect, OSError):
                await socket.close(code=1008)
