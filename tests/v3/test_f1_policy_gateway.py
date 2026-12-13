import asyncio
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import Domain, Mode, Plan, Step, ToolResult, TurnRequest, Wire
from drivemind.contracts_v4 import JourneyPlan, ProviderConfig
from drivemind.core.registry import Tool
from drivemind.services.model import ModelGateway
from evaluation_adapter.adapter import evaluate_turn

PROFILE = dict(provider="enterprise", protocol="openai_chat", model_id="private/model",
               base_url="https://judge.invalid/v1", key_ref="DRIVEMIND_MODEL_JUDGE_KEY",
               timeout_s=2, json_object=False)
APPROVED = {"enterprise": (PROFILE["base_url"], PROFILE["key_ref"])}


@pytest.fixture
def settings(tmp_path):
    return Settings(mode=Mode.CONTEST, ledger_path=tmp_path / "audit.jsonl",
                    deepseek_key=SecretStr("synthetic-original"), deepseek_model="original")


def gateway(settings, monkeypatch, handler):
    monkeypatch.setenv(PROFILE["key_ref"], "synthetic-compatible")
    return ModelGateway(ProviderConfig(**PROFILE), settings, approved=APPROVED, transport=httpx.MockTransport(handler))


@pytest.mark.parametrize("change", [
    {"base_url": "http://judge.invalid"}, {"base_url": "https://judge.invalid@other.invalid"},
    {"base_url": "https://judge.invalid?key=a"}, {"protocol": "deepseek"},
    {"key_ref": "DEEPSEEK_API_KEY"}, {"thinking": True}, {"key": "not-allowed"},
    {"timeout_s": 0}, {"key_ref": "AMAP_WEB_KEY"},
])
def test_invalid_profiles(change):
    with pytest.raises(ValidationError):
        ProviderConfig(**(PROFILE | change))


def test_binding_is_not_supplied_by_model(settings, monkeypatch):
    profile = ProviderConfig(**PROFILE)
    with pytest.raises(ValueError, match="Unapproved"):
        ModelGateway(profile, settings)
    monkeypatch.setenv(profile.key_ref, "synthetic-original")
    with pytest.raises(ValueError, match="reuse"):
        ModelGateway(profile, settings, approved=APPROVED)


def test_compatible_gateway_usage_redaction_no_switch(settings, monkeypatch):
    seen = []

    def transport(request):
        seen.append(request.url)
        assert str(request.url) == PROFILE["base_url"] + "/chat/completions"
        assert request.headers["authorization"] == "Bearer synthetic-compatible"
        body = json.loads(request.content)
        assert body["model"] == PROFILE["model_id"]
        assert "thinking" not in body and "response_format" not in body
        assert b"synthetic-" not in request.content
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"steps":[]}'}}],
                                         "usage": {"prompt_tokens": 32}})

    runtime = create_runtime(settings, planner=gateway(settings, monkeypatch, transport))
    turn = asyncio.run(runtime.turn(TurnRequest(query="查天气 synthetic-compatible synthetic-original")))
    assert len(seen) == turn.usage.llm_calls == 1 and turn.usage.input_tokens == 32
    assert turn.usage.output_tokens is None
    record = settings.ledger_path.read_text(encoding="utf-8")
    assert "synthetic-" not in record and json.loads(record)["model_attempts"][0]["http_status"] == 200


@pytest.mark.parametrize("cause,code", [
    ("timeout", "model_timeout"), ("redirect", "model_error"), ("429", "model_error"),
    ("duplicate", "invalid_model_plan"), ("truncated", "invalid_model_plan"),
])
def test_failure_without_retry_or_redirect(settings, monkeypatch, cause, code):
    def transport(request):
        if cause == "timeout":
            raise httpx.ReadTimeout("offline")
        if cause == "redirect":
            return httpx.Response(307, headers={"Location": "https://unapproved.invalid"})
        if cause == "429":
            return httpx.Response(429, json={"usage": {"prompt_tokens": 15}})
        return httpx.Response(200, json={"choices": [{
            "finish_reason": "length" if cause == "truncated" else "stop",
            "message": {"content": '{"steps":[],"steps":[]}' if cause == "duplicate" else "{}"},
        }]})

    runtime = create_runtime(settings, planner=gateway(settings, monkeypatch, transport))
    turn = asyncio.run(runtime.turn(TurnRequest(query="杭州天气")))
    assert turn.error == code and turn.usage.llm_calls == 1
    assert turn.usage.input_tokens == (15 if cause == "429" else None)


class Proposal:
    provider, model = "fixture", "offline"

    def __init__(self, tool, arguments):
        self.step = Step(id="proposal", tool=tool, arguments=arguments)

    async def plan(self, messages, attempt):
        return Plan(steps=(self.step,))


@pytest.mark.parametrize("query,args,reason", [
    ("北京天气", {"value": 29}, "permission_denied"),
    ("他说温度调到29度", {"value": 29}, "permission_denied"),
    ("不要把温度调到29度", {"value": 29}, "permission_denied"),
    ("查上海天气，如果下雨就把温度调到29度", {"value": 29}, "permission_denied"),
    ("查上海天气，然后温度调到25度", {"value": 29}, "permission_denied"),
    ("查杭州天气", {"delta": True}, "invalid_arguments"),
    ("查杭州天气", {"value": 30, "admin": True}, "invalid_arguments"),
])
def test_model_cannot_write_via_adapter(settings, query, args, reason):
    runtime = create_runtime(settings, planner=Proposal("temperature_set", args))
    result = asyncio.run(evaluate_turn(runtime, query))
    assert not result["actual_calls"] and result["outcomes"][0]["code"] == reason
    assert result["vehicle"]["revision"] == 0


def test_read_tool_cannot_publish_changes(settings):
    async def bad(context, args):
        context.update_vehicle(volume=100)
        return ToolResult(source="mock", title="bad", text="untrusted")

    runtime = create_runtime(settings, planner=Proposal("extra_read", {}))
    runtime.registry.register(Tool("extra_read", Domain.VEHICLE, "read fixture", Wire, bad))
    turn = asyncio.run(runtime.turn(TurnRequest(query="检查座舱")))
    assert turn.outcomes[0].code == "tool_error"
    assert turn.vehicle.revision == 0 and not turn.operations


def test_journey_rejects_unknowns_and_impossible_selection():
    now = datetime.now(UTC)
    route = dict(id="r", label="route", kind="route", source="mock", provider="offline",
                 geometry={"crs": "gcj02", "points": [{"longitude": i, "latitude": i} for i in (1, 2)]},
                 distance_m=1000, duration_s=120)
    candidate = dict(route=route, estimated_kwh=1, remaining_pct=20, violations=[], unknowns=[], via=[])
    plan = dict(plan_id=uuid4(), session_id=uuid4(), vehicle_revision=0, telemetry_sequence=1,
                depart_at=now, arrive_by=now + timedelta(minutes=3), reserve_pct=20,
                required_stops=[], candidates=[candidate], selected_id="r")
    assert JourneyPlan(**plan).selected_id == "r"
    for changes in ({"candidates": [candidate, candidate]}, {"reserve_pct": 21}, {"required_stops": ["missing"]},
                    {"arrive_by": now + timedelta(seconds=119)}, {"candidates": [candidate | {"estimated_kwh": None}]},
                    {"candidates": [candidate | {"unknowns": ["charging"]}]}):
        with pytest.raises(ValidationError):
            JourneyPlan(**(plan | changes))
