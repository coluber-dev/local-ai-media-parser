import os
import ssl
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

try:
    import truststore

    SSL_CONTEXT = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
except Exception as e:
    print(f"[WARN] truststore недоступен: {e}")
    SSL_CONTEXT = True

DEFAULT_TICKERS = ["SBER", "GAZP", "LKOH", "YDEX", "VTBR"]
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "application/json,text/plain,*/*",
}

TINKOFF_TOKEN = os.getenv("TINKOFF_TOKEN", "").strip()
TINKOFF_REST = "https://invest-public-api.tinkoff.ru/rest"
TINKOFF_HEADERS = {
    "Authorization": f"Bearer {TINKOFF_TOKEN}",
    "Content-Type": "application/json",
    "Accept": "application/json",
}

_FIGI_CACHE: dict[str, str] = {}
_CANDLES_CACHE: dict[str, tuple[float, dict]] = {}
CACHE_TTL = 600  # 10 минут


def _cache_key(ticker: str, source: str, days: int) -> str:
    bucket = 30 if days <= 35 else 365
    return f"{ticker}:{source}:{bucket}"


def _cached(ticker: str, source: str, days: int):
    item = _CANDLES_CACHE.get(_cache_key(ticker, source, days))
    if item and time.time() - item[0] < CACHE_TTL:
        return item[1]
    return None


def _store_cache(ticker: str, source: str, days: int, data: dict) -> None:
    now = time.time()
    _CANDLES_CACHE[_cache_key(ticker, source, days)] = (now, data)
    _CANDLES_CACHE[_cache_key(ticker, "auto", days)] = (now, data)


def _fetch_moex(ticker: str, days: int) -> list[dict]:
    date_from = (datetime.now(UTC) - timedelta(days=days)).strftime("%Y-%m-%d")
    url = (
        f"https://iss.moex.com/iss/engines/stock/markets/shares/boards/TQBR/"
        f"securities/{ticker}/candles.json"
    )
    params = {"from": date_from, "interval": 24, "iss.meta": "off"}
    try:
        with httpx.Client(
            verify=SSL_CONTEXT, timeout=4.0, follow_redirects=True, headers=HEADERS
        ) as client:
            resp = client.get(url, params=params)
            if resp.status_code != 200:
                print(f"[WARN] MOEX HTTP {resp.status_code} for {ticker}")
                return []
            data = resp.json()

        candles = data.get("candles", {})
        cols = candles.get("columns", [])
        rows = candles.get("data", [])
        if rows and "begin" in cols and "close" in cols:
            idx_date = cols.index("begin")
            idx_close = cols.index("close")
            pts = [
                {"date": str(r[idx_date])[:10], "close": float(r[idx_close])}
                for r in rows
                if r[idx_close] is not None
            ]
            if pts:
                print(f"[INFO] MOEX OK: {ticker} ({len(pts)}, {days}d)")
                return pts
    except Exception as e:
        print(f"[WARN] MOEX {ticker}: {e}")
    return []


def _tinkoff_figi(ticker: str) -> str | None:
    if ticker in _FIGI_CACHE:
        return _FIGI_CACHE[ticker]
    if not TINKOFF_TOKEN:
        print("[WARN] TINKOFF_TOKEN не задан")
        return None

    attempts = [
        (
            f"{TINKOFF_REST}/tinkoff.public.invest.api.contract.v1.InstrumentsService/ShareBy",
            {"idType": "INSTRUMENT_ID_TYPE_TICKER", "classCode": "TQBR", "id": ticker},
        ),
        (
            f"{TINKOFF_REST}/tinkoff.public.invest.api.contract.v1.InstrumentsService/FindInstrument",
            {"query": ticker, "kind": "INSTRUMENT_KIND_SHARE"},
        ),
    ]
    for url, payload in attempts:
        try:
            with httpx.Client(
                verify=SSL_CONTEXT, timeout=6.0, headers=TINKOFF_HEADERS
            ) as client:
                resp = client.post(url, json=payload)
                if resp.status_code != 200:
                    continue
                data = resp.json()
            if "instrument" in data and data["instrument"].get("figi"):
                _FIGI_CACHE[ticker] = data["instrument"]["figi"]
                return _FIGI_CACHE[ticker]
            for inst in data.get("instruments") or []:
                if inst.get("ticker", "").upper() == ticker and inst.get("figi"):
                    _FIGI_CACHE[ticker] = inst["figi"]
                    return _FIGI_CACHE[ticker]
        except Exception as e:
            print(f"[WARN] Tinkoff FIGI {ticker}: {e}")
    return None


def _fetch_tinkoff(ticker: str, days: int) -> list[dict]:
    if not TINKOFF_TOKEN:
        return []
    figi = _tinkoff_figi(ticker)
    if not figi:
        return []

    now = datetime.now(UTC)
    from_dt = now - timedelta(days=days)
    url = f"{TINKOFF_REST}/tinkoff.public.invest.api.contract.v1.MarketDataService/GetCandles"
    payload = {
        "figi": figi,
        "from": from_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "to": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "interval": "CANDLE_INTERVAL_DAY",
    }
    try:
        with httpx.Client(
            verify=SSL_CONTEXT, timeout=8.0, headers=TINKOFF_HEADERS
        ) as client:
            resp = client.post(url, json=payload)
            if resp.status_code != 200:
                print(
                    f"[WARN] Tinkoff candles {ticker}: HTTP {resp.status_code} {resp.text[:150]}"
                )
                return []
            data = resp.json()

        pts = []
        for c in data.get("candles") or []:
            close = c.get("close") or {}
            price = int(close.get("units", 0)) + int(close.get("nano", 0)) / 1e9
            t = c.get("time")
            if t and price:
                pts.append({"date": t[:10], "close": float(price)})
        if pts:
            print(f"[INFO] Tinkoff OK: {ticker} ({len(pts)}, {days}d)")
        return pts
    except Exception as e:
        print(f"[WARN] Tinkoff candles {ticker}: {e}")
        return []


def get_moex_candles(ticker: str, days: int = 30, source: str = "tinkoff") -> dict:
    ticker = ticker.upper().strip().replace(".ME", "")
    source = (source or "tinkoff").lower()

    cached = _cached(ticker, source, days)
    if cached:
        return cached

    if source == "auto":
        order = ["tinkoff", "moex"]
    elif source in ("tinkoff", "moex"):
        order = [source]
    else:
        return {
            "ticker": ticker,
            "source": None,
            "points": [],
            "error": f"Неизвестный source: {source}",
        }

    for src in order:
        if src == "tinkoff":
            pts = _fetch_tinkoff(ticker, days)
            if pts:
                res = {
                    "ticker": ticker,
                    "source": "Tinkoff",
                    "points": pts,
                    "error": None,
                }
                _store_cache(ticker, "tinkoff", days, res)
                return res
        elif src == "moex":
            pts = _fetch_moex(ticker, days)
            if pts:
                res = {"ticker": ticker, "source": "MOEX", "points": pts, "error": None}
                _store_cache(ticker, "moex", days, res)
                return res

    if source != "auto":
        return {
            "ticker": ticker,
            "source": None,
            "points": [],
            "error": f"Провайдер {source.upper()} не отдал данные по {ticker}",
        }
    return {
        "ticker": ticker,
        "source": None,
        "points": [],
        "error": f"Нет данных по {ticker} (Tinkoff / MOEX)",
    }
