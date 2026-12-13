# Acceptance evidence

The [design report](acceptance-design.json) covers 82 clauses and 202 passing cases. Of these, 85 exercise local behavior and 117 use controlled external responses. The [design practice record](../journal/2026-12-13-design-practice.md) and [visual reference check](../journal/2026-12-13-visual-references.md) separate the live Higgsfield MCP quotes from the offline checks of the designer guides and examples.

The [native login report](acceptance-native-passwords.json) covers 82 clauses and 201 passing cases. Of these, 85 exercise local behavior and 116 use controlled external responses. Five cases cover the internal listener. The [board login record](../journal/2026-12-12-native-passwords.md) documents the separate browser, real Paperclip and hosted checks.

The [earlier invitation report](acceptance-invitations.json) covers 82 clauses and 200 passing cases. Eighty exercise local behavior and 120 use simulated external responses. The [invitation record](../journal/2026-12-12-invitations.md) describes the separate real Paperclip test and the hosted journal checks.

The [Git delivery report](acceptance-git-delivery.json) covers 82 clauses and 198 passing cases. Eighty use local behavior including real Git repositories. The other 118 use simulated external responses. The [Git delivery record](../journal/2026-12-12-isolated-git.md) distinguishes the deployed guest preview from local account verification.

The [previous report](acceptance-native-apps.json) covers 79 clauses and 191 examples. All passed. There were 74 local checks and 117 with simulated external responses. The [live rehearsal](../journal/2026-12-12-applications.md) separates the paid provider run from synthetic account tests.

The [previous report](acceptance-autonomy.json) covers 77 clauses and 189 examples. All passed. The new cases exercise Inbox alignment and publication of one approved revision. The [live delivery log](../journal/2026-12-12-preview.md) records the separate provider checks.

The [previous report](acceptance-breakdown.json) covers 76 clauses and 187 compiled examples. All passed. Of those, 71 exercised local behavior and 116 used simulated provider responses. The [delivery journal](../journal/2026-12-12-breakdown.md) describes the separate live and disposable Paperclip checks. The strict runner rejects a change to the checked inputs during a run.

The preceding contract had 75 clauses and 180 compiled examples. The [reference organization run](acceptance-primary.json) exercises isolation, hiring approval, assignment and safe restaging. See the [operator evidence](../journal/2026-12-12-primary.md) for the separate server checks.

The previous contract had 74 clauses and 175 compiled examples. The [team release run](acceptance-team.json) passed all 175. The [native browser exercise](../journal/2026-12-12-team-import.md) is separate.

The previous contract had 72 clauses and 173 examples. The [organization run](acceptance-organization.json) passed all 173. See the [native server rehearsal](../journal/2026-12-12-organization.md) for dispatch and handoff checks.

The earlier pilot covered 68 clauses and 169 examples. The [native pilot run](acceptance-native-pilot.json) passed all 169. See the [installation log](../journal/2026-12-11-exe-pilot.md) and the [mobile design rehearsal](../journal/2026-12-12-mobile-design.md) for the separate server checks.

Previously the strict local runner [passed all 121](acceptance-6d1e6c5.json) at 6d1e6c5. Fifty-eight exercised the local factory with authenticated sessions, SQLite, Git or Chromium. Sixty-three used controlled responses for an external model, identity, billing, deployment or Paperclip service. [Per-case evidence before the native membership change](acceptance-0639415.json) uses canonical IDs. The earlier 106-case [per-scenario record](acceptance-2026-12-11.json) retains the exact tested Git revision and input fingerprint.

## Current coverage

| Feature | Local factory | With provider fixtures | Unbound |
| --- | ---: | ---: | ---: |
| Access | 8 | 4 | 0 |
| Delivery | 24 | 4 | 0 |
| Discovery | 5 | 3 | 0 |
| Growth | 8 | 1 | 0 |
| Knowledge | 11 | 4 | 0 |
| Native Paperclip | 12 | 69 | 0 |
| Operations | 13 | 4 | 0 |
| Organization | 4 | 0 | 0 |
| Pilot | 0 | 3 | 0 |
| Workspace | 0 | 24 | 0 |
| **Total** | **85** | **116** | **0** |

Run the structural audit and the [behavior runner](../specs/acceptance.py) separately. Every behavior case starts with a fresh factory and temporary product storage. The sessions exercise the actual authorization and CSRF checks. Git operations use a real, isolated local product. The runner blocks outbound Python network connections. Amounts in Then steps are independent expected values from the contract. For example, changing the expected cached-input charge from 2.20 to 3.20 makes the scenario fail on the same metered call. The [runner regressions](../tests/test_gherkin_behavior.py) exercise both this failure and selection of an unbound case.

```sh
python -m pip install -r requirements-dev.txt
python specs/check.py --coverage
python specs/acceptance.py --strict --details --json /tmp/darkroom-acceptance.json
python specs/acceptance.py --strict --case 'One launch reaches a reviewable product result'
```

Each JSON case lists its feature and clauses. A missing English step marks the whole example unbound. A failing bound step returns a failure with its actual text. The report fingerprints the contracts, implementations, roles, templates, browser code and requirements. It also records whether those inputs changed while the suite ran. Use `--strict` for a selected release gate whose scenarios must all execute.

## What the fixtures demonstrate

The founder-handoff case uses actual HTTP approval, workflow claims, scoped agent identities and two real Git commits to a private product. The model proposal, Developer response and preview provider are scripted. The check follows the accepted decision through the versioned product clause and Gherkin example, through the Developer's edit, to the independent Reviewer of the same initiative. The deployment cases give the actual provisioner a lost reply, an unreachable health response or a preview serving the wrong revision and check its recorded outcome.

Local tests also exercise role delegation, a revoked session's access on its next request, two-company scope, source corrections, restricted originals, explicitly approved method sharing and owner-attested application with pinned proof. The separate [Python suite](../tests/) exercises more individual components. Its component regressions complement the 121 business examples.

The knowledge scenarios pin a decision to the source version and date actually used. A second run demonstrates that a corrected local guide changes what the PM receives while the historical Git object remains readable. The separate [API and supervisor regressions](../tests/test_knowledge_http.py) exercise queued remote publication with a lost reply. The [browser checks](../tests/test_workspace_browser.py) attach a transcript to an initiative and retrieve its exact bytes from the decision dialog.

## External and human evidence

| Release question | Evidence to retain |
| --- | --- |
| Can an invited teammate and an external tester sign in independently? | Check a native Paperclip invitation and subsequent email login. Verify product Google consent and the callback separately. |
| Did a particular GitHub, Supabase or Vercel binding work? | Selected project and assigned role, exact product SHA, provider resource or deployment ID, response from the intended route, and any failed binding. |
| Did the company pay the estimated amount? | Provider billing project, matching UTC interval, statement total, estimate and unexplained difference. Receipt arithmetic alone cannot establish the amount billed. |
| Did the complete product satisfy its founder? | Founder-approved example, independently observed result at the deployed revision, link to the outcome, and limitations. A terminal status alone cannot establish the user's experience. |
| Did a PM receive a transcript in the original initiative thread? | The automated suite attaches the meeting through authenticated HTTP, accepts a real local Git revision and follows the card and original from the initiative. For GitHub production, retain the actual PR, accepted SHA and user-visible acknowledgment. |

Review [the pilot run journal](../journal/2026-12-11-delivery-pilot.md) for observations from the live providers used in that specific run. An observation from one integration does not clear unrelated pending cases.
