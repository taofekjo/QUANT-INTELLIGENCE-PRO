# QUANT INTELLIGENCE PRO — Rebuild v3 Audit

Audit baseline: `main` at `d10cbdd3a9b228b0029f99aff5cbff0728ade3d4`.

This document separates defects confirmed by source inspection from items that still require runtime verification. A green build is not proof that an exchange adapter, engine, or notification channel is operational.

## Confirmed defects

### 1. Duplicate engine registration during application startup — fixed on this branch
The startup handler registered every catalog entry as a manual runtime engine. The catalog includes `derivatives` and `liquidations`, which are also registered later as dedicated runners. The supervisor rejects duplicate IDs with `ValueError`. The generic registration loop now skips these dedicated IDs. A startup-path regression test has been added.

### 2. Ephemeral storage for paper positions and Telegram credentials — known limitation
Both modules use the same SQLite file, defaulting to `/tmp/quant_intelligence_paper.sqlite3`. This is not durable storage across container replacement/redeploy. The application must be configured with a persistent mounted path or migrated to managed persistent storage before users rely on saved positions or Telegram configuration.

### 3. README is stale
The README still describes the project as an early 0.1/0.2 foundation and says cloud deployment and several engines do not exist, while the repository now contains a deployed FastAPI/React application, runtime engine control, futures/derivatives/liquidation code, paper positions, and Telegram notification code. Documentation must be rewritten to match verified capabilities and explicitly state limitations.

## Runtime and integration checks still required

- Verify Render deploy commit equals the intended GitHub main commit.
- Verify application startup completes without lifespan exceptions.
- Call `/api/health`, `/api/pro-tools`, `/api/engines`, and `/api/engines/runtime` against the same live deployment.
- Execute each tool against a real symbol and record provider, timestamp, row count, and any degraded reason.
- Verify Bybit and OKX spot, candles, order books, Bybit Linear futures, derivatives endpoints, and liquidation WebSocket independently.
- Verify Telegram save/restart/test-send behavior with durable storage; never expose the bot token in API responses or logs.
- Verify Paper Trading open/close/PnL/fee calculations and persistence across a redeploy.
- Verify frontend production build, mobile layout, service-worker behavior, API error handling, and all navigation destinations.
- Verify no endpoint or dependency can submit live orders. Paper Trading remains the only permitted mode.

## Release gates

A release is not considered complete until:
1. Backend tests pass, including startup/lifespan and API contract tests.
2. Frontend type-check and production build pass.
3. The deployment is live on the exact intended commit.
4. Live smoke tests pass for core API routes.
5. Each engine reports its real source state and execution result; unsupported providers remain visibly disabled/degraded.
6. Persistence is configured and tested, or the UI clearly warns that data is temporary.

## Trading safety
`trading_mode=paper` and `live_trading_enabled=false` must remain invariant. No live exchange order execution is to be added as part of this rebuild.
