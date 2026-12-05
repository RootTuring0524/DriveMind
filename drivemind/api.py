"""Same-origin product API and built Vue application."""

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .assembly import create_runtime
from .config import ROOT, Settings
from .contracts import TurnRequest, TurnResult
from .core.runtime import Runtime


def create_app(runtime: Runtime | None = None) -> FastAPI:
    runtime = runtime if runtime is not None else create_runtime(Settings.from_env())
    app = FastAPI(title="DriveMind V3", version="3.0.0")

    @app.get("/api/v3/health")
    async def health():
        return {"status": "ok", "mode": runtime.settings.mode, "catalog": runtime.settings.catalog,
                "domains": sorted(runtime.registry.domains),
                "built_in_tools": [tool["name"] for tool in runtime.registry.schemas()]}

    @app.post("/api/v3/turn", response_model=TurnResult)
    async def turn(request: TurnRequest):
        return await runtime.turn(request)

    dist = ROOT / "frontend" / "dist"
    if (dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=dist, html=True), name="cockpit")
    return app
