import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from app.fundamentals import get_company_fundamentals
from app.llm import analyze_news
from app.market import DEFAULT_TICKERS, get_moex_candles
from app.sources import fetch_all, fetch_full_text
from app.storage import get_history, get_stats, init_db, save_news_batch

app = FastAPI(title="Local AI Media Parser")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_PARSE_CACHE = {"ts": 0.0, "data": None}
PARSE_CACHE_TTL = 300
APP_VERSION = "v2.2-importance"


@app.on_event("startup")
def startup():
    init_db()
    print(f"[INFO] Backend started: {APP_VERSION}")


@app.get("/api/health")
def health():
    return {"status": "ok", "version": APP_VERSION, "noise_filter": True}


@app.get("/api/tickers")
def tickers():
    return {"tickers": DEFAULT_TICKERS}


@app.get("/api/chart/{ticker}")
def chart(ticker: str, source: str = "tinkoff"):
    data = get_moex_candles(ticker, source=source)
    if not data["points"]:
        raise HTTPException(
            status_code=404, detail=data.get("error") or f"No data for {ticker}"
        )
    return data


@app.get("/api/fundamentals/{ticker}")
def fundamentals(ticker: str):
    return get_company_fundamentals(ticker)


@app.get("/api/stats")
def stats():
    return get_stats()


@app.get("/api/history")
def history(limit: int = Query(20, ge=1, le=100)):
    return {"items": get_history(limit)}


@app.get("/api/parse")
def parse(limit: int = Query(5, ge=1, le=10), force: bool = False):
    now = time.time()
    if (
        not force
        and _PARSE_CACHE["data"] is not None
        and now - _PARSE_CACHE["ts"] < PARSE_CACHE_TTL
    ):
        cached = dict(_PARSE_CACHE["data"])
        cached["cached"] = True
        return cached

    started = time.time()
    raw_items = fetch_all(limit=limit)
    results = []
    for item in raw_items:
        if len(item.get("text", "")) < 400 and item.get("link"):
            full = fetch_full_text(item["link"])
            if full:
                item["text"] = full

        entry = {
            "uid": item.get("uid", ""),
            "source": item["source"],
            "title": item["title"],
            "link": item["link"],
            "published": item.get("published", ""),
            "text": item.get("text", ""),
            "analysis": None,
            "chart": None,
            "error": None,
        }
        try:
            entry["analysis"] = analyze_news(item["title"], item["text"])
            tickers_found = entry["analysis"].get("tickers") or []
            if tickers_found:
                entry["chart"] = get_moex_candles(tickers_found[0], source="tinkoff")
        except Exception as e:
            entry["error"] = str(e)
        results.append(entry)

    importance_order = {"high": 0, "medium": 1, "low": 2}
    results.sort(
        key=lambda x: importance_order.get(
            (x.get("analysis") or {}).get("importance", "medium"), 1
        )
    )

    latency_ms = int((time.time() - started) * 1000)
    try:
        save_news_batch(results, latency_ms=latency_ms)
    except Exception as e:
        print(f"[WARN] storage save: {e}")

    payload = {
        "count": len(results),
        "items": results,
        "cached": False,
        "latency_ms": latency_ms,
    }
    _PARSE_CACHE["ts"] = time.time()
    _PARSE_CACHE["data"] = payload
    return payload
