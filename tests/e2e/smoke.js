'use strict';
/*
 * 브라우저 E2E 스모크 테스트 (Playwright, 외부 통신 없음)
 *  1) 실제 조회 모드: 가짜 KIPRIS 서버 + 중계기(--upstream) → 화면 로드, CSP 위반·콘솔 오류 없음, Key 표시, 연결 테스트, 번호 확인
 *  2) 테스트 모드: index.html을 file://로 직접 열기 → 가상 데이터 배너, 가상 목록 처리
 * 실행: node tests/e2e/smoke.js
 */
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const path = require('path');
const net = require('net');
const assert = require('assert/strict');

const ROOT = path.resolve(__dirname, '..', '..');
const PY = process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3');

const freePort = () => new Promise((res) => { const s = net.createServer(); s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => res(p)); }); });
// IPV_RELAY_BIN: 패키징된 실행 파일로 중계기를 띄워 같은 흐름을 검사한다(개발 모드와 결과 비교, 시나리오 40).
const RELAY_BIN = process.env.IPV_RELAY_BIN || '';
function startProc(args, env, readyRe, cmd) {
  return new Promise((resolve, reject) => {
    const p = spawn(cmd || PY, args, { cwd: ROOT, env: Object.assign({}, process.env, env) });
    let out = '';
    const onData = (d) => { out += d.toString(); if (readyRe.test(out)) resolve({ p, out: () => out }); };
    p.stdout.on('data', onData); p.stderr.on('data', onData);
    p.on('exit', (c) => reject(new Error(`프로세스 종료(${c}): ${out}`)));
    setTimeout(() => reject(new Error('시작 시간 초과: ' + out)), 15000);
  });
}

async function checkPage(page, issues) {
  page.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') issues.push(`${m.type()}: ${m.text()}`); });
  page.on('pageerror', (e) => issues.push('pageerror: ' + e.message));
}

/** 가상 제출 목록으로 2~5단계 전체 흐름을 실행하고 결과 수치를 확인한다. */
async function fullFlow(page, sampleText) {
  await page.fill('#expected-name', '(주)다른기업'); // 의뢰 기업명이 대표 권리자와 다르면 경고(분류는 그대로)
  await page.fill('#num-input', sampleText);
  await page.click('#btn-parse');
  await page.waitForSelector('#btn-lookup:not([disabled])');
  await page.click('#btn-lookup');
  await page.waitForSelector('#holder-box:not(.hidden)', { timeout: 20000 });
  const firstHolder = await page.textContent('#holder-table tbody tr:first-child td:nth-child(2)');
  assert.equal(firstHolder.trim(), '120999900001');
  assert.match(await page.textContent('#lookup-msg'), /의뢰 기업명\(\(주\)다른기업\)과 다릅니다/);
  await page.click('#btn-confirm-holder');
  await page.check('#kind-all');
  await page.click('#btn-count');
  await page.waitForSelector('#count-box:not(.hidden)', { timeout: 20000 });
  assert.match(await page.textContent('#estimate-msg'), /후보 17건\(원출원인 1곳 포함\)/);
  // 양수 권리(P06)의 원출원인 고객번호 행: 등록 3건 → 자동 선택
  const exp = await page.$$eval('.expand-chk', (cs) => cs.map((c) => ({ v: c.value, on: c.checked })));
  assert.deepEqual(exp, [{ v: '120999900002', on: true }]);
  await page.uncheck('.expand-chk');
  assert.match(await page.textContent('#estimate-msg'), /^후보 14건\./);
  await page.check('.expand-chk');
  await page.click('#btn-verify');
  await page.waitForSelector('#result-box:not(.hidden)', { timeout: 30000 });
  const cards = await page.textContent('#result-cards');
  assert.match(cards, /6\s*미제출 보유 권리/, cards);
  assert.match(await page.textContent('#result-notes'), /확인 필요: 확정한 대표 권리자\(.*\)가 입력한 의뢰 기업명\(\(주\)다른기업\)과 다릅니다/);
  assert.match(await page.textContent('#result-notes'), /원출원인 고객번호 검색으로 찾은 미제출 보유 권리 1건/);
  await page.click('#result-tabs button:nth-child(4)'); // 미제출 보유 권리 탭
  assert.equal(await page.$$eval('#result-table tbody tr', (t) => t.length), 6);
  await page.click('#result-tabs button:nth-child(1)');
  const cats = await page.$$eval('#result-table tbody tr td:nth-child(15)', (tds) => tds.map((t) => t.textContent));
  for (const c of ['정상', '타인 소유', '권리 상태 이상', '확인 필요', '번호 오류', '조회 결과 없음', '미제출']) assert.ok(cats.includes(c), c + ' 없음: ' + cats.join(','));
  // 검색·상세 펼치기
  await page.fill('#tbl-search', '가상은행');
  assert.equal(await page.$$eval('#result-table tbody tr', (t) => t.length), 1);
  await page.click('#result-table tbody tr');
  assert.match(await page.textContent('#result-table tr.detail'), /근질권설정등록/);
  await page.fill('#tbl-search', '');
  // 6단계: 연관 권리 추천
  assert.match(await page.textContent('#result-cards'), /분석 전/);
  await page.waitForSelector('#btn-sim:not([disabled])');
  assert.match(await page.textContent('#sim-estimate'), /미제출 권리 6건 비교. 추가 호출 약 \d+회/);
  await page.click('#btn-sim');
  await page.waitForSelector('#sim-box:not(.hidden)', { timeout: 20000 });
  assert.match(await page.textContent('#sim-msg'), /분석 완료: 미제출 권리 6건/);
  assert.equal(await page.$$eval('#sim-table tbody tr', (t) => t.length), 6);
  const top = await page.$$eval('#sim-table tbody tr:first-child td', (tds) => tds.map((t) => t.textContent));
  assert.match(top[2], /^10-9990003/, top.join('|'));
  assert.ok(/우선 검토|추가 검토/.test(top[6]), top[6]);
  const second = await page.$$eval('#sim-table tbody tr:nth-child(2) td', (tds) => tds.map((t) => t.textContent));
  assert.match(second[2], /^10-9990014/, second.join('|')); assert.match(second[6], /원출원인 경로/);
  // 잔존 존속기간 반영 끄기·켜기(추가 호출 없음)
  await page.uncheck('#opt-remain');
  await page.waitForSelector('#sim-msg.ok');
  await page.check('#opt-remain');
  assert.doesNotMatch(await page.textContent('#result-cards'), /분석 전/);
  await page.click('#result-tabs button:nth-child(5)'); // 추가 평가 추천 탭
  assert.ok((await page.$$eval('#result-table tbody tr', (t) => t.length)) >= 1);
  await page.click('#result-tabs button:nth-child(1)');
  // 가중치 검사·재계산(추가 호출 없음)
  await page.fill('#w-cls', '31');
  await page.waitForSelector('#sim-msg.warn');
  assert.match(await page.textContent('#sim-msg'), /합계가 101%/);
  await page.fill('#w-cls', '30');
  await page.waitForSelector('#sim-msg.ok');
  assert.match(await page.textContent('#sim-msg'), /추가 호출 없음/);
  // 상세 펼치기·선택·선택 권리 다운로드
  await page.click('#sim-table tbody tr:first-child td:nth-child(5)');
  assert.match(await page.textContent('#sim-table tr.detail'), /상위 3개 제출 권리/);
  assert.ok(await page.isDisabled('#btn-sel-xlsx'));
  await page.check('#sim-table tbody tr:first-child .rec-chk');
  assert.match(await page.textContent('#sel-count'), /1건 선택/);
  const [sdl] = await Promise.all([page.waitForEvent('download'), page.click('#btn-sel-xlsx')]);
  assert.match(sdl.suggestedFilename(), /추가평가검토_synthetic_가상테크_주식회사_\d{8}\.xlsx$/);
  // 엑셀 다운로드
  const [dl] = await Promise.all([page.waitForEvent('download'), page.click('#btn-xlsx')]);
  const file = path.join(require('os').tmpdir(), `ipv_e2e_${process.pid}_${Date.now()}.xlsx`);
  await dl.saveAs(file);
  assert.ok(require('fs').statSync(file).size > 5000);
  return { file, name: dl.suggestedFilename() };
}

(async () => {
  const results = [];
  let fileNameNote = '';
  const sample = JSON.parse(require('fs').readFileSync(path.join(ROOT, 'tests', 'fake_kipris', 'synthetic_data.json'), 'utf8')).scenarios.default_submission.join('\n');
  const fakePort = await freePort();
  const relayPort = await freePort();
  const fake = await startProc(['tests/fake_kipris/fake_server.py', String(fakePort)], {}, /가짜 KIPRIS/);
  const relayArgs = ['--no-browser', '--port', String(relayPort), '--upstream', `http://127.0.0.1:${fakePort}`];
  const relay = await startProc(RELAY_BIN ? relayArgs : ['-m', 'relay', '--dev', ...relayArgs],
    { KIPRIS_API_KEY: 'synthetic_E2EKEY_1234567890', PYTHONUNBUFFERED: '1' }, /종료 방법/, RELAY_BIN || null);
  // 로캘이 비어 있는 Linux에서는 Chromium이 한글 다운로드 파일 이름을 'download'로 바꾸므로 UTF-8 로캘로 띄운다.
  const browser = await chromium.launch({ env: Object.assign({}, process.env, { LANG: 'C.UTF-8', LC_ALL: 'C.UTF-8' }) });
  try {
    // 1) 실제 조회 모드(가짜 업스트림)
    {
      const page = await browser.newPage();
      const issues = [];
      await checkPage(page, issues);
      await page.goto(`http://127.0.0.1:${relayPort}/`);
      await page.waitForFunction(() => document.getElementById('key-badge').textContent.includes('환경변수'));
      assert.equal(await page.textContent('#mode-badge'), '실제 조회 모드');
      assert.ok((await page.textContent('#key-badge')).includes('synt********'));
      assert.ok(await page.isHidden('#mock-banner'));
      await page.click('#btn-test');
      await page.waitForSelector('#key-msg.ok', { timeout: 10000 });
      await page.fill('#num-input', '10-9990001\n1099900010000\n잘못된번호\n1020190010000');
      await page.click('#btn-parse');
      await page.waitForSelector('#input-table table');
      const stats = await page.textContent('#input-stats');
      assert.ok(/1\s*고유 번호/.test(stats) && /1\s*중복/.test(stats), stats);
      // 화면 Key 입력 → 마스킹만 표시
      await page.fill('#key-input', 'synthetic_UIKEY_abcdefgh');
      await page.click('#btn-key-save');
      await page.waitForFunction(() => document.getElementById('key-badge').textContent.includes('입력됨'));
      assert.equal(await page.inputValue('#key-input'), '');
      const html = await page.content();
      assert.ok(!html.includes('UIKEY_abcdefgh') && !html.includes('E2EKEY_1234567890'), 'Key가 화면에 남음');
      const dl = await fullFlow(page, sample);
      assert.match(dl.name, /^IP사전검증_synthetic_가상테크_주식회사_\d{8}\.xlsx$/);
      const xl = require('child_process').execFileSync(PY, ['-c', 'import sys,openpyxl; sys.stdout.reconfigure(encoding="utf-8"); wb=openpyxl.load_workbook(sys.argv[1]); s8=[c.value for r in wb["08_추가평가검토"].iter_rows() for c in r]; print(len(wb.sheetnames), wb["01_검증요약"]["B4"].value, "10-9990003" in s8)', dl.file], { encoding: 'utf8' });
      assert.match(xl, /^10 실제 조회.* True\s*$/);
      if (process.env.IPV_DUMP) { // 조회 일시·버전 행을 뺀 전체 시트 값(개발/패키징 결과 비교용)
        require('child_process').execFileSync(PY, ['-c', 'import sys,json,openpyxl; wb=openpyxl.load_workbook(sys.argv[1]); d={ws.title:[[c for c in r] for r in ws.iter_rows(values_only=True) if not (r and r[0] in ("조회 일시","프로그램 버전","KIPRIS 호출 수(세션 누계)"))] for ws in wb}; json.dump(d, open(sys.argv[2],"w",encoding="utf-8"), ensure_ascii=False, sort_keys=True, default=str)', dl.file, process.env.IPV_DUMP]);
      }
      assert.deepEqual(issues, [], 'CSP 위반·콘솔 오류: ' + issues.join(' | '));
      results.push('실제 조회 모드(가짜 업스트림): 연결·Key·번호 확인·전체 검증·연관 권리 추천 흐름 통과');
      await page.close();
    }
    // 2) 테스트 모드(file://)
    {
      const page = await browser.newPage();
      const issues = [];
      await checkPage(page, issues);
      await page.goto(require('url').pathToFileURL(path.join(ROOT, 'web', 'index.html')).href);
      assert.equal(await page.textContent('#mode-badge'), '테스트 모드 · 가상 데이터');
      assert.ok(await page.isVisible('#mock-banner'));
      // LLM 설정: 향후 지원 예정, 모든 입력 비활성
      assert.ok(await page.isHidden('#sec-llm'));
      await page.click('#btn-llm');
      assert.match(await page.textContent('#sec-llm h2'), /향후 지원 예정/);
      for (const id of ['#llm-provider', '#llm-key', '#llm-model', '#llm-endpoint', '#btn-llm-reset']) assert.ok(await page.isDisabled(id), id + ' 활성');
      assert.equal(await page.$$eval('#llm-provider option', (o) => o.length), 5);
      await page.click('#btn-llm-close');
      // 악성 HTML·수식 입력: 실행·렌더링되지 않고 번호 오류로 표시(시나리오 26)
      await page.fill('#num-input', '<img src=x onerror="window.__xss=1">\n=HYPERLINK("http://x","y")\n<script>window.__xss=2</script>');
      await page.click('#btn-parse');
      await page.waitForSelector('#input-table table');
      assert.equal(await page.evaluate(() => window.__xss), undefined);
      assert.equal(await page.$$eval('#input-table img, #input-table script', (x) => x.length), 0);
      assert.match(await page.textContent('#input-table'), /<img.*<script>window.__xss=2<\/script>/);
      await page.click('#btn-test');
      await page.waitForSelector('#key-msg.ok');
      await page.click('#btn-sample');
      await page.click('#btn-parse');
      await page.waitForSelector('#input-table table');
      const rows = await page.$$eval('#input-table tbody tr', (trs) => trs.length);
      assert.ok(rows >= 10, 'rows=' + rows);
      const dl = await fullFlow(page, sample);
      assert.match(dl.name, /^\[테스트데이터\]_IP사전검증_synthetic_가상테크_주식회사_\d{8}\.xlsx$/);
      fileNameNote = dl.name;
      assert.match(await page.textContent('#result-notes'), /테스트 데이터/);
      await page.setViewportSize({ width: 1400, height: 900 });
      if (process.env.IPV_SHOT) await page.screenshot({ path: process.env.IPV_SHOT, fullPage: true });
      assert.deepEqual(issues, [], '콘솔 오류: ' + issues.join(' | '));
      results.push(`테스트 모드(file://): LLM 설정 비활성·전체 검증·추천 흐름 통과 (다운로드 파일 이름: ${fileNameNote})`);
      await page.close();
    }
    // 3) 외부 사이트가 중계기 API를 부를 수 없음(브라우저 기준)
    {
      const page = await browser.newPage();
      await page.goto('about:blank');
      const r = await page.evaluate(async (u) => { try { const x = await fetch(u + '/api/health'); return 'status ' + x.status; } catch (e) { return 'blocked'; } }, `http://127.0.0.1:${relayPort}`);
      assert.ok(r === 'blocked' || r === 'status 403', r);
      results.push('타 출처 fetch 차단: 통과 (' + r + ')');
      await page.close();
    }
    // 4) 화면 종료 버튼 → 중계기 종료
    {
      const page = await browser.newPage();
      page.on('dialog', (d) => d.accept());
      await page.goto(`http://127.0.0.1:${relayPort}/`);
      const exited = new Promise((res) => relay.p.on('exit', res));
      await page.click('#btn-shutdown');
      await Promise.race([exited, new Promise((_, rej) => setTimeout(() => rej(new Error('중계기가 종료되지 않음')), 8000))]);
      assert.ok(!relay.out().includes('E2EKEY_1234567890'), '콘솔에 Key 노출');
      results.push('종료 버튼으로 중계기 종료·콘솔 Key 미노출: 통과');
    }
  } finally {
    await browser.close();
    try { relay.p.kill(); } catch (_) { /* 이미 종료 */ }
    fake.p.kill();
  }
  console.log(results.map((r) => '  ok   ' + r).join('\n'));
  console.log(`\nE2E 스모크: 통과 ${results.length}`);
})().catch((e) => { console.error('E2E 실패:', e.message); process.exit(1); });
