import ccxt.async_support as ccxt

SUPPORTED_EXCHANGES = ("binance", "bingx", "bybit", "okx", "lbank")
SUPPORTED_MARKET_TYPES = ("spot", "swap")


def create_exchange(exchange_id: str, market_type: str = "spot"):
    if exchange_id not in SUPPORTED_EXCHANGES:
        raise ValueError(f"Exchange requires a dedicated adapter: {exchange_id}")
    if market_type not in SUPPORTED_MARKET_TYPES:
        raise ValueError(f"Unsupported market type: {market_type}")
    exchange_class = getattr(ccxt, exchange_id, None)
    if exchange_class is None:
        raise RuntimeError(
            f"Exchange '{exchange_id}' is not available in installed CCXT; "
            "upgrade CCXT or provide a dedicated adapter"
        )
    return exchange_class({
        "enableRateLimit": True,
        "timeout": 20000,
        "options": {"defaultType": market_type},
    })


def resolve_symbol(exchange, configured_symbol: str, market_type: str) -> str:
    candidates = [configured_symbol]
    if market_type == "swap" and ":" not in configured_symbol:
        base, quote = configured_symbol.split("/")
        candidates.insert(0, f"{base}/{quote}:{quote}")
    for candidate in candidates:
        market = exchange.markets.get(candidate)
        if market and market.get("active", True):
            if market_type == "spot" and market.get("spot"):
                return candidate
            if market_type == "swap" and (market.get("swap") or market.get("future")):
                return candidate
    raise ValueError(
        f"No active {market_type} market for {configured_symbol} on {exchange.id}"
    )
