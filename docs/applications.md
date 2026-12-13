# Build an application with Paperclip

Start with a private repository and an owner who can authorize its preview. Use [the team import](../README.md#quickstart) for a new organization. Give each company a separate workspace, Git grant, Vercel project and set of provider connections. A personal connection should stay inside its owner's company and account.

## Choose the payer before resuming

1. Sign into Paperclip with your own identity. In **Agents → PM → Harness / Runtime** choose the harness, then **Connection**. For an individual, connect a personal account for the provider, make it the personal default and select **Responsible user's default**. Repeat the binding for each participating role. Each collaborator signs in separately. A subscription and an API account can have different entitlements.
2. For central billing, authorize the company's API key and restrict the audience to the intended members and agents. An empty member list can grant company-wide access. Check the audience on old subscriptions too. Google access and chat model selection do not change an agent's binding.
3. Run the native connection test for each role. Inspect the responsible user and actual provider on **Runs**. Test with a second personal identity, then one with no default. The latter must stop. Check the reviewer and watchdog as well. Paperclip resolves a responsible user on each launch. Manual wakes, scheduled tasks and a different actor can change it.
4. For a migration, an operator signed into Paperclip can preview the changes to explicitly named, idle agents with the command below. The arguments are the company UUID followed by the team agent UUIDs. Append `--apply` to save. The command never copies a provider key. It stops on a stale role. Check the plan again if interrupted between agents.

```sh
python -m deploy.paperclip.accounts "$COMPANY_ID" "$PM" "$DESIGNER" "$DEVELOPER" "$REVIEWER"
```

For a different harness, select it in the native import preview or build an adapter-specific ZIP. For example, `python -m deploy.paperclip.company --adapter claude_local --zip` produces `darkroom-team-claude_local.zip`. The adapter must be available in the destination. Verify its CLI, login, compatible model, network and sandbox before enabling work. Provider capabilities vary. The hosted Codex checks apply specifically to that configuration.

## Give the team a real workspace

Choose an isolated issue worktree for parallel changes. Use a serialized project workspace if the team shares a checkout. Keep implementation and technical review on one issue. Send designs through issue documents since a sibling task can get a different directory.

On the pinned Linux host, install the Paperclip Node release first. Run `sudo deploy/paperclip/prepare-node`, `sudo deploy/paperclip/prepare-pm` and the [browser preparation](../deploy/paperclip/prepare-browser) on that dedicated host. The browser step needs the operator's pinned browser image. The [hosted profile](../factory/paperclip_codex.py) permits the npm registry, GitHub, selected documentation and the model provider. Paperclip injects its proxy inside the isolated process. Check the host connection probe and a real sandbox run separately.

Before claiming automatic Git delivery, run `git rev-parse HEAD` and `git remote get-url --push origin` in the **agent's** workspace. Verify the protected default branch and approved feature branch permissions. A worktree pointer can refer to metadata outside the visible mount. In that case keep the checkout isolated. Ask the operator to compare the reviewed manifest and publish just those files from a trusted checkout. Do not give an agent the host's Git directory or operator credentials.

## Run a release exercise

Assign PM an application task in the selected project. For example, use the following request.

> **[App] Hiking journal**
>
> Import a synthetic UTF-8 CSV with name and km. Cedar Loop at 2.5 km plus Ridge at 4 km should total 6.5 km. Reload, open Ridge on a separate page and delete it. The remaining total is 2.5 km. Reject negative distances without losing the previous journal. Validate on the server and persist in this browser. Check 390px and 1280px. Use a feature branch for preview only.

PM records the rule and example, requests design and assigns implementation with a native review stage and watchdog. Developer commits the lockfile, tests, guides and source together. Reviewer reproduces the scenario from the candidate revision. PM accepts the same revision. The [shared instructions](../roles/application.md) travel with all four roles. The special [static preview](native_preview.md) remains available for explicitly requested single-file work.

## Connect the Git preview

Use Vercel's Git integration. Choose the product repository, app root, framework and production branch. Keep secrets out of the preview, check build permissions and confirm what happens to the **first** deployment on an empty project. Confirm a feature branch yields a Preview whose commit matches the reviewed Git revision. Verify that the production target stayed unchanged. Open the exact preview in a clean browser, test the file chooser, server response, reload and error path. Include a screenshot and the protected URL in the Paperclip task. Share externally only through an authorized link.

For a hosted database, open Vercel Marketplace → Supabase. Create or select a dedicated resource and connect it to the intended Vercel project and environment. Check the installation's billing plan before creation. A Pro installation can incur an additional charge even if a resource request omits a plan. Keep server credentials server-side. Configure the product's Google callback and allowed redirect URLs in Supabase Auth separately. Test a second user and isolation before using real data. The journal example uses browser storage.

See the [live delivery record](../journal/2026-12-12-applications.md) for everything verified separately from the offline acceptance suite.
