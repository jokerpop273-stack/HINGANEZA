import { AlertTriangle, Check, Clock, CloudRain, Droplets, Eye, Loader2, Mountain, RefreshCw } from 'lucide-react';

// Interface text. Farmer-facing advice itself comes from the backend as { en, rw }.
export const UI = {
  rw: {
    mean: 'Impuzandengo',
    max: 'Ntarengwa',
    steep: 'Ahahanamye cyane',
    triggers: "Impamvu y'impuruza",
    actions: 'Icyo wakora',
    notes: 'Icyitonderwa',
    retry: 'Ongera ugerageze',
    moisture: "Ubuhehere bw'ubutaka",
    critical: 'Urugero rukenewe',
    rain24: 'Imvura mu masaha 24',
    rain48: 'Imvura mu masaha 48',
    tips: 'Inama',
    simulated: "Amakuru y'igerageza",
    meteoOff: 'Impuruza za Meteo Rwanda: ntizihujwe',
    status: {
      saturated: 'Bwuzuye amazi',
      adequate: 'Buhagije',
      approaching: "Hafi y'urugero rukenewe",
      dry: 'Bwumye',
    },
  },
  en: {
    mean: 'Average',
    max: 'Max',
    steep: 'Steep area',
    triggers: 'Why this alert',
    actions: 'What to do',
    notes: 'Notes',
    retry: 'Try again',
    moisture: 'Soil moisture',
    critical: 'Critical level',
    rain24: 'Rain, next 24 h',
    rain48: 'Rain, next 48 h',
    tips: 'Tips',
    simulated: 'Simulated data',
    meteoOff: 'Meteo Rwanda alerts: not connected',
    status: {
      saturated: 'Saturated',
      adequate: 'Adequate',
      approaching: 'Getting low',
      dry: 'Dry',
    },
  },
};

const DECISION_STYLE = {
  irrigate: { cls: 'adv-blue', Icon: Droplets },
  irrigate_light: { cls: 'adv-blue', Icon: Droplets },
  skip: { cls: 'adv-grey', Icon: CloudRain },
  wait: { cls: 'adv-grey', Icon: Clock },
  monitor: { cls: 'adv-medium', Icon: Eye },
  none: { cls: 'adv-low', Icon: Check },
};

function Loading() {
  return (
    <p className="muted adv-center">
      <Loader2 size={16} className="spin" />
    </p>
  );
}

function ErrorBox({ message, onRetry, lang }) {
  return (
    <div className="adv-error" role="alert">
      <AlertTriangle size={16} /> {message}
      <button type="button" className="btn btn-ghost" onClick={onRetry}>
        <RefreshCw size={14} /> {UI[lang].retry}
      </button>
    </div>
  );
}

function Notes({ notes, lang }) {
  if (!notes.length) return null;
  return (
    <div className="adv-notes">
      <strong>{UI[lang].notes}</strong>
      {notes.map((n) => (
        <p key={n.code}>{n[lang]}</p>
      ))}
    </div>
  );
}

export function ErosionPanel({ state, lang, onRetry }) {
  const t = UI[lang];
  if (state.loading) return <Loading />;
  if (state.error) return <ErrorBox message={state.error} onRetry={onRetry} lang={lang} />;
  const d = state.data;
  if (!d) return null;

  return (
    <div className="adv-stack">
      <div className={`adv-banner adv-${d.risk}`}>
        <Mountain size={22} />
        <div>
          <strong>{d.risk_label[lang]}</strong>
          <small>
            {t.mean} {d.slope.mean_deg}° · {t.max} {d.slope.max_deg}° · {t.steep}{' '}
            {Math.round(d.slope.steep_share * 100)}%
          </small>
        </div>
        {d.slope.is_mock && <span className="adv-tag">{t.simulated}</span>}
      </div>

      <div className={`adv-callout ${d.advisory_active ? `adv-level-${d.advisory_level}` : ''}`}>
        {d.advisory_active && <AlertTriangle size={16} />} {d.advisory[lang]}
      </div>

      {d.triggers.length > 0 && (
        <section>
          <h3 className="adv-h">{t.triggers}</h3>
          <ul className="adv-list">
            {d.triggers.map((trg, i) => (
              <li key={i}>{trg.detail[lang]}</li>
            ))}
          </ul>
        </section>
      )}

      <section>
        <h3 className="adv-h">{t.actions}</h3>
        {d.actions.map((a) => (
          <article key={a.code} className={`adv-action adv-p-${a.priority}`}>
            <strong>{a.title[lang]}</strong>
            <p>{a.detail[lang]}</p>
          </article>
        ))}
      </section>

      <Notes notes={d.notes} lang={lang} />
      {d.meteo_status === 'not_configured' && <p className="muted">{t.meteoOff}</p>}
    </div>
  );
}

function MoistureGauge({ soil }) {
  // 0% = wilting point, 100% = field capacity; the marker shows the critical level.
  const range = soil.field_capacity - soil.wilting_point;
  const pct = (v) => Math.min(100, Math.max(0, ((v - soil.wilting_point) / range) * 100));
  return (
    <div className="adv-gauge" role="img" aria-label={`Soil moisture ${soil.volumetric}`}>
      <div className="adv-gauge-fill" style={{ width: `${pct(soil.volumetric)}%` }} />
      <div className="adv-gauge-mark" style={{ left: `${pct(soil.critical)}%` }} />
    </div>
  );
}

export function IrrigationPanel({ state, lang, onRetry }) {
  const t = UI[lang];
  if (state.loading) return <Loading />;
  if (state.error) return <ErrorBox message={state.error} onRetry={onRetry} lang={lang} />;
  const d = state.data;
  if (!d) return null;
  const { cls, Icon } = DECISION_STYLE[d.decision];

  return (
    <div className="adv-stack">
      <div className={`adv-banner ${cls}`}>
        <Icon size={24} />
        <strong>{d.headline[lang]}</strong>
      </div>

      <section>
        <h3 className="adv-h">
          {t.moisture}: {t.status[d.soil.status]}
          {d.soil.is_mock && <span className="adv-tag">{t.simulated}</span>}
        </h3>
        <MoistureGauge soil={d.soil} />
        <small className="muted">
          {d.soil.volumetric} · {t.critical} {d.soil.critical}
        </small>
      </section>

      <div className="adv-stats">
        <div>
          <strong>{d.rain.next_24h_mm} mm</strong>
          <small>{t.rain24}</small>
        </div>
        <div>
          <strong>{d.rain.next_48h_mm} mm</strong>
          <small>{t.rain48}</small>
        </div>
      </div>

      {d.tips.length > 0 && (
        <section>
          <h3 className="adv-h">{t.tips}</h3>
          <ul className="adv-list">
            {d.tips.map((tip) => (
              <li key={tip.code}>{tip[lang]}</li>
            ))}
          </ul>
        </section>
      )}

      <Notes notes={d.notes} lang={lang} />
    </div>
  );
}