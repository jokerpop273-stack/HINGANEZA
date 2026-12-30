import { CircleMarker, Polygon, Tooltip } from 'react-leaflet';
import { toLatLngs } from '../../utils/geo';

export default function ParcelLayer({ parcels, selectedId, onSelect }) {
  return (
    <>
      {parcels.map((p) => {
        const selected = p.id === selectedId;
        const style = {
          color: selected ? '#f59e0b' : '#0f766e',
          weight: selected ? 4 : 2,
          fillOpacity: selected ? 0.3 : 0.15,
        };
        const label =
          `${p.name} · ${p.crop}` +
          (p.area_ha != null ? ` · ${p.area_ha.toFixed(2)} ha` : '') +
          (p.is_mock ? ' · mock location' : '');
        const handlers = { click: () => onSelect(p.id) };

        return p.geometry ? (
          <Polygon key={p.id} positions={toLatLngs(p.geometry)} pathOptions={style} eventHandlers={handlers}>
            <Tooltip sticky>{label}</Tooltip>
          </Polygon>
        ) : (
          <CircleMarker
            key={p.id}
            center={[p.centroid.lat, p.centroid.lng]}
            radius={9}
            pathOptions={style}
            eventHandlers={handlers}
          >
            <Tooltip sticky>{label}</Tooltip>
          </CircleMarker>
        );
      })}
    </>
  );
}