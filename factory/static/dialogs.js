import {
  restorableReleases,
  citedSources,
  scopeSummary,
  esc,
  enc,
  icon,
  block,
  textValue,
  items,
  human,
  usd,
  openDecision,
} from './ui.js';

function field(label, name, body, hint = '') {
  return (
    '<label class="field"><span>' +
    esc(label) +
    '</span>' +
    body +
    (hint ? '<small>' + esc(hint) + '</small>' : '') +
    '</label>'
  );
}
function input(
  label,
  name,
  { type = 'text', placeholder = '', required = true, value = '', limit = 120, hint = '' } = {},
) {
  return field(
    label,
    name,
    '<input name="' +
      esc(name) +
      '" type="' +
      esc(type) +
      '"' +
      (type === 'number' ? ' step="any" min="0"' : '') +
      ' value="' +
      esc(value) +
      '" maxlength="' +
      limit +
      '" placeholder="' +
      esc(placeholder) +
      '"' +
      (required ? ' required' : '') +
      '>',
    hint,
  );
}
function area(
  label,
  name,
  { placeholder = '', required = true, value = '', limit = 24000, hint = '' } = {},
) {
  return field(
    label,
    name,
    '<textarea name="' +
      esc(name) +
      '" rows="5" maxlength="' +
      limit +
      '" placeholder="' +
      esc(placeholder) +
      '"' +
      (required ? ' required' : '') +
      '>' +
      esc(value) +
      '</textarea>',
    hint,
  );
}
function dropdown(label, name, options, value = '', hint = '') {
  return field(
    label,
    name,
    '<select name="' +
      esc(name) +
      '" required><option value="" disabled' +
      (!value ? ' selected' : '') +
      '>Choose an option</option>' +
      options
        .map(
          ([id, title]) =>
            '<option value="' +
            esc(id) +
            '"' +
            (id === value ? ' selected' : '') +
            '>' +
            esc(title) +
            '</option>',
        )
        .join('') +
      '</select>',
    hint,
  );
}
const info = (text) => '<p class="hint">' + esc(text) + '</p>';
const amount = () =>
  field(
    'Run spending limit (USD)',
    'run_limit_usd',
    '<input name="run_limit_usd" type="number" min="0.000001" max="50" step="any" value="1.00" required>',
    'The company budget also applies to this run.',
  );
function collection(label, name, choices, all = false) {
  return (
    '<fieldset class="checkbox-set"><legend>' +
    esc(label) +
    '</legend>' +
    choices
      .map(
        ([id, label]) =>
          '<label><input type="checkbox" name="' +
          esc(name) +
          '" value="' +
          esc(id) +
          '"' +
          (all ? ' checked' : '') +
          '>' +
          esc(label) +
          '</label>',
      )
      .join('') +
    '</fieldset>'
  );
}
const builtins = [
  ['read_project', 'Read project'],
  ['write_draft', 'Write drafts'],
  ['submit_review', 'Submit for review'],
  ['propose_role', 'Propose roles'],
];
export function makeDialog(s, type, id, kind) {
  const p = '/api/projects/' + enc(s.project),
    c = '/api/companies/' + enc(s.company);
  const request_key = crypto.randomUUID();
  const post = (url, payload) => ({ method: 'POST', url, payload });
  const routine = items(s.w?.routines).find((r) => r.id === id);
  const run = [s.detail, ...items(s.w?.initiatives)].find((r) => r?.id === id);
  const reviewers = items(s.w?.agents)
    .filter((a) => /review/i.test(a.role || a.name))
    .map((a) => [a.id, a.name]);
  const work = p + '/initiatives/' + enc(s.run);
  const reason = (label = 'Reason') => area(label, 'reason', { limit: 3000 });
  const team = [...items(s.w?.agents), ...items(s.w?.members)];
  const candidates = team.map((a) => [a.id, a.name || a.email]);
  switch (type) {
    case 'chat':
      return {
        title: 'Post a project message',
        fields: area('Message', 'text', {
          limit: 8000,
          placeholder: 'Share a project update or a link with your team.',
        }),
        submit: 'Post message',
        prepare: (v) => post(p + '/chat', { text: v.text, request_key }),
        message: 'Message posted.',
      };
    case 'company':
      return {
        title: 'Create company',
        fields: input('Company name', 'name', { placeholder: 'Company name' }),
        submit: 'Create company',
        prepare: (v) => post('/api/companies', { name: v.name, request_key }),
        next: 'company',
      };
    case 'project':
      return {
        title: 'Create project',
        fields: input('Project name', 'name', { placeholder: 'Product or project name' }),
        submit: 'Create project',
        prepare: (v) => post(c + '/projects', { name: v.name, request_key }),
        next: 'project',
      };
    case 'initiative':
      return {
        title: 'New initiative',
        fields:
          input('Title', 'title', {
            placeholder: 'A short name for the project team',
            limit: 180,
          }) +
          area('What do you want to achieve?', 'request', {
            placeholder:
              'Describe who will use it, what they should be able to do, and how you will know it works.',
          }) +
          amount(),
        submit: 'Start with Product Manager',
        alternate: 'Save draft',
        prepare: (v, raw, alternate) =>
          post(p + (alternate ? '/drafts' : '/initiatives'), {
            title: v.title,
            request: v.request,
            run_limit_usd: v.run_limit_usd,
            request_key,
          }),
        next: 'initiative',
      };
    case 'launch-draft': {
      const draft = items(s.w?.drafts).find((row) => row.id === id);
      if (!draft) throw new Error('This draft is no longer available.');
      return {
        title: 'Launch saved initiative',
        fields:
          block('Title', draft.title) +
          block('Request', draft.request) +
          block('Run spending limit', usd(draft.run_limit_usd)),
        submit: 'Start with Product Manager',
        prepare: () => post(p + '/drafts/' + enc(id) + '/launch', {}),
        next: 'initiative',
      };
    }
    case 'invite-company':
      return {
        title: 'Invite to ' + s.w.company.name,
        fields: input('Google email address','email',{type:'email',limit:254,
          hint:'Grants access to current and future company projects except explicit exclusions. Share the Factory link separately.'}),
        submit:'Grant company access',
        prepare:v=>post('/api/companies/'+enc(s.company)+'/invitations',{email:v.email}),
        message:'Access granted. Share the /factory/ link with this person.',
      };
    case 'remove-company-member': {
      const member=items(s.w.company_members).find(m=>m.id===id);
      return {
        title:'Remove from '+s.w.company.name+'?',
        fields:info('Remove '+member.email+' from this company and all its projects, including individual project grants. Other companies stay unchanged.'),
        submit:'Remove access',danger:true,
        prepare:()=>({method:'DELETE',url:'/api/companies/'+enc(s.company)+'/members/'+enc(id)}),
        message:'Company access revoked.',
      };
    }
    case 'invite':
      return {
        title: 'Invite a collaborator',
        fields: input('Google email address', 'email', {
          type: 'email',
          limit: 254,
          hint: 'This person can sign in to the factory and access this project.',
        }),
        submit: 'Grant project access',
        prepare: (v) => post(p + '/invitations', { email: v.email }),
        message: 'Project access granted.',
      };
    case 'revoke': {
      const member = items(s.w.members).find((m) => m.id === id);
      return {
        title: 'Revoke project access?',
        fields: info(
          'Remove ' +
            (member?.email || 'this member') +
            ' from this project. Other memberships stay in place.',
        ),
        submit: 'Revoke access',
        danger: true,
        prepare: () => ({ method: 'DELETE', url: p + '/members/' + enc(id) }),
        message: 'Project access revoked.',
      };
    }
    case 'cite-source': {
      const d = [...items(s.detail?.decisions), ...items(s.w.decisions)].find(
        (card) => card.id === id,
      );
      if (!d) throw new Error('Open this decision again to see its current sources.');
      const sources = items(s.w.knowledge).filter(
        (m) =>
          (m.source_url || m.card_url) &&
          !items(d.sources).some((x) => x.source_id === m.source_id && x.revision === m.revision),
      );
      return {
        title: 'Cite a meeting source',
        fields: dropdown(
          'Source revision',
          'source',
          sources.map((m) => [m.source_id, m.title + ' · ' + m.revision.slice(0, 8)]),
        ),
        submit: 'Cite source',
        prepare: (v) => {
          const m = sources.find((m) => m.source_id === v.source);
          if (!m) throw new Error('Select an available revision.');
          return post(
            p + '/initiatives/' + enc(d.run_id || kind) + '/decisions/' + enc(id) + '/sources',
            { source_id: m.source_id, revision: m.revision },
          );
        },
        message: 'Source cited.',
      };
    }
    case 'answer': {
      const d = [...items(s.detail?.decisions), ...items(s.w?.decisions)].find((x) => x.id === id);
      if (!d || !openDecision(d))
        throw new Error('This choice has closed. Refresh the initiative to see its outcome.');
      const choices = items(d.options).map((o) =>
        typeof o === 'string' ? [o, human(o)] : [o.id || o.value, o.label || o.value],
      );
      const scope =
        d.kind === 'scope' ? d.data : d.kind === 'scope_change' ? d.data?.proposal : null;
      return {
        title: d.title || 'Review decision',
        fields:
          (scope
            ? '<details class="fold" open><summary>Proposed scope</summary><div class="reveal">' +
              scopeSummary(scope) +
              '</div></details>'
            : '') +
          block('Recommendation', human(textValue(d.recommendation))) +
          block('Consequences', d.consequences) +
          citedSources(d) +
          dropdown('Your decision', 'option', choices) +
          area('Comment (optional)', 'comment', {
            required: false,
            limit: 5000,
            placeholder: 'Give the team any detail it needs to continue.',
          }),
        submit: 'Submit decision',
        prepare: (v) =>
          post(p + '/initiatives/' + enc(d.run_id || kind) + '/decisions/' + enc(id) + '/answer', {
            option: v.option,
            revision: d.revision ?? d.epoch,
            comment: v.comment,
            answer_key: request_key,
          }),
        message: 'Decision recorded.',
      };
    }
    case 'stop':
      return {
        title: 'Stop this run?',
        fields: info(
          'Stop queued work on ' +
            (run?.title || run?.goal || 'this initiative') +
            '. Work and costs already recorded stay in the initiative.',
        ),
        submit: 'Stop run',
        danger: true,
        prepare: () => post(p + '/initiatives/' + enc(id) + '/stop', {}),
        message: 'Run stopped.',
      };
    case 'correction':
      return {
        title: 'Request a correction',
        fields:
          area('What should change?', 'request', {
            placeholder: 'Describe the discrepancy and the outcome you expect.',
          }) + amount(),
        submit: 'Start correction',
        prepare: (v) =>
          post(p + '/initiatives', {
            previous_run: id,
            title: 'Correction · ' + (run?.title || 'Initiative'),
            request: v.request,
            run_limit_usd: v.run_limit_usd,
            request_key,
          }),
        next: 'initiative',
      };
    case 'routine':
      return {
        title: id ? 'Edit routine reviewer' : 'New manual routine',
        fields:
          (id
            ? ''
            : input('Routine name', 'name') +
              area('Default request', 'request', {
                placeholder: 'Describe the repeatable assignment and intended outcome.',
              })) +
          dropdown(
            'Reviewer',
            'reviewer_id',
            [['@project', 'Use project reviewer'], ...reviewers],
            routine?.reviewer_id || '@project',
            'The reviewer applies to this routine and its subtasks.',
          ),
        submit: 'Save routine',
        prepare: (v) =>
          id
            ? {
                method: 'PATCH',
                url: p + '/routines/' + enc(id),
                payload: { reviewer_id: v.reviewer_id === '@project' ? '' : v.reviewer_id },
              }
            : post(p + '/routines', {
                name: v.name,
                request: v.request,
                reviewer_id: v.reviewer_id === '@project' ? '' : v.reviewer_id,
                request_key,
              }),
        message: 'Routine saved.',
      };
    case 'run-routine':
      return {
        title: 'Run ' + (routine?.name || 'routine'),
        fields:
          area('Request for this run', 'request', {
            value: routine?.request || '',
            required: false,
            hint: 'Leave blank to use the routine’s saved request.',
          }) + info('The run starts immediately under the project budget.'),
        submit: 'Run once',
        prepare: (v) =>
          post(p + '/routines/' + enc(id) + '/run', {
            request: v.request || undefined,
            request_key,
          }),
        next: 'initiative',
      };
    case 'meeting':
      return {
        title: 'Add meeting transcript',
        fields:
          input('Meeting title', 'title') +
          input('Meeting date (optional)', 'meeting_date', { type: 'date', required: false }) +
          input('Source (optional)', 'provenance', {
            required: false,
            limit: 400,
            placeholder: 'Meeting or recording reference',
          }) +
          '<label class="field"><span>Attach a text file (optional)</span><input name="attachment" type="file" accept=".md,.txt,text/markdown,text/plain"><small>A text or Markdown file fills the transcript below.</small></label>' +
          area('Transcript', 'text', {
            limit: 500000,
            placeholder: 'Paste the transcript or select a file above.',
          }) +
          dropdown(
            'Who can read this source?',
            'audience',
            [
              ['project', 'Everyone on this project'],
              ['restricted', 'Only me and selected project members'],
            ],
            'project',
          ) +
          '<div data-restricted hidden>' +
          collection(
            'Additional readers',
            'reader',
            items(s.w?.members)
              .filter((m) => m.id !== s.session.user.id)
              .map((m) => [m.id, m.name + ' · ' + m.email]),
          ) +
          area('Project-safe summary (optional)', 'approved_summary', {
            required: false,
            limit: 2500,
            hint: 'Only this summary is shared with the rest of the project.',
          }) +
          '</div>',
        submit: 'Save transcript',
        prepare: (v, raw) =>
          post(p + '/knowledge/meetings', {
            initiative_id: id || undefined,
            title: v.title,
            text: v.text,
            provenance: v.provenance || undefined,
            meeting_date: v.meeting_date || undefined,
            readers:
              v.audience === 'restricted'
                ? [s.session.user.id, ...raw.getAll('reader')]
                : undefined,
            approved_summary:
              v.audience === 'restricted' ? v.approved_summary || undefined : undefined,
          }),
        message: 'Meeting source saved.',
      };
    case 'department':
      return {
        title: 'Add Marketing department',
        fields:
          info(
            'Install Research Editor and Release Writer in this project. The project Reviewer checks their work.',
          ) +
          dropdown('Reviewer', 'reviewer_id', reviewers, reviewers[0]?.[0]) +
          input('Spending limit per marketing role (USD)', 'cap_usd', {
            type: 'number',
            value: '0',
            hint: 'At zero, the roles have no authority for paid calls.',
          }),
        submit: 'Install department',
        prepare: (v) =>
          post(p + '/departments', {
            template: 'marketing',
            cap_usd: v.cap_usd,
            reviewer_id: v.reviewer_id,
            request_key,
          }),
        message: 'Marketing department installed.',
      };
    case 'role-limit': {
      const role = items(s.w.agents).find((a) => a.id === id);
      if (!role?.instruction_version)
        throw new Error('This role is not installed in this project.');
      return {
        title: 'Set role spending limit',
        fields:
          info(role.name) +
          input('Role spending limit (USD)', 'cap_usd', {
            type: 'number',
            value: String(Number(role.budget_micros) / 1000000),
          }),
        submit: 'Save limit',
        prepare: (v) => ({
          method: 'PATCH',
          url: p + '/roles/' + enc(id) + '/budget',
          payload: { cap_usd: v.cap_usd },
        }),
        message: 'Role spending limit updated.',
      };
    }
    case 'delegate':
      return {
        title: 'Delegate role proposals',
        fields:
          dropdown(
            'Role builder',
            'builder',
            [...items(s.w?.members), ...items(s.w?.agents)].map((m) => [m.id, m.name || m.email]),
          ) +
          collection('Tools this builder can grant', 'tools', builtins) +
          input('Combined delegated budget (USD)', 'cap_usd', { type: 'number', value: '0' }) +
          info('Proposals outside these permissions come back to the company owner.'),
        submit: 'Save delegation',
        prepare: (v, raw) =>
          post(p + '/role-delegations', {
            builder: v.builder,
            tools: raw.getAll('tools'),
            cap_usd: v.cap_usd,
          }),
      };
    case 'role':
      return {
        title: 'Propose an agent',
        fields:
          input('Role name', 'name', { limit: 80, placeholder: 'Release Editor' }) +
          input('What outcome does it own?', 'purpose', { limit: 450 }) +
          area('Instructions', 'instructions', {
            limit: 6000,
            placeholder: 'Which sources, steps and stopping conditions should this agent use?',
          }) +
          area('How should the reviewer verify the work?', 'handoff', { limit: 900 }) +
          dropdown('Reviewer', 'reviewer_id', reviewers, reviewers[0]?.[0]) +
          collection('Tools', 'tools', builtins) +
          input('Model ID', 'model', { value: 'gpt-4.1-mini-2025-04-14' }) +
          input('Maximum role budget (USD)', 'cap_usd', { type: 'number', value: '0' }),
        submit: 'Submit proposal',
        prepare: (v, raw) =>
          post(p + '/role-proposals', {
            request_key,
            role: {
              name: v.name,
              purpose: v.purpose,
              instructions: v.instructions,
              handoff: v.handoff,
              reviewer_id: v.reviewer_id,
              model: v.model,
              tools: raw.getAll('tools'),
              cap_usd: v.cap_usd,
            },
          }),
        message: 'Role proposal recorded.',
      };
    case 'role-answer': {
      const proposal = items(s.w?.role_proposals).find((x) => x.id === id);
      if (!proposal) throw new Error('This proposal is unavailable.');
      return {
        title: 'Review ' + proposal.role.name,
        fields:
          block('Purpose', proposal.role.purpose) +
          block('Instructions', proposal.role.instructions) +
          block('Requested tools', proposal.role.tools) +
          block('Role budget', usd(Number(proposal.role.budget_micros) / 1000000)) +
          block('Review check', proposal.role.handoff) +
          dropdown('Your decision', 'answer', [
            ['approve', 'Approve'],
            ['decline', 'Decline'],
          ]),
        submit: 'Submit decision',
        prepare: (v) => post(p + '/role-proposals/' + enc(id) + '/answer', { answer: v.answer }),
      };
    }
    case 'subtask':
      return {
        title: 'Add subtask',
        fields:
          input('Subtask title', 'title', { limit: 200 }) +
          dropdown('Assignee', 'assignee', candidates) +
          dropdown(
            'Parent',
            'parent_id',
            [
              ['@root', 'This initiative'],
              ...items(s.detail?.subtasks).map((t) => [t.id, t.title]),
            ],
            '@root',
          ) +
          collection(
            'Wait for these subtasks',
            'dependency',
            items(s.detail?.subtasks).map((t) => [t.id, t.title]),
          ),
        submit: 'Add subtask',
        prepare: (v, raw) =>
          post(work + '/subtasks', {
            title: v.title,
            assignee: v.assignee,
            parent_id: v.parent_id === '@root' ? null : v.parent_id,
            depends_on: raw.getAll('dependency'),
            request_key,
          }),
      };
    case 'subtree':
      return {
        title: 'Run with subtasks',
        fields: info(
          'Queue each eligible subtask once. Dependent subtasks become eligible when their prerequisites finish.',
        ),
        submit: 'Run with subtasks',
        prepare: () => post(work + '/run-with-subtasks', {}),
      };
    case 'task-complete':
      return {
        title: kind === 'review' ? 'Review subtask' : 'Complete subtask',
        fields:
          area('Evidence', 'evidence', {
            limit: 3000,
            placeholder: 'What did you check and what did you observe?',
          }) +
          (kind === 'review'
            ? dropdown('Review verdict', 'verdict', [
                ['approve', 'Approve'],
                ['changes', 'Request changes'],
              ])
            : ''),
        submit: kind === 'review' ? 'Submit review' : 'Mark complete',
        prepare: (v) =>
          post(work + '/subtasks/' + enc(id) + '/complete', {
            evidence: v.evidence,
            approved: v.verdict !== 'changes',
          }),
      };
    case 'task-reviewer':
      return {
        title: 'Change subtask reviewer',
        fields:
          dropdown('Reviewer', 'reviewer_id', [
            ...reviewers,
            ...items(s.w?.members).map((m) => [m.id, m.name || m.email]),
          ]) + reason('Why should this reviewer change?'),
        submit: 'Change reviewer',
        prepare: (v) => ({
          method: 'PATCH',
          url: work + '/subtasks/' + enc(id) + '/reviewer',
          payload: {
            reviewer_id: v.reviewer_id,
            reason: v.reason,
          },
        }),
      };
    case 'resume':
      return {
        title: 'Resume blocked work',
        fields: reason('What changed since the run was blocked?'),
        submit: 'Resume run',
        prepare: (v) => post(work + '/resume', { reason: v.reason }),
      };
    case 'company-limit':
      return {
        title: 'Set company spending limit',
        fields:
          input('Limit in USD', 'amount_usd', {
            type: 'number',
            value: s.w.budget.company_limit_usd,
          }) + reason('Reason for this limit'),
        submit: 'Save company limit',
        prepare: (v) => ({
          method: 'PUT',
          url: p + '/company-budget',
          payload: { amount_usd: v.amount_usd, reason: v.reason },
        }),
      };
    case 'statement':
      return {
        title: 'Reconcile a provider statement',
        fields:
          input('Provider', 'provider', { value: 'openai' }) +
          input('Provider project ID', 'provider_project', { limit: 140 }) +
          input('First day (UTC)', 'start', { type: 'date' }) +
          input('End day, exclusive (UTC)', 'end', { type: 'date' }) +
          input('Billed amount (USD)', 'billed_usd', { type: 'number' }),
        submit: 'Record statement',
        prepare: (v) => {
          const start = Date.parse(v.start + 'T00:00:00Z') / 1000,
            end = Date.parse(v.end + 'T00:00:00Z') / 1000;
          if (!(end > start)) throw new Error('The end day must follow the first day.');
          return post(p + '/billing/reconcile', {
            provider: v.provider,
            provider_project: v.provider_project,
            start_utc: start,
            end_utc: end,
            billed_usd: v.billed_usd,
          });
        },
      };
    case 'restore-release': {
      const candidate = restorableReleases(s.w.resources).find((x) => x.revision === id);
      if (!candidate) throw new Error('This historical production revision is unavailable.');
      return {
        title: 'Restore a production release',
        fields:
          block('Historical revision', candidate.revision) +
          info(
            'Authorize restoring this previously released revision to production. The provider checks compatibility before the switch.',
          ) +
          reason('Why restore this revision?'),
        submit: 'Restore release',
        danger: true,
        prepare: (v) =>
          post(p + '/restore-release', { revision: id, reason: v.reason, request_key }),
        message: 'Restore request recorded.',
      };
    }
    case 'release': {
      const revision = s.detail?.result?.revision;
      if (!revision) throw new Error('An accepted revision is required.');
      return {
        title: 'Release to production',
        fields:
          block('Accepted revision', revision) +
          info('This authorizes a production deployment of this exact revision.') +
          reason('Release authorization'),
        submit: 'Release to production',
        prepare: (v) => post(p + '/release', { revision, reason: v.reason, request_key }),
        message: 'Release request recorded.',
      };
    }
    case 'retire':
      return {
        title: 'Retire this project?',
        fields:
          info(
            'Active work stops. The database and stored files are retained and may continue to incur charges.',
          ) +
          '<label class="check"><input type="checkbox" name="release_worker" value="yes"> Release the dedicated worker for this project</label>' +
          reason('Reason for retirement'),
        submit: 'Retire project',
        danger: true,
        prepare: (v) =>
          post(p + '/retire', {
            reason: v.reason,
            release_worker: v.release_worker === 'yes',
            request_key,
          }),
        message: 'Project retired.',
      };
    case 'product-data':
      return {
        title: 'Configure product data',
        fields: info(
          'Authorize schema setup in this project’s assigned product database. The supervisor verifies the binding and reports the result here.',
        ),
        submit: 'Configure product data',
        prepare: () => post(p + '/product-data', { request_key }),
        message: 'Product data setup requested.',
      };
    case 'provision':
      return {
        title: 'Check project setup',
        fields: info(
          'Resume setup for the project’s assigned resources. Existing resource bindings are reused.',
        ),
        submit: 'Check setup',
        prepare: () => post(p + '/provision', {}),
        message: 'Workspace setup queued.',
      };
    case 'knowledge-refresh':
      return {
        title: 'Verify published source',
        fields: info('Check whether this project’s meeting was merged at its recorded revision.'),
        submit: 'Check publication',
        prepare: () => post(p + '/knowledge/meetings/' + enc(id) + '/refresh', {}),
        message: 'Publication status refreshed.',
      };
    default:
      throw new Error('This action is unavailable.');
  }
}
export function dialogMarkup(d) {
  return (
    '<form class="modal-form" id="action-form"><header class="dialog-head"><h2 id="dialog-title">' +
    esc(d.title) +
    '</h2><button class="icon-btn" type="button" data-action="close" aria-label="Close dialog">' +
    icon('x') +
    '</button></header>' +
    d.fields +
    '<div class="form-status" role="alert"></div><footer class="dialog-footer"><button type="button" data-action="close" class="btn">Cancel</button><button class="btn ' +
    (d.danger ? 'danger' : 'primary') +
    '" type="submit">' +
    esc(d.submit) +
    '</button>' +
    (d.alternate
      ? '<button name="mode" value="alternate" class="btn">' + esc(d.alternate) + '</button>'
      : '') +
    '</footer></form>'
  );
}
