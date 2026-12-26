from pathlib import Path

ROOT = Path(__file__).resolve().parent / "frontend"

FILES = {
    "package.json": """{
  "name": "local-ai-media-parser-frontend",
  "private": true,
  "version": "0.1.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc && vite build",
    "preview": "vite preview"
  },
  "dependencies": {
    "lucide-react": "^0.460.0",
    "react": "^18.3.1",
    "react-dom": "^18.3.1",
    "recharts": "^2.15.0"
  },
  "devDependencies": {
    "@types/react": "^18.3.12",
    "@types/react-dom": "^18.3.1",
    "@vitejs/plugin-react": "^4.3.4",
    "typescript": "^5.7.2",
    "vite": "^6.0.1"
  }
}
""",
    "vite.config.ts": """import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
""",
    "tsconfig.json": """{
  "compilerOptions": {
    "target": "ES2020",
    "useDefineForClassFields": true,
    "lib": ["ES2020", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "skipLibCheck": true,
    "moduleResolution": "bundler",
    "allowImportingTsExtensions": true,
    "resolveJsonModule": true,
    "isolatedModules": true,
    "noEmit": true,
    "jsx": "react-jsx",
    "strict": true
  },
  "include": ["src"]
}
""",
    "index.html": """<!doctype html>
<html lang="ru">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Local AI Media Parser</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
""",
    "src/main.tsx": """import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import './index.css'

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)
""",
    "src/index.css": """:root {
  color-scheme: dark;
  font-family: 'Inter', system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
}

* {
  box-sizing: border-box;
  margin: 0;
  padding: 0;
}

body {
  background: #0b0f17;
  color: #e5e7eb;
  min-height: 100vh;
}

.container {
  max-width: 1400px;
  margin: 0 auto;
  padding: 24px;
}

.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 24px;
  padding-bottom: 16px;
  border-bottom: 1px solid #1f2937;
  gap: 16px;
  flex-wrap: wrap;
}

.brand {
  display: flex;
  align-items: center;
  gap: 12px;
}

.brand h1 {
  font-size: 22px;
  font-weight: 700;
  color: #f9fafb;
}

.subtitle {
  font-size: 13px;
  color: #9ca3af;
  margin-top: 2px;
}

.badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
}

.badge-green { background: #064e3b; color: #6ee7b7; }
.badge-blue { background: #1e3a8a; color: #93c5fd; }
.badge-red { background: #7f1d1d; color: #fca5a5; }
.badge-amber { background: #78350f; color: #fcd34d; }
.badge-slate { background: #1f2937; color: #cbd5e1; }

.btn {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  background: #2563eb;
  color: white;
  border: none;
  padding: 10px 16px;
  border-radius: 8px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.15s;
}

.btn:hover { background: #1d4ed8; }
.btn:disabled { background: #374151; cursor: not-allowed; opacity: 0.7; }

.grid {
  display: grid;
  grid-template-columns: 1.4fr 1fr;
  gap: 24px;
}

@media (max-width: 1024px) {
  .grid { grid-template-columns: 1fr; }
}

.card {
  background: #111827;
  border: 1px solid #1f2937;
  border-radius: 12px;
  padding: 18px;
  margin-bottom: 16px;
}

.card h2 {
  font-size: 16px;
  margin-bottom: 12px;
  color: #f3f4f6;
  display: flex;
  align-items: center;
  gap: 8px;
}

.news-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 8px;
  font-size: 12px;
  color: #9ca3af;
}

.news-title {
  font-size: 16px;
  font-weight: 600;
  color: #f9fafb;
  margin-bottom: 8px;
  line-height: 1.4;
}

.news-summary {
  font-size: 14px;
  color: #d1d5db;
  margin-bottom: 10px;
  line-height: 1.5;
}

.chips {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  margin-bottom: 10px;
}

.json-box {
  background: #030712;
  border: 1px solid #1f2937;
  border-radius: 8px;
  padding: 12px;
  font-family: monospace;
  font-size: 12px;
  color: #93c5fd;
  overflow-x: auto;
  white-space: pre-wrap;
  max-height: 260px;
  margin-top: 8px;
}

.ticker-row {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}

.ticker-btn {
  background: #1f2937;
  color: #e5e7eb;
  border: 1px solid #374151;
  padding: 6px 12px;
  border-radius: 8px;
  font-weight: 600;
  font-size: 13px;
  cursor: pointer;
}

.ticker-btn.active {
  background: #2563eb;
  border-color: #3b82f6;
  color: white;
}

.source-row {
  display: flex;
  gap: 6px;
  margin-bottom: 16px;
  align-items: center;
  font-size: 12px;
  color: #9ca3af;
}

.source-btn {
  background: #111827;
  color: #9ca3af;
  border: 1px solid #374151;
  padding: 4px 10px;
  border-radius: 6px;
  font-size: 12px;
  cursor: pointer;
}

.source-btn.active {
  background: #065f46;
  border-color: #10b981;
  color: #a7f3d0;
  font-weight: 600;
}

.muted {
  color: #9ca3af;
  font-size: 13px;
}
""",
    "src/App.tsx": """import { useEffect, useState } from 'react'
import {
  AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid
} from 'recharts'
import { RefreshCw, Newspaper, TrendingUp, Cpu, AlertCircle } from 'lucide-react'

type Sentiment = 'positive' | 'neutral' | 'negative'
type ChartSource = 'auto' | 'moex' | 'tinkoff' | 'yahoo'

interface NewsAnalysis {
  title: string
  summary: string
  tickers: string[]
  companies: string[]
  event_type: string
  sentiment: Sentiment
  numbers: string[]
}

interface ChartPoint {
  date: string
  close: number
}

interface ChartData {
  ticker: string
  source: string | null
  points: ChartPoint[]
  error: string | null
}

interface NewsItem {
  source: string
  title: string
  link: string
  published: string
  text: string
  analysis: NewsAnalysis | null
  chart: ChartData | null
  error: string | null
}

const EVENT_LABELS: Record<string, string> = {
  dividends: 'Дивиденды',
  earnings: 'Отчётность',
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

export default function App() {
  const [tickers, setTickers] = useState<string[]>(['SBER', 'GAZP', 'LKOH', 'YDEX', 'T'])
  const [activeTicker, setActiveTicker] = useState('SBER')
  const [chartSource, setChartSource] = useState<ChartSource>('auto')
  const [chart, setChart] = useState<ChartData | null>(null)
  const [chartLoading, setChartLoading] = useState(false)
  const [news, setNews] = useState<NewsItem[]>([])
  const [loadingNews, setLoadingNews] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function loadChart(ticker: string, source: ChartSource) {
    setChartLoading(true)
    setError(null)
    try {
      const res = await fetch(`/api/chart/${ticker}?source=${source}`)
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Ошибка загрузки графика')
      setChart(data)
    } catch (e: any) {
      setChart(null)
      setError(e.message)
    } finally {
      setChartLoading(false)
    }
  }

  async function loadNews(limit = 3) {
    setLoadingNews(true)
    setError(null)
    try {
      const res = await fetch(`/api/parse?limit=${limit}`)
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Ошибка парсинга новостей')
      setNews(data.items || [])
    } catch (e: any) {
      setError(e.message)
    } finally {
      setLoadingNews(false)
    }
  }

  useEffect(() => {
    fetch('/api/tickers')
      .then(r => r.json())
      .then(d => { if (d.tickers?.length) setTickers(d.tickers) })
      .catch(() => {})
    loadChart('SBER', 'auto')
    loadNews(2)
  }, [])

  function handleSelectTicker(t: string) {
    setActiveTicker(t)
    loadChart(t, chartSource)
  }

  function handleSelectSource(s: ChartSource) {
    setChartSource(s)
    loadChart(activeTicker, s)
  }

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
              Локальная Ministral (Ollama) • RSS-новости • MOEX / Tinkoff API • on-premise
            </div>
          </div>
        </div>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
          <span className="badge badge-green">100% Local AI</span>
          <button
            className="btn"
            onClick={() => loadNews(3)}
            disabled={loadingNews}
          >
            <RefreshCw size={16} />
            {loadingNews ? 'Анализ (10–25с)...' : 'Запустить парсер'}
          </button>
        </div>
      </header>

      {error && (
        <div className="card" style={{ borderColor: '#7f1d1d', color: '#fca5a5' }}>
          <AlertCircle size={16} style={{ display: 'inline', marginRight: 8 }} />
          {error}
        </div>
      )}

      <div className="grid">
        {/* Левая колонка: новости */}
        <section>
          <div className="card">
            <h2>
              <Newspaper size={18} /> Финансовые новости и извлечённые сущности
            </h2>

            {news.length === 0 && !loadingNews && (
              <p className="muted">Нажмите «Запустить парсер», чтобы собрать свежие новости.</p>
            )}
            {loadingNews && (
              <p className="muted">Собираем RSS и прогоняем через локальную Ministral...</p>
            )}

            {news.map((item, idx) => (
              <div
                key={idx}
                className="card"
                style={{ background: '#0f172a', marginBottom: 12 }}
              >
                <div className="news-meta">
                  <span className="badge badge-blue">{item.source}</span>
                  <span>{item.published}</span>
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
                        <span key={t} className="badge badge-green">{t}</span>
                      ))}
                    </div>
                    {item.analysis.numbers.length > 0 && (
                      <div className="chips">
                        {item.analysis.numbers.slice(0, 6).map((n, i) => (
                          <span key={i} className="badge badge-slate">{n}</span>
                        ))}
                      </div>
                    )}
                    <details>
                      <summary className="muted" style={{ cursor: 'pointer' }}>
                        Показать JSON от Ministral
                      </summary>
                      <pre className="json-box">
                        {JSON.stringify(item.analysis, null, 2)}
                      </pre>
                    </details>
                  </>
                ) : (
                  <p className="muted">Анализ недоступен{item.error ? `: ${item.error}` : ''}</p>
                )}
              </div>
            ))}
          </div>
        </section>

        {/* Правая колонка: график */}
        <section>
          <div className="card">
            <h2>
              <TrendingUp size={18} /> Котировки (30 дней)
            </h2>

            <div className="ticker-row">
              {tickers.map(t => (
                <button
                  key={t}
                  onClick={() => handleSelectTicker(t)}
                  className={`ticker-btn ${activeTicker === t ? 'active' : ''}`}
                >
                  {t}
                </button>
              ))}
            </div>

            <div className="source-row">
              <span>Источник:</span>
              {(['auto', 'moex', 'tinkoff', 'yahoo'] as ChartSource[]).map(src => (
                <button
                  key={src}
                  onClick={() => handleSelectSource(src)}
                  className={`source-btn ${chartSource === src ? 'active' : ''}`}
                >
                  {src.toUpperCase()}
                </button>
              ))}
            </div>

            {chartLoading && <p className="muted">Загрузка свечей...</p>}

            {chart && chart.points.length > 0 && !chartLoading && (
              <>
                <div className="news-meta" style={{ marginBottom: 12 }}>
                  <span className="badge badge-green">{chart.ticker}</span>
                  <span>Провайдер: <b>{chart.source}</b></span>
                  {lastPrice !== null && (
                    <span>Последняя: <b>{lastPrice.toFixed(2)} ₽</b></span>
                  )}
                </div>
                <div style={{ width: '100%', height: 300 }}>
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
                      <Tooltip
                        contentStyle={{ background: '#111827', border: '1px solid #374151' }}
                      />
                      <Area
                        type="monotone"
                        dataKey="close"
                        stroke="#60a5fa"
                        fillOpacity={1}
                        fill="url(#colorClose)"
                        name="Цена, ₽"
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </>
            )}

            {chart && chart.points.length === 0 && !chartLoading && (
              <p className="muted">{chart.error || 'Нет данных по тикеру'}</p>
            )}
          </div>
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

print("\nFrontend bootstrap complete.")
