import asyncio
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from uuid import uuid4

import httpx

from backend.providers.config import ModelConfig
from backend.providers.factory import create_gateway
from backend.tools.registry import Registry
from contracts.enums import ModelMode
from contracts.schemas import ModelRequest


def test_real_http_openai_compatible_contract_and_health_probe():
    requests = []

    class MockHTTPHandler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, self.headers.get("Authorization"), body))
            message = {"role": "assistant"}
            if "tools" in body:
                message["tool_calls"] = [{
                    "type": "function",
                    "function": {"name": "set_driver_temperature", "arguments": '{"temperature_c":26}'},
                }]
            payload = json.dumps({
                "choices": [{"message": message}], "usage": {"prompt_tokens": 14, "completion_tokens": 4},
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), MockHTTPHandler) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()

        async def exercise():
            config = ModelConfig(
                ModelMode.OPENAI_COMPATIBLE, "local-model", f"http://127.0.0.1:{server.server_port}/v1", "fake-test-key",
            )
            async with httpx.AsyncClient() as client:
                gateway = create_gateway(config, client)
                result = await gateway.generate(ModelRequest(
                    request_id=uuid4(), session_id=uuid4(), message="调到26度", tools=Registry().list(),
                ))
                probe = await gateway.check_connectivity()
                return result, probe

        try:
            result, probe = asyncio.run(exercise())
        finally:
            server.shutdown()
            worker.join()

    path, authorization, body = requests[0]
    assert path == requests[1][0] == "/v1/chat/completions"
    assert authorization == "Bearer fake-test-key"
    assert body["tool_choice"] == "auto"
    assert body["messages"][1]["role"] == "user"
    driver = next(tool["function"] for tool in body["tools"] if tool["function"]["name"] == "set_driver_temperature")
    assert driver["parameters"]["properties"]["temperature_c"]["maximum"] == 30
    assert result.mode == ModelMode.OPENAI_COMPATIBLE
    assert result.plan.calls[0].arguments == {"temperature_c": 26}
    assert (result.prompt_tokens, result.completion_tokens) == (14, 4)
    assert probe.plan.calls == []
    assert "tools" not in requests[1][2]
