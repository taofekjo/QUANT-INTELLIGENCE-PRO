import asyncio
import unittest

from app.engine_runtime import EngineSupervisor


class EngineSupervisorTests(unittest.IsolatedAsyncioTestCase):
    async def test_successful_runner_becomes_active_with_result(self):
        supervisor = EngineSupervisor()
        supervisor.register("sample", "Sample", 60, lambda: self._result())
        state = await supervisor.run_once("sample")
        self.assertEqual(state["status"], "ACTIVE")
        self.assertEqual(state["success_count"], 1)
        self.assertEqual(state["last_result"]["keys"], ["items"])
        self.assertFalse(supervisor.snapshot()["live_trading_enabled"])

    async def _result(self):
        return {"items": 3}

    async def test_failed_runner_is_degraded_not_active(self):
        async def fail():
            raise RuntimeError("provider unavailable")
        supervisor = EngineSupervisor()
        supervisor.register("sample", "Sample", 60, fail)
        state = await supervisor.run_once("sample")
        self.assertEqual(state["status"], "DEGRADED")
        self.assertEqual(state["failure_count"], 1)
        self.assertIn("provider unavailable", state["last_error"])

    async def test_overlapping_run_is_skipped(self):
        entered = asyncio.Event()
        release = asyncio.Event()
        async def slow():
            entered.set()
            await release.wait()
            return {"ok": True}
        supervisor = EngineSupervisor()
        supervisor.register("sample", "Sample", 60, slow)
        first = asyncio.create_task(supervisor.run_once("sample"))
        await entered.wait()
        second = await supervisor.run_once("sample")
        self.assertTrue(second["skipped"])
        release.set()
        await first


if __name__ == "__main__":
    unittest.main()
