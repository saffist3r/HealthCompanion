import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { normalizeLocale, useLocale, type Locale } from '../i18n';
import { privacyText } from '../components/privacy/privacyText';

/** Language for a first visit (e.g. from Google Play): the saved choice if any, else the browser's. */
function initialLocale(): Locale | null {
  try {
    if (localStorage.getItem('hc_locale')) return null;
  } catch {
    /* storage blocked: fall back to the browser language */
  }
  return typeof navigator !== 'undefined' ? normalizeLocale(navigator.language) : null;
}

/** Public privacy policy: no sign-in, linked from the Google Play listing and the login page. */
export default function PrivacyPage() {
  const { locale: savedLocale, setLocale } = useLocale();
  const [browserLocale, setBrowserLocale] = useState<Locale | null>(initialLocale);
  const locale = browserLocale ?? savedLocale;
  const tx = privacyText(locale);

  useEffect(() => {
    document.title = tx.docTitle;
    document.documentElement.lang = locale;
  }, [tx, locale]);

  const choose = (l: Locale) => {
    setBrowserLocale(null);
    setLocale(l);
  };

  return (
    <div className="privacy-page">
      <header className="privacy-header">
        <Link to="/login" className="privacy-brand" aria-label={tx.backToSignIn}>
          <img src="/brand-logo.png" alt="" width={32} height={32} />
          <span>Health Companion</span>
        </Link>
        <div className="segmented" role="group" aria-label={tx.langLabel}>
          {(['fr', 'en'] as const).map((l) => (
            <button
              key={l}
              type="button"
              lang={l}
              className={locale === l ? 'on' : ''}
              aria-pressed={locale === l}
              onClick={() => choose(l)}
            >
              {l.toUpperCase()}
            </button>
          ))}
        </div>
      </header>

      <main className="privacy-body" lang={locale}>
        <h1>{tx.title}</h1>
        <p className="privacy-updated">{tx.updated}</p>
        {tx.intro.map((p) => (
          <p key={p} className="privacy-intro">
            {p}
          </p>
        ))}
        {tx.sections.map((s) => (
          <section key={s.title}>
            <h2>{s.title}</h2>
            {s.body?.map((p) => <p key={p}>{p}</p>)}
            {s.list ? (
              <ul>
                {s.list.map((li) => (
                  <li key={li}>{li}</li>
                ))}
              </ul>
            ) : null}
          </section>
        ))}
      </main>
    </div>
  );
}
