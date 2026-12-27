// Puts the parts Mozilla's PDF viewer loads only when a file needs them (fonts, scanned pictures) where the app can serve them.
import { cpSync, rmSync } from 'node:fs';
const to = new URL('./public/pdf/', import.meta.url), from = new URL('./node_modules/pdfjs-dist/', import.meta.url);
rmSync(to, { recursive: true, force: true });
for (const part of ['cmaps', 'standard_fonts', 'iccs']) cpSync(new URL(part, from), new URL(part, to), { recursive: true });
for (const file of ['jbig2.wasm', 'jbig2_nowasm_fallback.js', 'openjpeg.wasm', 'openjpeg_nowasm_fallback.js', 'qcms_bg.wasm'])
  cpSync(new URL(`wasm/${file}`, from), new URL(`wasm/${file}`, to));
