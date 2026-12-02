import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.providers.config import ModelConfig
from contracts.enums import ModelMode


@pytest.mark.parametrize("deny", [False, True])
def test_local_compatible_http_plan_drives_real_guard_and_simulator(deny):
    # Only the upstream LLM is a test double. Runtime, DriveGuard and Simulator are real.
    model_calls = [
        ("set_driver_temperature", {"temperature_c": 26}),
        ("set_media_playback", {"playing": True}),
    ]
    if deny:
        model_calls.insert(1, ("set_driver_temperature", {"temperature_c": 100}))
    bodies = []

    class ProviderHandler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            bodies.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            body = json.dumps({"choices": [{"message": {"role": "assistant", "tool_calls": [
                {"type": "function", "id": f"call_{index}", "function": {
                    "name": name, "arguments": json.dumps(arguments),
                }} for index, (name, arguments) in enumerate(model_calls)
            ]}}], "usage": {"prompt_tokens": 20, "completion_tokens": 12}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1", 0), ProviderHandler) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            config = ModelConfig(ModelMode.OPENAI_COMPATIBLE, "local-test-adapter",
                                 f"http://127.0.0.1:{server.server_port}/v1", "test-only")
            with TestClient(create_app(config), base_url="http://127.0.0.1") as client:
                session = str(uuid4())
                before = client.get("/api/v1/vehicle/state").json()
                response = client.post("/api/v1/chat", json={"session_id": session, "message": "请按顺序执行测试计划"})
                assert response.status_code == 200
                result = response.json()
                after = client.get("/api/v1/vehicle/state").json()
                traces = client.get("/api/v1/traces", params={"session_id": session}).json()
        finally:
            server.shutdown()
            worker.join()

    assert len(bodies) == 1 and bodies[0][0] == "/v1/chat/completions"
    context = json.loads(bodies[0][1]["messages"][1]["content"])
    assert set(context) == {"message", "ui_context", "context"}
    assert result["model"] == "openai_compatible"
    assert result["status"] == ("partial" if deny else "success")
    assert result["success"] is not deny
    assert [event["stage"] for event in traces] == ["model", "tool", "tool", "request"]
    assert traces[0]["prompt_tokens"] == 20 and traces[0]["completion_tokens"] == 12
    assert [event["decision"] for event in traces[1:3]] == ["ALLOW", "DENY" if deny else "ALLOW"]
    assert [event["call_id"] for event in traces[1:3]] == [step["call_id"] for step in result["outcomes"][:2]]
    assert [event["step_index"] for event in traces[1:3]] == [0, 1]
    assert result["tool_result"] == result["outcomes"][1]["result"]
    assert after["driver_temperature_c"] == 26
    assert after["media_playing"] is not deny
    assert after["version"] == before["version"] + (1 if deny else 2)
    if deny:
        assert result["outcomes"][2]["status"] == "skipped"
        assert result["outcomes"][2]["error"]["code"] == "prior_step_failed"
        assert result["error"]["code"] == "invalid_arguments"
