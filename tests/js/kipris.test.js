'use strict';
const path = require('path');
const { ROOT, py } = require('./harness');

/* 가상 KIPRIS: JS(MockTransport)와 Python(fake_server)이 같은 요청에 바이트 단위로 같은 XML을 내는지 확인 */
const CASES = [
  ['reg.info', { registrationNumber: '1099900090000' }],
  ['reg.info', { registrationNumber: '1099900100000' }],
  ['reg.info', { registrationNumber: '1099900050000' }],
  ['reg.info', { registrationNumber: '1099900060000' }],
  ['reg.info', { registrationNumber: '1099900070000' }],
  ['reg.info', { registrationNumber: '1099900080000' }],
  ['reg.info', { registrationNumber: '4099900010000' }],
  ['reg.info', { registrationNumber: '1099999990000' }],
  ['reg.lastRightHolder', { registrationNumber: '1099900080000' }],
  ['patent.search', { applicant: '120999900001', lastvalue: 'R', patent: 'true', utility: 'false', pageNo: '1', numOfRows: '500' }],
  ['patent.search', { applicant: '120999900001', lastvalue: 'R', patent: 'true', utility: 'true', pageNo: '2', numOfRows: '3' }],
  ['patent.search', { applicationNumber: '1020249900013' }],
  ['patent.search', { registerNumber: '1099999990000' }],
  ['patent.biblio', { applicationNumber: '1020189900001' }],
  ['patent.biblio', { applicationNumber: '1020999999999' }],
  ['patent.cpc', { applicationNumber: '1020189900001' }],
  ['patent.claim', { applicationNumber: '1020189900001' }],
  ['trademark.search', { applicantName: '120999900001', registration: 'true', trademark: 'true', character: 'true' }],
  ['trademark.search', { applicantName: '120999900001', registration: 'true' }],
  ['trademark.goods', { applicationNumber: '4020209900002' }],
  ['trademark.simcode', { applicationNumber: '4020209900002' }],
  ['design.search', { applicantName: '120999900001', registration: 'true', etc: 'true', part: 'true', simi: 'true' }],
  ['design.search', { applicantName: '120999900001' }],
  ['patent.search', { applicant: '120999900001', numOfRows: 'x' }],
];

module.exports = ({ test, assert, loadCore }) => {
  const { IPV, synthetic } = loadCore();
  const K = IPV.kipris;
  const render = (op, q) => IPV.mock.render(synthetic, op, q);
  const parse = (op, q) => IPV.xml.parse(render(op, q));

  test('JS 가상 응답 = Python 가짜 서버 응답(바이트 동일)', () => {
    const pyOut0 = py(['-c', [
      'import json,sys', `sys.path.insert(0, ${JSON.stringify(path.join(ROOT, 'tests', 'fake_kipris'))})`,
      'import fake_server as f', 'd=f.load_data()', 'cases=json.loads(sys.stdin.read())',
      'out=[]',
      'for op,q in cases:',
      '    try: out.append(f.render(d,op,q))',
      '    except (ValueError,KeyError): out.append(f.error_xml(f.OLD if op in ("reg.info","reg.lastRightHolder","patent.cpc","patent.claim","trademark.goods","trademark.simcode") else f.NEW,"10","INVALID_REQUEST_PARAMETER_ERROR"))',
      'print(json.dumps(out, ensure_ascii=False))'].join('\n')], { input: JSON.stringify(CASES) });
    const pyOut = JSON.parse(pyOut0);
    CASES.forEach(([op, q], i) => assert.equal(render(op, q), pyOut[i], `${op} ${JSON.stringify(q)}`));
  });

  test('등록사항: 유효 근질권·질권자·의무자', () => {
    const r = K.parseRegInfo(parse('reg.info', { registrationNumber: '1099900090000' }));
    assert.equal(r.found, true); assert.equal(r.pledges.length, 1);
    assert.equal(r.pledges[0].active, true); assert.equal(r.pledges[0].documentName, '근질권설정등록');
    assert.deepEqual(r.pledges[0].pledgees, ['synthetic_가상은행 주식회사']);
    assert.deepEqual(r.lastHolders.map((h) => h.number), ['120999900001']);
  });
  test('등록사항: 원출원번호(분할·변경 출원) 해석, 없으면 빈 값', () => {
    const xml = '<response><header><resultCode>00</resultCode></header><body><items><registrationInfo><registrationRightInfo><registrationNumber>1099900140000</registrationNumber><applicationNumber>1020219900014</applicationNumber><originalApplicationNumber>1020189900001</originalApplicationNumber></registrationRightInfo></registrationInfo></items></body></response>';
    assert.equal(K.parseRegInfo(IPV.xml.parse(xml)).originalApplicationNumber, '1020189900001');
    assert.equal(K.parseRegInfo(parse('reg.info', { registrationNumber: '1099900010000' })).originalApplicationNumber, '');
  });
  test('등록사항: 말소된 질권은 유효하지 않음', () => {
    const r = K.parseRegInfo(parse('reg.info', { registrationNumber: '1099900100000' }));
    assert.equal(r.pledges.length, 1); assert.equal(r.pledges[0].active, false);
    assert.ok(r.ranks.some((k) => k.documentName === '질권등록의 말소등록'));
  });
  test('등록사항: 공동소유·양도·양수·소멸', () => {
    assert.deepEqual(K.parseRegInfo(parse('reg.info', { registrationNumber: '1099900080000' })).lastHolders.map((h) => h.number), ['120999900001', '220999900003']);
    const moved = K.parseRegInfo(parse('reg.info', { registrationNumber: '1099900050000' }));
    assert.deepEqual(moved.lastHolders.map((h) => h.number), ['120999900002']); assert.equal(moved.transfers.length, 1);
    assert.deepEqual(K.parseRegInfo(parse('reg.info', { registrationNumber: '1099900060000' })).lastHolders.map((h) => h.number), ['120999900001']);
    const dead = K.parseRegInfo(parse('reg.info', { registrationNumber: '1099900070000' }));
    assert.equal(dead.terminationCauseName, '등록료불납'); assert.equal(dead.terminationDate, '20210303');
  });
  test('등록사항: 없는 번호는 found=false, 결과코드 00', () => {
    const d = parse('reg.info', { registrationNumber: '1099999990000' });
    assert.equal(K.header(d).ok, true); assert.equal(K.parseRegInfo(d).found, false);
  });
  test('고객번호 검색은 출원인 기준(양수 권리 제외, 양도 권리 포함, 등록만)', () => {
    const c = K.candidateSearch('patent', '120999900001');
    const s = K.parseSearch(parse(c.op, c.params));
    const regs = s.items.map((i) => i.registerNumber);
    assert.equal(s.totalCount, 8);
    assert.ok(regs.includes('1099900050000')); // 양도한 권리도 검색됨
    assert.ok(!regs.includes('1099900060000')); // 양수한 권리는 검색 안 됨
    assert.ok(!regs.includes('1099900070000')); // 소멸 권리 제외(lastvalue=R)
  });
  test('검색 페이지 나눔', () => {
    const s = K.parseSearch(parse('patent.search', { applicant: '120999900001', lastvalue: 'R', pageNo: '3', numOfRows: '4' }));
    assert.equal(s.totalCount, 9); assert.equal(s.items.length, 1); assert.equal(s.pageNo, 3);
  });
  test('상표·디자인 후보 검색 매개변수는 필수 플래그 포함', () => {
    const t = K.candidateSearch('trademark', '120999900001');
    const ts = K.parseSearch(parse(t.op, t.params));
    assert.equal(K.header(parse(t.op, t.params)).ok, true); assert.equal(ts.totalCount, 3);
    const d = K.candidateSearch('design', '120999900001');
    assert.equal(K.parseSearch(parse(d.op, d.params)).totalCount, 2);
  });
  test('필수 플래그 없으면 결과코드 10 + 안내 문구', () => {
    const d = parse('trademark.search', { applicantName: '120999900001', registration: 'true' });
    const h = K.header(d);
    assert.equal(h.code, '10'); assert.match(K.codeMessage(h.code, h.msg), /결과코드 10/);
  });
  test('특허 서지: IPC·초록·청구항·출원인', () => {
    const b = K.parsePatentBiblio(parse('patent.biblio', { applicationNumber: '1020189900001' }));
    assert.equal(b.found, true); assert.deepEqual(b.ipc, ['G06N 3/08', 'G06V 10/82', 'G06T 7/00']);
    assert.equal(b.claims.length, 2); assert.equal(b.applicants[0].code, '120999900001');
    assert.equal(K.parsePatentBiblio(parse('patent.biblio', { applicationNumber: '1020999999999' })).found, false);
  });
  test('CPC·청구항·지정상품·유사군', () => {
    assert.deepEqual(K.parseCpc(parse('patent.cpc', { applicationNumber: '1020189900001' })), ['G06N 3/084', 'G06V 10/82']);
    assert.equal(K.parseClaims(parse('patent.claim', { applicationNumber: '1020189900001' })).length, 2);
    assert.equal(K.parseTmGoods(parse('trademark.goods', { applicationNumber: '4020209900002' }))[1].cls, '42');
    assert.deepEqual(K.parseSimCodes(parse('trademark.simcode', { applicationNumber: '4020209900002' })), ['G390802', 'S123301']);
  });
  test('검색 item 요약', () => {
    const s = K.parseSearch(parse('patent.search', { registerNumber: '1099900010000' }));
    const it = K.itemSummary('patent', s.items[0]);
    assert.equal(it.registrationNumber, '1099900010000'); assert.equal(it.ipc.length, 3); assert.equal(it.status, '등록');
  });
};
