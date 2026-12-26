import json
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
