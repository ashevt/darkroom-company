<div align="center">

# Darkroom

**A software team you can import into Paperclip.**

[Quickstart](#quickstart) · [First feature](#give-the-team-a-small-feature) · [Architecture](docs/architecture.md) · [Fork a team](docs/releases.md) · [Development journal](journal/AGENTS.md)

</div>

Give the PM a product idea. Agree on one example that would convince you it works. Follow that example through design, implementation, independent review and acceptance on the same revision.

Darkroom packages **four roles, seven skills and a way of working**. [Paperclip](https://github.com/paperclipai/paperclip) provides the board, assignments, approvals and budgets. The default harness is [Codex](https://github.com/openai/codex). Paperclip also provides the [native harness and account selectors](docs/applications.md). The product repository keeps the decisions and executable examples that survive the next session.

<p align="center">
  <img src="docs/team.png" width="530" alt="An imported Paperclip organization with PM managing Developer, Product Designer and Reviewer">
  <br><sub>Paperclip’s native org chart after a test import. All four agents start paused.</sub>
</p>

**Which company is the reference?** On our hosted installation, start in **Darkroom → Darkroom Engineering**. Studio is an independent company. For a new installation, use the versioned [team package](company/COMPANY.md). It contains the reviewed instructions and skills without either company's data or credentials. See [how the hosted profiles differ](docs/paperclip.md).

**Application delivery.** A private team can [deliver a reviewed Git branch](docs/git-preview.md) from an isolated worktree. The optional publisher needs an explicit per-task grant. The repository tracks the executable example before the fix, and the Reviewer replays both versions. [Verify personal billing](docs/applications.md) separately.

**Hosted prototype delivery.** In a configured private project the owner can [request a public prototype](docs/native_preview.md) in one Paperclip task. The worker verifies the reviewed HTML and returns a screenshot and a link. This optional profile supports self-contained web prototypes. A fresh team import has no publication rights.

## Quickstart

Use **one** of the following paths. Import into a fresh test organization first. The [team package](company/COMPANY.md) works independently of our hosted pilot.

### Ask your coding agent

Copy this into an agent with terminal access on your machine.

```text
Set up Darkroom from https://github.com/ashevt/darkroom-company in a new
local Paperclip organization named Example Team. Read README.md and
docs/releases.md. Reuse an existing local Paperclip if available. Otherwise
use the pinned loopback quickstart. Verify the generated package and preview
the import from company/ only. Stop if the name exists, the server is remote,
the preview requests credentials or it differs from the four expected roles.
Import once, paused. Verify PM has three reports, all adapters are Codex,
the seven packaged skills are assigned as documented, and no runs started.
Return the board URL, the checks and any remaining setup. Do not start work,
copy secrets, approve hires, expose the board or provision paid services.
```

### Use the Paperclip UI

From a checkout of this repository, with Python 3.11 or newer, run

```sh
python3 -m deploy.paperclip.company --zip
```

On your signed-in board open `/<company-prefix>/company/import`. Choose **Local zip** → **darkroom-team.zip** → **Create new organization**. Give it a unique name. Select **Preview import**, check all four adapters say **Codex**, leave **Start imported agents and routines paused** checked, then import all files shown in the preview.

For Claude Code, run `python3 -m deploy.paperclip.company --adapter claude_local --zip` and import `darkroom-team-claude_local.zip`. Check the selected harnesses before confirming. See [provider choices, workspaces and Git previews](docs/applications.md).

**Create organization** in the company switcher opens Paperclip’s usual setup. Use the import screen when you want this team. The same screen can target an existing company. Review name collisions and skip existing roles unless you intend to replace them.

### Use the terminal

You need Git, Node.js 24.11+ and Python 3.11+. Clone the repository once. On Linux or macOS the [launcher](paperclip) installs a pinned Paperclip CLI in your user data directory. It skips optional adapter installers and restores the embedded PostgreSQL libraries. On a new machine, run onboarding in its own terminal. Skip the last line if you already have a board.

```sh
git clone https://github.com/ashevt/darkroom-company.git
cd darkroom-company
./paperclip onboard --yes --no-install-service
```

In a second terminal, verify the destination is your local instance. These commands use Paperclip’s CLI context. Clear any remote overrides first.

If Paperclip reports **Board access required**, stop and run `./paperclip auth login` as the board operator. Approve the CLI sign-in in your browser. When local trust is unavailable to a coding agent, use the signed-in ZIP flow above. Never paste a token into the agent chat.

```sh
cd darkroom-company
python3 -m deploy.paperclip.company
./paperclip company list
./paperclip company import ./company \
  --target new --new-company-name "Example Team" --dry-run
```

If the name is unused and the plan matches the team above, apply **once**. A second new-company import can create a second organization.

```sh
./paperclip company import ./company \
  --target new --new-company-name "Example Team" --yes
```

### Before the first run

1. In **Agents → Org chart**, check PM has three reports. Verify the [skill assignments](docs/releases.md) and the paused state.
2. Create [one project per product](docs/applications.md#bind-one-repository-to-each-product), attach its private repository and grant access only to this team. Check the selected provider login and filesystem boundary in the destination. A local adapter can use local machine credentials.
3. Choose the payer and spending limits. Set up isolated workspaces before allowing parallel writes. Enable on-demand work for the configured roles, resume them and leave recurring runs off. Follow the [operator checklist](docs/native_operations.md) for review and watchdog settings.

Importing the team does not set up a deployment account, a browser, hosting, a subscription or a production repository. The [hosted pilot](deploy/host/README.md) is a separate installation.

## Give the team a small feature

> Build a mobile receipt splitter. Two people share $12.51. Alex gets the odd cent. Let me correct an invalid amount without losing what I typed.

| Who | What you should be able to inspect |
| --- | --- |
| [PM](roles/pm.md) | A named rule and a concrete example. $6.26 + $6.25 must equal $12.51. |
| [Product Designer](roles/designer.md) | The mobile input, error and result states, including how to recover. |
| [Developer](roles/developer.md) | A failing example, the passing change and a reproducible revision. |
| [Reviewer](roles/reviewer.md) | Independent checks of odd cents, invalid amounts and the actual controls. |
| PM | The tested revision, evidence, remaining gaps and a link when a preview is available. |

If the browser was unavailable, say which check is still open. A passing arithmetic test says nothing about the mobile keyboard.

### Inspect a finished example

In [Pocket Tip](examples/mobile/README.md#pocket-tip-breakdown) a diner enters $0.25 and picks 18%. Half a cent makes a visible difference. The tip must round up to $0.05 and the total must be $0.30. Open the [saved page](examples/mobile/pocket-tip-breakdown.html) locally and try clearing the bill.

The [delivery journal](journal/2026-12-12-breakdown.md) follows that change through five assignments. It also shows where recovery work consumed more tokens than the feature itself, how the team paused at the publication decision and what we could reproduce on a disposable Paperclip server.

## What makes the team reusable

- **One promise at a time.** We adapted Rinat Abdullin’s [AI Native Code workflow](control_center/03_apply/practice.md). Trace a [clause](docs/contract/growth.md) through a [Gherkin scenario](specs/growth.feature) to its [executable steps](specs/steps/growth_steps.py).
- **Small, linked guides.** Each [AGENTS.md](AGENTS.md) routes the next reader to the relevant file. Product decisions, meeting notes and checks stay in the [project knowledge base](docs/knowledge.md).
- **Separate companies.** Import the same team into multiple organizations. Each gets its own people, assignments and project access. Changes to a template are reviewed and promoted explicitly.
- **Optional staff.** [HR](roles/hr.md) checks whether a skill will do before proposing a hire. The [System Improvement Agent](roles/sia.md) turns repeated failures into a proposed change and an evaluation. Both require separate setup. A proposal goes through the board.

<details>
<summary>See an example of the native hire decision</summary>

![Pending System Improvement Agent hire in the Paperclip Inbox](docs/hire.png)

This example uses a disposable organization. Opening the configuration leaves the decision pending.

</details>

## Build and verify

[Contributing](CONTRIBUTING.md) · [Acceptance evidence](planning/acceptance.md) · [Security](SECURITY.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)

The portable team is version **1.7.0**, tested on **Paperclip 2026.1207.0**. The hosted installation has additional operator tools. See the [end-to-end application rehearsal and remaining limits](journal/2026-12-12-applications.md). Original project licensing is pending owner selection.
