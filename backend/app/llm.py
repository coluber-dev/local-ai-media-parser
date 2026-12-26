import json
import os
import re
from ollama import Client
from app.schemas import NewsAnalysis

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "parser")
MAX_INPUT_CHARS = 3500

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
        "Всегда заполняй summary 1–2 предложениями по сути новости. Если текст короткий или технический, "
        "кратко опиши, о чём документ; не пиши 'нет данных'.\n\n"
        "Правила event_type:\n"
        "- dividends: дивиденды\n"
        "- earnings: отчётность, прибыль, выручка, EBITDA, отчёты компаний\n"
        "- bonds: облигации, ОФЗ, флоатеры, купоны, доходность долга, вклады\n"
        "- insider: инсайд, манипуляции рынком, дела ЦБ/ФАС по трейдингу\n"
        "- macro: ключевая ставка, инфляция, курсы валют, макроэкономика\n"
        "- sanctions: санкции и ограничения\n"
        "- m_and_a: слияния, поглощения, покупка долей\n"
        "- regulation: законы, регуляторика, лицензии\n"
        "- management: смена руководства\n"
        "- default: дефолт, банкротство\n"
        "- other: всё остальное\n\n"
        "Правила importance:\n"
        "- high: дивиденды, отчётность/прибыль, ключевая ставка ЦБ, санкции, M&A, дефолт/банкротство, крупные макро-события\n"
        "- medium: облигации/ОФЗ/флоатеры/вклады, регуляторика, отраслевые новости, рейтинги\n"
        "- low: технические релизы (XBRL, таксономия, регламенты, свопы, клиринг), блог-подборки, обзоры без событий\n\n"
        "Правила audience:\n"
        "- market: инвесторы/трейдеры\n"
        "- regulatory: комплаенс/регуляторика\n"
        "- technical: ИТ/отчётность/инфраструктура\n"
        "- retail: розничные продукты/вклады\n\n"
        "Для поля numbers возвращай объекты {value, label}: например "
        '{"value": "12%", "label": "рост чистой прибыли"}.\n'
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
    raw.setdefault("importance", "medium")
    raw.setdefault("audience", "market")
    analysis = NewsAnalysis.model_validate(raw).model_dump()

    rule_tickers = extract_tickers_rule_based(f"{title} {safe_text}")
    merged: list[str] = []
    for t in [
        x.upper().replace(".ME", "") for x in analysis.get("tickers", [])
    ] + rule_tickers:
        if t and t not in merged:
            merged.append(t)
    analysis["tickers"] = merged
    return analysis
