# Fork or install a team

[Darkroom 1.7.0](../company/COMPANY.md) uses the [Agent Companies format](https://github.com/paperclipai/paperclip/blob/89c6e38ad182962d6deb99f58580b822131316f2/docs/companies/companies-spec.md). Each new organization gets separate Paperclip agent identities. The destination owner supplies project membership, a payer and a workspace. The directory supports preview and import. It contains no tasks, repository, subscription, provider credentials or schedules. The operator still chooses those settings.

| Role | Responsibility | Included skills | Optional Paperclip library |
| --- | --- | --- | --- |
| [PM](../roles/pm.md) | Scope and final acceptance | Interview, PRD, interface review | |
| [Product Designer](../roles/designer.md) | [Screen and artwork handoff](design.md) | Frontend Design, Interface review, Mobile Design, Visual References, Art Direction | Web Design Guidelines |
| [Developer](../roles/developer.md) | Implementation and checks | Interface review | React Best Practices |
| [Reviewer](../roles/reviewer.md) | Independent technical verdict | Interface review | |

## Create a variant

1. Fork the repository or make a branch. Edit the relevant source in [roles](../roles/AGENTS.md). Keep stable slugs when changing the behavior of an existing role. The company package is generated. In a standalone copy of the package you can edit its Markdown directly.
2. Change [role assignments](../factory/skill_pack.py) in `role_skills` if needed. The [skill sources](../deploy/paperclip/skills) retain their original notices. Review the full change and update the appropriate SHA-256 pin. The Vercel skills are optional imports from a [pinned upstream commit](../factory/skill_pack.py). Their files stay outside the portable directory.
3. Set your package name, slug and release version in [the builder](../deploy/paperclip/company.py). From the root run the following with Python 3.11+ in the [test environment](../specs/AGENTS.md).

```sh
python -m deploy.paperclip.company --write
git diff -- roles company deploy/paperclip/skills
python -m deploy.paperclip.company
python specs/check.py
python specs/acceptance.py --strict
```

Commit the sources and generated files together. Record the Git commit and the printed package digest. The check detects missing, extra and changed files. It never deletes an extra file. Keep tenant-specific instructions in the product repository. An existing product can intentionally retain its own variant.

## Try before installing

Use Paperclip's company import preview from the `company/` directory. With a local operator connection, `python -m deploy.paperclip.company --preview` checks the server's proposed hierarchy, role types and skill assignments. Only the generated package files go to that server. Do not import the whole factory. For existing companies, inspect collisions and choose the target deliberately. Keep automations paused while configuring access.

The [native extension](../company/.paperclip.yaml) selects `codex_local` and requires board approval for hiring. Paperclip calls its direct adapter selector `runner: legacy`. This runs Paperclip’s Codex adapter, distinct from the old Darkroom process worker. Without a runner selection, the server can choose Paperclip Runner even when both choices appear as Codex. Without an adapter type, the import can fall back to Process.

The [quickstart](../README.md#quickstart) covers CLI and ZIP imports. The hosted pilot also serves a signed-in download at `/static/darkroom-team.zip`. Visit that URL after signing in. Upload the ZIP under `/<prefix>/company/import`. Native **Create organization** starts independent setup. To populate an empty organization, select it as the existing target and use **Skip on conflict**. If a role already exists, inspect its manager, instructions and grants separately. Never merge two teams by guessing which agent owns a task.

## From paused to ready

- Check all four roles under **Agents**. Confirm the three reports, skill assignments and zero new runs. Paperclip can add its own bundled skills.
- Choose a destination-specific Codex connection and model. Verify credentials and workspace isolation. Check that **Skills** lists the intended files for that agent on the next run.
- Connect one private test project and set its budget. Configure isolated Git worktrees before using Developer’s two slots. The other roles each have one. Restrict filesystem and network access before enabling work.
- Turn on demand wakes for the configured roles, leave interval wakes off and resume the agents. Assign a small test. Verify the review stage, browser evidence and final acceptance on the same revision before granting release access.
- For the hosted profiles follow the [sandbox procedure](../deploy/paperclip/README.md#darkroom) or [Studio operations guide](native_operations.md). No credentials, HR hires, paid services or scheduled audits travel with the starter.

## Check an installed version

Run from the reviewed checkout with the appropriate operator environment loaded. Use the factory's local project UUID for Studio. The scripts need no secrets on the command line.

```sh
python -m deploy.paperclip.audit --primary
python -m deploy.paperclip.audit --studio "$LOCAL_PROJECT_UUID"
```

Both commands check required guides, project grants, reporting lines, and assigned skills. Studio also compares the role files in the product's default branch against the release. A nonzero exit needs review. Additional operator choices may remain in Studio. The audit checks configured skills and pinned content. It cannot prove which skills a model chose in a particular conversation.

For a newly provisioned Studio project the seven packaged skills ship with setup. To add the two upstream packages on an idle, authorized team use `--studio "$LOCAL_PROJECT_UUID" --add-upstream`. This is an explicit write. It adds missing assignments and validates upstream files. The worker exposes only approved Markdown, including the compiled React reference and the design command reference. It never executes an imported script.

## Promote a tested change

Review differences against the previously installed commit. Run the example in a private project. Compare the full task, screenshot, check report, reviewed revision and actual token receipt. Keep product edits when merging release changes into the product repository. Use Paperclip's managed instructions editor for the corresponding role and preserve its environment supplement. Run the audit again. Roll back by restoring the previous guides and skill versions in the same company. Changing an agent in one company never silently changes another company's active work.

Before a public release, decide on a license for the original material, review dependencies and attribution and audit the publication history separately. A private package preview has no effect on repository visibility.

## Studio execution settings

Choose the [native Codex migration](../deploy/paperclip/README.md#product-migration-check) separately from installing the team package. The portable release excludes account grants, budgets, workspace paths and credentials. Agent templates can be shared across companies. Each installation needs its own authorization and a real provider smoke test.
