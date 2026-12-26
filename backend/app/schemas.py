from typing import Literal
from pydantic import BaseModel, Field


class NumberFact(BaseModel):
    value: str = Field(
        description="Число, сумма, процент или дата, например '12%', '470 000 руб.'"
    )
    label: str = Field(
        description="Короткое пояснение, к чему относится число, например 'рост чистой прибыли'"
    )


class NewsAnalysis(BaseModel):
    title: str = Field(description="Заголовок новости")
    summary: str = Field(description="Суть в 1-2 предложениях. Не пиши 'нет данных'")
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
    ] = Field(
        description="Тип события. Если новость не про бизнес/финансы/экономику — строго other"
    )
    sentiment: Literal["positive", "neutral", "negative"] = Field(
        description="Тональность новости",
    )
    numbers: list[NumberFact] = Field(
        default_factory=list,
        description="Извлечённые числовые факты с короткими пояснениями",
    )
    importance: Literal["high", "medium", "low"] = Field(
        default="medium",
        description="Важность новости для рынка/аналитика",
    )
    audience: Literal["market", "regulatory", "technical", "retail"] = Field(
        default="market",
        description="Основная аудитория новости",
    )
