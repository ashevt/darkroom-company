# Platform boundaries

| Component | State it owns | Evidence |
| --- | --- | --- |
| Paperclip in authenticated mode | Companies, membership, projects, parent tasks, subtasks, assignments, stages, interactions and decisions | Access checks from two companies, task history and the recipient's decision card |
| Darkroom | Project resource bindings, provisioning and run state, spending reservations and linkage from review to deployment | Durable step record and provider IDs reconciled after restart |
| GitHub | Each product's private repository, local guides, contracts, scenarios, changes and revision history | PR, commit and a permanent reference to each requirements revision |
| Execution environment | An isolated agent workspace with project resources. exe.dev is the proposed host for Paperclip and isolated workers | A role exercises an allowed tool from its actual environment |
| Vercel | Web project, environments, build history, demo URL and deployment IDs | A reachability check and the deployed commit. Promotion requires separate authority |
| Supabase through Vercel Marketplace | Product Google Auth, application records and per-user private files | Returning users recover their records and a different user cannot read them |
| Provider secret store | Environment-specific connections and secret values | Darkroom exposes the reference, environment and access status |

[Paperclip execution policy](https://github.com/paperclipai/paperclip/blob/v2026.1207.0/docs/guides/execution-policy.md) · [Attention and Decisions](https://github.com/paperclipai/paperclip/blob/v2026.1207.0/docs/api/attention.md) · [Vercel project tools](https://vercel.com/docs/agent-resources/vercel-mcp/tools/projects) · [Supabase integration](https://supabase.com/docs/guides/integrations/vercel-marketplace)

## Pilot implementation

The web portal authorizes each request against the factory database. A single supervisor claims existing work, reserves funds, and projects company, project, role, issue, dependency and review changes into authenticated Paperclip. The native agents have their own project grants. Scheduled heartbeats are disabled. When Darkroom verifies a reviewer’s verdict, the service principal records the external evidence under its own identity. Portal users answer the original Decision in Darkroom. A native issue links the corresponding state and evidence back to the same run.

Product changes go to an explicitly bound private repository. The first delivery used an isolated private bare Git repository on the pilot host. The production integration supports private GitHub repositories and pull requests. A private knowledge document may be captured before its Git publication completes. Its receipt distinguishes draft, proposed and published revisions. Secrets and original restricted meeting material stay within their designated scope.

[Operator guide](run_factory.md) · [Current acceptance evidence](../planning/acceptance.md)

## Two Google sign-ins

In Darkroom, an invitation ties a verified identity to membership in a company. At a public prototype URL, any visitor can sign in with Google and create an account in that product. Provisioning includes a stable demo address and authorized OAuth callback. The product enforces permissions on its data. A tool connected in the founder's chat requires a separate grant to the factory runtime.

## One run

The parent task links work and results by company and project. Before a call the adapter checks authority and spending headroom. For an external effect it persists an operation key and provider result. A provisioning key, event delivery ID, billing receipt ID and reviewed revision identify different things. Recovery reconciles each against its own source.

Record events and their causes. Derive run state from confirmed actions. The product contract governs observable outcomes. Teams can choose their storage and queues, including designs that do not use event sourcing. With Git deployments, configure branch and release controls so that creating or accepting a preview alone cannot promote it. Log the verified deployment and the person who authorized release.

| Observation | Next permitted action |
| --- | --- |
| Founder confirmed scope | PM records the contract and hands work to Developer |
| Dependencies are ready | Continue the existing manual run within its authority and budget |
| Provider accepted a request but its reply was lost | Look up the existing resource and finish recording the step |
| Reviewer reproduced a defect | Developer fixes it and submits the current revision |
| Budget or external access ran out | Save the result, pause and show what would allow work to resume |
| Owner answered an open decision | Record the authorized answer and continue the affected stage once |
| PM accepted the revision | Publish the result card with a verified link |
