from __future__ import annotations

import httpx

INTERVALS = {"5m": "5m", "15m": "15m", "1h": "1h", "4h": "4h"}
TIMEFRAME_MS = {
    "5m": 300_000,
    "15m": 900_000,
    "1h": 3_600_000,
    "4h": 14_400_000,
}


class BitunixSwapClient:
    """Public, read-only Bitunix futures market-data adapter."""

    id = "bitunix"
    base_url = "https://fapi.bitunix.com"

    def __init__(self, timeout: float = 20.0):
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=timeout,
            headers={"accept": "application/json"},
        )

    @staticmethod
    def market_symbol(symbol: str) -> str:
        # CCXT unified swap symbol BTC/USDT:USDT -> Bitunix contract BTCUSDT.
        return symbol.split(":")[0].replace("/", "").replace("-", "").upper()

    async def fetch_page(
        self,
        symbol: str,
        timeframe: str,
        limit: int = 200,
        end_time_ms: int | None = None,
    ) -> list[list[float | int]]:
        if timeframe not in INTERVALS:
            raise ValueError(f"Unsupported Bitunix timeframe: {timeframe}")
        params = {
            "symbol": self.market_symbol(symbol),
            "interval": INTERVALS[timeframe],
            "limit": min(max(int(limit), 1), 200),
            "type": "LAST_PRICE",
        }
        if end_time_ms is not None:
            params["endTime"] = int(end_time_ms)

        response = await self.client.get("/api/v1/futures/market/kline", params=params)
        response.raise_for_status()
        payload = response.json()
        if str(payload.get("code")) not in ("0", "None"):
            raise RuntimeError(f"Bitunix API error: {payload.get('code')} {payload.get('msg')}")

        rows = []
        for item in payload.get("data") or []:
            rows.append([
                int(item["time"]),
                float(item["open"]),
                float(item["high"]),
                float(item["low"]),
                float(item["close"]),
                float(item["baseVol"]),
            ])
        return sorted(rows, key=lambda row: row[0])

    async def fetch_latest(self, symbol: str, timeframe: str, limit: int = 200):
        return await self.fetch_page(symbol, timeframe, limit=limit)

    async def fetch_before(
        self, symbol: str, timeframe: str, end_time_ms: int, limit: int = 200
    ):
        # Bitunix endTime is exclusive and the endpoint pages backward.
        return await self.fetch_page(
            symbol, timeframe, limit=limit, end_time_ms=end_time_ms
        )

    async def close(self):
        await self.client.aclose()
