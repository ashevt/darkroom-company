# From one Paperclip task to a public prototype

## Request a prototype

On the hosted reference installation, open **Darkroom → Darkroom Engineering → New task** as the installation owner. Assign **PM** and choose **Todo**. Start the original title with the literal prefix `[Preview] ` including the trailing space. Use synthetic inputs only. For example, the owner might submit the following request.

> **[Preview] Meeting cost estimator**
>
> Build a responsive, accessible single-page tool. Enter the number of people, hourly cost per person and duration in minutes. Four people at $60 for 30 minutes should show $120. Reject negative durations. Use synthetic values only. I approve this scope and a public static preview.

The title grants public staging of this request. A chat, a task created by an agent or a later title edit does not grant publication. Omit the prefix for private work. Users of the public preview need no Darkroom login. Never submit personal records, credentials or private source material for this flow.

The PM writes a testable example. The designer specifies the interface. The developer records source and test evidence on the implementation task. Paperclip routes completion to the independent reviewer. PM verifies the same revision before acceptance. A human still decides a change of scope, access, budget or production target.

Open **Documents → Open prototype** on the parent for the public link, phone screenshot and SHA-256. A green task alone does not establish that a preview exists. The receipt appears after the worker checks the candidate and the served bytes. An unreachable host, missing evidence or a different digest must prevent a success receipt. Use a new request for a new product revision.

## What can ship

The input can describe any interaction that fits one self-contained HTML file with inline CSS and JS up to 30,000 UTF-8 bytes. Models run their own checks in the project sandbox. A separate offline browser renders the phone screenshot. The publisher accepts only static output. Its fixed response policy disallows external scripts, network requests, form submission and framing. No generated build command runs on the publisher.

Authentication, hosted databases, package installation, native builds and server functions require another delivery profile. This feature grants no Git push, production promotion or provider administration to an agent. Never present the offline screenshot as a functional or security certification.

## Enable on a reference installation

This is an optional installation profile for the [staged reference team](../deploy/paperclip/README.md#darkroom). Importing the portable zip alone leaves the agents paused. IDs, supervisor credentials, host configuration, customer data and publishing permissions stay with each installation.

1. Verify the private project, all four roles, the company ChatGPT grant, a hard-stop budget, on-demand work and disabled timers. Ensure the host supports Paperclip workspace isolation and its allowlist proxy. Save the existing managed instruction revisions and runtime settings before changing anything. Wait for all roles to be idle.
2. Install the PM-only Codex CLI on the Linux x86-64 host. The installer verifies the pinned npm archive and leaves the system CLI untouched. As the service user create the private Git workspace. On the board host use the supervisor environment to apply the connected profile once. Substitute the IDs of the staged reference installation.

   ```sh
   sudo ./deploy/paperclip/prepare-pm
   sudo ./deploy/paperclip/prepare-browser
   sudo -u darkroom-paperclip ./deploy/paperclip/prepare-workspace "$PROJECT_ID"
   python -m deploy.paperclip.autonomy "$COMPANY_ID" "$PROJECT_ID" --apply
   python -m deploy.paperclip.audit --primary
   ```

3. Verify the worker has the offline browser broker and the existing, dedicated Vercel project with the matching Darkroom scope marker. Provision the target separately. Check its public preview policy. The publisher refuses a missing or different target. Install both settings with the same literal pair of IDs on the worker, then restart the worker during an idle window.

   ```ini
   [Service]
   Environment=DARKROOM_LAB_RESULTS=COMPANY_UUID/PROJECT_UUID
   Environment=DARKROOM_PUBLIC_PREVIEWS=COMPANY_UUID/PROJECT_UUID
   ```

4. Submit a new synthetic request and observe actual run identities, the native review stage, the returned link and the HTTP response. To disable future public releases remove the second setting and restart the worker. Existing previews remain public until retired at the provider.

## Operating boundaries

The connected profile uses Paperclip's standard native Codex adapter with workspace-only filesystem access and a network allowlist for the managed subscription plus Paperclip's internal API channel. The agents share one private Git directory in this project. Keep mutually untrusted teams in independent projects and companies. The older disposable offline VM exercise remains available separately. Do not run its staging or dispatch procedure against a connected team.

The worker reads the latest 100 run headers every 20 seconds. Keep a single publisher for the project. It handles neither assignment nor recovery. It verifies the board creation event, parent and child ownership, final native runs, authors, chronology, source hash and PM acceptance. It renders a screenshot in the existing isolated browser, checks the handoffs again, stages the page with a content-derived operation key and fetches the deployed bytes. The existing receipt wins after restarts. A provider failure after upload can be retried without sending agents back to work.

If a link is missing, inspect the latest comments and **Runs** on the parent and both children. Compare the [handoff format](../deploy/paperclip/preview-team.md), check the native review and look for an unresolved Decision or a failed browser or provider request. Restore a missing service before retrying. Never manufacture a verdict, replay a finished task for a receipt or publish another revision under the same approval.
