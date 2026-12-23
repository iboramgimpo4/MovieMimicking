/* Movie Mimicking — 정적 영화 쉐도잉 앱
 * data/scenes.json 하나로 모든 작품·장면을 그린다.
 * 문장 하나당 mp3 1개 + <audio>.playbackRate(0.7 / 0.85 / 1.0)로 3단계 자동 따라 말하기.
 */
(() => {
  'use strict';

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const RATE_LABEL = { 0.7: '0.70×', 0.85: '0.85×', 1: '1.00×' };
  const labelOf = (r) => RATE_LABEL[r] || (Math.round(r * 100) / 100) + '×';

  const S = {
    data: null,
    scene: null,
    mode: 'auto',        // 'auto' | '0.7' | '0.85' | '1.0'
    restOn: true,
    koOn: true,
    partId: null,
    playing: false,
    paused: false,
    activeLineId: null,
    activeExprId: null,
    queue: [],
    queueIndex: 0,
  };

  const IDX = { lines: new Map(), parts: new Map(), exprs: new Map() };

  /* ───────── Audio engine state ───────── */
  const audio = new Audio();
  audio.preload = 'auto';
  audio.preservesPitch = true;

  let run = 0;            // 실행 토큰. 값이 바뀌면 이전 재생 루프는 스스로 멈춘다.
  let paused = false;
  let inAudio = false;
  let resumeWaiters = [];
  let rafId = 0;
  const cur = { pct: 0, phase: 'idle', stage: 0, lineId: null };

  window.__mmEvents = [];
  function logEvent(e) {
    e.t = Math.round(performance.now());
    window.__mmEvents.push(e);
    if (window.__mmEvents.length > 400) window.__mmEvents.shift();
  }

  function esc(s) {
    return String(s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }

  function fmtSec(sec) {
    const n = Math.round(sec);
    if (n < 60) return `${n}초`;
    return `${Math.floor(n / 60)}분 ${n % 60}초`;
  }

  /* ───────── Rendering ───────── */
  function renderScene(scene) {
    S.scene = scene;
    S.queue = [];
    S.queueIndex = 0;
    S.activeLineId = null;
    S.activeExprId = null;
    IDX.lines.clear();
    IDX.parts.clear();
    IDX.exprs.clear();

    const allLineCount = scene.parts.reduce((n, p) => n + p.lines.length, 0);
    const totalSec = scene.parts.reduce((n, p) => n + p.lines.reduce((m, l) => m + (l.duration || 0), 0), 0);

    document.title = `Movie Mimicking · ${scene.movieKo} ${scene.title}`;
    $('#sceneEyebrow').textContent = `${scene.movie} (${scene.movieKo}) · ${scene.year}`;
    $('#sceneTitle').textContent = `${scene.movieKo} — ${scene.title}`;
    $('#sceneTagline').textContent = scene.tagline || '';
    $('#sceneDesc').textContent = scene.description || '';
    $('#sceneChips').innerHTML = [
      `${scene.year}`,
      scene.clipLabel || scene.youtube.duration,
      `${scene.parts.length}파트 · ${allLineCount}문장`,
      `핵심 표현 ${scene.expressions.length}개`,
    ].map((t) => `<span class="chip">${esc(t)}</span>`).join('');

    const words = Math.round(totalSec / 60);
    $('#footStat').textContent = `${scene.movieKo} · ${scene.parts.length}파트 ${allLineCount}문장 · 핵심 표현 ${scene.expressions.length}개 · 음원 ${allLineCount + scene.expressions.length}개 (약 ${fmtSec(totalSec)} · 3단계 기준 약 ${words + 1}분)`;

    // YouTube
    const yt = scene.youtube;
    const frame = $('#ytFrame');
    frame.src = yt.embed;
    frame.title = `${scene.movieKo} ${scene.title} — ${yt.title || 'YouTube'}`;
    $('#videoDur').textContent = `${scene.clipLabel || ''} · ${yt.duration}`.replace(/^ · /, '');
    $('#videoTitle').textContent = `🎥 영상으로 먼저 보기 — ${scene.movie} ${scene.title}`;
    $('#ytLink').href = yt.url;

    renderParts(scene);
    renderExpressions(scene);

    // 첫 파트를 연다
    switchPart(scene.parts[0].id, true);
  }

  function lineHTML(line, partId) {
    const ch = S.scene.characters[line.speaker] || { name: line.speaker, ko: '', emoji: '🎭', color: '#ffd166' };
    return `
      <article class="line" id="line-${esc(line.id)}" data-line="${esc(line.id)}" data-part="${esc(partId)}" data-speaker="${esc(line.speaker)}" style="--ch:${esc(ch.color)}">
        <div class="line-top">
          <span class="badge"><span aria-hidden="true">${esc(ch.emoji)}</span><span class="badge-name">${esc(ch.name)}</span><span class="badge-ko">${esc(ch.ko)}</span></span>
          <span class="hint">🎭 ${esc(line.hint || '')}</span>
          <button type="button" class="ko-eye" aria-pressed="true" title="이 문장 해석 가리기" aria-label="이 문장 해석 보기 또는 가리기">👁</button>
        </div>
        <button type="button" class="line-en" aria-label="${esc(ch.name)} 문장 재생: ${esc(line.en)}">
          <span class="en-text">${esc(line.en)}</span>
          <span class="eq" aria-hidden="true"><i></i><i></i><i></i></span>
        </button>
        <p class="line-ko">${esc(line.ko)}</p>
        <div class="line-ctrl">
          <div class="chips" aria-hidden="true">
            <span class="chip-rate" data-rate="0.7">0.70×</span>
            <span class="chip-rate" data-rate="0.85">0.85×</span>
            <span class="chip-rate" data-rate="1.0">1.00×</span>
          </div>
          <div class="line-state">
            <span class="state-text">눌러서 듣고 따라 말해요</span>
            <span class="state-pct"></span>
          </div>
          <div class="track"><i></i></div>
        </div>
      </article>`;
  }

  function renderParts(scene) {
    const tabs = [];
    const panels = [];
    scene.parts.forEach((part, pi) => {
      const n = part.lines.length;
      const sec = part.lines.reduce((m, l) => m + (l.duration || 0), 0);
      tabs.push(
        `<button type="button" class="part-tab" role="tab" id="tab-${esc(part.id)}" data-part="${esc(part.id)}" aria-controls="panel-${esc(part.id)}" aria-selected="false">${esc(part.title)}<small>${n}문장</small></button>`
      );
      const lines = part.lines.map((ln) => {
        IDX.lines.set(ln.id, { line: ln, partId: part.id, partIndex: pi });
        return lineHTML(ln, part.id);
      }).join('');
      panels.push(`
        <section class="part-panel" id="panel-${esc(part.id)}" data-part="${esc(part.id)}" role="tabpanel" aria-labelledby="tab-${esc(part.id)}" hidden>
          <div class="part-head">
            <div>
              <h3>${esc(part.title)}</h3>
              <p>${esc(part.subtitle || '')} · ${n}문장 · 약 ${fmtSec(sec)}</p>
            </div>
            <button type="button" class="btn small primary part-play" data-part="${esc(part.id)}">▶ 이 파트 연속 연습</button>
          </div>
          <div class="lines">${lines}</div>
        </section>`);
      IDX.parts.set(part.id, { part, index: pi });
    });
    $('#partTabs').innerHTML = tabs.join('');
    $('#partPanels').innerHTML = panels.join('');
    // 요소 참조를 다시 잡는다
    for (const [id, ent] of IDX.lines) {
      ent.el = document.getElementById(`line-${id}`);
    }
  }

  function renderExpressions(scene) {
    const html = scene.expressions.map((ex) => {
      IDX.exprs.set(ex.id, { expr: ex });
      return `
      <article class="expr" id="expr-${esc(ex.id)}" data-expr="${esc(ex.id)}" data-line="${esc(ex.lineId)}">
        <div>
          <h3 class="expr-phrase">${esc(ex.phrase)}</h3>
          <span class="expr-ko">${esc(ex.ko)}</span>
        </div>
        <p class="expr-note">${esc(ex.note)}</p>
        <div class="expr-btns">
          <button type="button" class="btn tiny primary expr-play" data-expr="${esc(ex.id)}" data-rate="1">🔊 표현 듣기</button>
          <button type="button" class="btn tiny expr-play" data-expr="${esc(ex.id)}" data-rate="0.7">🐢 0.7× 천천히</button>
          <button type="button" class="btn tiny expr-example" data-line="${esc(ex.lineId)}">📖 예문 듣기</button>
        </div>
        <div class="expr-state">
          <span class="state-text">버튼을 눌러 들어 보세요</span>
          <span class="state-pct"></span>
        </div>
        <div class="track"><i></i></div>
      </article>`;
    }).join('');
    $('#exprGrid').innerHTML = html;
    for (const [id, ent] of IDX.exprs) {
      ent.el = document.getElementById(`expr-${id}`);
    }
  }

  /* ───────── Small UI helpers ───────── */
  function switchPart(pid, silent) {
    if (!IDX.parts.has(pid)) return;
    S.partId = pid;
    $$('.part-tab').forEach((t) => {
      const on = t.dataset.part === pid;
      t.classList.toggle('on', on);
      t.setAttribute('aria-selected', on ? 'true' : 'false');
      t.tabIndex = on ? 0 : -1;
    });
    $$('.part-panel').forEach((p) => { p.hidden = p.dataset.part !== pid; });
    if (!silent) logEvent({ type: 'part', partId: pid });
  }

  function setLineStatus(el, text, pctText) {
    const st = $('.state-text', el);
    if (st) st.textContent = text;
    if (pctText !== undefined) {
      const sp = $('.state-pct', el);
      if (sp) sp.textContent = pctText;
    }
  }

  function setLineProgress(el, pct, phase) {
    const bar = $('.track i', el);
    if (bar) bar.style.width = pct + '%';
    const sp = $('.state-pct', el);
    if (sp) sp.textContent = pct + '%';
    if (phase) el.dataset.phase = phase;
    el.classList.toggle('resting', phase === 'rest');
  }

  function chipForRate(el, rate) {
    return $$('.chip-rate', el).find((c) => Math.abs(parseFloat(c.dataset.rate) - rate) < 0.001) || null;
  }

  function resetLineUI(el) {
    el.classList.remove('playing', 'resting', 'done');
    el.removeAttribute('data-phase');
    $$('.chip-rate', el).forEach((c) => c.classList.remove('on', 'done'));
    setLineStatus(el, '눌러서 듣고 따라 말해요', '');
    const bar = $('.track i', el);
    if (bar) bar.style.width = '0%';
  }

  function resetExprUI(el) {
    el.classList.remove('playing', 'done');
    setLineStatus(el, '버튼을 눌러 들어 보세요', '');
    const bar = $('.track i', el);
    if (bar) bar.style.width = '0%';
  }

  function refreshEyes() {
    if (!S.scene) return;
    $$('.line').forEach((el) => {
      const btn = $('.ko-eye', el);
      if (!btn) return;
      const hidden = !S.koOn || el.classList.contains('ko-hidden');
      btn.textContent = hidden ? '🙈' : '👁';
      btn.setAttribute('aria-pressed', hidden ? 'false' : 'true');
      btn.title = hidden ? '이 문장 해석 보이기' : '이 문장 해석 가리기';
    });
  }

  function showPlaybackChrome() {
    $('#pauseBtn').hidden = false;
    $('#stopBtn').hidden = false;
    $('#pauseBtn').textContent = '⏸ 일시정지';
    $('#nowBar').hidden = false;
  }

  function hidePlaybackChrome() {
    $('#pauseBtn').hidden = true;
    $('#stopBtn').hidden = true;
    $('#pauseBtn').textContent = '⏸ 일시정지';
    $('#nowBar').hidden = true;
  }

  function setNow(line, status, pct, extra) {
    const bar = $('#nowBar');
    if (bar.hidden) bar.hidden = false;
    const ch = (S.scene && S.scene.characters[line.speaker]) || { name: line.speaker || '' };
    const qn = S.queue.length;
    let overall = pct;
    if (qn > 1) {
      overall = Math.round(((S.queueIndex + pct / 100) / qn) * 100);
      $('#nowLabel').textContent = `문장 ${S.queueIndex + 1}/${qn} · ${ch.name}: ${line.en}`;
    } else {
      $('#nowLabel').textContent = `${ch.name}: ${line.en}`;
    }
    $('#nowStatus').textContent = status + (extra ? ' ' + extra : '');
    $('#nowPct').textContent = overall + '%';
    $('#nowFill').style.width = overall + '%';
  }

  function ensureLineVisible(lineId) {
    const ent = IDX.lines.get(lineId);
    if (!ent) return;
    if (S.partId !== ent.partId) switchPart(ent.partId);
    requestAnimationFrame(() => {
      ent.el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
  }

  /* ───────── Steps & timing ───────── */
  function restSeconds(line) {
    const d = line.duration || Math.max(1.5, Math.min(3.2, (line.en || '').length * 0.055));
    return Math.round(Math.max(1.2, Math.min(3.2, d * 0.55 + 0.35)) * 10) / 10;
  }

  function buildSteps(line) {
    const rates = S.mode === 'auto' ? [0.7, 0.85, 1.0] : [parseFloat(S.mode)];
    const steps = [];
    rates.forEach((r, i) => {
      steps.push({ type: 'play', rate: r, stage: i + 1, stages: rates.length });
      if (i < rates.length - 1 && S.restOn) {
        steps.push({ type: 'rest', sec: restSeconds(line), stage: i + 1, stages: rates.length });
      }
    });
    return steps;
  }

  function waitIfPaused() {
    if (!paused) return Promise.resolve();
    return new Promise((resolve) => resumeWaiters.push(resolve));
  }

  function playToEnd(token, stepIndex, totalSteps, fallbackDur, onProgress) {
    return new Promise((resolve) => {
      let done = false;
      const onEnded = () => finish('done');
      const onErr = () => finish('error');
      const finish = (how) => {
        if (done) return;
        done = true;
        cancelAnimationFrame(rafId);
        audio.removeEventListener('ended', onEnded);
        audio.removeEventListener('error', onErr);
        resolve(how);
      };
      const tick = () => {
        if (done) return;
        if (token !== run) return finish('cancelled');
        const dur = (isFinite(audio.duration) && audio.duration > 0) ? audio.duration : (fallbackDur || 1);
        const frac = Math.max(0, Math.min(1, audio.currentTime / dur));
        const pct = Math.min(100, Math.round(((stepIndex + frac) / totalSteps) * 100));
        cur.pct = pct;
        onProgress(pct, frac);
        rafId = requestAnimationFrame(tick);
      };
      audio.addEventListener('ended', onEnded);
      audio.addEventListener('error', onErr);
      rafId = requestAnimationFrame(tick);
    });
  }

  function restCountdown(token, st, stepIndex, totalSteps, onProgress) {
    return new Promise((resolve) => {
      let remaining = st.sec * 1000;
      let last = performance.now();
      let done = false;
      const finish = (how) => {
        if (done) return;
        done = true;
        cancelAnimationFrame(rafId);
        resolve(how);
      };
      const tick = (now) => {
        if (done) return;
        if (token !== run) return finish('cancelled');
        const dt = Math.max(0, Math.min(120, now - last));
        last = now;
        if (!paused) remaining = Math.max(0, remaining - dt);
        const frac = remaining / (st.sec * 1000);
        const pct = Math.min(100, Math.round(((stepIndex + (1 - frac)) / totalSteps) * 100));
        cur.pct = pct;
        onProgress(pct, remaining / 1000);
        if (remaining <= 0) return finish('done');
        rafId = requestAnimationFrame(tick);
      };
      rafId = requestAnimationFrame(tick);
    });
  }

  function gapWait(token, sec, onTick) {
    return new Promise((resolve) => {
      let remaining = sec * 1000;
      let last = performance.now();
      let done = false;
      const finish = (how) => {
        if (done) return;
        done = true;
        cancelAnimationFrame(rafId);
        resolve(how);
      };
      const tick = (now) => {
        if (done) return;
        if (token !== run) return finish('cancelled');
        const dt = Math.max(0, Math.min(120, now - last));
        last = now;
        if (!paused) remaining = Math.max(0, remaining - dt);
        const pct = Math.round((1 - remaining / (sec * 1000)) * 100);
        if (onTick) onTick(pct);
        if (remaining <= 0) return finish('done');
        rafId = requestAnimationFrame(tick);
      };
      rafId = requestAnimationFrame(tick);
    });
  }

  /* ───────── Cancel / stop ───────── */
  function cancelRun() {
    run++;
    paused = false;
    S.paused = false;
    inAudio = false;
    const ws = resumeWaiters;
    resumeWaiters = [];
    ws.forEach((w) => w());
    cancelAnimationFrame(rafId);
    try { audio.pause(); } catch (e) { /* ignore */ }
    S.playing = false;
    S.activeLineId = null;
    S.activeExprId = null;
    cur.phase = 'idle';
    cur.pct = 0;
    cur.stage = 0;
    cur.lineId = null;
    if (S.scene) {
      $$('.line').forEach(resetLineUI);
      $$('.expr').forEach(resetExprUI);
    }
    hidePlaybackChrome();
  }

  function stopAll() {
    cancelRun();
    logEvent({ type: 'stop' });
  }

  function togglePause() {
    if (!S.playing) return;
    paused = !paused;
    S.paused = paused;
    if (paused) {
      if (inAudio) { try { audio.pause(); } catch (e) { /* ignore */ } }
      $('#pauseBtn').textContent = '▶ 계속하기';
    } else {
      if (inAudio && audio.src && !audio.ended) audio.play().catch(() => {});
      $('#pauseBtn').textContent = '⏸ 일시정지';
      const ws = resumeWaiters;
      resumeWaiters = [];
      ws.forEach((w) => w());
    }
    logEvent({
      type: paused ? 'pause' : 'resume',
      lineId: S.activeLineId,
      currentTime: audio.currentTime,
      rate: audio.playbackRate,
    });
  }

  /* ───────── Line playback (3-step auto / single speed) ───────── */
  async function playLine(entry, token, qi) {
    const { line, el } = entry;
    S.activeLineId = line.id;
    cur.lineId = line.id;
    cur.phase = 'audio';
    cur.stage = 0;
    cur.pct = 0;
    el.classList.add('playing');
    el.classList.remove('done', 'resting');
    el.dataset.phase = 'audio';
    $$('.chip-rate', el).forEach((c) => c.classList.remove('on', 'done'));
    setLineStatus(el, '준비 중…', '');
    const steps = buildSteps(line);

    for (let i = 0; i < steps.length; i++) {
      if (token !== run) return 'cancelled';
      await waitIfPaused();
      if (token !== run) return 'cancelled';
      const st = steps[i];

      if (st.type === 'play') {
        cur.phase = 'audio';
        cur.stage = st.stage;
        el.dataset.phase = 'audio';
        el.classList.remove('resting');
        $$('.chip-rate', el).forEach((c) => c.classList.remove('on'));
        const chip = chipForRate(el, st.rate);
        if (chip) chip.classList.add('on');
        const basePct = Math.round((i / steps.length) * 100);
        setLineProgress(el, basePct, 'audio');
        setLineStatus(el, `${labelOf(st.rate)} 듣는 중`, st.stages > 1 ? `${st.stage}/${st.stages}단계` : '');
        setNow(line, `${labelOf(st.rate)} 듣는 중`, basePct, st.stages > 1 ? `${st.stage}/${st.stages}단계` : '');
        logEvent({ type: 'audio', lineId: line.id, rate: st.rate, stage: st.stage, stages: st.stages });

        audio.preservesPitch = true;
        if ('mozPreservesPitch' in audio) audio.mozPreservesPitch = true;
        if ('webkitPreservesPitch' in audio) audio.webkitPreservesPitch = true;
        audio.src = line.audio;
        audio.playbackRate = st.rate;
        audio.defaultPlaybackRate = st.rate;
        inAudio = true;
        try {
          await audio.play();
        } catch (err) {
          inAudio = false;
          logEvent({ type: 'play-error', msg: String(err) });
          return 'error';
        }
        if (token !== run) { inAudio = false; return 'cancelled'; }
        const res = await playToEnd(token, i, steps.length, line.duration, (pct) => {
          setLineProgress(el, pct, 'audio');
          setNow(line, `${labelOf(st.rate)} 듣는 중`, pct);
        });
        inAudio = false;
        if (res === 'cancelled') return 'cancelled';
        if (res === 'error') return 'error';
        if (chip) {
          chip.classList.remove('on');
          chip.classList.add('done');
        }
      } else if (st.type === 'rest') {
        cur.phase = 'rest';
        cur.stage = st.stage;
        el.dataset.phase = 'rest';
        el.classList.add('resting');
        logEvent({ type: 'rest', lineId: line.id, sec: st.sec, stage: st.stage });
        setLineStatus(el, '🗣️ 따라 말하세요!', `${st.sec.toFixed(1)}초`);
        setNow(line, '🗣️ 따라 말하세요!', Math.round((i / steps.length) * 100), `${st.sec.toFixed(1)}초`);
        const res = await restCountdown(token, st, i, steps.length, (pct, remain) => {
          setLineProgress(el, pct, 'rest');
          setLineStatus(el, '🗣️ 따라 말하세요!', `${remain.toFixed(1)}초`);
          setNow(line, '🗣️ 따라 말하세요!', pct, `${remain.toFixed(1)}초`);
        });
        if (res === 'cancelled') return 'cancelled';
        el.classList.remove('resting');
      }
    }

    el.classList.remove('playing');
    el.dataset.phase = 'done';
    el.classList.add('done');
    setLineProgress(el, 100, 'done');
    setLineStatus(el, '✅ 완료! 다시 들으려면 문장을 누르세요', '');
    logEvent({ type: 'line-done', lineId: line.id });
    return 'done';
  }

  function finishJob(token) {
    if (token !== run) return;
    S.playing = false;
    S.paused = false;
    paused = false;
    S.activeLineId = null;
    S.activeExprId = null;
    hidePlaybackChrome();
    logEvent({ type: 'job-done' });
  }

  async function runJob(lineIds, opts = {}) {
    if (!lineIds || !lineIds.length || !S.scene) return;
    cancelRun();
    const token = ++run;
    S.queue = lineIds.slice();
    S.queueIndex = 0;
    S.playing = true;
    paused = false;
    S.paused = false;
    showPlaybackChrome();
    logEvent({
      type: 'job', count: lineIds.length, mode: S.mode, restOn: S.restOn,
      first: lineIds[0], last: lineIds[lineIds.length - 1],
    });

    for (let qi = 0; qi < S.queue.length; qi++) {
      if (token !== run) return;
      S.queueIndex = qi;
      const lid = S.queue[qi];
      const entry = IDX.lines.get(lid);
      if (!entry) continue;
      if (opts.scroll || qi > 0) ensureLineVisible(lid);
      else if (S.partId !== entry.partId) switchPart(entry.partId);
      const res = await playLine(entry, token, qi);
      if (res === 'cancelled') return;
      if (res === 'error') { finishJob(token); return; }
      if (qi < S.queue.length - 1) {
        const g = await gapWait(token, 0.45, (pct) => {
          $('#nowStatus').textContent = '다음 문장 준비…';
          void pct;
        });
        if (g === 'cancelled') return;
      }
    }
    if (token === run) finishJob(token);
  }

  /* ───────── Expression playback ───────── */
  async function playExpression(exprId, rate) {
    const entry = IDX.exprs.get(exprId);
    if (!entry) return;
    cancelRun();
    const token = ++run;
    const { expr, el } = entry;
    S.playing = true;
    paused = false;
    S.paused = false;
    S.activeExprId = exprId;
    showPlaybackChrome();
    el.classList.add('playing');
    el.classList.remove('done');
    const r = isFinite(rate) ? rate : 1;
    const setExpr = (txt, pct) => {
      setLineStatus(el, txt, '');
      const sp = $('.state-pct', el);
      if (sp) sp.textContent = pct + '%';
      const bar = $('.track i', el);
      if (bar) bar.style.width = pct + '%';
    };
    el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    setExpr(`🔊 표현 듣는 중 · ${labelOf(r)}`, 0);
    logEvent({ type: 'expr', exprId, rate: r });

    audio.preservesPitch = true;
    if ('mozPreservesPitch' in audio) audio.mozPreservesPitch = true;
    if ('webkitPreservesPitch' in audio) audio.webkitPreservesPitch = true;
    audio.src = expr.audio;
    audio.playbackRate = r;
    audio.defaultPlaybackRate = r;
    inAudio = true;
    try {
      await audio.play();
    } catch (err) {
      inAudio = false;
      logEvent({ type: 'play-error', msg: String(err) });
      finishExpr(token, entry, true);
      return;
    }
    if (token !== run) { inAudio = false; return; }
    const res = await playToEnd(token, 0, 1, expr.duration, (pct) => {
      setExpr(`🔊 표현 듣는 중 · ${labelOf(r)}`, pct);
    });
    inAudio = false;
    if (res === 'cancelled' || token !== run) return;
    finishExpr(token, entry, res === 'error');
  }

  function finishExpr(token, entry, failed) {
    if (token !== run) return;
    const { expr, el } = entry;
    el.classList.remove('playing');
    if (!failed) el.classList.add('done');
    setLineStatus(el, failed ? '재생에 실패했어요 — 다시 눌러 보세요' : '✅ 잘 들었어요! 다시 들으려면 누르세요', '');
    const sp = $('.state-pct', el);
    if (sp) sp.textContent = failed ? '' : '100%';
    const bar = $('.track i', el);
    if (bar) bar.style.width = failed ? '0%' : '100%';
    S.playing = false;
    S.paused = false;
    paused = false;
    S.activeExprId = null;
    hidePlaybackChrome();
    logEvent({ type: 'expr-done', exprId: expr.id });
  }

  /* ───────── Actions ───────── */
  function allLineIds() {
    const out = [];
    for (const p of S.scene.parts) for (const ln of p.lines) out.push(ln.id);
    return out;
  }

  function partLineIds(pid) {
    const ent = IDX.parts.get(pid);
    return ent ? ent.part.lines.map((l) => l.id) : [];
  }

  function setMode(mode) {
    S.mode = mode;
    $$('#modeSeg button').forEach((b) => {
      const on = b.dataset.mode === mode;
      b.classList.toggle('on', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    logEvent({ type: 'mode', mode });
  }

  function setRest(on) {
    S.restOn = on;
    const b = $('#restToggle');
    b.classList.toggle('on', on);
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
    b.innerHTML = `🗣️ 따라 말하기 쉼 <b>${on ? 'ON' : 'OFF'}</b>`;
    logEvent({ type: 'rest-toggle', on });
  }

  function setKo(on) {
    S.koOn = on;
    document.body.classList.toggle('hide-ko', !on);
    const b = $('#koToggle');
    b.classList.toggle('on', on);
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
    b.innerHTML = on ? '👁 해석 <b>보기</b>' : '🙈 해석 <b>가리기</b>';
    refreshEyes();
    logEvent({ type: 'ko-toggle', on });
  }

  /* ───────── Static controls ───────── */
  function bindControls() {
    $('#modeSeg').addEventListener('click', (e) => {
      const b = e.target.closest('button[data-mode]');
      if (b) setMode(b.dataset.mode);
    });
    $('#restToggle').addEventListener('click', () => setRest(!S.restOn));
    $('#koToggle').addEventListener('click', () => setKo(!S.koOn));
    $('#playAllBtn').addEventListener('click', () => {
      if (S.scene) runJob(allLineIds(), { scroll: true });
    });
    $('#pauseBtn').addEventListener('click', togglePause);
    $('#stopBtn').addEventListener('click', stopAll);
    $('#sceneSelect').addEventListener('change', (e) => {
      const sc = S.data.scenes.find((s) => s.id === e.target.value);
      if (sc) { cancelRun(); renderScene(sc); refreshEyes(); }
    });

    // Part tabs
    $('#partTabs').addEventListener('click', (e) => {
      const b = e.target.closest('.part-tab');
      if (b) switchPart(b.dataset.part);
    });

    // Script area (lines + part play)
    $('#partPanels').addEventListener('click', (e) => {
      const partBtn = e.target.closest('.part-play');
      if (partBtn) {
        runJob(partLineIds(partBtn.dataset.part), { scroll: true });
        return;
      }
      const eye = e.target.closest('.ko-eye');
      if (eye) {
        const lineEl = eye.closest('.line');
        lineEl.classList.toggle('ko-hidden');
        refreshEyes();
        logEvent({ type: 'line-ko', lineId: lineEl.dataset.line, hidden: lineEl.classList.contains('ko-hidden') });
        return;
      }
      const lineBtn = e.target.closest('.line-en');
      if (lineBtn) {
        const lineEl = lineBtn.closest('.line');
        if (lineEl) runJob([lineEl.dataset.line], { scroll: false });
      }
    });

    // Expressions
    $('#exprGrid').addEventListener('click', (e) => {
      const playBtn = e.target.closest('.expr-play');
      if (playBtn) {
        playExpression(playBtn.dataset.expr, parseFloat(playBtn.dataset.rate));
        return;
      }
      const exBtn = e.target.closest('.expr-example');
      if (exBtn) {
        const lid = exBtn.dataset.line;
        ensureLineVisible(lid);
        runJob([lid], { scroll: false });
      }
    });
  }

  /* ───────── Boot ───────── */
  async function boot() {
    bindControls();
    try {
      const res = await fetch('data/scenes.json', { cache: 'no-cache' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      S.data = await res.json();
      if (!S.data.scenes || !S.data.scenes.length) throw new Error('장면이 없습니다');
    } catch (err) {
      $('#partPanels').innerHTML = `<p class="load-err">대본을 불러오지 못했어요 (${esc(err.message)}). 페이지를 새로고침해 주세요.</p>`;
      return;
    }

    const sel = $('#sceneSelect');
    sel.innerHTML = S.data.scenes.map((sc) =>
      `<option value="${esc(sc.id)}">${esc(sc.movieKo)} — ${esc(sc.title)}</option>`
    ).join('');
    const up = S.data.upcoming || [];
    $('#upcomingNote').textContent = up.length ? `다음 작품 준비 중: ${up.join(' · ')}` : '';

    const def = S.data.scenes.find((sc) => sc.id === S.data.defaultScene) || S.data.scenes[0];
    sel.value = def.id;
    renderScene(def);
    refreshEyes();
    document.documentElement.dataset.app = 'ready';
  }

  /* ───────── Debug hook (테스트용) ───────── */
  window.__mmDebug = () => ({
    ready: !!(S.scene && document.documentElement.dataset.app === 'ready'),
    sceneId: S.scene ? S.scene.id : null,
    youtube: S.scene ? S.scene.youtube.embed : null,
    mode: S.mode,
    restOn: S.restOn,
    koOn: S.koOn,
    partId: S.partId,
    playing: S.playing,
    paused: S.paused,
    activeLineId: S.activeLineId,
    activeExprId: S.activeExprId,
    queueIndex: S.queueIndex,
    queueLength: S.queue.length,
    phase: cur.phase,
    stage: cur.stage,
    pct: cur.pct,
    rate: audio.playbackRate,
    src: audio.src,
    currentTime: audio.currentTime,
    duration: audio.duration,
    audioPaused: audio.paused,
    ended: audio.ended,
    events: window.__mmEvents.length,
  });

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
