'use strict';
module.exports = ({ test, assert, loadCore }) => {
  const { IPV, synthetic } = loadCore();
  const S = IPV.sim, E = IPV.engine;

  test('IPC 계층 분해·일치 수준', () => {
    assert.deepEqual(S.clsLevels('G06N 3/08'), ['G', 'G06', 'G06N', 'G06N 3', 'G06N 3/08']);
    assert.deepEqual(S.clsLevels('H01M'), ['H', 'H01', 'H01M']);
    assert.equal(S.clsLevels('잘못'), null);
    assert.equal(S.clsSim(['G06N 3/08'], ['G06N 3/08']).score, 1);
    assert.equal(S.clsSim(['G06N 3/08'], ['G06N 3/04']).score, 0.8);
    assert.equal(S.clsSim(['G06N 3/08'], ['G06N 5/02']).score, 0.6);
    assert.equal(S.clsSim(['G06N 3/08'], ['H01M 4/525']).score, 0);
    assert.equal(S.clsSim([], ['G06N']), null);
    assert.deepEqual(S.clsSim(['G06N 3/08'], ['G06N 5/02']).common, [{ code: 'G06N', level: '서브클래스' }]);
  });
  test('문자 n-gram 코사인: 띄어쓰기·조사 차이에 강함, 무관 문장은 낮음', () => {
    const docs = ['영상 객체 인식 장치', '영상객체인식장치를', '이차전지 양극 활물질'].map((t) => S.ngrams(t));
    const idf = S.idf(docs);
    const v = docs.map((m) => S.vec(m, idf));
    assert.ok(S.cos(v[0], v[1]) > 0.5, String(S.cos(v[0], v[1])));
    assert.ok(S.cos(v[0], v[2]) < 0.05);
    assert.equal(S.cos(null, v[0]), null);
  });
  test('키워드 추출: 조사·일반어 제거', () => {
    const k = S.keywords('카메라 영상에서 객체를 검출하는 장치 및 방법');
    assert.ok(k.has('카메라') && k.has('영상') && k.has('객체') && k.has('검출'));
    assert.ok(!k.has('장치') && !k.has('방법') && !k.has('및'));
    const k2 = S.keywords('해상도를 높이는 회로와 다중 해상도 특징');
    assert.ok(k2.has('해상도') && !k2.has('해상') && k2.has('회로'), Array.from(k2).join(','));
  });
  test('자료 없는 항목은 제외하고 가중치 재정규화, 충족률 미달은 분석 불가', () => {
    const base = { kind: 'patent', title: '영상 객체 인식', ipc: ['G06N 3/08'], abstract: '', claims: [] };
    const d = S.prepare([Object.assign({ regNo: 'a' }, base), Object.assign({ regNo: 'b' }, base)]);
    const p = S.pair(d[0], d[1], S.DEFAULT_WEIGHTS);
    assert.equal(p.coverage, 50); assert.equal(p.parts.abstract, null); assert.equal(p.score, 100);
    const d2 = S.prepare([{ regNo: 'a', kind: 'patent', title: '영상' }, { regNo: 'b', kind: 'patent', title: '영상' }]);
    const p2 = S.pair(d2[0], d2[1], S.DEFAULT_WEIGHTS);
    assert.equal(p2.coverage, 20); assert.equal(p2.score, null);
  });
  test('등급 경계와 임계값 변경', () => {
    const th = S.DEFAULT_THRESHOLDS;
    assert.deepEqual(th, { high: 55, mid: 45, low: 35 }); // 홀드아웃 평가로 조정한 기본값(TEST_REPORT §9)
    assert.equal(S.grade(55, th).code, 'HIGH'); assert.equal(S.grade(54.9, th).code, 'MID'); assert.equal(S.grade(45, th).code, 'MID');
    assert.equal(S.grade(35, th).code, 'REF'); assert.equal(S.grade(34.9, th).code, 'LOW'); assert.equal(S.grade(null, th).code, 'NA');
    assert.equal(S.grade(70, { high: 70, mid: 50, low: 30 }).code, 'HIGH');
  });

  test('잔존 존속기간 계수: 12년 이상 1.0, 0년 0.6, 만료일 모르면 감점 없음', () => {
    assert.deepEqual(S.REMAIN, { years: 12, floor: 0.6 });
    assert.deepEqual(S.remainFactor('20381224', '20261224'), { years: 12, factor: 1 });
    assert.equal(S.remainFactor('20461224', '20261224').factor, 1);
    assert.equal(S.remainFactor('20321224', '20261224').factor, 0.8);
    assert.equal(S.remainFactor('20361224', '20261224').factor, 0.933);
    assert.deepEqual(S.remainFactor('20261224', '20261224'), { years: 0, factor: 0.6 });
    assert.equal(S.remainFactor('20201224', '20261224').factor, 0.6);
    assert.deepEqual(S.remainFactor('', '20261224'), { years: null, factor: 1 });
  });
  test('분할·변경 출원 관계: 사유 표시, 점수가 낮아도 최소 추가 검토', async () => {
    const base = { kind: 'patent', ipc: ['G06V 10/82'], cpc: [], claims: [], exp: '20400101' };
    const sub = [Object.assign({}, base, { regNo: '1099900010000', appNo: '1020189900001', origApp: '', title: '영상 객체 인식 장치', abstract: '합성곱 신경망으로 객체를 인식한다' })];
    const cands = [
      Object.assign({}, base, { regNo: '1099900140000', appNo: '1020219900014', origApp: '1020189900001', ipc: ['A01G 25/00'], title: '급수 밸브', abstract: '농장 급수 밸브를 제어한다' }),
      Object.assign({}, base, { regNo: '1099900150000', appNo: '1020219900015', origApp: '', ipc: ['A01G 25/00'], title: '급수 밸브', abstract: '농장 급수 밸브를 제어한다' }),
    ];
    const rec = await S.recommend(sub, cands, { today: '20261211' });
    const fam = rec.byReg['1099900140000'], other = rec.byReg['1099900150000'];
    assert.equal(fam.family.length, 1); assert.ok(fam.familyFloor); assert.equal(fam.grade.code, 'MID');
    assert.match(fam.reasons[0], /10-9990001와 분할·변경 출원\(이 권리가 제출 권리에서 나옴\) 관계/);
    assert.equal(other.family.length, 0); assert.ok(['REF', 'LOW'].includes(other.grade.code));
    assert.equal(S.familyLink({ origApp: 'X', appNo: 'A' }, { origApp: 'X', appNo: 'B' }), '같은 원출원에서 나온 분할·변경 출원');
    assert.equal(S.familyLink({ origApp: '', appNo: 'A' }, { origApp: 'A', appNo: 'B' }), '분할·변경 출원(제출 권리가 이 권리에서 나옴)');
    assert.equal(S.familyLink({ origApp: '', appNo: 'A' }, { origApp: '', appNo: 'B' }), '');
  });
  async function pipeline(opts) {
    const t = new IPV.transport.MockTransport(synthetic, { delayMs: 0 });
    const s = new E.Session(t, { today: '20261211' });
    const prep = IPV.input.prepare(IPV.input.splitText(synthetic.scenarios.default_submission.join('\n')), { year: 2026 });
    const lookups = await E.lookupAll(s, prep.entries);
    const holders = E.aggregateHolders(lookups);
    const custs = ['120999900001'];
    const all = await E.searchCandidates(s, custs, E.SEARCH_KINDS);
    const verified = await E.verifyCandidates(s, all.items);
    const cmp = E.compare({ prep, lookups, custs, repNames: holders[0].names, verified, candidates: all.items, search: all, kinds: E.SEARCH_KINDS });
    const before = s.calls;
    const plan = S.plan(cmp, opts);
    const data = await S.collect(s, plan);
    const rec = await S.recommend(data.submitted, data.candidates, opts);
    return { t, s, cmp, plan, data, rec, extraCalls: s.calls - before };
  }
  test('가상 데이터 추천: 영상 인식 특허가 우선, 무관 특허는 낮음', async () => {
    const { rec } = await pipeline({ claims: true, cpc: true });
    const p3 = rec.byReg['1099900030000'], p4 = rec.byReg['1099900040000'];
    assert.equal(p3.rank, 1); assert.ok(p3.score >= 60, String(p3.score)); assert.ok(['HIGH', 'MID'].includes(p3.grade.code));
    assert.equal(p3.best.regNo, '1099900010000');
    assert.ok(p3.commonClasses.some((c) => /G06/.test(c)));
    assert.ok(p3.keywords.length >= 3, p3.keywords.join(','));
    assert.ok(p4.score < p3.score);
    assert.ok(p3.reasons.length >= 1 && !p3.reasons.join(' ').match(/상호보완|동일 제품/));
    assert.equal(p3.coverage, 100);
  });
  test('상표·디자인은 같은 종류끼리만 기초 비교', async () => {
    const { rec } = await pipeline({});
    const t2 = rec.byReg['4099900020000'], t3 = rec.byReg['4099900030000'], d2 = rec.byReg['3099900020000'];
    assert.equal(t2.best.regNo, '4099900010000');
    assert.ok(t2.score > t3.score, `${t2.score} > ${t3.score}`); // 같은 유사군 G390802
    assert.ok(t2.commonClasses.some((c) => /G390802/.test(c)));
    assert.equal(d2.best.regNo, '3099900010000');
    assert.ok(Object.keys(t2.parts).every((k) => ['simCodes', 'tmClass', 'tmTitle'].includes(k)));
  });
  test('호출 계획: 청구항·CPC는 선택 시에만, 캐시 재사용', async () => {
    const a = await pipeline({});
    assert.ok(a.plan.calls.every(([op]) => op !== 'patent.claim' && op !== 'patent.cpc'));
    assert.equal(a.extraCalls, a.plan.calls.length);
    const b = await pipeline({ claims: true, cpc: true });
    assert.ok(b.plan.calls.some(([op]) => op === 'patent.claim') && b.plan.calls.some(([op]) => op === 'patent.cpc'));
    assert.ok(b.rec.byReg['1099900030000'].parts.claims != null);
    assert.equal(a.rec.byReg['1099900030000'].parts.claims, null); // 청구항 미수집 → 제외·재정규화
  });
  test('추천 점수 = 유사도 × 잔존 계수(끄면 유사도 그대로), 사유에 표시', async () => {
    const { data } = await pipeline({});
    // P04 만료일을 2029-02로 바꾼 사본(잔존 약 2.2년)
    const cands = data.candidates.map((d) => (d.regNo === '1099900040000' ? Object.assign({}, d, { exp: '20290211' }) : d));
    const on = await S.recommend(data.submitted, cands, { today: '20261211' });
    const off = await S.recommend(data.submitted, cands, { today: '20261211', remain: false });
    const u1on = on.byReg['1099900040000'], u1off = off.byReg['1099900040000'];
    assert.ok(u1on.remainApplied); assert.ok(u1on.remain.factor < 0.75 && u1on.remain.factor > 0.65, String(u1on.remain.factor));
    assert.equal(u1on.score, Math.round(u1on.similarity * u1on.remain.factor * 10) / 10);
    assert.equal(u1off.score, u1off.similarity); assert.equal(u1off.remainApplied, false);
    assert.ok(u1on.reasons.some((x) => /잔존 존속기간 약 2\.\d년/.test(x)));
    const p3 = on.byReg['1099900030000']; // 만료 2040 → 감점 없음
    assert.equal(p3.score, p3.similarity); assert.equal(p3.remainApplied, false);
    const t3 = on.byReg['4099900030000']; // 상표(만료 2029) → 갱신 가능해 감점 없음
    assert.equal(t3.remain.factor, 1); assert.ok(t3.remain.renewable); assert.equal(t3.score, t3.similarity);
    assert.equal(on.settings.remain, true); assert.equal(off.settings.remain, false);
    assert.ok(on.notes.some((n) => /잔존 존속기간 계수/.test(n)));
  });
  test('가중치 변경은 재조회 없이 재계산', async () => {
    const { data } = await pipeline({});
    const r1 = await S.recommend(data.submitted, data.candidates, {});
    const r2 = await S.recommend(data.submitted, data.candidates, { weights: { cls: 100, title: 0, abstract: 0, claims: 0 } });
    assert.notEqual(r1.byReg['1099900040000'].score, r2.byReg['1099900040000'].score);
    assert.equal(r2.settings.weights.cls, 100);
  });
  test('엑셀 07·08 시트에 추천·선택 결과 반영', async () => {
    const { cmp, rec } = await pipeline({});
    cmp.meta = { kinds: E.SEARCH_KINDS, custs: ['120999900001'], repNames: ['x'], searchErrors: [] };
    const sheets = IPV.report.buildSheets({ result: cmp, holders: [], mode: 'mock', recommend: rec, selected: new Set(['1099900030000']), settings: rec.settings });
    const s7 = sheets.find((x) => x.name === '07_연관권리추천'), s8 = sheets.find((x) => x.name === '08_추가평가검토');
    assert.equal(s7.rows.length, rec.items.length); assert.equal(s8.rows.length, 1); assert.equal(s8.rows[0][2], '10-9990003');
    const s1 = sheets[0].rows.find((r) => r[0] === '유사도 분석 가중치');
    assert.match(s1[1], /IPC·CPC 30%/);
    assert.match(sheets[0].rows.find((r) => r[0] === '잔존 존속기간 반영')[1], /^함/);
    assert.equal(sheets[0].rows.find((r) => r[0] === '의뢰 기업명(입력)')[1], '입력 안 함');
    const cols = s7.columns.map((c) => c.h);
    ['추천 점수', '유사도(계수 적용 전)', '잔존 존속기간(년)', '잔존기간 계수', '수집 경로'].forEach((h) => assert.ok(cols.includes(h), h));
    assert.equal(s7.rows[0].length, cols.length);
  });
  test('가중치·임계값 입력 검사', () => {
    const ok = S.checkSettings({ cls: '30', title: '20', abstract: '35', claims: '15' }, { high: '80', mid: '60', low: '40' });
    assert.ok(ok.ok); assert.equal(ok.sum, 100); assert.equal(ok.weights.cls, 30);
    const sum = S.checkSettings({ cls: 30, title: 20, abstract: 35, claims: 10 }, S.DEFAULT_THRESHOLDS);
    assert.ok(!sum.ok); assert.match(sum.errors[0], /합계가 95%/);
    const bad = S.checkSettings({ cls: '-1', title: 'a', abstract: '35.5', claims: '' }, S.DEFAULT_THRESHOLDS);
    assert.ok(!bad.ok); assert.equal(bad.errors.length, 4);
    const order = S.checkSettings(S.DEFAULT_WEIGHTS, { high: 60, mid: 60, low: 40 });
    assert.ok(!order.ok); assert.match(order.errors[0], /순서/);
    const range = S.checkSettings(S.DEFAULT_WEIGHTS, { high: 120, mid: 60, low: 0 });
    assert.ok(!range.ok);
  });
  test('남은 호출 수는 캐시에 없는 요청만 센다', async () => {
    const { plan, s, cmp } = await pipeline({});
    assert.equal(S.pendingCalls(s, plan), 0);
    const plan2 = S.plan(cmp, { claims: true });
    assert.ok(S.pendingCalls(s, plan2) > 0);
    assert.equal(S.pendingCalls(null, plan), plan.calls.length);
  });
  test('선택 권리 별도 파일: 시트 1개, 선택 건만, 테스트 표시', async () => {
    const { cmp, rec } = await pipeline({});
    cmp.meta = { custs: ['120999900001'], repNames: ['synthetic_가상테크 주식회사'] };
    const ctx = { result: cmp, mode: 'mock', recommend: rec, selected: new Set(['1099900030000', '1099900040000']) };
    const sh = IPV.report.buildSelectedSheets(ctx);
    assert.equal(sh.length, 1); assert.equal(sh[0].rows.length, 2); assert.ok(sh[0].banner);
    assert.match(IPV.report.selectedFileName(ctx), /^\[테스트데이터\]_추가평가검토_synthetic_가상테크_주식회사_\d{8}\.xlsx$/);
    const bytes = IPV.xlsx.write(sh, {});
    const back = IPV.xlsx.readRows ? await IPV.xlsx.readRows(bytes) : null;
    if (back) assert.ok(back.some((r) => r.includes('10-9990003')));
  });
};
