"""Read evaluation JSONL from stdin and emit canonical evaluation results on stdout."""
import argparse
import json
import sys
from uuid import UUID, uuid4

import httpx
from pydantic import TypeAdapter, ValidationError
from starlette.testclient import TestClient

from backend.api.v2_ports import PortError
from backend.bootstrap_v2 import RuntimeConfigV2
from backend.providers.adapters.openai_compatible import unique_object
from backend.providers.v2 import GatewaySettings
from contracts.v2.core import DomainProfile, ExecutionProfile, RunMode
from contracts.v2.schemas import EvaluationRequest, EvaluationResponse

from evaluation_adapter.adapter import workbench

REQUEST = TypeAdapter(EvaluationRequest)
RESPONSE = TypeAdapter(EvaluationResponse)


def configuration(profile, domain):
    mode = RunMode(profile)
    return RuntimeConfigV2(
        ExecutionProfile(mode=mode, domain_profile=domain, model_backend="mock" if mode == RunMode.DEV else "real",
                         business_backend="fixture", map_tiles="synthetic"),
        GatewaySettings.from_environment(mode),
    )


class JsonlSession:
    def __init__(self, client, profile):
        self.client = client
        self.profile = profile
        self.default_session = uuid4()
        self.scopes = {}

    def submit(self, row):
        if not isinstance(row, dict):
            raise ValueError("Each input line must be a JSON object.")
        data = {"action": "query", "request_id": str(uuid4()), "profile": self.profile.mode,
                "domain_profile": self.profile.domain_profile, **row}
        session = UUID(str(data.pop("session", data.get("session_id", self.default_session))))
        if (data["profile"], data["domain_profile"]) != (self.profile.mode, self.profile.domain_profile):
            raise ValueError("Evaluation mode and domain must match the configured profile.")
        if "session_id" in data and UUID(str(data["session_id"])) != session:
            raise ValueError("Conflicting session identifiers.")
        supplied_scope = data.get("sandbox")
        if supplied_scope is not None and (session not in self.scopes or
                                           supplied_scope != self.scopes[session].model_dump(mode="json")):
            raise ValueError("Only server-provisioned sandboxes belonging to this session are accepted.")
        if data["action"] == "reset" or data.get("fault") is not None or session in self.scopes:
            if session not in self.scopes:
                self.scopes[session] = self.client.portal.call(self.client.app.state.v2.evaluation.provision, session)
            data["sandbox"] = self.scopes[session].model_dump(mode="json")
        if data["action"] == "query":
            data.setdefault("session_id", str(session))
            data.setdefault("input_source", "text")
        request = REQUEST.validate_python(data)
        response = self.client.post("/api/v2/evaluation", json=request.model_dump(mode="json"))
        response.raise_for_status()
        return RESPONSE.validate_json(response.content)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=["contest", "dev"], required=True)
    parser.add_argument("--domain-profile", choices=["base3", "step2_extension"], default="base3")
    args = parser.parse_args()
    try:
        config = configuration(args.profile, DomainProfile(args.domain_profile))
    except ValueError:
        print("Invalid evaluation configuration. Contest requires an approved model and server-side credentials.", file=sys.stderr)
        return 2

    count = 0
    failed = False
    app = workbench(config)
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        session = JsonlSession(client, config.profile)
        for number, line in enumerate(sys.stdin, 1):
            if not line.strip():
                continue
            count += 1
            try:
                result = session.submit(json.loads(line, object_pairs_hook=unique_object))
                print(result.model_dump_json(), flush=True)
                failed |= getattr(result, "status", None) in {"failed", "partial"}
            except httpx.HTTPStatusError as exc:
                try:
                    error = exc.response.json()
                except ValueError:
                    error = {"code": "http_error", "message": "The evaluation service returned an HTTP error."}
                print(json.dumps({"line": number, "error": error, "http_status": exc.response.status_code},
                                 ensure_ascii=False), flush=True)
                failed = True
            except PortError as exc:
                print(json.dumps({"line": number, "error": exc.error.model_dump(mode="json"), "http_status": exc.status},
                                 ensure_ascii=False), flush=True)
                failed = True
            except (ValidationError, ValueError, TypeError):
                print(json.dumps({"line": number, "error": {"code": "invalid_arguments",
                                                           "message": "Invalid evaluation input or session."}}), flush=True)
                failed = True
    return int(failed or count == 0)


if __name__ == "__main__":
    raise SystemExit(main())
