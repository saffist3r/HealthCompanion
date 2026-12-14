import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Bar, BarChart, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { fetchPadelStats, type PadelStats } from '../../api';
import { useLocale } from '../../i18n';
import { Panel } from '../ui';

/** Padel month by month: average hours, this month, game length, when you play. */
export default function PadelPanel() {
  const { t, locale } = useLocale();
  const [stats, setStats] = useState<PadelStats | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchPadelStats()
      .then(setStats)
      .catch((e) => setError(String(e?.response?.data?.detail || e.message || e)));
  }, []);

  const tag = locale === 'fr' ? 'fr-FR' : 'en-GB';
  const months = useMemo(
    () =>
      (stats?.months ?? []).map((m) => ({
        ...m,
        label: new Date(`${m.month}-01T12:00:00`).toLocaleDateString(tag, { month: 'short' }),
      })),
    [stats, tag]
  );
  const weekdayNames = useMemo(
    () => Array.from({ length: 7 }, (_, i) => new Date(2026, 0, 5 + i).toLocaleDateString(tag, { weekday: 'narrow' })),
    [tag]
  );

  const s = stats?.summary;
  const fmtDate = (d: string) => new Date(`${d}T12:00:00`).toLocaleDateString(tag, { day: 'numeric', month: 'short' });
  const fmtMin = (min: number) => (min >= 60 ? `${Math.floor(min / 60)} h ${String(min % 60).padStart(2, '0')}` : `${min} min`);
  const maxDay = Math.max(1, ...(stats?.weekdays ?? [0]));

  return (
    <Panel
      title={t('padel.title')}
      subtitle={t('padel.subtitle')}
      className="padel-panel"
      action={
        <Link className="btn ghost" to="/padel">
          {t('padel.seeAll')}
        </Link>
      }
    >
      {error ? <p className="error">{error}</p> : null}
      {stats && !s ? <p className="muted">{t('padel.empty')}</p> : null}
      {s ? (
        <>
          <div className="padel-tiles">
            <div className="padel-tile hero">
              <span>{t('padel.avgMonth')}</span>
              <strong>
                {s.avgHoursPerMonth}
                <small> h</small>
              </strong>
              <em>{t('padel.days', { n: s.avgDaysPerMonth })}</em>
            </div>
            <div className="padel-tile">
              <span>{t('padel.thisMonth')}</span>
              <strong>
                {s.thisMonthHours}
                <small> h</small>
              </strong>
              <em>{t('padel.days', { n: s.thisMonthDays })}</em>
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
          </div>

          <div className="padel-chart">
            <span className="padel-label">{t('padel.hoursPerMonth')}</span>
            <ResponsiveContainer width="100%" height={200}>
              <BarChart data={months} margin={{ top: 18, right: 4, left: -28, bottom: 0 }}>
                <XAxis dataKey="label" tick={{ fill: '#8CA0BC', fontSize: 12 }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fill: '#5B6B82', fontSize: 11 }} axisLine={false} tickLine={false} />
                <Tooltip
                  cursor={{ fill: 'rgba(0, 229, 255, 0.06)' }}
                  contentStyle={{ background: '#132036', border: '1px solid #1E3350', borderRadius: 10, color: '#E6F4FF' }}
                  formatter={(v: any, _n: any, item: any) => [`${v} h · ${t('padel.days', { n: item.payload.days })}`, t('padel.hours')]}
                />
                <ReferenceLine y={s.avgHoursPerMonth} stroke="#2EF2B5" strokeDasharray="4 6" strokeOpacity={0.7} />
                <Bar dataKey="hours" radius={[8, 8, 3, 3]} maxBarSize={34}>
                  {months.map((m, i) => (
                    <Cell
                      key={m.month}
                      fill={i === months.length - 1 ? 'rgba(0, 229, 255, 0.45)' : '#00E5FF'}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>

          <div className="padel-week">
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
          </div>

          <p className="padel-foot">
            {t('padel.footer', {
              since: fmtDate(s.since),
              days: s.daysPlayed,
              hours: s.totalHours,
              longest: fmtMin(s.longestMin),
              date: fmtDate(s.longestDate),
            })}
          </p>
        </>
      ) : null}
    </Panel>
  );
}
