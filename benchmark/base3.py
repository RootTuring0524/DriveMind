"""Run a versioned L1 dataset via the same HTTP/Runtime transport as the frozen v2 CLI."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from uuid import uuid4

from starlette.testclient import TestClient

from contracts.v2.core import DomainProfile
from evaluation_adapter.adapter import workbench
from evaluation_adapter.entrypoint import JsonlSession, configuration


def assertions(result, expected):
    actual = result.model_dump(mode="json")
    execution = actual.get("execution") or {}
    projected = {
        "status": actual.get("status"),
        "error": (actual.get("error") or {}).get("code"),
        "tools": [entry["call"]["name"] for entry in actual.get("actual_calls", [])],
        "outcomes": [entry["status"] for entry in execution.get("outcomes", [])],
        "sources": [entry["outcome"]["result"].get("provenance", {}).get("source")
                    for entry in actual.get("actual_calls", []) if entry["outcome"].get("result")],
        "vehicle": actual.get("state") or next((entry["outcome"]["result"]["state"] for entry in reversed(actual.get("actual_calls", []))
                         if entry["outcome"].get("result", {}).get("kind") == "vehicle"), {}),
    }
    return [
        f"{key}: expected {value!r}, got {projected.get(key)!r}"
        for key, value in expected.items()
        if (any(projected[key].get(field) != field_value for field, field_value in value.items())
            if key == "vehicle" else key not in projected or projected[key] != value)
    ]


def evaluate_case(case, config):
    sessions = {}
    records = []
    try:
        with TestClient(workbench(config), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
            transport = JsonlSession(client, config.profile)
            for number, turn in enumerate(case["turns"], 1):
                request = {**turn["request"], "session": str(sessions.setdefault(turn.get("session", "driver"), uuid4()))}
                record = {"case": case["id"], "turn": number, "request": request, "expected": turn["expect"]}
                try:
                    result = transport.submit(request)
                    actual = result.model_dump(mode="json")
                    failures = assertions(result, turn["expect"])
                    record.update(actual=actual, failures=failures, passed=not failures)
                except Exception as exc:
                    record.update(actual=None, failures=[f"{type(exc).__name__}: evaluation request failed"], passed=False)
                records.append(record)
    except Exception as exc:
        records.append({"case": case["id"], "failures": [f"{type(exc).__name__}: application lifecycle failed"], "passed": False})
    return records


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=["contest", "dev"], required=True)
    parser.add_argument("--dataset", type=Path, default=Path("benchmark/datasets/step02-base3.jsonl"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    dataset = [json.loads(line) for line in args.dataset.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not dataset or len({case["id"] for case in dataset}) != len(dataset) or any(not case["turns"] for case in dataset):
        parser.error("Dataset requires nonempty, uniquely identified cases.")
    revision = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=False).stdout.strip()
    metadata = {
        "record": "metadata", "profile": args.profile, "domain_profile": "base3", "commit": revision,
        "dataset_sha256": digest(args.dataset),
        "business_fixture_sha256": digest(Path("mock_data/step02_travel.json")),
        "music_fixture_sha256": digest(Path("backend/services/music_catalog.py")),
    }
    with args.output.open("w", encoding="utf-8") as output:
        def write(row):
            print(json.dumps(row, ensure_ascii=False), file=output, flush=True)

        try:
            config = configuration(args.profile, DomainProfile.BASE3)
        except ValueError:
            write({**metadata, "status": "not_run", "reason": "Approved real model configuration is unavailable."})
            return 2
        write({**metadata, "model": config.model.model, "provider": config.model.provider,
               "timeout": config.model.timeout, "retries": config.model.retries, "max_calls": config.model.max_calls})
        passed = 0
        for case in dataset:
            records = evaluate_case(case, config)
            for record in records:
                write(record)
            passed += bool(records) and all(record["passed"] for record in records)
        write({"record": "summary", "passed_cases": passed, "total_cases": len(dataset)})
    print(f"{args.profile} base3: {passed}/{len(dataset)} cases passed")
    return int(passed != len(dataset))


if __name__ == "__main__":
    raise SystemExit(main())
