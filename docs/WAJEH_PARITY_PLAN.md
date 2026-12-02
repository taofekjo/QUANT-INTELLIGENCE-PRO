# Wajeh-Inspired Workspace — Implementation Plan

Target repository: `taofekjo/QUANT-INTELLIGENCE-PRO`
Working branch: `feature/wajeh-inspired-workspace`
Reference: the user-provided Wajeh.NET Trading Analytics screen recording.

## Existing project facts verified from source

- Frontend: React 18 + TypeScript + Vite (`frontend/src/App.tsx`).
- Backend: FastAPI (`backend/app/main.py`).
- Existing public market providers: Binance, Bybit, and OKX (provider capabilities vary by endpoint).
- Existing UI already contains opportunity scanning, a radar room, analysis tools, engine health/runtime, smart chart, derivatives/liquidations, paper positions, and Telegram alert settings.
- The current README explicitly requires paper trading only and `live_trading_enabled=false`.
- Engine status must reflect real source checks and functional tests; no visual-only ACTIVE states.

## Wajeh reference modules and integration mapping

| Reference module | Existing implementation to reuse | Work required |
|---|---|---|
| Sonar / Radar | `/api/opportunities`, radar room | Align the radar entry point and show actual scan results, freshness, and provider failures |
| RK2 / Market map | market overview via `market-report` | Build a visual market breadth/heatmap view from returned provider data |
| Scanner | `/api/opportunities` and `/api/futures/opportunities` | Dedicated scanner controls, filters, loading/error/empty states |
| Candle Race | candle patterns and momentum tools | Build a time-ordered candle/momentum race view only from returned OHLCV results |
| Smart Market Wall | smart-chart and market-report tools | Multi-symbol wall with bounded requests and per-tile source/time status |
| Social Signals | no verified social-data provider found in the inspected README/API | Keep unavailable/disabled until a real provider and tests are integrated |
| Crypto Alerts | Telegram settings/test and qualified signal notification | Improve alert controls and show configured/test status; do not expose stored bot tokens |
| Service Center | engine registry and runtime supervisor | Unified diagnostics with honest ACTIVE/DEGRADED/BUILDING/DISABLED states |

## Safety and correctness constraints

- Paper Trading only. Do not add exchange order-placement endpoints or trading API keys.
- Do not mark a module or engine ACTIVE because its card renders; require provider health, fresh/valid data, and a passing functional check.
- Display partial provider failures instead of hiding them.
- Bound concurrency and refresh intervals so a full-market scan does not freeze the interface or overload public APIs.
- Social/news/MT5 data must remain explicitly unavailable until an actual source/bridge is integrated and tested.
- Preserve Arabic RTL and mobile responsiveness.

## Delivery sequence

1. Reuse the current API contracts and map each visible reference module to a real endpoint.
2. Implement the workspace navigation and module views without duplicating backend logic.
3. Add/adjust backend tests for any new endpoint or data transformation.
4. Run frontend build and backend tests; fix failures before claiming completion.
5. Deploy only after build/test verification; report the exact deployment URL and commit.

## Current status

- Repository and permissions verified; authenticated GitHub integration has push access.
- Feature branch created from `main`.
- Source audit started; no deployment or production changes have been made.
