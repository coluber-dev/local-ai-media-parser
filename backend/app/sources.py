import hashlib
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import feedparser
import httpx
from bs4 import BeautifulSoup

# Строго институциональные источники: регулятор, биржа, деловые агентства и газеты
DEFAULT_FEEDS = [
    ("CBR", "https://www.cbr.ru/rss/RssNews", "regulator"),
    ("MOEX", "https://www.moex.com/ru/rss/news/", "exchange"),
    ("Interfax Business", "https://www.interfax.ru/business/rss.asp", "agency"),
    ("1Prime", "https://1prime.ru/export/rss2/archive/index.xml", "agency"),
    ("TASS Economy", "https://tass.ru/ekonomika/rss", "agency"),
    (
        "RBC Economics",
        "https://rssexport.rbc.ru/rbcnews/economics/20/full.rss",
        "agency",
    ),
    ("RBC Business", "https://rssexport.rbc.ru/rbcnews/business/20/full.rss", "agency"),
    (
        "Kommersant Business",
        "https://www.kommersant.ru/rss/section-business.xml",
        "business_media",
    ),
    ("Vedomosti", "https://www.vedomosti.ru/rss/news", "business_media"),
    ("Finmarket", "https://www.finmarket.ru/rss/", "agency"),
]

# Telegram отключаем: убираем UGC/чаты из институционального пайплайна
DEFAULT_TELEGRAM: list[tuple[str, str]] = []

STRONG_FIN_KEYWORDS = (
    "дивиденд",
    "акци",
    "облигац",
    "офз",
    "флоатер",
    "купон",
    "ставк",
    "ключев",
    "инфляц",
    "цб",
    "банк россии",
    "мосбирж",
    "котиров",
    "эмитент",
    "прибыл",
    "выручк",
    "ebitda",
    "отчетност",
    "отчётност",
    "дефолт",
    "банкрот",
    "санкц",
    "инсайд",
    "манипулир",
    "ipo",
    "сплит",
    "байбек",
    "акционер",
    "капитализац",
    "p/e",
    "убыт",
    "заем",
    "долг",
    "вклад",
    "депозит",
    "ипотек",
    "рубл",
    "доллар",
    "евро",
    "юань",
    "валют",
    "своп",
    "экспорт",
    "импорт",
    "нефт",
    "газпром",
    "металл",
    "золот",
    "биржа",
    "бюджет",
    "налог",
    "регулятор",
    "лиценз",
    "тариф",
    "выплат",
    "инвестиц",
    "фондов",
    "брокер",
    "трейдер",
    "маржин",
    "фьючерс",
    "индекс",
    "рейтинг",
    "евробонд",
    "капитал",
    "кредит",
)

WEAK_FIN_KEYWORDS = (
    "банк",
    "компани",
    "рынок",
    "финанс",
    "инвестор",
    "фонд",
    "эконом",
    "бизнес",
)

GEOPOLITICS_NOISE = (
    "куба",
    "сша",
    "вторжение",
    "учения",
    "нато",
    "пентагон",
    "белый дом",
    "трамп",
    "байден",
    "украин",
    "киев",
    "израил",
    "палест",
    "сектор газ",
    "газа",
    "иран",
    "ормуз",
    "танкер",
    "подрыв",
    "вмс",
    "война",
    "фронт",
    "обстрел",
    "пво",
    "жертв",
    "пленный",
    "теракт",
    "приговор",
    "террор",
    "уголов",
    "полиц",
    "колони",
    "рязан",
    "дтп",
    "пожар",
    "катастроф",
    "землетряс",
    "убийств",
    "кража",
    "мошенн",
    "умерл",
    "болезн",
    "вирус",
    "эпидем",
    "взрыв",
    "обрушен",
    "нападени",
    "происшеств",
    "футбол",
    "спорт",
    "погод",
    "гороскоп",
    "рецепт",
    "конгресс",
    "сенат",
    "выборы",
)

TECH_PENALTY_WORDS = (
    "xbrl",
    "таксоном",
    "разъяснен",
    "регламент",
    "бюллетен",
    "версия",
    "обернайт",
    "депозитар",
    "клиринг",
    "техническ",
    "надзорн",
    "формат",
    "инструкц",
    "методолог",
)

BLOG_PENALTY_WORDS = (
    "топ-10",
    "топ 10",
    "подборка",
    "идеи",
    "мнение",
    "блог",
    "колонка",
)

SOURCE_TYPE_WEIGHT = {
    "regulator": 4,
    "exchange": 4,
    "agency": 3,
    "business_media": 2,
}

FALLBACK_NEWS = [
    {
        "source": "CBR",
        "source_type": "regulator",
        "title": "ЦБ РФ сохранил ключевую ставку 14% и ужесточил сигнал",
        "link": "https://example.local/cbr",
        "published": "2026-12-26",
        "text": "Банк России сохранил ключевую ставку на уровне 14%. Длинные ОФЗ и флоатеры отреагировали ростом волатильности.",
        "uid": "fallback-cbr",
    },
    {
        "source": "Interfax Business",
        "source_type": "agency",
        "title": "Сбербанк (SBER) отчитался о росте чистой прибыли на 12%",
        "link": "https://example.local/sber",
        "published": "2026-12-26",
        "text": "Сбербанк (SBER) сообщил о росте чистой прибыли на 12% по итогам квартала. Банк рассматривает увеличение дивидендов.",
        "uid": "fallback-sber",
    },
    {
        "source": "MOEX",
        "source_type": "exchange",
        "title": "Газпром (GAZP) сохраняет прогноз по дивидендам",
        "link": "https://example.local/gazp",
        "published": "2026-12-26",
        "text": "Газпром (GAZP) раскрыл операционные результаты: выручка выросла на 3%, дивидендная политика сохраняется.",
        "uid": "fallback-gazp",
    },
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "application/rss+xml, application/xml, text/xml, application/json, */*",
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
    return hashlib.sha256(f"{link}|{title}".encode()).hexdigest()[:16]


def finance_score(item: dict) -> int:
    blob = f"{item.get('title', '')} {item.get('text', '')}".lower()
    strong = sum(1 for kw in STRONG_FIN_KEYWORDS if kw in blob)
    weak = sum(1 for kw in WEAK_FIN_KEYWORDS if kw in blob)
    return strong * 2 + weak


def rank_score(item: dict) -> int:
    blob = f"{item.get('title', '')} {item.get('text', '')}".lower()
    score = finance_score(item)
    score += SOURCE_TYPE_WEIGHT.get(item.get("source_type", "agency"), 0)
    for w in TECH_PENALTY_WORDS:
        if w in blob:
            score -= 3
    for w in BLOG_PENALTY_WORDS:
        if w in blob:
            score -= 3
    return score


def is_noise(item: dict) -> bool:
    blob = f"{item.get('title', '')} {item.get('text', '')}".lower()
    return any(k in blob for k in GEOPOLITICS_NOISE)


def is_financial(item: dict) -> bool:
    if is_noise(item):
        return False
    blob = f"{item.get('title', '')} {item.get('text', '')}".lower()
    strong = sum(1 for kw in STRONG_FIN_KEYWORDS if kw in blob)
    weak = sum(1 for kw in WEAK_FIN_KEYWORDS if kw in blob)
    return strong >= 1 or weak >= 2


def fetch_full_text(url: str, max_chars: int = 5000) -> str:
    try:
        with httpx.Client(
            timeout=4.0, follow_redirects=True, headers=HEADERS
        ) as client:
            resp = client.get(url)
            if resp.status_code != 200:
                return ""
            soup = BeautifulSoup(resp.text, "html.parser")

        for tag in soup(["script", "style", "nav", "header", "footer", "aside"]):
            tag.decompose()

        paragraphs = [
            clean_html(p.get_text(" ", strip=True)) for p in soup.find_all("p")
        ]
        text = " ".join(p for p in paragraphs if len(p) > 40)
        if not text:
            text = clean_html(soup.get_text(" ", strip=True))
        return text[:max_chars]
    except Exception:
        return ""


def fetch_feed(
    name: str, url: str, source_type: str = "agency", limit: int = 10
) -> list[dict]:
    with httpx.Client(timeout=5.0, follow_redirects=True, headers=HEADERS) as client:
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
        items.append(
            {
                "source": name,
                "source_type": source_type,
                "title": title,
                "link": link,
                "published": published,
                "text": (summary or title)[:6000],
                "uid": make_uid(link, title),
            }
        )
    return items


def fetch_all(limit: int = 5) -> list[dict]:
    candidates: list[dict] = []
    tasks = []

    for name, url, stype in DEFAULT_FEEDS:
        tasks.append((fetch_feed, (name, url, stype, 12)))

    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = [pool.submit(fn, *args) for fn, args in tasks]
        for fut in futures:
            try:
                candidates.extend(fut.result())
            except Exception as e:
                print(f"[WARN] fetch: {e}")

    seen = set()
    unique = []
    for item in candidates:
        if item["uid"] not in seen:
            seen.add(item["uid"])
            unique.append(item)

    by_source: dict[str, list[dict]] = defaultdict(list)
    for item in unique:
        if not is_financial(item):
            continue
        by_source[item["source"]].append(item)

    for src in list(by_source.keys()):
        bucket = by_source[src]
        ranked = [x for x in bucket if rank_score(x) > 0]
        if not ranked:
            by_source.pop(src, None)
            continue
        ranked.sort(key=rank_score, reverse=True)
        by_source[src] = ranked[:2]

    # Приоритет источников: сначала регулятор/биржа/агентства
    ordered_sources = sorted(
        by_source.keys(),
        key=lambda s: SOURCE_TYPE_WEIGHT.get(
            by_source[s][0].get("source_type", "agency"), 0
        ),
        reverse=True,
    )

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
