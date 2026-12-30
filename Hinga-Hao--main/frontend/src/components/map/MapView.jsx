import { useEffect, useState } from 'react';
import { LayersControl, MapContainer, TileLayer, ZoomControl, useMap, useMapEvents } from 'react-leaflet';
import { AlertTriangle, Plus } from 'lucide-react';
import 'leaflet/dist/leaflet.css';

import { useSatelliteLayer } from '../../hooks/useSatelliteLayer';
import { getErrorMessage } from '../../services/api';
import { DEFAULT_ZOOM, RWANDA_CENTER } from '../../utils/geo';
import LayerControl from './LayerControl';
import ParcelLayer from './ParcelLayer';
import SatelliteOverlay from './SatelliteOverlay';
import UpiPanel from './UpiPanel';

function readBounds(map) {
  const b = map.getBounds();
  return [b.getSouth(), b.getWest(), b.getNorth(), b.getEast()];
}

function BoundsWatcher({ onChange }) {
  const map = useMapEvents({
    moveend: () => onChange(readBounds(map)),
  });
  useEffect(() => {
    onChange(readBounds(map));
  }, [map, onChange]);
  return null;
}

function FlyToParcel({ parcel }) {
  const map = useMap();
  useEffect(() => {
    if (parcel) map.flyTo([parcel.centroid.lat, parcel.centroid.lng], 16, { duration: 1.2 });
  }, [parcel, map]);
  return null;
}

export default function MapView({
  parcels,
  parcelsLoading,
  parcelsError,
  selectedParcelId,
  onSelectParcel,
  onCreateParcel,
}) {
  const [layer, setLayer] = useState('ndvi');
  const [bounds, setBounds] = useState(null);
  const { data, loading, error } = useSatelliteLayer(layer, bounds);

  const [saving, setSaving] = useState(false);
  const [addError, setAddError] = useState(null);
  const [focusParcel, setFocusParcel] = useState(null);
  const [showForm, setShowForm] = useState(false);

  // First visit = parcels finished loading without error and the list is empty.
  const firstTime = !parcelsLoading && !parcelsError && parcels.length === 0;
  const formVisible = firstTime || showForm;

  const handleAdd = async (payload) => {
    setSaving(true);
    setAddError(null);
    try {
      const created = await onCreateParcel(payload);
      onSelectParcel(created.id);
      setFocusParcel(created);
      setShowForm(false);
      return true;
    } catch (e) {
      setAddError(getErrorMessage(e));
      return false;
    } finally {
      setSaving(false);
    }
  };

  const closeForm = () => {
    setShowForm(false);
    setAddError(null);
  };

  return (
    <div className="map-shell">
      <MapContainer
        center={RWANDA_CENTER}
        zoom={DEFAULT_ZOOM}
        minZoom={7}
        zoomControl={false}
        style={{ height: '100%', width: '100%' }}
      >
        <ZoomControl position="topleft" />
        <LayersControl position="bottomright">
          <LayersControl.BaseLayer checked name="Streets">
            <TileLayer
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
              attribution="&copy; OpenStreetMap contributors"
            />
          </LayersControl.BaseLayer>
          <LayersControl.BaseLayer name="Imagery">
            <TileLayer
              url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
              attribution="Tiles &copy; Esri"
            />
          </LayersControl.BaseLayer>
        </LayersControl>

        <BoundsWatcher onChange={setBounds} />
        <FlyToParcel parcel={focusParcel} />
        <SatelliteOverlay data={data} />
        <ParcelLayer parcels={parcels} selectedId={selectedParcelId} onSelect={onSelectParcel} />
      </MapContainer>

      <LayerControl value={layer} onChange={setLayer} loading={loading} data={data} />

      {formVisible ? (
        <UpiPanel
          saving={saving}
          error={addError}
          onSubmit={handleAdd}
          firstTime={firstTime}
          onClose={firstTime ? undefined : closeForm}
        />
      ) : (
        !parcelsLoading && (
          <button type="button" className="btn btn-primary draw-start" onClick={() => setShowForm(true)}>
            <Plus size={16} /> Add land
          </button>
        )
      )}

      {error && (
        <div className="map-banner map-banner-error" role="alert">
          <AlertTriangle size={16} /> Satellite layer: {error}
        </div>
      )}
    </div>
  );
}