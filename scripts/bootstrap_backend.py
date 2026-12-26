from pathlib import Path

ROOT = Path(__file__).resolve().parent

FILES = {
    ".gitignore": """# Секреты
.env
.env.*
*.key
*.pem
*.session

# Python
__pycache__/
*.py[cod]
.venv/
venv/
.pytest_cache/

# Node / React
node_modules/
frontend/dist/
frontend/.vite/
*.tsbuildinfo

# Данные
output/
data/raw/
*.sqlite
*.db

# IDE / OS
.vscode/
.idea/
.DS_Store
Thumbs.db
""",
    ".env.example": """OLLAMA_HOST=http://127.0.0.1:11434
OLLAMA_MODEL=parser
""",
    "backend/requirements.txt": """fastapi
uvicorn[standard]
ollama
pydantic
feedparser
httpx
beautifulsoup4
python-dotenv
""",
    "backend/app/__init__.py": "",
    "backend/app/schemas.py": """from typing import Literal
from pydantic import BaseModel, Field

class NewsAnalysis(BaseModel):
    title: str = Field(description="Заголовок новости")
    summary: str = Field(description="Суть в 1-2 предложениях")
    tickers: list[str] = Field(default_factory=list, description="Тикеры, например SBER, GAZP, AAPL")
    companies: list[str] = Field(default_factory=list, description="Названия компаний")
    event_type: Literal[
        "dividends", "earnings", "macro", "sanctions", "m_and_a",
        "regulation", "management", "default", "other"
    ] = Field(description="Тип события")
    sentiment: Literal["positive", "neutral", "negative"] = Field(description="Тональность")
    numbers: list[str] = Field(default_factory=list, description="Суммы, проценты, даты")
""",
    "backend/app/sources.py": """import hashlib
import re
from dataclasses import dataclass, asdict
import feedparser
import httpx
from bs4 import BeautifulSoup

DEFAULT_FEEDS = [
    ("RBC", "https://rssexport.rbc.ru/rbcnews/news/30/full.rss"),
    ("Interfax", "https://www.interfax.ru/rss.asp"),
    ("SmartLab", "https://smart-lab.ru/rss/"),
]

FALLBACK_NEWS = [
    {
        "source": "Demo",
        "title": "Сбербанк отчитался о росте чистой прибыли на 12%",
        "link": "https://example.local/sber",
        "published": "2026-12-26",
        "text": "Сбербанк (SBER) сообщил о росте чистой прибыли на 12% по итогам квартала. Дивиденды могут быть увеличены.",
    },
    {
        "source": "Demo",
        "title": "ЦБ РФ сохранил ключевую ставку на прежнем уровне",
        "link": "https://example.local/cbr",
        "published": "2026-12-26",
        "text": "Банк России принял решение сохранить ключевую ставку. Регулятор отметил замедление инфляции.",
    },
]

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
    return re.sub(r"\\s+", " ", text).strip()

def make_uid(link: str, title: str) -> str:
    return hashlib.sha256(f"{link}|{title}".encode("utf-8")).hexdigest()[:16]

def fetch_feed(name: str, url: str, limit: int = 5) -> list[RawNews]:
    headers = {"User-Agent": "Mozilla/5.0 (local-ai-media-parser)"}
    with httpx.Client(timeout=15.0, follow_redirects=True, headers=headers) as client:
        resp = client.get(url)
        resp.raise_for_status()
        parsed = feedparser.parse(resp.content)

    items: list[RawNews] = []
    for entry in parsed.entries[:limit]:
        title = clean_html(getattr(entry, "title", ""))
        link = getattr(entry, "link", "")
        summary = clean_html(getattr(entry, "summary", ""))
        published = str(getattr(entry, "published", ""))
        if not title or not link:
            continue
        items.append(RawNews(
            source=name, title=title, link=link,
            published=published, text=summary or title,
            uid=make_uid(link, title)
        ))
    return items

def fetch_all(per_feed: int = 2) -> list[dict]:
    seen: set[str] = set()
    result: list[dict] = []
    for name, url in DEFAULT_FEEDS:
        try:
            for item in fetch_feed(name, url, limit=per_feed):
                if item.uid not in seen:
                    seen.add(item.uid)
                    result.append(asdict(item))
        except Exception as e:
            print(f"[WARN] {name}: {e}")
    if not result:
        result = FALLBACK_NEWS.copy()
    return result
""",
    "backend/app/llm.py": """import json
import os
from ollama import Client
from app.schemas import NewsAnalysis

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "parser")
_client = Client(host=OLLAMA_HOST, timeout=120.0)

def analyze_news(title: str, text: str) -> dict:
    prompt = (
        f"Заголовок: {title}\\n"
        f"Текст: {text}\\n\\n"
        "Извлеки сущности строго по JSON-схеме. Не придумывай данные."
    )
    response = _client.chat(
        model=OLLAMA_MODEL,
        messages=[{"role": "user", "content": prompt}],
        format=NewsAnalysis.model_json_schema(),
        options={"temperature": 0.0, "num_ctx": 16384},
    )
    content = response["message"]["content"]
    return json.loads(content)
""",
    "backend/app/market.py": """from datetime import datetime, timedelta
import httpx

def get_moex_candles(ticker: str, days: int = 30) -> dict:
    ticker = ticker.upper().strip()
    date_from = (datetime.utcnow() - timedelta(days=days)).strftime("%Y-%m-%d")
    url = (
        "https://iss.moex.com/iss/engines/stock/markets/shares/boards/TQBR/"
        f"securities/{ticker}/candles.json"
    )
    params = {"from": date_from, "interval": 24, "iss.meta": "off"}
    with httpx.Client(timeout=15.0, follow_redirects=True) as client:
        resp = client.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()

    candles = data.get("candles", {})
    cols = candles.get("columns", [])
    rows = candles.get("data", [])
    if not rows or "close" not in cols:
        return {"ticker": ticker, "source": "MOEX", "points": []}

    idx_date = cols.index("begin")
    idx_close = cols.index("close")
    points = [
        {"date": str(r[idx_date])[:10], "close": float(r[idx_close])}
        for r in rows if r[idx_close] is not None
    ]
    return {"ticker": ticker, "source": "MOEX", "points": points}
""",
    "backend/app/main.py": """from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from app.sources import fetch_all
from app.llm import analyze_news
from app.market import get_moex_candles

app = FastAPI(title="Local AI Media Parser")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/health")
def health():
    return {"status": "ok"}

@app.get("/api/parse")
def parse(limit: int = Query(3, ge=1, le=10)):
    raw_items = fetch_all(per_feed=2)[:limit]
    results = []
    for item in raw_items:
        entry = {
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
            tickers = entry["analysis"].get("tickers") or []
            if tickers:
                entry["chart"] = get_moex_candles(tickers[0])
        except Exception as e:
            entry["error"] = str(e)
        results.append(entry)
    return {"count": len(results), "items": results}
""",
    "scripts/run_backend.bat": """@echo off
cd /d D:\\projects\\local-ai-media-parser
call .venv\\Scripts\\activate.bat
set PYTHONPATH=backend
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
""",
}

for rel, content in FILES.items():
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    print("created:", rel)

print("\\nBackend bootstrap complete.")
