import {
  restorableReleases,
  citedSources,
  scopeSummary,
  esc,
  icon,
  heading,
  panel,
  empty,
  btn,
  status,
  dateText,
  usd,
  metric,
  glyph,
  roleName,
  agentType,
  external,
  block,
  textValue,
  human,
  facts,
  originPath,
  activeRun,
  openDecision,
  items,
} from './ui.js';
const route = (s, view, id = '') => originPath(s.company, s.project, view, id);
const more = (s, page, label) =>
  '<a class="text-btn" href="' +
  esc(route(s, page)) +
  '">' +
  esc(label) +
  ' ' +
  icon('arrow-right') +
  '</a>';
const launch = (s) =>
  s.w?.project?.retired
    ? status('retired')
    : btn('New initiative', 'initiative', { primary: true, sym: 'plus' });
const list = (w, name) => items(w[name], name);
const titleOf = (r) => r.title || r.goal || 'Initiative';
const smallInfo = (text) => '<div class="subline">' + esc(text) + '</div>';
const getDecisions = (w) => list(w, 'decisions');
function runRow(s, r) {
  const date = dateText(r.updated_at || r.created_at);
  return (
    '<a class="list-row" href="' +
    esc(route(s, 'initiative', r.id)) +
    '">' +
    glyph('stack') +
    '<div class="row-main"><span class="row-title">' +
    esc(titleOf(r)) +
    '</span><div class="subline">' +
    [human(r.stage), date].filter(Boolean).map(esc).join(' · ') +
    '</div></div>' +
    status(r.status) +
    icon('caret-right') +
    '</a>'
  );
}
function teamList(agents, detail = false, owner = false) {
  if (!agents.length)
    return empty('No agents assigned', 'The project team appears here after setup.', 'users-three');
  return agents
    .map(
      (a) =>
        '<div class="list-row" data-agent-id="' +
        esc(a.id) +
        '">' +
        glyph(...agentType(a)) +
        '<div class="row-main"><span class="row-title">' +
        esc(roleName(a)) +
        '</span>' +
        smallInfo(
          [
            detail && a.purpose,
            a.model,
            a.reasoning || a.reasoning_effort,
            detail &&
              (a.instructions_version || a.instruction_version) &&
              'Instructions ' + (a.instructions_version || a.instruction_version),
          ]
            .filter(Boolean)
            .join(' · ') ||
            {
              PM: 'Scopes and verifies the result',
              Developer: 'Builds the approved change',
              Reviewer: 'Checks the exact revision',
            }[a.role] ||
            '',
        ) +
        (detail && (a.tools || a.permitted_tools)?.length
          ? smallInfo('Tools · ' + (a.tools || a.permitted_tools).join(', '))
          : '') +
        (detail && a.budget_micros != null
          ? smallInfo('Role spending limit · ' + usd(Number(a.budget_micros) / 1000000))
          : '') +
        (detail && a.instruction_version && owner
          ? btn('Set role limit', 'role-limit', { id: a.id, small: true })
          : '') +
        '</div>' +
        status(a.status) +
        '</div>',
    )
    .join('');
}
function optionName(value) {
  return typeof value === 'string' ? value : value.label || value.value || value.id || '';
}
function decisionCard(s, d, compact = false) {
  const run = s.w.initiatives?.find((r) => r.id === d.run_id);
  const choice = Array.isArray(d.options) ? d.options.map(optionName).filter(Boolean) : [];
  return (
    '<article class="decision-item"><div class="decision-inset">' +
    (d.kind ? '<div class="meta-line">' + esc(human(d.kind)) + '</div>' : '') +
    '<h3>' +
    esc(d.title || d.question || 'Decision') +
    '</h3>' +
    (d.run_id
      ? '<a class="resource-url" href="' +
        esc(route(s, 'initiative', d.run_id)) +
        '">' +
        esc(run ? titleOf(run) : 'Open initiative') +
        ' ' +
        icon('arrow-right') +
        '</a>'
      : '') +
    (!compact
      ? block('Recommendation', d.recommendation) + block('Consequences', d.consequences)
      : d.recommendation
        ? '<p class="padt">' + esc(textValue(d.recommendation)) + '</p>'
        : '') +
    (!compact && d.data?.open_choice ? block('Open choice', d.data.open_choice) : '') +
    (!compact && Array.isArray(d.data?.prior_agreements)
      ? d.data.prior_agreements
          .map(
            (agreement) =>
              '<p><a class="resource-url" href="' +
              esc(
                route(s, 'initiative', agreement.run_id) + '/' + encodeURIComponent(agreement.id),
              ) +
              '">' +
              esc('Earlier agreement · ' + agreement.outcome) +
              '</a></p>',
          )
          .join('')
      : '') +
    (!compact && choice.length
      ? '<p class="muted padt">Options · ' + esc(choice.map(human).join(' / ')) + '</p>'
      : '') +
    (!compact ? citedSources(d) : '') +
    (!compact &&
    !s.w.project.retired &&
    Array.isArray(d.sources) &&
    items(s.w.knowledge).some(
      (m) =>
        (m.source_url || m.card_url) &&
        !items(d.sources).some((x) => x.source_id === m.source_id && x.revision === m.revision),
    )
      ? btn('Cite source', 'cite-source', { id: d.id, kind: d.run_id, small: true })
      : '') +
    (openDecision(d) && (!d.recipient || d.recipient === s.session.user.id)
      ? '<div class="buttons">' +
        btn('Review decision', 'answer', {
          id: d.id,
          kind: d.run_id,
          small: true,
          sym: 'git-pull-request',
        }) +
        '</div>'
      : block('Answer', d.answer) + block('Comment', d.comment)) +
    '</div></article>'
  );
}
export function overview(s) {
  const w = s.w,
    runs = list(w, 'initiatives'),
    pending = getDecisions(w).filter(openDecision),
    agents = list(w, 'agents');
  const spend = w.budget?.estimated_usd;
  return (
    heading(
      s.projects.find((p) => p.id === s.project)?.name || 'Project overview',
      'Project overview',
      launch(s),
    ) +
    '<div class="metrics">' +
    metric('Active runs', runs.filter(activeRun).length, 'pulse') +
    metric('Open decisions', pending.length, 'git-pull-request') +
    metric('Estimated spend', usd(spend), 'coins') +
    '</div>' +
    '<div class="columns"><div class="left-stack">' +
    panel(
      'Recent initiatives',
      runs.length
        ? runs
            .slice(0, 6)
            .map((r) => runRow(s, r))
            .join('')
        : empty(
            'Start your first initiative',
            'Describe the outcome you want. The Product Manager will propose the first deliverable for your approval.',
            'stack',
          ),
      { action: more(s, 'initiatives', 'View all') },
    ) +
    panel(
      'Needs a decision',
      pending.length
        ? pending
            .slice(0, 2)
            .map((d) => decisionCard(s, d, true))
            .join('')
        : empty(
            'No decisions waiting',
            'Scope changes, spending requests and owner choices appear here.',
            'check-circle',
          ),
      { action: pending.length > 2 ? more(s, 'decisions', 'View all') : '' },
    ) +
    '</div><div class="right-stack">' +
    panel('Delivery team', teamList(agents.slice(0, 4)), { action: more(s, 'team', 'Team') }) +
    panel('Workspace resources', resourceSummary(s), { action: more(s, 'resources', 'Details') }) +
    '</div></div>'
  );
}
function resourceSummary(s) {
  const resources = list(s.w, 'resources');
  if (!resources.length)
    return empty('No resource bindings', 'Open Resources to check setup.', 'hard-drives');
  return resources
    .slice(0, 5)
    .map(
      (r) =>
        '<div class="list-row"><span class="resource-tile">' +
        icon(resourceIcon(r)) +
        '</span><div class="row-main">' +
        esc(human(r.name || r.kind || r.provider)) +
        '</div>' +
        status(r.status || r.state) +
        '</div>',
    )
    .join('');
}
function resourceIcon(r) {
  const v = [r.kind, r.provider, r.type, r.name].join(' ').toLowerCase();
  if (/repo|git/.test(v)) return 'git-branch';
  if (/preview|deploy|vercel/.test(v)) return 'rocket-launch';
  if (/database|supabase|storage/.test(v)) return 'hard-drives';
  if (/knowledge/.test(v)) return 'book-open';
  return 'cube';
}
export function initiatives(s) {
  const rows = list(s.w, 'initiatives');
  return (
    heading('Initiatives', 'Follow each request from scope to verified preview.', launch(s)) +
    (items(s.w.drafts).length
      ? panel(
          'Your private drafts',
          items(s.w.drafts)
            .map(
              (draft) =>
                '<div class="list-row">' +
                glyph('clipboard-text') +
                '<div class="row-main"><strong>' +
                esc(draft.title) +
                '</strong>' +
                smallInfo('Run limit ' + usd(draft.run_limit_usd)) +
                '</div>' +
                (s.w.project.retired
                  ? ''
                  : btn('Review and launch', 'launch-draft', { id: draft.id, small: true })) +
                '</div>',
            )
            .join(''),
        )
      : '') +
    (rows.length
      ? '<div class="toolbar"><label class="search-input">' +
        icon('magnifying-glass') +
        '<input aria-label="Filter initiatives" id="filter-runs" placeholder="Filter initiatives…" type="search"></label><span class="hint">' +
        rows.length +
        ' total</span></div>'
      : '') +
    panel(
      'Project initiatives',
      rows.length
        ? '<div id="run-results">' + rows.map((r) => runRow(s, r)).join('') + '</div>'
        : empty(
            'No initiatives yet',
            'Start with an outcome the team can demonstrate and verify.',
            'stack',
          ),
    )
  );
}
export function filterRuns(s, query) {
  const rows = list(s.w, 'initiatives').filter((r) =>
    [titleOf(r), r.request, r.status, r.stage]
      .filter(Boolean)
      .join(' ')
      .toLowerCase()
      .includes(query.toLowerCase()),
  );
  return rows.length
    ? rows.map((r) => runRow(s, r)).join('')
    : empty(
        'No matching initiatives',
        'Try a different name, status or stage.',
        'magnifying-glass',
      );
}
export function decisions(s) {
  const all = getDecisions(s.w),
    current = all.filter(openDecision),
    past = all.filter((d) => !openDecision(d));
  const roles = items(s.w.role_proposals).filter(
    (p) => p.status === 'awaiting_owner' && p.owner === s.session.user.id,
  );
  return (
    heading('Decisions', 'Choices that need a human answer.') +
    (roles.length
      ? panel(
          'Agent role requests',
          roles
            .map(
              (p) =>
                '<article class="decision-item"><h3>' +
                esc(p.role.name) +
                '</h3>' +
                block('', p.role.purpose) +
                btn('Review role', 'role-answer', { id: p.id, small: true }) +
                '</article>',
            )
            .join(''),
        )
      : '') +
    panel(
      'Awaiting an answer',
      current.length
        ? current.map((d) => decisionCard(s, d)).join('')
        : empty(
            'No open decisions',
            'You can keep following active runs in Initiatives.',
            'check-circle',
          ),
    ) +
    (past.length ? panel('Decision history', past.map((d) => decisionCard(s, d)).join('')) : '')
  );
}
function eventList(events) {
  if (!events.length) return empty('No recorded events', '', 'clock-counter-clockwise');
  return (
    '<ol class="timeline">' +
    events
      .map(
        (e) =>
          '<li><strong>' +
          esc(human(e.type || e.action || e.event)) +
          '</strong><time>' +
          esc(
            [typeof e.actor === 'string' ? e.actor : e.actor?.name, dateText(e.created_at)]
              .filter(Boolean)
              .join(' · '),
          ) +
          '</time>' +
          (e.payload && Object.keys(e.payload).length
            ? '<details><summary>Event details</summary><div class="reveal">' +
              esc(textValue(e.payload)) +
              '</div></details>'
            : '') +
          '</li>',
      )
      .join('') +
    '</ol>'
  );
}
function taskList(s, tasks, canControl) {
  const names = new Map(
    [...items(s.w.agents), ...items(s.w.members)].map((a) => [a.id, a.name || a.email]),
  );
  return tasks
    .map(
      (t) =>
        '<div class="list-row"><div class="row-main"><strong>' +
        esc(t.title) +
        '</strong>' +
        smallInfo(
          [
            t.assignee && 'Assignee · ' + (names.get(t.assignee) || t.assignee),
            t.reviewer && 'Reviewer · ' + (names.get(t.reviewer) || t.reviewer),
          ]
            .filter(Boolean)
            .join(' / '),
        ) +
        '<div class="inline-actions">' +
        (canControl && !['completed', 'stopped'].includes(t.status)
          ? btn('Change reviewer', 'task-reviewer', { id: t.id, small: true })
          : '') +
        (t.assignee === s.session.user.id && ['queued', 'awaiting_human'].includes(t.status)
          ? btn('Mark complete', 'task-complete', { id: t.id, small: true })
          : '') +
        (t.reviewer === s.session.user.id && t.status === 'awaiting_review'
          ? btn('Review subtask', 'task-complete', { id: t.id, kind: 'review', small: true })
          : '') +
        '</div></div>' +
        status(t.status) +
        '</div>',
    )
    .join('');
}
export function initiative(s) {
  const r = s.detail;
  if (!r)
    return '<div class="processing" role="status">' + icon('clock') + 'Opening initiative…</div>';
  const b = r.budget || {},
    result = r.result,
    cand = r.candidate || {},
    decisions = items(r.decisions).filter(openDecision),
    recorded = items(r.decisions).filter((d) => !openDecision(d)),
    linkedDecision = items(r.decisions).find((d) => d.id === s.linkedDecision),
    tasks = items(r.subtasks),
    events = items(r.events);
  const resultBody = result
    ? block('Observed outcome', result.observed || result.summary) +
      block('Reason for stopping', result.reason) +
      block('Publication', result.publication_limit) +
      block('Limitations', result.limitations) +
      block('To continue', result.resume_when) +
      facts([
        ['Revision', result.revision],
        ['Estimated cost', result.estimated_usd != null ? usd(result.estimated_usd) : null],
      ]) +
      '<div class="inline-actions">' +
      external('Open preview', result.preview_url) +
      external('Evidence', result.evidence_url) +
      (s.canManageProject &&
      !s.w.project.retired &&
      r.status === 'completed' &&
      /^[a-f0-9]{40}$/.test(result.revision)
        ? btn('Release to production', 'release', { small: true })
        : '') +
      '</div>'
    : '';
  const details = scopeSummary(r.scope);
  const canStop = [
    'queued',
    'working',
    'awaiting_decision',
    'awaiting_subtask',
    'waiting_retry',
    'in_progress',
    'running',
  ].includes(r.status);
  const canControl = r.owner_id === s.session.user.id && !s.w.project.retired;
  const closed = ['completed', 'stopped', 'partial'].includes(r.status);
  const subActions = closed
    ? ''
    : '<div class="inline-actions">' +
      btn('Add subtask', 'subtask', { small: true }) +
      (tasks.length && canControl
        ? btn('Run with subtasks', 'subtree', { small: true, sym: 'play' })
        : '') +
      '</div>';
  return (
    '<div class="strip"><a href="' +
    esc(route(s, 'initiatives')) +
    '">' +
    icon('arrow-left') +
    ' Initiatives</a></div>' +
    heading(
      titleOf(r),
      '',
      !canControl
        ? ''
        : r.status === 'blocked'
          ? btn('Resume run', 'resume', { id: r.id, sym: 'play' })
          : canStop
            ? btn('Stop run', 'stop', { id: r.id, sym: 'stop', danger: true })
            : btn('Request correction', 'correction', { id: r.id, sym: 'note-pencil' }),
    ) +
    '<div class="strip">' +
    status(r.status) +
    (r.stage ? '<span class="hint">' + esc(human(r.stage)) + '</span>' : '') +
    '</div>' +
    '<div class="columns"><div class="left-stack">' +
    (s.linkedDecision
      ? panel(
          'Linked decision',
          linkedDecision
            ? decisionCard(s, linkedDecision) +
                block(
                  'Agreed outcome',
                  (linkedDecision.data?.proposal || linkedDecision.data)?.outcome,
                )
            : empty('This decision was not found in this initiative.', '', 'book-open'),
        )
      : '') +
    (result ? panel('Delivery result', resultBody, { padded: true, sym: 'rocket-launch' }) : '') +
    (r.previous_run
      ? panel(
          'Previous iteration',
          '<a class="resource-url" href="' +
            esc(route(s, 'initiative', r.previous_run)) +
            '">Open previous run ' +
            icon('arrow-right') +
            '</a>',
          { padded: true },
        )
      : '') +
    (decisions.length
      ? panel('Needs a decision', decisions.map((d) => decisionCard(s, d)).join(''))
      : '') +
    (recorded.length
      ? panel(
          'Recorded decisions',
          recorded
            .map(
              (d) =>
                '<a class="list-row" href="' +
                esc(route(s, 'initiative', r.id) + '/' + encodeURIComponent(d.id)) +
                '">' +
                glyph('git-pull-request') +
                '<div class="row-main"><strong>' +
                esc(d.title) +
                '</strong>' +
                smallInfo('Answer · ' + human(d.answer)) +
                '</div>' +
                icon('arrow-right') +
                '</a>',
            )
            .join(''),
        )
      : '') +
    (r.wait_reason || r.blocker || (['waiting_retry', 'blocked'].includes(r.status) && r.cause)
      ? panel('Waiting for', block('Reason', r.wait_reason || r.blocker || r.cause), {
          padded: true,
        })
      : '') +
    (Array.isArray(r.knowledge)
      ? panel(
          'Initiative sources',
          r.knowledge.length
            ? meetingResults(r.knowledge)
            : empty('No meeting sources linked', '', 'book-open'),
          {
            action: s.w.project.retired
              ? ''
              : btn('Add transcript', 'meeting', { id: r.id, small: true, sym: 'plus' }),
          },
        )
      : '') +
    panel('Original request', '<div class="pre">' + esc(r.request || r.goal) + '</div>', {
      padded: true,
    }) +
    (details ? panel('Scope and acceptance', details, { padded: true }) : '') +
    (Object.keys(cand).length
      ? panel(
          'Release candidate',
          block('Change', cand.summary) +
            facts([['Revision', cand.revision]]) +
            '<div class="inline-actions">' +
            external('Pull request', cand.pr_url) +
            external('Preview', cand.preview_url) +
            '</div>',
          { padded: true },
        )
      : '') +
    (r.review ? panel('Technical review', block('Verdict', r.review), { padded: true }) : '') +
    (tasks.length || !closed
      ? panel(
          'Subtasks',
          tasks.length ? taskList(s, tasks, canControl) : empty('No subtasks', '', 'stack'),
          { action: subActions },
        )
      : '') +
    '</div><div class="right-stack">' +
    panel(
      'Run details',
      facts([
        ['Initiative', r.id],
        ['Iteration', r.iteration],
        ['Per-run limit', b.limit_usd != null ? usd(b.limit_usd) : null],
        ['Estimated cost', b.estimated_usd != null ? usd(b.estimated_usd) : null],
        ['Reserved', b.reserved_usd != null ? usd(b.reserved_usd) : null],
        ['Created', dateText(r.created_at)],
      ]),
      { padded: true },
    ) +
    (items(r.calls).length
      ? panel('Provider receipts', items(r.calls).map(receiptRow).join(''))
      : '') +
    panel('Activity', eventList(events), { padded: true }) +
    '</div></div>'
  );
}
export function team(s) {
  const w = s.w,
    agents = list(w, 'agents'),
    members = list(w, 'members');
  return (
    heading(
      'Project team',
      'Agents and people with access to this project.',
      s.canManageProject
        ? btn('Invite a collaborator', 'invite', { primary: true, sym: 'plus' })
        : '',
    ) +
    (s.canManageCompany ? panel('Company access',
      items(w.company_members).map(m => '<div class="list-row"><div class="row-main">' +
      esc(m.email) + '</div>' + btn('Remove from company','remove-company-member',{id:m.id,small:true,danger:true}) + '</div>').join('') ||
      smallInfo('Only the owner has company-wide access. Project collaborators are listed separately.'),
      {action:btn('Invite to company','invite-company',{small:true,sym:'plus'})}) : '') +
    panel('Agents', teamList(agents, true, s.canManageProject && !s.w.project.retired), {
      action: Array.isArray(w.role_proposals)
        ? btn('Propose agent', 'role', { small: true, sym: 'plus' })
        : '',
    }) +
    (Array.isArray(w.departments)
      ? panel(
          'Departments',
          w.departments.length
            ? w.departments
                .map(
                  (d) =>
                    '<article class="decision-item"><h3>' +
                    esc(d.name) +
                    '</h3>' +
                    smallInfo(
                      items(d.roles)
                        .map((a) => a.name)
                        .join(' · '),
                    ) +
                    '</article>',
                )
                .join('')
            : empty(
                'No extra departments',
                'Add a project-local team from a reusable template.',
                'users-three',
              ),
          {
            action:
              s.canManageProject && !w.departments.some((d) => d.name.toLowerCase() === 'marketing')
                ? btn('Add Marketing', 'department', { small: true, sym: 'plus' })
                : '',
          },
        )
      : '') +
    (Array.isArray(w.role_proposals)
      ? panel(
          'Role proposals',
          w.role_proposals.length
            ? w.role_proposals
                .map(
                  (proposal) =>
                    '<div class="list-row"><div class="row-main"><strong>' +
                    esc(proposal.role.name) +
                    '</strong>' +
                    smallInfo(proposal.role.purpose) +
                    (proposal.status === 'awaiting_owner' && proposal.owner === s.session.user.id
                      ? btn('Review role', 'role-answer', { id: proposal.id, small: true })
                      : '') +
                    '</div>' +
                    status(proposal.status) +
                    '</div>',
                )
                .join('')
            : empty(
                'No proposals yet',
                'A delegated builder can propose an agent with a purpose, tools, spending limit and review check.',
                'robot',
              ),
          { action: s.canManageProject ? btn('Delegate', 'delegate', { small: true }) : '' },
        )
      : '') +
    panel(
      'People',
      members.length
        ? members
            .map(
              (m) =>
                '<div class="list-row">' +
                glyph('user-circle') +
                '<div class="row-main"><strong>' +
                esc(m.name || m.email || m.user_id) +
                '</strong>' +
                smallInfo([m.name ? m.email : '', human(m.role)].filter(Boolean).join(' · ')) +
                '</div>' +
                (s.canManageProject &&
                m.email &&
                m.email !== s.session.user.email &&
                m.role !== 'owner'
                  ? btn('Revoke', 'revoke', { id: m.id, small: true, danger: true })
                  : '') +
                '</div>',
            )
            .join('')
        : empty(
            'No members listed',
            'Project membership appears here when available.',
            'users-three',
          ),
    )
  );
}
export function resources(s) {
  const resources = list(s.w, 'resources'),
    all = resources.filter((x) => x.key !== 'release_history'),
    setup = s.w.setup || {},
    previous = restorableReleases(resources);
  const production = resources.find((x) => x.key === 'production');
  const historyPanel = production
    ? panel(
        'Production',
        block('Current production revision', production.revision) +
          external('Open production', production.url) +
          (previous.length
            ? '<h3 class="padt">Previous releases</h3>' +
              previous
                .map(
                  (x) =>
                    '<div class="list-row"><div class="row-main"><strong>' +
                    esc(x.revision.slice(0, 12)) +
                    '</strong>' +
                    smallInfo(human(x.action)) +
                    '</div>' +
                    (s.canManageProject && !s.w.project.retired
                      ? btn('Restore release', 'restore-release', { id: x.revision, small: true })
                      : '') +
                    '</div>',
                )
                .join('')
            : ''),
        { padded: true },
      )
    : '';
  return (
    heading(
      'Resources',
      'Connections and readiness for this project.',
      s.canManageProject && !s.w.project.retired
        ? btn('Check setup', 'provision', { sym: 'arrows-clockwise' })
        : '',
    ) +
    (s.w.provider_operations?.length
      ? panel(
          'Provider operations',
          s.w.provider_operations
            .map(
              (op) =>
                '<article class="decision-item"><h3>' +
                esc(human(op.kind)) +
                '</h3>' +
                status(op.status) +
                block('Revision', op.revision) +
                block('', op.error || op.detail) +
                '<div class="inline-actions">' +
                external('Provider result', op.result?.url) +
                '</div></article>',
            )
            .join(''),
        )
      : '') +
    (s.canManageProject && !s.w.project.retired
      ? panel(
          'Product data',
          '<p class="hint">Install the product schema in this project’s assigned Supabase database.</p>' +
            btn('Configure product data', 'product-data', { small: true }),
          { padded: true },
        )
      : '') +
    historyPanel +
    (s.canManageProject
      ? panel(
          'Project lifecycle',
          s.w.project.retired
            ? block('Status', 'Retired') +
                block('Provider resources', 'Retained; providers may continue billing.')
            : '<p class="hint">Retiring a project stops its active work.</p>' +
                btn('Retire project', 'retire', { small: true, danger: true }),
          { padded: true },
        )
      : '') +
    (setup.status
      ? panel(
          'Setup status',
          '<div class="strip">' + status(setup.status) + '</div>' + block('', setup.detail),
          { padded: true },
        )
      : '') +
    panel(
      'Project bindings',
      all.length
        ? all
            .map(
              (r) =>
                '<div class="list-row"><span class="resource-tile">' +
                icon(resourceIcon(r)) +
                '</span><div class="row-main"><strong>' +
                esc(human(r.name || r.kind || r.provider)) +
                '</strong><div class="subline">' +
                esc([r.provider, r.environment].filter(Boolean).join(' · ')) +
                '</div>' +
                block('', r.detail || r.message || r.reason || r.next_action) +
                (r.browser_verification ? block('Isolated browser', human(r.browser_verification.status)) : '') +
                (r.checks
                  ? '<details><summary>Role checks</summary><div class="reveal">' +
                    esc(textValue(r.checks)) +
                    '</div></details>'
                  : '') +
                '<div class="inline-actions">' +
                external('Open resource', r.url || r.setup_url || r.html_url) +
                external('Provider settings', r.action_url || r.connection_url) +
                '</div></div>' +
                status(r.status || r.state) +
                '</div>',
            )
            .join('')
        : empty(
            'No resource bindings yet',
            'Check the provider connections to prepare this project’s workspace.',
            'hard-drives',
          ),
    )
  );
}
function receiptRow(x) {
  const usage = [
    ['Uncached input', x.uncached_input_tokens],
    ['Cached input', x.cached_tokens],
    ['Output', x.output_tokens],
  ]
    .filter(([, count]) => count != null)
    .map(([label, count]) => label + ' ' + count)
    .join(' · ');
  return (
    '<div class="list-row"><div class="row-main"><strong>' +
    esc(x.actual_model || x.requested_model || x.model || x.provider) +
    '</strong>' +
    smallInfo([x.agent, x.provider, dateText(x.created_at)].filter(Boolean).join(' · ')) +
    (usage ? smallInfo(usage) : '') +
    '</div><div class="receipt-amount">' +
    status(x.state) +
    (x.estimated_usd != null ? '<span>' + esc(usd(x.estimated_usd)) + '</span>' : '') +
    '</div></div>'
  );
}
export function budget(s) {
  const b = s.w.budget || {},
    receipts = items(b.calls || b.receipts || s.w.receipts),
    bills = items(b.statements);
  return (
    heading('Budget', 'Costs and spending authority for this project and company.') +
    '<div class="metrics expanded">' +
    metric('Company limit', usd(b.company_limit_usd ?? b.limit_usd), 'wallet') +
    metric('Available', usd(b.available_usd), 'coins') +
    metric('Estimated spend', usd(b.estimated_usd), 'receipt') +
    metric('Reserved', usd(b.reserved_usd), 'clock') +
    '</div>' +
    panel(
      'Spending limits',
      facts([
        ['Factory cap', usd(b.global_cap_usd)],
        ['Billed for submitted statements', usd(b.reconciled_usd)],
        ['Unattributed billed amount', usd(b.unattributed_usd)],
      ]),
      {
        padded: true,
        action:
          s.canManageProject && !s.w.project.retired
            ? btn('Set limit', 'company-limit', { small: true })
            : '',
      },
    ) +
    panel(
      'Provider statements',
      bills.length
        ? bills
            .map(
              (bill) =>
                '<div class="list-row"><div class="row-main"><strong>' +
                esc(bill.provider) +
                ' · ' +
                esc(bill.provider_project) +
                '</strong>' +
                smallInfo(
                  new Date(bill.start_utc * 1000).toISOString().slice(0, 10) +
                    ' to ' +
                    new Date(bill.end_utc * 1000).toISOString().slice(0, 10) +
                    ' exclusive (UTC)',
                ) +
                smallInfo(
                  'Estimated ' +
                    usd(bill.estimated_usd) +
                    ' · Billed ' +
                    usd(bill.billed_usd) +
                    ' · Difference ' +
                    usd(bill.difference_usd),
                ) +
                '</div></div>',
            )
            .join('')
        : empty(
            'No billing statements',
            'Record a provider statement for a specific project and billing period.',
            'receipt',
          ),
      {
        action:
          s.canManageProject && !s.w.project.retired
            ? btn('Reconcile', 'statement', { small: true })
            : '',
      },
    ) +
    panel(
      'Provider receipts',
      receipts.length
        ? receipts.map(receiptRow).join('')
        : empty(
            'No receipts to display',
            'Usage and cost will appear after a metered run reports a receipt.',
            'receipt',
          ),
    )
  );
}
export function routines(s) {
  const all = list(s.w, 'routines');
  return (
    heading(
      'Routines',
      'Save repeatable work and its reviewer. Start a run when you need it.',
      s.canManageProject ? btn('New routine', 'routine', { primary: true, sym: 'plus' }) : '',
    ) +
    panel(
      'Manual routines',
      all.length
        ? all
            .map(
              (r) =>
                '<article class="decision-item"><div class="split"><div><h3>' +
                esc(r.title || r.name) +
                '</h3><p class="hint">' +
                esc(
                  r.reviewer_name ||
                    s.w.agents?.find((a) => a.id === (r.reviewer_id || r.reviewer))?.name ||
                    r.reviewer ||
                    'Project reviewer',
                ) +
                '</p></div>' +
                status('manual') +
                '</div>' +
                block('', r.request || r.description) +
                '<div class="inline-actions">' +
                btn('Run once', 'run-routine', { id: r.id, small: true, sym: 'play' }) +
                (s.canManageProject
                  ? btn('Edit reviewer', 'routine', {
                      id: r.id,
                      small: true,
                      sym: 'sliders-horizontal',
                    })
                  : '') +
                '</div></article>',
            )
            .join('')
        : empty(
            'No saved routines',
            'Create a routine when the same kind of work will come up again.',
            'repeat',
          ),
    )
  );
}
export function meetingResults(rows) {
  return rows.length
    ? rows
        .map(
          (m) =>
            '<article class="decision-item"><h3>' +
            esc(m.title) +
            '</h3>' +
            block('', m.summary) +
            '<div class="inline-actions">' +
            external('Meeting card', m.card_url) +
            external('Source revision', m.source_url) +
            external('Pull request', m.pull_request) +
            '</div>' +
            status(m.status) +
            block('', m.error) +
            '</article>',
        )
        .join('')
    : empty(
        'No matching sources',
        'Try a name, meeting title or word from its summary.',
        'magnifying-glass',
      );
}
export function knowledge(s) {
  const meetings = items(s.w.knowledge?.meetings || s.w.meetings || s.w.knowledge);
  return (
    heading(
      'Project knowledge',
      'Save meeting sources in this project and trace what the team agreed.',
      btn('Add transcript', 'meeting', { primary: true, sym: 'plus' }),
    ) +
    (meetings.length
      ? panel(
          'Search knowledge',
          '<form id="knowledge-search" class="inline-actions"><label class="search-input">' +
            icon('magnifying-glass') +
            '<input type="search" aria-label="Search meeting sources" name="query" placeholder="Search meeting sources…" required maxlength="5000"></label><button class="btn" type="submit">Search</button></form><div id="knowledge-results" role="status"></div>',
          { padded: true },
        )
      : '') +
    panel(
      'Meetings',
      meetings.length
        ? meetings
            .map(
              (m) =>
                '<article class="decision-item"><h3>' +
                esc(m.title) +
                '</h3><p class="hint">' +
                esc([m.meeting_date, m.provenance, human(m.audience)].filter(Boolean).join(' · ')) +
                '</p>' +
                block('', m.summary) +
                '<div class="inline-actions">' +
                external('Meeting card', m.card_url || m.url) +
                external('Source revision', m.source_url || m.source?.url) +
                external('Pull request', m.pull_request) +
                (m.source_url && ['awaiting_merge', 'failed', 'stored_locally'].includes(m.status)
                  ? btn('Check publication', 'knowledge-refresh', { id: m.source_id, small: true })
                  : '') +
                '</div>' +
                status(m.status) +
                block('', m.error) +
                '</article>',
            )
            .join('')
        : empty(
            'No meeting sources yet',
            'Paste a transcript or attach a text file. Its source and receipt stay with the project.',
            'book-open',
          ),
    )
  );
}
export function activity(s) {
  const d = s.w.activity || {},
    inbox = items(d.inbox),
    artifacts = items(d.artifacts),
    chat = items(d.chats);
  return (
    heading(
      'Project activity',
      'Messages, deliverables and assignments in the current project.',
      s.w.project.retired ? '' : btn('Post message', 'chat', { primary: true, sym: 'plus' }),
    ) +
    panel(
      'Search this project',
      '<form id="activity-search" class="inline-actions"><label class="search-input">' +
        icon('magnifying-glass') +
        '<input type="search" name="query" aria-label="Search this project" maxlength="250" required placeholder="Initiatives, decisions, artifacts, messages…"></label><button class="btn" type="submit">Search</button></form><div id="activity-results" role="status"></div>',
      { padded: true },
    ) +
    panel(
      'Inbox · ' + inbox.length,
      inbox.length
        ? inbox
            .map(
              (item) =>
                '<a class="list-row" href="' +
                esc(route(s, 'initiative', item.run_id)) +
                '"><span class="row-main"><strong>' +
                esc(item.title) +
                '</strong>' +
                smallInfo(item.category) +
                '</span>' +
                status(item.status) +
                '</a>',
            )
            .join('')
        : empty('Inbox is empty', '', 'check-circle'),
    ) +
    panel(
      'Artifacts · ' + artifacts.length,
      artifacts.length
        ? artifacts
            .map(
              (a) =>
                '<div class="list-row"><div class="row-main"><strong>' +
                esc(a.title) +
                '</strong><div>' +
                external(a.category, a.url) +
                '</div></div>' +
                status(a.status) +
                '</div>',
            )
            .join('')
        : empty('No project artifacts yet', '', 'stack'),
    ) +
    panel(
      'Project chat',
      chat.length
        ? chat
            .map(
              (m) =>
                '<article class="decision-item"><h3>' +
                esc(m.author) +
                '</h3>' +
                smallInfo(dateText(m.created_at)) +
                block('', m.text) +
                '</article>',
            )
            .join('')
        : empty('No project messages', '', 'users-three'),
    )
  );
}
export function searchResults(s, data) {
  const results = items(data.results);
  if (!results.length) return empty('No matching items', '', 'magnifying-glass');
  return (
    '<p class="hint">' +
    esc(data.count) +
    ' matches</p>' +
    results
      .map(
        (r) =>
          '<div class="list-row"><div class="row-main"><strong>' +
          esc(r.title) +
          '</strong>' +
          smallInfo(r.category) +
          '</div>' +
          (r.run_id
            ? '<a href="' + esc(route(s, 'initiative', r.run_id)) + '">Open initiative</a>'
            : external('Open', r.url)) +
          '</div>',
      )
      .join('')
  );
}
export const pages = {
  activity,
  overview,
  initiatives,
  initiative,
  decisions,
  team,
  resources,
  budget,
  routines,
  knowledge,
};
