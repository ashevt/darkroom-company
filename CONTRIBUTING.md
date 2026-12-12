# Contributing to Darkroom

Start with [AGENTS.md](AGENTS.md) and open only the guide that owns your change. Use English for shared documentation and examples.

## Change one observable behavior

1. Find the promise in [the contract](docs/contract/AGENTS.md). Reuse its ID if its meaning stays intact. Agree on scope changes before editing accepted behavior.
2. Add a distinguishing Given / When / Then example under [specs](specs/AGENTS.md). Tag it with the primary clause. Run it before changing the implementation and record what failed.
3. Bind the example at the public boundary. Include a failure path and a check for unintended writes or grants.
4. Change the smallest responsible component. Use upstream Paperclip capabilities first. Update the closest guide and add a [journal entry](journal/AGENTS.md) if the decision will matter to the next maintainer.

For a role change, edit [roles](roles/AGENTS.md), rebuild with `python3 -m deploy.paperclip.company --write` and inspect the generated diff. The [release guide](docs/releases.md) explains skill pins and promotion. Do not edit generated files in isolation.

## Local checks

Use Python 3.11+, Node.js 24.11+, Git and Chromium on Linux. From the repository root run

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
./scripts/check
```

The check runs Ruff, validates the portable archive, compiles and executes the specifications, runs the unit suite and checks whitespace. Pass `--json /tmp/acceptance.json` to save the business results. Set `PAPERCLIP_TEST_SERVER` to the absolute npm server entry point to include the two native server exercises in sequence. The agent CLI in the organization exercise is synthetic. Neither exercise uses a real subscription.

If `chromium` is on your path, the check also opens the reviewed Pocket Tip page offline at three phone widths. The worker tests for arbitrary code require a sandbox-capable Chromium installation or a configured gVisor worker. Leave `DARKROOM_CHROMIUM` unset on a machine without that isolation and run the two skipped tests on the worker before release.

## Check a Paperclip upgrade

The [native smoke test](tests/company_smoke.py) needs an installed upstream server with embedded PostgreSQL libraries restored. Running `./paperclip --version` installs the CLI and its server dependencies. Use a non-root account. Run from the repository root with the virtual environment active.

```sh
./paperclip --version
prefix="${XDG_DATA_HOME:-$HOME/.local/share}/darkroom/cli-2026.1207.0"
PYTHONPATH=. python tests/company_smoke.py "$prefix/node_modules/@paperclipai/server/dist/index.js"
```

The test starts a separate instance with temporary storage, imports the ZIP in Chromium, checks effective settings and opens a synthetic pending hire at six widths. It injects the hosted stylesheet into the test page. Check the host proxy separately after deployment.

## Review

Include the clause IDs, observed failure, checks, remaining uncertainty and rollback instructions. Use synthetic screenshots. Never include credentials, real meeting notes, customer data or a live approval link. See [Security](SECURITY.md) for private reporting.
