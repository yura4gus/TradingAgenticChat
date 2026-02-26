from __future__ import annotations

from pydantic import BaseModel


class Asset(BaseModel):
    """Tradeable asset."""

    symbol: str  # e.g. "ETH", "BNB"
    name: str  # e.g. "Ethereum", "BNB"
    chain: str = "ethereum"  # default chain
    pair: str = ""  # e.g. "ETH/USDT"
    decimals: int = 18
    contract_address: str | None = None
