import ccxt.async_support as ccxt


SUPPORTED_EXCHANGES = ("binance", "bingx", "bitunix", "bybit", "okx", "lbank")


def create_exchange(exchange_id: str):
    if exchange_id not in SUPPORTED_EXCHANGES:
        raise ValueError(f"Unsupported exchange: {exchange_id}")
    exchange_class = getattr(ccxt, exchange_id, None)
    if exchange_class is None:
        raise RuntimeError(f"Exchange '{exchange_id}' is not available in the installed CCXT build")
    return exchange_class({"enableRateLimit": True, "timeout": 20000})
