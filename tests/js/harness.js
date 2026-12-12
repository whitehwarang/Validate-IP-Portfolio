'use strict';
/* web/index.html에서 <script id="ipv-core"> 블록만 꺼내 Node vm에서 실행한다(외부 패키지 없음). */
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..', '..');
const HTML_PATH = path.join(ROOT, 'web', 'index.html');

function extract(html, id) {
  const re = new RegExp(`<script[^>]*\\bid="${id}"[^>]*>([\\s\\S]*?)</script>`);
  const m = re.exec(html);
  if (!m) throw new Error(`index.html에 ${id} 블록이 없습니다.`);
  return m[1];
}

function loadCore(extraGlobals) {
  const html = fs.readFileSync(HTML_PATH, 'utf8');
  const ctx = Object.assign({
    console, setTimeout, clearTimeout, TextDecoder, TextEncoder, URLSearchParams,
    AbortController, Blob, Response, CompressionStream, DecompressionStream, Uint8Array, DataView, Date,
  }, extraGlobals || {});
  vm.createContext(ctx);
  vm.runInContext(extract(html, 'ipv-core'), ctx, { filename: 'ipv-core.js' });
  return { IPV: ctx.IPV, synthetic: JSON.parse(extract(html, 'ipv-synthetic')), html };
}

module.exports = { loadCore, extract, ROOT, HTML_PATH };
