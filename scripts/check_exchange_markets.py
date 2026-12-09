import asyncio

from app.core.config import settings
from app.ingestion.bitunix import BitunixSwapClient
from app.ingestion.exchanges import create_exchange, resolve_symbol


async def check_ccxt(exchange_id: str, market_type: str, semaphore: asyncio.Semaphore):
    async with semaphore:
        exchange = None
        try:
            exchange = create_exchange(exchange_id, market_type)
            await exchange.load_markets()
            symbol = resolve_symbol(exchange, settings.symbol, market_type)
            market = exchange.market(symbol)
            return {
                "exchange": exchange_id,
                "market_type": market_type,
                "status": "ok",
                "symbol": symbol,
                "market_id": market.get("id"),
            }
        except Exception as exc:
            return {
                "exchange": exchange_id,
                "market_type": market_type,
                "status": "error",
                "error": f"{type(exc).__name__}: {exc}",
            }
        finally:
            if exchange is not None:
                await exchange.close()


async def check_bitunix():
    client = BitunixSwapClient()
    try:
        rows = await client.fetch_latest("BTC/USDT:USDT", "5m", 2)
        return {
            "exchange": "bitunix",
            "market_type": "swap",
            "status": "ok" if rows else "empty",
            "symbol": "BTC/USDT:USDT",
            "sample_rows": len(rows),
        }
    except Exception as exc:
        return {
            "exchange": "bitunix",
            "market_type": "swap",
            "status": "error",
            "error": f"{type(exc).__name__}: {exc}",
        }
    finally:
        await client.close()


async def main():
    semaphore = asyncio.Semaphore(2)
    checks = [
        check_ccxt(exchange_id, market_type, semaphore)
        for exchange_id in settings.exchange_ids
        if exchange_id != "bitunix"
        for market_type in settings.market_type_list
    ]
    checks.append(check_bitunix())
    for result in await asyncio.gather(*checks):
        print(result)


if __name__ == "__main__":
    asyncio.run(main())
