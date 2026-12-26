# Local AI Media Parser

Локальный on-premise пайплайн для мониторинга финансовых новостей: **институциональные RSS (ЦБ, MOEX, деловые агентства) → локальная LLM (Ollama + Ministral 8B) → строгий JSON → котировки Tinkoff / MOEX → дашборд на React**.

Данные и инференс не покидают вашу машину (протестировано на RTX 5070, 12 GB VRAM).

![Dashboard](docs/dashboard.png)

## Архитектура

```mermaid
flowchart LR
    A["RSS: ЦБ, MOEX, Интерфакс Бизнес, Прайм, ТАСС, РБК, Коммерсантъ Бизнес, Ведомости, Финмаркет"] --> C[Python sources: фильтр шума + round-robin]
    C --> D["Ollama (parser / Ministral 3 8B, num_ctx=16384, temp=0.0)"]
    D -->|Structured Output JSON| E[FastAPI]
    E -->|Tinkoff Invest API / MOEX ISS| F[(Котировки + Фундаментал)]
    E --> G[(SQLite history.db)]
    E --> H["React + TypeScript + Vite + Recharts"]
```

## Возможности

- **Только институциональные источники:** ЦБ РФ, MOEX, Интерфакс Бизнес, 1Prime, ТАСС Экономика, РБК Экономика/Бизнес, Коммерсантъ Бизнес, Ведомости, Финмаркет. Блоги, UGC и Telegram-чаты исключены.
- **Structured Output:** локальная 8B-модель возвращает JSON строго по Pydantic-схеме (`NewsAnalysis`) при `temperature=0.0`, `seed=42`, `num_ctx=16384`.
- **Гибридное извлечение тикеров:** LLM + детерминированные правила («Сбербанк» → `SBER`, «Роснефть» → `ROSN`, «Софтлайн» → `SOFL` и т.д.).
- **Классификация новости:** `event_type` (`dividends`, `earnings`, `bonds`, `insider`, `macro`, `sanctions`, `m_and_a`, `regulation`, `management`, `default`, `other`), `sentiment`, `importance` (`high/medium/low`), `audience` (`market/regulatory/technical/retail`).
- **Числовые факты с контекстом:** `numbers: [{value, label}]` вместо голых строк.
- **Шум-фильтр и ранжирование:** отсечение геополитики/происшествий, технической регуляторики (XBRL, свопы обернайт) и блог-подборок; вес по типу источника (`regulator` / `exchange` / `agency` / `business_media`).
- **Котировки:** Tinkoff Invest API (основной) + MOEX ISS (fallback), кэш 10 минут, учёт `days` в кэше.
- **Фундаментал (TradingView-style):** цена, изм. 30д, капитализация, `P/E`, `P/B`, `ROE`, `Net Margin`, див. доходность, `52w High/Low`, волатильность 30д, выручка, чистая прибыль, `EBITDA`, капитал, долг, `EPS`, `EV/EBITDA` + агрегированный новостной фон по тикеру.
- **SQLite-история и `/api/stats`:** счётчик обработанных новостей, средняя задержка LLM, распределение по событиям/тональности/источникам.
- **Кэш `/api/parse`** на 300 сек + флаг `force=true`.
- **Pytest на моках:** 4 теста без GPU и сети.

## Стек

- **Backend:** Python 3.14, FastAPI, Uvicorn, Pydantic, Ollama, httpx, feedparser, BeautifulSoup4, SQLite, truststore, pytest.
- **Frontend:** React 18, TypeScript, Vite, Recharts, lucide-react.
- **LLM:** Ollama + `ministral-3:8b` (профиль `parser`: Q4_K_M, 16K контекст, temp 0.0).

## Структура проекта

```text
local-ai-media-parser/
├── backend/
│   ├── app/
│   │   ├── main.py           # FastAPI-эндпоинты
│   │   ├── sources.py        # RSS, фильтр шума, round-robin
│   │   ├── llm.py            # Ollama + Structured Output
│   │   ├── schemas.py        # Pydantic-схема NewsAnalysis
│   │   ├── market.py         # Tinkoff Invest API + MOEX ISS
│   │   ├── fundamentals.py   # Мультипликаторы и отчётность
│   │   └── storage.py        # SQLite история и статистика
│   ├── modelfiles/
│   │   └── parser.Modelfile
│   ├── tests/
│   │   └── test_core.py
│   └── requirements.txt
├── frontend/
│   └── src/App.tsx
├── scripts/
│   ├── setup.bat
│   └── run_backend.bat
├── docs/
│   └── dashboard.png
├── .env.example
├── .gitignore
├── pytest.ini
└── README.md
```

## Быстрый старт

Требования:

- Windows 10/11, Python 3.11+ (`py` launcher), Node.js 20+ и npm, Git.
- Ollama с моделью `ministral-3:8b` (установка на диск D: или стандартная).
- Read-only токен Т-Инвестиций (для котировок и дивидендов).

Установка:

```cmd
git clone https://github.com/<username>/local-ai-media-parser.git
cd local-ai-media-parser
scripts\setup.bat
copy .env.example .env
```

В файле `.env` укажи токен:

```env
OLLAMA_HOST=http://127.0.0.1:11434
OLLAMA_MODEL=parser
TINKOFF_TOKEN=твой_read_only_токен
```

Запуск в двух окнах:

```cmd
:: Окно 1 — бэкенд
scripts\run_backend.bat

:: Окно 2 — фронтенд
cd frontend
npm run dev
```

Открыть дашборд: `http://localhost:5173`  
Swagger UI: `http://127.0.0.1:8000/docs`

Тесты:

```cmd
.venv\Scripts\pytest.exe -q
```

## Эндпоинты API

| Метод | Путь                                             | Описание                                   |
| :---- | :----------------------------------------------- | :----------------------------------------- |
| GET   | `/api/health`                                    | Статус сервера + версия                    |
| GET   | `/api/parse?limit=5&force=false`                 | Сбор и анализ новостей (кэш 300 сек)       |
| GET   | `/api/chart/{ticker}?source=tinkoff\|auto\|moex` | Дневные свечи за 30 дней                   |
| GET   | `/api/fundamentals/{ticker}`                     | Мультипликаторы, отчётность, новостной фон |
| GET   | `/api/stats`                                     | Агрегированная статистика из SQLite        |
| GET   | `/api/history?limit=20`                          | История обработанных новостей              |
| GET   | `/api/tickers`                                   | Список тикеров по умолчанию                |

## Design decisions

- **Локальная 8B вместо облака:** приватность (новости и портфель не уходят наружу), нулевая стоимость токенов, воспроизводимость на consumer-GPU.
- **Python считает, LLM извлекает:** 8B-модель склонна ошибаться в арифметике, поэтому мультипликаторы, свечи и волатильность считаются в Python; LLM отвечает только за извлечение сущностей по JSON-схеме.
- **`temperature=0.0`, `seed=42`:** стабильный и повторяемый JSON.
- **Tinkoff основной, MOEX fallback:** Tinkoff REST быстрый и стабильный; MOEX ISS оставлен как официальный источник биржи.
- **`truststore`:** стандартный `certifi` в Python не доверяет сертификатам НУЦ Минцифры, из-за чего MOEX ISS падал с SSL-ошибкой; `truststore` подхватывает системное хранилище Windows.
- **Round-robin + `source_type`:** чередование источников и веса по типу (`regulator` / `exchange` / `agency` / `business_media`) дают сбалансированную ленту без доминирования одного сайта.
- **`importance` / `audience`:** позволяют отделить рыночные события (дивиденды, ставка, отчётность) от технической регуляторики (XBRL, свопы обернайт).

## Ограничения и Roadmap

- [ ] Полная отчётность из e-disclosure / Tinkoff Fundamentals вместо reference-модели по части эмитентов.
- [ ] Планировщик (APScheduler / cron) вместо ручной кнопки в UI.
- [ ] Расширение списка источников (Федресурс, арбитраж, e-disclosure, Яндекс.Новости).
- [ ] Docker-compose для backend + frontend.
- [ ] RAG по архиву новостей (вынесено в отдельный репозиторий).

## Безопасность и приватность

- Секреты (`TINKOFF_TOKEN`, `OLLAMA_*`) хранятся только в `.env`, который исключён из Git.
- Токен Т-Инвестиций используется в режиме **read-only** и действует 3 месяца с даты последнего использования.
- Никакие новости, документы или запросы не отправляются в облачные LLM и сторонние сервисы, кроме запросов к RSS-лентам и API котировок.

## Лицензия

MIT. Используемые модели: Ministral 3 8B (проверяйте условия лицензии Mistral перед коммерческим использованием).

## Как использовался ИИ

Проект собран в режиме AI-assisted development: код генерировался с помощью ИИ-ассистента, при этом постановка задачи, выбор архитектуры, настройка локального окружения (Ollama на D:, RTX 5070, профиль `parser` 16K), отладка (VPN/fake-IP, сертификаты НУЦ, галлюцинации классификатора, фильтрация шума) и верификация результата выполнены автором.
