import pytest

from app import main


class RegistrationProbe:
    def __init__(self):
        self.engines = {}

    def register(self, engine_id, name, interval_seconds, runner, *, scheduled=True):
        if engine_id in self.engines:
            raise AssertionError(f"duplicate engine registration: {engine_id}")
        self.engines[engine_id] = {
            "name": name,
            "interval_seconds": interval_seconds,
            "runner": runner,
            "scheduled": scheduled,
        }

    async def start(self):
        return None

    async def stop(self):
        return None


@pytest.mark.asyncio
async def test_application_startup_registers_every_engine_id_once(monkeypatch):
    probe = RegistrationProbe()

    async def no_op():
        return None

    monkeypatch.setattr(main, "supervisor", probe)
    monkeypatch.setattr(main.collector, "start", no_op)

    await main.start_public_liquidation_stream()

    assert len(probe.engines) == len(set(probe.engines))
    assert {"pre_breakout", "futures-radar", "derivatives", "liquidations"} <= set(probe.engines)
    assert probe.engines["derivatives"]["scheduled"] is True
    assert probe.engines["liquidations"]["scheduled"] is False
    assert probe.engines["pre_breakout"]["scheduled"] is True
    assert probe.engines["futures-radar"]["scheduled"] is True
