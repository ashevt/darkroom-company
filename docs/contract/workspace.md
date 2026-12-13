# DR-2. Workspace provisioning

**DR-2.1.** Creating a company from a template prepares the team's workspace. Repeating the same request, even concurrently, reuses created resources and resumes missing steps. Fresh projects receive a Next.js and shadcn/ui design rendered into portable HTML and CSS for static previews. An updated starter never overwrites an initialized project. A developer can opt into a server build of the Next.js starter in a separate workspace. This choice leaves the default static publication policy in place.

**DR-2.2.** A public demo URL lets a new tester sign in with Google. First sign-in creates a product user record and subsequent visits recover it.

**DR-2.3.** Each new product gets one Paperclip project with its own private repository. Before the first run the owner sees the repository, isolated runtime, test deployment, database and storage, file-based knowledge base, budget and PM / Developer / Reviewer team. Check the Git identity used for tasks separately from background provisioning. When the background connection would expose other projects, disclose its scope and obtain the owner's decision. Readiness requires successful access checks under the relevant roles.

**DR-2.4.** When an external permission is missing, the owner sees the service, required action and connection link. After one-time authorization, subsequent tasks reuse the permitted binding. Secret values are entered in the designated secret store.

**DR-2.5.** An agent receives its environment's tools and secret references. Secret values stay out of tasks, commits, logs, evidence and portable role templates. An engineering workspace receives an isolated copy of authorized files. Commands and browser checks run without provider credentials. A service grant is issued outside model context.

**DR-2.6.** A failed resource, a working preview and an unreachable deployment have distinguishable statuses. The tester's link opens the deployment under test. The record includes provider, project ID, revision and reachability check.

**DR-2.7.** Preview acceptance and production release have separate permissions. Production receives only a revision explicitly authorized for the project. Paperclip preview acceptance leaves the product default branch unchanged. The pull request remains available for an explicit merge.

**DR-2.8.** The owner sees each role's selected model, supported reasoning settings and allowed tools. Unsupported configurations are visible before the first paid call. Fallback models follow explicit company policy. Hosted PM and Product Designer use GPT-6.3 Astra. Developer and Reviewer use GPT-6.2 Sol. All four use medium effort. The worker accounts for reasoning inside output tokens.

**DR-2.9.** In a fresh session each provisioned delivery or design role receives its role instructions and product root guide. The team can identify the instruction version used by a run. If that version is inaccessible, setup identifies the role and missing file before paid execution.

## Operational requirements proposed in the coverage audit

**DR-2.10.** An authorized release owner can restore a previously accepted application deployment in the same project and see the resulting live revision and release history. When the older version is incompatible with the current data schema, surface the incompatibility before promotion. Database recovery is a separate operation.

**DR-2.11.** On project retirement the authorized owner can see and stop future runs, inspect project-owned provider resources, and choose which to retain or release. Retirement preserves the audit trail and shows outstanding billable resources and provider confirmations. Destructive release requires an explicit choice for that resource and project.

**DR-2.12.** An operator can stage an isolated Paperclip Codex pilot with a private project, a setup hold and a disposable exe.dev environment. Staging cannot run a model, probe a VM, enable wakes, edit existing team assignments or fall back to local execution. An incomplete installation must remain on hold. The held Developer uses the native Codex CLI explicitly. Use the VM's Codex CLI and verify any missing Node runtime before staging files. Require instance isolation and an explicit low-trust boundary for exactly the private project. After operator approval, verify the subscription binding and grants without dispatching work. Report whether Paperclip can wake the installed Developer on demand. Only the approved operator lab can opt in to this mode, with a single concurrent run, no routines and the periodic heartbeat disabled. Answer follow-up questions from saved evidence without repeating the original work. For offline exercises, preserve source and test evidence in the native final response so the operator can verify it after teardown. A successful SSH check alone cannot qualify the Developer for a paid run.

**DR-2.13.** An approved lab uses a digest-pinned engineering image on a fresh, tagged exe.dev lease per run. Start without reinstalling tools or carrying a checkout, credentials or browser history. Verify Node, Codex, package tooling and a phone-sized browser render on the image. Compare acquisition and readiness with the previous setup. A failed probe cannot switch the live project. Keep the previous setup available for rollback.

**DR-2.14.** A lab operator can provision Product Designer alongside Developer. Give each a distinct managed guide and assigned skill within the same private project, disposable environment, low-trust policy and cost controls. Stage new roles on hold. Only an operator-approved subscription can enable demand wakes. For mobile UI work the designer hands off an observable example, layout, interaction states, accessibility criteria and testable evidence. Label unverified behavior. No autonomous scheduling, deployments or changes to other teams.

Assign frontend-design, darkroom-mobile-design and darkroom-art-direction to Product Designer only. Keep the shared interface review. The designer selects guidance by surface, compares compositions using real copy and documents a change after inspecting the rendered screen. Web handoffs include keyboard recovery and responsive states. Mobile handoffs distinguish native checks from browser evidence and preserve input across layout changes. Artwork must read at its final crop.

Assign darkroom-visual-references to Product Designer only. Given examples, inspect the authorized images in the current project. Given only a style, find a few relevant examples using approved sources and available search. Distinguish viewed images from inaccessible leads. Give each viewed source a purpose, describe what to keep and change, and deliver a reusable prompt with a visual acceptance check. Prompt-only requests stop there. Keep external references and attachments out of provider requests by default. Actual reference inputs require explicit permission, usage rights and model support.

Use Higgsfield MCP through the assigned Composio connection. First confirm the model and obtain a cost-only quote for the proposed settings. Require approval covering the quoted cost before generation. With no authorization, budget or connection, return an art brief and a labeled placeholder. Recover the original job by ID after interruption. Offline tests must stay offline.

Discover existing Paperclip tools in the current company first. Check Higgsfield through Composio when assigned. Missing access requires an owner decision before introducing a different integration. Keep a new connection out of the design workflow.

**DR-2.15.** A finished design with a standalone HTML mock shows its rendered mobile screenshot in Paperclip with the source retained separately. Render only in the offline browser sandbox. Reuse the issue attachment on retry. If rendering fails, report that the preview is unavailable and preserve the answer. Never embed active HTML on the board.

**DR-2.16.** Show model usage with each measured answer. Count fresh input, cached input and output exactly once. Distinguish subscription coverage, reported charges, rate-card estimates and missing usage. Group retries under their task while preserving individual receipts. Do not wake agents or spend model quota to publish a receipt.

**DR-2.17.** Every managed Studio project gets a dedicated Product Designer and Developer. Reuse role guidance, never an identity, company subscription or checkout across projects. Verify the project and membership before answering or publishing. Manual design requests may produce a mock without authorizing code changes, release or a new delivery.

**DR-2.18.** A maintainer can reproduce a versioned Paperclip company package from reviewed role and skill files. A fork can change a role and inspect the resulting diff. The package carries no company grants, provider bindings, product files or subscription. A local edit, stale package or unreviewed skill must be visible before promotion. A company keeps its own role identities and execution policy.

**DR-2.19.** In the isolated lab, an operator can install PM and Reviewer alongside Designer and Developer. Preserve existing identities and use the same private project boundary. A mobile rehearsal carries a PM example through design, implementation, independent review and PM acceptance. Tie each verdict to the exact tested artifact. A missing check, a different revision or a negative verdict stops acceptance. Keep the task history, preview and per-run receipts. Replaying a completed step must not dispatch another paid run.

**DR-2.20.** One operator action may run the approved synthetic mobile example in the private lab. Use the installed native agents and their assigned skills. Pass the saved work forward once, bind the independent verdict and PM acceptance to the tested bytes, and publish only the allowed change to a dedicated staging target. A failed, missing or duplicate result stops progress. Restore interactive settings and do not switch Studio during the exercise.

**DR-2.21.** A product team may switch execution providers only with its own project and credential grants, verified role and skill parity, isolated workspaces, owner-approved spending controls and a checked delivery path. Report unmet conditions without modifying the active team. The lab subscription cannot authorize product work.

**DR-2.22.** Studio can use Paperclip's Codex CLI adapter with Paperclip's workspace and network isolation. Bind Studio to its own project, native connection and active company budget. Reserve 50 cents per run, block unknown prices and stop at the monthly budget. Report the reserve as an estimate. It cannot cap a task or subscription quota. Leave other companies unchanged. Keep native chat, review and project history on the original identities. Reject an unexpected command or a missing grant.

**DR-2.23.** A first preview must never send product bytes to an unprepared Vercel production target. Establish preview behavior with a content-free check, reuse a previous successful check and stop on an uncertain target. Verify the returned deployment and unchanged production binding before reporting a preview.

**DR-2.24.** Darkroom is the primary reference organization on the hosted board. The repository defines the portable team. Only the PM may assign work among the four core roles, within the private project. Hiring requires board approval. Keep existing organization and project identities, grants, histories and budgets separate. Never select another team by list position or make a second project during an upgrade. An exercise must restore the previous demand setting, even on failure.

**DR-2.25.** In Darkroom Engineering an operator can carry a synthetic single-page change from a reviewed Git example through PM scope, design, implementation, independent review, a staging preview and PM acceptance. A free-form implementation remains private until a maintainer approves its exact bytes for staging. Reject missing, ambiguous or changed source, mismatched runs and incomplete decisions before any upload. An interrupted run can reuse saved stages. Verification and a repeated completed request must never wake a model, change an agent setting or publish again. Preserve Studio and the production site.

While waiting for staging permission, leave no finished stage in progress. Keep the root in the backlog until acceptance. A linked child run or a finished native recovery wake is never a deliverable. Retain usage for those runs. Require exactly one original assignment per stage.
