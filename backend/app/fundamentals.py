import math
import re
from datetime import datetime, timedelta, timezone
from typing import Any
import httpx
from bs4 import BeautifulSoup

from app.market import (
    TINKOFF_TOKEN,
    TINKOFF_REST,
    TINKOFF_HEADERS,
    SSL_CONTEXT,
    HEADERS,
    _tinkoff_figi,
    get_moex_candles,
)
from app.storage import get_ticker_news_stats

REFERENCE = {
    "SBER": {
        "company": "Сбербанк",
        "sector": "Банки",
        "shares": 21_586_948_000,
        "revenue": 4_100_000_000_000,
        "net_income": 1_500_000_000_000,
        "ebitda": None,
        "equity": 6_400_000_000_000,
        "debt": 0,
        "dividend_ttm": 33.3,
    },
    "GAZP": {
        "company": "Газпром",
        "sector": "Нефть и газ",
        "shares": 23_673_512_900,
        "revenue": 10_200_000_000_000,
        "net_income": 750_000_000_000,
        "ebitda": 2_700_000_000_000,
        "equity": 11_300_000_000_000,
        "debt": 5_700_000_000_000,
        "dividend_ttm": 10.0,
    },
    "LKOH": {
        "company": "Лукойл",
        "sector": "Нефть и газ",
        "shares": 692_865_928,
        "revenue": 8_500_000_000_000,
        "net_income": 900_000_000_000,
        "ebitda": 1_600_000_000_000,
        "equity": 7_100_000_000_000,
        "debt": 600_000_000_000,
        "dividend_ttm": 945.0,
    },
    "YDEX": {
        "company": "Яндекс",
        "sector": "Технологии",
        "shares": 362_000_000,
        "revenue": 1_100_000_000_000,
        "net_income": 100_000_000_000,
        "ebitda": 250_000_000_000,
        "equity": 180_000_000_000,
        "debt": 80_000_000_000,
        "dividend_ttm": 0.0,
    },
    "VTBR": {
        "company": "ВТБ",
        "sector": "Банки",
        "shares": 2_590_000_000_000,
        "revenue": 1_300_000_000_000,
        "net_income": 350_000_000_000,
        "ebitda": None,
        "equity": 3_000_000_000_000,
        "debt": 0,
        "dividend_ttm": 0.0,
    },
}

_FUND_CACHE: dict[str, tuple[float, dict]] = {}
FUND_TTL = 600


def _money_units(val: dict | None) -> float | None:
    if not val:
        return None
    return int(val.get("units", 0)) + int(val.get("nano", 0)) / 1e9


def _looks_sane(val: float | None, ref: float | None) -> bool:
    if val is None:
        return False
    if ref and ref > 0:
        ratio = val / ref
        return 0.2 <= ratio <= 5.0
    return abs(val) > 1e8


def _tinkoff_last_price(figi: str) -> float | None:
    if not TINKOFF_TOKEN or not figi:
        return None
    url = f"{TINKOFF_REST}/tinkoff.public.invest.api.contract.v1.MarketDataService/GetLastPrices"
    try:
        with httpx.Client(
            verify=SSL_CONTEXT, timeout=5.0, headers=TINKOFF_HEADERS
        ) as client:
            resp = client.post(url, json={"figi": [figi]})
            if resp.status_code != 200:
                return None
            data = resp.json()
        prices = data.get("lastPrices") or []
        if prices:
            return _money_units(prices[0].get("price"))
    except Exception:
        return None
    return None


def _tinkoff_dividends_ttm(figi: str) -> float | None:
    if not TINKOFF_TOKEN or not figi:
        return None
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=365)
    url = f"{TINKOFF_REST}/tinkoff.public.invest.api.contract.v1.InstrumentsService/GetDividends"
    payload = {
        "figi": figi,
        "from": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "to": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    try:
        with httpx.Client(
            verify=SSL_CONTEXT, timeout=6.0, headers=TINKOFF_HEADERS
        ) as client:
            resp = client.post(url, json=payload)
            if resp.status_code != 200:
                return None
            data = resp.json()
        total = 0.0
        for d in data.get("dividends") or []:
            val = _money_units(d.get("dividendNet"))
            if val:
                total += val
        return total if total > 0 else None
    except Exception:
        return None


def _external_metrics(ticker: str) -> dict[str, Any]:
    """Best-effort подтягивание мультипликаторов со страницы эмитента."""
    url = f"https://smart-lab.ru/q/{ticker}/f/"
    out: dict[str, Any] = {}
    try:
        with httpx.Client(
            verify=SSL_CONTEXT, timeout=6.0, follow_redirects=True, headers=HEADERS
        ) as client:
            resp = client.get(url)
            if resp.status_code != 200:
                return out
            soup = BeautifulSoup(resp.text, "html.parser")
    except Exception:
        return out

    def _parse_num(text: str) -> float | None:
        cleaned = re.sub(r"[^\d,.\-]", "", text).replace(",", ".")
        try:
            return float(cleaned)
        except Exception:
            return None

    for tr in soup.select("tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.select("td, th")]
        if len(cells) < 2:
            continue
        name = cells[0].lower()
        val = _parse_num(cells[-1])
        if val is None:
            continue
        if "выручка" in name:
            out["revenue"] = val
        elif "чистая прибыль" in name:
            out["net_income"] = val
        elif "ebitda" in name:
            out["ebitda"] = val
        elif "p/e" in name:
            out["pe"] = val
        elif "p/b" in name:
            out["pb"] = val
        elif "roe" in name:
            out["roe"] = val
    return out


def get_company_fundamentals(ticker: str) -> dict:
    ticker = ticker.upper().strip().replace(".ME", "")

    cached = _FUND_CACHE.get(ticker)
    if cached and (datetime.now().timestamp() - cached[0] < FUND_TTL):
        return cached[1]

    ref = REFERENCE.get(
        ticker,
        {
            "company": ticker,
            "sector": "Не указан",
            "shares": None,
            "revenue": None,
            "net_income": None,
            "ebitda": None,
            "equity": None,
            "debt": None,
            "dividend_ttm": None,
        },
    )

    figi = _tinkoff_figi(ticker)
    price = _tinkoff_last_price(figi) if figi else None
    div_ttm = _tinkoff_dividends_ttm(figi) if figi else None

    candles = get_moex_candles(ticker, days=365, source="tinkoff")
    pts = candles.get("points") or []
    if not price and pts:
        price = pts[-1]["close"]

    high_52w = max((p["close"] for p in pts), default=None)
    low_52w = min((p["close"] for p in pts), default=None)

    return_30d_pct = None
    if len(pts) >= 2 and pts[-30 if len(pts) >= 30 else 0]["close"]:
        base = pts[-30 if len(pts) >= 30 else 0]["close"]
        if base:
            return_30d_pct = round((pts[-1]["close"] / base - 1) * 100, 2)

    vol_30d_pct = None
    if len(pts) >= 5:
        rets = []
        window = pts[-31:]
        for a, b in zip(window, window[1:]):
            if a["close"]:
                rets.append(b["close"] / a["close"] - 1)
        if len(rets) > 1:
            mean = sum(rets) / len(rets)
            var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
            vol_30d_pct = round(math.sqrt(var) * math.sqrt(252) * 100, 1)

    live = _external_metrics(ticker)

    def pick_live(key: str):
        v = live.get(key)
        r = ref.get(key)
        return v if _looks_sane(v, r) else None

    revenue = pick_live("revenue") or ref.get("revenue")
    net_income = pick_live("net_income") or ref.get("net_income")
    ebitda = pick_live("ebitda") or ref.get("ebitda")
    equity = ref.get("equity")
    debt = ref.get("debt") or 0
    shares = ref.get("shares")
    div_ttm = div_ttm if div_ttm is not None else ref.get("dividend_ttm")

    market_cap = price * shares if (price and shares) else None

    pe = live.get("pe") if (live.get("pe") and 0 < live["pe"] < 100) else None
    if not pe and market_cap and net_income and net_income > 0:
        pe = round(market_cap / net_income, 2)

    pb = live.get("pb") if (live.get("pb") and 0 < live["pb"] < 50) else None
    if not pb and market_cap and equity and equity > 0:
        pb = round(market_cap / equity, 2)

    roe = live.get("roe") if (live.get("roe") and 0 < live["roe"] < 200) else None
    if not roe and net_income and equity and equity > 0:
        roe = round(net_income / equity * 100, 2)

    net_margin = (
        round(net_income / revenue * 100, 2) if (net_income and revenue) else None
    )
    eps = round(net_income / shares, 2) if (net_income and shares) else None

    ev_ebitda = None
    if market_cap and ebitda and ebitda > 0:
        ev_ebitda = round((market_cap + debt) / ebitda, 2)

    div_yield = round(div_ttm / price * 100, 2) if (div_ttm and price) else None

    result = {
        "ticker": ticker,
        "company": ref.get("company", ticker),
        "sector": ref.get("sector", "Не указан"),
        "currency": "RUB",
        "price": round(price, 2) if price else None,
        "return_30d_pct": return_30d_pct,
        "volatility_30d_pct": vol_30d_pct,
        "high_52w": round(high_52w, 2) if high_52w else None,
        "low_52w": round(low_52w, 2) if low_52w else None,
        "market_cap": round(market_cap) if market_cap else None,
        "metrics": {
            "pe": pe,
            "pb": pb,
            "roe_pct": roe,
            "net_margin_pct": net_margin,
            "eps": eps,
            "ev_ebitda": ev_ebitda,
            "dividend_yield_pct": div_yield,
        },
        "statement": {
            "revenue": revenue,
            "net_income": net_income,
            "ebitda": ebitda,
            "equity": equity,
            "debt": debt,
            "dividend_ttm": round(div_ttm, 2) if div_ttm else None,
        },
        "metrics_source": "Tinkoff Invest API + reference model",
        "news_stats": get_ticker_news_stats(ticker),
    }

    _FUND_CACHE[ticker] = (datetime.now().timestamp(), result)
    return result
