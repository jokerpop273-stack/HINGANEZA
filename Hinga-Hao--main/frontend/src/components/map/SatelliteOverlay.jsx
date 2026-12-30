import { Rectangle } from 'react-leaflet';
import { colorFor } from '../../utils/colorScale';

export default function SatelliteOverlay({ data }) {
  if (!data) return null;
  return (
    <>
      {data.cells.map((c, i) => (
        <Rectangle
          key={`${data.layer}-${i}`}
          bounds={[
            [c.min_lat, c.min_lng],
            [c.max_lat, c.max_lng],
          ]}
          pathOptions={{
            stroke: false,
            fillColor: colorFor(data.layer, c.value),
            fillOpacity: 0.55,
            interactive: false,
          }}
        />
      ))}
    </>
  );
}