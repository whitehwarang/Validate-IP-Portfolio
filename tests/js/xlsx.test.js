'use strict';
const zlib = require('zlib');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { py, pyHas, skip } = require('./harness');

module.exports = ({ test, assert, loadCore }) => {
  const { IPV, synthetic } = loadCore();
  const XL = IPV.xlsx;
  const sheets = [{ name: '시트1', columns: [{ h: '번호' }, { h: '값' }], rows: [['1012345670000', 5], ['=HYPERLINK("http://evil")', '+1'], ['-2+3', '@SUM(A1)'], ['a<b&"c"', '\u0007제어문자']] }];

  test('CRC32 알려진 값', () => { assert.equal(IPV.zip.crc32(new TextEncoder().encode('123456789')), 0xCBF43926); });
  test('열 이름 변환', () => { assert.equal(XL.colName(0), 'A'); assert.equal(XL.colName(25), 'Z'); assert.equal(XL.colName(26), 'AA'); assert.equal(XL.colIndex('AB'), 27); });
  test('수식 주입 방지 접두', () => {
    assert.equal(XL.safeText('=1+1'), "'=1+1"); assert.equal(XL.safeText('+82'), "'+82"); assert.equal(XL.safeText('10-1234567'), '10-1234567');
  });
  test('쓰기→읽기 왕복(무압축)', async () => {
    const rows = await XL.readRows(XL.write(sheets));
    assert.deepEqual(rows[0], ['번호', '값']);
    assert.deepEqual(rows[1], ['1012345670000', '5']);
    assert.equal(rows[2][0], "'=HYPERLINK(\"http://evil\")");
    assert.equal(rows[4][0], 'a<b&"c"'); assert.equal(rows[4][1], '제어문자');
  });
  test('압축(DEFLATE) 파일 읽기', async () => {
    const bytes = XL.write(sheets, { compress: (b) => new Uint8Array(zlib.deflateRawSync(Buffer.from(b))) });
    const rows = await XL.readRows(bytes);
    assert.deepEqual(rows[1], ['1012345670000', '5']);
  });
  test('공유 문자열·지수 표기 숫자 읽기', async () => {
    const files = [
      { name: 'xl/workbook.xml', data: '<workbook xmlns:r="r"><sheets><sheet name="S" sheetId="1" r:id="rId1"/></sheets></workbook>' },
      { name: 'xl/_rels/workbook.xml.rels', data: '<Relationships><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>' },
      { name: 'xl/sharedStrings.xml', data: '<sst><si><t>등록번호</t></si><si><r><t>10-</t></r><r><t>1234567</t></r></si></sst>' },
      { name: 'xl/worksheets/sheet1.xml', data: '<worksheet><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c></row><row r="3"><c r="A3" t="s"><v>1</v></c><c r="C3"><v>1.0123456700000E+12</v></c></row></sheetData></worksheet>' },
    ];
    const rows = await XL.readRows(IPV.zip.build(files));
    assert.deepEqual(rows, [['등록번호'], [], ['10-1234567', '', '1012345670000']]);
  });
  test('XLSX 아닌 파일은 오류', async () => { await assert.rejects(XL.readRows(new TextEncoder().encode('hello')), /XLSX/); });

  test('10개 시트 보고서: openpyxl로 열림·시트 이름·테스트 데이터 표시·수식 없음', async () => {
    if (!pyHas('openpyxl')) skip('Python openpyxl이 없어 실행하지 못함(pip install openpyxl==3.1.5 후 다시 실행)');
    const E = IPV.engine;
    const t = new IPV.transport.MockTransport(synthetic, { delayMs: 0 });
    const s = new E.Session(t, { today: '20261211' });
    const prep = IPV.input.prepare(IPV.input.splitText(synthetic.scenarios.default_submission.concat(['=cmd|calc']).join('\n')), { year: 2026 });
    const lookups = await E.lookupAll(s, prep.entries);
    const holders = E.aggregateHolders(lookups);
    const custs = ['120999900001'];
    const all = await E.searchCandidates(s, custs, E.SEARCH_KINDS);
    const verified = await E.verifyCandidates(s, all.items);
    const result = E.compare({ prep, lookups, custs, repNames: holders[0].names, verified, candidates: all.items, search: all, kinds: E.SEARCH_KINDS });
    result.meta = { calls: s.calls, kinds: E.SEARCH_KINDS, custs, repNames: holders[0].names, searchErrors: all.errors, at: new Date('2026-12-11T10:00:00') };
    const ctx = { result, holders, mode: 'mock' };
    const bytes = XL.write(IPV.report.buildSheets(ctx));
    const f = path.join(os.tmpdir(), `ipv_test_${process.pid}.xlsx`);
    fs.writeFileSync(f, bytes);
    try {
      const out = py(['-c', [
        'import json,sys,openpyxl', 'wb=openpyxl.load_workbook(sys.argv[1])', 'res={"names":wb.sheetnames,"banner":[],"formulas":0,"sheet3":[]}',
        'for ws in wb.worksheets:',
        '    res["banner"].append(str(ws["A1"].value))',
        '    for row in ws.iter_rows():',
        '        for c in row:',
        '            if c.data_type=="f": res["formulas"]+=1',
        'res["sheet3"]=[[c.value for c in r] for r in wb["03_제출권리"].iter_rows(min_row=2,max_row=4)]',
        'res["types"]=sorted({c.data_type for r in wb["03_제출권리"].iter_rows(min_row=3) for c in r[3:5] if c.value is not None})',
        'print(json.dumps(res,ensure_ascii=False))'].join('\n'), f]);
      const r = JSON.parse(out);
      assert.deepEqual(r.names, ['01_검증요약', '02_대표권리자', '03_제출권리', '04_오류의심', '05_전체보유권리', '06_미제출권리', '07_연관권리추천', '08_추가평가검토', '09_권리관계', '10_조회오류']);
      assert.ok(r.banner.every((b) => b.includes('테스트 데이터')), r.banner.join('|'));
      assert.equal(r.formulas, 0);
      assert.equal(r.sheet3[0][0], '순번');
      assert.deepEqual(r.types, ['s']); // 출원번호·등록번호는 문자열
      assert.ok(!fs.readFileSync(f).includes('synthetic_TESTKEY'));
    } finally { fs.unlinkSync(f); }
    const names = IPV.report.buildSheets(ctx).map((x) => [x.name, x.rows.length]);
    const cnt = Object.fromEntries(names);
    assert.equal(cnt['06_미제출권리'], result.unsubmitted.length);
    assert.equal(cnt['05_전체보유권리'], result.summary.heldTotal);
    assert.equal(cnt['03_제출권리'], result.rows.length);
    assert.equal(cnt['04_오류의심'], result.summary.suspect);
    assert.match(IPV.report.fileName(ctx), /^\[테스트데이터\]_IP사전검증_synthetic_가상테크_주식회사_\d{8}\.xlsx$/);
  });
};
