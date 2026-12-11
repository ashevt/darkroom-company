# Run Darkroom Factory

Darkroom has a private web portal, a supervisor and a private Paperclip service. The portal serves the same project and membership checks to the browser and HTTP clients. The supervisor advances work that a person has started. Paperclip holds the native team, issue tree and review history. Product previews run on Vercel.

## Local portal

Use Python 3.11 or newer, Git and a private, persistent volume. The commands below install the Python environment and serve the portal on this computer. Supply the factory owner's address when issuing the initial ticket.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
export DARKROOM_DATA="$PWD/.factory-data"
export DARKROOM_ORIGIN=http://127.0.0.1:3000
python -m factory.operator setup-ticket owner@example.org
python -m uvicorn factory.app:app --host 127.0.0.1 --port 3000 --no-access-log
```

Open the one-use link printed to the operator terminal. It expires in 15 minutes. A ticket is useful for initial setup. For a shared installation, set the HTTPS origin, register its exact `/auth/callback` with Google and supply the separate factory web client to the portal. Only invited Google identities receive membership. An owner can invite a colleague to an individual project.

Choose **New company**, create a project, and inspect Resources. Each project has its own agents, knowledge, runs and budget history. A company's owner can install reusable role templates. Use **New initiative** to describe one user-visible outcome. The PM proposes a scope and an example in Decisions. Approving it authorizes the same run to implement, review and exercise that example. The run links to its exact preview, code revision, evidence and usage receipts.

## Connect the supervisor

Install the pinned native service with [the Paperclip installer](../deploy/paperclip/install.sh) on a dedicated host. Use the generated `supervisor.env` for the worker. Start the web portal and worker against the same persistent `DARKROOM_DATA`. Run `python -m factory.runtime` under a process supervisor. It claims existing setup requests and manually started runs. Do not start a second writer on a copied database. Follow [the recovery procedure](recovery.md) for restores.

| Capability | Operator configuration |
| --- | --- |
| Factory sign-in | `DARKROOM_ORIGIN`, `DARKROOM_GOOGLE_CLIENT_ID`, `DARKROOM_GOOGLE_CLIENT_SECRET` |
| Model use | `OPENAI_API_KEY` for the budgeted project. The ledger reserves before sending and stores the provider's actual token counts. An invoice or billing export for the same project and UTC window is needed for reconciliation. |
| Product Git | Configure the supervisor’s [GitHub App or dedicated repository grant](github_products.md). Installation tokens renew automatically and product writes use the bound repository ID. |
| Product previews | `VERCEL_TOKEN` and `VERCEL_TEAM_ID` with project and preview deployment access. Production release records a separate owner authorization for one accepted revision. |
| Product authentication | A dedicated Supabase store per product and an exact allowed Google callback. Configure the store binding on the supervisor. Reserve server-side schema credentials for migrations. The public demo receives only the public client settings. |
| Native records | `PAPERCLIP_API_URL` and `PAPERCLIP_BOARD_TOKEN` on the private supervisor. Native publishing and human sign-in use separate sessions. |

A missing grant appears in project setup. After connecting the provider, retry setup for that project. A startup ticket, provider token, billing excerpt or raw transcript must stay out of the source repository.

## Verify

```sh
python -m pip install -r requirements-dev.txt
python specs/check.py
python specs/acceptance.py --strict --details
python -m unittest discover -s tests
```

The structural checker compiles the Gherkin inventory. The test suite exercises membership changes, Decisions, metering, local Git, knowledge, rollback safeguards and browser paths using isolated data. Browser tests require Chromium. See [the pilot record](../journal/2026-12-11-delivery-pilot.md) for the exact operations that reached live OpenAI and Vercel. Live OAuth, provider invoices and production releases require their own evidence.

[Cloud host rollout and isolation](../deploy/host/README.md) · [Runtime GitHub grants and pre-created product repositories](github_products.md) · [Behavior acceptance report](../planning/acceptance.md)
