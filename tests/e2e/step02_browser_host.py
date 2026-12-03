"""Loopback-only Playwright fixture. The production host never installs the reset route."""
from dataclasses import replace

from backend.step02 import create_host
from contracts.v2.vehicle import VehicleInitialState
from test_step02_final import settings


def create_test_host():
    app = create_host(replace(settings(), origin="http://127.0.0.1:18767"), testing=True)

    @app.post("/fixture/reset")
    async def reset():
        simulator = app.state.services.simulator
        current = await simulator.snapshot()
        fields = current.model_dump(include=VehicleInitialState.model_fields.keys())
        fields["driver_temperature_c"] = 18
        return await simulator.reset_v2_for_test(VehicleInitialState.model_validate(fields))

    return app
