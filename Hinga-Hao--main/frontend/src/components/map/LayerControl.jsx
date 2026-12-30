import { Layers, Loader2 } from 'lucide-react';
import { LAYER_OPTIONS, rampFor } from '../../utils/colorScale';

export default function LayerControl({ value, onChange, loading, data }) {
  const ramp = value !== 'none' ? rampFor(value) : null;

  return (
    <section className="panel layer-panel" aria-label="Satellite layers">
      <h2 className="panel-title">
        <Layers size={16} /> Satellite layers
        {loading && <Loader2 size={14} className="spin" aria-label="Loading layer" />}
      </h2>

      {LAYER_OPTIONS.map((o) => (
        <label key={o.id} className="radio-row">
          <input
            type="radio"
            name="sat-layer"
            value={o.id}
            checked={value === o.id}
            onChange={() => onChange(o.id)}
          />
          <span>
            <strong>{o.label}</strong>
            <small>{o.description}</small>
          </span>
        </label>
      ))}

      {ramp && (
        <div className="legend">
          <div
            className="legend-bar"
            style={{ background: `linear-gradient(to right, ${ramp.join(',')})` }}
          />
          <div className="legend-labels">
            <span>Low</span>
            <span>High</span>
          </div>
          {data && (
            <p className="muted">
              Mean {data.stats.mean.toFixed(2)} · {data.is_mock ? 'Mock data' : data.source}
            </p>
          )}
        </div>
      )}
    </section>
  );
}