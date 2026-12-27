import { chromium } from 'playwright';
import { readFileSync, writeFileSync } from 'node:fs';
// Draws the theme backgrounds, the grain and the app icons. Needs: npm install playwright
const skyPainter = () => {
  window.sky = (w, h, stops, { seed = 1, grain = 11, level = .42, wild = .34, water = 0, scale = 1.5 } = {}) => {
    const c = document.createElement('canvas'); c.width = w; c.height = h; const x = c.getContext('2d'), im = x.createImageData(w, h);
    const hash = (i, j) => { const s = Math.sin(i * 127.1 + j * 311.7 + seed * 53.3) * 43758.5453; return s - Math.floor(s); };
    const noise = (u, v) => { const i = Math.floor(u), j = Math.floor(v), f = u - i, g = v - j, a = f * f * (3 - 2 * f), b = g * g * (3 - 2 * g);
      return (hash(i, j) * (1 - a) + hash(i + 1, j) * a) * (1 - b) + (hash(i, j + 1) * (1 - a) + hash(i + 1, j + 1) * a) * b; };
    const fbm = (u, v, o) => { let s = 0, a = .5; for (let k = 0; k < o; k++) { s += a * noise(u, v); [u, v] = [u * 1.62 + v * 1.18 + 7.1, v * 1.62 - u * 1.18 + 3.7]; a *= .5; } return s; };
    const C = stops.map(([p, q]) => [p, [1, 3, 5].map(i => parseInt(q.slice(i, i + 2), 16))]), as = h / w; let st = seed * 9301 + 7; const rand = () => { st = (st * 1103515245 + 12345) & 0x7fffffff; return st / 0x7fffffff; };
    for (let j = 0, k = 0; j < h; j++) for (let i = 0; i < w; i++, k += 4) { const u = i / w * scale, v = j / h * as * scale;
      const a = fbm(u + 1.3, v + 4.1, 4), b = fbm(u + 5.2 + a * 1.6, v + 1.3 + a, 4), m = fbm(u * 1.1 + b * 2.4, v * 2.2 + a * 1.5, 6), hair = fbm(u * 3 + b * 5, v * 16 + a * 6, 4) - .47;
      let t = (j / h - level) * 1.5 + .5 + (m - .47) * wild * 3.4 + hair * .16 * Math.max(0, 1 - j / h * 1.1); t = Math.min(1, Math.max(0, t));
      let q = 0; while (q < C.length - 2 && t > C[q + 1][0]) q++; const f = Math.min(1, Math.max(0, (t - C[q][0]) / (C[q + 1][0] - C[q][0]))), e = f * f * (3 - 2 * f);
      let light = 0; if (water) { const px = i / w * 6.283 * 1.5 - 250, py = j / w * 6.283 * 1.5 - 250; let ix = px, iy = py, cc = 1; for (let n = 0; n < 4; n++) { const tt = (3.1 + seed) * (1 - 3.5 / (n + 1)); [ix, iy] = [px + Math.cos(tt - ix) + Math.sin(tt + iy), py + Math.sin(tt - iy) + Math.cos(tt + ix)]; cc += 1 / Math.hypot(px / (Math.sin(ix + tt) / .005), py / (Math.cos(iy + tt) / .005)); }
        cc = 1.17 - (cc / 4) ** 1.4; light = Math.min(1, Math.abs(cc) ** 8) * water * 255; }
      const g = (rand() + rand() + rand() - 1.5) * grain * 1.5; for (let n = 0; n < 3; n++) im.data[k + n] = C[q][1][n] * (1 - e) + C[q + 1][1][n] * e + g + light; im.data[k + 3] = 255; }
    x.putImageData(im, 0, 0); return c.toDataURL('image/jpeg', .95); };
};
const T = {
  blue: [[0, '#f3f9ff'], [.24, '#cfe5ff'], [.46, '#8cbcfb'], [.66, '#4482ec'], [1, '#2d66db']],
  aqua: [[0, '#f1fcff'], [.28, '#c4eefa'], [.52, '#7fd3ee'], [.74, '#36a3d9'], [1, '#1c7fc4']],
  deep: [[0, '#6fb2f0'], [.2, '#2f74c9'], [.45, '#174a97'], [.7, '#0d2c66'], [1, '#081a40']],
  dawn: [[0, '#fff6f0'], [.24, '#e9e6ff'], [.46, '#a9c8ff'], [.68, '#5a90f0'], [1, '#3a6fe0']],
};


T.lagoon = [[0, '#3fa9c4'], [.2, '#15718f'], [.45, '#0b4a62'], [.7, '#062f41'], [1, '#04212e']];
const painter = () => {
  const lin = c => (c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4), gam = c => (c <= .0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - .055);
  const lab = h => { const [r, g, b] = [1, 3, 5].map(i => lin(parseInt(h.slice(i, i + 2), 16) / 255));
    const l = Math.cbrt(.4122 * r + .5363 * g + .0515 * b), m = Math.cbrt(.2119 * r + .6807 * g + .1074 * b), s = Math.cbrt(.0883 * r + .2817 * g + .63 * b);
    return [.2105 * l + .7936 * m - .0041 * s, 1.978 * l - 2.4286 * m + .4506 * s, .0259 * l + .7828 * m - .8087 * s]; };
  const rgb = ([L, a, b]) => { const l = (L + .3963 * a + .2158 * b) ** 3, m = (L - .1056 * a - .0639 * b) ** 3, s = (L - .0895 * a - 1.2915 * b) ** 3;
    return [4.0767 * l - 3.3077 * m + .231 * s, -1.2685 * l + 2.6098 * m - .3413 * s, -.0042 * l - .7034 * m + 1.7076 * s].map(v => gam(Math.min(1, Math.max(0, v))) * 255); };
  window.paint = (w, h, spots, { seed = 1, warp = .16, soft = 2.4, grain = 15, freq = 2.1 } = {}) => {
    const c = document.createElement('canvas'); c.width = w; c.height = h; const x = c.getContext('2d'), im = x.createImageData(w, h);
    const hash = (i, j) => { const s = Math.sin(i * 127.1 + j * 311.7 + seed * 74.7) * 43758.5453; return s - Math.floor(s); };
    const noise = (u, v) => { const i = Math.floor(u), j = Math.floor(v), f = u - i, g = v - j, a = f * f * f * (f * (f * 6 - 15) + 10), b = g * g * g * (g * (g * 6 - 15) + 10);
      return (hash(i, j) * (1 - a) + hash(i + 1, j) * a) * (1 - b) + (hash(i, j + 1) * (1 - a) + hash(i + 1, j + 1) * a) * b; };
    const S = spots.map(([px, py, r, col]) => [px, py, r, lab(col)]), as = h / w; let state = seed * 9301 + 7;
    const rand = () => { state = (state * 1103515245 + 12345) & 0x7fffffff; return state / 0x7fffffff; };
    for (let j = 0, k = 0; j < h; j++) for (let i = 0; i < w; i++, k += 4) {
      let u = i / w, v = j / h; const du = noise(u * freq + 3, v * freq * as) + .5 * noise(u * freq * 2, v * freq * 2 * as + 9) - .75, dv = noise(u * freq + 17, v * freq * as + 5) + .5 * noise(u * freq * 2 + 31, v * freq * 2 * as) - .75;
      u += du * warp * 2; v += dv * warp * 2; let t = 0, L = 0, a = 0, b = 0;
      for (const [px, py, r, q] of S) { const d = Math.hypot(u - px, (v - py) * as) / r, m = 1 / (.02 + d ** (soft * 2)); t += m; L += q[0] * m; a += q[1] * m; b += q[2] * m; }
      const p = rgb([L / t, a / t, b / t]), g = (rand() + rand() + rand() - 1.5) * grain * 1.6; im.data[k] = p[0] + g; im.data[k + 1] = p[1] + g; im.data[k + 2] = p[2] + g; im.data[k + 3] = 255; }
    x.putImageData(im, 0, 0); return c.toDataURL('image/jpeg', .95); };
};

const APP = new URL('../../app/public', import.meta.url).pathname.replaceAll('%20', ' ');
const FONT = `data:font/woff2;base64,${readFileSync(`${APP}/my-attic-display.woff2`).toString('base64')}`;
const house = 'M200 96c9 0 17 3 24 9l84 74c9 8 14 19 14 31v56c0 25-20 45-45 45h-77l-52 44c-5 4-12 1-12-6v-38h-13c-25 0-45-20-45-45v-56c0-12 5-23 14-31l84-74c7-6 15-9 24-9Z';
const b = await chromium.launch({ channel: 'chrome' }); const page = await b.newPage({ viewport: { width: 1024, height: 1024 } });
await page.evaluate(skyPainter); await page.evaluate(painter); await page.evaluate(T => { window.TONES = T; }, T);
const save = (name, url) => { const d = Buffer.from(url.split(',')[1], 'base64'); writeFileSync(`${APP}/${name}`, d); console.log(name, Math.round(d.length / 1024), 'KB'); };
// Screen backgrounds fade into the page colour, so they end without an edge. Grain is a separate small tile.
const back = (kind, tone, opts, paper, from) => page.evaluate(async ([kind, tone, opts, paper, from]) => {
  const img = new Image(); img.src = kind === 'sky' ? window.sky(780, 900, window.TONES[tone], { ...opts, grain: 0 }) : window.paint(780, 900, tone, { ...opts, grain: 0 }); await img.decode();
  const c = document.createElement('canvas'); c.width = 780; c.height = 900; const x = c.getContext('2d'); x.drawImage(img, 0, 0);
  const g = x.createLinearGradient(0, 0, 0, 900); g.addColorStop(0, paper + '00'); g.addColorStop(from, paper + '00'); g.addColorStop(.97, paper); x.fillStyle = g; x.fillRect(0, 0, 780, 900); return c.toDataURL('image/webp', .82); }, [kind, tone, opts, paper, from]);
const cloud = [[.55, .1, .5, '#eaf4fc'], [1, .02, .45, '#3560ad'], [.95, .5, .5, '#f09199'], [.7, 1, .6, '#895b8a'], [.02, .55, .6, '#c3c1dd']];
const cloudDark = [[.5, .08, .5, '#403a6b'], [1, .02, .45, '#2f56a6'], [.95, .5, .5, '#a5526b'], [.7, 1, .6, '#40254a'], [.02, .55, .6, '#251d3b']];
save('look-sky-light.webp', await back('sky', 'blue', { seed: 3, level: .56 }, '#f6faff', .34));
save('look-sky-dark.webp', await back('sky', 'deep', { seed: 4, level: .32 }, '#081a40', .3));
save('look-water-light.webp', await back('sky', 'aqua', { seed: 7, level: .6, wild: .2, water: .42 }, '#f3fbfd', .4));
save('look-water-dark.webp', await back('sky', 'lagoon', { seed: 2, level: .3, wild: .2, water: .3 }, '#04212e', .3));
save('look-cloud-light.webp', await back('mesh', cloud, { seed: 2 }, '#f6f3f8', .34));
save('look-cloud-dark.webp', await back('mesh', cloudDark, { seed: 2 }, '#17121f', .3));
save('grain.png', await page.evaluate(() => { const c = document.createElement('canvas'); c.width = c.height = 128; const x = c.getContext('2d'), im = x.createImageData(128, 128); let s = 7; const r = () => (s = (s * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff;
  for (let i = 0; i < im.data.length; i += 4) { const v = r() + r() + r() - 1.5; im.data[i] = im.data[i + 1] = im.data[i + 2] = v > 0 ? 255 : 0; im.data[i + 3] = Math.min(255, Math.round(Math.abs(v) * 4) * (v > 0 ? 9 : 5)); } x.putImageData(im, 0, 0); return c.toDataURL('image/png'); }));
const chev = '<path d="M112 252.7 200 170l88 82.7" fill="none" stroke="#fff" stroke-width="32" stroke-linecap="round" stroke-linejoin="round"/>';
const defs = `<linearGradient id="l" x1="0" y1="0" x2=".5" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".97"/><stop offset=".5" stop-color="#fff" stop-opacity=".62"/><stop offset="1" stop-color="#fff" stop-opacity=".8"/></linearGradient><linearGradient id="s" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff"/><stop offset=".5" stop-color="#fff" stop-opacity=".6"/><stop offset="1" stop-color="#fff"/></linearGradient><filter id="f" x="-30%" y="-30%" width="160%" height="170%"><feDropShadow dx="0" dy="13" stdDeviation="15" flood-color="#0a348a" flood-opacity=".5"/></filter>`;
const shift = (inner, y, k) => `<g transform="translate(${200 - 200 * k} ${y}) scale(${k})">${inner}</g>`;
const word = (y, size, color, italic = '') => `<text x="200" y="${y}" text-anchor="middle" font-family="Disp" ${italic} font-size="${size}" letter-spacing="0" fill="${color}">My Attic</text>`;
const pool = await page.evaluate(() => window.sky(1024, 1024, window.TONES.aqua, { seed: 2, level: .2, wild: .2, water: .55, grain: 12 }));
const mesh = await page.evaluate(c => window.paint(1024, 1024, c, { seed: 2, grain: 17 }), cloud);
const blue = await page.evaluate(() => window.sky(1024, 1024, window.TONES.blue, { seed: 11, level: .34, grain: 13 }));
const bubble = `<path d="${house}" fill="#fff" fill-opacity=".96"/>`, glass = `<path d="${house}" fill="url(#l)" stroke="url(#s)" stroke-width="5" filter="url(#f)"/>`;
const arts = {
  pool: [pool, shift(chev, -34, .84) + word(312, 92, '#fff')],
  home: [mesh, shift(bubble, -10, .8) + word(338, 92, '#fff')],
  glass: [blue, shift(glass, -12, .8) + word(338, 92, '#fff')],
  'pool-word': [pool, word(236, 118, '#fff') + '<path d="M128 132 200 74l72 58" fill="none" stroke="#fff" stroke-width="19" stroke-linecap="round" stroke-linejoin="round"/>'],
  'home-inside': [mesh, `<path d="${house}" transform="translate(-48 -66) scale(1.24)" fill="#fff" fill-opacity=".96"/>` + word(236, 66, '#2b2230')],
  'glass-inside': [blue, `<path d="${house}" transform="translate(-48 -66) scale(1.24)" fill="url(#l)" stroke="url(#s)" stroke-width="4" filter="url(#f)"/>` + word(236, 66, '#143f9c')],
};
for (const [name, [img, mark]] of Object.entries(arts)) { await page.setContent(`<style>@font-face{font-family:Disp;src:url(${FONT})}</style><body style="margin:0"><svg width="1024" height="1024" viewBox="0 0 400 400"><defs>${defs}</defs><image href="${img}" width="400" height="400"/>${mark}</svg>`); await page.evaluate(() => document.fonts.load('40px Disp', 'My Attic').then(() => document.fonts.ready)); await page.waitForTimeout(400); await page.screenshot({ path: `icon-${name}.png` }); }
await b.close();
