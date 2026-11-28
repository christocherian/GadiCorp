// Sound Key in the browser (CONTRACTS §11.4 / §12.2).
// - play(): plays the backend's chime WAV through the page's <audio> element.
// - decodeWav(): a small Goertzel decoder, used ONLY by the demo director to inject the exact
//   code a chime carried (`inject_key`, labelled injected_observation) when no microphone path
//   exists (simulator runs). The browser never holds the room key and cannot make codes.

export const SK = {
  sampleRate: 16000,
  symbolMs: 80,
  tones: Array.from({ length: 9 }, (_, k) => 1000 + 200 * k),
  preamble: [0, 4, 8],
  dataSymbols: 11,
  playbackS: 2.44,
};

export async function play(audioEl, blob, onProgress) {
  const url = URL.createObjectURL(blob);
  try {
    audioEl.src = url;
    audioEl.currentTime = 0;
    const done = new Promise((resolve, reject) => {
      const tick = () => onProgress && onProgress(audioEl.currentTime, audioEl.duration || SK.playbackS);
      audioEl.ontimeupdate = tick;
      audioEl.onended = () => { tick(); resolve(); };
      audioEl.onerror = () => reject(new Error("audio element error"));
    });
    await audioEl.play();
    await done;
  } finally {
    audioEl.ontimeupdate = null;
    audioEl.onended = null;
    audioEl.onerror = null;
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}

// ------------------------------------------------------------------ WAV parsing
export function parseWav(buf) {
  const dv = new DataView(buf);
  const tag = (o) => String.fromCharCode(dv.getUint8(o), dv.getUint8(o + 1), dv.getUint8(o + 2), dv.getUint8(o + 3));
  if (buf.byteLength < 44 || tag(0) !== "RIFF" || tag(8) !== "WAVE") throw new Error("not a WAV");
  let off = 12, fmt = null, data = null;
  while (off + 8 <= buf.byteLength) {
    const id = tag(off), size = dv.getUint32(off + 4, true);
    if (id === "fmt ") fmt = { format: dv.getUint16(off + 8, true), channels: dv.getUint16(off + 10, true), rate: dv.getUint32(off + 12, true), bits: dv.getUint16(off + 22, true) };
    if (id === "data") data = { off: off + 8, size: Math.min(size, buf.byteLength - off - 8) };
    off += 8 + size + (size & 1);
  }
  if (!fmt || !data) throw new Error("WAV without fmt/data");
  const n = Math.floor(data.size / (fmt.bits / 8) / fmt.channels);
  const out = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const p = data.off + i * fmt.channels * (fmt.bits / 8);
    if (fmt.format === 3 && fmt.bits === 32) out[i] = dv.getFloat32(p, true);
    else if (fmt.bits === 16) out[i] = dv.getInt16(p, true) / 32768;
    else if (fmt.bits === 8) out[i] = (dv.getUint8(p) - 128) / 128;
    else throw new Error(`unsupported WAV ${fmt.bits} bit`);
  }
  return { samples: out, rate: fmt.rate };
}

// ------------------------------------------------------------------ decoder
function goertzel(x, start, len, freq, rate) {
  const w = (2 * Math.PI * freq) / rate, c = 2 * Math.cos(w);
  let s1 = 0, s2 = 0;
  const end = Math.min(x.length, start + len);
  for (let i = Math.max(0, start); i < end; i++) {
    const s0 = x[i] + c * s1 - s2;
    s2 = s1;
    s1 = s0;
  }
  return s1 * s1 + s2 * s2 - c * s1 * s2;
}

function tonePowers(x, start, sym, rate) {
  const guard = Math.round(sym / 8); // skip the 10 ms ramps
  return SK.tones.map((f) => goertzel(x, start + guard, sym - 2 * guard, f, rate));
}

function frac(p, k) {
  const sum = p.reduce((a, b) => a + b, 0) || 1;
  return p[k] / sum;
}

export function crc8(bytes) {
  let crc = 0;
  for (const b of bytes) {
    crc ^= b;
    for (let i = 0; i < 8; i++) crc = crc & 0x80 ? ((crc << 1) ^ 0x07) & 0xff : (crc << 1) & 0xff;
  }
  return crc;
}

function decodeAt(x, o, sym, rate) {
  let prev = SK.preamble[SK.preamble.length - 1];
  const vals = [];
  for (let i = 0; i < SK.dataSymbols; i++) {
    const p = tonePowers(x, o + (SK.preamble.length + i) * sym, sym, rate);
    const t = p.indexOf(Math.max(...p));
    const v = (((t - prev - 1) % 9) + 9) % 9;
    if (v > 7) return null;
    vals.push(v);
    prev = t;
  }
  let bits = "";
  for (const v of vals) bits += v.toString(2).padStart(3, "0");
  if (bits[32] !== "0") return null; // §12.2: the pad bit must be 0
  const payload = parseInt(bits.slice(0, 32), 2) >>> 0;
  const head = [(payload >>> 24) & 0xff, (payload >>> 16) & 0xff, (payload >>> 8) & 0xff];
  if (crc8(head) !== (payload & 0xff)) return null;
  return payload;
}

/** Decode every payload in a PCM buffer (normally 2 identical copies). */
export function decodePcm(x, rate = SK.sampleRate) {
  const sym = Math.round((rate * SK.symbolMs) / 1000);
  const frameLen = (SK.preamble.length + SK.dataSymbols) * sym;
  const found = [];
  const coarse = Math.max(1, Math.round(sym / 32));
  const score = (o) => SK.preamble.reduce((acc, k, i) => acc + frac(tonePowers(x, o + i * sym, sym, rate), k), 0);
  // Scan in time order; at each convincing preamble candidate, refine to the local maximum
  // and try a decode (CRC + pad bit). A false lock just continues the scan.
  for (let o = 0; o + frameLen <= x.length; o += coarse) {
    if (score(o) < 2.2) continue;
    let bestO = o, best = score(o);
    for (let d = coarse; d <= sym / 2 && o + d + frameLen <= x.length; d += coarse) {
      const s = score(o + d);
      if (s > best) { best = s; bestO = o + d; }
    }
    let payload = null;
    for (let d = -coarse; d <= coarse && payload === null; d += Math.max(1, coarse >> 2)) {
      const p = bestO + d;
      if (p >= 0 && p + frameLen <= x.length) payload = decodeAt(x, p, sym, rate);
    }
    if (payload !== null) {
      found.push(payload);
      o = bestO + frameLen - coarse;
    }
  }
  return found;
}

export async function decodeWavBlob(blob) {
  const { samples, rate } = parseWav(await blob.arrayBuffer());
  return decodePcm(samples, rate);
}

export function toCode32(payload) {
  return `0x${(payload >>> 0).toString(16).toUpperCase().padStart(8, "0")}`;
}
