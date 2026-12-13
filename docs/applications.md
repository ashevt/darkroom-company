# Build an application with Paperclip

Use [the team import](../README.md#quickstart) for a new organization. Keep provider connections within their owner's company and account.

## Bind one repository to each product

Use one Paperclip project, one private GitHub repository, one isolated workspace and one deployment target per product. Paperclip supports multiple repositories in a project. This narrower convention is a team decision.

1. Create the project. Set its visibility and members in Paperclip. Private GitHub visibility alone does not hide project details from other company members.
2. In the GitHub App installation choose the intended repository. Check the actual connection scope in Paperclip. Attach the repository in the project's workspace settings. Keep other products out of its checkout and secrets.
3. During setup, review **Background GitHub authorization** under project permissions. Authorize the workspace provider for provisioning and maintenance when the grant is scoped appropriately. This is a separate opt-in from signing in for tasks. If the connection covers other repositories, the provider inherits that scope and project editors can add covered repositories. Narrow the connection or get explicit consent for the listed scope first.
4. Before handing off, verify the workspace can fetch the intended revision and a task runs under the intended user's connection. Separately confirm a restricted test identity cannot read another product's private repository. Record which checks actually ran.

Start a fresh issue in the target project. Paperclip selects its workspace for the run. Explicit references can add other authorized projects. A resumed chat can carry prior turns and a chat without a project can fall back to the adapter's working directory. Keep product-specific paths out of shared agent defaults. A separate repository helps organize context. It cannot revoke a broad credential.

## Give Product Designer an image tool

For a [reference brief](design.md#try-a-reference-brief), prompt preparation needs no image provider. The default render uses only the approved text. To condition generation on an approved provider asset, inspect the selected model's media roles and limits first. Put the role and provider ID in `params.medias`. A Paperclip attachment URL is local to the board.

The hosted Codex profile uses GPT-6.3 Astra with medium reasoning. The portable package leaves model selection to the destination. Review the [designer's skill assignments and examples](design.md).

In **Plugins**, inspect active connections in the target company. With Composio, use Paperclip's test call as Product Designer. Run `COMPOSIO_SEARCH_TOOLS` for **Higgsfield MCP** and verify the active account. Check `COMPOSIO_GET_TOOL_SCHEMAS` for the `HIGGSFIELD_MCP_` actions. The similarly named API-key toolkit has a different contract.

Read the model catalog with `HIGGSFIELD_MCP_MODELS_EXPLORE`. Verify a specific image model's parameters. Only when the live schema guarantees a quote without submission, run the [cost-only example](../deploy/paperclip/skills/darkroom-art-direction/SKILL.md) using `params.get_cost` set to boolean `true`. Check for a provider price and absence of a job. If discovery or the quote fails, report a sanitized error. Do not start generation or create a replacement connection.

If access is missing, identify the company and missing permission. Get the owner's decision before adding a different integration. Keep accounts and credentials in their original company. A shared aggregator can expose other applications to the team. Check its audience and action policies separately.

Agree on a credit limit and a brief. Use synthetic inputs. Keep the returned job ID and check it before any retry. Save an approved asset in the product and show it in the rendered screen. If the service or budget is unavailable, use a labeled placeholder. The designer's instructions are a spending procedure. Enforce hard limits at the provider when available.

## Choose the payer before resuming

1. Sign into Paperclip with your own identity. In **Agents → PM → Harness / Runtime** choose the harness, then **Connection**. For an individual, connect a personal account for the provider, make it the personal default and select **Responsible user's default**. Repeat the binding for each participating role. Each collaborator signs in separately. A subscription and an API account can have different entitlements.
2. For central billing, authorize the company's API key and restrict the audience to the intended members and agents. An empty member list can grant company-wide access. Check the audience on old subscriptions too. Google access and chat model selection do not change an agent's binding.
3. Run the native connection test for each role. Inspect the responsible user and actual provider on **Runs**. Test with a second personal identity, then one with no default. The latter must stop. Check the reviewer and watchdog as well. Paperclip resolves a responsible user on each launch. Manual wakes, scheduled tasks and a different actor can change it.
4. For a migration, an operator signed into Paperclip can preview the changes to explicitly named, idle agents with the command below. The arguments are the company UUID followed by the team agent UUIDs. Append `--apply` to save. The command never copies a provider key. It stops on a stale role. Check the plan again if interrupted between agents.

```sh
python -m deploy.paperclip.accounts "$COMPANY_ID" "$PM" "$DESIGNER" "$DEVELOPER" "$REVIEWER"
```

Paperclip chooses the responsible user's default **by provider**. A personal API key can therefore be selected even when the role says subscription. The migration checks the operator's current method. Each member must check their own default after any change. To verify two completed UI requests with all four roles on the same provider per person, read the actual run records.

```sh
python -m deploy.paperclip.check_subscriptions "$COMPANY_ID" "$TASK_A" "$TASK_B" "$PM" "$DESIGNER" "$DEVELOPER" "$REVIEWER"
```

This read-only check requires distinct human initiators and connections. It verifies the billing method, connection, grant and responsible identity across the parent and all descendants, including retries and nested watchdogs. It reports missing evidence instead of estimating a bill. Only the provider can confirm that two logins use different underlying plans.

For a different harness, select it in the native import preview or build an adapter-specific ZIP. For example, `python -m deploy.paperclip.company --adapter claude_local --zip` produces `darkroom-team-claude_local.zip`. The adapter must be available in the destination. Verify its CLI, login, compatible model, network and sandbox before enabling work. Provider capabilities vary. The hosted Codex checks apply specifically to that configuration.

## Give the team a real workspace

Choose an isolated issue worktree for parallel changes. Use a serialized project workspace if the team shares a checkout. Keep implementation and technical review on one issue. Send designs through issue documents since a sibling task can get a different directory.

On the pinned Linux host, install the Paperclip Node release first. Run `sudo deploy/paperclip/prepare-node`, `sudo deploy/paperclip/prepare-pm` and the [browser preparation](../deploy/paperclip/prepare-browser) on that dedicated host. The browser step needs the operator's pinned browser image. The [hosted profile](../factory/paperclip_codex.py) permits the npm registry, GitHub, selected documentation and the model provider. Paperclip injects its proxy inside the isolated process. Check the host connection probe and a real sandbox run separately.

Check Git from the agent's sandbox. If `git rev-parse HEAD` or the push remote is unavailable because the worktree metadata lives outside its mount, use the [reviewed Git bundle workflow](git-preview.md). Keep the parent checkout and operator credentials private.

## Run a release exercise

Assign PM an application task in the selected project. For example, use the following request.

> **[App] Hiking journal**
>
> Import a synthetic UTF-8 CSV with name and km. Cedar Loop at 2.5 km plus Ridge at 4 km should total 6.5 km. Reload, open Ridge on a separate page and delete it. The remaining total is 2.5 km. Reject negative distances without losing the previous journal. Validate on the server and persist in this browser. Check 390px and 1280px. Use a feature branch for preview only.

PM records the rule and example, requests design and assigns implementation with a native review stage and watchdog. In the isolated Git workflow, Developer commits the failing example, then the implementation, dependency lockfile and guides. Reviewer reproduces the scenario from the candidate revision. PM accepts the same revision. The [shared instructions](../roles/application.md) travel with all four roles. The special [static preview](native_preview.md) remains available for explicitly requested single-file work.

## Connect the Git preview

Use Vercel's Git integration. Choose the product repository, app root, framework and production branch. Keep secrets out of the preview, check build permissions and confirm what happens to the **first** deployment on an empty project. Confirm a feature branch yields a Preview whose commit matches the reviewed Git revision. Verify that the production target stayed unchanged. Open the exact preview in a clean browser, test the file chooser, server response, reload and error path. Include a screenshot and the protected URL in the Paperclip task. Share externally only through an authorized link.

For a hosted database, open Vercel Marketplace → Supabase. Create or select a dedicated resource and connect it to the intended Vercel project and environment. Check the installation's billing plan before creation. A Pro installation can incur an additional charge even if a resource request omits a plan. The reviewed Git preview publisher requires an empty project environment. A Marketplace connection can install privileged variables even if only the public client values are needed. For a protected one-off check, provision in a trusted development environment, inject only `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` into the reviewed build, then disconnect the temporary project link and verify the project environment is empty. Keep the database. A later build needs its own public configuration. Configure the product's Google callback and allowed redirect URLs in Supabase Auth separately. Test a second user and isolation before using real data. The guest journal uses browser storage. The [local account checks](../examples/fieldbook/README.md) exercise private journals on Supabase Auth, PostgreSQL and PostgREST.

See the [live delivery record](../journal/2026-12-12-isolated-git.md) for everything verified separately from the offline acceptance suite.
