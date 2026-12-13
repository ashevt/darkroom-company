# First-release decisions

## Agreed with the founder

- Darkroom supports independent companies and invited project collaborators. This repository holds the factory's own work.
- Project knowledge lives in files with short guides at each level, progressive disclosure, a contract and checkable examples. Zep is outside the target architecture.
- PM, Developer and Reviewer are the initial roles. The PM interviews the founder and accepts the product. Project resources are provisioned automatically. Role templates can also be transferred manually.
- Invited members use the native Paperclip email and password forms for the hosted factory. A public demo accepts Google sign-in and creates a product-specific user. Supabase can be connected through Vercel.
- Work starts on request and continues through handoffs under that authorization. Schedules are off by default. The current stage is planning. The founder chooses the real pilot and its first assignment later.

## Proposed settings

| Setting | Initial choice | Verification or change |
| --- | --- | --- |
| Models | A capable PM model with medium reasoning where supported, project profiles for other roles | Verify availability and display model, rate and settings. A paid fallback requires authorized policy |
| Unproductive attempts | Up to three successive returns on the same problem, each with a new check | Configurable. Stop earlier if budget or useful checks run out |
| Production | Named release owner, previews within the assignment | Separate roles and environments. Test a production request without release authority |
| Hosting | Paperclip and worker environments on exe.dev, demos on Vercel, Supabase through Marketplace | Verify sign-in, secrets, permissions and a real test deployment |

## Before a paid pilot

Name a billing owner, set monthly company and per-run caps, authorize providers and record their rates. Verify repository creation, OAuth integration in the deployed Paperclip build, project-scoped credentials and persistence after restart. Decide retention by data type for the real product. Use synthetic data for platform acceptance until that product is selected.

Departments and an agent that creates new roles are later work after the first delivery's quality and cost can be measured. Before implementing them, decide who can install roles, change access and approve spend.

The [coverage audit](coverage.md) identifies additional operational acceptance criteria proposed during documentation review. The [growth contract](../docs/contract/growth.md) describes the later milestone so its tests and remaining authority decisions are visible before implementation.
