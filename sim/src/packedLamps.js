// The street lamps' list, small enough to send: 49,000 lamps of six 32-bit floats were 0.93 MB, gzipped, and take
// 0.35 MB this way. Places go to the nearest centimetre and the arm's heading to 1/256 of a turn, each number is kept as its
// difference from the lamp before, and all the first bytes come first, then all the second, as gzip packs like with like.
// scripts/site-files.mjs packs the list for the published site; streetLamps.js unpacks it. No three.js in here.
const MARK = 0x504d414c; // "LAMP": the plain list starts with a place, which is never this number
const ROW = 6; // x, y, z, the ground's height, the kind and the heading (lampLight.js LAMP_ROW)
const CM = 100;
const TURN = 128 / Math.PI;
const BYTES = 3; // a difference of up to 83 km, in centimetres
const COLUMNS = [0, 2, 1, 3]; // the places, then the lamp's height and the ground's

const zigzag = (v) => (v << 1) ^ (v >> 31); // small numbers of either sign become small whole numbers
const unzigzag = (v) => (v >>> 1) ^ -(v & 1);
const inCm = (rows, i, column) => Math.round(rows[i * ROW + column] * CM);

/** @param {Float32Array} rows lamps.bin as pipeline/night_lamps.py writes it @returns {Uint8Array} */
export function packLamps(rows) {
  const count = rows.length / ROW;
  const out = new Uint8Array(8 + count * (COLUMNS.length * BYTES + 2));
  new Uint32Array(out.buffer, 0, 2).set([MARK, count]);
  let at = 8;
  for (const column of COLUMNS) {
    let last = 0;
    for (let i = 0; i < count; i++) {
      const now = inCm(rows, i, column);
      const step = zigzag(now - last);
      if (step < 0 || step >= 256 ** BYTES) throw new Error(`lamp ${i} is too far from the one before it to pack`);
      for (let b = 0; b < BYTES; b++) out[at + b * count + i] = step >>> (8 * b);
      last = now;
    }
    at += BYTES * count;
  }
  for (let i = 0; i < count; i++) {
    out[at + i] = rows[i * ROW + 4];
    out[at + count + i] = Math.round(rows[i * ROW + 5] * TURN); // kept as one byte: a whole turn is 256
  }
  return out;
}

/** @param {ArrayBuffer} buffer the list, packed or plain @returns {Float32Array} its rows */
export function unpackLamps(buffer) {
  if (buffer.byteLength < 8 || new Uint32Array(buffer, 0, 1)[0] !== MARK) return new Float32Array(buffer);
  const count = new Uint32Array(buffer, 4, 1)[0];
  const bytes = new Uint8Array(buffer, 8);
  const rows = new Float32Array(count * ROW);
  COLUMNS.forEach((column, n) => {
    const at = n * BYTES * count;
    let now = 0;
    for (let i = 0; i < count; i++) {
      now += unzigzag(bytes[at + i] | (bytes[at + count + i] << 8) | (bytes[at + 2 * count + i] << 16));
      rows[i * ROW + column] = now / CM;
    }
  });
  const kinds = COLUMNS.length * BYTES * count;
  for (let i = 0; i < count; i++) {
    rows[i * ROW + 4] = bytes[kinds + i];
    rows[i * ROW + 5] = ((bytes[kinds + count + i] << 24) >> 24) / TURN;
  }
  return rows;
}
