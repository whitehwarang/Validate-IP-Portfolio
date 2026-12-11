'use strict';
/*
 * 지시서 §17.3 테스트 시나리오 중 다른 테스트 파일에 없는 항목을 번호별로 보강한다.
 * 모든 데이터는 synthetic_ 가상 데이터이며, 시나리오마다 필요한 권리를 코드로 만든다.
 */
module.exports = ({ test, assert, loadCore }) => {
  const { IPV, synthetic } = loadCore();
  const E = IPV.engine, S = IPV.sim, R = IPV.report;
  const TODAY = '20261211';
  const C1 = '120999900001', C2 = '120999900002';
  const pad = (n, w) => String(n).padStart(w, '0');
  /** 가상 특허 1건(등록번호 109998iii0000, 출원번호 10202099800ii) */
  function right(i, holder, extra) {
    return Object.assign({
      id: 'synthetic_S' + pad(i, 3), kind: 'patent', applicationNumber: '1020209980' + pad(i, 3), applicationDate: '20200101',
      registrationNumber: '109998' + pad(i, 3) + '0000', registrationDate: '20220101', expirationDate: '20400101',
      title: 'synthetic_시나리오 특허 ' + i, abstract: '시나리오 시험용 가상 요약 ' + i, ipc: ['G06F 16/00'], cpc: ['G06F 16/00'], claims: ['시험용 청구항 ' + i], applicants: [holder],
    }, extra || {});
  }
  function dataset(rights) {
    return { meta: synthetic.meta, customers: synthetic.customers, rights, scenarios: {} };
  }
  async function run(data, submission, opts) {
    opts = opts || {};
    const t = new IPV.transport.MockTransport(data, { delayMs: 0, failOps: opts.failOps });
    const s = new E.Session(t, { today: TODAY });
    const prep = IPV.input.prepare(IPV.input.splitText(submission.join('\n')), { year: 2026 });
    const lookups = await E.lookupAll(s, prep.entries);
    const holders = E.aggregateHolders(lookups);
    const custs = opts.custs || [C1];
    const kinds = opts.kinds || ['patent'];
    const all = await E.searchCandidates(s, custs, kinds);
    const verified = await E.verifyCandidates(s, all.items);
    const cmp = E.compare({ prep, lookups, custs, repNames: holders.filter((h) => custs.includes(h.number)).flatMap((h) => h.names), verified, candidates: all.items, search: all, kinds, today: TODAY });
    return { t, s, prep, holders, all, cmp };
  }
  const regOf = (r) => r.registrationNumber;

  test('시나리오 1: 동일 권리자 특허 10건 → 대표 권리자 후보(자동 확정 아님)', async () => {
    const rights = Array.from({ length: 10 }, (_, i) => right(i + 1, C1));
    const { holders } = await run(dataset(rights), rights.map(regOf));
    assert.equal(holders.length, 1);
    assert.equal(holders[0].number, C1); assert.equal(holders[0].count, 10); assert.equal(holders[0].matchRate, 100);
    assert.ok(holders[0].candidate); assert.ok(!holders.tie);
  });
  test('시나리오 2: 동일 권리자 8건 + 타인 2건 → 타인 소유 2건', async () => {
    const rights = Array.from({ length: 10 }, (_, i) => right(i + 1, i < 8 ? C1 : C2));
    const { holders, cmp } = await run(dataset(rights), rights.map(regOf));
    assert.equal(holders[0].number, C1); assert.equal(holders[0].matchRate, 80);
    assert.equal(cmp.rows.filter((r) => r.category.code === 'OTHER_OWNER').length, 2);
    assert.equal(cmp.summary.okSubmitted, 8);
  });
  test('시나리오 5: 같은 권리의 출원번호와 등록번호를 함께 입력 → 한 권리로 처리', async () => {
    const rights = [right(1, C1), right(2, C1)];
    const { cmp, holders } = await run(dataset(rights), [rights[0].registrationNumber, rights[0].applicationNumber, rights[1].registrationNumber]);
    assert.equal(holders[0].count, 2); assert.equal(holders.found, 2); // 대표 권리자 집계도 한 번만
    const hits = cmp.rows.filter((r) => r.regNo === rights[0].registrationNumber);
    assert.equal(cmp.summary.okSubmitted, 2, JSON.stringify(cmp.rows.map((r) => [r.input, r.regNo, r.category.code])));
    assert.ok(hits.length >= 1);
    assert.equal(cmp.unsubmitted.length, 0);
    assert.ok(hits.some((r) => (r.flags || []).includes(E.FLAG.DUPLICATE)), '중복 표시 없음');
  });
  test('시나리오 8: 양수한 권리 — 제출분은 보유로 집계, 미제출분은 출원인 기준 검색 한계로 누락(제약 안내)', async () => {
    const acquired = right(1, C2, { transfers: [{ date: '20230101', to: [C1], cause: '양도' }] });
    const acquiredUnsub = right(2, C2, { transfers: [{ date: '20230101', to: [C1], cause: '양도' }] });
    const own = right(3, C1);
    const { cmp } = await run(dataset([acquired, acquiredUnsub, own]), [acquired.registrationNumber, own.registrationNumber]);
    const r = cmp.rows.find((x) => x.regNo === acquired.registrationNumber);
    assert.equal(r.category.code, 'OK'); assert.ok(r.flags.includes(E.FLAG.TRANSFERRED_IN));
    assert.ok(cmp.held.some((x) => x.regNo === acquired.registrationNumber));
    // 미제출 양수 권리는 고객번호(출원인) 검색에 나오지 않는다 → 목록에 없음. 화면·엑셀에 이 한계를 안내한다.
    assert.ok(!cmp.unsubmitted.some((x) => x.regNo === acquiredUnsub.registrationNumber));
  });
  test('시나리오 19: 요약·청구항 일부 누락 → 가중치 재정규화와 데이터 충족률 표시', async () => {
    const docs = [
      { regNo: 'a', kind: 'patent', title: '영상 객체 인식 장치', ipc: ['G06V 10/82'], abstract: '카메라 영상에서 객체를 인식한다.', claims: ['객체 인식 장치'] },
      { regNo: 'b', kind: 'patent', title: '영상 객체 검출 장치', ipc: ['G06V 10/82'], abstract: '', claims: [] },
    ];
    const rec = await S.recommend([docs[0]], [docs[1]], {});
    const x = rec.byReg.b;
    assert.equal(x.coverage, 50); // IPC 30 + 명칭 20 = 50%
    assert.equal(x.parts.abstract, null); assert.equal(x.parts.claims, null);
    assert.ok(x.score != null); assert.match(x.partsText, /요약 자료 없음/);
  });
  test('시나리오 21: 호출 한도 초과 → 구분된 오류(QUOTA_EXCEEDED), 미검증 표시, 재조회 시 성공분 재사용', async () => {
    const rights = [right(1, C1), right(2, C1)];
    const data = dataset(rights);
    const t = new IPV.transport.MockTransport(data, { delayMs: 0, failOps: { 'reg.info': 'QUOTA_EXCEEDED' } });
    const s = new E.Session(t, { today: TODAY });
    const prep = IPV.input.prepare(IPV.input.splitText(rights.map(regOf).join('\n')), { year: 2026 });
    const l1 = await E.lookupAll(s, prep.entries);
    assert.ok(l1.every((l) => l.ok === false && l.error.errorCode === 'QUOTA_EXCEEDED'));
    const cmp = E.compare({ prep, lookups: l1, custs: [C1], repNames: [], verified: [], candidates: [], search: { items: [], errors: [] }, kinds: ['patent'], today: TODAY });
    assert.ok(cmp.rows.every((r) => r.category.code === 'FAILED'));
    assert.equal(cmp.summary.complete, false); assert.equal(cmp.summary.coverage, null);
    t.failOps = {}; // 한도 해제 후 다시 조회
    const before = t.calls;
    const l2 = await E.lookupAll(s, prep.entries);
    assert.ok(l2.every((l) => l.ok));
    assert.equal(t.calls - before, 2); // 실패했던 요청만 다시 나감
  });
  test('시나리오 23: 후보 일부 조회 실패 → 불완전 조회 표시, 제출 비율 미산출', async () => {
    const rights = [right(1, C1), right(2, C1), right(3, C1)];
    const data = dataset(rights);
    const t = new IPV.transport.MockTransport(data, { delayMs: 0 });
    const s = new E.Session(t, { today: TODAY });
    const prep = IPV.input.prepare(IPV.input.splitText(rights[0].registrationNumber), { year: 2026 });
    const lookups = await E.lookupAll(s, prep.entries);
    const all = await E.searchCandidates(s, [C1], ['patent']);
    t.failOps = { 'reg.info': 'NETWORK_ERROR' };
    const s2 = new E.Session(t, { today: TODAY }); // 캐시 없는 세션으로 후보 확인 실패 유도
    const verified = await E.verifyCandidates(s2, all.items);
    const cmp = E.compare({ prep, lookups, custs: [C1], repNames: [], verified, candidates: all.items, search: all, kinds: ['patent'], today: TODAY });
    assert.equal(cmp.summary.complete, false);
    assert.ok(cmp.verifyFailed.length >= 2);
    assert.equal(cmp.summary.coverage, null);
    assert.ok(cmp.summary.incompleteReasons.length > 0);
  });
  test('시나리오 24: 대량 분석(제출 100 × 미제출 3,000) 처리 시간과 분할 처리', async () => {
    const words = ['영상', '객체', '인식', '배터리', '전극', '센서', '통신', '압축', '암호', '반도체', '렌즈', '모터', '제어', '학습', '신경망', '추적'];
    const ipcs = ['G06V 10/82', 'G06N 3/08', 'H01M 4/525', 'H04N 19/60', 'H04L 9/08', 'H01L 21/02', 'G02B 13/00', 'H02K 7/00'];
    const mk = (i) => {
      const w = (k) => words[(i * 7 + k * 3) % words.length];
      return { regNo: 'R' + i, kind: 'patent', title: `${w(0)} ${w(1)} ${w(2)} 장치`, ipc: [ipcs[i % ipcs.length], ipcs[(i * 3) % ipcs.length]],
        abstract: `${w(0)} ${w(3)} ${w(4)} ${w(5)}을 이용한 ${w(1)} ${w(2)} 기술이다. ${w(6)} ${w(7)} 방법을 제공한다.`, claims: [`${w(2)} ${w(4)} ${w(6)} 포함 장치`] };
    };
    const sub = Array.from({ length: 100 }, (_, i) => mk(i)), cand = Array.from({ length: 3000 }, (_, i) => mk(i + 100));
    let progressCalls = 0;
    const t0 = Date.now();
    const rec = await S.recommend(sub, cand, { onProgress: () => { progressCalls++; } });
    const ms = Date.now() - t0;
    assert.equal(rec.items.length, 3000);
    assert.ok(progressCalls >= 60, 'progress ' + progressCalls); // 50건마다 양보(화면 멈춤 방지)
    assert.ok(ms < 60000, ms + 'ms');
    console.log(`      [성능] 제출 100 × 미제출 3,000 = 300,000쌍: ${ms}ms, 진행 알림 ${progressCalls}회`);
  });
  test('시나리오 25: 엑셀 시트별 행 수가 화면 집계와 일치', async () => {
    const { cmp } = await (async () => {
      const t = new IPV.transport.MockTransport(synthetic, { delayMs: 0 });
      const s = new E.Session(t, { today: TODAY });
      const prep = IPV.input.prepare(IPV.input.splitText(synthetic.scenarios.default_submission.join('\n')), { year: 2026 });
      const lookups = await E.lookupAll(s, prep.entries);
      const all = await E.searchCandidates(s, [C1], E.SEARCH_KINDS);
      const verified = await E.verifyCandidates(s, all.items);
      return { cmp: E.compare({ prep, lookups, custs: [C1], repNames: ['x'], verified, candidates: all.items, search: all, kinds: E.SEARCH_KINDS, today: TODAY }) };
    })();
    cmp.meta = { kinds: E.SEARCH_KINDS, custs: [C1], repNames: ['x'], searchErrors: [] };
    const sheets = R.buildSheets({ result: cmp, holders: [], mode: 'mock' });
    const sm = cmp.summary;
    const by = (n) => sheets.find((x) => x.name === n);
    const kv = Object.fromEntries(by('01_검증요약').rows);
    assert.equal(by('03_제출권리').rows.length, cmp.rows.length);
    assert.equal(by('04_오류의심').rows.length, sm.suspect);
    assert.equal(by('05_전체보유권리').rows.length, sm.heldTotal);
    assert.equal(by('06_미제출권리').rows.length, sm.counts.UNSUBMITTED);
    assert.equal(kv['정상 제출 권리'], sm.okSubmitted); assert.equal(kv['미제출 보유 권리'], sm.counts.UNSUBMITTED);
    assert.equal(kv['전체 유효 보유 권리(조회 범위)'], sm.okSubmitted + sm.counts.UNSUBMITTED);
    assert.equal(kv['추가 평가 추천 권리'], '유사도 분석 미실행');
  });
  test('시나리오 26: 악성 HTML·수식 문자열 → 엑셀 수식 없음, 문자열 셀, 번호 오류 처리', async () => {
    const evil = ['=HYPERLINK("http://x","y")', '+SUM(1,2)', '-1+2', '@cmd', '<img src=x onerror=alert(1)>', '\t=1'];
    const prep = IPV.input.prepare(IPV.input.splitText(evil.join('\n')), { year: 2026 });
    assert.equal(prep.entries.length, 0); // 번호가 아니므로 조회하지 않음
    const bytes = IPV.xlsx.write([{ name: 't', columns: [{ h: 'a', w: 10 }], rows: evil.map((e) => [e]) }], {});
    const files = await IPV.zip.read(bytes);
    const xml = new TextDecoder().decode(files['xl/worksheets/sheet1.xml']);
    assert.ok(!/<f>/.test(xml), '수식 요소 존재');
    assert.ok(!xml.includes('<img'), 'HTML 미이스케이프');
    const back = await IPV.xlsx.readRows(bytes);
    assert.ok(back.flat().some((v) => v === "'=HYPERLINK(\"http://x\",\"y\")"));
  });
};
