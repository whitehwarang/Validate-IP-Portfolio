'use strict';
/*
 * 실제 KIPRIS Plus 전체 흐름 실행기(사용자 승인 후에만 실행).
 *   (시험) IPV_LIVE_UPSTREAM=http://127.0.0.1:8799 KIPRIS_API_KEY=synthetic_x ... 로 가짜 서버에 먼저 돌려 볼 수 있다.
 *   KIPRIS_API_KEY=... IPV_LIVE_NUMBERS="번호,번호,..." [IPV_LIVE_MAX_CALLS=300] [IPV_LIVE_KINDS=patent] [IPV_LIVE_SIM=1 [IPV_LIVE_CLAIMS=1] [IPV_LIVE_CPC=1]] node tests/live/flow.js
 *
 * index.html의 핵심 로직(ipv-core)을 그대로 쓰고, 전송은 실제 중계기(python -m relay)를 거친다.
 * - 단계마다 예상 호출 수를 계산해 상한(IPV_LIVE_MAX_CALLS, 기본 300)을 넘으면 그 단계 전에 멈춘다.
 * - 대표 권리자는 일치 건수 1위를 자동 선택한다(테스트 전용. 실제 화면은 사용자가 확정). 동률이면 멈춘다.
 * - 출력은 건수·분류·호출 수만. 권리자 명칭·주소·Key는 출력하지 않고 응답도 저장하지 않는다.
 */
const { spawn } = require('child_process');
const path = require('path');
const net = require('net');
const { loadCore } = require('../js/harness.js');

const ROOT = path.resolve(__dirname, '..', '..');
if (!process.env.KIPRIS_API_KEY) { console.log('KIPRIS_API_KEY가 없어 실행하지 않습니다(요청 보내지 않음).'); process.exit(0); }
const NUMBERS = (process.env.IPV_LIVE_NUMBERS || '').split(/[,\s]+/).filter(Boolean);
if (!NUMBERS.length) { console.log('IPV_LIVE_NUMBERS(쉼표로 구분한 출원·등록번호)가 없어 실행하지 않습니다.'); process.exit(0); }
const CAP = Number(process.env.IPV_LIVE_MAX_CALLS || 300);
const KINDS = (process.env.IPV_LIVE_KINDS || 'patent').split(',');
const SIM = process.env.IPV_LIVE_SIM === '1';
const SIM_OPTS = { claims: process.env.IPV_LIVE_CLAIMS === '1', cpc: process.env.IPV_LIVE_CPC === '1' };
// 시험용: 가짜 KIPRIS 서버 주소(예: http://127.0.0.1:8799). 지정하면 실제 서버로 요청하지 않는다.
const UPSTREAM = process.env.IPV_LIVE_UPSTREAM || '';

const freePort = () => new Promise((res) => { const s = net.createServer(); s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => res(p)); }); });

(async () => {
  const { IPV } = loadCore();
  const E = IPV.engine;
  const port = await freePort();
  const base = `http://127.0.0.1:${port}`;
  const relay = spawn(process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3'), ['-m', 'relay', '--dev', '--no-browser', '--port', String(port), ...(UPSTREAM ? ['--upstream', UPSTREAM] : [])], { cwd: ROOT, env: process.env });
  let out = '';
  relay.stdout.on('data', (d) => { out += d; }); relay.stderr.on('data', (d) => { out += d; });
  const stop = () => { try { relay.kill(); } catch (_) { /* 이미 종료 */ } };
  try {
    for (let i = 0; i < 100 && !/종료 방법/.test(out); i++) await new Promise((r) => setTimeout(r, 100));
    const html = await (await fetch(base + '/')).text();
    const token = (html.match(/const TOKEN = '([^']+)'/) || [])[1];
    if (!token) throw new Error('토큰을 읽지 못했습니다.');
    const fetchImpl = (p, init) => fetch(base + p, Object.assign({}, init, { headers: Object.assign({ Origin: base }, (init && init.headers) || {}) }));
    const transport = new IPV.transport.RelayTransport(token, fetchImpl);
    const s = new E.Session(transport, {});
    const t0 = Date.now();
    const report = { 대상: UPSTREAM ? '가짜 KIPRIS 서버(시험)' : '실제 KIPRIS Plus', 상한: CAP, 권리종류: KINDS.join(',') };
    const guard = (need, stage) => { if (s.calls + need > CAP) { report.중단 = `${stage} 전(누적 ${s.calls} + 예상 ${need} > 상한 ${CAP})`; return false; } return true; };

    const prep = IPV.input.prepare(IPV.input.splitText(NUMBERS.join('\n')), {});
    report.입력 = prep.counts;
    const lookupNeed = prep.entries.reduce((n, e) => n + (e.numType === 'application' ? 2 : 1) + (e.numType !== 'application' && (e.kind === 'trademark' || e.kind === 'design') ? 1 : 0), 0);
    if (guard(lookupNeed, '제출 권리 조회')) {
      const lookups = await E.lookupAll(s, prep.entries);
      const holders = E.aggregateHolders(lookups);
      report.제출조회 = { 호출: s.calls, 실패: lookups.filter((l) => !l || !l.ok).length, 권리자수: holders.length, 동률: !!holders.tie, 일치율1위: holders[0] ? holders[0].matchRate : null };
      if (holders.length && !holders.tie) {
        const custs = [holders[0].number];
        const first = await E.searchCandidates(s, custs, KINDS, { firstPageOnly: true });
        const est = E.estimate(s, first);
        report.후보추정 = { 후보: est.candidates, 남은검색: est.searchCalls, 확인: est.verifyCalls, 검색실패: first.errors.length };
        if (guard(est.total, '후보 수집·현재 권리자 확인')) {
          const all = await E.searchCandidates(s, custs, KINDS);
          const verified = await E.verifyCandidates(s, all.items);
          const cmp = E.compare({ prep, lookups, custs, repNames: holders[0].names, verified, candidates: all.items, search: all, kinds: KINDS });
          const sm = cmp.summary;
          report.검증 = { 분류: Object.fromEntries(Object.entries(sm.counts).filter(([, v]) => v)), 보조표시: sm.flagCounts, 정상제출: sm.okSubmitted, 전체유효보유: sm.heldTotal,
            양도로제외: cmp.transferredOut.length, 유효하지않음: cmp.notValid.length, 확인실패: cmp.verifyFailed.length, 완료: sm.complete, 제출비율: sm.coverage, 미완료사유: sm.incompleteReasons };
          if (SIM && cmp.unsubmitted.length) {
            const plan = IPV.sim.plan(cmp, SIM_OPTS);
            const need = IPV.sim.pendingCalls(s, plan);
            if (guard(need, '유사도 자료 수집')) {
              const docs = await IPV.sim.collect(s, plan);
              const rec = await IPV.sim.recommend(docs.submitted, docs.candidates, {});
              const g = {}; rec.items.forEach((x) => { g[x.grade.label] = (g[x.grade.label] || 0) + 1; });
              const all2 = docs.submitted.concat(docs.candidates);
              const pat = all2.filter((d) => d.kind === 'patent' || d.kind === 'utility'), tm = all2.filter((d) => d.kind === 'trademark');
              const has = (arr, f) => `${arr.filter(f).length}/${arr.length}`;
              report.유사도 = { 대상: rec.items.length, 등급별: g, 자료실패: docs.failures, 최고점: rec.items[0] ? rec.items[0].score : null, 옵션: SIM_OPTS,
                // 응답 해석 확인: 항목별로 자료를 얻은 권리 수(제출+미제출)
                자료확보: { IPC: has(pat, (d) => d.ipc.length), 요약: has(pat, (d) => d.abstract), 청구항: has(pat, (d) => d.claims.length), CPC: has(pat, (d) => d.cpc.length),
                  상표유사군: has(tm, (d) => d.simCodes.length), 상표상품류: has(tm, (d) => d.tmClass.length) } };
            }
          }
        }
      } else if (holders.tie) report.중단 = '대표 권리자 후보 동률(화면에서는 사용자가 선택)';
    }
    report.누적호출 = s.calls; report.캐시재사용 = s.cacheHits; report.소요초 = Math.round((Date.now() - t0) / 100) / 10;
    console.log(JSON.stringify(report, null, 2));
    const key = process.env.KIPRIS_API_KEY;
    if (out.includes(key)) { console.error('경고: 중계기 콘솔 출력에 Key가 포함됨'); process.exitCode = 1; }
  } catch (e) {
    console.error('실행 실패:', e && e.message);
    process.exitCode = 1;
  } finally { stop(); }
})();
