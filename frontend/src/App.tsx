import { useEffect, useRef, useState } from 'react';
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from 'recharts';
import { RefreshCw, Newspaper, TrendingUp, Cpu, AlertCircle, BarChart3 } from 'lucide-react';

type Sentiment = 'positive' | 'neutral' | 'negative';
type ChartSource = 'tinkoff' | 'auto' | 'moex';

interface NumberFact {
  value: string;
  label: string;
}

interface NewsAnalysis {
  title: string;
  summary: string;
  tickers: string[];
  companies: string[];
  event_type: string;
  sentiment: Sentiment;
  numbers: NumberFact[];
  importance: string;
  audience: string;
}

interface ChartPoint {
  date: string;
  close: number;
}
interface ChartData {
  ticker: string;
  source: string | null;
  points: ChartPoint[];
  error: string | null;
}

interface NewsItem {
  uid?: string;
  source: string;
  title: string;
  link: string;
  published: string;
  text: string;
  analysis: NewsAnalysis | null;
  chart: ChartData | null;
  error: string | null;
}

interface StatsData {
  total_processed: number;
  avg_latency_ms: number;
  by_event_type: Record<string, number>;
  by_sentiment: Record<string, number>;
  by_source: Record<string, number>;
}

interface FundamentalsData {
  ticker: string;
  company: string;
  sector: string;
  currency: string;
  price: number | null;
  return_30d_pct: number | null;
  volatility_30d_pct: number | null;
  high_52w: number | null;
  low_52w: number | null;
  market_cap: number | null;
  metrics: {
    pe: number | null;
    pb: number | null;
    roe_pct: number | null;
    net_margin_pct: number | null;
    eps: number | null;
    ev_ebitda: number | null;
    dividend_yield_pct: number | null;
  };
  statement: {
    revenue: number | null;
    net_income: number | null;
    ebitda: number | null;
    equity: number | null;
    debt: number | null;
    dividend_ttm: number | null;
  };
  metrics_source: string;
  news_stats: {
    total: number;
    positive: number;
    neutral: number;
    negative: number;
    sentiment_score: number;
  };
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
};

const IMPORTANCE_LABELS: Record<string, string> = {
  high: 'Высокая важность',
  medium: 'Средняя важность',
  low: 'Низкая важность',
};

const AUDIENCE_LABELS: Record<string, string> = {
  market: 'Рынок',
  regulatory: 'Регуляторика',
  technical: 'Техническое',
  retail: 'Розница',
};

function sentimentClass(s: Sentiment) {
  if (s === 'positive') return 'badge badge-green';
  if (s === 'negative') return 'badge badge-red';
  return 'badge badge-slate';
}

function importanceClass(s: string) {
  if (s === 'high') return 'badge badge-red';
  if (s === 'medium') return 'badge badge-amber';
  return 'badge badge-slate';
}

function fmtBig(n: number | null): string {
  if (n === null || n === undefined) return '—';
  const abs = Math.abs(n);
  if (abs >= 1e12) return (n / 1e12).toFixed(2) + ' трлн';
  if (abs >= 1e9) return (n / 1e9).toFixed(2) + ' млрд';
  if (abs >= 1e6) return (n / 1e6).toFixed(1) + ' млн';
  return n.toLocaleString('ru-RU', { maximumFractionDigits: 2 });
}

function fmtNum(n: number | null, suffix = ''): string {
  if (n === null || n === undefined) return '—';
  return n.toFixed(2) + suffix;
}

export default function App() {
  const [tickers, setTickers] = useState<string[]>(['SBER', 'GAZP', 'LKOH', 'YDEX', 'VTBR']);
  const [activeTicker, setActiveTicker] = useState('SBER');
  const [chartSource, setChartSource] = useState<ChartSource>('tinkoff');
  const [chart, setChart] = useState<ChartData | null>(null);
  const [chartLoading, setChartLoading] = useState(false);
  const [fund, setFund] = useState<FundamentalsData | null>(null);
  const [news, setNews] = useState<NewsItem[]>([]);
  const [stats, setStats] = useState<StatsData | null>(null);
  const [loadingNews, setLoadingNews] = useState(false);
  const [cachedHint, setCachedHint] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const chartReqId = useRef(0);
  const newsReqId = useRef(0);
  const fundReqId = useRef(0);

  async function loadChart(ticker: string, source: ChartSource) {
    const reqId = ++chartReqId.current;
    setChartLoading(true);
    setError(null);
    try {
      const res = await fetch(`/api/chart/${ticker}?source=${source}`);
      const data = await res.json();
      if (reqId !== chartReqId.current) return;
      if (!res.ok) throw new Error(data.detail || 'Ошибка загрузки графика');
      setChart(data);
    } catch (e: any) {
      if (reqId !== chartReqId.current) return;
      setChart(null);
      setError(e.message);
    } finally {
      if (reqId === chartReqId.current) setChartLoading(false);
    }
  }

  async function loadFundamentals(ticker: string) {
    const reqId = ++fundReqId.current;
    try {
      const res = await fetch(`/api/fundamentals/${ticker}`);
      const data = await res.json();
      if (reqId !== fundReqId.current) return;
      if (res.ok) setFund(data);
    } catch {
      // ignore
    }
  }

  async function loadNews(limit = 5, force = false) {
    const reqId = ++newsReqId.current;
    setLoadingNews(true);
    setError(null);
    try {
      const res = await fetch(`/api/parse?limit=${limit}&force=${force}`);
      const data = await res.json();
      if (reqId !== newsReqId.current) return;
      if (!res.ok) throw new Error(data.detail || 'Ошибка парсинга новостей');
      setNews(data.items || []);
      setCachedHint(Boolean(data.cached));
      const stRes = await fetch('/api/stats');
      if (stRes.ok) setStats(await stRes.json());
    } catch (e: any) {
      if (reqId !== newsReqId.current) return;
      setError(e.message);
    } finally {
      if (reqId === newsReqId.current) setLoadingNews(false);
    }
  }

  function selectTicker(t: string) {
    const clean = t.toUpperCase();
    setActiveTicker(clean);
    loadChart(clean, chartSource);
    loadFundamentals(clean);
  }

  function selectSource(s: ChartSource) {
    setChartSource(s);
    loadChart(activeTicker, s);
  }

  useEffect(() => {
    fetch('/api/tickers')
      .then((r) => r.json())
      .then((d) => {
        if (d.tickers?.length) setTickers(d.tickers);
      })
      .catch(() => {});
    loadChart('SBER', 'tinkoff');
    loadFundamentals('SBER');
    loadNews(5, false);
  }, []);

  const lastPrice = chart?.points?.length ? chart.points[chart.points.length - 1].close : null;

  return (
    <div className="container">
      <header className="header">
        <div className="brand">
          <Cpu size={26} color="#60a5fa" />
          <div>
            <h1>Local AI Media Parser</h1>
            <div className="subtitle">
              Ministral 8B (Ollama) • Институциональные RSS (ЦБ, MOEX, агентства) • Tinkoff / MOEX
            </div>
          </div>
        </div>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
          <span className="badge badge-green">100% Local AI</span>
          <button className="btn" onClick={() => loadNews(5, true)} disabled={loadingNews}>
            <RefreshCw size={16} />
            {loadingNews ? 'Анализ (10–25с)...' : 'Запустить парсер'}
          </button>
        </div>
      </header>

      {stats && (
        <div className="stats-strip">
          <span>
            Обработано: <b>{stats.total_processed}</b>
          </span>
          <span>
            Средняя задержка LLM: <b>{stats.avg_latency_ms} мс</b>
          </span>
          {Object.entries(stats.by_event_type)
            .slice(0, 5)
            .map(([k, v]) => (
              <span key={k} className="badge badge-slate">
                {EVENT_LABELS[k] || k}: {v}
              </span>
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
              <span className="muted">5 сводок · round-robin по институциональным RSS</span>
            </h2>

            {loadingNews && (
              <p className="muted">Собираем источники и прогоняем через Ministral...</p>
            )}
            {news.length === 0 && !loadingNews && <p className="muted">Новостей пока нет.</p>}

            {news.map((item, idx) => (
              <div
                key={item.uid || idx}
                className="card"
                style={{ background: '#0f172a', marginBottom: 12 }}
              >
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
                      <span className={importanceClass(item.analysis.importance)}>
                        {IMPORTANCE_LABELS[item.analysis.importance] || 'Средняя важность'}
                      </span>
                      <span className="badge badge-blue">
                        {AUDIENCE_LABELS[item.analysis.audience] || 'Рынок'}
                      </span>
                      {item.analysis.tickers.map((t) => (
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
              {tickers.map((t) => (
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
              {(['tinkoff', 'auto', 'moex'] as ChartSource[]).map((src) => (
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
                  <span>
                    Провайдер: <b>{chart.source}</b>
                  </span>
                  {lastPrice !== null && (
                    <span>
                      Последняя: <b>{lastPrice.toFixed(2)} ₽</b>
                    </span>
                  )}
                </div>
                <div style={{ width: '100%', height: 240 }}>
                  <ResponsiveContainer>
                    <AreaChart data={chart.points}>
                      <defs>
                        <linearGradient id="colorClose" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.4} />
                          <stop offset="95%" stopColor="#3b82f6" stopOpacity={0} />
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
                  <div
                    className={`fund-value ${fund.return_30d_pct && fund.return_30d_pct >= 0 ? 'pos' : 'neg'}`}
                  >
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
  );
}
