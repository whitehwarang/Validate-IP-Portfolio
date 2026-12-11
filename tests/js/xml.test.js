'use strict';
module.exports = ({ test, assert, loadCore }) => {
  const { IPV } = loadCore();
  const X = IPV.xml;
  test('기본 구조·엔티티·CDATA·자기닫힘·속성', () => {
    const d = X.parse('<?xml version="1.0"?><r a="1 &amp; 2"><x>A &lt;B&gt; &#xAC00;&#44032;</x><y/><z><![CDATA[<b>t</b>]]></z><!-- c --></r>');
    const r = X.first(d, 'r');
    assert.equal(r.attrs.a, '1 & 2'); assert.equal(X.txt(r, 'x'), 'A <B> 가가'); assert.equal(X.txt(r, 'y'), ''); assert.equal(X.txt(r, 'z'), '<b>t</b>');
  });
  test('혼합 마크업(청구항 P 태그) 텍스트 합치기', () => {
    const d = X.parse('<claim><P num="1">제1항 <B>장치</B>.</P></claim>');
    assert.equal(X.txt(d, 'claim'), '제1항 장치.');
  });
  test('닫히지 않은 태그·잘못된 마크업에도 예외 없음', () => {
    assert.doesNotThrow(() => X.parse('<a><b>1</a><c>2'));
    assert.doesNotThrow(() => X.parse('<<<>>>&bogus;'));
  });
  test('map은 직계 자식 첫 값만', () => {
    const d = X.parse('<i><a>1</a><a>2</a><b> x  y </b></i>');
    assert.deepEqual(X.map(X.first(d, 'i')), { a: '1', b: 'x y' });
  });
};
