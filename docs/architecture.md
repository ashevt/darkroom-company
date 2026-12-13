# How Darkroom works

Everyone uses the upstream Paperclip board. One Paperclip organization represents one company. People who work on multiple products can join several organizations with the same Google account. Paperclip owns that membership and the company switcher. Darkroom runs the delivery process behind the board for explicitly provisioned projects.

## Current setup

Darkroom is the hosted reference organization. Its existing private project is Darkroom Engineering. Studio can be renamed independently. The durable source of team defaults is the reviewed Git release. Import that release into each new company and verify it there. A live company never supplies another company with agent identities, permissions, conversations, repository access or billing. Paperclip sidebar ordering is a per-user preference. It grants no authority over another organization.

Paperclip owns the interface, organizations, memberships, tasks, pending decisions, wakeups, review stages and budgets. [The portable package](releases.md) supplies the role guides, skills and native Codex defaults. A destination operator chooses the repository, identity, model, permissions and spending limits. Studio uses the direct Codex adapter with project-scoped worktrees. Darkroom uses a [private project workspace](native_preview.md) with native Codex and a separate preview publisher. The offline exe.dev profile is retained for isolated exercises.

The hosted installation adds a verified Google session bridge, operator provisioning, scoped [approval styles](../factory/static/approvals.css), compatibility for older receipts, and optional evidence and release jobs. The signed-in ZIP download serves the same generated files as the CLI. No extra approval handler or custom hire form is involved. See [native operations](native_operations.md) and [the import rehearsal](../journal/2026-12-12-team-import.md).

## One public prototype on the connected team

```mermaid
flowchart TD
  Request["Owner creates a marked task in Paperclip"] --> PM["PM records a testable example"]
  PM --> Design["Designer specifies states and layout"]
  Design -->|Parent wakes| Plan["PM creates the implementation task"]
  Plan --> Developer["Developer submits HTML and SHA-256"]
  Developer -->|Native review stage| Reviewer["Reviewer checks the submitted bytes"]
  Reviewer -->|Reproducible defect| Developer
  Reviewer -->|Approved| Acceptance["PM repeats the example on the same revision"]
  Acceptance -->|Completed parent| Publisher["Worker verifies identities, verdicts and revision"]
  Publisher -->|Only the approved file| Public["Public Vercel preview"]
  Public -->|Matching HTTPS response| Receipt["Link and screenshot on the parent task"]
```

The project agents can call the native Paperclip API with their run identities. Only the publisher needs access to Vercel. A completed parent can precede publication. Look for the **Open prototype** document to verify delivery. See [the setup and limits](native_preview.md) and [two observed runs](../journal/2026-12-12-preview.md).

## Historical process worker

The rest of this document records the earlier process adapter and its migration options. This describes the private pilot after the [native membership change](https://github.com/ashevt/darkroom-company/commit/9f27afb) on December 11, 2026. See [how to use the board](paperclip.md) and the [contract](behavior.md) for intended behavior, including proposed work.

## Where a request goes

```mermaid
flowchart TD
  Owner["Installation owner"] --> Edge["Private exe.dev host · nginx"]
  Member["Invited teammate"] --> Edge
  Edge -->|"Board and API"| Board["Paperclip · Node.js"]
  Edge -->|"Google login and session checks"| API["Darkroom · FastAPI"]
  API -->|"Personal session on loopback"| Board
  Board --> PG[("Paperclip PostgreSQL")]
  Board -->|"Assignment starts process"| Adapter["Process adapter"]
  Adapter -->|"Run ID over local socket"| Worker["Darkroom supervisor and delivery engine"]
  API --> DB[("Factory SQLite")]
  DB <-->|"Runs, decisions, reservations"| Worker
  Worker -->|"Verify assignment, publish results"| Board
  Worker -->|"Structured role requests"| Model["OpenAI Responses API"]
  Worker -->|"Read version, commit, open PR"| Git["Private product Git repository"]
  Worker -->|"Deploy and verify revision"| Preview["Vercel preview"]
  Worker -->|"Interactive example"| Browser["Broker → gVisor → Chromium"]
  Preview -.->|"If configured"| Store["Product Supabase project"]
```

The [proxy](../deploy/host/paperclip.nginx) checks a pair of session cookies on each new board request. The [login bridge](../factory/board_auth.py) connects a verified Google subject to an individual Paperclip identity. Only the installation operator maps to the existing administrator. Paperclip checks company roles and private project access. The old portal redirects to the board and its API is disabled in hosted mode. The original portal code remains for local regression testing.

The private exe.dev host has its own access check. Product sign-in and prototype visibility are independent of both systems. The receipt demo is static and does not exercise Supabase or product sign-in.

## What runs a direct message

Paperclip represents a direct chat as an issue with a conversation agent and a user. The [chat handler](../factory/native_chat.py) checks the organization and unique installed agent binding before selecting the billing project. Studio adds the bound product snapshot, a file reader and reviewed company skills to ordinary chat. The public research command runs separately with only the topic. A separate turn key binds the saved comment, organization, conversation and role. The worker retains the reply for recovery in SQLite. The [process](../factory/native_adapter.py) uses its short-lived run credential to publish a native agent comment. Only the run ID goes to the worker. An explicit PM handoff can create a backlog item. Chat never deploys or approves its own work.

## What runs a task

1. **Start.** For a provisioned project, the owner assigns a new root task to PM. Paperclip starts a [process](../factory/native_adapter.py) that sends the run ID to the worker. The [receiver](../factory/native_delivery.py) reads the assignment from Paperclip and checks its company, private project, role and origin. The native route currently sets a $0.50 run ceiling within the company limit. Timer starts are rejected.
2. **Bind resources.** The worker uses the registered company and project binding. Creating an organization in Paperclip alone provides no repository, spending authority or deployment credentials. Teammates can use their native roles. Only tasks originating from the installation owner currently qualify for paid delivery.
3. **Agree.** PM gets the project guide, the role file, selected context and the request. The worker creates an issue document and a confirmation targeting its revision. It checks the resolved interaction, actor and revision before accepting.
4. **Implement.** The [dispatcher](../factory/dispatch.py) records the agreed clause and example in Git, observes the starting revision, then opens a disposable [Codex session](../deploy/studio/README.md) for Developer in Studio. [Validation](../factory/workers.py) allows up to 16 edits to selected public assets and the user guide. The worker owns Git operations. Shell, browser and offline packages are available within the disposable session. The delivery target remains static.
5. **Check.** Reviewer receives the independent exercise and a fresh workspace at the candidate revision. PM checks the pinned deployment. Static downloads use HTTP and byte comparison. Interactive checks run on captured assets in networkless Chromium through the [browser broker](../factory/browser_box.py). This does not demonstrate a live OAuth session, database mutation or complete browser journey involving third parties.
6. **Finish.** The [report](../factory/native_documents.py) ties technical review and acceptance to the same revision. The [relay](../factory/native_sync.py) posts evidence using a service identity. Production promotion requires separate authority. A paid call, its receipt, a deployment and a human decision each have a distinct identity for recovery.

## What we reuse and what we own

| Area | Existing component | Darkroom responsibility and boundary |
| --- | --- | --- |
| Board | [Paperclip 2026.1207.0](../deploy/paperclip/package.json), embedded PostgreSQL, org chart, agents, projects, assignments, interactions and documents | [Provisioning and API client](../factory/paperclip.py), identity mapping and synchronization. The [small browser script](../factory/static/board.js) handles the chart entry and old approval links. Its DOM selectors depend on the upstream UI. |
| Access | Google OAuth, JWT verification library, Paperclip invitations, roles, memberships and private projects | [Sign-in](../factory/identity.py) and personal session pairing. [Internal grants](../factory/access.py) still govern delivery resources. Distinct companies cannot bind to the same native organization. |
| Work and agents | Paperclip process adapter, assignment wakes and task history. OpenAI Responses API for PM and chat, Codex CLI for Studio engineering and review | Darkroom chooses the stage, model requests, allowed actions, retries, reviews and checkpoints. The product's versioned role files determine the prompt. Native instruction bundles show templates. Editing a template in Paperclip alone does not change the product prompt. |
| Spend | Provider usage and native budget enforcement | [Ledger](../factory/ledger.py) reserves before a model call and prices actual usage. The native bridge adjusts matched unpriced events. Estimated spend needs a matching provider statement for reconciliation. Never add both representations of the same call. |
| Code and deployments | Git, GitHub, Vercel and optional Supabase through Marketplace | [Provisioner](../factory/provision.py) records grants, resource IDs, recovery and verified revisions. A product needs explicit resource grants. A static exception can omit storage. |
| Knowledge | Git history, Markdown, SQLite and file links | [Project memory](../factory/knowledge.py) separates restricted originals from shareable cards. [Guide traversal](../factory/context_guides.py) ranks reachable clauses by word overlap and returns up to three with examples. The agent can request additional files from the same snapshot. There is no Zep or XGBoost dependency. |
| Testing | Official Gherkin parser and compiler, Python unittest, Playwright, Chromium, Docker and gVisor | [Platform step bindings](../specs/steps/AGENTS.md), [product example interpreter](../factory/exercise.py) and snapshot isolation. The two test paths have different semantics. |
| Hosting | exe.dev, systemd and nginx | [Host integration](../deploy/host/README.md), credentials, worker socket and deployment checks. The worker and Factory database are shared. Browser isolation covers individual checks. Company separation elsewhere relies on application checks and scoped grants. |

## What to simplify first

The [baseline audit](../journal/2026-12-11-architecture-audit.md) found two independent interfaces and overlapping workflow state. The hosted pilot now has one interface. These items remain open.

| Priority | Overlap | Replacement and proof required before retiring code |
| --- | --- | --- |
| 1 | Internal resource grants and board permissions | Decide who may commission paid work. Test separate Google accounts, private project admission and removal during a running delivery before delegating operator authority. |
| 2 | Workflow state in both systems | Compare native execution policies and interactions with the worker. Replay approval, restart the worker, return a defective revision and cancel work. Require one continuation, no duplicate charge and the same visible evidence. Retire remaining legacy code after replacing local test dependencies and setup tools. |
| 3 | Native budgets and a custom ledger | Compare Paperclip reservations with per-call caps, uncertain responses and cached-token pricing using one billing window. Retain the pre-call guard until the native path can reject the same overspend. |
| 4 | Template copies and fragile UI workarounds | Keep versioned product prompts in Git, link the exact revision from the board, and remove compatibility code when upstream navigation and historical receipts pass the same tests. |

Keep the small pieces that define the product experience. They connect a founder's decision to a versioned example, an independent observation, a deployment and a recoverable result. The [method audit](../journal/2026-12-11-architecture-audit.md) shows which parts of that chain were actually observed.

[Native execution policy](https://github.com/paperclipai/paperclip/blob/v2026.1207.0/docs/guides/execution-policy.md) · [Native interactions](https://github.com/paperclipai/paperclip/blob/v2026.1207.0/docs/api/attention.md) · [Strict acceptance checks](../planning/acceptance.md)
