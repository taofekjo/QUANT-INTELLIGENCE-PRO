from pydantic import BaseModel, Field
from typing import Literal, Any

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
    score_breakdown: dict[str, float] = Field(default_factory=dict)
    metrics: dict[str, Any] = Field(default_factory=dict)
