# Fork or install a team

[Darkroom 1.1.0](../company/COMPANY.md) uses the [Agent Companies format](https://github.com/paperclipai/paperclip/blob/89c6e38ad182962d6deb99f58580b822131316f2/docs/companies/companies-spec.md). Each installation gets its own Paperclip identities, project membership, payer and workspace. The directory is suitable for an import preview. It contains no tasks, repository, subscription, provider configuration or schedules. The operator still chooses those settings.

| Role | Responsibility | Included skills | Optional Paperclip library |
| --- | --- | --- | --- |
| [PM](../roles/pm.md) | Scope and final acceptance | Interview, PRD, interface review | |
| [Product Designer](../roles/designer.md) | UI handoff | Interface review | Web Design Guidelines |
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

Use Paperclip's company import preview from the `company/` directory. With a local operator connection, `python -m deploy.paperclip.company --preview` checks the server's proposed hierarchy, role types and skill assignments. Only the eight generated files go to that server. Do not import the whole factory. For existing companies, inspect collisions and choose the target deliberately. Keep automations paused while configuring access.

The portable manifest has no executable runtime. A generic import alone cannot run the lab. For the hosted profiles use the [lab procedure](../deploy/paperclip/README.md#codex-lab) or [Studio setup](../deploy/studio/README.md). Both profiles give PM the three direct reports. The lab uses native Codex with an offline supplement. Studio uses its metered worker, the product revision's guides and the existing release controls.

## Check an installed version

Run from the reviewed checkout with the appropriate operator environment loaded. Use the factory's local project UUID for Studio. The scripts need no secrets on the command line.

```sh
python -m deploy.paperclip.audit --lab
python -m deploy.paperclip.audit --studio "$LOCAL_PROJECT_UUID"
```

Both commands check required guides, project grants, reporting lines, and assigned skills. Studio also compares the role files in the product's default branch against the release. A nonzero exit needs review. Additional operator choices may remain in Studio. The audit checks configured skills and pinned content. It cannot prove which skills a model chose in a particular conversation.

For a newly provisioned Studio project the three packaged skills ship with setup. To add the two upstream packages on an idle, authorized team use `--studio "$LOCAL_PROJECT_UUID" --add-upstream`. This is an explicit write. It adds missing assignments and validates upstream files. The worker exposes only approved Markdown, including the compiled React reference and the design command reference. It never executes an imported script.

## Promote a tested change

Review differences against the previously installed commit. Run the example in a private project. Compare the full task, screenshot, check report, reviewed revision and actual token receipt. Keep product edits when merging release changes into the product repository. Use Paperclip's managed instructions editor for the corresponding role and preserve its environment supplement. Run the audit again. Roll back by restoring the previous guides and skill versions in the same company. Changing an agent in one company never silently changes another company's active work.

Before a public release, decide on a license for the original material, review dependencies and attribution and audit the publication history separately. A private package preview has no effect on repository visibility.

## Studio execution settings

Choose the [native Codex migration](../deploy/paperclip/README.md#product-migration-check) separately from installing the team package. The portable release excludes account grants, budgets, workspace paths and credentials. Agent templates can be shared across companies. Each installation needs its own authorization and a real provider smoke test.
