export const LAYER_OPTIONS = [
  { id: 'none', label: 'Base map only', description: 'No satellite overlay' },
  { id: 'ndvi', label: 'NDVI', description: 'Vegetation greenness' },
  { id: 'soil_moisture', label: 'Soil moisture', description: 'Estimated surface wetness' },
  { id: 'vigor', label: 'Vegetation vigor', description: 'Crop growth strength' },
];

const RAMPS = {
  ndvi: ['#8c510a', '#d8b365', '#f6e8c3', '#b8e186', '#4dac26', '#1a6b1a'],
  soil_moisture: ['#f7fbff', '#c6dbef', '#6baed6', '#2171b5', '#08306b'],
  vigor: ['#7f0000', '#fc8d59', '#fee08b', '#91cf60', '#1a9850'],
};

export const rampFor = (layer) => RAMPS[layer] ?? RAMPS.ndvi;

export function colorFor(layer, value) {
  const ramp = rampFor(layer);
  const t = Math.min(Math.max(value, 0), 1);
  return ramp[Math.min(ramp.length - 1, Math.floor(t * ramp.length))];
}