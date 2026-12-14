'use strict';
/* JS 단위 테스트 실행기: node tests/js/run.js [필터] */
const fs = require('fs');
const path = require('path');
const strict = require('assert/strict');
// vm 컨텍스트에서 만든 객체는 프로토타입이 달라 deepEqual 전에 JSON으로 평탄화한다.
const plain = (x) => (x === undefined ? x : JSON.parse(JSON.stringify(x)));
const assert = Object.assign(Object.create(strict), {
  deepEqual: (a, b, m) => strict.deepStrictEqual(plain(a), plain(b), m),
});
const { loadCore } = require('./harness');

const tests = [];
const test = (name, fn) => tests.push({ name, fn });
const filter = process.argv[2] || '';

for (const f of fs.readdirSync(__dirname).filter((x) => x.endsWith('.test.js')).sort()) {
  require(path.join(__dirname, f))({ test: (n, fn) => test(`${f.replace('.test.js', '')} › ${n}`, fn), assert, loadCore });
}

(async () => {
  let pass = 0, fail = 0, skipped = 0, unverified = 0;
  for (const t of tests) {
    if (filter && !t.name.includes(filter)) { skipped++; continue; }
    try { await t.fn(); pass++; console.log(`  ok   ${t.name}`); }
    catch (e) {
      if (e && e.ipvSkip) { unverified++; console.log(`  미검증 ${t.name} — ${e.message}`); continue; }
      fail++; console.log(`  FAIL ${t.name}\n       ${String(e && e.stack || e).split('\n').slice(0, 6).join('\n       ')}`); }
  }
  console.log(`\nJS 테스트: 통과 ${pass}, 실패 ${fail}${unverified ? `, 미검증 ${unverified}` : ''}${skipped ? `, 제외 ${skipped}` : ''} (전체 ${tests.length})`);
  process.exit(fail ? 1 : 0);
})();
