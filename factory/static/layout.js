import { esc, icon, brand, heading, panel, empty, btn, originPath, glyph } from './ui.js';
export const navigation = [
  ['overview', 'Overview', 'squares-four'],
  ['initiatives', 'Initiatives', 'stack'],
  ['decisions', 'Decisions', 'git-pull-request'],
  ['activity', 'Activity', 'pulse'],
  ['team', 'Team', 'users-three'],
  ['resources', 'Resources', 'hard-drives'],
  ['knowledge', 'Knowledge', 'book-open'],
  ['routines', 'Routines', 'repeat'],
  ['budget', 'Budget', 'wallet'],
];
function pick(which, caption, values, selected, add) {
  const id = 'context-' + which;
  return (
    '<div class="context-control"><label class="pick-label" for="' +
    id +
    '">' +
    caption +
    '</label><div class="select-wrap"><select id="' +
    id +
    '" data-switch="' +
    which +
    '">' +
    (!values.length ? '<option value="">Choose ' + which + '</option>' : '') +
    values
      .map(
        (v) =>
          '<option value="' +
          esc(v.id) +
          '"' +
          (v.id === selected ? ' selected' : '') +
          '>' +
          esc(v.name) +
          '</option>',
      )
      .join('') +
    (add ? '<option value="@new">+ Create ' + which + '</option>' : '') +
    '</select>' +
    icon('caret-down') +
    '</div></div>'
  );
}
export function welcome(session) {
  const login = session.login_url;
  const href = login && (login === '/auth/login' || login.startsWith('/auth/login?')) ? login : '';
  const sign = href
    ? '<a class="btn primary" href="' +
      esc(href) +
      '">' +
      icon('google-logo') +
      'Continue with Google</a>'
    : '<div class="error-box">Google sign-in is unavailable. Contact the factory operator for an access link.</div>';
  const flow = [
    ['clipboard-text', 'Product Manager', 'Agree on scope and a checkable example.'],
    ['code', 'Developer', 'Implement the change and ship a preview.'],
    ['shield-check', 'Reviewer', 'Verify the exact revision before acceptance.'],
  ];
  return (
    '<main id="main" tabindex="-1" class="gate"><section class="gate-main">' +
    brand() +
    '<div class="gate-body"><h1>Sign in to your workspace</h1><p>Use the Google account on your invitation to access your companies, project teams and previews.</p><div class="buttons">' +
    sign +
    '</div></div><div class="gate-footer">' +
    icon('lock-simple') +
    ' Invitation-only workspace</div></section><section class="workflow" aria-label="Delivery workflow"><h2>Delivery workflow</h2>' +
    flow
      .map(
        ([sym, note, desc]) =>
          '<div class="flow-step">' +
          glyph(sym) +
          '<div><strong>' +
          note +
          '</strong><small>' +
          desc +
          '</small></div></div>',
      )
      .join('') +
    '</section></main>'
  );
}
export function shell(s, body) {
  const u = s.session.user,
    c = s.companies.find((x) => x.id === s.company),
    p = s.projects.find((x) => x.id === s.project),
    selected = s.view === 'initiative' ? 'initiatives' : s.view;
  const nav = ([key, label, sym]) =>
    '<li><a href="' +
    esc(originPath(s.company, s.project, key)) +
    '" class="nav-link"' +
    (key === selected ? ' aria-current="page"' : '') +
    '>' +
    icon(sym) +
    label +
    (key === 'decisions' && s.decisionCount
      ? '<span class="nav-count">' + s.decisionCount + '</span>'
      : '') +
    '</a></li>';
  const initials = (u.name || u.email || 'User').slice(0, 2).toUpperCase();
  return (
    '<div class="layout' +
    (s.navOpen ? ' open' : '') +
    '"><aside class="side" aria-label="Workspace sidebar">' +
    brand() +
    pick('company', 'Company', s.companies, s.company, s.session.can_create_company) +
    (c ? pick('project', 'Project', s.projects, s.project, s.canManageCompany) : '') +
    (p
      ? '<nav class="menu" aria-label="Project"><span class="nav-label">Delivery</span><ul class="nav-list">' +
        navigation.slice(0, 3).map(nav).join('') +
        '</ul><span class="nav-label">Workspace</span><ul class="nav-list">' +
        navigation.slice(3).map(nav).join('') +
        '</ul></nav>'
      : '') +
    '<div class="side-foot"><span class="avatar">' +
    esc(initials) +
    '</span><div class="side-email"><strong>' +
    esc(u.name || u.email) +
    '</strong>' +
    (u.name ? '<small>' + esc(u.email) + '</small>' : '') +
    '</div><button class="icon-btn" data-action="logout" title="Sign out" aria-label="Sign out">' +
    icon('sign-out') +
    '</button></div></aside>' +
    (s.navOpen
      ? '<button class="menu-shade" data-action="menu" aria-label="Close menu"></button>'
      : '') +
    '<div class="content"><header class="top"><button class="icon-btn mobile-toggle" data-action="menu" aria-expanded="' +
    String(s.navOpen) +
    '" aria-label="Toggle menu">' +
    icon('list') +
    '</button><div class="crumb">' +
    icon('buildings') +
    '<span>' +
    esc(c?.name || 'Workspace') +
    '</span>' +
    (p ? icon('caret-right') + '<strong>' + esc(p.name) + '</strong>' : '') +
    '</div><button class="icon-btn" title="Refresh workspace" aria-label="Refresh workspace" data-action="refresh">' +
    icon('arrows-clockwise') +
    '</button></header><main class="page" id="main" tabindex="-1">' +
    body +
    '</main></div></div>'
  );
}
export function noCompanies(s) {
  if (s.session.can_create_company)
    return (
      heading('Your companies') +
      panel(
        'Company setup',
        empty(
          'Create your first company',
          'A company holds its own project teams, access and spending history.',
          'buildings',
          btn('Create company', 'company', { primary: true, sym: 'plus' }),
        ),
      )
    );
  return (
    heading('Your workspace') +
    panel(
      'Access',
      empty(
        'Waiting for an invitation',
        'Ask a company owner to invite ' +
          (s.session.user.email || 'your verified Google address') +
          '. After the invitation is sent, refresh this workspace.',
        'envelope-simple',
        btn('Refresh workspace', 'refresh', { sym: 'arrows-clockwise' }),
      ),
    )
  );
}
export function noProjects(s) {
  return (
    heading(s.companies.find((c) => c.id === s.company)?.name || 'Projects') +
    panel(
      'Projects',
      empty(
        'No projects yet',
        s.canManageCompany
          ? 'Create a project to assign its team and prepare its workspace.'
          : 'Your company owner can give you access to a project.',
        'folder-simple',
        s.canManageCompany ? btn('Create project', 'project', { primary: true, sym: 'plus' }) : '',
      ),
    )
  );
}
