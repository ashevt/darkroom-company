# How Darkroom Factory works

The installation owner starts work on an upstream Paperclip board. A Python service called Darkroom turns an assignment into a scoped change, checks the result and publishes evidence back to the issue. Invited teammates use a separate Factory portal. **There are two ways to start work and one shared delivery engine.** That split explains most of the integration cost.

This describes the private pilot at [6354988](https://github.com/ashevt/darkroom-company/tree/6354988), reviewed on December 11, 2026. See the [operator instructions](paperclip.md) to use it and the [contract](behavior.md) for intended behavior, including proposed work.

## Where a request goes

```mermaid
flowchart TD
  Owner["Installation owner"] --> Edge["Private exe.dev host · nginx"]
  Member["Invited teammate"] --> Edge
  Edge -->|"Owner at /"| Board["Paperclip · Node.js"]
  Edge -->|"/factory/ and /auth/"| API["Darkroom · FastAPI"]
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

The [proxy](../deploy/host/paperclip.nginx) checks a current Darkroom owner session for board access. Google authenticates a person to the Factory. Only the operator maps to the native administrator. A verified invitation grants access inside the Factory. The private host has a separate access check. Product sign-in and prototype visibility are independent of both. The static receipt demo does not exercise Supabase or product sign-in.

## What runs a task

1. **Start.** For a provisioned project, the owner assigns a new root task to PM. Paperclip starts a [process](../factory/native_adapter.py) that sends the run ID to the worker. The [receiver](../factory/native_delivery.py) reads the assignment from Paperclip and checks its company, private project, role and origin. The native route currently sets a $0.50 run ceiling within the company limit. Timer starts are rejected.
2. **Alternative entry.** A member can start an initiative in the portal. The [supervisor](../factory/runtime.py) advances eligible Factory runs and excludes keys starting with `paperclip/` from that queue. Both paths call the [delivery engine](../factory/engine.py). Sync sends history back to Paperclip. A board created without Factory provisioning has no product binding.
3. **Agree.** PM gets the project guide, the role file, selected context and the request. For a native task, the worker creates an issue document and a confirmation targeting its revision. It checks the resolved interaction, actor and revision before accepting. The [portal](../factory/app.py) also has its own decision endpoints.
4. **Implement.** The [dispatcher](../factory/dispatch.py) records the agreed clause and example in Git, observes the starting revision, then asks Developer for structured edits. [Validation](../factory/workers.py) allows up to 16 edits to selected public assets and the user guide. The worker owns Git operations. The current Developer cannot build an arbitrary backend, install packages or run shell commands.
5. **Check.** Reviewer independently repeats the example against the candidate. PM checks the pinned deployment. Static downloads use HTTP and byte comparison. Interactive checks run on captured assets in networkless Chromium through the [browser broker](../factory/browser_box.py). This does not demonstrate a live OAuth session, database mutation or complete browser journey involving third parties.
6. **Finish.** The [report](../factory/native_documents.py) ties technical review and acceptance to the same revision. The [relay](../factory/native_sync.py) posts evidence using a service identity. Production promotion requires separate authority. A paid call, its receipt, a deployment and a human decision each have a distinct identity for recovery.

## What we reuse and what we own

| Area | Existing component | Darkroom responsibility and boundary |
| --- | --- | --- |
| Board | [Paperclip 2026.1207.0](../deploy/paperclip/package.json), embedded PostgreSQL, org chart, agents, projects, assignments, interactions and documents | [Provisioning and API client](../factory/paperclip.py), identity mapping and synchronization. The [small browser script](../factory/static/board.js) handles the chart entry and old approval links. Its DOM selectors depend on the upstream UI. |
| Access | Google OAuth, JWT verification library, Paperclip memberships and private projects | [Sessions](../factory/identity.py), [company and project grants](../factory/access.py), revocation and a [second browser UI](../factory/static/AGENTS.md). Factory membership controls portal access. Two companies cannot bind to the same native organization. |
| Work and agents | Paperclip process adapter, assignment wakes and task history. OpenAI Responses API generates structured output | Darkroom chooses the stage, model requests, allowed actions, retries, reviews and checkpoints. The product's versioned role files determine the prompt. Native instruction bundles show templates. Editing a template in Paperclip alone does not change the product prompt. |
| Spend | Provider usage and native budget enforcement | [Ledger](../factory/ledger.py) reserves before a model call and prices actual usage. The native bridge adjusts matched unpriced events. Estimated spend needs a matching provider statement for reconciliation. Never add both representations of the same call. |
| Code and deployments | Git, GitHub, Vercel and optional Supabase through Marketplace | [Provisioner](../factory/provision.py) records grants, resource IDs, recovery and verified revisions. A product needs explicit resource grants. A static exception can omit storage. |
| Knowledge | Git history, Markdown, SQLite and file links | [Project memory](../factory/knowledge.py) separates restricted originals from shareable cards. [Guide traversal](../factory/context_guides.py) ranks reachable clauses by word overlap and returns up to three with examples. There is no Zep or XGBoost dependency. |
| Testing | Official Gherkin parser and compiler, Python unittest, Playwright, Chromium, Docker and gVisor | [Platform step bindings](../specs/steps/AGENTS.md), [product example interpreter](../factory/exercise.py) and snapshot isolation. The two test paths have different semantics. |
| Hosting | exe.dev, systemd and nginx | [Host integration](../deploy/host/README.md), credentials, worker socket and deployment checks. The worker and Factory database are shared. Browser isolation covers individual checks. Company separation elsewhere relies on application checks and scoped grants. |

## What to simplify first

The pilot has about 13,000 lines of Python and 3,000 lines of JavaScript under factory, including comments and blank lines. The expensive part is having two systems able to change the same business state. These are migration proposals.

| Priority | Overlap | Replacement and proof required before retiring code |
| --- | --- | --- |
| 1 | Two identity and membership systems | Map each invited Google identity to a distinct Paperclip member. Verify two companies, direct links, project-only access and revocation in an existing session. Keep the admin bridge private until then. |
| 2 | Initiative queue, tasks, reviews and Decisions in both UIs | Make Paperclip the sole human entry point for one pilot project. Compare native execution policies and interactions with current rules. Replay approval, restart the worker, return a defective revision and cancel work. Require one continuation, no duplicate charge and the same visible evidence. Retire duplicate screens only after parity. |
| 3 | Native budgets and a custom ledger | Compare Paperclip reservations with per-call caps, uncertain responses and cached-token pricing using one billing window. Retain the pre-call guard until the native path can reject the same overspend. |
| 4 | Template copies and fragile UI workarounds | Keep versioned product prompts in Git, link the exact revision from the board, and remove compatibility code when upstream navigation and historical receipts pass the same tests. |

Keep the small pieces that define the product experience. They connect a founder's decision to a versioned example, an independent observation, a deployment and a recoverable result. The [method audit](../journal/2026-12-11-architecture-audit.md) shows which parts of that chain were actually observed.

[Native execution policy](https://github.com/paperclipai/paperclip/blob/v2026.1207.0/docs/guides/execution-policy.md) · [Native interactions](https://github.com/paperclipai/paperclip/blob/v2026.1207.0/docs/api/attention.md) · [Strict acceptance checks](../planning/acceptance.md)
