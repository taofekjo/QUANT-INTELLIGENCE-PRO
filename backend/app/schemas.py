from pydantic import BaseModel
from typing import Literal

class EngineStatus(BaseModel):
    engine_id: str
    name: str
    status: Literal["ACTIVE", "DEGRADED", "BUILDING", "DISABLED"]
    reason: str
    provider: str | None = None

class Opportunity(BaseModel):
    symbol: str
    score: float
    classification: Literal["GOLD", "GREEN", "SILVER", "WATCH"]
    phase: str
    evidence: list[str]
    risk_note: str
    last_price: float
    provider: str
    change_24h_pct: float = 0.0
