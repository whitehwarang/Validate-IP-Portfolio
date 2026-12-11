'use strict';
module.exports = ({ test, assert, loadCore }) => {
  const { IPV } = loadCore();
  const N = (s) => IPV.num.normalize(s, { year: 2026 });
  test('하이픈 출원번호', () => {
    const r = N('10-2019-0012345');
    assert.equal(r.status, 'ok'); assert.equal(r.numType, 'application'); assert.equal(r.number, '1020190012345'); assert.equal(r.kind, 'patent');
    assert.equal(r.display, '10-2019-0012345');
  });
  test('하이픈 등록번호(7자리) → 13자리', () => {
    const r = N('10-1234567');
    assert.equal(r.status, 'ok'); assert.equal(r.number, '1012345670000'); assert.equal(r.numType, 'registration');
  });
  test('등록번호 2-7-4 형식', () => { assert.equal(N('40-0736088-0000').number, '4007360880000'); });
  test('9자리 등록번호', () => { const r = N('101234567'); assert.equal(r.status, 'ok'); assert.equal(r.number, '1012345670000'); });
  test('13자리 출원번호(끝 0000 아님)', () => { const r = N('1020050050026'); assert.equal(r.numType, 'application'); });
  test('13자리 등록번호(연도 불가)', () => { const r = N('1099900010000'); assert.equal(r.status, 'ok'); assert.equal(r.numType, 'registration'); });
  test('13자리 모호한 번호는 임의 보정하지 않음', () => {
    const r = N('1020190000000'.slice(0, 2) + '2019' + '0010000'); // 10 2019 0010000
    assert.equal(r.status, 'ambiguous'); assert.equal(r.alternatives.length, 2);
  });
  test('KR 접두·제·호·전각 하이픈·공백 제거', () => {
    assert.equal(N('KR 10-2019-0012345').number, '1020190012345');
    assert.equal(N('제10－1234567호').number, '1012345670000');
    assert.equal(N(' 10 - 1234567 ').number, '1012345670000');
  });
  test('엑셀 지수 표기 감지', () => { assert.equal(N('1.02E+12').status, 'excel'); });
  test('엑셀 소수점 제거 + 경고', () => { const r = N('1012345670000.0'); assert.equal(r.status, 'ok'); assert.ok(r.warnings.length); });
  test('7자리 번호는 권리 종류 선택 필요', () => { const r = N('1234567'); assert.equal(r.status, 'kind_unknown'); assert.equal(r.alternatives.length, 4); });
  test('잘못된 권리코드', () => { assert.equal(N('99-1234567').status, 'invalid'); assert.equal(N('9912345670000').status, 'invalid'); });
  test('미래 연도 출원번호 거부', () => { assert.equal(N('10-2099-0012345').status, 'invalid'); });
  test('문자 포함·빈 값·자릿수 오류', () => {
    assert.equal(N('10-12A4567').status, 'invalid'); assert.equal(N('').status, 'invalid'); assert.equal(N('12345').status, 'invalid');
    assert.equal(N('120999900001').status, 'invalid');
  });
  test('상표 41·45·50 계열 출원번호', () => {
    assert.equal(N('41-2020-0012345').kind, 'trademark'); assert.equal(N('45-2020-0012345').kind, 'trademark'); assert.equal(N('50-2020-0012345').kind, 'trademark');
  });
  test('디자인·실용 권리코드', () => { assert.equal(N('30-1234567').kind, 'design'); assert.equal(N('20-2019-0012345').kind, 'utility'); });
};
