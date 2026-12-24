'use strict';
/*
 * 확정된 평가 대상 목록으로 하는 홀드아웃 평가(실제 API는 사용자 승인 후에만).
 *   KIPRIS_API_KEY=... IPV_EVAL_FILE=<목록 파일> [IPV_EVAL_FOLDS=3] [IPV_LIVE_UPSTREAM=http://127.0.0.1:포트] node tests/live/eval.js
 *
 * 목록 형식: 그룹마다 제목 줄(예: "(주)회사 10-1234567 외 3건") 다음에 번호 줄(쉼표·공백 구분). CP949·UTF-8 자동 판별.
 * 그룹의 번호를 k개 묶음으로 나눠(번호순 정렬 후 돌아가며 배정) 한 묶음씩 빼고, 나머지를 제출 목록으로 보고
 * 화면과 같은 흐름(조회 → 대표 권리자 → 후보 수집 → 현재 권리자 확인 → 유사도)을 돌린다. 뺀 번호가
 *  - 미제출 보유 권리로 잡히는지(후보 수집 재현율),
 *  - 추천 순위·등급이 어떤지(등급별 재현율, R-정밀도, AUC: 뺀 대상이 나머지 미제출 권리보다 위에 올 확률)
 * 를 잰다. 대표 권리자는 일치 건수 1위를 자동 선택한다(시험 전용, 화면에서는 사용자가 확정).
 *
 * 선택 환경변수
 *   IPV_EVAL_KINDS=patent,utility   조회 범위 권리 종류
 *   IPV_EVAL_SIM_OPTS='{"claims":true,"cpc":true}'   6단계 추가 자료(화면의 체크 상자와 같음, 기본은 화면 기본값)
 *   IPV_EVAL_WEIGHTS='{"cls":30,...}'  IPV_EVAL_THRESHOLDS='{"high":80,...}'   유사도 설정(기본은 화면 기본값)
 *   IPV_EVAL_EXPAND=0|1             양수 권리의 원출원인 고객번호로도 후보 수집(화면 기본과 같이 등록 100건 이하 자동 선택, 기본 1)
 *   IPV_EVAL_REMAIN=0|1             추천 점수에 잔존 존속기간 반영(기본 1)
 *   IPV_EVAL_TODAY=auto|YYYYMMDD    평가 기준일. auto(기본)는 확정 목록의 질권 등록일로 추정하고, 그 뒤에 등록된 미제출 권리는
 *                                   비대상에서 뺀다(평가 당시 없던 권리, 시점 보정)
 *   IPV_EVAL_DETAIL=1               뺀 번호별 순위·등급 출력      IPV_EVAL_JSON=<파일>  결과 JSON 저장(번호·점수만)
 *   IPV_LIVE_MAX_CALLS=2000         전체 호출 상한(넘으면 다음 그룹 전에 멈춤)
 * 출력: 그룹은 A, B, …로만 표시하고 회사명·권리자 명칭·주소·발명자·Key는 출력하지 않는다. 응답은 저장하지 않는다.
 */
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');
const net = require('net');
const { loadCore } = require('../js/harness.js');

const ROOT = path.resolve(__dirname, '..', '..');
const FILE = process.env.IPV_EVAL_FILE || '';
if (!process.env.KIPRIS_API_KEY) { console.log('KIPRIS_API_KEY가 없어 실행하지 않습니다(요청 보내지 않음).'); process.exit(0); }
if (!FILE || !fs.existsSync(FILE)) { console.log('IPV_EVAL_FILE(평가 대상 목록 파일)이 없어 실행하지 않습니다.'); process.exit(0); }
const FOLDS = Math.max(2, Number(process.env.IPV_EVAL_FOLDS || 3));
const KINDS = (process.env.IPV_EVAL_KINDS || 'patent,utility').split(',');
const json = (v, d) => { try { return v ? JSON.parse(v) : d; } catch (_) { throw new Error('JSON 환경변수 형식 오류: ' + v); } };
const SIM_OPTS = json(process.env.IPV_EVAL_SIM_OPTS, undefined);
const WEIGHTS = json(process.env.IPV_EVAL_WEIGHTS, undefined);
const THRESHOLDS = json(process.env.IPV_EVAL_THRESHOLDS, undefined);
const EXPAND = process.env.IPV_EVAL_EXPAND !== '0';
const REMAIN = process.env.IPV_EVAL_REMAIN !== '0';
const TODAY = process.env.IPV_EVAL_TODAY || 'auto';
const DETAIL = process.env.IPV_EVAL_DETAIL === '1';
const CAP = Number(process.env.IPV_LIVE_MAX_CALLS || 2000);
const UPSTREAM = process.env.IPV_LIVE_UPSTREAM || '';

/** 목록 파일 읽기: UTF-8로 안 되면 CP949(EUC-KR 상위 호환)로 읽는다. */
function readGroups(file) {
  const buf = fs.readFileSync(file);
  let text;
  try { text = new TextDecoder('utf-8', { fatal: true }).decode(buf); } catch (_) { text = new TextDecoder('euc-kr').decode(buf); }
  const groups = [];
  let cur = null;
  text.replace(/^\uFEFF/, '').split(/\r?\n/).map((l) => l.trim()).filter(Boolean).forEach((line) => {
    const nums = line.split(/[,\s]+/).filter((t) => /^\d{2}-\d{4}-\d{7}$|^\d{2}-\d{7}$|^\d{13}$/.test(t));
    const isNumberLine = nums.length && nums.length === line.split(/[,\s]+/).filter(Boolean).length;
    if (!isNumberLine) { cur = { name: line.replace(/\s+\d{2}-\d{7}.*$/, '').trim(), numbers: [] }; groups.push(cur); return; }
    if (!cur) { cur = { name: '', numbers: [] }; groups.push(cur); }
    cur.numbers.push(...nums);
  });
  return groups.filter((g) => g.numbers.length >= 2);
}

const freePort = () => new Promise((res) => { const s = net.createServer(); s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => res(p)); }); });
const normName = (n) => String(n || '').replace(/\s|\(주\)|주식회사|㈜|\(유\)|유한회사/g, '');

/** 한 폴드의 지표. heldOut: 13자리 등록번호 배열 */
function foldMetrics(heldOut, cmp, rec, extra) {
  const U = new Set(cmp.unsubmitted.map((r) => r.regNo));
  const items = rec ? rec.items : [];
  const byReg = new Map(items.map((x) => [x.regNo, x]));
  const H = heldOut.filter((r) => U.has(r));
  const N = items.filter((x) => !heldOut.includes(x.regNo) && !extra.late.has(x.regNo)); // 평가 기준일 뒤 등록분 제외
  const sc = (x) => (x && x.score != null ? x.score : -1);
  let auc = 0, pairs = 0;
  H.forEach((h) => N.forEach((n) => { const a = sc(byReg.get(h)), b = sc(n); auc += a > b ? 1 : a === b ? 0.5 : 0; pairs++; }));
  const top = items.slice(0, heldOut.length).filter((x) => heldOut.includes(x.regNo)).length;
  const g = (code) => H.filter((h) => { const x = byReg.get(h); return x && code.includes(x.grade.code); }).length;
  const fp = (code) => N.filter((x) => code.includes(x.grade.code)).length;
  return {
    held: heldOut.length, covered: H.length, unsubmitted: U.size, negatives: N.length, lateExcluded: extra.late.size,
    hitHigh: g(['HIGH']), hitMid: g(['HIGH', 'MID']), hitRef: g(['HIGH', 'MID', 'REF']), topR: top,
    fpHigh: fp(['HIGH']), fpMid: fp(['HIGH', 'MID']), fpRef: fp(['HIGH', 'MID', 'REF']),
    aucSum: auc, aucPairs: pairs,
    negDetail: N.filter((x) => ['HIGH', 'MID'].includes(x.grade.code)).map((x) => ({ regNo: x.regNo, rank: x.rank, score: x.score, similarity: x.similarity, remainYears: x.remain ? x.remain.years : null, grade: x.grade.code, viaPrior: !!x.viaPrior })),
    detail: heldOut.map((h) => { const x = byReg.get(h); return { regNo: h, inCandidates: U.has(h), rank: x ? x.rank : '', of: items.length, score: x ? x.score : null, grade: x ? x.grade.code : '', why: extra.why[h] || '' }; }),
  };
}

function sum(list, k) { return list.reduce((n, x) => n + (x[k] || 0), 0); }
function pct(a, b) { return b ? Math.round((a / b) * 1000) / 10 : null; }
function summarize(folds) {
  const held = sum(folds, 'held'), cov = sum(folds, 'covered'), neg = sum(folds, 'negatives');
  return {
    뺀대상: held, 후보수집재현율: pct(cov, held),
    '우선검토 재현율': pct(sum(folds, 'hitHigh'), held), '추가검토이상 재현율': pct(sum(folds, 'hitMid'), held), '참고이상 재현율': pct(sum(folds, 'hitRef'), held),
    'R-정밀도': pct(sum(folds, 'topR'), held), AUC: pct(sum(folds, 'aucSum'), sum(folds, 'aucPairs')),
    '나머지 미제출(누적)': neg, '나머지 중 우선검토': sum(folds, 'fpHigh'), '나머지 중 추가검토이상': sum(folds, 'fpMid'), '나머지 중 참고이상': sum(folds, 'fpRef'), '시점보정 제외(누적)': sum(folds, 'lateExcluded'),
  };
}

(async () => {
  const { IPV } = loadCore();
  const E = IPV.engine, S = IPV.sim;
  const groups = readGroups(FILE);
  if (!groups.length) { console.log('목록에서 그룹을 찾지 못했습니다.'); return; }
  const port = await freePort();
  const base = `http://127.0.0.1:${port}`;
  const relay = spawn(process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3'), ['-m', 'relay', '--dev', '--no-browser', '--port', String(port), ...(UPSTREAM ? ['--upstream', UPSTREAM] : [])], { cwd: ROOT, env: process.env });
  let out = '';
  relay.stdout.on('data', (d) => { out += d; }); relay.stderr.on('data', (d) => { out += d; });
  const stop = () => { try { relay.kill(); } catch (_) { /* 이미 종료 */ } };
  const t0 = Date.now();
  const result = { 대상: UPSTREAM ? `업스트림 ${UPSTREAM}` : '실제 KIPRIS Plus', 폴드: FOLDS, 권리종류: KINDS.join(','), 유사도옵션: SIM_OPTS || '화면 기본값', 그룹: [] };
  let calls = 0;
  try {
    for (let i = 0; i < 100 && !/종료 방법/.test(out); i++) await new Promise((r) => setTimeout(r, 100));
    const html = await (await fetch(base + '/')).text();
    const token = (html.match(/const TOKEN = '([^']+)'/) || [])[1];
    if (!token) throw new Error('토큰을 읽지 못했습니다.');
    const fetchImpl = (p, init) => fetch(base + p, Object.assign({}, init, { headers: Object.assign({ Origin: base }, (init && init.headers) || {}) }));
    const transport = new IPV.transport.RelayTransport(token, fetchImpl);
    const allFolds = [];
    for (let gi = 0; gi < groups.length; gi++) {
      const grp = groups[gi];
      const label = String.fromCharCode(65 + gi);
      if (calls > CAP) { result.중단 = `그룹 ${label} 전(누적 호출 ${calls} > 상한 ${CAP})`; break; }
      const s = new E.Session(transport, {}); // 같은 그룹의 폴드끼리는 같은 요청을 다시 보내지 않는다
      const all = IPV.input.prepare(IPV.input.splitText(grp.numbers.join('\n')), {});
      const targets = all.entries.map((e) => e.number).sort();
      const folds = Array.from({ length: Math.min(FOLDS, targets.length) }, () => []);
      targets.forEach((t, i) => folds[i % folds.length].push(t));
      const gFolds = [];
      // 평가 기준일(시점 보정): 확정 목록의 질권 등록일(유효 질권 중 가장 늦은 날, 없으면 말소 포함). 이날 뒤에 등록된 미제출 권리는
      // 평가 당시 존재하지 않았으므로 비대상에서 뺀다. 추천의 잔존기간 계산도 이날 기준(IPV_EVAL_TODAY로 바꿀 수 있음).
      let evalDate = '';
      if (TODAY === 'auto') {
        const regs = await E.lookupAll(s, all.entries);
        const ps = regs.filter((l) => l && l.ok && l.reg && l.reg.found).flatMap((l) => l.reg.pledges);
        const pick = (arr) => arr.map((p) => p.date).filter((d) => /^\d{8}$/.test(d)).sort().pop() || '';
        evalDate = pick(ps.filter((p) => p.active)) || pick(ps);
      } else if (/^\d{8}$/.test(TODAY)) evalDate = TODAY;
      const gInfo = { 그룹: label, 대상: targets.length, 평가기준일: evalDate || '오늘(보정 없음)', 폴드: [] };
      for (const heldOut of folds) {
        const submitted = targets.filter((t) => !heldOut.includes(t));
        const prep = IPV.input.prepare(IPV.input.splitText(submitted.join('\n')), {});
        const lookups = await E.lookupAll(s, prep.entries);
        const holders = E.aggregateHolders(lookups);
        const why = {};
        if (!holders.length) { gInfo.폴드.push({ 오류: '대표 권리자 없음' }); continue; }
        const rep = holders[0];
        const custs = [rep.number]; // 보유 판단 기준(대표 권리자)
        const searchCusts = custs.slice(); // 후보 검색에 쓸 번호(대표 권리자 + 선택한 원출원인)
        let expandInfo = null;
        if (EXPAND && typeof E.priorApplicantCustomers === 'function') {
          // 화면과 같이: 제출 양수 권리의 원출원인 고객번호 중 등록 건수가 자동 선택 기준 이하인 것만 더한다
          const pri = await E.priorApplicantCustomers(s, lookups, custs);
          const first = await E.searchCandidates(s, pri.map((p) => p.number), KINDS, { firstPageOnly: true });
          const ok = pri.filter((p) => { const tot = KINDS.reduce((n, k) => n + ((first.byKey[p.number + ':' + k] || {}).total || 0), 0); p.total = tot; return tot <= E.EXPAND_AUTO_MAX; });
          ok.forEach((p) => searchCusts.push(p.number));
          expandInfo = { 원출원인: pri.length, 자동선택: ok.length, 등록건수: pri.map((p) => p.total) };
        }
        const search = await E.searchCandidates(s, searchCusts, KINDS);
        const verified = await E.verifyCandidates(s, search.items);
        const cmp = E.compare({ prep, lookups, custs, repNames: rep.names, verified, candidates: search.items, search, kinds: KINDS, expectedName: grp.name });
        // 뺀 번호가 후보에 없을 때 원인: 대표 권리자 소유인데 검색에 안 잡힘(출원인 기준 검색 한계) / 소유 아님
        const searched = new Set(search.items.map((x) => x.registrationNumber));
        for (const h of heldOut) {
          if (cmp.unsubmitted.some((r) => r.regNo === h)) continue;
          const g = await E.fetchReg(s, h);
          const heldByRep = g.ok && E.isHeldBy(g.reg, new Set(custs));
          why[h] = !heldByRep ? '대표 권리자 소유 아님' : searched.has(h) ? '후보에는 있으나 미제출로 분류되지 않음' : '대표 권리자 소유이나 고객번호 검색에 안 잡힘(출원인 기준)' + (g.reg.transfers.length ? '·양수 권리' : '');
        }
        let rec = null;
        if (cmp.unsubmitted.length) {
          const plan = S.plan(cmp, SIM_OPTS || {});
          const docs = await S.collect(s, plan);
          rec = await S.recommend(docs.submitted, docs.candidates, { weights: WEIGHTS, thresholds: THRESHOLDS, remain: REMAIN, today: evalDate || undefined });
        }
        const late = new Set(evalDate ? cmp.unsubmitted.filter((r) => r.registrationDate && r.registrationDate > evalDate).map((r) => r.regNo) : []);
        const m = foldMetrics(heldOut, cmp, rec, { why, late });
        m.repMatchesName = rep.names.some((n) => normName(n) === normName(grp.name) || normName(n).includes(normName(grp.name)));
        m.warnings = (cmp.summary.warnings || []).length;
        gFolds.push(m); allFolds.push(m);
        gInfo.폴드.push(Object.assign({ 제출: submitted.length, 뺀: heldOut.length, 후보: search.items.length, 미제출: cmp.unsubmitted.length, 제출정상: cmp.summary.okSubmitted, 대표권리자명일치: m.repMatchesName, 경고: m.warnings, 시점보정제외: late.size }, expandInfo ? { 확장: expandInfo } : {}));
        if (DETAIL) m.negDetail.forEach((d) => console.log(`  ${label} [비대상] ${IPV.num.display('registration', d.regNo)} 순위:${d.rank} 점수:${d.score} 유사도:${d.similarity} 잔존:${d.remainYears}년 등급:${d.grade}${d.viaPrior ? ' 원출원인경로' : ''}`));
        if (DETAIL) m.detail.forEach((d) => console.log(`  ${label} ${IPV.num.display('registration', d.regNo)} 후보:${d.inCandidates ? 'O' : 'X'} 순위:${d.rank || '-'}/${d.of} 점수:${d.score == null ? '-' : d.score} 등급:${d.grade || '-'} ${d.why}`));
      }
      calls += s.calls;
      gInfo.요약 = summarize(gFolds);
      gInfo.호출 = s.calls;
      result.그룹.push(gInfo);
    }
    result.전체 = summarize(allFolds);
    result.호출합계 = calls;
    result.소요초 = Math.round((Date.now() - t0) / 100) / 10;
    if (process.env.IPV_EVAL_JSON) fs.writeFileSync(process.env.IPV_EVAL_JSON, JSON.stringify({ result, folds: allFolds }, null, 1));
    console.log(JSON.stringify(result, null, 1));
    if (out.includes(process.env.KIPRIS_API_KEY)) { console.error('경고: 중계기 콘솔 출력에 Key가 포함됨'); process.exitCode = 1; }
  } catch (e) {
    console.error('실행 실패:', e && e.stack);
    process.exitCode = 1;
  } finally { stop(); }
})();
