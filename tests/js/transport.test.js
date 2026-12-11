'use strict';
module.exports = ({ test, assert, loadCore }) => {
  const { IPV, synthetic } = loadCore();
  const T = IPV.transport;
  function fakeFetch(handler) {
    const calls = [];
    const f = async (url, init) => { calls.push({ url, init }); return handler(url, init); };
    f.calls = calls;
    return f;
  }
  const resp = (status, body, ctype, headers) => new Response(body, { status, headers: Object.assign({ 'Content-Type': ctype }, headers || {}) });

  test('중계기 호출: 토큰·작업ID 헤더, 쿼리 인코딩, XML 해석', async () => {
    const xml = IPV.mock.render(synthetic, 'reg.info', { registrationNumber: '1099900010000' });
    const f = fakeFetch(() => resp(200, xml, 'text/xml;charset=UTF-8', { 'X-IPV-Attempts': '2' }));
    const t = new T.RelayTransport('tok123', f);
    const r = await t.call('reg.info', { registrationNumber: '1099900010000' }, { job: 'job_1' });
    assert.equal(r.ok, true); assert.equal(r.attempts, 2);
    assert.equal(f.calls[0].url, '/api/kipris/reg.info?registrationNumber=1099900010000');
    assert.equal(f.calls[0].init.headers['X-IPV-Token'], 'tok123'); assert.equal(f.calls[0].init.headers['X-IPV-Job'], 'job_1');
    assert.equal(f.calls[0].init.credentials, 'same-origin');
  });
  test('중계기 JSON 오류 → errorCode/message 전달', async () => {
    const f = fakeFetch(() => resp(400, JSON.stringify({ ok: false, errorCode: 'KEY_MISSING', message: 'Key 없음', detail: '' }), 'application/json'));
    const r = await new T.RelayTransport('t', f).call('reg.info', { registrationNumber: '1' });
    assert.equal(r.ok, false); assert.equal(r.errorCode, 'KEY_MISSING'); assert.equal(r.httpStatus, 400);
  });
  test('KIPRIS 결과코드 30 → KIPRIS_30', async () => {
    const xml = '<response><header><resultCode>30</resultCode><resultMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</resultMsg></header></response>';
    const r = await new T.RelayTransport('t', fakeFetch(() => resp(200, xml, 'text/xml'))).call('reg.info', {});
    assert.equal(r.ok, false); assert.equal(r.errorCode, 'KIPRIS_30'); assert.match(r.message, /API Key/);
  });
  test('중계기 연결 실패 → RELAY_UNREACHABLE', async () => {
    const r = await new T.RelayTransport('t', async () => { throw new TypeError('Failed to fetch'); }).call('reg.info', {});
    assert.equal(r.errorCode, 'RELAY_UNREACHABLE');
    const h = await new T.RelayTransport('t', async () => { throw new TypeError('x'); }).health();
    assert.equal(h.ok, false);
  });
  test('fetch 취소 → CANCELLED', async () => {
    const r = await new T.RelayTransport('t', async () => { const e = new Error('a'); e.name = 'AbortError'; throw e; }).call('reg.info', {});
    assert.equal(r.errorCode, 'CANCELLED');
  });
  test('Key 등록 요청 본문은 JSON, 응답 Key는 마스킹 값만 사용', async () => {
    const f = fakeFetch(() => resp(200, JSON.stringify({ ok: true, keySet: true, keyMasked: 'ABCD********' }), 'application/json'));
    const r = await new T.RelayTransport('t', f).setKey('ABCDEFGHIJ');
    assert.equal(r.keyMasked, 'ABCD********');
    assert.equal(f.calls[0].init.method, 'POST'); assert.equal(f.calls[0].init.headers['Content-Type'], 'application/json');
  });
  test('테스트 모드 전송: 호출 기록·허용 외 오퍼레이션·취소', async () => {
    const m = new T.MockTransport(synthetic, { delayMs: 0 });
    const r = await m.call('reg.info', { registrationNumber: '1099900010000' });
    assert.equal(r.ok, true); assert.equal(m.calls, 1);
    assert.equal((await m.call('evil.op', {})).errorCode, 'OPERATION_NOT_ALLOWED');
    const ac = new AbortController(); ac.abort();
    assert.equal((await m.call('reg.info', {}, { signal: ac.signal })).errorCode, 'CANCELLED');
    const m2 = new T.MockTransport(synthetic, { delayMs: 50 });
    const ac2 = new AbortController();
    const p = m2.call('reg.info', {}, { signal: ac2.signal }); ac2.abort();
    assert.equal((await p).errorCode, 'CANCELLED');
  });
  test('동시성 풀: 순서 보존·동시 실행 상한·취소', async () => {
    let active = 0, peak = 0;
    const out = await IPV.util.pool([1, 2, 3, 4, 5, 6], 2, async (x) => { active++; peak = Math.max(peak, active); await new Promise((r) => setTimeout(r, 5)); active--; return x * 2; });
    assert.deepEqual(out, [2, 4, 6, 8, 10, 12]); assert.equal(peak, 2);
    const ac = new AbortController();
    const part = await IPV.util.pool([1, 2, 3, 4], 1, async (x) => { if (x === 2) ac.abort(); return x; }, { signal: ac.signal });
    assert.equal(part.aborted, true); assert.equal(part[0], 1); assert.equal(part[1], 2); assert.equal(part[2], undefined);
  });
};
