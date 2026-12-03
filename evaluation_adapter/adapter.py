"""Loopback evaluator and compatibility workbench for dev and contest."""
from backend.assembly_v2 import assembly_ports
from backend.bootstrap_v2 import RuntimeConfigV2
from backend.main import create_app
from backend.providers.config import ModelConfig
from contracts.v2.core import RunMode


def workbench(config: RuntimeConfigV2, *, speech=None):
    if config.profile.mode == RunMode.LIVE:
        raise ValueError("The workbench supports only dev and contest.")
    return create_app(ModelConfig(), v2=config, v2_ports=assembly_ports(config, speech=speech))
