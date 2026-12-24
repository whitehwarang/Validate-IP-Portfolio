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
    const kinds = opts.kinds || E.SEARCH_KINDS;
    const first = await E.searchCandidates(s, custs, kinds, { firstPageOnly: true });
    const est = E.estimate(s, first);
    const all = await E.searchCandidates(s, custs, kinds);
    const verified = await E.verifyCandidates(s, all.items);
    const repNames = holders.filter((h) => custs.includes(h.number)).flatMap((h) => h.names);
    const cmp = E.compare({ prep, lookups, custs, repNames, verified, candidates: all.items, search: all, kinds, soleOnly: opts.soleOnly, today: TODAY });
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
    // 공동소유·질권은 주 분류가 아니라 보조 속성(지시서 §9.2)
    assert.equal(cat('1099900080000'), 'OK'); assert.ok(rowOf(cmp, '1099900080000').flags.includes(E.FLAG.CO_OWNED));
    assert.equal(cat('1099900090000'), 'OK'); assert.ok(rowOf(cmp, '1099900090000').flags.includes(E.FLAG.PLEDGE));
    assert.equal(rowOf(cmp, '1099900090000').pledgeInfo.code, 'active');
    assert.match(rowOf(cmp, '1099900090000').pledgeInfo.detail, /synthetic_가상은행/);
    assert.equal(rowOf(cmp, '1099900010000').pledgeInfo.code, 'none');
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
  test('대표 권리자 집계: 단독·공동소유 건수, 일치율, 후보', async () => {
    const { holders } = await runAll(synthetic.scenarios.default_submission);
    const m = holders.find((h) => h.number === MAIN);
    assert.equal(m.count, 10); assert.equal(m.joint, 1); assert.equal(m.sole, 9); assert.equal(m.candidate, true);
    assert.equal(holders.found, 13); assert.equal(m.matchRate, IPV.util.pct(10, 13)); assert.equal(holders.tie, false);
  });
  test('대표 권리자 후보 동률 표시', async () => {
    const t = new IPV.transport.MockTransport(synthetic, { delayMs: 0 });
    const s = new E.Session(t, { today: TODAY });
    const prep = IPV.input.prepare([{ raw: '10-9990001' }, { raw: '10-9990011' }], { year: 2026 });
    const hs = E.aggregateHolders(await E.lookupAll(s, prep.entries));
    assert.equal(hs.tie, true); assert.equal(hs.filter((h) => h.candidate).length, 2);
  });
  test('조회 범위 제외: 선택하지 않은 권리 종류', async () => {
    const { cmp } = await runAll(synthetic.scenarios.default_submission, { kinds: ['patent'], custs: [MAIN] });
    assert.equal(rowOf(cmp, '4099900010000').category.code, 'SCOPE');
    assert.equal(rowOf(cmp, '2099900010000').category.code, 'SCOPE');
    assert.deepEqual(cmp.unsubmitted.map((u) => u.regNo).sort(), ['1099900030000', '1099900040000']);
  });
  test('단독소유만: 공동소유 권리는 범위 제외', async () => {
    const { cmp } = await runAll(synthetic.scenarios.default_submission, { soleOnly: true, custs: [MAIN] });
    assert.equal(rowOf(cmp, '1099900080000').category.code, 'SCOPE');
  });
  test('제출 비율: 완료 시 정상 제출 / 전체 유효 보유', async () => {
    const { cmp } = await runAll(synthetic.scenarios.default_submission);
    const sm = cmp.summary;
    assert.equal(sm.complete, true);
    assert.equal(sm.heldTotal, sm.okSubmitted + cmp.unsubmitted.length);
    assert.equal(sm.coverage, IPV.util.pct(sm.okSubmitted, sm.heldTotal));
  });
  test('제출 비율: 조회 실패가 있으면 산출하지 않음', async () => {
    const { cmp } = await runAll(['10-9990001', '40-9990001'], { failOps: { 'trademark.search': 'NETWORK_ERROR' }, custs: [MAIN] });
    assert.equal(cmp.summary.complete, false); assert.equal(cmp.summary.coverage, null);
    assert.ok(cmp.summary.incompleteReasons.some((r) => /후보 검색/.test(r)));
  });
  test('양수 권리의 원출원인 고객번호로 후보 수집 확장(보유 판단은 대표 권리자 번호로만)', async () => {
    const t = new IPV.transport.MockTransport(synthetic, { delayMs: 0 });
    const s = new E.Session(t, { today: TODAY });
    const prep = IPV.input.prepare(IPV.input.splitText(synthetic.scenarios.default_submission.join('\n')), { year: 2026 });
    const lookups = await E.lookupAll(s, prep.entries);
    const before = s.calls;
    const prior = await E.priorApplicantCustomers(s, lookups, [MAIN]);
    // 제출한 양수 권리 P06(타사 출원 → 대표 권리자 양수)의 출원인만 나온다. 양도한 P05(현재 타사 보유)는 근거가 아니다.
    assert.deepEqual(prior.map((p) => p.number), ['120999900002']);
    assert.deepEqual(prior[0].regNos, ['1099900060000']);
    assert.equal(prior.checked, 1); assert.equal(s.calls - before, 1); // 서지 1회
    const searchCusts = [MAIN, '120999900002'];
    const first = await E.searchCandidates(s, searchCusts, E.SEARCH_KINDS, { firstPageOnly: true });
    const estAll = E.estimate(s, first, 500, searchCusts), estRep = E.estimate(s, first, 500, [MAIN]);
    assert.ok(estAll.candidates > estRep.candidates);
    const all = await E.searchCandidates(s, searchCusts, E.SEARCH_KINDS);
    const verified = await E.verifyCandidates(s, all.items);
    const holders = E.aggregateHolders(lookups);
    const cmp = E.compare({ prep, lookups, custs: [MAIN], repNames: holders[0].names, verified, candidates: all.items, search: all, kinds: E.SEARCH_KINDS, today: TODAY });
    const p14 = cmp.unsubmitted.find((r) => r.regNo === '1099900140000');
    assert.ok(p14, '원출원인 검색으로 찾은 양수 권리(P14)가 미제출 보유로 잡혀야 함');
    assert.ok(p14.viaPrior); assert.ok(p14.flags.includes(E.FLAG.TRANSFERRED_IN)); assert.match(p14.reason, /원출원인 고객번호\(120999900002\)/);
    assert.equal(cmp.summary.viaPrior, 1);
    // 원출원인이 지금 보유한 권리(P11)는 대표 권리자 보유로 세지 않는다
    assert.ok(!cmp.unsubmitted.some((r) => r.regNo === '1099900110000'));
    // 확장 없이 대표 권리자 번호만 쓰면 P14는 없다
    const base = await runAll(synthetic.scenarios.default_submission);
    assert.ok(!base.cmp.unsubmitted.some((r) => r.regNo === '1099900140000'));
  });
  test('원출원인 확장: 양수 권리가 없거나 상표·디자인이면 서지를 부르지 않음', async () => {
    const t = new IPV.transport.MockTransport(synthetic, { delayMs: 0 });
    const s = new E.Session(t, { today: TODAY });
    const prep = IPV.input.prepare(IPV.input.splitText(['10-9990001', '10-9990002', '40-9990001'].join('\n')), { year: 2026 });
    const lookups = await E.lookupAll(s, prep.entries);
    const before = s.calls;
    const prior = await E.priorApplicantCustomers(s, lookups, [MAIN]);
    assert.equal(prior.length, 0); assert.equal(s.calls, before);
  });
  test('의뢰 기업명과 대표 권리자 명칭 비교(법인 표기·공백 무시, 경고만)', async () => {
    assert.equal(E.nameMatches('', ['x']), null);
    assert.equal(E.nameMatches('(주)가상테크', ['synthetic_가상테크 주식회사']), true);
    assert.equal(E.nameMatches('㈜ 가상테크', ['가상테크 주식회사']), true);
    assert.equal(E.nameMatches('다른회사', ['가상테크 주식회사']), false);
    const r = await runAll(synthetic.scenarios.default_submission);
    const input = { prep: r.prep, lookups: r.lookups, custs: [MAIN], repNames: r.holders[0].names, verified: r.verified, candidates: r.all.items, search: r.all, kinds: E.SEARCH_KINDS, today: TODAY };
    const bad = E.compare(Object.assign({}, input, { expectedName: '(주)다른기업' }));
    assert.equal(bad.summary.nameMatch, false); assert.equal(bad.summary.warnings[0].code, 'EXPECTED_NAME_MISMATCH');
    assert.deepEqual(bad.summary.counts, r.cmp.summary.counts); // 분류는 바꾸지 않는다
    const ok = E.compare(Object.assign({}, input, { expectedName: '가상테크' }));
    assert.equal(ok.summary.nameMatch, true); assert.equal(ok.summary.warnings.length, 0);
    assert.equal(r.cmp.summary.nameMatch, null);
  });
  test('질권 정보: 등록원부 순위 정보 없으면 확인 불가', () => {
    assert.equal(E.pledgeInfo({ found: true, ranks: [], pledges: [] }).label, '확인 불가');
    assert.equal(E.pledgeInfo(null).label, '확인 불가');
  });
};
