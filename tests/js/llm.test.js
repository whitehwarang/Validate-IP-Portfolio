'use strict';
module.exports = ({ test, assert, loadCore }) => {
  const { IPV } = loadCore();
  const L = IPV.llm;
  test('LLM: 비활성 상태, 제공자 5종', async () => {
    assert.equal(L.ENABLED, false);
    assert.deepEqual(L.PROVIDERS.map((p) => p.label), ['OpenAI', 'Anthropic Claude', 'Google Gemini', '사용자 지정 API', 'OpenAI 호환 API']);
    const r = await L.analyze({ prompt: 'x' });
    assert.equal(r.ok, false); assert.equal(r.errorCode, 'LLM_DISABLED');
  });
  test('LLM: 제공자별 요청·응답 형식 변환(네트워크 없음)', () => {
    const req = { system: 's', prompt: 'p', maxTokens: 10 };
    assert.deepEqual(L.buildBody('openai-chat', 'm', req).messages, [{ role: 'system', content: 's' }, { role: 'user', content: 'p' }]);
    const a = L.buildBody('anthropic-messages', 'm', req);
    assert.equal(a.system, 's'); assert.equal(a.max_tokens, 10); assert.deepEqual(a.messages, [{ role: 'user', content: 'p' }]);
    const g = L.buildBody('gemini-generate', 'm', req);
    assert.equal(g.systemInstruction.parts[0].text, 's'); assert.equal(g.contents[0].parts[0].text, 'p');
    assert.equal(L.parseBody('openai-chat', { choices: [{ message: { content: 'A' } }] }).text, 'A');
    assert.equal(L.parseBody('anthropic-messages', { content: [{ type: 'text', text: 'B' }, { type: 'tool_use' }] }).text, 'B');
    assert.equal(L.parseBody('gemini-generate', { candidates: [{ content: { parts: [{ text: 'C' }] } }] }).text, 'C');
    assert.equal(L.parseBody('openai-chat', null).text, '');
  });
};
