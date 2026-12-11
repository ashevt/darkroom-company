export function esc(value) {
  return String(value ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
}
export const enc = encodeURIComponent;
export const icon = (name) => '<i aria-hidden="true" class="i i-' + esc(name) + '"></i>';
export const glyph = (name, type = '') =>
  '<span class="role-tile ' + esc(type) + '">' + icon(name) + '</span>';
export const brand = () =>
  '<div class="brand"><span class="logo" aria-hidden="true"></span><span>Darkroom Factory</span></div>';
export const items = (value, key) =>
  Array.isArray(value) ? value : Array.isArray(value?.[key]) ? value[key] : [];
export const human = (v) =>
  String(v || '')
    .replace(/[_-]+/g, ' ')
    .replace(/^./, (c) => c.toUpperCase());
export const usd = (value) =>
  value == null || value === '' || !Number.isFinite(Number(value))
    ? '—'
    : new Intl.NumberFormat('en-US', {
        style: 'currency',
        currency: 'USD',
        minimumFractionDigits: 2,
        maximumFractionDigits:
          Math.abs(Number(value)) > 0 && Math.abs(Number(value)) < 0.01 ? 6 : 2,
      }).format(Number(value));
export function dateText(value) {
  if (!value) return '';
  const date = new Date(typeof value === 'number' && value < 1e12 ? value * 1000 : value);
  return isNaN(date.getTime())
    ? ''
    : date.toLocaleString(undefined, {
        month: 'short',
        day: 'numeric',
        hour: 'numeric',
        minute: '2-digit',
      });
}
export function safeUrl(value) {
  if (!value) return '';
  try {
    const url = new URL(value, location.origin);
    if (location.pathname.startsWith('/factory/') && url.origin === location.origin) {
      if (url.pathname.startsWith('/api/projects/') || (url.pathname === '/' && url.hash.startsWith('#/'))) {
        url.pathname = '/factory' + url.pathname;
      }
    }
    return ['https:', 'http:'].includes(url.protocol) && !url.username && !url.password
      ? url.href
      : '';
  } catch {
    return '';
  }
}
export function external(label, url) {
  const href = safeUrl(url);
  return href
    ? '<a class="resource-url" href="' +
        esc(href) +
        '" target="_blank" rel="noopener noreferrer">' +
        esc(label) +
        ' ' +
        icon('arrow-up-right') +
        '</a>'
    : '';
}
export function citedSources(d) {
  const sources = items(d.sources);
  if (!sources.length) return '';
  return (
    '<div class="padt"><strong>Sources cited</strong><ul>' +
    sources
      .map(
        (m) =>
          '<li>' +
          (external(m.title || 'Meeting source', m.source_url || m.card_url) ||
            esc(m.title || 'Meeting source')) +
          (m.cited_at ? ' · ' + esc(dateText(m.cited_at)) : '') +
          '</li>',
      )
      .join('') +
    '</ul></div>'
  );
}
export function btn(
  label,
  action,
  { primary = false, id = '', kind = '', sym = '', small = false, danger = false } = {},
) {
  return (
    '<button type="button" class="btn' +
    (primary ? ' primary' : '') +
    (small ? ' small' : '') +
    (danger ? ' danger' : '') +
    '" data-action="' +
    esc(action) +
    '" data-id="' +
    esc(id) +
    '" data-kind="' +
    esc(kind) +
    '">' +
    (sym ? icon(sym) : '') +
    esc(label) +
    '</button>'
  );
}
export function status(value) {
  if (!value) return '';
  const raw = String(value).toLowerCase();
  const groups = {
    good: [
      'ready',
      'available',
      'completed',
      'approved',
      'accepted',
      'verified',
      'connected',
      'healthy',
      'answered',
      'published',
      'done',
    ],
    warn: [
      'awaiting_decision',
      'pending',
      'waiting',
      'blocked',
      'waiting_retry',
      'partial',
      'setup_required',
      'pending_review',
      'unverified',
      'not_configured',
      'needs_access',
    ],
    live: [
      'queued',
      'working',
      'in_progress',
      'review',
      'acceptance',
      'running',
      'discovery',
      'development',
    ],
    bad: ['stopped', 'failed', 'rejected', 'unreachable', 'error', 'revoked'],
  };
  const tone = Object.keys(groups).find((k) => groups[k].includes(raw)) || '';
  return '<span class="badge ' + tone + '">' + esc(human(raw)) + '</span>';
}
export function panel(title, body, { action = '', sym = '', className = '', padded = false } = {}) {
  return (
    '<section class="panel ' +
    className +
    '"><div class="card-head"><h2>' +
    (sym ? icon(sym) : '') +
    esc(title) +
    '</h2>' +
    action +
    '</div>' +
    (padded ? '<div class="card-body">' + body + '</div>' : body) +
    '</section>'
  );
}
export function empty(title, description, sym = 'stack', action = '') {
  return (
    '<div class="empty">' +
    icon(sym) +
    '<h3>' +
    esc(title) +
    '</h3>' +
    (description ? '<p>' + esc(description) + '</p>' : '') +
    (action ? '<div class="buttons">' + action + '</div>' : '') +
    '</div>'
  );
}
export const heading = (title, summary = '', action = '') =>
  '<header class="head"><div><h1>' +
  esc(title) +
  '</h1>' +
  (summary ? '<p>' + esc(summary) + '</p>' : '') +
  '</div>' +
  action +
  '</header>';
export const metric = (label, value, sym) =>
  '<div class="metric"><span class="metric-label">' +
  icon(sym) +
  esc(label) +
  '</span><strong class="num">' +
  esc(value) +
  '</strong></div>';
export const facts = (rows) =>
  '<dl class="facts">' +
  rows
    .filter(([, v]) => v != null && v !== '')
    .map(([k, v]) => '<dt>' + esc(k) + '</dt><dd>' + esc(v) + '</dd>')
    .join('') +
  '</dl>';
export function textValue(data) {
  if (data == null) return '';
  if (Array.isArray(data)) return data.map(textValue).filter(Boolean).join('\n');
  if (typeof data === 'object')
    return Object.entries(data)
      .filter(([, v]) => v != null && v !== '')
      .map(([k, v]) => human(k) + ' — ' + textValue(v))
      .join('\n');
  return String(data);
}
export const block = (title, val) =>
  val != null && val !== '' && textValue(val)
    ? '<div class="block">' +
      (title ? '<h3>' + esc(title) + '</h3>' : '') +
      '<div class="pre">' +
      esc(textValue(val)) +
      '</div></div>'
    : '';
export function scopeSummary(scope) {
  if (!scope || typeof scope !== 'object') return '';
  const example = scope.example;
  const check =
    example && typeof example === 'object'
      ? block('Given', example.given) +
        block('When', example.when) +
        block('Then', example.then) +
        block('Expected value', example.expected) +
        block('Reference', example.reference)
      : block('Example', example);
  return (
    block('Agreed outcome', scope.outcome) +
    block('For whom', scope.user) +
    block('Conditions', scope.conditions) +
    block('Out of scope', scope.exclusions) +
    check
  );
}
export const roleName = (a) => a.name || human(a.role) || 'Agent';
export function agentType(a) {
  const name = (a.role || a.name || '').toLowerCase();
  if (/review/.test(name)) return ['shield-check', 'reviewer'];
  if (/developer|engineer/.test(name)) return ['code', 'developer'];
  if (/pm|product/.test(name)) return ['clipboard-text', 'pm'];
  return ['robot', ''];
}
export function originPath(company, project, section = 'overview', id = '') {
  return '#/' + [company, project, section, id].map((v) => enc(v || '')).join('/');
}
export const activeRun = (r) =>
  ['queued', 'working', 'waiting_retry', 'running', 'in_progress'].includes(r.status);
export const openDecision = (d) =>
  d.status === 'open' || d.status === 'pending' || d.status === 'awaiting_decision';

export function restorableReleases(resources) {
  const current = items(resources).find((r) => r.key === 'production');
  const entries = items(resources).find((r) => r.key === 'release_history')?.entries || [];
  if (current?.status !== 'ready' || !current.revision) return [];
  const seen = new Set([current.revision]);
  return entries.filter((record) => {
    if (
      record.status !== 'ready' ||
      record.environment !== 'production' ||
      !/^[a-f0-9]{40}$/.test(record.revision) ||
      seen.has(record.revision)
    )
      return false;
    seen.add(record.revision);
    return true;
  });
}
