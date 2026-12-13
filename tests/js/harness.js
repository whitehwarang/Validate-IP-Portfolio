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

/* Python 실행: 환경변수 PYTHON → Windows는 python, 그 외는 python3.
 * Windows의 python3는 Microsoft Store 바로가기인 경우가 많아 쓰지 않는다. 입출력은 UTF-8로 고정한다. */
const { execFileSync } = require('child_process');
const PY = process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
function py(args, opts) {
  const env = Object.assign({}, process.env, { PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1' });
  return execFileSync(PY, args, Object.assign({ encoding: 'utf8', env }, opts || {}));
}
function pyHas(module) {
  try { py(['-c', `import ${module}`], { stdio: 'ignore' }); return true; } catch (_) { return false; }
}
/* 실행할 수 없는 시험은 통과로 세지 않고 '미검증'으로 센다. */
function skip(reason) { const e = new Error(reason); e.ipvSkip = true; throw e; }

module.exports = { loadCore, extract, ROOT, HTML_PATH, PY, py, pyHas, skip };
