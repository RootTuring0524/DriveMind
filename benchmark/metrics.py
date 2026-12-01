"""Aggregate observed case outcomes."""


def summarize(results: list[dict]) -> dict:
    total = len(results)
    passed = sum(case["passed"] for case in results)
    return {"total": total, "passed": passed, "failed": total - passed,
            "pass_rate": passed / total if total else None}
