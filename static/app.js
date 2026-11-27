'use strict';
const $ = s => document.querySelector(s), esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const dt = s => s ? new Date(s + (s.endsWith('Z') ? '' : 'Z')).toLocaleString('en-GB') : '';
let ME = null, CSRF = null;
const ST = {};  // small UI state
const KIND = {library: 'book', audio: 'audio', videos: 'video', articles: 'article', news: 'news', schedule: 'event'};
const KT = {book: 'Digital Library', audio: 'Audio & Kalam', video: 'Videos', article: 'Articles', news: 'News', event: 'Public Schedule'};
const NAV = [['', 'Home'], ['about', 'About'], ['library', 'Library'], ['audio', 'Audio'], ['videos', 'Videos'], ['articles', 'Articles'], ['news', 'News'],
  ['schedule', 'Schedule'], ['khalifas', 'Khalifas'], ['institutions', 'Institutions'], ['courses', 'Courses'], ['complaint', 'Complaint'], ['track', 'Track'], ['contact', 'Contact']];
const TABS = {admin: ['home', 'queue', 'complaints', 'users', 'access', 'khalifas', 'ids', 'reports', 'audit'], madrasa: ['home', 'students', 'institutions', 'courses', 'ids'],
  teacher: ['home', 'students'], khalifa: ['home', 'complaints', 'mine', 'new'], author: ['home', 'mine', 'new'], media: ['home', 'mine', 'new'], editor: ['home', 'mine', 'new']};
const ROLE_KINDS = {author: ['book', 'article'], media: ['audio', 'video'], editor: ['news', 'article'], khalifa: ['event'], admin: ['book', 'article', 'audio', 'video', 'news', 'event']};
const ROLE_NAMES = {admin: 'Super Admin', madrasa: 'Madrasa Admin', teacher: 'Teacher / Ustad', khalifa: 'Khalifa', author: 'Author', media: 'Media Manager', editor: 'Editor'};

async function api(path, o = {}) {
  const h = {}; let body;
  if (o.json) { h['Content-Type'] = 'application/json'; body = JSON.stringify(o.json); }
  if (o.form) body = o.form;
  const m = o.method || (body ? 'POST' : 'GET');
  if (m !== 'GET' && CSRF) h['X-CSRF-Token'] = CSRF;
  const r = await fetch('/api' + path, {method: m, headers: h, body, credentials: 'same-origin'});
  let d = null; try { d = await r.json(); } catch (e) { /* not json */ }
  if (!r.ok) {
    const msg = Array.isArray(d && d.detail) ? d.detail.map(x => x.loc.slice(1).join('.') + ': ' + x.msg).join('; ') : (d && d.detail) || r.statusText;
    const e = new Error(msg); e.status = r.status; throw e;
  }
  return d;
}
const flash = (msg, err) => { const n = document.createElement('div'); n.className = 'note' + (err ? ' err' : ''); n.textContent = msg; $('#app').prepend(n); window.scrollTo(0, 0); };
const tag = (s, red) => `<span class="tag${red ? ' red' : ''}">${esc(s)}</span>`;
const table = (heads, rows) => `<div class="tw"><table><tr>${heads.map(h => `<th>${esc(h)}</th>`).join('')}</tr>${rows.join('') || `<tr><td colspan="${heads.length}" class="mu">Nothing here yet.</td></tr>`}</table></div>`;
const field = (label, html) => `<label>${esc(label)}${html}</label>`;
const pager = (p, total, size, base) => total > size ? `<div class="row">${p > 1 ? `<a class="btn alt" href="${base}&p=${p - 1}">Previous</a>` : ''}<span class="mu">Page ${p} of ${Math.ceil(total / size)}</span>${p * size < total ? `<a class="btn alt" href="${base}&p=${p + 1}">Next</a>` : ''}</div>` : '';

function card(i) {
  const href = '#/item/' + i.id;
  return `<div class="card">${tag(KT[i.kind] || i.kind)} ${i.status === 'Cancelled' ? tag('Cancelled', 1) : ''}<h3><a href="${href}">${esc(i.title)}</a></h3>
  <div class="mu">${esc(i.author || i.organizer || '')} ${i.event_date ? '· ' + esc(dt(i.event_date)) : ''}</div><p>${esc((i.description || '').slice(0, 120))}</p></div>`;
}

// ------------------------------------------------------------------ public pages
async function home() {
  const h = await api('/public/home'), s = h.stats;
  const sec = (t, a) => `<h2>${t}</h2><div class="grid">${a.map(card).join('') || '<div class="card mu">Nothing published yet.</div>'}</div>`;
  return `<div class="hero"><div class="hero-text"><h1>Dargah Sharif</h1><p class="hero-sub">Pir Jo Goth, Sindh</p><p>A heritage and educational portal: library, kalam, schedules, institutions and a private complaint desk.</p>
  <div class="row"><a class="btn gold" href="#/library">Explore the library</a><a class="btn ghost" href="#/complaint">Submit a complaint</a></div></div></div><div class="divider" role="presentation"></div>
  <div class="grid"><div class="card"><div class="stat">${s.institutions}</div>Verified institutions</div>
  <div class="card"><div class="stat">${s.active_students ?? 'Unknown'}</div>Active students (aggregate)</div>
  <div class="card"><div class="stat">${s.khalifas}</div>Verified Khalifas</div><div class="card"><div class="stat">${s.published}</div>Published items</div></div>
  ${sec('Featured books', h.books)}${sec('Latest news', h.news)}${sec('Upcoming events', h.events)}${sec('Audio', h.audio)}${sec('Video', h.video)}
  <div class="row"><a class="btn alt" href="#/khalifas">Khalifa directory</a><a class="btn alt" href="#/institutions">Madrasas & Mosques</a><a class="btn alt" href="#/track">Track a complaint</a></div>`;
}

async function listKind(route, params) {
  const kind = KIND[route], p = +params.get('p') || 1, q = params.get('q') || '';
  const d = await api(`/public/content?kind=${kind}&q=${encodeURIComponent(q)}&page=${p}`);
  return `<h1>${KT[kind]}</h1><form class="row" data-form="filter" data-route="${route}"><input name="q" value="${esc(q)}" placeholder="Search ${esc(KT[kind])}…" aria-label="Search"><button>Search</button></form>
  <p class="mu">${d.total} result(s)</p><div class="grid">${d.items.map(card).join('') || '<div class="card">No published records match.</div>'}</div>${pager(p, d.total, d.size, `#/${route}?q=${encodeURIComponent(q)}`)}`;
}

async function item(id) {
  const d = await api('/public/content/' + id), dl = d.file_id ? `/api/files/${d.file_id}/download` : '';
  let media = '';
  if (d.kind === 'book' && d.file_id) media = `<iframe class="viewer" src="${dl}?inline=1" title="${esc(d.title)}"></iframe><p><a class="btn" href="${dl}">Download PDF</a></p>`;
  if (d.kind === 'audio' && d.file_id) media = `<audio controls preload="none" src="${dl}?inline=1"></audio><p><a class="btn" href="${dl}">Download audio</a></p>`;
  if (d.kind === 'video' && d.file_id) media = `<video controls preload="metadata" src="${dl}?inline=1"></video><p><a class="btn" href="${dl}">Download video</a></p>`;
  if (d.kind === 'video' && d.external_url) media += `<p><a class="btn" href="${esc(d.external_url)}" rel="noopener noreferrer" target="_blank">Open video link</a></p>`;
  const body = (d.body || '').split(/\n+/).map(x => `<p>${esc(x)}</p>`).join('');
  return `<a href="javascript:history.back()">← Back to results</a><h1>${esc(d.title)}</h1><p class="mu">${esc(d.author)} ${d.language ? '· ' + esc(d.language) : ''} ${d.category ? '· ' + esc(d.category) : ''} ${d.year ? '· ' + d.year : ''} ${tag(d.status, d.status === 'Cancelled')}</p>
  ${d.event_date ? `<p><b>${esc(dt(d.event_date))}</b> · ${esc(d.venue)} ${esc(d.district)} · Last updated ${esc(dt(d.updated_at))}</p>` : ''}
  <p>${esc(d.description)}</p>${media}${body}${d.source ? `<p class="mu">Source: ${esc(d.source)}</p>` : ''}
  ${d.related.length ? '<h3>Related</h3>' + d.related.map(r => `<div><a href="#/item/${r.id}">${esc(r.title)}</a></div>`).join('') : ''}`;
}

async function institutions(params) {
  const p = +params.get('p') || 1, q = params.get('q') || '', t = params.get('type') || '', dist = params.get('district') || '';
  const d = await api(`/public/institutions?q=${encodeURIComponent(q)}&type=${t}&district=${encodeURIComponent(dist)}&page=${p}`);
  return `<h1>Madrasas & Mosques</h1><form class="row" data-form="filter" data-route="institutions"><input name="q" value="${esc(q)}" placeholder="Name or village">
  <input name="district" value="${esc(dist)}" placeholder="District"><select name="type"><option value="">All types</option><option ${t === 'Madrasa' ? 'selected' : ''}>Madrasa</option><option ${t === 'Mosque' ? 'selected' : ''}>Mosque</option></select><button>Search</button></form>
  <div class="grid">${d.items.map(i => `<div class="card">${tag(i.type)}<h3><a href="#/institution/${i.id}">${esc(i.name)}</a></h3><div class="mu">${esc(i.village)} ${esc(i.district)}</div>
  <p>Active students: ${i.student_count ?? 'Unknown'}</p></div>`).join('') || '<div class="card">No verified institutions match.</div>'}</div>${pager(p, d.total, d.size, `#/institutions?q=${encodeURIComponent(q)}&type=${t}&district=${encodeURIComponent(dist)}`)}`;
}

async function institution(id) {
  const i = await api('/public/institutions/' + id);
  return `<a href="#/institutions">← All institutions</a><h1>${esc(i.name)}</h1><p>${tag(i.type)} ${esc(i.village)} ${esc(i.district)} ${esc(i.province)}</p><p>${esc(i.description)}</p>
  <p><b>Facilities:</b> ${esc(i.facilities || 'Not provided')}</p><p><b>Responsible Khalifa:</b> ${esc(i.khalifa || 'Not listed')}</p><p><b>Public contact:</b> ${esc(i.contact_public || 'Not published')}</p>
  <p><b>Active students (aggregate):</b> ${i.student_count ?? 'Unknown'}</p><h3>Courses</h3>${i.courses.map(c => `<div><a href="#/course/${c.id}">${esc(c.title)}</a> ${esc(c.level)}</div>`).join('') || '<p class="mu">None published.</p>'}`;
}

async function khalifas(params) {
  const q = params.get('q') || '', d = await api(`/public/khalifas?q=${encodeURIComponent(q)}&size=50`);
  return `<h1>Khalifa Directory</h1><form class="row" data-form="filter" data-route="khalifas"><input name="q" value="${esc(q)}" placeholder="Search by name"><button>Search</button></form>
  <div class="grid">${d.items.map(k => `<div class="card"><h3>${esc(k.name)}</h3><div class="mu">${esc(k.area)} · ${esc(k.district)}</div><p>${k.contact_public ? '☎ ' + esc(k.contact_public) : ''}</p>
  ${k.institutions.map(i => `<div><a href="#/institution/${i.id}">${esc(i.name)}</a></div>`).join('')}</div>`).join('') || '<div class="card">No verified Khalifas match.</div>'}</div>`;
}

async function courses(params) {
  const q = params.get('q') || '', d = await api(`/public/courses?q=${encodeURIComponent(q)}&size=50`);
  return `<h1>Courses</h1><form class="row" data-form="filter" data-route="courses"><input name="q" value="${esc(q)}" placeholder="Search courses"><button>Search</button></form>
  <div class="grid">${d.items.map(c => `<div class="card"><h3><a href="#/course/${c.id}">${esc(c.title)}</a></h3><div class="mu">${esc(c.institution)} · ${esc(c.level)}</div><p>${esc(c.description.slice(0, 110))}</p></div>`).join('') || '<div class="card">No courses.</div>'}</div>`;
}

async function course(id) {
  const c = await api('/public/courses/' + id);
  return `<a href="#/courses">← Courses</a><h1>${esc(c.title)}</h1><p>${esc(c.description)}</p><p><b>Institution:</b> <a href="#/institution/${c.institution_id}">${esc(c.institution)}</a></p>
  <p><b>Level:</b> ${esc(c.level)} · <b>Language:</b> ${esc(c.language)} · <b>Duration:</b> ${esc(c.duration)} · <b>Timetable:</b> ${esc(c.timetable)}</p><p><b>Eligibility:</b> ${esc(c.eligibility)}</p>
  <div class="note">Admission requests are handled privately by the institution. Contact them using their public contact details.</div>`;
}

async function searchPage(q, params) {
  const t = params.get('type') || '', p = +params.get('p') || 1;
  const d = q.length < 2 ? {items: [], total: 0, size: 10} : await api(`/public/search?q=${encodeURIComponent(q)}&type=${t}&page=${p}`);
  const link = i => ({institution: '#/institution/', khalifa: '#/khalifas?q=', course: '#/course/'}[i.type] || '#/item/') + (i.type === 'khalifa' ? encodeURIComponent(i.title) : i.id);
  return `<h1>Search</h1><form class="row" data-form="search"><input name="q" value="${esc(q)}"><select name="type"><option value="">All types</option>${['book', 'audio', 'video', 'article', 'news', 'event', 'institution', 'khalifa', 'course'].map(x => `<option ${t === x ? 'selected' : ''}>${x}</option>`).join('')}</select><button>Search</button></form>
  <p class="mu">${d.total} result(s)</p><div class="grid">${d.items.map(i => `<div class="card">${tag(i.type)}<h3><a href="${link(i)}">${esc(i.title)}</a></h3><p>${esc(i.snippet)}</p></div>`).join('') || '<div class="card">No results.</div>'}</div>${pager(p, d.total, d.size, `#/q/${encodeURIComponent(q)}?type=${t}`)}`;
}

async function complaintForm() {
  const areas = await api('/public/areas');
  ST.areas = areas;
  return `<h1>Submit a complaint</h1><div class="note">Private. Only the assigned desk can see it. You will receive a reference and a secret code; keep both. Complaints about a Khalifa go to the central desk for independent review.</div>
  <form class="f" data-form="complaint">${field('Area', `<select name="area_id" id="ca" required><option value="">Select area…</option>${areas.map(a => `<option value="${a.id}">${esc(a.name)} (${esc(a.district)})</option>`).join('')}</select>`)}
  ${field('Khalifa', '<select name="khalifa_id" id="ck"><option value="">Central desk (no Khalifa listed)</option></select>')}
  <label><span><input type="checkbox" name="concerns_khalifa"> This complaint is about the selected Khalifa</span></label>
  ${field('Subject', '<input name="subject" required minlength="3" maxlength="200">')}${field('Category', '<select name="category"><option>Service</option><option>Conduct</option><option>Facilities</option><option>Other</option></select>')}
  ${field('Description', '<textarea name="description" rows="5" required minlength="10"></textarea>')}${field('Preferred contact (optional)', '<input name="contact" maxlength="200">')}
  <label><span><input type="checkbox" name="consent" required> I consent to this complaint being processed as described in the privacy notice.</span></label><button>Submit complaint</button></form><div id="receipt"></div>`;
}
const trackForm = () => `<h1>Track a complaint</h1><form class="f" data-form="track">${field('Reference', '<input name="reference" required>')}${field('Secret code', '<input name="secret" required autocomplete="off">')}<button>Track</button></form><div id="tres"></div>`;
const loginForm = () => `<h1>Login</h1><form class="f" data-form="login">${field('Email or username', '<input name="username" required autocomplete="username">')}${field('Password', '<input name="password" type="password" required autocomplete="current-password">')}<button>Login</button></form>
  <h2>Request access</h2><div class="note">Registration only requests access. A Super Admin must approve it; roles are never granted automatically.</div>
  <form class="f" data-form="access">${field('Name', '<input name="name" required>')}${field('Email', '<input name="email" type="email" required>')}${field('Role requested', `<select name="role_requested">${['teacher', 'author', 'media', 'editor', 'madrasa', 'khalifa'].map(r => `<option value="${r}">${ROLE_NAMES[r]}</option>`).join('')}</select>`)}${field('Message (optional)', '<textarea name="message" rows="2"></textarea>')}<button>Request access</button></form>`;

// ------------------------------------------------------------------ dashboard
async function dash(tab) {
  if (!ME) return '<h1>Please log in</h1><a class="btn" href="#/login">Login</a>';
  const tabs = TABS[ME.role];
  tab = tabs.includes(tab) ? tab : 'home';
  const side = `<div class="side"><b>${ROLE_NAMES[ME.role]}</b>${tabs.map(t => `<a href="#/dash/${t}" class="${t === tab ? 'on' : ''}">${t[0].toUpperCase() + t.slice(1)}</a>`).join('')}</div>`;
  return `<div class="dash">${side}<div>${await dashTab(tab)}</div></div>`;
}

async function dashTab(t) {
  const R = ME.role;
  if (t === 'home') {
    const d = await api('/dashboard'), n = await api('/me/notifications');
    return `<h1>${ROLE_NAMES[R]} dashboard</h1><div class="grid">${Object.entries(d).filter(([k]) => k !== 'role').map(([k, v]) => `<div class="card"><div class="stat">${v}</div>${esc(k.replace(/_/g, ' '))}</div>`).join('')}</div>
    <h2>Notifications</h2>${n.map(x => `<div>${x.read ? '' : '• '}${esc(x.text)} <span class="mu">${esc(dt(x.at))}</span></div>`).join('') || '<p class="mu">None.</p>'}
    <div class="row"><button class="alt" data-act="read-notes">Mark all read</button></div>
    <h2>My profile</h2><form class="f" data-form="profile">${field('Full name', `<input name="full_name" value="${esc(ME.full_name)}">`)}${field('Phone number', `<input name="phone" type="tel" value="${esc(ME.phone)}" placeholder="+92 300 1234567">`)}<button>Save profile</button></form>
    <h2>Change password</h2><form class="f" data-form="chpw">${field('Current password', '<input name="current_password" type="password" required>')}${field('New password (10+ chars, upper-case and digits)', '<input name="new_password" type="password" required minlength="10">')}<button>Change password</button></form>`;
  }
  if (t === 'queue') {
    const q = await api('/admin/queue');
    return `<h1>Verification queue</h1>${table(['Type', 'Title', 'Submitter', 'Status', 'Age (h)', 'Actions'], q.map(r => `<tr><td>${esc(r.type)} ${esc(r.kind)}</td><td>${esc(r.title)}</td><td>${esc(r.submitter)}</td><td>${tag(r.status)}</td><td>${r.age_hours}</td>
    <td><button class="alt" data-act="detail" data-type="${r.type}" data-id="${r.id}">Details</button> <button data-act="review" data-action="approve" data-type="${r.type}" data-id="${r.id}">Approve</button>
    <button class="alt" data-act="review" data-action="changes" data-type="${r.type}" data-id="${r.id}">Request changes</button> <button class="bad" data-act="review" data-action="reject" data-type="${r.type}" data-id="${r.id}">Reject</button></td></tr>`))}<div id="detail"></div>`;
  }
  if (t === 'complaints') return ST.case ? complaintDetail(ST.case) : complaintList();
  if (t === 'users') {
    const u = await api('/admin/users');
    const ks = (await api('/public/khalifas?size=50')).items, ins = (await api('/public/institutions?size=50')).items, kn = Object.fromEntries(ks.map(k => [k.id, k.name])), inn = Object.fromEntries(ins.map(i => [i.id, i.name]));
    return `<h1>Users</h1>${table(['Username', 'Name', 'Phone', 'Role', 'Institution', 'Khalifa', 'Status', ''], u.map(x => `<tr><td>${esc(x.username)}</td><td>${esc(x.full_name)}</td><td>${esc(x.phone)}</td><td>${esc(x.role)}</td><td>${esc(inn[x.institution_id] ?? '')}</td><td>${esc(kn[x.khalifa_id] ?? '')}</td><td>${tag(x.status)}</td>
    <td><button class="alt" data-act="user-status" data-id="${x.id}" data-status="${x.status === 'active' ? 'suspended' : 'active'}">${x.status === 'active' ? 'Suspend' : 'Activate'}</button> <button class="alt" data-act="user-reset" data-id="${x.id}">Reset password</button></td></tr>`))}
    <h2>Create user</h2><form class="f" data-form="newuser">${field('Username', '<input name="username" required minlength="3">')}${field('Email', '<input name="email" type="email" required>')}${field('Full name', '<input name="full_name">')}${field('Phone number', '<input name="phone" type="tel" placeholder="+92 300 1234567">')}
    ${field('Role', `<select name="role">${Object.keys(ROLE_NAMES).map(r => `<option value="${r}">${ROLE_NAMES[r]}</option>`).join('')}</select>`)}${field('Institution (teachers, madrasa admins)', `<select name="institution_id"><option value="">None</option>${ins.map(i => `<option value="${i.id}">${esc(i.name)}</option>`).join('')}</select>`)}${field('Khalifa (for Khalifa users)', `<select name="khalifa_id"><option value="">None</option>${ks.map(k => `<option value="${k.id}">${esc(k.name)}</option>`).join('')}</select>`)}<button>Create</button></form>`;
  }
  if (t === 'access') {
    const a = await api('/admin/access-requests');
    return `<h1>Access requests</h1>${table(['Name', 'Email', 'Role', 'Status', ''], a.map(r => `<tr><td>${esc(r.name)}</td><td>${esc(r.email)}</td><td>${esc(r.role)}</td><td>${tag(r.status)}</td>
    <td>${r.status === 'Pending' ? `<button data-act="access" data-id="${r.id}" data-ok="1">Approve</button> <button class="bad" data-act="access" data-id="${r.id}">Reject</button>` : ''}</td></tr>`))}`;
  }
  if (t === 'khalifas') {
    const areas = await api('/public/areas');
    return `<h1>Khalifas and areas</h1><p class="mu">Anything you add here appears automatically in the complaint form and in the Khalifa directory.</p>
    ${table(['Area', 'District', 'Khalifas'], areas.map(a => `<tr><td>${esc(a.name)}</td><td>${esc(a.district)}</td><td>${a.khalifas.map(k => esc(k.name)).join(', ')}</td></tr>`))}
    <h2>Add an area</h2><form class="f" data-form="newarea">${field('Area name', '<input name="name" required>')}${field('District', '<input name="district">')}<button>Add area</button></form>
    <h2>Add a Khalifa</h2><form class="f" data-form="newkhalifa">${field('Name', '<input name="name" required>')}${field('Area', `<select name="area_id" required><option value="">Select area…</option>${areas.map(a => `<option value="${a.id}">${esc(a.name)}</option>`).join('')}</select>`)}${field('Village / city', '<input name="village">')}${field('District', '<input name="district">')}${field('Public phone number', '<input name="contact_public" type="tel" placeholder="+92 300 1234567">')}<button>Add Khalifa</button></form>`;
  }
  if (t === 'audit') {
    const a = await api('/admin/audit');
    return `<h1>Audit log</h1>${table(['Time', 'Actor', 'Action', 'Target', 'Detail'], a.map(x => `<tr><td>${esc(dt(x.at))}</td><td>${x.actor_id ?? ''}</td><td>${esc(x.action)}</td><td>${esc(x.target)}</td><td>${esc(x.detail)}</td></tr>`))}`;
  }
  if (t === 'reports') {
    const r = await api('/admin/reports/complaints'), sec = (n, o) => `<h3>${n}</h3>${table(['Name', 'Count'], Object.entries(o).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${v}</td></tr>`))}`;
    return `<h1>Complaint reports</h1><div class="grid"><div class="card"><div class="stat">${r.total}</div>Total</div><div class="card"><div class="stat">${r.open}</div>Open</div><div class="card"><div class="stat">${r.overdue}</div>Overdue</div><div class="card"><div class="stat">${r.avg_resolution_hours ?? '–'}</div>Avg hours to resolve</div></div>${sec('By status', r.by_status)}${sec('By Khalifa', r.by_khalifa)}${sec('By area', r.by_area)}<p class="mu">Aggregates only: no personal information.</p>`;
  }
  if (t === 'students') {
    const q = ST.sq || '', s = await api('/students?q=' + encodeURIComponent(q));
    return `<h1>Students</h1><form class="row" data-form="studentq"><input name="q" value="${esc(q)}" placeholder="Search by name or ID"><button>Search</button><a class="btn alt" href="/api/students-export">Export CSV</a></form>
    ${table(['ID', 'Name', 'Level', 'Status', ''], s.map(x => `<tr><td>${esc(x.code)}</td><td>${esc(x.name)}</td><td>${esc(x.level)}</td><td>${x.active ? 'Active' : 'Inactive'}</td><td><button class="alt" data-act="student-toggle" data-id="${x.id}" data-active="${x.active ? 0 : 1}">${x.active ? 'Deactivate' : 'Activate'}</button></td></tr>`))}
    <h2>Add student</h2><form class="f" data-form="newstudent">${field('Name', '<input name="name" required>')}${field('Class / level', '<input name="level">')}${field('Guardian contact (optional, private)', '<input name="guardian_contact">')}<button>Add student</button></form>
    <div class="note">Student records are private and never shown publicly. Only the aggregate count is.</div>`;
  }
  if (t === 'institutions') {
    const i = await api('/institutions'), ks = (await api('/public/khalifas?size=50')).items;
    return `<h1>Institutions</h1>${table(['Code', 'Name', 'Type', 'Status', 'Note', ''], i.map(x => `<tr><td>${esc(x.code)}</td><td>${esc(x.name)}</td><td>${esc(x.type)}</td><td>${tag(x.status)} ${x.pending_review ? tag('Change pending') : ''}</td><td>${esc(x.review_note)}</td>
    <td>${['Draft', 'Changes Requested', 'Rejected'].includes(x.status) ? `<button data-act="submit" data-type="institution" data-id="${x.id}">Submit for review</button>` : ''}</td></tr>`))}
    <h2>Register an institution</h2><form class="f" data-form="newinst">${field('Name', '<input name="name" required>')}${field('Type', '<select name="type"><option>Madrasa</option><option>Mosque</option></select>')}${field('Address', '<input name="address">')}${field('Village / city', '<input name="village">')}${field('District', '<input name="district">')}${field('Description', '<textarea name="description" rows="3"></textarea>')}${field('Facilities', '<textarea name="facilities" rows="2"></textarea>')}${field('Responsible Khalifa', `<select name="khalifa_id"><option value="">None</option>${ks.map(k => `<option value="${k.id}">${esc(k.name)}</option>`).join('')}</select>`)}${field('Public phone number (optional)', '<input name="contact_public" type="tel">')}<button>Save draft</button></form>`;
  }
  if (t === 'courses') {
    const c = await api('/courses');
    return `<h1>Courses</h1>${table(['Code', 'Title', 'Status', 'Note', ''], c.map(x => `<tr><td>${esc(x.code)}</td><td>${esc(x.title)}</td><td>${tag(x.status)}</td><td>${esc(x.review_note)}</td><td>${['Draft', 'Changes Requested', 'Rejected'].includes(x.status) ? `<button data-act="submit" data-type="course" data-id="${x.id}">Submit for review</button>` : ''}</td></tr>`))}
    <h2>New course</h2><form class="f" data-form="newcourse">${field('Title', '<input name="title" required>')}${field('Description', '<textarea name="description" rows="3"></textarea>')}${field('Level', '<input name="level">')}${field('Language', '<input name="language">')}${field('Duration', '<input name="duration">')}${field('Timetable', '<input name="timetable">')}${field('Eligibility', '<input name="eligibility">')}<button>Save draft</button></form>`;
  }
  if (t === 'ids') {
    const q = ST.iq || '', r = await api('/ids?q=' + encodeURIComponent(q));
    return `<h1>ID registry (private)</h1><form class="row" data-form="idq"><input name="q" value="${esc(q)}" placeholder="Holder name or reference"><button>Search</button></form>
    ${table(['Ref', 'Type', 'Holder', 'Number', 'Issued', 'Expires', 'Status'], r.map(x => `<tr><td>${esc(x.ref)}</td><td>${esc(x.id_type)}</td><td>${esc(x.holder_name)}</td><td>${esc(x.number_masked)}</td><td>${esc(x.issued_on)}</td><td>${esc(x.expires_on)}</td><td>${esc(x.status)}</td></tr>`))}
    <h2>Add ID record</h2><form class="f" data-form="newid">${field('Type', '<select name="id_type"><option>Student</option><option>Teacher</option><option>Khalifa</option><option>Institution</option><option>Staff</option></select>')}${field('Holder name', '<input name="holder_name" required>')}${field('ID number (stored masked in results)', '<input name="sensitive_number">')}${field('Institution ID', `<input name="institution_id" type="number" value="${ME.institution_id ?? ''}">`)}${field('Issued', '<input name="issued_on" type="date">')}${field('Expires', '<input name="expires_on" type="date">')}${field('Supporting document (PDF/image, optional)', '<input name="file" type="file" accept=".pdf,.jpg,.jpeg,.png">')}<button>Save</button></form>`;
  }
  if (t === 'mine') {
    const m = await api('/content/mine/list');
    return `<h1>My submissions</h1>${table(['Kind', 'Title', 'Status', 'Reviewer feedback', ''], m.map(x => `<tr><td>${esc(x.kind)}</td><td>${esc(x.title)}</td><td>${tag(x.status)}</td><td>${esc(x.review_note)}</td>
    <td>${['Draft', 'Changes Requested', 'Rejected'].includes(x.status) ? `<button class="alt" data-act="edit" data-id="${x.id}">Edit</button> <button data-act="submit" data-type="content" data-id="${x.id}">Submit for review</button>` : ''}</td></tr>`))}`;
  }
  if (t === 'new') return contentForm(ST.edit);
  return '';
}

async function complaintList() {
  const f = ST.cf || '', c = await api('/staff/complaints' + (f ? '?status=' + encodeURIComponent(f) : ''));
  const sts = ['Received', 'Assigned', 'Acknowledged', 'In Progress', 'Awaiting Information', 'Resolution Proposed', 'Resolved', 'Closed', 'Escalated', 'Reopened', 'Rejected'];
  return `<h1>${ME.role === 'admin' ? 'All complaints' : 'Assigned cases'}</h1><form class="row" data-form="cfilter"><select name="status"><option value="">All statuses</option>${sts.map(s => `<option ${f === s ? 'selected' : ''}>${s}</option>`).join('')}</select><button>Filter</button></form>
  ${table(['Ref', 'Subject', 'Area', 'Status', 'Handled by', 'Age (h)', ''], c.map(x => `<tr><td>${esc(x.ref)}</td><td>${esc(x.subject)}</td><td>${esc(x.area)}</td><td>${tag(x.status)} ${x.overdue ? tag('Overdue', 1) : ''}</td><td>${esc(x.assigned_khalifa)}</td><td>${x.age_hours}</td><td><button class="alt" data-act="open-case" data-id="${x.id}">Open</button></td></tr>`))}`;
}

async function complaintDetail(id) {
  const c = await api('/staff/complaints/' + id);
  const ks = ME.role === 'admin' ? (await api('/public/khalifas?size=50')).items : [];
  return `<a href="#/dash/complaints" data-act="close-case">← All cases</a><h1>${esc(c.ref)}: ${esc(c.subject)}</h1><p>${tag(c.status)} ${c.overdue ? tag('Overdue', 1) : ''} ${esc(c.category)} · ${esc(c.area)} · Handled by <b>${esc(c.assigned_khalifa)}</b>${c.concerns_khalifa ? ' ' + tag('About a Khalifa: independent review', 1) : ''}</p>
  <p>${esc(c.description)}</p><p class="mu">Contact: ${esc(c.contact || 'none')}</p>
  <p class="mu">Received ${esc(dt(c.received))} · Assigned ${esc(dt(c.assigned))} · Acknowledged ${esc(dt(c.acknowledged))} · Resolved ${esc(dt(c.resolved))}</p>
  <h3>Messages</h3>${c.messages.map(m => `<div class="card">${tag(m.public ? 'Visible to complainant' : 'Internal note', !m.public)} <span class="mu">${esc(m.from)} · ${esc(dt(m.at))}</span><p>${esc(m.body)}</p></div>`).join('') || '<p class="mu">None.</p>'}
  <form class="f" data-form="cmsg" data-id="${c.id}">${field('Add message', '<textarea name="body" rows="3" required></textarea>')}<label><span><input type="checkbox" name="public"> Visible to the complainant (otherwise internal)</span></label><button>Send</button></form>
  <h3>Change status</h3>${c.next.length ? `<form class="f" data-form="cstatus" data-id="${c.id}">${field('New status', `<select name="status">${c.next.map(s => `<option>${s}</option>`).join('')}</select>`)}${field('Note (required for Escalated / Rejected)', '<input name="note">')}<button>Update status</button></form>` : '<p class="mu">No further changes available to you.</p>'}
  ${ks.length ? `<h3>Reassign</h3><form class="f" data-form="cassign" data-id="${c.id}">${field('Assign to', `<select name="khalifa_id"><option value="">Central desk / independent reviewer</option>${ks.map(k => `<option value="${k.id}">${esc(k.name)}</option>`).join('')}</select>`)}${field('Note', '<input name="note">')}<button>Reassign</button></form>` : ''}
  <h3>History</h3>${table(['Status', 'Note', 'When'], c.history.map(h => `<tr><td>${esc(h.status)}</td><td>${esc(h.note)}</td><td>${esc(dt(h.at))}</td></tr>`))}`;
}

function contentForm(e) {
  e = e || {}; const kinds = ROLE_KINDS[ME.role] || [], v = k => esc(e[k] ?? '');
  return `<h1>${e.id ? 'Edit' : 'New'} submission</h1><form class="f" data-form="content" data-id="${e.id || ''}">
  ${field('Type', `<select name="kind" id="kind" ${e.id ? 'disabled' : ''}>${kinds.map(k => `<option ${e.kind === k ? 'selected' : ''}>${k}</option>`).join('')}</select>`)}
  ${field('Title', `<input name="title" required value="${v('title')}">`)}${field('Author / performer', `<input name="author" value="${v('author')}">`)}${field('Description', `<textarea name="description" rows="3">${v('description')}</textarea>`)}
  <div data-k="article news">${field('Body', `<textarea name="body" rows="8">${v('body')}</textarea>`)}</div>${field('Category', `<input name="category" value="${v('category')}">`)}${field('Language', `<input name="language" value="${v('language')}">`)}
  <div data-k="book audio video">${field('Publication year', `<input name="year" type="number" value="${v('year')}">`)}${field('Rights / permission (required)', `<input name="rights" value="${v('rights')}">`)}${field('File (PDF, MP3/M4A/OGG/WAV, MP4/WEBM)', '<input name="file" type="file">')}</div>
  <div data-k="video">${field('Or external video link (https)', `<input name="external_url" value="${v('external_url')}">`)}</div>
  <div data-k="event">${field('Date and time', `<input name="event_date" type="datetime-local" value="${v('event_date').slice(0, 16)}">`)}${field('Public venue', `<input name="venue" value="${v('venue')}">`)}${field('District', `<input name="district" value="${v('district')}">`)}${field('Organizer', `<input name="organizer" value="${v('organizer')}">`)}</div>
  <div data-k="book audio video article news">${field('Cover image (optional)', '<input name="cover" type="file" accept=".jpg,.jpeg,.png,.webp">')}${field('Source', `<input name="source" value="${v('source')}">`)}</div>
  <div class="row"><button name="mode" value="save">Save draft</button><button class="gold" name="mode" value="submit">Save and submit for review</button></div></form>`;
}
function syncKinds() {
  const k = $('#kind'); if (!k) return;
  document.querySelectorAll('[data-k]').forEach(d => d.classList.toggle('hide', !d.dataset.k.split(' ').includes(k.value)));
}

// ------------------------------------------------------------------ router
function setNav() {
  const h = location.hash.slice(2).split(/[/?]/)[0];
  $('#nav').innerHTML = NAV.map(([p, l]) => `<a href="#/${p}" class="${h === p ? 'on' : ''}">${l}</a>`).join('');
  $('#auth').innerHTML = ME ? `<a class="btn gold" href="#/dash/home">${esc(ROLE_NAMES[ME.role])}</a> <button class="alt" data-act="logout">Logout</button>` : '<a class="btn gold" href="#/login">Login / Register</a>';
}
async function route() {
  const [path, query] = location.hash.slice(2).split('?'), parts = path.split('/'), params = new URLSearchParams(query || ''), k = parts[0];
  setNav(); const app = $('#app'); app.innerHTML = '<p class="mu">Loading…</p>';
  try {
    let h;
    if (!k) h = await home(); else if (KIND[k]) h = await listKind(k, params); else if (k === 'item') h = await item(parts[1]);
    else if (k === 'institutions') h = await institutions(params); else if (k === 'institution') h = await institution(parts[1]);
    else if (k === 'khalifas') h = await khalifas(params); else if (k === 'courses') h = await courses(params); else if (k === 'course') h = await course(parts[1]);
    else if (k === 'q') h = await searchPage(decodeURIComponent(parts[1] || ''), params); else if (k === 'complaint') h = await complaintForm();
    else if (k === 'track') h = trackForm(); else if (k === 'login') h = ME ? '<p>You are logged in.</p>' : loginForm(); else if (k === 'dash') { if (parts[2] === undefined && ST.edit && parts[1] !== 'new') ST.edit = null; h = await dash(parts[1]); }
    else if (k === 'about') h = '<h1>About & History</h1><p>A respectful heritage and education portal for Dargah Sharif, Pir Jo Goth, Sindh. Historical text is intentionally not included: verified, authorised source material is required before launch.</p>';
    else if (k === 'contact') h = '<h1>Contact</h1><p>Set the verified public contact in static/app.js before launch.</p>';
    else if (k === 'p') h = `<h1>${esc(parts[1])}</h1><p>Replace with the approved ${esc(parts[1])} text before launch.</p>`;
    else h = '<h1>Page not found</h1><a href="#/">Home</a>';
    app.innerHTML = h; syncKinds(); window.scrollTo(0, 0);
  } catch (e) {
    if (e.status === 401) { ME = null; CSRF = null; location.hash = '#/login'; return; }
    app.innerHTML = `<div class="note err">${esc(e.message)}</div><p><a href="#/">Back home</a></p>`;
  }
}

// ------------------------------------------------------------------ actions
const fd = f => Object.fromEntries([...new FormData(f).entries()].filter(([, v]) => typeof v === 'string'));
const num = v => (v === '' || v == null ? null : +v);
async function upload(purpose, input) {
  if (!input || !input.files || !input.files[0]) return null;
  const f = new FormData(); f.append('purpose', purpose); f.append('file', input.files[0]);
  return (await api('/files', {form: f})).id;
}
const FORMS = {
  async filter(f) { const d = fd(f), p = new URLSearchParams(d); location.hash = '#/' + f.dataset.route + '?' + p; },
  async search(f) { const d = fd(f); location.hash = `#/q/${encodeURIComponent(d.q)}?type=${d.type || ''}`; },
  async login(f) { const r = await api('/auth/login', {json: fd(f)}); ME = r.user; CSRF = r.csrf; location.hash = '#/dash/home'; },
  async access(f) { const r = await api('/access-requests', {json: fd(f)}); f.reset(); flash(r.message); },
  async complaint(f) {
    const d = fd(f), r = await api('/complaints', {json: {area_id: num(d.area_id), khalifa_id: num(d.khalifa_id), concerns_khalifa: !!d.concerns_khalifa, subject: d.subject, category: d.category, description: d.description, contact: d.contact || '', consent: !!d.consent}});
    $('#receipt').innerHTML = `<div class="note"><b>Receipt</b><br>Reference: <b>${esc(r.reference)}</b><br>Secret code: <b>${esc(r.secret)}</b><br>Submitted: ${esc(dt(r.submitted_at))}<br>${esc(r.note)}</div>`; f.reset();
  },
  async track(f) {
    const r = await api('/complaints/track', {json: fd(f)});
    $('#tres').innerHTML = `<div class="card"><h3>${esc(r.reference)}</h3><p>Status: ${tag(r.status)}<br>Submitted: ${esc(dt(r.submitted_at))} · Updated: ${esc(dt(r.updated_at))}<br>Handled by: ${esc(r.handled_by)}</p><h4>Responses</h4>${r.messages.map(m => `<p>• <b>${esc(m.from)}:</b> ${esc(m.body)} <span class="mu">${esc(dt(m.at))}</span></p>`).join('') || '<p class="mu">No responses yet.</p>'}
    <form class="f" data-form="treply"><input type="hidden" name="reference" value="${esc(r.reference)}"><input type="hidden" name="secret" value="${esc(fd(f).secret)}">${field('Reply', '<textarea name="body" required></textarea>')}<button>Send reply</button></form></div>`;
  },
  async treply(f) { await api('/complaints/track/reply', {json: fd(f)}); flash('Reply sent.'); f.reset(); },
  async profile(f) { const r = await api('/auth/me', {method: 'PATCH', json: fd(f)}); ME = r; flash('Profile saved.'); },
  async newarea(f) { await api('/admin/areas', {json: fd(f)}); flash('Area added.'); await route(); },
  async newkhalifa(f) { const d = fd(f); await api('/admin/khalifas', {json: {...d, area_id: num(d.area_id)}}); flash('Khalifa added. They now appear in all dropdowns.'); await route(); },
  async chpw(f) { await api('/auth/change-password', {json: fd(f)}); f.reset(); flash('Password changed.'); },
  async newuser(f) { const d = fd(f), r = await api('/admin/users', {json: {...d, institution_id: num(d.institution_id), khalifa_id: num(d.khalifa_id)}}); flash(`User created. Temporary password (shown once): ${r.temporary_password}`); await route(); },
  async studentq(f) { ST.sq = fd(f).q; await route(); },
  async idq(f) { ST.iq = fd(f).q; await route(); },
  async newstudent(f) { await api('/students', {json: {...fd(f), institution_id: ME.institution_id}}); flash('Student added.'); await route(); },
  async newinst(f) { const d = fd(f); await api('/institutions', {json: {...d, khalifa_id: num(d.khalifa_id)}}); flash('Draft saved. Submit it for review from the list.'); await route(); },
  async newcourse(f) { await api('/courses', {json: {...fd(f), institution_id: ME.institution_id}}); flash('Draft saved.'); await route(); },
  async newid(f) {
    const d = fd(f), file_id = await upload('id_document', f.querySelector('[name=file]'));
    const r = await api('/ids', {json: {id_type: d.id_type, holder_name: d.holder_name, sensitive_number: d.sensitive_number, institution_id: num(d.institution_id), issued_on: d.issued_on, expires_on: d.expires_on, file_id}});
    flash('Saved as ' + r.ref); await route();
  },
  async cfilter(f) { ST.cf = fd(f).status; await route(); },
  async cmsg(f) { const d = fd(f); await api(`/staff/complaints/${f.dataset.id}/message`, {json: {body: d.body, public: !!d.public}}); await route(); },
  async cstatus(f) { await api(`/staff/complaints/${f.dataset.id}/status`, {json: fd(f)}); await route(); },
  async cassign(f) { const d = fd(f); await api(`/staff/complaints/${f.dataset.id}/assign`, {json: {khalifa_id: num(d.khalifa_id), note: d.note}}); await route(); },
  async content(f, ev) {
    const d = fd(f), id = f.dataset.id, kind = id ? ST.edit.kind : d.kind;
    const file_id = await upload(kind, f.querySelector('[name=file]')), cover_file_id = await upload('cover', f.querySelector('[name=cover]'));
    const b = {kind, title: d.title, author: d.author || '', description: d.description || '', body: d.body || '', category: d.category || '', language: d.language || '', year: num(d.year), venue: d.venue || '', district: d.district || '', organizer: d.organizer || '', source: d.source || '', rights: d.rights || '', external_url: d.external_url || '', event_date: d.event_date || null,
      file_id: file_id ?? (id ? ST.edit.file_id : null), cover_file_id: cover_file_id ?? (id ? ST.edit.cover_file_id : null)};
    const saved = id ? await api('/content/' + id, {method: 'PUT', json: b}) : await api('/content', {json: b});
    if (ev.submitter && ev.submitter.value === 'submit') { await api('/submit/content/' + saved.id, {method: 'POST'}); flash('Submitted for review.'); } else flash('Draft saved.');
    ST.edit = null; location.hash = '#/dash/mine';
  },
};
document.addEventListener('submit', async ev => {
  const f = ev.target.closest('form[data-form]'); if (!f) { if (ev.target.id === 'gs') { ev.preventDefault(); location.hash = '#/q/' + encodeURIComponent($('#q').value); } return; }
  ev.preventDefault();
  try { await FORMS[f.dataset.form](f, ev); } catch (e) { flash(e.message, true); }
});
document.addEventListener('change', async ev => {
  if (ev.target.id === 'kind') syncKinds();
  if (ev.target.id === 'ca') {
    const a = (ST.areas || []).find(x => x.id === +ev.target.value);
    $('#ck').innerHTML = '<option value="">Central desk (no Khalifa listed)</option>' + (a ? a.khalifas.map(k => `<option value="${k.id}">${esc(k.name)}</option>`).join('') : '');
  }
});
document.addEventListener('click', async ev => {
  const b = ev.target.closest('[data-act]'); if (!b) return; const a = b.dataset.act, D = b.dataset;
  try {
    if (a === 'logout') { await api('/auth/logout', {method: 'POST'}); ME = null; CSRF = null; location.hash = '#/'; await route(); }
    else if (a === 'review') {
      let reason = ''; if (D.action !== 'approve') { reason = prompt(I18N.t('Reason (required):')); if (!reason) return; }
      await api('/admin/review', {json: {type: D.type, id: +D.id, action: D.action, reason}}); await route();
    } else if (a === 'detail') { const d = await api(`/admin/queue/${D.type}/${D.id}`); $('#detail').innerHTML = `<div class="card"><h3>Details</h3>${table(['Field', 'Value'], Object.entries(d.record).filter(([, v]) => v !== '' && v !== null).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`))}${d.pending_changes ? '<h4>Proposed changes</h4><p>' + esc(JSON.stringify(d.pending_changes)) + '</p>' : ''}<h4>Review history</h4>${d.history.map(h => `<div>${esc(h.action)} ${esc(h.reason)} <span class="mu">${esc(dt(h.at))}</span></div>`).join('') || '<p class="mu">None.</p>'}</div>`; }
    else if (a === 'submit') { await api(`/submit/${D.type}/${D.id}`, {method: 'POST'}); flash('Submitted for review.'); await route(); }
    else if (a === 'edit') { const m = await api('/content/mine/list'); ST.edit = m.find(x => x.id === +D.id); location.hash = '#/dash/new'; await route(); }
    else if (a === 'open-case') { ST.case = +D.id; await route(); }
    else if (a === 'close-case') { ST.case = null; }
    else if (a === 'user-status') { await api('/admin/users/' + D.id, {method: 'PATCH', json: {status: D.status}}); await route(); }
    else if (a === 'user-reset') { if (confirm(I18N.t('Reset this user\'s password?'))) { const r = await api(`/admin/users/${D.id}/reset-password`, {method: 'POST'}); flash('Temporary password (shown once): ' + r.temporary_password); } }
    else if (a === 'access') {
      if (D.ok) { const u = prompt(I18N.t('Username for the new account:')); if (!u) return; const iid = prompt(I18N.t('Institution ID (teachers/madrasa admins, else leave blank):')), kid = prompt(I18N.t('Khalifa ID (khalifa users, else blank):'));
        const r = await api(`/admin/access-requests/${D.id}/decide`, {json: {approve: true, username: u, institution_id: num(iid), khalifa_id: num(kid)}}); await route(); flash('Approved. Temporary password (shown once): ' + r.temporary_password); }
      else { await api(`/admin/access-requests/${D.id}/decide`, {json: {approve: false}}); await route(); }
    } else if (a === 'student-toggle') { await api('/students/' + D.id, {method: 'PATCH', json: {active: D.active === '1'}}); await route(); }
    else if (a === 'read-notes') { await api('/me/notifications/read', {method: 'POST'}); await route(); }
  } catch (e) { flash(e.message, true); }
});
window.addEventListener('hashchange', () => { if (!location.hash.startsWith('#/dash/complaints')) ST.case = null; route(); });
(async () => { try { const r = await api('/auth/me'); ME = r.user; CSRF = r.csrf || null; } catch (e) { /* offline */ } route(); })();
