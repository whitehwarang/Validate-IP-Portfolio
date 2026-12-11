'use strict';
module.exports = ({ test, assert, loadCore }) => {
  const { IPV, synthetic } = loadCore();
  const E = IPV.engine;
  const MAIN = '120999900001';
  const TODAY = '20261211';

  async function runAll(submission, opts) {
    opts = opts || {};
    const t = new IPV.transport.MockTransport(synthetic, { delayMs: 0, failOps: opts.failOps });
    const s = new E.Session(t, { today: TODAY });
    const prep = IPV.input.prepare(IPV.input.splitText(submission.join('\n')), { year: 2026, resolve: opts.resolve });
    const lookups = await E.lookupAll(s, prep.entries);
    const holders = E.aggregateHolders(lookups);
    const custs = opts.custs || [holders[0].number];
    const first = await E.searchCandidates(s, custs, E.SEARCH_KINDS, { firstPageOnly: true });
    const est = E.estimate(s, first);
    const all = await E.searchCandidates(s, custs, E.SEARCH_KINDS);
    const verified = await E.verifyCandidates(s, all.items);
    const repNames = holders.filter((h) => custs.includes(h.number)).flatMap((h) => h.names);
    const cmp = E.compare({ prep, lookups, custs, repNames, verified, today: TODAY });
    return { t, s, prep, lookups, holders, first, est, all, verified, cmp };
  }
  const rowOf = (cmp, regNo) => cmp.rows.find((r) => r.regNo === regNo);

  test('가상 제출 목록 전체 흐름: 대표 권리자 추정', async () => {
    const r = await runAll(synthetic.scenarios.default_submission);
    assert.equal(r.holders[0].number, MAIN);
    assert.ok(r.holders.some((h) => h.number === '120999900011' && h.sameNameNumbers.includes(MAIN)));
  });
  test('분류: 정상·타인 소유·소멸·공동소유·질권·동명 다른 번호·미등록·번호 오류', async () => {
    const { cmp } = await runAll(synthetic.scenarios.default_submission);
    const cat = (reg) => rowOf(cmp, reg).category.code;
    assert.equal(cat('1099900010000'), 'OK');
    assert.equal(cat('1099900020000'), 'OK');
    assert.equal(cat('1099900060000'), 'OK'); // 양수 권리(출원번호로 제출)
    assert.ok(rowOf(cmp, '1099900060000').flags.includes(E.FLAG.TRANSFERRED_IN));
    assert.equal(cat('1099900050000'), 'OTHER_OWNER'); // 양도한 권리
    assert.equal(cat('1099900110000'), 'OTHER_OWNER');
    assert.equal(cat('1099900070000'), 'STATUS'); // 등록료불납 소멸
    assert.equal(cat('1099900080000'), 'CHECK'); assert.ok(rowOf(cmp, '1099900080000').flags.includes(E.FLAG.CO_OWNED));
    assert.equal(cat('1099900090000'), 'CHECK'); assert.ok(rowOf(cmp, '1099900090000').flags.includes(E.FLAG.PLEDGE));
    assert.equal(cat('1099900100000'), 'OK'); assert.ok(rowOf(cmp, '1099900100000').flags.includes(E.FLAG.PLEDGE_RELEASED));
    assert.equal(cat('1099900120000'), 'CHECK'); assert.ok(rowOf(cmp, '1099900120000').flags.includes(E.FLAG.SAME_NAME));
    const unreg = cmp.rows.find((x) => x.appNo === '1020249900013');
    assert.equal(unreg.category.code, 'STATUS'); assert.match(unreg.reason, /공개/);
    const nf = cmp.rows.find((x) => x.display === '10-9999999');
    assert.equal(nf.category.code, 'NOT_FOUND');
    assert.ok(cmp.rows.some((x) => x.category.code === 'NUMBER_ERROR' && /지수/.test(x.reason)));
    assert.ok(rowOf(cmp, '1099900010000').flags.includes(E.FLAG.DUPLICATE));
  });
  test('상표·디자인·실용 제출 권리는 명칭까지 확인', async () => {
    const { cmp } = await runAll(synthetic.scenarios.default_submission);
    assert.equal(rowOf(cmp, '4099900010000').title, 'synthetic_GASANGVISION');
    assert.equal(rowOf(cmp, '3099900010000').title, 'synthetic_감시카메라');
    assert.equal(rowOf(cmp, '2099900010000').category.code, 'OK');
  });
  test('미제출: 보유 중인 유효 권리만(양도·소멸·제출분 제외)', async () => {
    const { cmp } = await runAll(synthetic.scenarios.default_submission);
    const regs = cmp.unsubmitted.map((u) => u.regNo).sort();
    assert.deepEqual(regs, ['1099900030000', '1099900040000', '3099900020000', '4099900020000', '4099900030000']);
    assert.ok(cmp.transferredOut.some((x) => x.item.registrationNumber === '1099900050000') === false); // 제출분은 비교 대상 제외
    assert.equal(cmp.summary.counts.UNSUBMITTED, 5);
  });
  test('양도한 권리가 미제출 후보에서 빠짐(제출하지 않은 경우)', async () => {
    const { cmp } = await runAll(['10-9990001']);
    assert.ok(cmp.transferredOut.some((x) => x.item.registrationNumber === '1099900050000'));
    assert.ok(!cmp.unsubmitted.some((u) => u.regNo === '1099900050000'));
  });
  test('호출 수: 같은 요청은 한 번만(캐시), 추정치 표시', async () => {
    const r = await runAll(synthetic.scenarios.default_submission);
    const keys = r.t.log.map(([op, q]) => op + JSON.stringify(q));
    assert.equal(keys.length, new Set(keys).size, '중복 호출 있음');
    assert.equal(r.s.calls, r.t.calls);
    assert.equal(r.est.candidates, 8 + 1 + 3 + 2);
    assert.ok(r.est.verifyCalls <= r.est.candidates);
  });
  test('조회 실패는 미검증으로 표시(없음으로 표시하지 않음)', async () => {
    const { cmp } = await runAll(['10-9990001', '40-9990001'], { failOps: { 'reg.info': 'NETWORK_ERROR' }, custs: [MAIN] });
    assert.ok(cmp.rows.every((x) => x.category.code === 'FAILED'));
    assert.equal(cmp.unsubmitted.length, 0); assert.ok(cmp.verifyFailed.length > 0);
  });
  test('모호한 번호는 확인 필요, 사용자 지정 시 조회', async () => {
    const amb = '1020190010000';
    const a = await runAll([amb, '10-9990001']);
    assert.equal(a.cmp.rows.find((x) => x.input === amb).category.code, 'CHECK');
    const b = await runAll([amb, '10-9990001'], { resolve: { [amb]: 'registration' } });
    const row = b.cmp.rows.find((x) => x.input === amb);
    assert.equal(row.category.code, 'NOT_FOUND'); assert.ok(row.flags.includes(E.FLAG.USER_TYPE));
  });
  test('존속기간 만료일 경과(소멸 미기재)는 확인 필요', async () => {
    const { cmp } = await runAll(['20-9990001'], { custs: [MAIN] });
    // 오늘을 2030년으로 바꿔 실용신안(만료 20290205) 확인
    const t = new IPV.transport.MockTransport(synthetic, { delayMs: 0 });
    const s = new E.Session(t, { today: '20300101' });
    const prep = IPV.input.prepare([{ raw: '20-9990001' }], { year: 2026 });
    const lookups = await E.lookupAll(s, prep.entries);
    const c2 = E.compare({ prep, lookups, custs: [MAIN], repNames: [], verified: [] });
    assert.equal(cmp.rows[0].category.code, 'OK');
    assert.equal(c2.rows[0].category.code, 'CHECK'); assert.ok(c2.rows[0].flags.includes(E.FLAG.EXPIRY_PASSED));
  });
  test('취소하면 남은 조회는 보내지 않고 미검증 처리', async () => {
    const t = new IPV.transport.MockTransport(synthetic, { delayMs: 20 });
    const s = new E.Session(t, { today: TODAY, concurrency: 1 });
    const prep = IPV.input.prepare(IPV.input.splitText(synthetic.scenarios.default_submission.join('\n')), { year: 2026 });
    setTimeout(() => s.cancel(), 30);
    const lookups = await E.lookupAll(s, prep.entries);
    assert.equal(lookups.aborted, true);
    assert.ok(t.calls < prep.entries.length);
    const cmp = E.compare({ prep, lookups, custs: [MAIN], repNames: [], verified: [] });
    assert.ok(cmp.rows.some((x) => x.category.code === 'FAILED'));
  });
  test('여러 고객번호를 같은 권리자로 묶기', async () => {
    const { cmp } = await runAll(synthetic.scenarios.default_submission, { custs: [MAIN, '120999900011'] });
    assert.equal(rowOf(cmp, '1099900120000').category.code, 'OK');
  });
};
