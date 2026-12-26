from pathlib import Path

ROOT = Path(__file__).resolve().parent

FILES = {
    "backend/requirements.txt": r"""fastapi
uvicorn[standard]
ollama
pydantic
feedparser
httpx
beautifulsoup4
python-dotenv
truststore
pytest
""",
    "pytest.ini": r"""[pytest]
pythonpath = backend
testpaths = backend/tests
""",
    "backend/app/__init__.py": "",
    "backend/app/schemas.py": r"""from typing import Literal
from pydantic import BaseModel, Field


class NumberFact(BaseModel):
    value: str = Field(description="Число, сумма, процент или дата, например '12%', '470 000 руб.'")
    label: str = Field(description="Короткое пояснение, к чему относится число, например 'рост чистой прибыли'")


class NewsAnalysis(BaseModel):
    title: str = Field(description="Заголовок новости")
    summary: str = Field(description="Суть в 1-2 предложениях")
    tickers: list[str] = Field(
        default_factory=list,
        description="Биржевые тикеры (SBER, GAZP, LKOH, SOFL, SNGS). Если нет — пустой список",
    )
    companies: list[str] = Field(
        default_factory=list,
        description="Названия компаний, упомянутых в новости",
    )
    event_type: Literal[
        "dividends",
        "earnings",
        "bonds",
        "insider",
        "macro",
        "sanctions",
        "m_and_a",
        "regulation",
        "management",
        "default",
        "other",
    ] = Field(description="Тип события. Если новость не про бизнес/финансы/экономику — строго other")
    sentiment: Literal["positive", "neutral", "negative"] = Field(
        description="Тональность новости",
    )
    numbers: list[NumberFact] = Field(
        default_factory=list,
        description="Извлечённые числовые факты с короткими пояснениями",
    )
""",
    "backend/app/sources.py": r"""import hashlib
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable
import feedparser
import httpx
from bs4 import BeautifulSoup

DEFAULT_FEEDS = [
    ("SmartLab", "https://smart-lab.ru/rss/"),
    ("MOEX", "https://www.moex.com/ru/rss/news/"),
    ("CBR", "https://www.cbr.ru/rss/RssNews"),
    ("Interfax", "https://www.interfax.ru/rss.asp"),
    ("RBC", "https://rssexport.rbc.ru/rbcnews/news/30/full.rss"),
    ("Kommersant", "https://www.kommersant.ru/RSS/news.xml"),
]

DEFAULT_TELEGRAM = [
    ("TG:MarketTwits", "markettwits"),
    ("TG:RBC", "rbc_news"),
    ("TG:CBR", "cbrf_official"),
]

FIN_KEYWORDS = (
    "акци", "дивиденд", "ставк", "банк", "сбер", "газпром", "нефт", "рубл",
    "мосбирж", "прибыл", "выручк", "эмитент", "облигац", "инфляц", "цб",
    "биржа", "котиров", "инвестор", "фонд", "капитал", "убыт", "финанс",
    "кредит", "компани", "рынок", "экспорт", "импорт", "валют", "доллар",
    "евро", "юань", "млрд", "млн", "офз", "флоатер", "купон", "доходност",
    "инсайд", "трейдер", "манипулир", "софтлайн", "евротранс", "отчетност",
    "отчётност", "ebitda", "прибыль", "выручка", "акционер", "ipo", "сплит",
)

FALLBACK_NEWS = [
    {
        "source": "Demo",
        "title": "Сбербанк (SBER) отчитался о росте чистой прибыли на 12%",
        "link": "https://example.local/sber",
        "published": "2026-12-26",
        "text": "Сбербанк (SBER) сообщил о росте чистой прибыли на 12% по итогам квартала. Банк рассматривает увеличение дивидендов.",
        "uid": "fallback-sber",
    },
    {
        "source": "Demo",
        "title": "Газпром (GAZP) сообщил о снижении добычи и сохраняет прогноз по дивидендам",
        "link": "https://example.local/gazp",
        "published": "2026-12-26",
        "text": "Газпром (GAZP) раскрыл операционные результаты: добыча снизилась на 4%, выручка выросла на 3%. Дивидендная политика сохраняется.",
        "uid": "fallback-gazp",
    },
    {
        "source": "Demo",
        "title": "ЦБ РФ сохранил ключевую ставку 14% и ужесточил сигнал",
        "link": "https://example.local/cbr",
        "published": "2026-12-26",
        "text": "Банк России сохранил ключевую ставку на уровне 14%. Длинные ОФЗ и флоатеры отреагировали ростом волатильности.",
        "uid": "fallback-cbr",
    },
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
}


@dataclass
class RawNews:
    source: str
    title: str
    link: str
    published: str
    text: str
    uid: str


def clean_html(raw: str) -> str:
    soup = BeautifulSoup(raw or "", "html.parser")
    text = soup.get_text(" ", strip=True)
    return re.sub(r"\s+", " ", text).strip()


def make_uid(link: str, title: str) -> str:
    return hashlib.sha256(f"{link}|{title}".encode("utf-8")).hexdigest()[:16]


def finance_score(item: dict) -> int:
    blob = f"{item.get('title', '')} {item.get('text', '')}".lower()
    return sum(1 for kw in FIN_KEYWORDS if kw in blob)


def fetch_feed(name: str, url: str, limit: int = 10) -> list[dict]:
    with httpx.Client(timeout=8.0, follow_redirects=True, headers=HEADERS) as client:
        resp = client.get(url)
        resp.raise_for_status()
        parsed = feedparser.parse(resp.content)

    items = []
    for entry in parsed.entries[:limit]:
        title = clean_html(getattr(entry, "title", ""))
        link = getattr(entry, "link", "")
        summary = clean_html(getattr(entry, "summary", ""))
        published = str(getattr(entry, "published", ""))
        if not title or not link:
            continue
        items.append({
            "source": name,
            "title": title,
            "link": link,
            "published": published,
            "text": (summary or title)[:6000],
            "uid": make_uid(link, title),
        })
    return items


def fetch_telegram_channel(name: str, channel: str, limit: int = 5) -> list[dict]:
    url = f"https://t.me/s/{channel}"
    with httpx.Client(timeout=6.0, follow_redirects=True, headers=HEADERS) as client:
        resp = client.get(url)
        if resp.status_code != 200:
            return []
        soup = BeautifulSoup(resp.text, "html.parser")

    messages = soup.select(".tgme_widget_message")
    items = []
    for msg in messages[-limit:]:
        text_node = msg.select_one(".tgme_widget_message_text")
        if not text_node:
            continue
        text = clean_html(text_node.get_text(" ", strip=True))
        if len(text) < 25:
            continue
        date_node = msg.select_one(".tgme_widget_message_date")
        published = clean_html(date_node.get_text(" ", strip=True)) if date_node else ""
        link_node = msg.select_one(".tgme_widget_message_date a")
        link = link_node.get("href", url) if link_node else url
        title = text[:140]
        items.append({
            "source": name,
            "title": title,
            "link": link,
            "published": published,
            "text": text[:6000],
            "uid": make_uid(link, title),
        })
    return items


def fetch_all(limit: int = 5, include_telegram: bool = True) -> list[dict]:
    candidates: list[dict] = []

    for name, url in DEFAULT_FEEDS:
        try:
            candidates.extend(fetch_feed(name, url, limit=8))
        except Exception as e:
            print(f"[WARN] RSS {name}: {e}")

    if include_telegram:
        for name, channel in DEFAULT_TELEGRAM:
            try:
                candidates.extend(fetch_telegram_channel(name, channel, limit=4))
            except Exception as e:
                print(f"[WARN] TG {channel}: {e}")

    seen = set()
    unique = []
    for item in candidates:
        if item["uid"] not in seen:
            seen.add(item["uid"])
            unique.append(item)

    by_source: dict[str, list[dict]] = defaultdict(list)
    for item in unique:
        by_source[item["source"]].append(item)

    for src in by_source:
        by_source[src].sort(key=finance_score, reverse=True)
        by_source[src] = [x for x in by_source[src] if finance_score(x) > 0] or by_source[src][:1]

    # Round-robin по источникам
    ordered_sources = sorted(by_source.keys())
    result: list[dict] = []
    idx = 0
    while len(result) < limit and ordered_sources:
        progressed = False
        for src in list(ordered_sources):
            bucket = by_source[src]
            if idx < len(bucket):
                result.append(bucket[idx])
                progressed = True
                if len(result) >= limit:
                    break
            else:
                ordered_sources.remove(src)
        if not progressed:
            break
        idx += 1

    if len(result) < min(2, limit):
        for fb in FALLBACK_NEWS:
            if len(result) >= limit:
                break
            if all(fb["title"] != r["title"] for r in result):
                result.append(fb)

    return result
""",
    "backend/app/llm.py": r"""import json
import os
import re
from ollama import Client
from app.schemas import NewsAnalysis

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "parser")
MAX_INPUT_CHARS = 5500

_client = Client(host=OLLAMA_HOST, timeout=180.0)

TICKER_RULES = {
    "сбер": "SBER",
    "сбербанк": "SBER",
    "газпром": "GAZP",
    "лукойл": "LKOH",
    "яндекс": "YDEX",
    "совкомбанк": "SVCB",
    "сургутнефтегаз": "SNGS",
    "софтлайн": "SOFL",
    "евротранс": "EUTR",
    "роснефть": "ROSN",
    "норникель": "GMKN",
    "мтс": "MTSS",
    "магнит": "MGNT",
    "полюс": "PLZL",
    "втб": "VTBR",
    "алроса": "ALRS",
    "северсталь": "CHMF",
    "ммк": "MAGN",
    "нлмк": "NLMK",
    "татнефть": "TATN",
    "транснефть": "TRNFP",
    "интер рао": "IRAO",
    "русгидро": "HYDR",
    "т-банк": "T",
    "тинькофф": "T",
}


def extract_tickers_rule_based(text: str) -> list[str]:
    blob = text.lower()
    found: list[str] = []
    for keyword, ticker in TICKER_RULES.items():
        if re.search(rf"\b{re.escape(keyword)}", blob) and ticker not in found:
            found.append(ticker)
    return found


def analyze_news(title: str, text: str) -> dict:
    safe_text = (text or "")[:MAX_INPUT_CHARS]
    prompt = (
        "Ты — строгий парсер финансовых новостей. Верни только JSON по схеме.\n"
        "Правила event_type:\n"
        "- dividends: дивиденды\n"
        "- earnings: отчётность, прибыль, выручка, EBITDA, отчёты компаний\n"
        "- bonds: облигации, ОФЗ, флоатеры, купоны, доходность долга\n"
        "- insider: инсайд, манипуляции рынком, дела ЦБ/ФАС по трейдингу\n"
        "- macro: ключевая ставка, инфляция, курсы валют, макроэкономика\n"
        "- sanctions: санкции и ограничения\n"
        "- m_and_a: слияния, поглощения, покупка долей\n"
        "- regulation: законы, регуляторика, лицензии\n"
        "- management: смена руководства\n"
        "- default: дефолт, банкротство\n"
        "- other: всё остальное\n\n"
        "Для поля numbers возвращай объекты {value, label}: например "
        "{\"value\": \"12%\", \"label\": \"рост чистой прибыли\"}.\n"
        "Для тикеров сопоставляй компании: Сбербанк -> SBER, Газпром -> GAZP, "
        "Лукойл -> LKOH, Яндекс -> YDEX, Совкомбанк -> SVCB, Сургутнефтегаз -> SNGS, "
        "Софтлайн -> SOFL, ЕвроТранс -> EUTR, ВТБ -> VTBR.\n"
        "Если новость не про бизнес/рынок — event_type='other', tickers=[].\n\n"
        f"Заголовок: {title}\nТекст: {safe_text}"
    )
    response = _client.chat(
        model=OLLAMA_MODEL,
        messages=[{"role": "user", "content": prompt}],
        format=NewsAnalysis.model_json_schema(),
        options={"temperature": 0.0, "num_ctx": 16384, "seed": 42},
    )
    raw = json.loads(response["message"]["content"])
    analysis = NewsAnalysis.model_validate(raw).model_dump()

    rule_tickers = extract_tickers_rule_based(f"{title} {safe_text}")
    merged: list[str] = []
    for t in [x.upper().replace(".ME", "") for x in analysis.get("tickers", [])] + rule_tickers:
        if t and t not in merged:
            merged.append(t)
    analysis["tickers"] = merged
    return analysis
""",
    "backend/app/storage.py": r"""import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / "history.db"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10.0)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            '''
            CREATE TABLE IF NOT EXISTS news_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                uid TEXT,
                source TEXT,
                title TEXT,
                summary TEXT,
                tickers TEXT,
                event_type TEXT,
                sentiment TEXT,
                latency_ms INTEGER,
                created_at TEXT
            )
            '''
        )
        conn.commit()


def save_news_batch(items: list[dict], latency_ms: int = 0) -> None:
    init_db()
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        for item in items:
            analysis = item.get("analysis") or {}
            conn.execute(
                '''
                INSERT INTO news_history
                (uid, source, title, summary, tickers, event_type, sentiment, latency_ms, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''',
                (
                    item.get("uid", ""),
                    item.get("source", ""),
                    item.get("title", ""),
                    analysis.get("summary", ""),
                    json.dumps(analysis.get("tickers", []), ensure_ascii=False),
                    analysis.get("event_type", "other"),
                    analysis.get("sentiment", "neutral"),
                    latency_ms,
                    now,
                ),
            )
        conn.commit()


def get_history(limit: int = 20) -> list[dict]:
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM news_history ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def get_stats() -> dict:
    init_db()
    with _connect() as conn:
        total = conn.execute("SELECT COUNT(*) AS c FROM news_history").fetchone()["c"]
        avg_lat = conn.execute("SELECT AVG(latency_ms) AS a FROM news_history").fetchone()["a"]
        by_event = conn.execute(
            "SELECT event_type, COUNT(*) AS c FROM news_history GROUP BY event_type"
        ).fetchall()
        by_sent = conn.execute(
            "SELECT sentiment, COUNT(*) AS c FROM news_history GROUP BY sentiment"
        ).fetchall()
        by_source = conn.execute(
            "SELECT source, COUNT(*) AS c FROM news_history GROUP BY source"
        ).fetchall()

    return {
        "total_processed": total,
        "avg_latency_ms": round(avg_lat or 0),
        "by_event_type": {r["event_type"]: r["c"] for r in by_event},
        "by_sentiment": {r["sentiment"]: r["c"] for r in by_sent},
        "by_source": {r["source"]: r["c"] for r in by_source},
    }


def get_ticker_news_stats(ticker: str) -> dict:
    init_db()
    t = ticker.upper().strip()
    with _connect() as conn:
        rows = conn.execute("SELECT tickers, sentiment FROM news_history").fetchall()
    matched = []
    for r in rows:
        try:
            tickers = json.loads(r["tickers"] or "[]")
        except Exception:
            tickers = []
        if t in [x.upper() for x in tickers]:
            matched.append(r["sentiment"])

    pos = sum(1 for s in matched if s == "positive")
    neg = sum(1 for s in matched if s == "negative")
    neu = sum(1 for s in matched if s == "neutral")
    score = (pos - neg) / len(matched) if matched else 0.0
    return {
        "total": len(matched),
        "positive": pos,
        "neutral": neu,
        "negative": neg,
        "sentiment_score": round(score, 2),
    }
""",
    "backend/app/market.py": r"""import os
import ssl
import time
from datetime import datetime, timedelta, timezone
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
CACHE_TTL = 600


def _cached(ticker: str, source: str):
    item = _CANDLES_CACHE.get(f"{ticker}:{source}")
    if item and time.time() - item[0] < CACHE_TTL:
        return item[1]
    return None


def _store_cache(ticker: str, source: str, data: dict) -> None:
    now = time.time()
    _CANDLES_CACHE[f"{ticker}:{source}"] = (now, data)
    _CANDLES_CACHE[f"{ticker}:auto"] = (now, data)


def _fetch_moex(ticker: str, days: int) -> list[dict]:
    date_from = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    url = (
        f"https://iss.moex.com/iss/engines/stock/markets/shares/boards/TQBR/"
        f"securities/{ticker}/candles.json"
    )
    params = {"from": date_from, "interval": 24, "iss.meta": "off"}
    try:
        with httpx.Client(verify=SSL_CONTEXT, timeout=4.0, follow_redirects=True, headers=HEADERS) as client:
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
                for r in rows if r[idx_close] is not None
            ]
            if pts:
                print(f"[INFO] MOEX OK: {ticker} ({len(pts)})")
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
            with httpx.Client(verify=SSL_CONTEXT, timeout=6.0, headers=TINKOFF_HEADERS) as client:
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

    now = datetime.now(timezone.utc)
    from_dt = now - timedelta(days=days)
    url = f"{TINKOFF_REST}/tinkoff.public.invest.api.contract.v1.MarketDataService/GetCandles"
    payload = {
        "figi": figi,
        "from": from_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "to": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "interval": "CANDLE_INTERVAL_DAY",
    }
    try:
        with httpx.Client(verify=SSL_CONTEXT, timeout=6.0, headers=TINKOFF_HEADERS) as client:
            resp = client.post(url, json=payload)
            if resp.status_code != 200:
                print(f"[WARN] Tinkoff candles {ticker}: HTTP {resp.status_code}")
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
            print(f"[INFO] Tinkoff OK: {ticker} ({len(pts)})")
        return pts
    except Exception as e:
        print(f"[WARN] Tinkoff candles {ticker}: {e}")
        return []


def get_moex_candles(ticker: str, days: int = 30, source: str = "tinkoff") -> dict:
    ticker = ticker.upper().strip().replace(".ME", "")
    source = (source or "tinkoff").lower()

    cached = _cached(ticker, source)
    if cached:
        return cached

    if source == "auto":
        order = ["tinkoff", "moex"]
    elif source in ("tinkoff", "moex"):
        order = [source]
    else:
        return {"ticker": ticker, "source": None, "points": [], "error": f"Неизвестный source: {source}"}

    for src in order:
        if src == "tinkoff":
            pts = _fetch_tinkoff(ticker, days)
            if pts:
                res = {"ticker": ticker, "source": "Tinkoff", "points": pts, "error": None}
                _store_cache(ticker, "tinkoff", res)
                return res
        elif src == "moex":
            pts = _fetch_moex(ticker, days)
            if pts:
                res = {"ticker": ticker, "source": "MOEX", "points": pts, "error": None}
                _store_cache(ticker, "moex", res)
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
""",
    "backend/app/fundamentals.py": r"""import math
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
)
from app.storage import get_ticker_news_stats

# Базовая референсная карта по умолчанию (обновляется live-ценой и расчётами)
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


def _tinkoff_last_price(figi: str) -> float | None:
    if not TINKOFF_TOKEN or not figi:
        return None
    url = f"{TINKOFF_REST}/tinkoff.public.invest.api.contract.v1.MarketDataService/GetLastPrices"
    try:
        with httpx.Client(verify=SSL_CONTEXT, timeout=5.0, headers=TINKOFF_HEADERS) as client:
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
        with httpx.Client(verify=SSL_CONTEXT, timeout=6.0, headers=TINKOFF_HEADERS) as client:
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


def _smartlab_fundamentals(ticker: str) -> dict[str, Any]:
    url = f"https://smart-lab.ru/q/{ticker}/f/"
    out: dict[str, Any] = {}
    try:
        with httpx.Client(verify=SSL_CONTEXT, timeout=6.0, follow_redirects=True, headers=HEADERS) as client:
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

    ref = REFERENCE.get(ticker, {
        "company": ticker,
        "sector": "Не указан",
        "shares": None,
        "revenue": None,
        "net_income": None,
        "ebitda": None,
        "equity": None,
        "debt": None,
        "dividend_ttm": None,
    })

    figi = _tinkoff_figi(ticker)
    price = _tinkoff_last_price(figi) if figi else None
    div_ttm = _tinkoff_dividends_ttm(figi) if figi else None

    # 1y candles для 52w, волатильности и доходности
    from app.market import get_moex_candles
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

    live_sl = _smartlab_fundamentals(ticker)

    revenue = live_sl.get("revenue") or ref.get("revenue")
    net_income = live_sl.get("net_income") or ref.get("net_income")
    ebitda = live_sl.get("ebitda") or ref.get("ebitda")
    equity = ref.get("equity")
    debt = ref.get("debt") or 0
    shares = ref.get("shares")
    div_ttm = div_ttm if div_ttm is not None else ref.get("dividend_ttm")

    market_cap = price * shares if (price and shares) else None

    pe = live_sl.get("pe")
    if not pe and market_cap and net_income and net_income > 0:
        pe = round(market_cap / net_income, 2)

    pb = live_sl.get("pb")
    if not pb and market_cap and equity and equity > 0:
        pb = round(market_cap / equity, 2)

    roe = live_sl.get("roe")
    if not roe and net_income and equity and equity > 0:
        roe = round(net_income / equity * 100, 2)

    net_margin = round(net_income / revenue * 100, 2) if (net_income and revenue) else None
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
        "metrics_source": "Tinkoff live + SmartLab/reference",
        "news_stats": get_ticker_news_stats(ticker),
    }

    _FUND_CACHE[ticker] = (datetime.now().timestamp(), result)
    return result
""",
    "backend/app/main.py": r"""import time
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.sources import fetch_all
from app.llm import analyze_news
from app.market import get_moex_candles, DEFAULT_TICKERS
from app.storage import init_db, save_news_batch, get_stats, get_history
from app.fundamentals import get_company_fundamentals

app = FastAPI(title="Local AI Media Parser")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_PARSE_CACHE = {"ts": 0.0, "data": None}
PARSE_CACHE_TTL = 300


@app.on_event("startup")
def startup():
    init_db()


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/tickers")
def tickers():
    return {"tickers": DEFAULT_TICKERS}


@app.get("/api/chart/{ticker}")
def chart(ticker: str, source: str = "tinkoff"):
    data = get_moex_candles(ticker, source=source)
    if not data["points"]:
        raise HTTPException(status_code=404, detail=data.get("error") or f"No data for {ticker}")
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
def parse(limit: int = Query(3, ge=1, le=10), force: bool = False):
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

    latency_ms = int((time.time() - started) * 1000)
    try:
        save_news_batch(results, latency_ms=latency_ms)
    except Exception as e:
        print(f"[WARN] storage save: {e}")

    payload = {"count": len(results), "items": results, "cached": False, "latency_ms": latency_ms}
    _PARSE_CACHE["ts"] = time.time()
    _PARSE_CACHE["data"] = payload
    return payload
""",
    "backend/tests/__init__.py": "",
    "backend/tests/test_core.py": r"""import json
from app.schemas import NewsAnalysis
from app.llm import extract_tickers_rule_based
from app.sources import finance_score, clean_html, make_uid
import app.market as market


def test_schema_accepts_contextual_numbers():
    data = {
        "title": "Сбербанк (SBER) отчитался",
        "summary": "Рост чистой прибыли",
        "tickers": ["SBER"],
        "companies": ["Сбербанк"],
        "event_type": "earnings",
        "sentiment": "positive",
        "numbers": [{"value": "12%", "label": "рост чистой прибыли"}],
    }
    parsed = NewsAnalysis.model_validate(data)
    assert parsed.numbers[0].value == "12%"
    assert parsed.numbers[0].label == "рост чистой прибыли"


def test_rule_based_tickers():
    text = "Сбербанк и Газпром сообщили о дивидендах, Софтлайн под давлением"
    tickers = extract_tickers_rule_based(text)
    assert "SBER" in tickers
    assert "GAZP" in tickers
    assert "SOFL" in tickers


def test_finance_score_and_clean_html():
    item = {"title": "ЦБ сохранил ставку 14%", "text": "ОФЗ и флоатеры выросли"}
    assert finance_score(item) >= 2
    cleaned = clean_html("<p>Привет <b>мир</b></p>")
    assert cleaned == "Привет мир"
    assert len(make_uid("https://a", "title")) == 16


def test_market_cache_fallback(monkeypatch):
    market._CANDLES_CACHE.clear()
    monkeypatch.setattr(market, "_fetch_tinkoff", lambda t, d: [{"date": "2026-12-01", "close": 100.0}])
    res = market.get_moex_candles("SBER", source="tinkoff")
    assert res["source"] == "Tinkoff"
    assert res["points"][0]["close"] == 100.0
    cached = market.get_moex_candles("SBER", source="tinkoff")
    assert cached == res
""",
    "scripts/run_backend.bat": r"""@echo off
cd /d D:\projects\local-ai-media-parser
call .venv\Scripts\activate.bat
set PYTHONPATH=D:\projects\local-ai-media-parser\backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
""",
    "frontend/src/index.css": r""":root {
  color-scheme: dark;
  font-family: 'Inter', system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body { background: #0b0f17; color: #e5e7eb; min-height: 100vh; }
.container { max-width: 1480px; margin: 0 auto; padding: 24px; }

.header {
  display: flex; justify-content: space-between; align-items: center;
  margin-bottom: 18px; padding-bottom: 16px; border-bottom: 1px solid #1f2937;
  gap: 16px; flex-wrap: wrap;
}
.brand { display: flex; align-items: center; gap: 12px; }
.brand h1 { font-size: 22px; font-weight: 700; color: #f9fafb; }
.subtitle { font-size: 13px; color: #9ca3af; margin-top: 2px; }

.badge {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 3px 9px; border-radius: 999px; font-size: 12px; font-weight: 600;
}
.badge-green { background: #064e3b; color: #6ee7b7; }
.badge-blue { background: #1e3a8a; color: #93c5fd; }
.badge-red { background: #7f1d1d; color: #fca5a5; }
.badge-amber { background: #78350f; color: #fcd34d; }
.badge-slate { background: #1f2937; color: #cbd5e1; }
.badge-purple { background: #4c1d95; color: #d8b4fe; }

.btn {
  display: inline-flex; align-items: center; gap: 8px;
  background: #2563eb; color: white; border: none; padding: 9px 15px;
  border-radius: 8px; font-weight: 600; cursor: pointer; transition: background .15s;
}
.btn:hover { background: #1d4ed8; }
.btn:disabled { background: #374151; cursor: not-allowed; opacity: .7; }
.btn-ghost {
  background: transparent; color: #93c5fd; border: 1px solid #1e3a8a;
  padding: 4px 9px; border-radius: 6px; font-size: 12px; cursor: pointer; text-decoration: none;
}

.stats-strip {
  display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 18px;
  background: #111827; border: 1px solid #1f2937; border-radius: 10px; padding: 10px 14px;
  font-size: 12px; color: #cbd5e1; align-items: center;
}

.grid { display: grid; grid-template-columns: 1.25fr 1fr; gap: 20px; }
@media (max-width: 1100px) { .grid { grid-template-columns: 1fr; } }

.card {
  background: #111827; border: 1px solid #1f2937;
  border-radius: 12px; padding: 16px; margin-bottom: 16px;
}
.card h2 {
  font-size: 15px; margin-bottom: 12px; color: #f3f4f6;
  display: flex; align-items: center; gap: 8px; justify-content: space-between;
}
.news-meta {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  margin-bottom: 8px; font-size: 12px; color: #9ca3af;
}
.news-title { font-size: 16px; font-weight: 600; color: #f9fafb; margin-bottom: 8px; line-height: 1.4; }
.news-summary { font-size: 14px; color: #d1d5db; margin-bottom: 10px; line-height: 1.5; }
.chips { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 8px; }

.json-box {
  background: #030712; border: 1px solid #1f2937; border-radius: 8px; padding: 12px;
  font-family: monospace; font-size: 12px; color: #93c5fd;
  overflow-x: auto; white-space: pre-wrap; max-height: 260px; margin-top: 8px;
}
.ticker-row { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 10px; }
.ticker-btn {
  background: #1f2937; color: #e5e7eb; border: 1px solid #374151;
  padding: 6px 12px; border-radius: 8px; font-weight: 600; font-size: 13px; cursor: pointer;
}
.ticker-btn.active { background: #2563eb; border-color: #3b82f6; color: white; }

.source-row { display: flex; gap: 6px; margin-bottom: 14px; align-items: center; font-size: 12px; color: #9ca3af; }
.source-btn {
  background: #111827; color: #9ca3af; border: 1px solid #374151;
  padding: 4px 10px; border-radius: 6px; font-size: 12px; cursor: pointer;
}
.source-btn.active { background: #065f46; border-color: #10b981; color: #a7f3d0; font-weight: 600; }

.fund-grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
  gap: 8px; margin-bottom: 12px;
}
.fund-cell {
  background: #0f172a; border: 1px solid #1f2937; border-radius: 8px; padding: 10px;
}
.fund-label { font-size: 11px; color: #9ca3af; margin-bottom: 4px; }
.fund-value { font-size: 15px; font-weight: 700; color: #f9fafb; }
.pos { color: #34d399; }
.neg { color: #f87171; }
.muted { color: #9ca3af; font-size: 13px; }
""",
    "frontend/src/App.tsx": r"""import { useEffect, useRef, useState } from 'react'
import {
  AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid
} from 'recharts'
import { RefreshCw, Newspaper, TrendingUp, Cpu, AlertCircle, BarChart3, ExternalLink } from 'lucide-react'

type Sentiment = 'positive' | 'neutral' | 'negative'
type ChartSource = 'tinkoff' | 'auto' | 'moex'

interface NumberFact { value: string; label: string }

interface NewsAnalysis {
  title: string
  summary: string
  tickers: string[]
  companies: string[]
  event_type: string
  sentiment: Sentiment
  numbers: NumberFact[]
}

interface ChartPoint { date: string; close: number }
interface ChartData { ticker: string; source: string | null; points: ChartPoint[]; error: string | null }

interface NewsItem {
  uid?: string
  source: string
  title: string
  link: string
  published: string
  text: string
  analysis: NewsAnalysis | null
  chart: ChartData | null
  error: string | null
}

interface StatsData {
  total_processed: number
  avg_latency_ms: number
  by_event_type: Record<string, number>
  by_sentiment: Record<string, number>
  by_source: Record<string, number>
}

interface FundamentalsData {
  ticker: string
  company: string
  sector: string
  currency: string
  price: number | null
  return_30d_pct: number | null
  volatility_30d_pct: number | null
  high_52w: number | null
  low_52w: number | null
  market_cap: number | null
  metrics: {
    pe: number | null
    pb: number | null
    roe_pct: number | null
    net_margin_pct: number | null
    eps: number | null
    ev_ebitda: number | null
    dividend_yield_pct: number | null
  }
  statement: {
    revenue: number | null
    net_income: number | null
    ebitda: number | null
    equity: number | null
    debt: number | null
    dividend_ttm: number | null
  }
  metrics_source: string
  news_stats: { total: number; positive: number; neutral: number; negative: number; sentiment_score: number }
}

const EVENT_LABELS: Record<string, string> = {
  dividends: 'Дивиденды',
  earnings: 'Отчётность',
  bonds: 'Облигации',
  insider: 'Инсайд/ЦБ',
  macro: 'Макро',
  sanctions: 'Санкции',
  m_and_a: 'M&A',
  regulation: 'Регуляторика',
  management: 'Менеджмент',
  default: 'Дефолт',
  other: 'Другое',
}

function sentimentClass(s: Sentiment) {
  if (s === 'positive') return 'badge badge-green'
  if (s === 'negative') return 'badge badge-red'
  return 'badge badge-slate'
}

function fmtBig(n: number | null): string {
  if (n === null || n === undefined) return '—'
  const abs = Math.abs(n)
  if (abs >= 1e12) return (n / 1e12).toFixed(2) + ' трлн'
  if (abs >= 1e9) return (n / 1e9).toFixed(2) + ' млрд'
  if (abs >= 1e6) return (n / 1e6).toFixed(1) + ' млн'
  return n.toLocaleString('ru-RU', { maximumFractionDigits: 2 })
}

function fmtNum(n: number | null, suffix = ''): string {
  if (n === null || n === undefined) return '—'
  return n.toFixed(2) + suffix
}

export default function App() {
  const [tickers, setTickers] = useState<string[]>(['SBER', 'GAZP', 'LKOH', 'YDEX', 'VTBR'])
  const [activeTicker, setActiveTicker] = useState('SBER')
  const [chartSource, setChartSource] = useState<ChartSource>('tinkoff')
  const [chart, setChart] = useState<ChartData | null>(null)
  const [chartLoading, setChartLoading] = useState(false)
  const [fund, setFund] = useState<FundamentalsData | null>(null)
  const [news, setNews] = useState<NewsItem[]>([])
  const [stats, setStats] = useState<StatsData | null>(null)
  const [loadingNews, setLoadingNews] = useState(false)
  const [cachedHint, setCachedHint] = useState<boolean>(false)
  const [error, setError] = useState<string | null>(null)

  const chartReqId = useRef(0)
  const newsReqId = useRef(0)
  const fundReqId = useRef(0)

  async function loadChart(ticker: string, source: ChartSource) {
    const reqId = ++chartReqId.current
    setChartLoading(true)
    setError(null)
    try {
      const res = await fetch(`/api/chart/${ticker}?source=${source}`)
      const data = await res.json()
      if (reqId !== chartReqId.current) return
      if (!res.ok) throw new Error(data.detail || 'Ошибка загрузки графика')
      setChart(data)
    } catch (e: any) {
      if (reqId !== chartReqId.current) return
      setChart(null)
      setError(e.message)
    } finally {
      if (reqId === chartReqId.current) setChartLoading(false)
    }
  }

  async function loadFundamentals(ticker: string) {
    const reqId = ++fundReqId.current
    try {
      const res = await fetch(`/api/fundamentals/${ticker}`)
      const data = await res.json()
      if (reqId !== fundReqId.current) return
      if (res.ok) setFund(data)
    } catch {
      // ignore
    }
  }

  async function loadNews(limit = 3, force = false) {
    const reqId = ++newsReqId.current
    setLoadingNews(true)
    setError(null)
    try {
      const res = await fetch(`/api/parse?limit=${limit}&force=${force}`)
      const data = await res.json()
      if (reqId !== newsReqId.current) return
      if (!res.ok) throw new Error(data.detail || 'Ошибка парсинга новостей')
      setNews(data.items || [])
      setCachedHint(Boolean(data.cached))
      const stRes = await fetch('/api/stats')
      if (stRes.ok) setStats(await stRes.json())
    } catch (e: any) {
      if (reqId !== newsReqId.current) return
      setError(e.message)
    } finally {
      if (reqId === newsReqId.current) setLoadingNews(false)
    }
  }

  function selectTicker(t: string) {
    const clean = t.toUpperCase()
    setActiveTicker(clean)
    loadChart(clean, chartSource)
    loadFundamentals(clean)
  }

  function selectSource(s: ChartSource) {
    setChartSource(s)
    loadChart(activeTicker, s)
  }

  useEffect(() => {
    fetch('/api/tickers')
      .then(r => r.json())
      .then(d => { if (d.tickers?.length) setTickers(d.tickers) })
      .catch(() => {})
    loadChart('SBER', 'tinkoff')
    loadFundamentals('SBER')
    loadNews(3, false)
  }, [])

  const lastPrice = chart?.points?.length
    ? chart.points[chart.points.length - 1].close
    : null

  return (
    <div className="container">
      <header className="header">
        <div className="brand">
          <Cpu size={26} color="#60a5fa" />
          <div>
            <h1>Local AI Media Parser</h1>
            <div className="subtitle">
              Ministral 8B (Ollama) • RSS + Telegram • Tinkoff / MOEX • TradingView-style статистика
            </div>
          </div>
        </div>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
          <span className="badge badge-green">100% Local AI</span>
          <button className="btn" onClick={() => loadNews(3, true)} disabled={loadingNews}>
            <RefreshCw size={16} />
            {loadingNews ? 'Анализ (10–25с)...' : 'Запустить парсер'}
          </button>
        </div>
      </header>

      {stats && (
        <div className="stats-strip">
          <span>Обработано: <b>{stats.total_processed}</b></span>
          <span>Средняя задержка LLM: <b>{stats.avg_latency_ms} мс</b></span>
          {Object.entries(stats.by_event_type).slice(0, 5).map(([k, v]) => (
            <span key={k} className="badge badge-slate">{EVENT_LABELS[k] || k}: {v}</span>
          ))}
          {cachedHint && <span className="badge badge-purple">из кэша</span>}
        </div>
      )}

      {error && (
        <div className="card" style={{ borderColor: '#7f1d1d', color: '#fca5a5' }}>
          <AlertCircle size={16} style={{ display: 'inline', marginRight: 8 }} />
          {error}
        </div>
      )}

      <div className="grid">
        <section>
          <div className="card">
            <h2>
              <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <Newspaper size={18} /> Новости и извлечённые сущности
              </span>
              <span className="muted">RSS + Telegram round-robin</span>
            </h2>

            {loadingNews && <p className="muted">Собираем источники и прогоняем через Ministral...</p>}
            {news.length === 0 && !loadingNews && <p className="muted">Новостей пока нет.</p>}

            {news.map((item, idx) => (
              <div key={item.uid || idx} className="card" style={{ background: '#0f172a', marginBottom: 12 }}>
                <div className="news-meta">
                  <span className="badge badge-blue">{item.source}</span>
                  <span>{item.published}</span>
                  {item.link && (
                    <a className="btn-ghost" href={item.link} target="_blank" rel="noreferrer">
                      Источник ↗
                    </a>
                  )}
                </div>
                <div className="news-title">{item.title}</div>

                {item.analysis ? (
                  <>
                    <div className="news-summary">{item.analysis.summary}</div>
                    <div className="chips">
                      <span className={sentimentClass(item.analysis.sentiment)}>
                        {item.analysis.sentiment}
                      </span>
                      <span className="badge badge-amber">
                        {EVENT_LABELS[item.analysis.event_type] || item.analysis.event_type}
                      </span>
                      {item.analysis.tickers.map(t => (
                        <button
                          key={t}
                          className="badge badge-green"
                          style={{ border: 'none', cursor: 'pointer' }}
                          onClick={() => selectTicker(t)}
                        >
                          {t}
                        </button>
                      ))}
                    </div>
                    {item.analysis.numbers?.length > 0 && (
                      <div className="chips">
                        {item.analysis.numbers.slice(0, 6).map((n, i) => (
                          <span key={i} className="badge badge-slate">
                            <b>{n.value}</b> — {n.label}
                          </span>
                        ))}
                      </div>
                    )}
                    <details>
                      <summary className="muted" style={{ cursor: 'pointer' }}>
                        Показать JSON от Ministral
                      </summary>
                      <pre className="json-box">{JSON.stringify(item.analysis, null, 2)}</pre>
                    </details>
                  </>
                ) : (
                  <p className="muted">Анализ недоступен{item.error ? `: ${item.error}` : ''}</p>
                )}
              </div>
            ))}
          </div>
        </section>

        <section>
          <div className="card">
            <h2>
              <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <TrendingUp size={18} /> Котировки (30 дней)
              </span>
            </h2>

            <div className="ticker-row">
              {tickers.map(t => (
                <button
                  key={t}
                  onClick={() => selectTicker(t)}
                  className={`ticker-btn ${activeTicker === t ? 'active' : ''}`}
                >
                  {t}
                </button>
              ))}
            </div>

            <div className="source-row">
              <span>Источник:</span>
              {(['tinkoff', 'auto', 'moex'] as ChartSource[]).map(src => (
                <button
                  key={src}
                  onClick={() => selectSource(src)}
                  className={`source-btn ${chartSource === src ? 'active' : ''}`}
                >
                  {src.toUpperCase()}
                </button>
              ))}
            </div>

            {chartLoading && <p className="muted">Загрузка свечей...</p>}

            {chart && chart.points.length > 0 && !chartLoading && (
              <>
                <div className="news-meta" style={{ marginBottom: 10 }}>
                  <span className="badge badge-green">{chart.ticker}</span>
                  <span>Провайдер: <b>{chart.source}</b></span>
                  {lastPrice !== null && <span>Последняя: <b>{lastPrice.toFixed(2)} ₽</b></span>}
                </div>
                <div style={{ width: '100%', height: 240 }}>
                  <ResponsiveContainer>
                    <AreaChart data={chart.points}>
                      <defs>
                        <linearGradient id="colorClose" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.4}/>
                          <stop offset="95%" stopColor="#3b82f6" stopOpacity={0}/>
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                      <XAxis dataKey="date" stroke="#6b7280" fontSize={11} />
                      <YAxis domain={['auto', 'auto']} stroke="#6b7280" fontSize={11} />
                      <Tooltip contentStyle={{ background: '#111827', border: '1px solid #374151' }} />
                      <Area type="monotone" dataKey="close" stroke="#60a5fa" fillOpacity={1} fill="url(#colorClose)" name="Цена, ₽" />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </>
            )}
          </div>

          {fund && (
            <div className="card">
              <h2>
                <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <BarChart3 size={18} /> {fund.company} ({fund.ticker}) — статистика
                </span>
                <span className="muted">{fund.sector}</span>
              </h2>

              <div className="fund-grid">
                <div className="fund-cell">
                  <div className="fund-label">Цена</div>
                  <div className="fund-value">{fmtNum(fund.price, ' ₽')}</div>
                </div>
                <div className="fund-cell">
                  <div className="fund-label">Изм. 30д</div>
                  <div className={`fund-value ${fund.return_30d_pct && fund.return_30d_pct >= 0 ? 'pos' : 'neg'}`}>
                    {fund.return_30d_pct !== null ? `${fund.return_30d_pct}%` : '—'}
                  </div>
                </div>
                <div className="fund-cell">
                  <div className="fund-label">Капитализация</div>
                  <div className="fund-value">{fmtBig(fund.market_cap)} ₽</div>
                </div>
                <div className="fund-cell">
                  <div className="fund-label">P/E</div>
                  <div className="fund-value">{fmtNum(fund.metrics.pe)}</div>
                </div>
                <div className="fund-cell">
                  <div className="fund-label">P/B</div>
                  <div className="fund-value">{fmtNum(fund.metrics.pb)}</div>
                </div>
                <div className="fund-cell">
                  <div className="fund-label">ROE</div>
                  <div className="fund-value">{fmtNum(fund.metrics.roe_pct, '%')}</div>
                </div>
                <div className="fund-cell">
                  <div className="fund-label">Net Margin</div>
                  <div className="fund-value">{fmtNum(fund.metrics.net_margin_pct, '%')}</div>
                </div>
                <div className="fund-cell">
                  <div className="fund-label">Див. доходность</div>
                  <div className="fund-value">{fmtNum(fund.metrics.dividend_yield_pct, '%')}</div>
                </div>
                <div className="fund-cell">
                  <div className="fund-label">52w High / Low</div>
                  <div className="fund-value" style={{ fontSize: 13 }}>
                    {fmtNum(fund.high_52w)} / {fmtNum(fund.low_52w)}
                  </div>
                </div>
                <div className="fund-cell">
                  <div className="fund-label">Волатильность 30д</div>
                  <div className="fund-value">{fmtNum(fund.volatility_30d_pct, '%')}</div>
                </div>
              </div>

              <h2 style={{ marginTop: 12 }}>
                <span>Отчётность (P&L / Баланс)</span>
                <span className="muted">{fund.metrics_source}</span>
              </h2>
              <div className="fund-grid">
                <div className="fund-cell">
                  <div className="fund-label">Выручка</div>
                  <div className="fund-value">{fmtBig(fund.statement.revenue)} ₽</div>
                </div>
                <div className="fund-cell">
                  <div className="fund-label">Чистая прибыль</div>
                  <div className="fund-value">{fmtBig(fund.statement.net_income)} ₽</div>
                </div>
                <div className="fund-cell">
                  <div className="fund-label">EBITDA</div>
                  <div className="fund-value">{fmtBig(fund.statement.ebitda)} ₽</div>
                </div>
                <div className="fund-cell">
                  <div className="fund-label">Капитал</div>
                  <div className="fund-value">{fmtBig(fund.statement.equity)} ₽</div>
                </div>
                <div className="fund-cell">
                  <div className="fund-label">Долг</div>
                  <div className="fund-value">{fmtBig(fund.statement.debt)} ₽</div>
                </div>
                <div className="fund-cell">
                  <div className="fund-label">EPS</div>
                  <div className="fund-value">{fmtNum(fund.metrics.eps, ' ₽')}</div>
                </div>
                <div className="fund-cell">
                  <div className="fund-label">EV/EBITDA</div>
                  <div className="fund-value">{fmtNum(fund.metrics.ev_ebitda)}</div>
                </div>
                <div className="fund-cell">
                  <div className="fund-label">Новостной фон</div>
                  <div className="fund-value" style={{ fontSize: 13 }}>
                    {fund.news_stats.total} нов. (score {fund.news_stats.sentiment_score})
                  </div>
                </div>
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
""",
}

for rel, content in FILES.items():
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    print("created:", rel)

print("\nUpgrade v2 complete.")
