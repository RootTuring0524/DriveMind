"""Reproduce TestClient teardown and probe graceful TCP WebSocket shutdown."""

import argparse
import asyncio
import concurrent.futures
import json
import socket
import traceback
from importlib.metadata import version
from uuid import uuid4

import uvicorn
from fastapi.testclient import TestClient
from websockets.asyncio.client import connect

from backend.main import create_app
from backend.providers.config import ModelConfig


def testclient_probe(rounds: int) -> None:
    app = create_app(ModelConfig())
    scoped_cancellations = 0
    unscoped_cancellations = 0

    async def observe_app(scope, receive, send):
        nonlocal scoped_cancellations, unscoped_cancellations
        try:
            await app(scope, receive, send)
        except asyncio.CancelledError as error:
            if scope["type"] == "websocket":
                if error.args and str(error.args[0]).startswith("Cancelled via cancel scope "):
                    scoped_cancellations += 1
                else:
                    unscoped_cancellations += 1
                    print(f"Untagged ASGI cancellation: {error!r}", flush=True)
                    traceback.print_exception(error)
            raise

    client_errors = 0
    leaked_subscriptions = 0
    with TestClient(observe_app, base_url="http://127.0.0.1") as client:
        for iteration in range(1, rounds + 1):
            session = str(uuid4())
            try:
                with client.websocket_connect("ws://127.0.0.1/ws/events") as stream:
                    initial = stream.receive_json()["state"]
                    absolute = client.post("/api/v1/chat", json={
                        "session_id": session, "message": "将主驾驶空调调到25度",
                    })
                    assert absolute.json()["success"]
                    assert stream.receive_json()["state"]["driver_temperature_c"] == 25
                    relative = client.post("/api/v1/chat", json={"session_id": session, "message": "再低两度"})
                    assert relative.json()["success"]
                    after = stream.receive_json()["state"]
                    assert after["version"] == initial["version"] + 2 and after["driver_temperature_c"] == 23
            except concurrent.futures.CancelledError as error:
                client_errors += 1
                print(f"Round {iteration}: TestClient CancelledError after the state assertions", flush=True)
                traceback.print_exception(error)
            leaked_subscriptions += bool(client.portal.call(lambda: app.state.services.simulator._subscribers))
    print(
        f"Rounds={rounds}, client errors={client_errors}, untagged ASGI cancellations={unscoped_cancellations}, "
        f"host-scoped ASGI cancellations={scoped_cancellations}, subscription leaks={leaked_subscriptions}"
    )
    assert not (client_errors or unscoped_cancellations or leaked_subscriptions)


async def uvicorn_probe() -> None:
    app = create_app(ModelConfig())
    original_tasks = asyncio.all_tasks()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(8)
        listener.setblocking(False)
        socket_url = f"ws://127.0.0.1:{listener.getsockname()[1]}/ws/events"
        server = uvicorn.Server(uvicorn.Config(app, lifespan="on", timeout_graceful_shutdown=5))
        server_task = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with asyncio.timeout(10):
                while not server.started:
                    await asyncio.sleep(0.01)
                simulator = app.state.services.simulator
                async with connect(socket_url) as stream:
                    assert json.loads(await stream.recv())["type"] == "vehicle_state"
                    assert len(simulator._subscribers) == 1
                    await stream.close(code=1000)
                    assert stream.close_code == 1000
                while simulator._subscribers:
                    await asyncio.sleep(0.01)
                print("TCP client close 1000: subscription released")

                async with connect(socket_url) as stream:
                    assert json.loads(await stream.recv())["type"] == "vehicle_state"
                    assert len(simulator._subscribers) == 1
                    server.should_exit = True
                    await stream.wait_closed()
                    assert stream.close_code in {1001, 1012}
                    print(f"Active client during server shutdown: close code {stream.close_code}")
                await server_task
                assert not simulator._subscribers
                assert not (asyncio.all_tasks() - original_tasks)
                print("Uvicorn shutdown complete: no remaining subscription or asyncio task")
        finally:
            server.should_exit = True
            async with asyncio.timeout(10):
                await server_task


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("testclient", "uvicorn"))
    parser.add_argument("--rounds", type=int, default=500)
    arguments = parser.parse_args()
    print(f"FastAPI {version('fastapi')}, Starlette {version('starlette')}, AnyIO {version('anyio')}")
    if arguments.mode == "testclient":
        testclient_probe(arguments.rounds)
    else:
        asyncio.run(uvicorn_probe())
