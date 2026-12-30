// Shrinks a photo in the browser before upload: max 1024 px, JPEG, about 250 KB.
// Re-encoding through a canvas also strips EXIF data (such as GPS location).
const MAX_SIDE = 1024;
const START_QUALITY = 0.8;
const MIN_QUALITY = 0.45;
const TARGET_BYTES = 250 * 1024;

async function decode(file) {
  if (typeof createImageBitmap === 'function') {
    try {
      return await createImageBitmap(file, { imageOrientation: 'from-image' });
    } catch {
      // fall through to the <img> decoder
    }
  }
  const url = URL.createObjectURL(file);
  try {
    return await new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error('decode_failed'));
      img.src = url;
    });
  } finally {
    URL.revokeObjectURL(url);
  }
}

function toBlob(canvas, quality) {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error('encode_failed'))),
      'image/jpeg',
      quality
    );
  });
}

export async function compressImage(file) {
  if (!file || !file.type.startsWith('image/')) throw new Error('not_image');
  const source = await decode(file);
  const w = source.naturalWidth || source.width;
  const h = source.naturalHeight || source.height;
  let scale = Math.min(1, MAX_SIDE / Math.max(w, h));
  let blob = null;
  let cw = w;
  let ch = h;

  for (let round = 0; round < 3; round += 1) {
    cw = Math.max(1, Math.round(w * scale));
    ch = Math.max(1, Math.round(h * scale));
    const canvas = document.createElement('canvas');
    canvas.width = cw;
    canvas.height = ch;
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, cw, ch);
    ctx.drawImage(source, 0, 0, cw, ch);

    let quality = START_QUALITY;
    blob = await toBlob(canvas, quality);
    while (blob.size > TARGET_BYTES && quality > MIN_QUALITY) {
      quality = Math.max(MIN_QUALITY, quality - 0.1);
      blob = await toBlob(canvas, quality);
    }
    if (blob.size <= TARGET_BYTES) break;
    scale *= 0.8; // still too big: shrink the picture and try again
  }

  source.close?.();
  return { blob, bytes: blob.size, originalBytes: file.size, width: cw, height: ch };
}