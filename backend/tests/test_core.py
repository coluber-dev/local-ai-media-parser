import json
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
