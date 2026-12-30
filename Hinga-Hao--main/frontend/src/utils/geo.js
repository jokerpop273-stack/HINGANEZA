export const RWANDA_CENTER = [-1.9441, 30.0619]; // Kigali
export const DEFAULT_ZOOM = 11;

// Leaflet uses [lat, lng]; GeoJSON uses [lng, lat].
export function toGeoJsonPolygon(latlngs) {
  const ring = latlngs.map(([lat, lng]) => [lng, lat]);
  ring.push([...ring[0]]);
  return { type: 'Polygon', coordinates: [ring] };
}

export function toLatLngs(geometry) {
  return geometry.coordinates[0].slice(0, -1).map(([lng, lat]) => [lat, lng]);
}