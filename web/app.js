(function () {
  const { today, collected, summarized, incidents, patches } = window.DATA || { today: new Date().toISOString().slice(0, 10), incidents: [], patches: [] };
  const app = document.getElementById('app');
  const tip = document.getElementById('tip');
  const TYPES = ['개인정보 유출', '해킹·침해', '랜섬웨어', '디도스', '피싱·스미싱', '악성코드'];
  const state = { region: 'kr', type: '', q: '', limit: 10, table: false, hot: 7, kind: '', vendor: '' };

  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const ago = d => Math.round((Date.parse(today) - Date.parse(d)) / 864e5);
  const when = d => ago(d) === 0 ? '오늘' : ago(d) === 1 ? '어제' : ago(d) + '일 전';
  const sum = a => a.reduce((s, x) => s + x.articles, 0);
  const inRegion = () => incidents.filter(x => state.region === 'all' || x.region === state.region);
  const seg = (key, options) => `<div class="seg">${options.map(([v, label]) =>
    `<button data-set="${key}" data-v="${v}" class="${String(state[key]) === String(v) ? 'on' : ''}" aria-pressed="${String(state[key]) === String(v)}">${label}</button>`).join('')}</div>`;
  const regionSeg = () => seg('region', [['kr', '국내'], ['global', '해외'], ['all', '전체']]);

  // 외부에서 온 주소는 http(s) 만 링크로 만든다
  const link = (url, label) => /^https?:\/\//.test(url) ? `<a class="link" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(label)} ↗</a>` : '';
  const sources = x => `<div class="meta">${x.links.map(l => link(l.url, l.source)).join('')}</div>`;
  const ko = x => x.title_ko ? `<div class="ko">${esc(x.title_ko)}</div>` : '';
  // 요약은 한 줄이 한 항목인 개조식
  const points = s => s ? `<ul class="points">${s.split('\n').map(t => `<li>${esc(t)}</li>`).join('')}</ul>` : '';
  const item = x => `<article class="item">
    <div class="meta"><span class="tag">${x.type}</span><b>${esc(x.org)}</b><span>${x.date} 첫 보도</span><span>관련 보도 ${x.articles}건</span></div>
    <h3>${esc(x.title)}</h3>${ko(x)}${points(x.summary)}${sources(x)}</article>`;

  // 일별 새 사건 (최근 30일)
  function dailyChart(rows) {
    const days = Array.from({ length: 30 }, (_, i) => {
      const d = new Date(Date.parse(today) - (29 - i) * 864e5).toISOString().slice(0, 10);
      return { d, n: rows.filter(x => x.date === d).length };
    });
    if (state.table) return `<div class="tablebox"><table><tr><th>날짜</th><th>새 사건</th></tr>${[...days].reverse().map(x => `<tr><td>${x.d}</td><td>${x.n}</td></tr>`).join('')}</table></div>`;
    const W = 560, H = 210, L = 26, B = 22, max = Math.max(4, Math.ceil(Math.max(...days.map(x => x.n)) / 2) * 2);
    const step = (W - L) / 30, bw = step - 4, y = n => (H - B) * (1 - n / max) + 6;
    const grid = [0, max / 2, max].map(v => `<line x1="${L}" x2="${W}" y1="${y(v)}" y2="${y(v)}" stroke="#e3ecf4"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${Math.round(v)}</text>`).join('');
    const bars = days.map((x, i) => {
      const px = L + i * step + 2, top = y(x.n), base = y(0), h = base - top, r = Math.min(4, h);
      const label = `${x.d.slice(5).replace('-', '/')} · ${x.n}건`;
      return `<rect class="hit" x="${L + i * step}" y="0" width="${step}" height="${H - B}" data-tip="${label}" tabindex="0" aria-label="${label}"/>` +
        `<path class="col" pointer-events="none" fill="#2a78d6" d="M${px} ${base}V${top + r}q0 ${-r} ${r} ${-r}h${bw - 2 * r}q${r} 0 ${r} ${r}V${base}Z"/>` +
        ((29 - i) % 7 === 0 ? `<text x="${px + bw / 2}" y="${H - 4}" text-anchor="middle">${x.d.slice(5).replace('-', '/')}</text>` : '');
    }).join('');
    return `<svg viewBox="0 0 ${W} ${H}" role="group" aria-label="최근 30일 일별 새 사건 막대 그래프">${grid}${bars}</svg>`;
  }

  function summary() {
    const rows = inRegion();
    const week = rows.filter(x => ago(x.date) < 7);
    const month = rows.filter(x => ago(x.date) < 30);
    const counts = TYPES.map(t => [t, month.filter(x => x.type === t).length]).sort((a, b) => b[1] - a[1]);
    const max = Math.max(1, counts[0][1]);
    return `    <div class="row"><h2>요약</h2>${regionSeg()}</div>
    <section class="stats">
      <div class="card"><span>최근 7일 새 사건</span><b>${week.length.toLocaleString()}</b></div>
      <div class="card"><span>최근 7일 관련 보도</span><b>${sum(week).toLocaleString()}</b></div>
      <div class="card"><span>가장 많은 유형 (30일)</span><b>${counts[0][1] ? counts[0][0] : '-'}</b></div>
    </section>
    <section class="charts">
      <div class="card"><div class="row" style="margin-top:0"><h2>일별 새 사건 (30일)</h2><button class="link" data-set="table" data-v="${state.table ? '' : 1}">${state.table ? '그래프로 보기' : '표로 보기'}</button></div>${dailyChart(rows)}</div>
      <div class="card types"><h2>유형별 사건 (30일)</h2>${counts.map(([t, n]) => `<button data-set="type" data-v="${state.type === t ? '' : t}" class="${state.type === t ? 'on' : ''}">
        <span>${t}</span><span class="track"><i style="width:${n / max * 100}%"></i></span><em>${n}</em></button>`).join('')}</div>
    </section>`;
  }

  function home() {
    const rows = inRegion();
    const top = rows.filter(x => ago(x.date) < 3).sort((a, b) => b.articles - a.articles).slice(0, 3);
    const q = state.q.trim().toLowerCase();
    const found = rows.filter(x => (!state.type || x.type === state.type) && (!q || (x.title + (x.title_ko || '') + x.org + x.summary + x.type).toLowerCase().includes(q)));

    return `<div class="row" style="margin-top:0"><h1>해킹·유출 사건 현황</h1>${regionSeg()}</div>
    <section class="top" aria-label="주요 사건">${top.map(x => `<article class="feature">
      <div class="meta"><span class="tag hot">주요 사건</span><span>${when(x.date)}</span><span>보도 ${x.articles}건</span></div>
      <h3>${esc(x.title)}</h3>${ko(x)}<div class="meta">${x.type}</div><div class="scale">${esc(x.scale)}</div>${sources(x)}</article>`).join('')}</section>
    <div class="row"><h2>${q ? `‘${esc(state.q)}’ 검색 결과` : '최근 사건'} <span class="meta" style="display:inline">${found.length}건</span></h2></div>
    <div class="chips">${['', ...TYPES].map(t => `<button class="chip ${state.type === t ? 'on' : ''}" data-set="type" data-v="${t}">${t || '전체'}</button>`).join('')}</div>
    <div class="list">${found.slice(0, state.limit).map(item).join('') || '<div class="empty">해당하는 사건이 없습니다.</div>'}</div>
    ${found.length > state.limit ? '<div class="empty"><button class="chip" data-more>더 보기</button></div>' : ''}`;
  }

  function hot() {
    const rows = inRegion().filter(x => ago(x.date) < state.hot).sort((a, b) => b.articles - a.articles).slice(0, 10);
    return `<h1>핫이슈</h1><p class="lead">관련 보도가 많이 나온 사건 순위입니다.</p>
    <div class="row">${regionSeg()}${seg('hot', [[1, '24시간'], [7, '7일'], [30, '30일']])}</div>
    <div class="list">${rows.map((x, i) => `<div class="rank"><b>${i + 1}</b>${item(x)}</div>`).join('') || '<div class="empty">이 기간의 사건이 없습니다.</div>'}</div>`;
  }

  function weekly() {
    const weeks = {};
    incidents.forEach(x => {
      const d = new Date(x.date);
      d.setUTCDate(d.getUTCDate() - (d.getUTCDay() + 6) % 7);
      (weeks[d.toISOString().slice(0, 10)] ||= []).push(x);
    });
    return `<h1>주간 리포트</h1><p class="lead">한 주 동안 새로 보도된 사건을 정리합니다.</p>
    ${summary()}
    <div class="row"><h2>주별 사건</h2></div>
    <div class="weeks">${Object.keys(weeks).sort().reverse().map((start, i) => {
      const rows = weeks[start], end = new Date(Date.parse(start) + 6 * 864e5).toISOString().slice(0, 10);
      const top = [...rows].sort((a, b) => b.articles - a.articles).slice(0, 5);
      return `<details ${i === 0 ? 'open' : ''}><summary>${start} ~ ${end}<span>국내 ${rows.filter(x => x.region === 'kr').length} · 해외 ${rows.filter(x => x.region !== 'kr').length}</span></summary>
      <ol>${top.map(x => `<li><b>${esc(x.title)}</b>${ko(x)} ${x.links[0] ? link(x.links[0].url, '원문') : ''} <span class="meta" style="display:inline">${x.type} · 보도 ${x.articles}건</span></li>`).join('')}</ol></details>`;
    }).join('')}</div>`;
  }

  function patchPage() {
    const q = state.q.trim().toLowerCase();
    const tally = patches.reduce((m, p) => m.set(p.vendor, (m.get(p.vendor) || 0) + 1), new Map());
    const vendors = [...tally.keys()].filter(v => v !== '기타').sort((a, b) => tally.get(b) - tally.get(a)).slice(0, 14);
    if (tally.has('기타')) vendors.push('기타');
    const rows = patches.filter(p => (!state.kind || p.kind === state.kind) && (!state.vendor || p.vendor === state.vendor) && (!q || (p.title + (p.title_ko || '') + p.summary).toLowerCase().includes(q)));
    return `<h1>보안 패치</h1><p class="lead">보호나라 보안공지와 기사에 나온 취약점·패치 소식입니다.</p>
    <div class="row">${seg('kind', [['', '전체'], ['보안 패치', '보안 패치'], ['주의 권고', '주의 권고']])}</div>
    <div class="chips">${['', ...vendors].map(v => `<button class="chip ${state.vendor === v ? 'on' : ''}" data-set="vendor" data-v="${v}">${v || '모든 제품'}</button>`).join('')}</div>
    <div class="list">${rows.map(p => `<article class="item">
      <div class="meta"><span class="tag mint">${p.kind}</span>${p.exploited ? '<span class="tag hot">⚠ 실제 악용 중</span>' : ''}<b>${esc(p.vendor)}</b><span>${p.date}</span><span>${esc(p.source)}</span></div>
      <h3>${esc(p.title)}</h3>${ko(p)}${points(p.summary)}
      ${link(p.url, '원문 보기')}</article>`).join('') || '<div class="empty">해당하는 소식이 없습니다.</div>'}</div>`;
  }

  // 정적 페이지라 직접 저장하지 못한다. 미리 채운 GitHub 이슈를 열면 배포 작업이 받아서 넣는다
  function addPage() {
    return '<h1>기사 추가</h1><p class="lead">놓친 기사의 주소를 넣으면 목록에 추가하고 AI 요약을 붙입니다.</p>' +
      '<form class="card add" data-add><input type="url" name="url" required placeholder="https://" aria-label="기사 주소"><button class="chip on">추가</button></form>' +
      '<ul class="points"><li>새로 열리는 GitHub 창에서 Create 버튼을 눌러야 등록됩니다</li><li>목록 반영은 1~2분, AI 요약은 10분 안팎 뒤에 새로고침해서 확인합니다</li><li>저장소 주인 계정으로 등록한 것만 반영됩니다</li></ul>';
  }

  const pages = { '#/add': addPage, '#/': home, '#/hot': hot, '#/weekly': weekly, '#/patches': patchPage };
  const route = () => pages[location.hash] ? location.hash : '#/';
  function render() {
    tip.hidden = true;
    app.innerHTML = pages[route()]();
    document.querySelectorAll('#nav a').forEach(a => a.classList.toggle('on', a.getAttribute('href') === route()));
  }

  app.addEventListener('submit', e => {
    if (!e.target.matches('[data-add]')) return;
    e.preventDefault();
    const url = new FormData(e.target).get('url').trim();
    if (!/^https?:\/\//.test(url)) return;
    open('https://github.com/kag-dev-ops/today-security/issues/new?title=' + encodeURIComponent('[기사 추가] ' + url) + '&body=' + encodeURIComponent(url), '_blank', 'noopener');
  });

  app.addEventListener('click', e => {
    const b = e.target.closest('[data-set],[data-more]');
    if (!b) return;
    if (b.hasAttribute('data-more')) state.limit += 10;
    else {
      const k = b.dataset.set, v = b.dataset.v;
      state[k] = k === 'hot' ? Number(v) : k === 'table' ? !!v : v;
      if (k === 'type' || k === 'region') state.limit = 10;
      // 주간 탭에서 유형을 누르면 그 유형의 사건 목록으로 간다
      if (k === 'type' && route() === '#/weekly') location.hash = '#/';
    }
    render();
  });

  function showTip(el) {
    const r = el.getBoundingClientRect();
    tip.textContent = el.dataset.tip;
    tip.hidden = false;
    tip.style.left = Math.min(innerWidth - tip.offsetWidth - 4, Math.max(4, r.left + r.width / 2 - tip.offsetWidth / 2)) + 'px';
    tip.style.top = r.top - 30 + 'px';
  }
  ['pointerover', 'focusin'].forEach(t => app.addEventListener(t, e => e.target.dataset?.tip ? showTip(e.target) : (tip.hidden = true)));
  app.addEventListener('pointerleave', () => tip.hidden = true);
  addEventListener('scroll', () => tip.hidden = true);

  // 검색은 패치 화면에서는 패치를, 그 밖에서는 사건 목록을 거른다
  document.getElementById('search').addEventListener('submit', e => e.preventDefault());
  document.getElementById('q').addEventListener('input', e => {
    state.q = e.target.value;
    state.limit = 10;
    if (route() !== '#/' && route() !== '#/patches') location.hash = '#/';
    render();
  });
  addEventListener('hashchange', () => { render(); scrollTo(0, 0); });
  document.getElementById('notice').textContent = !window.DATA ? '데이터가 없습니다. collector/collect.py 를 먼저 실행하세요.'
    : `마지막 수집 ${collected || '-'} · 마지막 요약 ${summarized || '-'} (한국 시간)`;
  render();
})();
