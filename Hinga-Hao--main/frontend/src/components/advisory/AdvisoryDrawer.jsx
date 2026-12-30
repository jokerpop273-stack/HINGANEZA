import { useEffect, useState } from 'react';
import { Droplets, Mountain, RefreshCw, X } from 'lucide-react';
import { useAdvisory } from '../../hooks/useAdvisory';
import { ErosionPanel, IrrigationPanel } from './AdvisoryPanels';

const TEXTURES = [
  { id: '', en: 'Not sure (assume loam)', rw: 'Simbizi (hafashwe ubutaka buvanze)' },
  { id: 'sand', en: 'Sandy', rw: 'Umucanga' },
  { id: 'sandy_loam', en: 'Sandy loam', rw: "Umucanga uvanze n'ubutaka" },
  { id: 'loam', en: 'Loam', rw: 'Ubutaka buvanze' },
  { id: 'clay_loam', en: 'Clay loam', rw: "Ibumba rivanze n'ubutaka" },
  { id: 'clay', en: 'Clay', rw: 'Ibumba' },
];

const TITLES = {
  rw: { drawer: 'Inama ku butaka n\'amazi', erosion: 'Isuri', irrigation: 'Kuhira', soil: 'Ubwoko bw\'ubutaka', none: 'Hitamo ubutaka ku ikarita kugira ngo ubone inama.' },
  en: { drawer: 'Soil and water advice', erosion: 'Erosion', irrigation: 'Irrigation', soil: 'Soil type', none: 'Select a parcel on the map to see advice.' },
};

export default function AdvisoryDrawer({ open, onClose, parcel }) {
  const [lang, setLang] = useState('rw');
  const [tab, setTab] = useState('erosion');
  const [texture, setTexture] = useState('');
  const { erosion, irrigation, reload } = useAdvisory(parcel?.id ?? null, open, texture);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;
  const t = TITLES[lang];

  return (
    <aside id="advisory-panel" className="adv-drawer" aria-label={t.drawer}>
      <header className="chat-header">
        <div>
          <h2>
            <Mountain size={18} /> {t.drawer}
          </h2>
          <small>{parcel ? `${parcel.name} (${parcel.crop})` : ''}</small>
        </div>
        <button type="button" className="icon-btn" onClick={onClose} aria-label="Close">
          <X size={18} />
        </button>
      </header>

      <div className="adv-toolbar">
        <button
          type="button"
          className={`adv-tab ${tab === 'erosion' ? 'active' : ''}`}
          onClick={() => setTab('erosion')}
        >
          <Mountain size={14} /> {t.erosion}
        </button>
        <button
          type="button"
          className={`adv-tab ${tab === 'irrigation' ? 'active' : ''}`}
          onClick={() => setTab('irrigation')}
        >
          <Droplets size={14} /> {t.irrigation}
        </button>
        <span className="adv-spacer" />
        <button type="button" className="icon-btn" onClick={reload} aria-label="Refresh" disabled={!parcel}>
          <RefreshCw size={16} />
        </button>
        <button type="button" className="adv-tab" onClick={() => setLang(lang === 'rw' ? 'en' : 'rw')}>
          {lang === 'rw' ? 'EN' : 'RW'}
        </button>
      </div>

      {tab === 'irrigation' && parcel && (
        <label className="adv-select">
          {t.soil}
          <select value={texture} onChange={(e) => setTexture(e.target.value)}>
            {TEXTURES.map((o) => (
              <option key={o.id} value={o.id}>
                {o[lang]}
              </option>
            ))}
          </select>
        </label>
      )}

      <div className="adv-body">
        {!parcel ? (
          <p className="muted">{t.none}</p>
        ) : tab === 'erosion' ? (
          <ErosionPanel state={erosion} lang={lang} onRetry={reload} />
        ) : (
          <IrrigationPanel state={irrigation} lang={lang} onRetry={reload} />
        )}
      </div>
    </aside>
  );
}