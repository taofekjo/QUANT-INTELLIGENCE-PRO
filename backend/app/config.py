from pydantic import BaseModel
import os

class Settings(BaseModel):
    app_name: str = "QUANT INTELLIGENCE PRO"
    environment: str = os.getenv("APP_ENV", "development")
    trading_mode: str = "paper"
    live_trading_enabled: bool = False
    request_timeout: float = 8.0

settings = Settings()
