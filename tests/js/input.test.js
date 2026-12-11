'use strict';
module.exports = ({ test, assert, loadCore }) => {
  const { IPV } = loadCore();
  test('텍스트 분리(줄·쉼표·탭·공백)와 줄 번호', () => {
    const r = IPV.input.splitText('10-1234567, 10-7654321\n\n40-0123456\t30-0123456');
    assert.deepEqual(r.map((x) => x.raw), ['10-1234567', '10-7654321', '40-0123456', '30-0123456']);
    assert.equal(r[2].row, 3);
  });
  test('중복 제거 시 원본 위치 보존', () => {
    const p = IPV.input.prepare(IPV.input.splitText('10-1234567\n1012345670000\n10-1234567\n잘못된'), { year: 2026 });
    assert.equal(p.counts.unique, 1); assert.equal(p.counts.dup, 2); assert.equal(p.counts.invalid, 1);
    assert.equal(p.entries[0].occurrences.length, 3);
  });
  test('모호한 번호는 사용자 지정으로 확정', () => {
    const raw = '1020190010000';
    const p1 = IPV.input.prepare([{ raw }], { year: 2026 });
    assert.equal(p1.counts.needsChoice, 1);
    const p2 = IPV.input.prepare([{ raw }], { year: 2026, resolve: { [raw]: 'registration' } });
    assert.equal(p2.entries[0].numType, 'registration');
  });
  test('CSV 파싱(따옴표·BOM·세미콜론)', () => {
    const rows = IPV.csv.parse('﻿번호;비고\n"10-1234567";"a;b"\n10-7654321;x');
    assert.deepEqual(rows, [['번호', '비고'], ['10-1234567', 'a;b'], ['10-7654321', 'x']]);
  });
  test('CSV EUC-KR 대체 디코딩', () => {
    const bytes = new Uint8Array([0xb9, 0xf8, 0xc8, 0xa3]); // '번호'(EUC-KR)
    assert.equal(IPV.csv.decode(bytes), '번호');
  });
  test('번호 열·머리글 자동 탐색', () => {
    const rows = [['순번', '등록번호', '명칭'], ['1', '10-1234567', '가'], ['2', '10-7654321', '나'], ['3', '40-0123456', '다']];
    const d = IPV.input.detectColumn(rows);
    assert.equal(d.col, 1); assert.equal(d.headerRow, 0); assert.ok(d.confident);
    assert.equal(IPV.input.fromRows(rows, d.col, d.headerRow).length, 3);
  });
};
