import { esc, enc, icon, brand, items, openDecision, originPath, empty, btn } from './ui.js';
import { navigation, welcome, shell, noCompanies, noProjects } from './layout.js';
import { pages, filterRuns, meetingResults, searchResults } from './views.js';
import { makeDialog, dialogMarkup } from './dialogs.js';

const app = document.querySelector('#app'),
  modal = document.querySelector('#modal'),
  notice = document.querySelector('#notice');
const s = {
  session: null,
  companies: [],
  projects: [],
  company: '',
  project: '',
  view: 'overview',
  run: '',
  w: null,
  detail: null,
  navOpen: false,
  decisionCount: 0,
};
let generation = 0,
  dialog = null,
  sending = false,
  loading = false,
  notifyTimer = null,
  background = false,
  lastContent = '';
class ApiError extends Error {
  constructor(code, message) {
    super(message);
    this.code = code;
  }
}
async function api(url, { method = 'GET', payload, anonymous = false } = {}) {
  const headers = { Accept: 'application/json' };
  if (payload !== undefined) headers['Content-Type'] = 'application/json';
  if (method !== 'GET' && !anonymous && s.session?.csrf_token)
    headers['X-CSRF-Token'] = s.session.csrf_token;
  let response;
  try {
    response = await fetch(location.pathname.startsWith('/factory/') ? '/factory' + url : url, {
      method,
      headers,
      credentials: 'same-origin',
      cache: 'no-store',
      body: payload !== undefined ? JSON.stringify(payload) : undefined,
    });
  } catch {
    throw new ApiError(0, 'Cannot reach the factory. Check your connection and try again.');
  }
  if (!response.ok) {
    let message = 'The request failed (' + response.status + ').';
    try {
      const d = await response.json();
      if (typeof d.detail === 'string') message = d.detail;
      else if (Array.isArray(d.detail))
        message = d.detail
          .map((x) => [x.loc?.slice(-1)[0], x.msg].filter(Boolean).join(' — '))
          .join('. ');
    } catch {}
    throw new ApiError(response.status, message);
  }
  return response.headers.get('content-type')?.includes('application/json') ? response.json() : {};
}
function readRoute() {
  if (!location.hash.startsWith('#/')) return {};
  try {
    const [company, project, view, run, decision] = location.hash
      .slice(2)
      .split('/')
      .map(decodeURIComponent);
    return { company, project, view, run, decision };
  } catch {
    return {};
  }
}
function nav(company, project, view = 'overview', run = '') {
  const hash = originPath(company, project, view, run);
  if (hash === location.hash) load();
  else location.hash = hash;
}
function notify(message) {
  clearTimeout(notifyTimer);
  notice.className = 'notice';
  notice.textContent = message;
  notifyTimer = setTimeout(() => {
    notice.className = '';
    notice.textContent = '';
  }, 4800);
}
function discardWorkspace() {
  s.w = null;
  s.detail = null;
  s.decisionCount = 0;
  s.navOpen = false;
  s.project = '';
  s.company = '';
}
function render(body, { focus = false } = {}) {
  const html = !s.session?.user ? welcome(s.session || {}) : shell(s, body);
  if (html !== lastContent) {
    const active = document.activeElement,
      focusedInside = app.contains(active);
    const selector =
      focusedInside && active.dataset.action
        ? '[data-action="' +
          CSS.escape(active.dataset.action) +
          '"][data-id="' +
          CSS.escape(active.dataset.id || '') +
          '"]'
        : null;
    app.innerHTML = html;
    lastContent = html;
    if (focus) document.getElementById('main')?.focus({ preventScroll: true });
    else if (selector) app.querySelector(selector)?.focus({ preventScroll: true });
  }
  if (s.w?.project?.retired) {
    const writable = new Set([
      'provision',
      'product-data',
      'initiative',
      'routine',
      'run-routine',
      'meeting',
      'knowledge-refresh',
      'department',
      'role',
      'role-answer',
      'delegate',
      'correction',
      'company-limit',
      'statement',
      'release',
      'restore-release',
      'subtask',
      'subtree',
      'task-complete',
      'task-reviewer',
      'resume',
    ]);
    app.querySelectorAll('button[data-action]').forEach((button) => {
      if (writable.has(button.dataset.action)) {
        button.disabled = true;
        button.title = 'This project is retired.';
      }
    });
  }
  app.setAttribute('aria-busy', 'false');
  const title =
    s.view === 'initiative'
      ? s.detail?.title || 'Initiative'
      : navigation.find(([key]) => key === s.view)?.[1];
  document.title = [
    s.session?.user ? title : 'Sign in',
    s.projects.find((p) => p.id === s.project)?.name,
    'Darkroom Factory',
  ]
    .filter(Boolean)
    .join(' · ');
}
function showError(err) {
  const retry = btn('Try again', 'refresh', { sym: 'arrows-clockwise' });
  const html = empty('Could not open this workspace', err.message, 'warning', retry);
  if (!s.session?.user) {
    app.innerHTML =
      '<main id="main" class="startup" tabindex="-1">' +
      brand() +
      '<div class="panel">' +
      html +
      '</div></main>';
    lastContent = '';
  } else render(html);
  app.setAttribute('aria-busy', 'false');
}
function paint(opt) {
  if (!s.companies.length) {
    render(noCompanies(s), opt);
    return;
  }
  if (!s.projects.length) {
    render(noProjects(s), opt);
    return;
  }
  if (!s.w) {
    render(
      '<div class="processing" role="status">' + icon('clock') + 'Opening workspace…</div>',
      opt,
    );
    return;
  }
  render((pages[s.view] || pages.overview)(s), opt);
}
async function load({ preserve = false, forceFocus = false } = {}) {
  const g = ++generation;
  loading = true;
  const requested = readRoute(),
    same = s.company === requested.company && s.project === requested.project;
  // Remove the previous company's data before awaiting any request for a new one.
  if (!same || !preserve) {
    discardWorkspace();
    s.projects = [];
    s.view = requested.view || 'overview';
    s.run = requested.run || '';
    s.linkedDecision = requested.decision || '';
    app.innerHTML =
      '<main class="startup" id="main" tabindex="-1">' +
      brand() +
      '<p>Opening workspace…</p></main>';
    app.setAttribute('aria-busy', 'true');
    lastContent = '';
  }
  try {
    const session = await api('/api/session');
    if (g !== generation) return;
    s.session = session;
    if (!session.user) {
      discardWorkspace();
      s.companies = [];
      s.projects = [];
      render('');
      return;
    }
    const companies = items(await api('/api/companies'), 'companies');
    if (g !== generation) return;
    s.companies = companies;
    const company =
      companies.find((c) => c.id === requested.company) ||
      (!requested.company ? companies[0] : null);
    if (!company && requested.company)
      throw new ApiError(
        404,
        'This company is unavailable to the current account. Choose another company in the sidebar.',
      );
    s.company = company?.id || '';
    s.canManageCompany = company?.role === 'owner';
    if (!company) {
      s.projects = [];
      paint();
      return;
    }
    const projects = items(
      await api('/api/companies/' + enc(company.id) + '/projects'),
      'projects',
    );
    if (g !== generation) return;
    s.projects = projects;
    const project =
      projects.find((p) => p.id === requested.project) || (!requested.project ? projects[0] : null);
    if (!project && requested.project)
      throw new ApiError(
        404,
        'This project is unavailable to the current account. Choose another project in the sidebar.',
      );
    s.project = project?.id || '';
    s.canManageProject = project?.role === 'owner' || s.canManageCompany;
    if (!project) {
      s.w = null;
      paint();
      return;
    }
    s.view = Object.hasOwn(pages, requested.view) ? requested.view : 'overview';
    s.run = requested.run || '';
    s.linkedDecision = requested.decision || '';
    if (s.view === 'initiative' && !s.run) s.view = 'initiatives';
    const base = '/api/projects/' + enc(project.id);
    const [workspace, detail] = await Promise.all([
      api(base + '/workspace'),
      s.view === 'initiative' ? api(base + '/initiatives/' + enc(s.run)) : Promise.resolve(null),
    ]);
    if (g !== generation) return;
    s.w = workspace;
    s.detail = detail;
    s.decisionCount =
      items(workspace.decisions).filter(openDecision).length +
      items(workspace.role_proposals).filter(
        (p) => p.status === 'awaiting_owner' && p.owner === s.session.user.id,
      ).length;
    const canonical =
      originPath(s.company, s.project, s.view, s.run) +
      (s.view === 'initiative' && s.linkedDecision ? '/' + enc(s.linkedDecision) : '');
    if (canonical !== location.hash) history.replaceState(null, '', canonical);
    if (!preserve || !same || !modal.open) paint({ focus: forceFocus });
  } catch (err) {
    if (g !== generation) return;
    if (err.code === 401) {
      discardWorkspace();
      s.session = null;
      s.companies = [];
      s.projects = [];
      closeDialog();
      s.session = await api('/api/session').catch(() => ({ user: null, login_url: null }));
      render('');
    } else if (err.code === 403 || err.code === 404 || !preserve || !same) {
      if (err.code === 403 || err.code === 404) {
        closeDialog();
        discardWorkspace();
        s.projects = [];
        s.canManageProject = s.canManageCompany = false;
      }
      s.w = null;
      s.detail = null;
      s.decisionCount = 0;
      showError(err);
    } else notify(err.message);
  } finally {
    if (g === generation) loading = false;
  }
}
async function backgroundRefresh() {
  if (
    background ||
    loading ||
    sending ||
    modal.open ||
    document.hidden ||
    !s.session?.user ||
    !s.project ||
    s.navOpen
  )
    return;
  const userEditing =
    app.contains(document.activeElement) &&
    /INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName);
  if (userEditing) return;
  background = true;
  try {
    await load({ preserve: true });
  } finally {
    background = false;
  }
}
function closeDialog() {
  if (modal.open) modal.close();
  dialog = null;
  modal.innerHTML = '';
}
function showDialog(action, id = '', kind = '') {
  if (sending) return;
  try {
    const def = makeDialog(s, action, id, kind);
    dialog = { ...def, company: s.company, project: s.project, action };
    modal.setAttribute('aria-labelledby', 'dialog-title');
    modal.innerHTML = dialogMarkup(dialog);
    modal.showModal();
    (modal.querySelector('[name]') || modal.querySelector('button[type="submit"]'))?.focus();
  } catch (err) {
    notify(err.message);
  }
}
modal.addEventListener('cancel', (e) => {
  if (sending) e.preventDefault();
  else closeDialog();
});
modal.addEventListener('click', (e) => {
  if (e.target === modal && !sending && e.clientX !== 0) {
    const b = modal.getBoundingClientRect();
    if (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom)
      closeDialog();
  }
});
modal.addEventListener('change', async (e) => {
  if (e.target.name === 'audience') {
    modal.querySelector('[data-restricted]').hidden = e.target.value !== 'restricted';
    return;
  }
  if (e.target.name !== 'attachment') return;
  const file = e.target.files?.[0],
    slot = modal.querySelector('.form-status');
  if (!file) return;
  if (!/\.(md|txt)$/i.test(file.name) || file.size > 500000) {
    slot.textContent = 'Choose a .txt or .md file smaller than 500 KB.';
    e.target.value = '';
    return;
  }
  const current = dialog;
  try {
    const value = await file.text();
    if (current !== dialog) return;
    const target = modal.querySelector('[name="text"]');
    if (target) {
      target.value = value;
      slot.textContent = '';
    }
  } catch {
    slot.textContent = 'Could not read this file. You can paste the transcript instead.';
  }
});
modal.addEventListener('submit', async (e) => {
  e.preventDefault();
  if (sending || !dialog) return;
  const current = dialog,
    form = e.target;
  if (current.company !== s.company || current.project !== s.project) {
    closeDialog();
    notify('The workspace changed. Reopen the action in the intended project.');
    return;
  }
  const raw = new FormData(form),
    values = Object.fromEntries(raw);
  const slot = form.querySelector('.form-status');
  const submit = form.querySelector('[type="submit"]');
  try {
    const alternate = e.submitter?.value === 'alternate';
    const spec = current.prepare(values, raw, alternate);
    sending = true;
    submit.disabled = true;
    slot.textContent = 'Saving…';
    const out = await api(spec.url, spec);
    closeDialog();
    if (alternate && current.action === 'initiative') {
      if (s.view === 'initiatives') await load();
      else nav(s.company, s.project, 'initiatives');
    } else if (current.next === 'company') nav(out.id, '');
    else if (current.next === 'project') nav(s.company, out.id);
    else if (current.next === 'initiative') nav(s.company, s.project, 'initiative', out.id);
    else await load({ preserve: true });
    notify(alternate ? 'Private draft saved.' : current.message || 'Saved.');
  } catch (err) {
    slot.className = 'form-status error-box';
    slot.textContent = err.message;
    submit.disabled = false;
    if (err.code === 401) {
      closeDialog();
      await load();
    }
  } finally {
    sending = false;
  }
});
document.addEventListener('click', async (e) => {
  if (e.target.closest?.('.skip')) {
    e.preventDefault();
    document.getElementById('main')?.focus();
    return;
  }
  const a = e.target.closest?.('[data-action]');
  if (!a) return;
  const action = a.dataset.action;
  if (action === 'close') {
    if (!sending) closeDialog();
    return;
  }
  if (action === 'refresh') {
    await load({ preserve: true });
    return;
  }
  if (action === 'menu') {
    s.navOpen = !s.navOpen;
    if (s.w) paint();
    else if (s.session?.user) paint();
    return;
  }
  if (action === 'logout') {
    if (sending) return;
    try {
      sending = true;
      await api('/auth/logout', { method: 'POST' });
      history.replaceState(null, '', location.pathname);
      location.reload();
    } catch (err) {
      notify(err.message);
      sending = false;
    }
    return;
  }
  showDialog(action, a.dataset.id, a.dataset.kind);
});
document.addEventListener('submit', async (e) => {
  if (!['knowledge-search', 'activity-search'].includes(e.target.id)) return;
  e.preventDefault();
  const form = e.target,
    project = s.project,
    target = document.getElementById(
      form.id === 'activity-search' ? 'activity-results' : 'knowledge-results',
    ),
    query = new FormData(form).get('query').trim();
  target.textContent = 'Searching…';
  try {
    const rows = await api(
      '/api/projects/' +
        enc(project) +
        (form.id === 'activity-search' ? '/search?q=' : '/knowledge/context?q=') +
        enc(query) +
        (form.id === 'activity-search' ? '' : '&limit=12'),
    );
    if (target.isConnected && s.project === project)
      target.innerHTML =
        form.id === 'activity-search' ? searchResults(s, rows) : meetingResults(items(rows));
  } catch (error) {
    if (target.isConnected) target.textContent = error.message;
  }
});
document.addEventListener('input', (e) => {
  if (e.target.id === 'filter-runs' && s.w) {
    const target = document.getElementById('run-results');
    if (target) target.innerHTML = filterRuns(s, e.target.value);
  }
});
document.addEventListener('change', (e) => {
  const which = e.target.dataset.switch;
  if (!which) return;
  const val = e.target.value;
  if (val === '@new') {
    e.target.value = which === 'company' ? s.company : s.project;
    showDialog(which);
    return;
  }
  if (which === 'company') nav(val, '');
  else nav(s.company, val);
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && s.navOpen) {
    s.navOpen = false;
    paint();
  }
});
window.addEventListener('hashchange', async () => {
  closeDialog();
  if (await exchangeTicket()) return;
  load({ forceFocus: true });
});
window.addEventListener('focus', backgroundRefresh);
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) backgroundRefresh();
});
async function exchangeTicket() {
  if (location.hash.startsWith('#ticket=')) {
    const token = new URLSearchParams(location.hash.slice(1)).get('ticket');
    history.replaceState(null, '', location.pathname + location.search);
    try {
      await api('/auth/ticket', { method: 'POST', payload: { token }, anonymous: true });
      location.replace(location.pathname);
      return true;
    } catch {
      notify(
        'This access link has expired or was already used. Ask the operator for a fresh link.',
      );
    }
  }
  return false;
}
async function start() {
  if (await exchangeTicket()) return;
  await load();
  // Refreshes only the current account's state. Polling never starts an agent run.
  setInterval(backgroundRefresh, 12000);
}
start();
