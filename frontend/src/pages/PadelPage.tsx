import { useEffect, useMemo, useState } from 'react';
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { fetchPadelStats, type PadelDay, type PadelStats } from '../api';
import { useLocale } from '../i18n';
import type { MessageKey } from '../i18n/messages';

type Period = 'today' | 'week' | 'month' | 'year' | 'all';
const PERIODS: Period[] = ['today', 'week', 'month', 'year', 'all'];

const DAY = 86400000;
const iso = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const atNoon = (s: string) => new Date(`${s}T12:00:00`);
const startOfWeek = (d: Date) => {
  const x = new Date(d.getFullYear(), d.getMonth(), d.getDate(), 12);
  x.setDate(x.getDate() - ((x.getDay() + 6) % 7));
  return x;
};

/** [start, end) of a period, and of the one before it, as ISO dates. */
function ranges(period: Period, now: Date, first: string): { cur: [string, string]; prev: [string, string] | null } {
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 12);
  const tomorrow = new Date(today.getTime() + DAY);
  if (period === 'today') return { cur: [iso(today), iso(tomorrow)], prev: [iso(new Date(today.getTime() - DAY)), iso(today)] };
  if (period === 'week') {
    const s = startOfWeek(today);
    return { cur: [iso(s), iso(tomorrow)], prev: [iso(new Date(s.getTime() - 7 * DAY)), iso(s)] };
  }
  if (period === 'month') {
    const s = new Date(today.getFullYear(), today.getMonth(), 1, 12);
    const p = new Date(today.getFullYear(), today.getMonth() - 1, 1, 12);
    return { cur: [iso(s), iso(tomorrow)], prev: [iso(p), iso(s)] };
  }
  if (period === 'year') {
    const s = new Date(today.getFullYear(), 0, 1, 12);
    return { cur: [iso(s), iso(tomorrow)], prev: [iso(new Date(today.getFullYear() - 1, 0, 1, 12)), iso(s)] };
  }
  return { cur: [first, iso(tomorrow)], prev: null };
}

const inRange = (days: PadelDay[], [a, b]: [string, string]) => days.filter((d) => d.date >= a && d.date < b);

export default function PadelPage() {
  const { t, locale } = useLocale();
  const [stats, setStats] = useState<PadelStats | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [period, setPeriod] = useState<Period>('month');

  useEffect(() => {
    fetchPadelStats()
      .then(setStats)
      .catch((e) => setError(String(e?.response?.data?.detail || e.message || e)));
  }, []);

  const tag = locale === 'fr' ? 'fr-FR' : 'en-GB';
  const fmtMin = (min: number) =>
    min >= 60 ? `${Math.floor(min / 60)} h ${String(Math.round(min % 60)).padStart(2, '0')}` : `${Math.round(min)} min`;
  const fmtDate = (d: string, opts: Intl.DateTimeFormatOptions = { weekday: 'short', day: 'numeric', month: 'short' }) =>
    atNoon(d).toLocaleDateString(tag, opts);
  const gamesText = (n: number) => (n === 0 ? t('padel.noGame') : n === 1 ? t('padel.game') : t('padel.games', { n }));

  const days = stats?.days ?? [];
  const s = stats?.summary;
  const now = new Date();

  const view = useMemo(() => {
    if (!days.length) return null;
    const { cur, prev } = ranges(period, now, days[0].date);
    const here = inRange(days, cur);
    const before = prev ? inRange(days, prev) : [];
    const minutes = here.reduce((a, d) => a + d.minutes, 0);
    const kcal = here.reduce((a, d) => a + d.kcal, 0);
    const hrDays = here.filter((d) => d.meanHr);
    const hrMin = hrDays.reduce((a, d) => a + d.minutes, 0);
    const meanHr = hrMin ? Math.round(hrDays.reduce((a, d) => a + (d.meanHr || 0) * d.minutes, 0) / hrMin) : null;
    const maxHr = Math.max(0, ...here.map((d) => d.maxHr || 0)) || null;
    const longest = here.reduce<PadelDay | null>((a, d) => (!a || d.minutes > a.minutes ? d : a), null);

    // Chart: days for today/week, weeks for month, months for year/all
    let bars: { label: string; minutes: number; current: boolean }[] = [];
    let chartTitle: MessageKey = 'padel.hoursPerMonth';
    const byDate = new Map(days.map((d) => [d.date, d.minutes]));
    const today = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 12);
    if (period === 'today' || period === 'week') {
      chartTitle = 'padel.last14';
      bars = Array.from({ length: 14 }, (_, i) => {
        const d = new Date(today.getTime() - (13 - i) * DAY);
        return {
          label: d.toLocaleDateString(tag, { weekday: 'narrow' }),
          minutes: byDate.get(iso(d)) ?? 0,
          current: period === 'today' ? i === 13 : d >= startOfWeek(today),
        };
      });
    } else if (period === 'month') {
      chartTitle = 'padel.last12w';
      const w0 = startOfWeek(today);
      bars = Array.from({ length: 12 }, (_, i) => {
        const s0 = new Date(w0.getTime() - (11 - i) * 7 * DAY);
        const e0 = new Date(s0.getTime() + 7 * DAY);
        return {
          label: i % 2 === 1 ? s0.toLocaleDateString(tag, { day: 'numeric', month: 'numeric' }) : '',
          minutes: inRange(days, [iso(s0), iso(e0)]).reduce((a, d) => a + d.minutes, 0),
          current: i === 11,
        };
      });
    } else {
      const months = (stats?.months ?? []).filter((m) => period === 'all' || m.month.startsWith(String(today.getFullYear())));
      bars = months.map((m, i) => ({
        label: atNoon(`${m.month}-01`).toLocaleDateString(tag, { month: 'short' }),
        minutes: m.hours * 60,
        current: i === months.length - 1,
      }));
    }

    return {
      minutes,
      kcal,
      games: here.length,
      meanHr,
      maxHr,
      longest,
      prevMinutes: prev ? before.reduce((a, d) => a + d.minutes, 0) : null,
      list: [...here].reverse(),
      bars,
      chartTitle,
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [days, period, tag, stats]);

  const vsKey: Partial<Record<Period, MessageKey>> = {
    today: 'padel.vsYesterday',
    week: 'padel.vsLastWeek',
    month: 'padel.vsLastMonth',
    year: 'padel.vsLastYear',
  };
  const maxDay = Math.max(1, ...(stats?.weekdays ?? [0]));
  const weekdayNames = Array.from({ length: 7 }, (_, i) =>
    new Date(2026, 0, 5 + i).toLocaleDateString(tag, { weekday: 'narrow' })
  );

  return (
    <div className="padel-page">
      <header className="padel-head">
        <h1>{t('padel.title')}</h1>
        <div className="padel-seg" role="tablist">
          {PERIODS.map((p) => (
            <button
              key={p}
              role="tab"
              aria-selected={period === p}
              className={period === p ? 'on' : ''}
              onClick={() => setPeriod(p)}
            >
              {t(`padel.${p}` as MessageKey)}
            </button>
          ))}
        </div>
      </header>

      {error ? <p className="error">{error}</p> : null}
      {stats && !s ? <p className="muted">{t('padel.empty')}</p> : null}

      {view && s ? (
        <>
          <section className="padel-hero">
            <div className="padel-hero-main">
              <strong>{view.minutes ? fmtMin(view.minutes) : '0 h'}</strong>
              <span>
                {gamesText(view.games)}
                {view.kcal ? ` · ${view.kcal} kcal` : ''}
              </span>
            </div>
            {view.prevMinutes != null && vsKey[period] ? (
              <em className={view.minutes >= view.prevMinutes ? 'up' : 'down'}>
                {t(vsKey[period]!, { v: view.prevMinutes ? fmtMin(view.prevMinutes) : '0 h' })}
              </em>
            ) : null}
            {view.meanHr ? (
              <div className="padel-hr">
                <span>♥ {view.meanHr}</span>
                <small>
                  bpm{view.maxHr ? ` · max ${view.maxHr}` : ''}
                </small>
              </div>
            ) : null}
          </section>

          <section className="padel-card">
            <span className="padel-label">{t(view.chartTitle)}</span>
            <ResponsiveContainer width="100%" height={180}>
              <BarChart data={view.bars.map((b) => ({ ...b, hours: Math.round((b.minutes / 60) * 10) / 10 }))} margin={{ top: 12, right: 4, left: -28, bottom: 0 }}>
                <XAxis dataKey="label" tick={{ fill: '#8CA0BC', fontSize: 11 }} axisLine={false} tickLine={false} interval={0} />
                <YAxis
                  tick={{ fill: '#5B6B82', fontSize: 11 }}
                  axisLine={false}
                  tickLine={false}
                  allowDecimals={false}
                  unit=" h"
                />
                <Tooltip
                  cursor={{ fill: 'rgba(0, 229, 255, 0.06)' }}
                  contentStyle={{ background: '#132036', border: '1px solid #1E3350', borderRadius: 10, color: '#E6F4FF' }}
                  formatter={(v: any) => [fmtMin(Number(v) * 60), t('padel.title')]}
                />
                <Bar dataKey="hours" radius={[6, 6, 2, 2]} maxBarSize={30}>
                  {view.bars.map((b, i) => (
                    <Cell key={i} fill={b.current ? '#00E5FF' : 'rgba(0, 229, 255, 0.35)'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </section>

          <div className="padel-tiles">
            <div className="padel-tile">
              <span>{t('padel.avgMonth')}</span>
              <strong>
                {s.avgHoursPerMonth}
                <small> h</small>
              </strong>
            </div>
            <div className="padel-tile">
              <span>{t('padel.avgGame')}</span>
              <strong>{fmtMin(s.avgSessionMin)}</strong>
            </div>
            <div className="padel-tile">
              <span>{t('padel.perWeek')}</span>
              <strong>
                {s.perWeek}
                <small> ×</small>
              </strong>
            </div>
            <div className="padel-tile">
              <span>{t('padel.longest')}</span>
              <strong>{fmtMin(s.longestMin)}</strong>
              <em>{fmtDate(s.longestDate, { day: 'numeric', month: 'short' })}</em>
            </div>
          </div>

          <section className="padel-card">
            <span className="padel-label">{t('padel.whenYouPlay')}</span>
            <div className="padel-days">
              {(stats?.weekdays ?? []).map((n, i) => (
                <div key={i} className="padel-day">
                  <div className="padel-dot" style={{ opacity: n ? 0.25 + 0.75 * (n / maxDay) : 0.08 }}>
                    {n || ''}
                  </div>
                  <span>{weekdayNames[i]}</span>
                </div>
              ))}
            </div>
          </section>

          {view.list.length ? (
            <section className="padel-card">
              <span className="padel-label">{t('padel.recentGames')}</span>
              <ul className="padel-games">
                {view.list.slice(0, 40).map((g) => (
                  <li key={g.date}>
                    <span>{fmtDate(g.date)}</span>
                    <strong>{fmtMin(g.minutes)}</strong>
                    <small>
                      {g.kcal ? `${g.kcal} kcal` : ''}
                      {g.meanHr ? ` · ♥ ${g.meanHr}` : ''}
                    </small>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
