import unittest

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


class ApplicationStartupRegistrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_application_startup_registers_every_engine_id_once(self):
        probe = RegistrationProbe()

        async def no_op():
            return None

        original_supervisor = main.supervisor
        original_collector_start = main.collector.start
        try:
            main.supervisor = probe
            main.collector.start = no_op
            await main.start_public_liquidation_stream()
        finally:
            main.supervisor = original_supervisor
            main.collector.start = original_collector_start

        self.assertEqual(len(probe.engines), len(set(probe.engines)))
        self.assertTrue(
            {"pre_breakout", "futures-radar", "derivatives", "liquidations"}
            <= set(probe.engines)
        )
        self.assertTrue(probe.engines["derivatives"]["scheduled"])
        self.assertFalse(probe.engines["liquidations"]["scheduled"])
        self.assertTrue(probe.engines["pre_breakout"]["scheduled"])
        self.assertTrue(probe.engines["futures-radar"]["scheduled"])


if __name__ == "__main__":
    unittest.main()
