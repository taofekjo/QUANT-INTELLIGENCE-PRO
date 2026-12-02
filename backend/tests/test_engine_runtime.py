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

    async def test_empty_result_with_all_provider_errors_is_degraded(self):
        async def unavailable():
            return {
                "count": 0,
                "universe_count": 0,
                "analyzed_count": 0,
                "provider_errors": [
                    {"provider": "Bybit", "error": "403 Forbidden"},
                    {"provider": "OKX", "error": "timeout"},
                ],
            }
        supervisor = EngineSupervisor()
        supervisor.register("spot", "Spot scanner", 60, unavailable)
        state = await supervisor.run_once("spot")
        self.assertEqual(state["status"], "DEGRADED")
        self.assertEqual(state["failure_count"], 1)
        self.assertIn("All usable data sources failed", state["last_error"])

    async def test_partial_provider_failure_with_real_scan_is_active(self):
        async def partial():
            return {
                "count": 1,
                "universe_count": 1,
                "analyzed_count": 1,
                "provider_errors": [{"provider": "Bybit", "error": "temporary 403"}],
            }
        supervisor = EngineSupervisor()
        supervisor.register("spot", "Spot scanner", 60, partial)
        state = await supervisor.run_once("spot")
        self.assertEqual(state["status"], "ACTIVE")
        self.assertEqual(state["success_count"], 1)

    async def test_manual_engine_is_runnable_without_being_auto_scheduled(self):
        supervisor = EngineSupervisor()
        supervisor.register("manual-tool", "Manual Tool", 300, lambda: self._result(), scheduled=False)
        await supervisor.start()
        snapshot = supervisor.snapshot()
        self.assertEqual(snapshot["registered_count"], 1)
        self.assertEqual(snapshot["scheduled_count"], 0)
        self.assertEqual(snapshot["manual_count"], 1)
        self.assertFalse(snapshot["scheduler_running"])
        state = await supervisor.run_once("manual-tool")
        self.assertEqual(state["status"], "ACTIVE")
        await supervisor.stop()

    async def test_unready_tool_result_is_not_marked_active(self):
        async def unready():
            return {"ready": False, "reason": "insufficient candles"}
        supervisor = EngineSupervisor()
        supervisor.register("chart", "Chart", 300, unready, scheduled=False)
        state = await supervisor.run_once("chart")
        self.assertEqual(state["status"], "DEGRADED")
        self.assertIn("insufficient candles", state["last_error"])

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


    async def test_degraded_paired_provider_result_is_not_marked_active(self):
        async def degraded():
            return {
                "status": "DEGRADED",
                "provider_results": {"Binance": {"status": "ACTIVE"}, "Bybit": {"status": "DEGRADED"}},
                "policy": "Both Binance and Bybit are required",
                "live_trading_enabled": False,
            }
        supervisor = EngineSupervisor()
        supervisor.register("paired-tool", "Paired Tool", 300, degraded, scheduled=False)
        state = await supervisor.run_once("paired-tool")
        self.assertEqual(state["status"], "DEGRADED")
        self.assertIn("Both Binance and Bybit are required", state["last_error"])
        self.assertEqual(state["failure_count"], 1)


    async def test_duplicate_registration_keeps_first_runner_without_crashing(self):
        supervisor = EngineSupervisor()
        supervisor.register("same", "First", 60, lambda: self._result(), scheduled=False)
        supervisor.register("same", "Second", 30, lambda: self._result(), scheduled=True)
        snapshot = supervisor.snapshot()
        self.assertEqual(snapshot["registered_count"], 1)
        self.assertEqual(snapshot["engines"][0]["name"], "First")
        self.assertEqual(snapshot["scheduled_count"], 0)
        state = await supervisor.run_once("same")
        self.assertEqual(state["status"], "ACTIVE")


if __name__ == "__main__":
    unittest.main()
